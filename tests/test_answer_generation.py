import json

import httpx
import pytest

from backend.business.answer_generation import ChatMessage, build_messages, generate_answer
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

    assert answer.text == "الماجستير المهني أفضل."
    system, user = model.calls[0]
    assert system.role == "system" and "Dr. Mohammad Abu-Hadhoud" in system.content
    assert "هل الماجستير المهني مفيد؟" in user.content
    assert "نعم، أفضل بكثير" in user.content
    assert "https://www.youtube.com/watch?v=vid&t=500s" in user.content
    assert "no answer" not in user.content  # records not refined yet are left out
    assert "raw transcript" not in user.content  # the model is given the refined answer only
    assert user.content.endswith("ما رأيك بالماجستير المهني؟")


def test_the_model_is_called_even_with_no_usable_records():
    model = FakeModel()

    generate_answer("question", [_record("q", None, 1)], model)

    user = model.calls[0][-1]
    assert "Excerpts:\n\n(none)" in user.content and user.content.endswith("question")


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


def test_earlier_turns_come_before_the_new_question_as_plain_messages():
    messages = build_messages("why?", [_record("q", "a", 1)], [("first q", "first a"), ("second q", "second a")])

    assert [(m.role, m.content) for m in messages[1:-1]] == [
        ("user", "first q"),
        ("assistant", "first a"),
        ("user", "second q"),
        ("assistant", "second a"),
    ]
    assert messages[0].role == "system" and messages[-1].role == "user" and "why?" in messages[-1].content
