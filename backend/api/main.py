from contextlib import asynccontextmanager
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routers import admin, auth, chat, health, questions
from backend.core.config import settings
from backend.core.logging import configure_logging
from backend.integrations.embeddings import verify_embedder

configure_logging()
api_logger = logging.getLogger("backend.api.access")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.verify_embeddings_on_startup:
        verify_embedder()
    else:
        api_logger.warning("event=embedding_provider_check_skipped reason=disabled_in_settings")
    yield


app = FastAPI(title="YouTube Live QA Bot API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_api_request(request: Request, call_next):
    request_id = uuid4().hex[:12]
    request.state.request_id = request_id
    started_at = time.perf_counter()
    client_host = request.client.host if request.client else "-"

    api_logger.info(
        "event=request_started request_id=%s method=%s path=%s client=%s",
        request_id,
        request.method,
        request.url.path,
        client_host,
    )

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - started_at) * 1000
        api_logger.exception(
            "event=request_failed request_id=%s method=%s path=%s client=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            client_host,
            duration_ms,
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    api_logger.info(
        "event=request_finished request_id=%s method=%s path=%s status_code=%s client=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        client_host,
        duration_ms,
    )
    response.headers["X-Request-ID"] = request_id
    return response


app.include_router(health.router)
app.include_router(questions.router)
app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(admin.router)
