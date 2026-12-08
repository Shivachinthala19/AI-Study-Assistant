from datetime import datetime
from typing import Dict, List
from sqlalchemy.orm import Session

from models import GapReportItem, QuizAttempt, Topic


def _importance_label(weightage: float, frequency: int) -> str:
    if weightage >= 0.65 or frequency >= 3:
        return "High"
    if weightage >= 0.35 or frequency == 2:
        return "Medium"
    return "Low"


def _build_evidence_based_diagnosis(
    topic: Topic,
    attempts: List[QuizAttempt],
    accuracy: float | None,
    correct_count: int,
    incorrect_count: int,
    category: str,
    importance_label: str,
) -> tuple[str, str]:
    materials_str = (
        ", ".join((topic.related_materials or [])[:2])
        if topic.related_materials
        else f"uploaded materials on {topic.topic_name}"
    )

    if not attempts:
        if topic.exam_weightage >= 0.5 or topic.exam_frequency >= 2:
            diagnosis = (
                f"Not yet attempted, but {topic.topic_name} appeared {topic.exam_frequency} time(s) "
                f"in past examination papers ({importance_label} exam weightage: {int(topic.exam_weightage * 100)}%). "
                f"Unverified high-weightage topics pose an immediate exam risk."
            )
            recommendation = (
                f"Take a diagnostic quiz on {topic.topic_name} immediately after reviewing {materials_str}."
            )
        else:
            diagnosis = (
                f"No diagnostic quiz attempts recorded yet for {topic.topic_name} "
                f"(past-paper frequency: {topic.exam_frequency})."
            )
            recommendation = (
                f"Complete an initial 3-question diagnostic check on {topic.topic_name} using {materials_str}."
            )
        return diagnosis, recommendation

    # Inspect actual incorrect evaluations from the student's quiz attempts
    missed_details: List[str] = []
    cited_sources: List[str] = []
    for att in attempts:
        for ev in att.evaluations or []:
            if not ev.get("is_correct", False):
                q_txt = str(ev.get("question_text", "")).strip()
                cit = str(ev.get("source_citation", "")).strip()
                if q_txt:
                    missed_details.append(q_txt[:110])
                if cit and cit not in cited_sources:
                    cited_sources.append(cit)

    source_ref = "; ".join(cited_sources[:2]) if cited_sources else materials_str
    latest_score = attempts[-1].score

    if category == "Weak":
        sample_miss = f" Missed concepts included: \"{missed_details[0]}...\"" if missed_details else ""
        diagnosis = (
            f"Classified as Weak with {accuracy:.1f}% cumulative accuracy "
            f"({correct_count} correct, {incorrect_count} incorrect across {len(attempts)} attempt(s); "
            f"latest score: {latest_score:.1f}%).{sample_miss}"
        )
        recommendation = (
            f"Re-study {source_ref}, review the exact solution steps for missed questions, "
            f"and retest {topic.topic_name} until accuracy reaches at least 80%."
        )
    elif category == "Medium":
        sample_miss = f" Remaining gap observed on: \"{missed_details[0]}...\"" if missed_details else ""
        diagnosis = (
            f"Classified as Medium with {accuracy:.1f}% cumulative accuracy "
            f"({correct_count} correct, {incorrect_count} incorrect across {len(attempts)} attempt(s); "
            f"latest score: {latest_score:.1f}%). Understanding is partial and inconsistent under exam conditions.{sample_miss}"
        )
        recommendation = (
            f"Targeted practice on weak sub-concepts in {source_ref}, "
            f"focusing on past-paper style problems, then retake the diagnostic quiz."
        )
    else:
        diagnosis = (
            f"Classified as Strong with {accuracy:.1f}% accuracy "
            f"({correct_count} correct, {incorrect_count} incorrect across {len(attempts)} attempt(s); "
            f"latest score: {latest_score:.1f}%). Student demonstrates consistent mastery of {topic.topic_name}."
        )
        recommendation = (
            f"Schedule brief spaced-repetition maintenance review using {materials_str} "
            f"while prioritizing weaker high-weightage topics."
        )

    return diagnosis, recommendation


def recalculate_gap_report(db: Session, student_id: int) -> List[GapReportItem]:
    """
    Recomputes the student's Gap Report from actual Topic records and QuizAttempts.
    """
    topics = db.query(Topic).filter(Topic.user_id == student_id).all()
    subtopics = [t for t in topics if t.level == "subtopic"]
    topic_nodes = [t for t in topics if t.level == "topic"]
    assessable_topics = subtopics if subtopics else topic_nodes

    # Clear previous gap report rows for clean deterministic rebuild
    db.query(GapReportItem).filter(GapReportItem.user_id == student_id).delete()
    db.flush()

    if not assessable_topics:
        db.commit()
        return []

    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == student_id)
        .order_by(QuizAttempt.attempt_date.asc())
        .all()
    )
    attempts_by_topic: Dict[int, List[QuizAttempt]] = {}
    for att in attempts:
        if att.topic_id is not None:
            attempts_by_topic.setdefault(att.topic_id, []).append(att)

    items: List[GapReportItem] = []
    for topic in assessable_topics:
        t_attempts = attempts_by_topic.get(topic.id, [])
        imp_label = _importance_label(topic.exam_weightage, topic.exam_frequency)

        if not t_attempts:
            accuracy = None
            correct_count = 0
            incorrect_count = 0
            # Highlight high-weightage unattempted topics as needing attention
            needs_attention = topic.exam_weightage >= 0.5 or topic.exam_frequency >= 2
            category = "Weak" if needs_attention else "Unattempted"
        else:
            correct_count = sum(a.correct_count for a in t_attempts)
            total_q = sum(a.total_questions for a in t_attempts)
            incorrect_count = max(0, total_q - correct_count)
            accuracy = round((correct_count / total_q) * 100.0, 1) if total_q > 0 else 0.0
            if accuracy < 50.0:
                category = "Weak"
                needs_attention = True
            elif accuracy < 80.0:
                category = "Medium"
                needs_attention = True
            else:
                category = "Strong"
                needs_attention = False

        diagnosis, recommendation = _build_evidence_based_diagnosis(
            topic=topic,
            attempts=t_attempts,
            accuracy=accuracy,
            correct_count=correct_count,
            incorrect_count=incorrect_count,
            category=category,
            importance_label=imp_label,
        )

        row = GapReportItem(
            user_id=student_id,
            topic_id=topic.id,
            topic_name=topic.topic_name,
            accuracy=accuracy,
            correct_count=correct_count,
            incorrect_count=incorrect_count,
            attempt_count=len(t_attempts),
            category=category,
            exam_importance=topic.exam_weightage,
            exam_importance_label=imp_label,
            needs_attention=needs_attention,
            diagnosis=diagnosis,
            recommendation=recommendation,
            updated_at=datetime.utcnow(),
        )
        db.add(row)
        items.append(row)

    db.commit()
    for row in items:
        db.refresh(row)

    # Sort Weak first (highest exam importance first), then Medium, Unattempted, Strong
    order = {"Weak": 0, "Medium": 1, "Unattempted": 2, "Strong": 3}
    items.sort(key=lambda r: (order.get(r.category, 4), -r.exam_importance, r.accuracy if r.accuracy is not None else -1))
    return items
