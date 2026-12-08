from datetime import date, timedelta
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from models import GapReportItem, RevisionPlanConfig, RevisionPlanItem, Topic
from services.gap_analyzer import recalculate_gap_report


def generate_adaptive_revision_plan(
    db: Session,
    student_id: int,
    days_remaining: Optional[int] = None,
    daily_hours: Optional[float] = None,
    start_date: Optional[date] = None,
) -> tuple[RevisionPlanConfig, List[RevisionPlanItem]]:
    """
    Generates or adaptively regenerates the student's revision schedule.
    Uses Priority = (1 - Accuracy) * Exam Weightage, strictly respects daily_hours,
    reduces duration for Strong/mastered topics, and allocates more time to Weak topics.
    """
    config = db.query(RevisionPlanConfig).filter(RevisionPlanConfig.user_id == student_id).first()
    if config is None:
        config = RevisionPlanConfig(
            user_id=student_id,
            days_remaining=days_remaining or 7,
            daily_hours=daily_hours or 2.0,
            start_date=start_date or date.today(),
        )
        db.add(config)
        db.flush()
    else:
        if days_remaining is not None:
            config.days_remaining = days_remaining
        if daily_hours is not None:
            config.daily_hours = daily_hours
        if start_date is not None:
            config.start_date = start_date
        db.flush()

    # Ensure gap report is fresh before planning
    gap_items = recalculate_gap_report(db, student_id)
    topics_by_id: Dict[int, Topic] = {
        t.id: t for t in db.query(Topic).filter(Topic.user_id == student_id).all()
    }

    # Clear existing pending/previous revision plan items and regenerate adaptively
    db.query(RevisionPlanItem).filter(RevisionPlanItem.user_id == student_id).delete()
    db.flush()

    if not gap_items:
        db.commit()
        return config, []

    # Compute priority = (1 - Accuracy) * Exam Weightage
    # Tier order: Weak (high -> low importance) > Medium > Unattempted > Strong maintenance
    tier_rank = {"Weak": 0, "Medium": 1, "Unattempted": 2, "Strong": 3}

    scored_topics = []
    for g in gap_items:
        acc_ratio = (g.accuracy / 100.0) if g.accuracy is not None else 0.0
        # Use observed exam weightage; apply tiny baseline (0.1) only if weightage is 0 so weak topics still schedule
        eff_weight = g.exam_importance if g.exam_importance > 0 else 0.1
        priority = round((1.0 - acc_ratio) * eff_weight, 4)

        # Adaptive duration allocation per session
        if g.category == "Weak":
            target_hours = min(config.daily_hours, 1.5 if g.exam_importance >= 0.5 else 1.0)
        elif g.category == "Medium":
            target_hours = min(config.daily_hours, 1.0)
        elif g.category == "Unattempted":
            target_hours = min(config.daily_hours, 1.0 if g.exam_importance >= 0.5 else 0.75)
        else:  # Strong -> reduced maintenance time
            target_hours = min(config.daily_hours, 0.5)

        scored_topics.append((tier_rank.get(g.category, 4), -priority, -g.exam_importance, g, priority, round(target_hours, 2)))

    scored_topics.sort(key=lambda x: (x[0], x[1], x[2]))

    # Schedule across days_remaining without ever exceeding daily_hours per day
    day_remaining_cap = [float(config.daily_hours) for _ in range(config.days_remaining)]
    scheduled_items: List[RevisionPlanItem] = []

    def _build_task_details(g: GapReportItem, topic: Optional[Topic]) -> tuple[str, str, str]:
        sources = ", ".join((topic.related_materials or [])[:2]) if topic and topic.related_materials else f"Uploaded notes for {g.topic_name}"
        if g.category == "Weak":
            activity = f"Deep concept remediation + worked past-paper drills on {g.topic_name}"
            outcome = f"Resolve core errors in {g.topic_name} and raise diagnostic accuracy from {g.accuracy if g.accuracy is not None else 0:.0f}% to >=70%."
        elif g.category == "Medium":
            activity = f"Targeted practice problems + error log review for {g.topic_name}"
            outcome = f"Eliminate inconsistent steps in {g.topic_name} and achieve >=80% mastery."
        elif g.category == "Unattempted":
            activity = f"Baseline study + 3-question diagnostic quiz on {g.topic_name}"
            outcome = f"Establish initial diagnostic baseline for {g.topic_name}."
        else:
            activity = f"Light spaced-repetition recall check on {g.topic_name}"
            outcome = f"Maintain >=80% retention on {g.topic_name} with minimal time cost."
        return activity, outcome, sources

    # First pass: assign every topic at least one slot; Weak topics with high weightage get a follow-up retest slot if space permits
    task_queue = list(scored_topics)
    # Add follow-up retest slots for Weak topics
    for entry in scored_topics:
        if entry[3].category == "Weak" and config.days_remaining >= 3:
            g = entry[3]
            retest_dur = min(config.daily_hours, 0.75)
            task_queue.append((entry[0], entry[1] + 0.001, entry[2], g, entry[4], retest_dur, True))

    for item in task_queue:
        is_retest = len(item) == 7
        g = item[3]
        priority = item[4]
        dur = item[5]
        topic = topics_by_id.get(g.topic_id)
        activity, outcome, sources = _build_task_details(g, topic)
        if is_retest:
            activity = f"Diagnostic retest & timed exam check on {g.topic_name}"
            outcome = f"Verify remediation of {g.topic_name} and trigger adaptive plan update."

        # Pick earliest day with sufficient remaining capacity (for retest, prefer day >= 2)
        start_day_idx = 2 if (is_retest and config.days_remaining >= 3) else 0
        placed = False
        for d_idx in range(start_day_idx, config.days_remaining):
            if day_remaining_cap[d_idx] >= 0.5 - 1e-6:
                alloc = round(min(dur, day_remaining_cap[d_idx]), 2)
                if alloc < 0.25:
                    continue
                day_remaining_cap[d_idx] = round(day_remaining_cap[d_idx] - alloc, 2)
                sched_date = config.start_date + timedelta(days=d_idx)
                plan_row = RevisionPlanItem(
                    user_id=student_id,
                    topic_id=g.topic_id,
                    topic_name=g.topic_name,
                    day_number=d_idx + 1,
                    scheduled_date=sched_date,
                    allocated_duration=alloc,
                    priority=priority,
                    category=g.category,
                    recommended_activity=activity,
                    expected_outcome=outcome,
                    related_source=sources,
                    completion_status="pending",
                )
                db.add(plan_row)
                scheduled_items.append(plan_row)
                placed = True
                break
        if not placed:
            continue

    db.commit()
    for row in scheduled_items:
        db.refresh(row)

    scheduled_items.sort(key=lambda r: (r.day_number, -r.priority))
    return config, scheduled_items
