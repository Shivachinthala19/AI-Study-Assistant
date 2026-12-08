from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import QuizAttempt, Topic, User
from schemas import (
    ChunkPreview,
    QuestionEvaluation,
    QuizAttemptOut,
    QuizGenerateRequest,
    QuizGenerateResponse,
    QuizSubmitRequest,
)
from services.gap_analyzer import recalculate_gap_report
from services.quiz_engine import evaluate_quiz_answers, generate_diagnostic_quiz
from services.revision_planner import generate_adaptive_revision_plan

router = APIRouter(prefix="/api/quiz", tags=["Diagnostic Quiz"])


@router.post("/generate", response_model=QuizGenerateResponse)
def generate_quiz(
    payload: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = (
        db.query(Topic)
        .filter(Topic.id == payload.topic_id, Topic.user_id == current_user.id)
        .first()
    )
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found for this student.")

    sufficient, reason, chunks, questions, ai_mode = generate_diagnostic_quiz(
        student_id=current_user.id,
        topic=topic,
        num_questions=payload.num_questions,
    )

    return QuizGenerateResponse(
        topic_id=topic.id,
        topic_name=topic.topic_name,
        ai_mode=ai_mode,
        sufficient_material=sufficient,
        insufficient_reason=reason,
        retrieved_chunks=[ChunkPreview(**c) for c in chunks[:5]],
        questions=questions,
    )


@router.post("/submit", response_model=QuizAttemptOut)
def submit_quiz(
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = (
        db.query(Topic)
        .filter(Topic.id == payload.topic_id, Topic.user_id == current_user.id)
        .first()
    )
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found for this student.")
    if not payload.questions:
        raise HTTPException(status_code=400, detail="No questions supplied in submission.")

    answers_map = {a.question_id: a.student_answer for a in payload.answers}
    evaluations, score, correct_count, ai_mode = evaluate_quiz_answers(
        student_id=current_user.id,
        topic=topic,
        questions=payload.questions,
        answers_map=answers_map,
    )

    attempt = QuizAttempt(
        user_id=current_user.id,
        topic_id=topic.id,
        topic_name=topic.topic_name,
        questions=[q.model_dump() for q in payload.questions],
        student_answers=[a.model_dump() for a in payload.answers],
        evaluations=[ev.model_dump() for ev in evaluations],
        score=score,
        correct_count=correct_count,
        total_questions=len(payload.questions),
        ai_mode=ai_mode,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    # Adaptive loop: Recalculate Gap Report & Update Revision Plan automatically!
    recalculate_gap_report(db, current_user.id)
    generate_adaptive_revision_plan(db, current_user.id)

    return QuizAttemptOut(
        id=attempt.id,
        topic_id=attempt.topic_id,
        topic_name=attempt.topic_name,
        score=attempt.score,
        correct_count=attempt.correct_count,
        total_questions=attempt.total_questions,
        ai_mode=attempt.ai_mode,
        attempt_date=attempt.attempt_date,
        evaluations=[QuestionEvaluation(**ev) for ev in attempt.evaluations],
        questions=attempt.questions,
        student_answers=attempt.student_answers,
        gap_updated=True,
        revision_plan_updated=True,
    )


@router.get("/attempts", response_model=List[QuizAttemptOut])
def list_quiz_attempts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.attempt_date.desc())
        .all()
    )
    return [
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
        for a in attempts
    ]
