import html

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.core.config import settings
from app.schemas import UserIdentity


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
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.backend_base_url}/questions/ask",
            json={"user": identity.model_dump(), "question": update.message.text, "limit": settings.retrieval_limit},
        )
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
            json={"user": identity.model_dump(), "score": int(score)},
        )
        response.raise_for_status()



async def ignore_keyboard_label(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is not None:
        await query.answer()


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
