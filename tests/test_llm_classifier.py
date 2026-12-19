import httpx
import pytest

from backend.business.llm_classifier import LLMClassifier


class FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {
            "choices": [{"message": {"content": "R"}}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 1, "total_tokens": 43},
        }


class FakeClient:
    def post(self, *args, **kwargs) -> FakeResponse:
        return FakeResponse()


class FakeBadResponse:
    status_code = 400
    text = '{"error":"bad model"}'
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")

    def raise_for_status(self) -> None:
        raise httpx.HTTPStatusError("bad request", request=self.request, response=self)


class FakeBadClient:
    def post(self, *args, **kwargs) -> FakeBadResponse:
        return FakeBadResponse()


class FakeTimeoutClient:
    def post(self, *args, **kwargs) -> FakeResponse:
        raise httpx.ReadTimeout("timed out")


def test_classifier_returns_related_label() -> None:
    classifier = LLMClassifier(model_name="test-model", openrouter_api_key="test-key")
    classifier._client = FakeClient()

    assert classifier.classify("How do I center a div?") == "R"


def test_classifier_requires_openrouter_api_key() -> None:
    classifier = LLMClassifier(model_name="test-model", openrouter_api_key="")

    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        classifier.classify("How do I center a div?")


def test_classifier_wraps_openrouter_status_errors() -> None:
    classifier = LLMClassifier(model_name="test-model", openrouter_api_key="test-key")
    classifier._client = FakeBadClient()

    with pytest.raises(RuntimeError, match="LLM classification failed"):
        classifier.classify("How do I center a div?")


def test_classifier_wraps_openrouter_timeouts() -> None:
    classifier = LLMClassifier(model_name="test-model", openrouter_api_key="test-key")
    classifier._client = FakeTimeoutClient()

    with pytest.raises(RuntimeError, match="LLM classification failed"):
        classifier.classify("How do I center a div?")
