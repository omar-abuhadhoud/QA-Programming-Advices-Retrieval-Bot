import html
import time
from collections import defaultdict, deque
from typing import Deque

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.core.config import settings
from app.schemas import UserIdentity

RATE_LIMIT_WINDOW_SECONDS = 60 * 60
GLOBAL_LIMIT_MESSAGE = "الخدمة مشغولة الآن بسبب كثرة الطلبات. حاول مرة أخرى بعد قليل."

user_question_times: dict[str, Deque[float]] = defaultdict(deque)
global_question_times: Deque[float] = deque()


def api_headers() -> dict[str, str]:
    return {"X-API-Key": settings.api_key} if settings.api_key else {}


def telegram_identity(update: Update) -> UserIdentity:
    user = update.effective_user
    chat = update.effective_chat
    if user is None or chat is None:
        raise ValueError("Telegram update has no effective user/chat")

    return UserIdentity(
        source="telegram",
        external_user_id=str(user.id),
        telegram_chat_id=str(chat.id),
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        language_code=user.language_code,
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text("Send me a programming question and I will return matching live timestamps.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or not update.message.text:
        return

    identity = telegram_identity(update)
    limit_message = check_telegram_rate_limit(identity)
    if limit_message is not None:
        await update.message.reply_text(limit_message)
        return

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.backend_base_url}/questions/ask",
            headers=api_headers(),
            json={"user": identity.model_dump(), "question": update.message.text, "limit": settings.retrieval_limit},
        )
        if response.status_code == 429:
            await update.message.reply_text(rate_limit_message_from_backend(response))
            return

        response.raise_for_status()
        payload = response.json()

    if payload.get("message"):
        await update.message.reply_text(payload["message"])
        return

    results = payload.get("results", [])
    if not results:
        await update.message.reply_text("لم أجد نتيجة قريبة بما يكفي. جرّب صياغة السؤال بشكل أوضح أو أكثر تحديدا.")
        return

    user_question_id = payload["user_question_id"]
    text = "\n\n".join(
        (
            f'{result["rank"]}. <a href="{html.escape(result["url"], quote=True)}">'
            f'<b>{html.escape(result["question"])}</b></a>\n'
            f"{html.escape(result['video_title'])}"
        )
        for result in results
    )
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("ما مدى فائدة هذه النتائج؟", callback_data="noop")],
            [InlineKeyboardButton(str(score), callback_data=f"qfb:{user_question_id}:{score}") for score in range(1, 6)],
        ]
    )
    await update.message.reply_html(text, reply_markup=keyboard, disable_web_page_preview=True)


async def handle_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or query.data is None:
        return

    await query.answer()
    _, user_question_id, score = query.data.split(":")
    identity = telegram_identity(update)

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{settings.backend_base_url}/questions/{user_question_id}/feedback",
            headers=api_headers(),
            json={"user": identity.model_dump(), "score": int(score)},
        )
        response.raise_for_status()



async def ignore_keyboard_label(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is not None:
        await query.answer()


def check_telegram_rate_limit(identity: UserIdentity) -> str | None:
    now = time.monotonic()
    user_key = f"{identity.source}:{identity.external_user_id}"

    _prune_old_events(user_question_times[user_key], now)
    _prune_old_events(global_question_times, now)

    if len(user_question_times[user_key]) >= settings.ask_user_rate_limit_per_hour:
        return user_limit_message()

    if len(global_question_times) >= settings.ask_global_rate_limit_per_hour:
        return GLOBAL_LIMIT_MESSAGE

    user_question_times[user_key].append(now)
    global_question_times.append(now)
    return None


def _prune_old_events(events: Deque[float], now: float) -> None:
    window_start = now - RATE_LIMIT_WINDOW_SECONDS
    while events and events[0] < window_start:
        events.popleft()


def rate_limit_message_from_backend(response: httpx.Response) -> str:
    try:
        retry_after = int(response.headers.get("Retry-After", "0"))
    except ValueError:
        retry_after = 0

    if retry_after >= RATE_LIMIT_WINDOW_SECONDS // 2:
        return user_limit_message()
    return GLOBAL_LIMIT_MESSAGE


def user_limit_message() -> str:
    return "لقد وصلت إلى الحد المسموح من الأسئلة حاليا. حاول مرة أخرى لاحقا."


def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")

    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(handle_feedback, pattern=r"^qfb:\d+:[1-5]$"))
    application.add_handler(CallbackQueryHandler(ignore_keyboard_label, pattern=r"^noop$"))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.run_polling()


if __name__ == "__main__":
    main()
