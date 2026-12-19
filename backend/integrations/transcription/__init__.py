"""Picks the transcription adapter from settings.

To add a provider: write a class with `transcribe_video(video_url, clips)`
(see `backend.business.transcription.AnswerTranscriber`) in this package, then
return it below for its `TRANSCRIPTION_PROVIDER` name. Business code does not change.
"""

from backend.business.transcription import AnswerTranscriber
from backend.core.config import settings
from backend.integrations.transcription.local_service import LocalServiceTranscriber


def get_transcriber() -> AnswerTranscriber | None:
    provider = settings.transcription_provider.strip().lower()
    if provider in ("", "none"):
        return None
    if provider == "local_service":
        return LocalServiceTranscriber(settings.transcriber_base_url, settings.transcriber_connect_timeout_seconds)
    raise RuntimeError(f"Unknown TRANSCRIPTION_PROVIDER: {settings.transcription_provider!r}")
