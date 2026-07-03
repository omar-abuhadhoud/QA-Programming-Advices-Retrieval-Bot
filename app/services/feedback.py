from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import QuestionFeedback, UserQuestion
from app.schemas import UserIdentity
from app.services.users import get_or_create_user


def save_question_feedback(db: Session, user_question_id: int, identity: UserIdentity, score: int) -> QuestionFeedback:
    user = get_or_create_user(db, identity)
    user_question = db.get(UserQuestion, user_question_id)
    if user_question is None:
        raise LookupError("user question not found")
    if user_question.user_id != user.id:
        raise PermissionError("feedback is not allowed for this user/question")

    feedback = db.scalar(
        select(QuestionFeedback).where(
            QuestionFeedback.user_question_id == user_question_id,
            QuestionFeedback.user_id == user.id,
        )
    )
    if feedback is None:
        feedback = QuestionFeedback(user_question_id=user_question_id, user_id=user.id, score=score)
        db.add(feedback)
    else:
        feedback.score = score

    db.commit()
    db.refresh(feedback)
    return feedback
