from hmac import compare_digest
import logging

from fastapi import Header, HTTPException, Request

from backend.core.config import settings
from backend.data_access.session import get_db

__all__ = ["get_db", "request_id", "require_api_key"]

api_logger = logging.getLogger("backend.api.access")


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def require_api_key(request: Request, x_api_key: str = Header(default="")) -> None:
    if not settings.api_key:
        api_logger.error(
            "event=api_key_not_configured request_id=%s path=%s",
            request_id(request),
            request.url.path,
        )
        raise HTTPException(status_code=500, detail="API_KEY is not configured")

    if not x_api_key or not compare_digest(x_api_key, settings.api_key):
        client_host = request.client.host if request.client else "-"
        api_logger.warning(
            "event=api_key_invalid request_id=%s path=%s client=%s",
            request_id(request),
            request.url.path,
            client_host,
        )
        raise HTTPException(status_code=401, detail="Invalid API key")
