from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Topic, User
from schemas import TopicExtractResponse, TopicOut
from services.gap_analyzer import recalculate_gap_report
from services.topic_mapper import build_topic_tree_response, extract_and_map_topics

router = APIRouter(prefix="/api/topics", tags=["Topics"])


@router.post("/extract", response_model=TopicExtractResponse)
def extract_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics, mapped_count, ai_mode, message = extract_and_map_topics(db, current_user.id)
    if topics:
        recalculate_gap_report(db, current_user.id)
    tree = build_topic_tree_response(topics)
    return TopicExtractResponse(
        topics_extracted=len(topics),
        past_papers_mapped=mapped_count,
        ai_mode=ai_mode,
        message=message,
        tree=[TopicOut(**node) for node in tree],
    )


@router.get("/tree", response_model=List[TopicOut])
def get_topic_tree(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == current_user.id)
        .order_by(Topic.id.asc())
        .all()
    )
    tree = build_topic_tree_response(topics)
    return [TopicOut(**node) for node in tree]


@router.get("/list", response_model=List[TopicOut])
def get_flat_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == current_user.id, Topic.level.in_(["topic", "subtopic"]))
        .order_by(Topic.exam_weightage.desc(), Topic.id.asc())
        .all()
    )
    return [
        TopicOut(
            id=t.id,
            topic_name=t.topic_name,
            parent_topic=t.parent_topic,
            parent_id=t.parent_id,
            level=t.level,
            exam_frequency=t.exam_frequency,
            exam_weightage=t.exam_weightage,
            related_materials=t.related_materials or [],
            past_paper_questions=t.past_paper_questions or [],
            children=[],
        )
        for t in topics
    ]
