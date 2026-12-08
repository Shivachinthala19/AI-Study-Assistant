import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from models import Topic
from schemas import QuestionEvaluation, QuizQuestion
from services.rag_pipeline import stage_a_retrieve, stage_b_generate_json
from services.vector_store import _local_semantic_embedding


def _cosine_sim(v1: List[float], v2: List[float]) -> float:
    return sum(a * b for a, b in zip(v1, v2))


def _filter_substantive_chunks(chunks: List[Dict[str, Any]], topic_name: str) -> List[Dict[str, Any]]:
    """
    Prefer notes, textbook, and past_paper chunks that actually cover the topic.
    Avoid generating questions solely from a bare syllabus line item.
    """
    non_syllabus = [c for c in chunks if c["document_type"] != "syllabus"]
    candidates = non_syllabus if non_syllabus else chunks

    topic_words = [w for w in re.findall(r"[a-z0-9]+", topic_name.lower()) if len(w) > 2]
    relevant: List[Dict[str, Any]] = []
    for c in candidates:
        haystack = f"{c.get('section_heading', '')} {c['text']}".lower()
        keyword_hits = sum(1 for w in topic_words if w in haystack)
        if keyword_hits > 0 or (c.get("similarity_score", 0.0) >= 0.22 and len(c["text"]) > 120):
            relevant.append(c)

    # Filter out pure syllabus-only chunks if they are too short to ground a quiz
    substantive = [c for c in relevant if not (c["document_type"] == "syllabus" and len(c["text"]) < 250)]
    return substantive


