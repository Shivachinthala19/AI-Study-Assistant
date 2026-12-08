from datetime import datetime, date
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


# --- Auth ---
class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    ai_mode: str


# --- Documents ---
DocumentType = Literal["syllabus", "textbook", "notes", "past_paper"]


class DocumentOut(BaseModel):
    id: int
    user_id: int
    filename: str
    document_type: str
    processing_status: str
    error_message: Optional[str] = None
    page_count: int
    chunk_count: int
    uploaded_at: datetime

    model_config = {"from_attributes": True}


class ChunkPreview(BaseModel):
    chunk_id: str
    student_id: int
    filename: str
    document_type: str
    page_number: int
    section_heading: str
    text: str
    similarity_score: Optional[float] = None


# --- Topics ---
class PastPaperQuestionOut(BaseModel):
    question: str
    source_filename: str
    page_number: int
    marks: Optional[int] = None


class TopicOut(BaseModel):
    id: int
    topic_name: str
    parent_topic: Optional[str] = None
    parent_id: Optional[int] = None
    level: str
    exam_frequency: int
    exam_weightage: float
    related_materials: List[str] = []
    past_paper_questions: List[dict[str, Any]] = []
    children: List["TopicOut"] = []

    model_config = {"from_attributes": True}


class TopicExtractResponse(BaseModel):
    topics_extracted: int
    past_papers_mapped: int
    ai_mode: str
    message: str
    tree: List[TopicOut]


# --- Quiz & Evaluation ---
class QuizGenerateRequest(BaseModel):
    topic_id: int
    num_questions: int = Field(default=3, ge=2, le=5)


class QuizQuestion(BaseModel):
    question_id: str
    question_type: Literal["mcq", "short_answer"]
    question_text: str
    options: List[str] = []
    correct_answer: str
    expected_key_points: List[str] = []
    topic_name: str
    subtopic: Optional[str] = None
    source_filename: str
    page_number: int
    section_heading: str


class QuizGenerateResponse(BaseModel):
    topic_id: int
    topic_name: str
    ai_mode: str
    sufficient_material: bool
    insufficient_reason: Optional[str] = None
    retrieved_chunks: List[ChunkPreview] = []
    questions: List[QuizQuestion] = []


class QuizAnswerInput(BaseModel):
    question_id: str
    student_answer: str


class QuizSubmitRequest(BaseModel):
    topic_id: int
    questions: List[QuizQuestion]
    answers: List[QuizAnswerInput]


class QuestionEvaluation(BaseModel):
    question_id: str
    question_text: str
    question_type: str
    student_answer: str
    correct_answer: str
    is_correct: bool
    semantic_score: float = Field(..., ge=0.0, le=1.0)
    explanation: str
    source_citation: str


class QuizAttemptOut(BaseModel):
    id: int
    topic_id: Optional[int] = None
    topic_name: str
    score: float
    correct_count: int
    total_questions: int
    ai_mode: str
    attempt_date: datetime
    evaluations: List[QuestionEvaluation] = []
    questions: List[dict[str, Any]] = []
    student_answers: List[dict[str, Any]] = []
    gap_updated: bool = True
    revision_plan_updated: bool = True


# --- Gap Report ---
class GapReportItemOut(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    accuracy: Optional[float] = None
    correct_count: int
    incorrect_count: int
    attempt_count: int
    category: str
    exam_importance: float
    exam_importance_label: str
    needs_attention: bool
    diagnosis: str
    recommendation: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class GapReportSummary(BaseModel):
    total_topics: int
    weak_count: int
    medium_count: int
    strong_count: int
    unattempted_high_weight_count: int
    overall_accuracy: float
    items: List[GapReportItemOut]


# --- Revision Plan ---
class RevisionPlanGenerateRequest(BaseModel):
    days_remaining: int = Field(default=7, ge=1, le=90)
    daily_hours: float = Field(default=2.0, ge=0.5, le=12.0)
    start_date: Optional[date] = None

    @field_validator("start_date", mode="before")
    @classmethod
    def default_start_date(cls, v):
        if v is None or v == "":
            return date.today()
        return v


class RevisionPlanItemOut(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    day_number: int
    scheduled_date: date
    allocated_duration: float
    priority: float
    category: str
    recommended_activity: str
    expected_outcome: str
    related_source: str
    completion_status: str

    model_config = {"from_attributes": True}


class RevisionPlanStatusUpdate(BaseModel):
    completion_status: Literal["pending", "completed"]


class RevisionPlanResponse(BaseModel):
    days_remaining: int
    daily_hours: float
    start_date: date
    total_hours_scheduled: float
    items: List[RevisionPlanItemOut]


# --- Explain This Topic ---
class ExplainTopicRequest(BaseModel):
    topic_id: int
    question: str = Field(..., min_length=2, max_length=1000)


class CitationOut(BaseModel):
    filename: str
    page_number: int
    section_heading: str
    excerpt: str


class ExplainTopicResponse(BaseModel):
    topic_name: str
    question: str
    explanation: str
    sufficient_material: bool
    citations: List[CitationOut]
    ai_mode: str
    rag_pipeline: dict[str, str]


# --- Progress & Dashboard ---
class TopicAccuracyChange(BaseModel):
    topic_id: Optional[int]
    topic_name: str
    first_accuracy: float
    latest_accuracy: float
    delta: float
    attempt_count: int
    current_category: str
    trend: str  # improved, declined, unchanged


class ProgressPoint(BaseModel):
    attempt_id: int
    attempt_label: str
    topic_name: str
    score: float
    attempt_date: datetime


class ProgressDashboardResponse(BaseModel):
    overall_score_latest: float
    overall_score_initial: float
    overall_improvement: float
    total_attempts: int
    weak_improved: List[TopicAccuracyChange]
    remaining_weak: List[TopicAccuracyChange]
    became_strong: List[TopicAccuracyChange]
    topic_changes: List[TopicAccuracyChange]
    timeline: List[ProgressPoint]
    attempts: List[QuizAttemptOut]


class DashboardSummaryResponse(BaseModel):
    student: UserOut
    ai_mode: str
    total_topics: int
    topics_requiring_improvement: int
    topics_mastered: int
    overall_diagnostic_score: float
    study_progress_percent: float
    documents_count: int
    upcoming_revision_tasks: List[RevisionPlanItemOut]
    recent_quiz_attempts: List[QuizAttemptOut]
