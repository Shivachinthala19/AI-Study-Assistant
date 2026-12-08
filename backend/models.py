from datetime import datetime, date
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="user", cascade="all, delete-orphan")
    quiz_attempts = relationship("QuizAttempt", back_populates="user", cascade="all, delete-orphan")
    gap_reports = relationship("GapReportItem", back_populates="user", cascade="all, delete-orphan")
    revision_items = relationship("RevisionPlanItem", back_populates="user", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    document_type = Column(String(50), nullable=False)  # syllabus, textbook, notes, past_paper
    processing_status = Column(String(50), default="pending", nullable=False)  # pending, processing, completed, failed
    error_message = Column(Text, nullable=True)
    page_count = Column(Integer, default=0, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    file_path = Column(String(500), nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="documents")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_name = Column(String(255), nullable=False)
    parent_topic = Column(String(255), nullable=True)
    parent_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=True)
    level = Column(String(50), default="topic", nullable=False)  # subject, topic, subtopic
    exam_frequency = Column(Integer, default=0, nullable=False)
    exam_weightage = Column(Float, default=0.0, nullable=False)  # normalized 0.0 - 1.0 based on past-paper frequency
    related_materials = Column(JSON, default=list, nullable=False)
    past_paper_questions = Column(JSON, default=list, nullable=False)
    source_document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="topics")
    quiz_attempts = relationship("QuizAttempt", back_populates="topic")
    gap_items = relationship("GapReportItem", back_populates="topic", cascade="all, delete-orphan")
    revision_items = relationship("RevisionPlanItem", back_populates="topic", cascade="all, delete-orphan")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_name = Column(String(255), nullable=False)
    questions = Column(JSON, nullable=False)
    student_answers = Column(JSON, nullable=False)
    evaluations = Column(JSON, nullable=False)
    score = Column(Float, nullable=False)  # percentage 0-100
    correct_count = Column(Integer, default=0, nullable=False)
    total_questions = Column(Integer, default=0, nullable=False)
    ai_mode = Column(String(50), default="demo", nullable=False)
    attempt_date = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="quiz_attempts")
    topic = relationship("Topic", back_populates="quiz_attempts")


class GapReportItem(Base):
    __tablename__ = "gap_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_name = Column(String(255), nullable=False)
    accuracy = Column(Float, nullable=True)  # None when unattempted
    correct_count = Column(Integer, default=0, nullable=False)
    incorrect_count = Column(Integer, default=0, nullable=False)
    attempt_count = Column(Integer, default=0, nullable=False)
    category = Column(String(50), nullable=False)  # Weak, Medium, Strong, Unattempted
    exam_importance = Column(Float, default=0.0, nullable=False)
    exam_importance_label = Column(String(50), default="Low", nullable=False)
    needs_attention = Column(Boolean, default=False, nullable=False)
    diagnosis = Column(Text, nullable=False)
    recommendation = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="gap_reports")
    topic = relationship("Topic", back_populates="gap_items")


class RevisionPlanConfig(Base):
    __tablename__ = "revision_plan_configs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    days_remaining = Column(Integer, default=7, nullable=False)
    daily_hours = Column(Float, default=2.0, nullable=False)
    start_date = Column(Date, default=date.today, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class RevisionPlanItem(Base):
    __tablename__ = "revision_plans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_name = Column(String(255), nullable=False)
    day_number = Column(Integer, nullable=False)
    scheduled_date = Column(Date, nullable=False)
    allocated_duration = Column(Float, nullable=False)  # hours
    priority = Column(Float, nullable=False)
    category = Column(String(50), nullable=False)
    recommended_activity = Column(Text, nullable=False)
    expected_outcome = Column(Text, nullable=False)
    related_source = Column(String(500), nullable=False)
    completion_status = Column(String(50), default="pending", nullable=False)  # pending, completed
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="revision_items")
    topic = relationship("Topic", back_populates="revision_items")


class ExplanationLog(Base):
    __tablename__ = "explanation_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    topic_name = Column(String(255), nullable=False)
    question = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    citations = Column(JSON, default=list, nullable=False)
    sufficient_material = Column(Boolean, default=True, nullable=False)
    ai_mode = Column(String(50), default="demo", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
