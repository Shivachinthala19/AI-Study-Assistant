import hashlib
import math
import re
from typing import Any, Dict, List, Optional

import chromadb
from config import get_settings

settings = get_settings()

_LOCAL_DIM = 384
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were",
    "for", "on", "with", "as", "by", "that", "this", "it", "from", "at", "be",
    "which", "can", "will", "into", "has", "have", "had", "not", "but", "if",
}


def _local_semantic_embedding(text: str, dim: int = _LOCAL_DIM) -> List[float]:
    """
    Deterministic offline semantic embedding combining unigrams, bigrams,
    and character trigrams via signed feature hashing + L2 normalization.
    Works reliably without external model downloads or API keys.
    """
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    filtered = [t for t in tokens if t not in _STOPWORDS and len(t) > 1]
    if not filtered:
        filtered = tokens or ["empty"]

    features: List[tuple[str, float]] = []
    for tok in filtered:
        features.append((f"w:{tok}", 2.0))
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append((f"c:{tok[i:i+3]}", 0.5))
    for i in range(len(filtered) - 1):
        features.append((f"b:{filtered[i]}_{filtered[i+1]}", 1.5))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class StudentVectorStore:
    """
    ChromaDB-backed vector store enforcing strict per-student metadata isolation.
    Every stored chunk contains:
      - student_id
      - document_id
      - filename
      - document_type
      - page_number
      - section_heading
      - text (stored as Chroma document)
    """

    def __init__(self):
        self.client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)

    def _active_embed_space(self) -> str:
        mode = settings.effective_ai_mode
        if mode == "gemini":
            return "gemini"
        if mode == "openai":
            return "openai"
        return "local"

    def _get_collection(self, embed_space: str):
        return self.client.get_or_create_collection(
            name=f"study_materials_{embed_space}",
            metadata={"hnsw:space": "cosine"},
        )

    def _embed_texts(self, texts: List[str], embed_space: str) -> tuple[List[List[float]], str]:
        if embed_space == "gemini" and settings.GEMINI_API_KEY.strip():
            try:
                from google import genai

                client = genai.Client(api_key=settings.GEMINI_API_KEY.strip())
                embeddings: List[List[float]] = []
                for t in texts:
                    res = client.models.embed_content(
                        model="text-embedding-004",
                        contents=t,
                    )
                    embeddings.append(list(res.embeddings[0].values))
                return embeddings, "gemini"
            except Exception:
                pass

        if embed_space == "openai" and settings.OPENAI_API_KEY.strip():
            try:
                from openai import OpenAI

                client = OpenAI(api_key=settings.OPENAI_API_KEY.strip())
                res = client.embeddings.create(
                    model="text-embedding-3-small",
                    input=texts,
                )
                return [list(item.embedding) for item in res.data], "openai"
            except Exception:
                pass

        return [_local_semantic_embedding(t) for t in texts], "local"

    def add_chunks(self, chunks: List[Dict[str, Any]]) -> int:
        if not chunks:
            return 0
        texts = [c["text"] for c in chunks]
        desired_space = self._active_embed_space()
        embeddings, actual_space = self._embed_texts(texts, desired_space)

        # Always keep a local index mirror as well so seeded/fallback queries always work
        spaces_to_write = [(actual_space, embeddings)]
        if actual_space != "local":
            spaces_to_write.append(("local", [_local_semantic_embedding(t) for t in texts]))

        ids = [c["chunk_id"] for c in chunks]
        metadatas = [
            {
                "student_id": int(c["student_id"]),
                "document_id": int(c["document_id"]),
                "filename": str(c["filename"]),
                "document_type": str(c["document_type"]),
                "page_number": int(c["page_number"]),
                "section_heading": str(c.get("section_heading") or "General"),
            }
            for c in chunks
        ]

        for space, vecs in spaces_to_write:
            col = self._get_collection(space)
            col.upsert(
                ids=ids,
                documents=texts,
                embeddings=vecs,
                metadatas=metadatas,
            )

        return len(chunks)

    def retrieve_chunks(
        self,
        student_id: int,
        query: str,
        top_k: int = 5,
        document_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        STAGE A (Retrieval):
        Semantic similarity search strictly filtered by authenticated student_id.
        """
        desired_space = self._active_embed_space()
        query_vecs, actual_space = self._embed_texts([query], desired_space)
        col = self._get_collection(actual_space)

        where_filter: Dict[str, Any]
        if document_type:
            where_filter = {
                "$and": [
                    {"student_id": int(student_id)},
                    {"document_type": str(document_type)},
                ]
            }
        else:
            where_filter = {"student_id": int(student_id)}

        results = col.query(
            query_embeddings=query_vecs,
            n_results=top_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        # Fallback to local collection if active cloud collection has no chunks for this student yet
        if (not results or not results.get("ids") or not results["ids"][0]) and actual_space != "local":
            local_col = self._get_collection("local")
            local_vecs = [_local_semantic_embedding(query)]
            results = local_col.query(
                query_embeddings=local_vecs,
                n_results=top_k,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )

        retrieved: List[Dict[str, Any]] = []
        if not results or not results.get("ids") or not results["ids"][0]:
            return retrieved

        ids = results["ids"][0]
        docs = results["documents"][0]
        metas = results["metadatas"][0]
        dists = results["distances"][0]

        for cid, doc_text, meta, dist in zip(ids, docs, metas, dists):
            similarity = round(max(0.0, 1.0 - float(dist)), 4)
            retrieved.append(
                {
                    "chunk_id": cid,
                    "student_id": int(meta["student_id"]),
                    "document_id": int(meta["document_id"]),
                    "filename": meta["filename"],
                    "document_type": meta["document_type"],
                    "page_number": int(meta["page_number"]),
                    "section_heading": meta.get("section_heading", "General"),
                    "text": doc_text,
                    "similarity_score": similarity,
                }
            )

        return retrieved

    def get_student_chunks(
        self,
        student_id: int,
        document_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        col = self._get_collection("local")
        where_filter: Dict[str, Any]
        if document_type:
            where_filter = {
                "$and": [
                    {"student_id": int(student_id)},
                    {"document_type": str(document_type)},
                ]
            }
        else:
            where_filter = {"student_id": int(student_id)}

        data = col.get(where=where_filter, include=["documents", "metadatas"])
        items: List[Dict[str, Any]] = []
        for cid, doc_text, meta in zip(
            data.get("ids", []),
            data.get("documents", []),
            data.get("metadatas", []),
        ):
            items.append(
                {
                    "chunk_id": cid,
                    "student_id": int(meta["student_id"]),
                    "document_id": int(meta["document_id"]),
                    "filename": meta["filename"],
                    "document_type": meta["document_type"],
                    "page_number": int(meta["page_number"]),
                    "section_heading": meta.get("section_heading", "General"),
                    "text": doc_text,
                }
            )
        items.sort(key=lambda x: (x["document_id"], x["page_number"], x["chunk_id"]))
        return items

    def delete_document_chunks(self, student_id: int, document_id: int) -> None:
        where_filter = {
            "$and": [
                {"student_id": int(student_id)},
                {"document_id": int(document_id)},
            ]
        }
        for space in ("local", "gemini", "openai"):
            try:
                col = self._get_collection(space)
                col.delete(where=where_filter)
            except Exception:
                pass


vector_store = StudentVectorStore()
