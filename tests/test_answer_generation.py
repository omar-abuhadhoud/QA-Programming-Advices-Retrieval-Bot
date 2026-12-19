import json

import httpx
import pytest

from backend.business.answer_generation import NO_RECORDS_MESSAGE, ChatMessage, build_messages, generate_answer
from backend.data_access.models import QuestionInterval, Video
from backend.integrations.llm.openai_compatible import OpenAICompatibleModel


def _record(question: str, answer: str | None, start: int) -> QuestionInterval:
    """A record refined into (question, answer); answer None means not refined yet."""
    record = QuestionInterval(
        question_original=question, answer_transcript="raw transcript", answer_refined=answer, start_seconds=start
    )
    record.video = Video(youtube_video_id="vid", title="t", url="https://www.youtube.com/watch?v=vid")
    return record


class FakeModel:
    def __init__(self, reply: str = "the answer") -> None:
        self.reply = reply
        self.calls: list[list[ChatMessage]] = []

    def complete(self, messages, *, max_tokens=None, reasoning_effort=None):
        self.calls.append(list(messages))
        return self.reply


def test_answer_is_written_from_the_retrieved_records_only():
    model = FakeModel(" الماجستير المهني أفضل. ")
    records = [_record("هل الماجستير المهني مفيد؟", "نعم، أفضل بكثير", 500), _record("no answer", None, 600)]

    answer = generate_answer("ما رأيك بالماجستير المهني؟", records, model)

    assert answer.text == "الماجستير المهني أفضل." and answer.used_model
    system, user = model.calls[0]
    assert system.role == "system" and "Dr. Mohammad Abu-Hadhoud" in system.content
    assert "هل الماجستير المهني مفيد؟" in user.content
    assert "نعم، أفضل بكثير" in user.content
    assert "https://www.youtube.com/watch?v=vid&t=500s" in user.content
    assert "no answer" not in user.content  # records not refined yet are left out
    assert "raw transcript" not in user.content  # the model is given the refined answer only
    assert user.content.endswith("ما رأيك بالماجستير المهني؟")


def test_no_usable_records_means_no_model_call():
    model = FakeModel()

    answer = generate_answer("question", [_record("q", None, 1)], model)

    assert answer.text == NO_RECORDS_MESSAGE and not answer.used_model
    assert model.calls == []


def test_empty_reply_is_an_error():
    with pytest.raises(RuntimeError, match="empty"):
        generate_answer("question", [_record("q", "a", 1)], FakeModel("  "))


def test_openai_compatible_adapter_sends_the_messages_and_reads_the_reply():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}], "usage": {}})

    model = OpenAICompatibleModel(
        "https://llm.test/v1/", "secret", "some/model", transport=httpx.MockTransport(handler)
    )

    reply = model.complete(build_messages("q", [_record("q", "a", 1)]))

    assert reply == "hi"
    assert seen["url"] == "https://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer secret"
    assert seen["body"]["model"] == "some/model"
    assert [m["role"] for m in seen["body"]["messages"]] == ["system", "user"]


def test_openai_compatible_adapter_raises_on_provider_errors():
    model = OpenAICompatibleModel(
        "https://llm.test/v1", "k", "m", retry_backoff_seconds=0, transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )

    with pytest.raises(RuntimeError, match="Language model request failed"):
        model.complete([ChatMessage("user", "q")])
