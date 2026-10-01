import io
import json
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from fyralis.app import compose_runtime
from fyralis.providers import OpenAIEmbeddingError, OpenAIEmbeddingTransport, ScriptedProvider
from fyralis.retrieval import PostgresEmbeddingIndex
from fyralis.retrieval.api import EmbeddingTransport


def _reply(indices=(0,), *, model="text-embedding-3-small", vector=None):
    return {
        "model": model,
        "data": [
            {"index": i, "embedding": vector if vector is not None else [i + 1.0] * 512}
            for i in indices
        ],
    }


def test_request_preserves_text_and_maps_out_of_order_vectors_to_inputs():
    transport: EmbeddingTransport = OpenAIEmbeddingTransport("test-key")
    texts = ("  first passage\n", "second passage: café")
    with patch(
        "fyralis.providers.openai_embeddings.urlopen",
        return_value=io.BytesIO(json.dumps(_reply((1, 0))).encode()),
    ) as http:
        vectors = transport.embed(texts)
    assert vectors == ((1.0,) * 512, (2.0,) * 512)
    request = http.call_args.args[0]
    assert request.full_url == "https://api.openai.com/v1/embeddings"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer test-key"
    assert json.loads(request.data) == {
        "model": "text-embedding-3-small",
        "input": list(texts),
        "dimensions": 512,
        "encoding_format": "float",
    }
    assert http.call_count == 1
    assert http.call_args.kwargs == {"timeout": 30.0}


@pytest.mark.parametrize(
    "payload",
    [
        _reply((0, 0)),
        _reply((1,)),
        _reply(()),
        _reply((True,)),
        _reply(model="different-model"),
        _reply(vector=[1.0] * 511),
        _reply(vector=[float("nan")] * 512),
        _reply(vector=[float("inf")] * 512),
        _reply(vector=["1"] * 512),
        _reply(vector=[0.0] * 512),
        {"error": "source text must not appear in diagnostics"},
    ],
)
def test_malformed_responses_are_rejected_without_exposing_the_body(payload):
    with (
        patch(
            "fyralis.providers.openai_embeddings.urlopen",
            return_value=io.BytesIO(json.dumps(payload).encode()),
        ) as http,
        pytest.raises(OpenAIEmbeddingError) as caught,
    ):
        OpenAIEmbeddingTransport("test-key", max_attempts=3).embed(("source text",))
    assert "source text" not in str(caught.value)
    assert http.call_count == 1


@pytest.mark.parametrize("error", [URLError("test-key source text"), TimeoutError("source text")])
def test_network_errors_are_redacted_after_bounded_retries(error):
    events = []
    with (
        patch("fyralis.providers.openai_embeddings.urlopen", side_effect=error) as http,
        patch("fyralis.providers.openai_embeddings.time.sleep") as sleep,
        pytest.raises(OpenAIEmbeddingError, match="request failed"),
    ):
        OpenAIEmbeddingTransport("test-key", max_attempts=3, diagnostic_sink=events.append).embed(
            ("source text",)
        )
    assert http.call_count == 3
    assert [call.args[0] for call in sleep.call_args_list] == [1, 2]
    assert len(events) == 6
    assert [x["attempt"] for x in events if x["event"] == "embedding_attempt_started"] == [1, 2, 3]
    assert "source text" not in json.dumps(events) and "test-key" not in json.dumps(events)


def test_retryable_http_error_recovers_without_changing_the_request():
    error = HTTPError("https://api.openai.com", 429, "test-key", {}, io.BytesIO(b"source text"))
    with (
        patch(
            "fyralis.providers.openai_embeddings.urlopen",
            side_effect=[error, io.BytesIO(json.dumps(_reply()).encode())],
        ) as http,
        patch("fyralis.providers.openai_embeddings.time.sleep") as sleep,
    ):
        assert OpenAIEmbeddingTransport("test-key", max_attempts=3).embed(("source text",)) == (
            (1.0,) * 512,
        )
    assert http.call_count == 2
    assert http.call_args_list[0].args[0] is http.call_args_list[1].args[0]
    sleep.assert_called_once_with(1)


@pytest.mark.parametrize(
    "status, expected_calls", [(408, 3), (409, 3), (429, 3), (503, 3), (400, 1)]
)
def test_http_errors_keep_status_without_echoing_provider_details(status, expected_calls):
    error = HTTPError("https://api.openai.com", status, "test-key", {}, io.BytesIO(b"source text"))
    with (
        patch("fyralis.providers.openai_embeddings.urlopen", side_effect=error) as http,
        patch("fyralis.providers.openai_embeddings.time.sleep"),
        pytest.raises(OpenAIEmbeddingError, match=rf"^OpenAI embeddings HTTP {status}$"),
    ):
        OpenAIEmbeddingTransport("test-key", max_attempts=3).embed(("source text",))
    assert http.call_count == expected_calls


def test_default_attempt_budget_and_diagnostic_guard_cannot_be_retried():
    error = URLError("private details")
    with patch("fyralis.providers.openai_embeddings.urlopen", side_effect=error) as http:
        with pytest.raises(OpenAIEmbeddingError):
            OpenAIEmbeddingTransport("key").embed(("text",))
        assert http.call_count == 1

    def guard(event):
        if event["event"] == "embedding_attempt_started":
            raise RuntimeError("physical embedding budget exhausted")

    with patch("fyralis.providers.openai_embeddings.urlopen") as http:
        with pytest.raises(RuntimeError, match="budget exhausted"):
            OpenAIEmbeddingTransport("key", max_attempts=3, diagnostic_sink=guard).embed(("text",))
        http.assert_not_called()


@pytest.mark.parametrize("budget", [0, 4, True, 1.5])
def test_invalid_retry_budget_is_rejected(budget):
    with pytest.raises(ValueError, match="max_attempts"):
        OpenAIEmbeddingTransport("key", max_attempts=budget)


def test_configuration_and_empty_input_do_not_contact_the_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIEmbeddingTransport()
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    with patch("fyralis.providers.openai_embeddings.urlopen") as http:
        transport = OpenAIEmbeddingTransport()
        assert transport.embed(()) == ()
        with pytest.raises(ValueError, match="nonblank"):
            transport.embed((" ",))
        with pytest.raises(ValueError, match="2048"):
            transport.embed(("text",) * 2049)
    http.assert_not_called()
    assert transport.model_digest == OpenAIEmbeddingTransport("another-key").model_digest
    assert "test-key" not in repr(transport)


def test_openai_index_composes_through_existing_runtime_without_network():
    def unused_connection():
        raise AssertionError("composition must not connect")

    with patch("fyralis.providers.openai_embeddings.urlopen") as http:
        index = PostgresEmbeddingIndex(unused_connection, OpenAIEmbeddingTransport("test-key"))
        application = compose_runtime(
            unused_connection, ScriptedProvider(()), candidate_backend=index
        )
    assert application.retrieval._candidate_backend is index
    http.assert_not_called()
