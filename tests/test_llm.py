import json
import httpx
import pytest
from academic_report.pipeline.contracts import Outline, PipelineError
from academic_report.pipeline.llm import OpenAIProvider, strict_schema


def test_strict_schema_requires_every_object_property():
    def check(value):
        if isinstance(value, dict):
            if value.get("type") == "object":
                assert value["additionalProperties"] is False
                assert set(value["required"]) == set(value["properties"])
            for child in value.values():
                check(child)
        if isinstance(value, list):
            for child in value:
                check(child)
    check(strict_schema(Outline))


def test_provider_uses_structured_output_and_no_storage():
    def handle(request):
        payload = json.loads(request.content)
        assert payload["store"] is False
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert "DATA TIDAK TEPERCAYA" in payload["messages"][0]["content"]
        data = {"topic": "Test", "questions": [], "sections": [{"id": "intro", "role": "introduction", "title": "Pendahuluan", "evidence_ids": ["ev-1"]}], "missing_information": []}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(data)}}]})
    client = httpx.Client(transport=httpx.MockTransport(handle))
    result = OpenAIProvider("fake-key-for-tests", "test-model", client).generate("plan", {}, Outline)
    assert result.topic == "Test"


@pytest.mark.parametrize("response", [
    {"choices": [{"finish_reason": "stop", "message": {"refusal": "cannot"}}]},
    {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]},
    {"choices": [{"finish_reason": "stop", "message": {"content": "not json"}}]},
    {"choices": []}
])
def test_refusal_truncation_and_invalid_json_are_errors(response):
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=response)))
    with pytest.raises(PipelineError):
        OpenAIProvider("test-key", "test-model", client).generate("plan", {}, Outline)


def test_http_error_never_leaks_provider_response():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(429, text="sensitive-source-text")))
    with pytest.raises(PipelineError) as error:
        OpenAIProvider("test-key", "test-model", client).generate("plan", {}, Outline)
    assert "sensitive" not in str(error.value)


def test_credit_error_is_actionable_without_leaking_provider_message():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(429, json={
        "error": {"type": "insufficient_quota", "code": "credit_balance_exhausted", "message": "private provider details"}})))
    with pytest.raises(PipelineError, match="Kredit OpenAI API") as error:
        OpenAIProvider("test-key", "test-model", client).generate("plan", {}, Outline)
    assert "private" not in str(error.value)
