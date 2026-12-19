import html

import httpx
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from backend.core.config import settings
from backend.api.schemas import UserIdentity

BACKEND_UNAVAILABLE_MESSAGE = "الخدمة بطيئة حاليا. حاول مرة أخرى بعد قليل."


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
    await update.message.chat.send_action(action=ChatAction.TYPING)

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{settings.backend_base_url}/questions/ask",
                headers=api_headers(),
                json={"user": identity.model_dump(), "question": update.message.text, "limit": settings.retrieval_limit},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError:
        await update.message.reply_text(BACKEND_UNAVAILABLE_MESSAGE)
        return

    if payload.get("message"):
        await update.message.reply_text(payload["message"])
        return

    results = payload.get("results", [])
    if not results:
        await update.message.reply_text("لم أجد نتيجة قريبة بما يكفي. جرّب صياغة السؤال بشكل أوضح أو أكثر تحديدا.")
        return

    text = "\n\n".join(
        (
            f'{result["rank"]}. <a href="{html.escape(result["url"], quote=True)}">'
            f'<b>{html.escape(result["question"])}</b></a>\n'
            f"{html.escape(result['video_title'])}"
        )
        for result in results
    )
    await update.message.reply_html(text, disable_web_page_preview=True)


def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")

    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.run_polling()


if __name__ == "__main__":
    main()
