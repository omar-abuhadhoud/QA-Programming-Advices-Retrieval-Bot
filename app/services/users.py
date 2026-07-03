from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from app.schemas import UserIdentity


def get_or_create_user(db: Session, identity: UserIdentity) -> User:
    user = db.scalar(
        select(User).where(
            User.source == identity.source,
            User.external_user_id == identity.external_user_id,
        )
    )

    if user is None:
        user = User(source=identity.source, external_user_id=identity.external_user_id)
        db.add(user)

    user.telegram_chat_id = identity.telegram_chat_id
    user.username = identity.username
    user.first_name = identity.first_name
    user.last_name = identity.last_name
    user.language_code = identity.language_code
    db.flush()
    return user