def _extract_factual_sentences(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    facts: List[Dict[str, Any]] = []
    for c in chunks:
        # Split on sentences or key definition/formula lines
        raw_lines = re.split(r"(?<=[.!?])\s+|\n+", c["text"])
        for line in raw_lines:
            clean = line.strip()
            if 35 <= len(clean) <= 240 and not clean.startswith(("#", "---")):
                facts.append(
                    {
                        "sentence": clean,
                        "filename": c["filename"],
                        "page_number": c["page_number"],
                        "section_heading": c.get("section_heading", "General"),
                    }
                )
    return facts


def _build_demo_grounded_questions(
    topic: Topic,
    chunks: List[Dict[str, Any]],
    num_questions: int,
) -> List[QuizQuestion]:
    """
    Grounded Demo Mode question builder:
    Constructs MCQ and short-answer questions strictly from retrieved chunk sentences
    and mapped past-paper content. Never fabricates outside facts.
    """
    facts = _extract_factual_sentences(chunks)
    if not facts:
        return []

    questions: List[QuizQuestion] = []
    used_sentences = set()

    # Prioritize sentences containing definitions, formulas, key rules, or examples
    priority_facts = sorted(
        facts,
        key=lambda f: (
            ("=" in f["sentence"] or ":" in f["sentence"] or "formula" in f["sentence"].lower() or "defined as" in f["sentence"].lower()),
            len(f["sentence"]),
        ),
        reverse=True,
    )

    # Collect distractor phrases from other sentences in the student's retrieved chunks
    all_terms = []
    for f in facts:
        m = re.search(r"(?:is|=|:)\s*([^.;,]{8,65})", f["sentence"])
        if m:
            cand = m.group(1).strip()
            if cand not in all_terms:
                all_terms.append(cand)

    # 1) Try creating grounded MCQs from definition / formula / rule sentences
    for f in priority_facts:
        if len(questions) >= max(1, num_questions - 1):
            break
        sent = f["sentence"]
        if sent in used_sentences:
            continue

        # Pattern A: "<Subject> is/are <definition>" or "<Term>: <explanation>"
        match = re.match(r"^([A-Za-z0-9\s()\-/]{4,55}?)\s+(?:is defined as|is given by|is|equals|=|:)\s+([^.]{12,110})\.?$", sent)
        if not match:
            continue
        stem_subj = match.group(1).strip()
        correct_part = match.group(2).strip()
        if len(correct_part) < 10 or len(stem_subj) < 3:
            continue

        distractors = [t for t in all_terms if t.lower() != correct_part.lower()][:3]
        while len(distractors) < 3:
            fallback_pool = [
                f"Only applies when {topic.topic_name} has zero coefficients",
                f"Cannot be determined from {topic.topic_name} principles",
                f"Produces the inverse of the standard {topic.topic_name} value",
                "Requires an unrelated geometric transformation first",
            ]
            for fb in fallback_pool:
                if fb not in distractors and fb.lower() != correct_part.lower():
                    distractors.append(fb)
                    if len(distractors) == 3:
                        break

        options = [correct_part] + distractors[:3]
        # Deterministic rotation so correct answer isn't always option A
        shift = len(questions) % len(options)
        options = options[shift:] + options[:shift]

        used_sentences.add(sent)
        questions.append(
            QuizQuestion(
                question_id=f"q_{uuid.uuid4().hex[:8]}",
                question_type="mcq",
                question_text=f"According to your study material on {topic.topic_name}, what accurately describes \"{stem_subj}\"?",
                options=options,
                correct_answer=correct_part,
                expected_key_points=[w for w in re.findall(r"[a-z0-9]+", correct_part.lower()) if len(w) > 3][:5],
                topic_name=topic.parent_topic or topic.topic_name,
                subtopic=topic.topic_name if topic.parent_topic else None,
                source_filename=f["filename"],
                page_number=f["page_number"],
                section_heading=f["section_heading"],
            )
        )

    # 2) Fill remaining slots with grounded short-answer diagnostic questions
    for f in priority_facts:
        if len(questions) >= num_questions:
            break
        sent = f["sentence"]
        if sent in used_sentences:
            continue
        used_sentences.add(sent)

        # Build a targeted comprehension prompt grounded in the exact sentence
        keywords = [w for w in re.findall(r"[A-Za-z0-9]+", sent) if len(w) > 4]
        key_points = list(dict.fromkeys([w.lower() for w in keywords]))[:6]
        prompt_focus = sent.split(":")[0].strip() if ":" in sent and len(sent.split(":")[0]) < 60 else topic.topic_name

        questions.append(
            QuizQuestion(
                question_id=f"q_{uuid.uuid4().hex[:8]}",
                question_type="short_answer",
                question_text=f"Based on your notes on {topic.topic_name} ({f['section_heading']}), explain the key rule or concept regarding {prompt_focus}.",
                options=[],
                correct_answer=sent,
                expected_key_points=key_points,
                topic_name=topic.parent_topic or topic.topic_name,
                subtopic=topic.topic_name if topic.parent_topic else None,
                source_filename=f["filename"],
                page_number=f["page_number"],
                section_heading=f["section_heading"],
            )
        )

    return questions[:num_questions]


def generate_diagnostic_quiz(
    student_id: int,
    topic: Topic,
    num_questions: int = 3,
) -> Tuple[bool, Optional[str], List[Dict[str, Any]], List[QuizQuestion], str]:
    """
    Strict 2-stage RAG quiz generation:
    Stage A: Retrieve student-isolated chunks for the topic.
    Stage B: Generate grounded MCQ + short-answer questions ONLY from retrieved chunks.
    """
    # STAGE A: RETRIEVAL
    raw_chunks = stage_a_retrieve(
        student_id=student_id,
        topic_name=topic.topic_name,
        query=f"{topic.parent_topic or ''} {topic.topic_name} concepts formulas examples",
        top_k=6,
    )
    chunks = _filter_substantive_chunks(raw_chunks, topic.topic_name)

    if not chunks:
        return (
            False,
            f"Your uploaded study notes and textbooks do not contain sufficient material on '{topic.topic_name}' to generate grounded questions. Please upload notes or textbook pages covering this topic.",
            raw_chunks,
            [],
            "demo",
        )

    # STAGE B: GENERATION
    instruction = (
        f"Generate {num_questions} diagnostic quiz questions for the topic '{topic.topic_name}' "
        f"(parent: '{topic.parent_topic or 'General'}').\n"
        "Include a mix of 'mcq' (4 options) and 'short_answer' questions.\n"
        "Every question MUST be strictly grounded in the retrieved chunks and include the exact source_filename, "
        "page_number (integer), and section_heading from the chunk used.\n"
        "Return JSON:\n"
        "{\n"
        '  "sufficient_material": true,\n'
        '  "questions": [\n'
        "    {\n"
        '      "question_type": "mcq" | "short_answer",\n'
        '      "question_text": "...",\n'
        '      "options": ["opt1", "opt2", "opt3", "opt4"],\n'
        '      "correct_answer": "...",\n'
        '      "expected_key_points": ["point1", "point2"],\n'
        '      "subtopic": "...",\n'
        '      "source_filename": "...",\n'
        '      "page_number": 1,\n'
        '      "section_heading": "..."\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    ai_json, used_mode = stage_b_generate_json(instruction, chunks)
    if ai_json is not None:
        if ai_json.get("sufficient_material") is False:
            return (
                False,
                ai_json.get("reason") or f"Insufficient source material for '{topic.topic_name}'.",
                chunks,
                [],
                used_mode,
            )
        validated: List[QuizQuestion] = []
        for item in ai_json.get("questions", [])[:num_questions]:
            try:
                q_obj = QuizQuestion(
                    question_id=f"q_{uuid.uuid4().hex[:8]}",
                    question_type=item.get("question_type", "short_answer"),
                    question_text=str(item["question_text"]),
                    options=[str(o) for o in item.get("options", [])],
                    correct_answer=str(item["correct_answer"]),
                    expected_key_points=[str(k) for k in item.get("expected_key_points", [])],
                    topic_name=topic.parent_topic or topic.topic_name,
                    subtopic=item.get("subtopic") or topic.topic_name,
                    source_filename=str(item.get("source_filename") or chunks[0]["filename"]),
                    page_number=int(item.get("page_number") or chunks[0]["page_number"]),
                    section_heading=str(item.get("section_heading") or chunks[0].get("section_heading", "General")),
                )
                validated.append(q_obj)
            except Exception:
                continue
        if validated:
            return True, None, chunks, validated, used_mode

    # Demo / deterministic grounded fallback
    demo_questions = _build_demo_grounded_questions(topic, chunks, num_questions)
    if not demo_questions:
        return (
            False,
            f"Retrieved chunks for '{topic.topic_name}' did not contain enough detailed statements to build diagnostic questions.",
            chunks,
            [],
            "demo",
        )
    return True, None, chunks, demo_questions, "demo"


def evaluate_quiz_answers(
    student_id: int,
    topic: Topic,
    questions: List[QuizQuestion],
    answers_map: Dict[str, str],
) -> Tuple[List[QuestionEvaluation], float, int, str]:
    """
    Evaluates each student answer using:
      - Stage A: retrieved source material for the topic
      - Stage B: structured evaluation (semantic evaluation for short-answer, exact/normalized match for MCQ)
    """
    # STAGE A: RETRIEVAL of grounding evidence
    retrieved_chunks = stage_a_retrieve(
        student_id=student_id,
        topic_name=topic.topic_name,
        query=" ".join(q.question_text for q in questions[:3]),
        top_k=5,
    )

    # STAGE B: Attempt AI structured evaluation if API key is active
    eval_payload = [
        {
            "question_id": q.question_id,
            "question_type": q.question_type,
            "question_text": q.question_text,
            "expected_answer": q.correct_answer,
            "expected_key_points": q.expected_key_points,
            "student_answer": answers_map.get(q.question_id, "").strip(),
            "source_citation": f"{q.source_filename}, Page {q.page_number} ({q.section_heading})",
        }
        for q in questions
    ]

    instruction = (
        "Evaluate each student answer strictly against the retrieved source material and expected answer.\n"
        "For short_answer questions, evaluate SEMANTIC correctness (credit paraphrased accurate explanations, "
        "do not require exact word-for-word match).\n"
        "Return JSON:\n"
        "{\n"
        '  "evaluations": [\n'
        "    {\n"
        '      "question_id": "...",\n'
        '      "is_correct": true | false,\n'
        '      "semantic_score": 0.0 to 1.0,\n'
        '      "explanation": "Clear diagnostic explanation referencing source filename and page number."\n'
        "    }\n"
        "  ]\n"
        "}\n"
        f"SUBMISSION ITEMS:\n{eval_payload}"
    )

    ai_json, used_mode = stage_b_generate_json(instruction, retrieved_chunks)
    ai_evals_by_id: Dict[str, Dict[str, Any]] = {}
    if ai_json and isinstance(ai_json.get("evaluations"), list):
        for ev in ai_json["evaluations"]:
            if "question_id" in ev:
                ai_evals_by_id[str(ev["question_id"])] = ev

    evaluations: List[QuestionEvaluation] = []
    correct_count = 0

    for q in questions:
        student_ans = answers_map.get(q.question_id, "").strip()
        citation = f"{q.source_filename}, Page {q.page_number} ({q.section_heading})"

        if q.question_id in ai_evals_by_id and q.question_type == "short_answer":
            ev = ai_evals_by_id[q.question_id]
            try:
                is_corr = bool(ev.get("is_correct", False))
                sem_score = float(ev.get("semantic_score", 1.0 if is_corr else 0.0))
                explanation = str(ev.get("explanation") or "")
                if is_corr:
                    correct_count += 1
                evaluations.append(
                    QuestionEvaluation(
                        question_id=q.question_id,
                        question_text=q.question_text,
                        question_type=q.question_type,
                        student_answer=student_ans or "(No answer provided)",
                        correct_answer=q.correct_answer,
                        is_correct=is_corr,
                        semantic_score=round(max(0.0, min(1.0, sem_score)), 2),
                        explanation=explanation,
                        source_citation=citation,
                    )
                )
                continue
            except Exception:
                pass

        if q.question_type == "mcq":
            is_corr = student_ans.lower() == q.correct_answer.strip().lower()
            sem_score = 1.0 if is_corr else 0.0
            if is_corr:
                correct_count += 1
                explanation = (
                    f"Correct. Your selection matches the rule documented in {citation}."
                )
            else:
                explanation = (
                    f"Incorrect. You selected '{student_ans or 'nothing'}', whereas {citation} "
                    f"establishes that the correct answer is '{q.correct_answer}'."
                )
            evaluations.append(
                QuestionEvaluation(
                    question_id=q.question_id,
                    question_text=q.question_text,
                    question_type=q.question_type,
                    student_answer=student_ans or "(No answer provided)",
                    correct_answer=q.correct_answer,
                    is_correct=is_corr,
                    semantic_score=sem_score,
                    explanation=explanation,
                    source_citation=citation,
                )
            )
        else:
            # Semantic short-answer evaluation (Demo / local semantic fallback)
            if not student_ans:
                evaluations.append(
                    QuestionEvaluation(
                        question_id=q.question_id,
                        question_text=q.question_text,
                        question_type=q.question_type,
                        student_answer="(No answer provided)",
                        correct_answer=q.correct_answer,
                        is_correct=False,
                        semantic_score=0.0,
                        explanation=f"No answer submitted. Key concept from {citation}: {q.correct_answer}",
                        source_citation=citation,
                    )
                )
                continue

            v_student = _local_semantic_embedding(student_ans)
            v_expected = _local_semantic_embedding(q.correct_answer)
            cos_sim = max(0.0, _cosine_sim(v_student, v_expected))

            ans_lower = student_ans.lower()
            key_pts = [kp.lower() for kp in q.expected_key_points if kp]
            if not key_pts:
                key_pts = [w for w in re.findall(r"[a-z0-9]+", q.correct_answer.lower()) if len(w) > 4][:5]
            matched_pts = [kp for kp in key_pts if kp in ans_lower]
            missing_pts = [kp for kp in key_pts if kp not in ans_lower]
            kp_ratio = len(matched_pts) / len(key_pts) if key_pts else cos_sim

            semantic_score = round(min(1.0, 0.55 * cos_sim + 0.45 * kp_ratio), 2)
            is_corr = semantic_score >= 0.48 or (kp_ratio >= 0.5 and len(student_ans.split()) >= 4)

            if is_corr:
                correct_count += 1
                explanation = (
                    f"Semantically correct (similarity score {int(semantic_score * 100)}%). "
                    f"You captured the core concepts ({', '.join(matched_pts) if matched_pts else 'main principle'}) "
                    f"grounded in {citation}."
                )
            else:
                missing_str = ", ".join(missing_pts[:4]) if missing_pts else "the core relationship"
                explanation = (
                    f"Incomplete or inaccurate (semantic match {int(semantic_score * 100)}%). "
                    f"Your response missed key concepts ({missing_str}). "
                    f"According to {citation}: \"{q.correct_answer}\""
                )

            evaluations.append(
                QuestionEvaluation(
                    question_id=q.question_id,
                    question_text=q.question_text,
                    question_type=q.question_type,
                    student_answer=student_ans,
                    correct_answer=q.correct_answer,
                    is_correct=is_corr,
                    semantic_score=semantic_score,
                    explanation=explanation,
                    source_citation=citation,
                )
            )

    total = len(questions)
    score = round((correct_count / total) * 100.0, 1) if total > 0 else 0.0
    return evaluations, score, correct_count, used_mode if ai_evals_by_id else "demo"
