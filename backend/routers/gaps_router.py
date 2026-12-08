from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import GapReportItem, User
from schemas import GapReportItemOut, GapReportSummary
from services.gap_analyzer import recalculate_gap_report

router = APIRouter(prefix="/api/gaps", tags=["Knowledge Gap Report"])


def _summarize(items: list[GapReportItem]) -> GapReportSummary:
    weak_count = sum(1 for i in items if i.category == "Weak")
    medium_count = sum(1 for i in items if i.category == "Medium")
    strong_count = sum(1 for i in items if i.category == "Strong")
    unattempted_hw = sum(1 for i in items if i.attempt_count == 0 and i.needs_attention)

    attempted = [i for i in items if i.accuracy is not None]
    overall_acc = (
        round(sum(i.accuracy for i in attempted) / len(attempted), 1)
        if attempted
        else 0.0
    )

    return GapReportSummary(
        total_topics=len(items),
        weak_count=weak_count,
        medium_count=medium_count,
        strong_count=strong_count,
        unattempted_high_weight_count=unattempted_hw,
        overall_accuracy=overall_acc,
        items=[GapReportItemOut.model_validate(i) for i in items],
    )


@router.get("/report", response_model=GapReportSummary)
def get_gap_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(GapReportItem)
        .filter(GapReportItem.user_id == current_user.id)
        .all()
    )
    if not items:
        items = recalculate_gap_report(db, current_user.id)
    else:
        order = {"Weak": 0, "Medium": 1, "Unattempted": 2, "Strong": 3}
        items.sort(key=lambda r: (order.get(r.category, 4), -r.exam_importance, r.accuracy if r.accuracy is not None else -1))
    return _summarize(items)


@router.post("/recalculate", response_model=GapReportSummary)
def trigger_recalculate_gap_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = recalculate_gap_report(db, current_user.id)
    return _summarize(items)
