import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from models import Document, Topic
from services.rag_pipeline import stage_b_generate_json
from services.vector_store import _local_semantic_embedding, vector_store


def _cosine_sim(v1: List[float], v2: List[float]) -> float:
    return sum(a * b for a, b in zip(v1, v2))


def _parse_syllabus_deterministically(syllabus_chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deterministic syllabus parser grounded strictly in the uploaded syllabus text.
    Extracts Subject -> Topic -> Subtopic without inventing any topics.
    """
    full_lines: List[str] = []
    seen_chunks = set()
    for ch in syllabus_chunks:
        key = (ch["document_id"], ch["page_number"], ch["chunk_id"])
        if key in seen_chunks:
            continue
        seen_chunks.add(key)
        full_lines.extend(ch["text"].splitlines())

    tree: List[Dict[str, Any]] = []
    current_subject: Optional[Dict[str, Any]] = None
    current_topic: Optional[Dict[str, Any]] = None

    def ensure_subject(name: str) -> Dict[str, Any]:
        nonlocal current_subject, current_topic
        for s in tree:
            if s["topic_name"].lower() == name.lower():
                current_subject = s
                return s
        subj = {"topic_name": name, "level": "subject", "children": []}
        tree.append(subj)
        current_subject = subj
        current_topic = None
        return subj

    def ensure_topic(name: str) -> Dict[str, Any]:
        nonlocal current_subject, current_topic
        if current_subject is None:
            ensure_subject("General Syllabus")
        for t in current_subject["children"]:
            if t["topic_name"].lower() == name.lower():
                current_topic = t
                return t
        top = {"topic_name": name, "level": "topic", "children": []}
        current_subject["children"].append(top)
        current_topic = top
        return top

    def add_subtopic(name: str):
        if current_topic is None:
            ensure_topic(name)
            return
        for st in current_topic["children"]:
            if st["topic_name"].lower() == name.lower():
                return
        current_topic["children"].append({"topic_name": name, "level": "subtopic", "children": []})

    for raw_line in full_lines:
        line = raw_line.strip()
        if not line:
            continue

        # Explicit Subject markers
        subj_match = re.match(r"^(?:Subject|Course|Discipline)\s*:\s*(.+)$", line, re.IGNORECASE)
        if subj_match:
            ensure_subject(subj_match.group(1).strip())
            continue

        # Markdown H1
        if re.match(r"^#\s+([^#].+)$", line):
            name = re.sub(r"^#\s+", "", line).strip()
            name = re.sub(r"^(?:Subject|Course)\s*:\s*", "", name, flags=re.IGNORECASE).strip()
            ensure_subject(name)
            continue

        # Markdown H2 or Unit/Module/Chapter/Topic:
        if re.match(r"^##\s+([^#].+)$", line):
            name = re.sub(r"^##\s+", "", line).strip()
            ensure_topic(name)
            continue

        unit_match = re.match(
            r"^(?:Unit|Module|Chapter|Topic|Section)\s+[A-Za-z0-9IVX]+[:.\-\s]+(.+)$",
            line,
            re.IGNORECASE,
        )
        if unit_match:
            ensure_topic(unit_match.group(1).strip())
            continue

        # Numbered subtopic e.g. 1.1 Linear Equations
        sub_num_match = re.match(r"^\d+\.\d+(?:\.\d+)?[\s.)\-]+(.+)$", line)
        if sub_num_match:
            name = sub_num_match.group(1).strip().rstrip(".")
            if len(name) <= 100:
                add_subtopic(name)
            continue

        # Numbered topic e.g. 1. Algebra or 1) Algebra
        top_num_match = re.match(r"^\d+[\s.)\-]+([A-Z][A-Za-z0-9\s,&'()\-/]{1,90})$", line)
        if top_num_match:
            name = top_num_match.group(1).strip().rstrip(".")
            ensure_topic(name)
            continue

        # Bullet subtopic e.g. - Linear Equations or * Quadratic Equations
        bullet_match = re.match(r"^(?:[-*•])\s+(.+)$", line)
        if bullet_match:
            content = bullet_match.group(1).strip()
            # Split comma-separated subtopics if short list after colon e.g. "Subtopics: A, B"
            if content.lower().startswith("subtopics:"):
                rest = content.split(":", 1)[1]
                for part in rest.split(","):
                    p = part.strip().rstrip(".")
                    if p:
                        add_subtopic(p)
            elif len(content) <= 95:
                # Strip trailing descriptions after colon if very long
                clean = content.split(":")[0].strip() if ":" in content and len(content.split(":")[0]) <= 55 else content
                add_subtopic(clean.rstrip("."))
            continue

        # Markdown H3
        if re.match(r"^###\s+(.+)$", line):
            add_subtopic(re.sub(r"^###\s+", "", line).strip())
            continue

    # Clean empty dummy General Syllabus if real subjects exist
    tree = [s for s in tree if s["children"] or s["topic_name"] != "General Syllabus"]
    return tree


def _extract_past_paper_questions(past_chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    questions: List[Dict[str, Any]] = []
    q_pattern = re.compile(r"^(?:Q(?:uestion)?\s*\d+|\d+\s*[.)])\s*(.+)$", re.IGNORECASE)
    marks_pattern = re.compile(r"\[(\d+)\s*(?:marks?|pts?)\]|\((\d+)\s*(?:marks?|pts?)\)", re.IGNORECASE)

    for chunk in past_chunks:
        lines = chunk["text"].splitlines()
        current_q: Optional[str] = None
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            m = q_pattern.match(stripped)
            if m:
                if current_q:
                    marks_m = marks_pattern.search(current_q)
                    marks = int(marks_m.group(1) or marks_m.group(2)) if marks_m else None
                    questions.append(
                        {
                            "question": current_q,
                            "source_filename": chunk["filename"],
                            "page_number": chunk["page_number"],
                            "marks": marks,
                        }
                    )
                current_q = stripped
            elif current_q and not stripped.startswith(("---", "Section", "PART", "Exam")):
                # Append continuation line if short
                if len(current_q) < 280:
                    current_q = f"{current_q} {stripped}"

        if current_q:
            marks_m = marks_pattern.search(current_q)
            marks = int(marks_m.group(1) or marks_m.group(2)) if marks_m else None
            questions.append(
                {
                    "question": current_q,
                    "source_filename": chunk["filename"],
                    "page_number": chunk["page_number"],
                    "marks": marks,
                }
            )

    # Deduplicate overlapping chunk captures
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for q in questions:
        norm = re.sub(r"\s+", " ", q["question"].lower())[:80]
        if norm not in seen:
            seen.add(norm)
            deduped.append(q)
    return deduped


def _match_text_to_topic(text: str, candidate_topics: List[Topic]) -> Optional[Topic]:
    if not candidate_topics:
        return None
    q_vec = _local_semantic_embedding(text)
    text_lower = text.lower()
    best_topic: Optional[Topic] = None
    best_score = -1.0

    for t in candidate_topics:
        t_label = f"{t.parent_topic or ''} {t.topic_name}".strip()
        t_vec = _local_semantic_embedding(t_label)
        sim = _cosine_sim(q_vec, t_vec)
        # Boost for direct keyword hits
        keywords = [w for w in re.findall(r"[a-z0-9]+", t.topic_name.lower()) if len(w) > 2]
        kw_hits = sum(1 for kw in keywords if kw in text_lower)
        score = sim + 0.25 * kw_hits
        if score > best_score:
            best_score = score
            best_topic = t

    return best_topic if best_score > 0.08 else None


def extract_and_map_topics(db: Session, student_id: int) -> Tuple[List[Topic], int, str, str]:
    """
    Extracts syllabus topics from uploaded syllabus documents (Stage A retrieve -> Stage B parse),
    maps notes/textbook materials and past-paper questions to topics, and computes frequency & weightage.
    Never invents topics or weightage when uploaded material does not support them.
    """
    syllabus_chunks = vector_store.get_student_chunks(student_id=student_id, document_type="syllabus")
    if not syllabus_chunks:
        return [], 0, "demo", "No uploaded syllabus found. Please upload a syllabus document first."

    # Clear existing topics for a clean rebuild from current uploaded materials
    db.query(Topic).filter(Topic.user_id == student_id).delete()
    db.flush()

    ai_mode = "demo"
    parsed_tree: Optional[List[Dict[str, Any]]] = None

    # Attempt Stage B structured extraction if an AI key is configured
    instruction = (
        "Extract ONLY the explicit syllabus hierarchy from the retrieved syllabus chunks.\n"
        "Do NOT invent any subjects, topics, or subtopics that are not present in the syllabus.\n"
        "Return JSON with schema:\n"
        '{"subjects": [{"topic_name": "...", "topics": [{"topic_name": "...", "subtopics": ["..."]}]}]}'
    )
    ai_json, used_mode = stage_b_generate_json(instruction, syllabus_chunks[:12])
    if ai_json and isinstance(ai_json.get("subjects"), list):
        ai_mode = used_mode
        parsed_tree = []
        for s in ai_json["subjects"]:
            s_name = str(s.get("topic_name", "")).strip()
            if not s_name:
                continue
            s_node = {"topic_name": s_name, "level": "subject", "children": []}
            for t in s.get("topics", []):
                t_name = str(t.get("topic_name", "")).strip()
                if not t_name:
                    continue
                t_node = {"topic_name": t_name, "level": "topic", "children": []}
                for st_name in t.get("subtopics", []):
                    st_clean = str(st_name).strip()
                    if st_clean:
                        t_node["children"].append({"topic_name": st_clean, "level": "subtopic", "children": []})
                s_node["children"].append(t_node)
            parsed_tree.append(s_node)

    if not parsed_tree:
        parsed_tree = _parse_syllabus_deterministically(syllabus_chunks)
        ai_mode = "demo"

    if not parsed_tree:
        db.commit()
        return [], 0, ai_mode, "Uploaded syllabus did not contain recognizable topics or headings."

    # Find source syllabus doc id
    syllabus_doc = (
        db.query(Document)
        .filter(Document.user_id == student_id, Document.document_type == "syllabus")
        .order_by(Document.uploaded_at.desc())
        .first()
    )
    source_doc_id = syllabus_doc.id if syllabus_doc else None

    created_topics: List[Topic] = []
    for subj in parsed_tree:
        subj_row = Topic(
            user_id=student_id,
            topic_name=subj["topic_name"],
            parent_topic=None,
            parent_id=None,
            level="subject",
            exam_frequency=0,
            exam_weightage=0.0,
            related_materials=[],
            past_paper_questions=[],
            source_document_id=source_doc_id,
        )
        db.add(subj_row)
        db.flush()
        created_topics.append(subj_row)

        for top in subj.get("children", []):
            top_row = Topic(
                user_id=student_id,
                topic_name=top["topic_name"],
                parent_topic=subj_row.topic_name,
                parent_id=subj_row.id,
                level="topic",
                exam_frequency=0,
                exam_weightage=0.0,
                related_materials=[],
                past_paper_questions=[],
                source_document_id=source_doc_id,
            )
            db.add(top_row)
            db.flush()
            created_topics.append(top_row)

            for sub in top.get("children", []):
                sub_row = Topic(
                    user_id=student_id,
                    topic_name=sub["topic_name"],
                    parent_topic=top_row.topic_name,
                    parent_id=top_row.id,
                    level="subtopic",
                    exam_frequency=0,
                    exam_weightage=0.0,
                    related_materials=[],
                    past_paper_questions=[],
                    source_document_id=source_doc_id,
                )
                db.add(sub_row)
                db.flush()
                created_topics.append(sub_row)

    # Candidate quiz/leaf topics (prefer subtopics; fallback to topics without subtopics)
    subtopics = [t for t in created_topics if t.level == "subtopic"]
    topic_nodes = [t for t in created_topics if t.level == "topic"]
    match_candidates = subtopics if subtopics else topic_nodes

    # Map related study materials (notes & textbook) using Stage A retrieval per topic
    material_chunks = (
        vector_store.get_student_chunks(student_id=student_id, document_type="notes")
        + vector_store.get_student_chunks(student_id=student_id, document_type="textbook")
    )
    for t in match_candidates:
        rel_set: List[str] = []
        t_keywords = [w for w in re.findall(r"[a-z0-9]+", t.topic_name.lower()) if len(w) > 2]
        t_vec = _local_semantic_embedding(f"{t.parent_topic or ''} {t.topic_name}")
        for ch in material_chunks:
            ch_text_lower = f"{ch.get('section_heading', '')} {ch['text']}".lower()
            kw_hit = any(kw in ch_text_lower for kw in t_keywords)
            sim = _cosine_sim(t_vec, _local_semantic_embedding(ch["text"]))
            if kw_hit or sim > 0.25:
                ref = f"{ch['filename']} (p. {ch['page_number']}, {ch.get('section_heading', 'General')})"
                if ref not in rel_set:
                    rel_set.append(ref)
        t.related_materials = rel_set[:6]

    # Map past-paper questions strictly from uploaded past_paper documents
    past_chunks = vector_store.get_student_chunks(student_id=student_id, document_type="past_paper")
    past_questions = _extract_past_paper_questions(past_chunks)
    mapped_count = 0

    for pq in past_questions:
        matched = _match_text_to_topic(pq["question"], match_candidates)
        if matched:
            mapped_count += 1
            current_pqs = list(matched.past_paper_questions or [])
            current_pqs.append(pq)
            matched.past_paper_questions = current_pqs
            matched.exam_frequency = len(current_pqs)

    # Propagate frequency up from subtopics -> topics -> subjects and calculate normalized weightage
    by_id = {t.id: t for t in created_topics}
    for t in topic_nodes:
        child_subs = [s for s in subtopics if s.parent_id == t.id]
        if child_subs:
            t.exam_frequency = sum(s.exam_frequency for s in child_subs)
            combined_mats: List[str] = []
            for s in child_subs:
                for m in (s.related_materials or []):
                    if m not in combined_mats:
                        combined_mats.append(m)
            t.related_materials = combined_mats[:8]
            combined_pqs: List[Dict[str, Any]] = []
            for s in child_subs:
                combined_pqs.extend(s.past_paper_questions or [])
            t.past_paper_questions = combined_pqs

    subjects = [t for t in created_topics if t.level == "subject"]
    for s in subjects:
        child_tops = [t for t in topic_nodes if t.parent_id == s.id]
        s.exam_frequency = sum(t.exam_frequency for t in child_tops)

    # Weightage calculation: strictly proportional to actual past-paper frequency (0.0 if no past papers)
    total_freq = sum(t.exam_frequency for t in match_candidates)
    if total_freq > 0:
        max_freq = max(t.exam_frequency for t in match_candidates) or 1
        for t in created_topics:
            if t.level in ("subtopic", "topic"):
                # Normalized 0.0 - 1.0 relative to max observed topic frequency
                base_div = max(t.exam_frequency for t in topic_nodes) if t.level == "topic" else max_freq
                t.exam_weightage = round(min(1.0, t.exam_frequency / max(base_div, 1)), 2)
            elif t.level == "subject":
                max_subj = max((sub.exam_frequency for sub in subjects), default=1) or 1
                t.exam_weightage = round(min(1.0, t.exam_frequency / max_subj), 2)

    db.commit()
    return created_topics, mapped_count, ai_mode, f"Extracted {len(created_topics)} topic nodes and mapped {mapped_count} past-paper questions."


def build_topic_tree_response(topics: List[Topic]) -> List[Dict[str, Any]]:
    nodes: Dict[int, Dict[str, Any]] = {}
    for t in topics:
        nodes[t.id] = {
            "id": t.id,
            "topic_name": t.topic_name,
            "parent_topic": t.parent_topic,
            "parent_id": t.parent_id,
            "level": t.level,
            "exam_frequency": t.exam_frequency,
            "exam_weightage": t.exam_weightage,
            "related_materials": t.related_materials or [],
            "past_paper_questions": t.past_paper_questions or [],
            "children": [],
        }

    roots: List[Dict[str, Any]] = []
    for t in topics:
        node = nodes[t.id]
        if t.parent_id and t.parent_id in nodes:
            nodes[t.parent_id]["children"].append(node)
        else:
            roots.append(node)
    return roots
