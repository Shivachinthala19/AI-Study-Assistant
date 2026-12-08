from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import ExplanationLog, Topic, User
from schemas import ExplainTopicRequest, ExplainTopicResponse
from services.topic_explainer import explain_topic_question

router = APIRouter(prefix="/api/explain", tags=["Explain This Topic"])


@router.post("/ask", response_model=ExplainTopicResponse)
def ask_topic_tutor(
    payload: ExplainTopicRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = (
        db.query(Topic)
        .filter(Topic.id == payload.topic_id, Topic.user_id == current_user.id)
        .first()
    )
    if not topic:
        raise HTTPException(status_code=404, detail="Selected topic not found for this student.")

    explanation, sufficient, citations, ai_mode, rag_meta = explain_topic_question(
        student_id=current_user.id,
        topic=topic,
        question=payload.question.strip(),
    )

    log = ExplanationLog(
        user_id=current_user.id,
        topic_id=topic.id,
        topic_name=topic.topic_name,
        question=payload.question.strip(),
        explanation=explanation,
        citations=[c.model_dump() for c in citations],
        sufficient_material=sufficient,
        ai_mode=ai_mode,
    )
    db.add(log)
    db.commit()

    return ExplainTopicResponse(
        topic_name=topic.topic_name,
        question=payload.question.strip(),
        explanation=explanation,
        sufficient_material=sufficient,
        citations=citations,
        ai_mode=ai_mode,
        rag_pipeline=rag_meta,
    )


@router.get("/history")
def get_explanation_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(ExplanationLog)
        .filter(ExplanationLog.user_id == current_user.id)
        .order_by(ExplanationLog.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": l.id,
            "topic_id": l.topic_id,
            "topic_name": l.topic_name,
            "question": l.question,
            "explanation": l.explanation,
            "citations": l.citations or [],
            "sufficient_material": l.sufficient_material,
            "ai_mode": l.ai_mode,
            "created_at": l.created_at,
        }
        for l in logs
    ]
