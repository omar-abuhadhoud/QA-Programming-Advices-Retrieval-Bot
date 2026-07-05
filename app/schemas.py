from datetime import datetime

from pydantic import BaseModel, Field


class UserIdentity(BaseModel):
    source: str = Field(min_length=1, max_length=32)
    external_user_id: str = Field(min_length=1, max_length=128)
    telegram_chat_id: str | None = None
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    language_code: str | None = None


class AskQuestionRequest(BaseModel):
    user: UserIdentity
    question: str = Field(min_length=1)
    limit: int = Field(default=3, ge=1, le=10)


class RetrievalResultResponse(BaseModel):
    result_id: int
    interval_id: int
    rank: int
    question: str
    video_title: str
    youtube_video_id: str
    start_seconds: int
    end_seconds: int | None
    url: str
    semantic_score: float
    keyword_score: float
    final_score: float


class AskQuestionResponse(BaseModel):
    user_question_id: int | None = None
    results: list[RetrievalResultResponse]
    message: str | None = None


class FeedbackRequest(BaseModel):
    user: UserIdentity
    score: int = Field(ge=1, le=5)


class QuestionFeedbackResponse(BaseModel):
    feedback_id: int
    user_question_id: int
    score: int


class IngestVideoRequest(BaseModel):
    video_url: str = Field(min_length=1)


class IngestedVideoResponse(BaseModel):
    youtube_video_id: str
    url: str
    title: str
    intervals_imported: int
    intervals_updated: int = 0
    intervals_removed: int = 0
    intervals_unchanged: int = 0


class IngestVideoResponse(BaseModel):
    video: IngestedVideoResponse


class AdminVideoResponse(BaseModel):
    id: int
    youtube_video_id: str
    url: str
    title: str
    ingested_at: datetime


class HealthResponse(BaseModel):
    status: str
    time: datetime
