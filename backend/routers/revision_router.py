from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import RevisionPlanConfig, RevisionPlanItem, User
from schemas import (
    RevisionPlanGenerateRequest,
    RevisionPlanItemOut,
    RevisionPlanResponse,
    RevisionPlanStatusUpdate,
)
from services.revision_planner import generate_adaptive_revision_plan

router = APIRouter(prefix="/api/revision", tags=["Adaptive Revision Plan"])


@router.get("/plan", response_model=RevisionPlanResponse)
def get_revision_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config = db.query(RevisionPlanConfig).filter(RevisionPlanConfig.user_id == current_user.id).first()
    items = (
        db.query(RevisionPlanItem)
        .filter(RevisionPlanItem.user_id == current_user.id)
        .order_by(RevisionPlanItem.day_number.asc(), RevisionPlanItem.priority.desc())
        .all()
    )

    if config is None:
        config, items = generate_adaptive_revision_plan(db, current_user.id)

    total_hours = round(sum(i.allocated_duration for i in items), 2)
    return RevisionPlanResponse(
        days_remaining=config.days_remaining,
        daily_hours=config.daily_hours,
        start_date=config.start_date,
        total_hours_scheduled=total_hours,
        items=[RevisionPlanItemOut.model_validate(i) for i in items],
    )


@router.post("/generate", response_model=RevisionPlanResponse)
def generate_revision_plan(
    payload: RevisionPlanGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config, items = generate_adaptive_revision_plan(
        db=db,
        student_id=current_user.id,
        days_remaining=payload.days_remaining,
        daily_hours=payload.daily_hours,
        start_date=payload.start_date or date.today(),
    )
    total_hours = round(sum(i.allocated_duration for i in items), 2)
    return RevisionPlanResponse(
        days_remaining=config.days_remaining,
        daily_hours=config.daily_hours,
        start_date=config.start_date,
        total_hours_scheduled=total_hours,
        items=[RevisionPlanItemOut.model_validate(i) for i in items],
    )


@router.patch("/tasks/{task_id}/status", response_model=RevisionPlanItemOut)
def update_task_status(
    task_id: int,
    payload: RevisionPlanStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = (
        db.query(RevisionPlanItem)
        .filter(RevisionPlanItem.id == task_id, RevisionPlanItem.user_id == current_user.id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Revision task not found.")

    task.completion_status = payload.completion_status
    db.commit()
    db.refresh(task)
    return RevisionPlanItemOut.model_validate(task)
