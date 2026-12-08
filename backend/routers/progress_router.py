from typing import Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import get_current_user
from config import get_settings
from database import get_db
from models import Document, GapReportItem, QuizAttempt, RevisionPlanItem, Topic, User
from schemas import (
    DashboardSummaryResponse,
    ProgressDashboardResponse,
    ProgressPoint,
    QuestionEvaluation,
    QuizAttemptOut,
    RevisionPlanItemOut,
    TopicAccuracyChange,
    UserOut,
)
from services.gap_analyzer import recalculate_gap_report

router = APIRouter(prefix="/api/progress", tags=["Progress & Dashboard"])
settings = get_settings()


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gap_items = (
        db.query(GapReportItem)
        .filter(GapReportItem.user_id == current_user.id)
        .all()
    )
    if not gap_items:
        has_topics = db.query(Topic).filter(Topic.user_id == current_user.id).count() > 0
        if has_topics:
            gap_items = recalculate_gap_report(db, current_user.id)

    total_topics = len(gap_items)
    topics_requiring_improvement = sum(
        1 for g in gap_items if g.category in ("Weak", "Medium") or g.needs_attention
    )
    topics_mastered = sum(1 for g in gap_items if g.category == "Strong")

    attempted_gaps = [g for g in gap_items if g.accuracy is not None]
    overall_score = (
        round(sum(g.accuracy for g in attempted_gaps) / len(attempted_gaps), 1)
        if attempted_gaps
        else 0.0
    )

    all_rev = (
        db.query(RevisionPlanItem)
        .filter(RevisionPlanItem.user_id == current_user.id)
        .order_by(RevisionPlanItem.day_number.asc(), RevisionPlanItem.priority.desc())
        .all()
    )
    completed_rev = sum(1 for r in all_rev if r.completion_status == "completed")
    study_progress = (
        round((completed_rev / len(all_rev)) * 100.0, 1)
        if all_rev
        else (round((topics_mastered / total_topics) * 100.0, 1) if total_topics else 0.0)
    )

    upcoming_tasks = [r for r in all_rev if r.completion_status != "completed"][:5]

    recent_attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.attempt_date.desc())
        .limit(5)
        .all()
    )

    docs_count = db.query(Document).filter(Document.user_id == current_user.id).count()

    return DashboardSummaryResponse(
        student=UserOut.model_validate(current_user),
        ai_mode=settings.effective_ai_mode,
        total_topics=total_topics,
        topics_requiring_improvement=topics_requiring_improvement,
        topics_mastered=topics_mastered,
        overall_diagnostic_score=overall_score,
        study_progress_percent=study_progress,
        documents_count=docs_count,
        upcoming_revision_tasks=[RevisionPlanItemOut.model_validate(r) for r in upcoming_tasks],
        recent_quiz_attempts=[
            QuizAttemptOut(
                id=a.id,
                topic_id=a.topic_id,
                topic_name=a.topic_name,
                score=a.score,
                correct_count=a.correct_count,
                total_questions=a.total_questions,
                ai_mode=a.ai_mode,
                attempt_date=a.attempt_date,
                evaluations=[QuestionEvaluation(**ev) for ev in (a.evaluations or [])],
                questions=a.questions or [],
                student_answers=a.student_answers or [],
            )
            for a in recent_attempts
        ],
    )


@router.get("/dashboard", response_model=ProgressDashboardResponse)
def get_progress_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts_asc = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.attempt_date.asc(), QuizAttempt.id.asc())
        .all()
    )

    gaps = {
        g.topic_name: g
        for g in db.query(GapReportItem).filter(GapReportItem.user_id == current_user.id).all()
    }

    timeline: List[ProgressPoint] = []
    by_topic: Dict[str, List[QuizAttempt]] = {}
    for idx, att in enumerate(attempts_asc, start=1):
        timeline.append(
            ProgressPoint(
                attempt_id=att.id,
                attempt_label=f"#{idx} {att.topic_name[:16]}",
                topic_name=att.topic_name,
                score=att.score,
                attempt_date=att.attempt_date,
            )
        )
        by_topic.setdefault(att.topic_name, []).append(att)

    topic_changes: List[TopicAccuracyChange] = []
    weak_improved: List[TopicAccuracyChange] = []
    remaining_weak: List[TopicAccuracyChange] = []
    became_strong: List[TopicAccuracyChange] = []

    for topic_name, t_atts in by_topic.items():
        first_acc = t_atts[0].score
        latest_acc = t_atts[-1].score
        delta = round(latest_acc - first_acc, 1)
        gap = gaps.get(topic_name)
        current_cat = gap.category if gap else ("Strong" if latest_acc >= 80 else "Medium" if latest_acc >= 50 else "Weak")
        trend = "improved" if delta > 0 else "declined" if delta < 0 else "unchanged"

        item = TopicAccuracyChange(
            topic_id=t_atts[-1].topic_id,
            topic_name=topic_name,
            first_accuracy=first_acc,
            latest_accuracy=latest_acc,
            delta=delta,
            attempt_count=len(t_atts),
            current_category=current_cat,
            trend=trend,
        )
        topic_changes.append(item)

        if first_acc < 50.0 and latest_acc > first_acc:
            weak_improved.append(item)
        if current_cat == "Weak":
            remaining_weak.append(item)
        if latest_acc >= 80.0 and (first_acc < 80.0 or current_cat == "Strong"):
            became_strong.append(item)

    overall_initial = attempts_asc[0].score if attempts_asc else 0.0
    overall_latest = (
        round(sum(tc.latest_accuracy for tc in topic_changes) / len(topic_changes), 1)
        if topic_changes
        else 0.0
    )
    overall_delta = round(overall_latest - overall_initial, 1) if attempts_asc else 0.0

    attempts_desc = list(reversed(attempts_asc))
    return ProgressDashboardResponse(
        overall_score_latest=overall_latest,
        overall_score_initial=overall_initial,
        overall_improvement=overall_delta,
        total_attempts=len(attempts_asc),
        weak_improved=weak_improved,
        remaining_weak=remaining_weak,
        became_strong=became_strong,
        topic_changes=topic_changes,
        timeline=timeline,
        attempts=[
            QuizAttemptOut(
                id=a.id,
                topic_id=a.topic_id,
                topic_name=a.topic_name,
                score=a.score,
                correct_count=a.correct_count,
                total_questions=a.total_questions,
                ai_mode=a.ai_mode,
                attempt_date=a.attempt_date,
                evaluations=[QuestionEvaluation(**ev) for ev in (a.evaluations or [])],
                questions=a.questions or [],
                student_answers=a.student_answers or [],
            )
            for a in attempts_desc
        ],
    )
