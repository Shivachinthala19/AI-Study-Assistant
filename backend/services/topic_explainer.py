import re
from typing import Any, Dict, List, Tuple

from models import Topic
from schemas import CitationOut
from services.rag_pipeline import stage_a_retrieve, stage_b_generate_json
from services.vector_store import _local_semantic_embedding


def _cosine_sim(v1: List[float], v2: List[float]) -> float:
    return sum(a * b for a, b in zip(v1, v2))


def explain_topic_question(
    student_id: int,
    topic: Topic,
    question: str,
) -> Tuple[str, bool, List[CitationOut], str, Dict[str, str]]:
    """
    Topic-specific AI Tutor strictly bound to Stage A -> Stage B RAG:
    - Never answers general knowledge questions outside the student's uploaded materials.
    - Returns explicit insufficiency message if retrieved materials do not cover the question.
    """
    # STAGE A: RETRIEVAL
    retrieved_chunks = stage_a_retrieve(
        student_id=student_id,
        topic_name=topic.topic_name,
        query=question,
        top_k=5,
    )

    rag_meta = {
        "stage_a_retrieval": f"Filtered ChromaDB strictly by student_id={student_id}, retrieved {len(retrieved_chunks)} chunk(s).",
        "stage_b_generation": "Grounded strictly in Stage A retrieved chunks; outside knowledge prohibited.",
    }

    # Check if retrieved chunks genuinely address the question (prefer non-syllabus substantive content)
    non_syllabus = [c for c in retrieved_chunks if c["document_type"] != "syllabus"]
    candidate_chunks = non_syllabus if non_syllabus else retrieved_chunks

    q_tokens = [
        w for w in re.findall(r"[a-z0-9]+", question.lower())
        if len(w) > 3 and w not in {"what", "explain", "how", "does", "this", "that", "with", "from", "about", "define"}
    ]
    topic_tokens = [w for w in re.findall(r"[a-z0-9]+", topic.topic_name.lower()) if len(w) > 2]

    q_vec = _local_semantic_embedding(f"{topic.topic_name} {question}")
    relevant_chunks: List[Dict[str, Any]] = []
    for ch in candidate_chunks:
        text_lower = f"{ch.get('section_heading', '')} {ch['text']}".lower()
        q_hits = sum(1 for tok in q_tokens if tok in text_lower)
        t_hits = sum(1 for tok in topic_tokens if tok in text_lower)
        sim = _cosine_sim(q_vec, _local_semantic_embedding(ch["text"]))
        if (q_hits > 0 and (t_hits > 0 or sim > 0.15)) or (not q_tokens and t_hits > 0) or sim >= 0.30:
            relevant_chunks.append(ch)

    if not relevant_chunks:
        return (
            f"Your uploaded study materials do not contain sufficient information to answer \"{question}\" "
            f"under the topic '{topic.topic_name}'. Please upload textbook chapters or notes that cover this concept.",
            False,
            [],
            "demo",
            rag_meta,
        )

    # STAGE B: GENERATION
    instruction = (
        f"You are a topic-specific study tutor explaining '{topic.topic_name}'.\n"
        f"Student question: \"{question}\"\n"
        "Answer ONLY using the retrieved source chunks. Cite exact filenames and page numbers.\n"
        "If the retrieved chunks do NOT actually answer the question, set sufficient_material=false.\n"
        "Return JSON:\n"
        "{\n"
        '  "sufficient_material": true | false,\n'
        '  "explanation": "Clear step-by-step explanation grounded strictly in the retrieved material with citations.",\n'
        '  "used_citations": [{"filename": "...", "page_number": 1, "section_heading": "...", "excerpt": "..."}]\n'
        "}"
    )

    ai_json, used_mode = stage_b_generate_json(instruction, relevant_chunks[:4])
    if ai_json is not None:
        suff = bool(ai_json.get("sufficient_material", True))
        expl = str(ai_json.get("explanation") or "")
        raw_cits = ai_json.get("used_citations") or []
        citations: List[CitationOut] = []
        for c in raw_cits:
            try:
                citations.append(
                    CitationOut(
                        filename=str(c["filename"]),
                        page_number=int(c["page_number"]),
                        section_heading=str(c.get("section_heading", "General")),
                        excerpt=str(c.get("excerpt", ""))[:220],
                    )
                )
            except Exception:
                continue
        if not citations and suff:
            citations = [
                CitationOut(
                    filename=ch["filename"],
                    page_number=ch["page_number"],
                    section_heading=ch.get("section_heading", "General"),
                    excerpt=ch["text"][:200].strip() + "...",
                )
                for ch in relevant_chunks[:3]
            ]
        return expl, suff, citations, used_mode, rag_meta

    # Grounded Demo Mode synthesis from relevant chunks
    top_chunks = relevant_chunks[:3]
    citations = [
        CitationOut(
            filename=ch["filename"],
            page_number=ch["page_number"],
            section_heading=ch.get("section_heading", "General"),
            excerpt=ch["text"][:220].strip() + ("..." if len(ch["text"]) > 220 else ""),
        )
        for ch in top_chunks
    ]

    # Pick the most relevant sentences from top chunks
    scored_sents: List[tuple[int, str, Dict[str, Any]]] = []
    for ch in top_chunks:
        for sent in re.split(r"(?<=[.!?])\s+|\n+", ch["text"]):
            s_clean = sent.strip()
            if len(s_clean) < 25 or s_clean.startswith(("#", "---")):
                continue
            s_low = s_clean.lower()
            score = sum(2 for tok in q_tokens if tok in s_low) + sum(1 for tok in topic_tokens if tok in s_low)
            scored_sents.append((score, s_clean, ch))

    scored_sents.sort(key=lambda x: x[0], reverse=True)
    best_sents = []
    seen_txt = set()
    for _, s_clean, ch in scored_sents:
        if s_clean not in seen_txt:
            seen_txt.add(s_clean)
            best_sents.append(f"- {s_clean} [{ch['filename']}, p. {ch['page_number']}]")
        if len(best_sents) >= 4:
            break

    explanation = (
        f"Grounded Explanation for {topic.topic_name} (from your uploaded materials):\n\n"
        + "\n".join(best_sents)
        + f"\n\nSources verified: {', '.join(f'{c.filename} (p. {c.page_number})' for c in citations)}."
    )
    return explanation, True, citations, "demo", rag_meta
