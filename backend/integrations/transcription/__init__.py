"""Picks the transcription adapters from settings.

To add a provider: write a class with `transcribe(clips)` (see
`backend.business.transcription.Transcriber`) in this package, then return it
below for its `TRANSCRIPTION_PROVIDER` name. Business code does not change.
"""

from backend.business.transcription import AudioClipper, Transcriber
from backend.core.config import settings


def get_transcriber() -> Transcriber | None:
    provider = settings.transcription_provider.strip().lower()
    if provider in ("", "none"):
        return None
    raise RuntimeError(f"Unknown TRANSCRIPTION_PROVIDER: {settings.transcription_provider!r}")


def get_audio_clipper() -> AudioClipper | None:
    # No clipper adapter yet: it will cut answer audio out of the YouTube video.
    if get_transcriber() is None:
        return None
    raise RuntimeError("A transcription provider is set, but no audio clipper adapter exists yet")
