from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import RateLimitEvent
from app.schemas import UserIdentity

ASK_ROUTE = "/questions/ask"
GLOBAL_SCOPE = "global"
USER_SCOPE = "user"
GLOBAL_KEY = "all"


@dataclass
class RateLimitExceededError(RuntimeError):
    limit: int
    retry_after_seconds: int

    def __str__(self) -> str:
        return f"Rate limit exceeded. Try again in {self.retry_after_seconds} seconds."


def check_ask_rate_limit(db: Session, identity: UserIdentity) -> None:
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=1)
    _delete_old_events(db, now - timedelta(hours=2))

    user_key = f"{identity.source}:{identity.external_user_id}"
    _ensure_under_limit(
        db,
        scope=USER_SCOPE,
        key=user_key,
        limit=settings.ask_user_rate_limit_per_hour,
        window_start=window_start,
        now=now,
    )
    _ensure_under_limit(
        db,
        scope=GLOBAL_SCOPE,
        key=GLOBAL_KEY,
        limit=settings.ask_global_rate_limit_per_hour,
        window_start=window_start,
        now=now,
    )

    db.add_all(
        [
            RateLimitEvent(route=ASK_ROUTE, scope=USER_SCOPE, key=user_key, created_at=now),
            RateLimitEvent(route=ASK_ROUTE, scope=GLOBAL_SCOPE, key=GLOBAL_KEY, created_at=now),
        ]
    )


def _ensure_under_limit(
    db: Session,
    *,
    scope: str,
    key: str,
    limit: int,
    window_start: datetime,
    now: datetime,
) -> None:
    if limit <= 0:
        return

    query = select(func.count(RateLimitEvent.id)).where(
        RateLimitEvent.route == ASK_ROUTE,
        RateLimitEvent.scope == scope,
        RateLimitEvent.key == key,
        RateLimitEvent.created_at >= window_start,
    )
    count = db.scalar(query) or 0
    if count < limit:
        return

    oldest_event_time = db.scalar(
        select(RateLimitEvent.created_at)
        .where(
            RateLimitEvent.route == ASK_ROUTE,
            RateLimitEvent.scope == scope,
            RateLimitEvent.key == key,
            RateLimitEvent.created_at >= window_start,
        )
        .order_by(RateLimitEvent.created_at.asc())
        .limit(1)
    )
    retry_after = 3600
    if oldest_event_time is not None:
        reset_at = oldest_event_time + timedelta(hours=1)
        retry_after = max(1, int((reset_at - now).total_seconds()))

    raise RateLimitExceededError(limit=limit, retry_after_seconds=retry_after)


def _delete_old_events(db: Session, before: datetime) -> None:
    db.execute(delete(RateLimitEvent).where(RateLimitEvent.created_at < before))
