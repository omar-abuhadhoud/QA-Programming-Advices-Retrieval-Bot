import json

import httpx
import pytest

from backend.business.prompts import load_prompt
from backend.business.refinement import SYSTEM_PROMPT, refine_answer, refine_records
from backend.data_access.models import QuestionInterval
from backend.integrations.llm.openai_compatible import OpenAICompatibleModel


class FakeModel:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, *, max_tokens=None, reasoning_effort=None):
        self.calls.append((list(messages), max_tokens))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _record(question="سؤال؟", transcript="يعني اه الجواب", status="completed", start=0):
    return QuestionInterval(
        question_original=question, answer_transcript=transcript, transcription_status=status, start_seconds=start
    )


def test_question_and_transcript_go_in_and_only_the_clean_answer_comes_out():
    model = FakeModel("  الجواب.\n")

    answer = refine_answer("سؤال؟", "يعني اه الجواب", model, max_tokens=123)

    assert answer == "الجواب."
    (system, user), max_tokens = model.calls[0]
    assert system.content == SYSTEM_PROMPT
    assert "سؤال؟" in user.content and "يعني اه الجواب" in user.content
    assert max_tokens == 123


def test_prompts_are_read_from_the_prompts_folder():
    assert SYSTEM_PROMPT == load_prompt("refinement")
    assert SYSTEM_PROMPT.strip() and "JSON" not in SYSTEM_PROMPT  # plain-text reply, never JSON


def test_records_are_saved_one_by_one_and_failures_are_marked():
    records = [_record(start=1), _record(start=2), _record(start=3)]
    replies = {1: "a1", 2: RuntimeError("empty reply"), 3: RuntimeError("provider down")}

    class ByQuestionModel:
        def complete(self, messages, *, max_tokens=None, reasoning_effort=None):
            reply = replies[int(messages[1].content.split("\n")[1])]
            if isinstance(reply, Exception):
                raise reply
            return reply

    for record in records:
        record.question_original = str(record.start_seconds)
    saved = []

    summary = refine_records(records, ByQuestionModel(), max_tokens=100, concurrency=3, on_result=lambda: saved.append(1))

    assert (summary.completed, summary.failed) == (1, 2)
    assert len(saved) == 3
    assert (records[0].answer_refined, records[0].refinement_status) == ("a1", "completed")
    assert records[1].refinement_status == "failed" and records[1].answer_refined is None
    assert records[2].refinement_status == "failed" and "provider down" in records[2].refinement_error
    # The raw transcript and the question are never replaced.
    assert all(record.answer_transcript == "يعني اه الجواب" for record in records)
    assert [record.question_original for record in records] == ["1", "2", "3"]


def test_records_without_a_transcript_are_not_sent_to_the_model():
    model = FakeModel()

    summary = refine_records([_record(transcript=None, status="failed")], model, max_tokens=100)

    assert (summary.completed, summary.failed) == (0, 0)
    assert model.calls == []


def test_adapter_sends_the_requested_max_tokens():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})

    model = OpenAICompatibleModel("https://llm.test/v1", "k", "m", max_tokens=800, transport=httpx.MockTransport(handler))
    model.complete([], max_tokens=4000)
    assert seen["max_tokens"] == 4000
    model.complete([])
    assert seen["max_tokens"] == 800


def test_adapter_sends_the_reasoning_effort_and_fails_clearly_when_the_limit_is_hit():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
                "usage": {"completion_tokens": 4500, "completion_tokens_details": {"reasoning_tokens": 4500}},
            },
        )

    model = OpenAICompatibleModel(
        "https://llm.test/v1", "k", "m", reasoning_effort="minimal", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(RuntimeError, match="output limit"):
        model.complete([], max_tokens=4500)
    assert seen["reasoning"] == {"effort": "minimal"} and seen["stream"] is False


def _adapter(*responses, **kwargs):
    """An adapter whose provider answers with the given responses in turn; returns it and the request bodies."""
    queue, bodies = list(responses), []

    def handler(request):
        bodies.append(json.loads(request.content))
        return queue.pop(0)

    model = OpenAICompatibleModel(
        "https://llm.test/v1", "k", "m", retry_backoff_seconds=0, transport=httpx.MockTransport(handler), **kwargs
    )
    return model, bodies


def _reply(content, finish_reason="stop", **extra):
    return httpx.Response(
        200, json={"id": "gen-1", "provider": "P1", "choices": [{"message": {"content": content}, "finish_reason": finish_reason}], **extra}
    )


def test_empty_replies_are_retried_on_another_provider_then_succeed():
    model, bodies = _adapter(_reply(None), _reply("   "), _reply(" done "))

    assert model.complete([]) == "done"
    assert len(bodies) == 3
    assert "provider" not in bodies[0] and bodies[1]["provider"] == {"ignore": ["P1"]}


def test_retries_stop_after_two():
    model, bodies = _adapter(_reply(""), _reply(""), _reply(""), _reply("never asked"))

    with pytest.raises(RuntimeError, match="empty reply"):
        model.complete([])
    assert len(bodies) == 3


def test_permanent_errors_and_refusals_are_not_retried():
    for response, error in [
        (httpx.Response(401, json={"error": {"message": "bad key"}}), "HTTP 401"),
        (httpx.Response(200, json={"error": {"code": 400, "message": "bad model"}}), "API error"),
        (_reply("I can't help", "content_filter"), "refused"),
        (_reply("partial", "length"), "output limit"),
    ]:
        model, bodies = _adapter(response, _reply("should not be used"))
        with pytest.raises(RuntimeError, match=error):
            model.complete([])
        assert len(bodies) == 1


def test_transient_http_and_body_errors_are_retried():
    model, bodies = _adapter(
        httpx.Response(429), httpx.Response(200, json={"error": {"code": 502, "message": "upstream"}}), _reply("ok")
    )

    assert model.complete([]) == "ok"
    assert len(bodies) == 3


def test_reasoning_is_never_taken_as_the_answer():
    model, _ = _adapter(
        httpx.Response(200, json={"choices": [{"message": {"content": None, "reasoning": "thinking..."}, "finish_reason": "stop"}]}),
        max_retries=0,
    )

    with pytest.raises(RuntimeError, match="empty reply"):
        model.complete([])


def test_a_request_can_override_the_default_reasoning_effort():
    model, bodies = _adapter(_reply("a"), _reply("b"), reasoning_effort="minimal")

    model.complete([])
    model.complete([], reasoning_effort="high")

    assert [body["reasoning"] for body in bodies] == [{"effort": "minimal"}, {"effort": "high"}]
