"""Adapter for the local Transcriber app's HTTP service.

It sends the video URL and the answer spans in one request; the service
downloads the audio, cuts and transcribes it, and streams NDJSON back:

    {"type": "started", "total": int}
    {"type": "result", "id": str, "start": n, "end": n, "text": str|null, "error": str|null}
    {"type": "done", "completed": int, "failed": int}
    {"type": "error", "message": str}        # whole job failed, no "done" follows
"""

from collections.abc import Iterator, Sequence
import json
import logging

import httpx

from backend.business.transcription import AnswerClip, TranscriptionResult

logger = logging.getLogger(__name__)


class TranscriberServiceError(RuntimeError):
    pass


class LocalServiceTranscriber:
    def __init__(
        self,
        base_url: str,
        connect_timeout_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        # No read timeout: the stream is silent while a long video downloads.
        self.timeout = httpx.Timeout(connect_timeout_seconds, read=None)

    def transcribe_video(self, video_url: str, clips: Sequence[AnswerClip]) -> Iterator[TranscriptionResult]:
        payload = {
            "url": video_url,
            "items": [{"id": clip.id, "start": clip.start_seconds, "end": clip.end_seconds} for clip in clips],
        }
        with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
            self._check_health(client)
            with client.stream("POST", f"{self.base_url}/v1/transcriptions/youtube", json=payload) as response:
                if response.status_code != 200:
                    response.read()
                    raise TranscriberServiceError(f"HTTP {response.status_code}: {_detail(response)}")
                yield from self._read_stream(response)

    def _check_health(self, client: httpx.Client) -> None:
        try:
            response = client.get(f"{self.base_url}/health")
        except httpx.HTTPError as exc:
            raise TranscriberServiceError(f"service unreachable at {self.base_url}: {exc}") from exc
        if response.status_code != 200:
            raise TranscriberServiceError(f"service not ready: {_detail(response)}")

    def _read_stream(self, response: httpx.Response) -> Iterator[TranscriptionResult]:
        for line in response.iter_lines():
            if not line.strip():
                continue
            event = json.loads(line)
            kind = event.get("type")
            if kind == "result":
                yield TranscriptionResult(id=str(event["id"]), text=event.get("text"), error=event.get("error"))
            elif kind == "started":
                logger.info("event=transcriber_job_started total=%s", event.get("total"))
            elif kind == "done":
                logger.info(
                    "event=transcriber_job_done completed=%s failed=%s", event.get("completed"), event.get("failed")
                )
                return
            elif kind == "error":
                raise TranscriberServiceError(event.get("message") or "transcription job failed")
        raise TranscriberServiceError("stream ended before the job finished")


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(body, dict):
        return str(body.get("detail") or body.get("error") or body)
    return str(body)
