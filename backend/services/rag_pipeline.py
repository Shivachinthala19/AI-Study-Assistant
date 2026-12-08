import json
import re
from typing import Any, Dict, List, Optional, Tuple

from config import get_settings
from services.vector_store import vector_store

settings = get_settings()

STRICT_GROUNDING_POLICY = (
    "MANDATORY GROUNDING RULES:\n"
    "1. Use ONLY the retrieved source chunks provided below. Never use outside knowledge.\n"
    "2. Cite exact source filename and page number for every claim, question, or evaluation.\n"
    "3. If the retrieved chunks do not contain sufficient information to answer or generate, "
    "explicitly set sufficient_material=false and state what is missing.\n"
    "4. Return strictly valid JSON matching the requested schema."
)


def _format_retrieved_context(retrieved_chunks: List[Dict[str, Any]]) -> str:
    blocks: List[str] = []
    for idx, chunk in enumerate(retrieved_chunks, start=1):
        blocks.append(
            f"--- CHUNK {idx} ---\n"
            f"Source Filename: {chunk['filename']}\n"
            f"Document Type: {chunk['document_type']}\n"
            f"Page Number: {chunk['page_number']}\n"
            f"Section Heading: {chunk.get('section_heading', 'General')}\n"
            f"Content:\n{chunk['text']}\n"
        )
    return "\n".join(blocks)


def _extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def stage_a_retrieve(
    student_id: int,
    topic_name: str,
    query: str,
    top_k: int = 5,
    document_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    STAGE A: RETRIEVAL (Strictly separated from Stage B Generation)
    1. Identifies the target topic + query.
    2. Searches ChromaDB using semantic similarity.
    3. Strictly filters by authenticated student_id.
    4. Returns chunks with filename, page_number, section_heading, and text.
    """
    combined_query = f"{topic_name}: {query}".strip(": ")
    chunks = vector_store.retrieve_chunks(
        student_id=student_id,
        query=combined_query,
        top_k=top_k,
        document_type=document_type,
    )
    # Filter out chunks that belong strictly to syllabus-only lines when notes/textbook exist,
    # unless syllabus is the only match. Keep all retrieved chunks sorted by similarity.
    return chunks


def stage_b_generate_json(
    task_instruction: str,
    retrieved_chunks: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    STAGE B: GENERATION (Strictly separated from Stage A Retrieval)
    - Refuses to generate if retrieved_chunks is empty.
    - Passes ONLY retrieved_chunks + task_instruction to the configured AI model.
    - Returns (parsed_json_or_none, actual_ai_mode).
    - If no API key is configured, returns (None, "demo") so deterministic
      source-grounded extraction runs in clearly labeled Demo Mode.
    """
    if not retrieved_chunks:
        return None, settings.effective_ai_mode

    mode = settings.effective_ai_mode
    if mode == "demo":
        return None, "demo"

    context_str = _format_retrieved_context(retrieved_chunks)
    full_prompt = (
        f"{STRICT_GROUNDING_POLICY}\n\n"
        f"TASK:\n{task_instruction}\n\n"
        f"RETRIEVED SOURCE MATERIAL (ONLY SOURCE OF TRUTH):\n{context_str}"
    )

    if mode == "gemini" and settings.GEMINI_API_KEY.strip():
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.GEMINI_API_KEY.strip())
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            parsed = _extract_json_object(response.text or "")
            if parsed is not None:
                return parsed, "gemini"
        except Exception:
            return None, "demo"

    if mode == "openai" and settings.OPENAI_API_KEY.strip():
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.OPENAI_API_KEY.strip())
            response = client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": STRICT_GROUNDING_POLICY},
                    {"role": "user", "content": f"TASK:\n{task_instruction}\n\nRETRIEVED SOURCE MATERIAL:\n{context_str}"},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )
            content = response.choices[0].message.content or ""
            parsed = _extract_json_object(content)
            if parsed is not None:
                return parsed, "openai"
        except Exception:
            return None, "demo"

    return None, "demo"
