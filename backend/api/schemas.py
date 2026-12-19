from datetime import datetime
from typing import Literal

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
    # Optional: who is asking, used for logs only (the Telegram bot sends it).
    user: UserIdentity | None = None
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


class AskQuestionResponse(BaseModel):
    results: list[RetrievalResultResponse]
    message: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    # Send as `Authorization: Bearer <token>`; it does not expire (for now).
    token: str
    user_id: int
    first_name: str
    last_name: str


ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]


class ChatConfig(BaseModel):
    # How much the model thinks before answering; omitted: LLM_REASONING_EFFORT.
    reasoning_effort: ReasoningEffort | None = None


class ChatRequest(BaseModel):
    # Omitted: a new session is started with this message; its id comes back in the response.
    session_id: int | None = None
    message: str = Field(min_length=1, max_length=4000)
    config: ChatConfig = Field(default_factory=ChatConfig)


class ChatSourceResponse(BaseModel):
    interval_id: int
    question: str
    video_title: str
    url: str
    semantic_score: float


class ChatResponse(BaseModel):
    session_id: int
    answer: str
    sources: list[ChatSourceResponse]


class ChatSessionResponse(BaseModel):
    id: int
    title: str | None
    created_at: datetime
    last_active_at: datetime


class ChatTurnResponse(BaseModel):
    id: int
    question: str
    answer: str
    created_at: datetime


class ChatTurnsPage(BaseModel):
    # Oldest first, ready to show top to bottom.
    turns: list[ChatTurnResponse]
    # Pass as `before` to load the page above; null when there is nothing older.
    next_before: int | None


class IngestVideoRequest(BaseModel):
    video_url: str = Field(min_length=1)


class IngestedVideoResponse(BaseModel):
    youtube_video_id: str
    url: str
    title: str
    created: bool
    intervals_added: int
    intervals_removed: int
    intervals_unchanged: int
    video_status: str | None = None


class IngestVideoResponse(BaseModel):
    video: IngestedVideoResponse


class AdminVideoResponse(BaseModel):
    id: int
    youtube_video_id: str
    url: str
    title: str
    status: str
    ingested_at: datetime


class EmbedQuestionsRequest(IngestVideoRequest):
    # True re-embeds every question of the video, not only those without a vector.
    include_embedded: bool = False


class JobStartedResponse(BaseModel):
    youtube_video_id: str
    job: str
    status: str


class JobStateResponse(BaseModel):
    status: str
    queued_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    total: int | None = None
    done: int = 0
    percent: float | None = None


class VideoProgressResponse(BaseModel):
    youtube_video_id: str
    title: str
    status: str
    questions: int
    embedded: int
    transcribed: int
    transcription_pending: int
    transcription_failed: int
    refined: int
    embedding_job: JobStateResponse | None = None
    transcription_job: JobStateResponse | None = None
    refinement_job: JobStateResponse | None = None


class HealthResponse(BaseModel):
    status: str
    time: datetime
