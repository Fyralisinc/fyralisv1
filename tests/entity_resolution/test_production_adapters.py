import io
import json
from typing import Any

import pytest

from fyralis.entity_resolution.production_adapters import (
    GlinerHttpMentionExtractor,
    GlinerTransportError,
    HashingEntityEmbeddingTransport,
    ResilientGenericMentionExtractor,
    UnicodeIdentityMentionExtractor,
)
from fyralis.objects import ObjectKind


class _Response(io.BytesIO):
    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def test_gliner_adapter_validates_exact_spans_and_kinds() -> None:
    payload = json.dumps(
        {
            "entities": [
                {"text": "Maya Chen", "start": 0, "end": 9, "label": "person", "score": 0.98},
                {"text": "Atlas", "start": 19, "end": 24, "label": "project", "score": 0.91},
            ]
        }
    ).encode()
    extractor = GlinerHttpMentionExtractor(
        "http://gliner.internal/infer",
        model_id="urchade/gliner_multi-v2.1",
        model_version="sha256:test",
        opener=lambda *_args, **_kwargs: _Response(payload),
    )

    proposals = extractor.extract("Maya Chen approved Atlas.")

    assert [(item.mention.text, item.candidate_kinds) for item in proposals] == [
        ("Maya Chen", (ObjectKind.PERSON,)),
        ("Atlas", (ObjectKind.PROJECT,)),
    ]


def test_gliner_adapter_rejects_noncanonical_span() -> None:
    payload = json.dumps(
        {"entities": [{"text": "Maya", "start": 1, "end": 5, "label": "person", "score": 1.0}]}
    ).encode()
    extractor = GlinerHttpMentionExtractor(
        "http://gliner.internal/infer",
        model_id="test",
        model_version="1",
        opener=lambda *_args, **_kwargs: _Response(payload),
    )

    with pytest.raises(GlinerTransportError, match="span"):
        extractor.extract("Maya")


def test_resilient_extractor_falls_back_for_handles_slugs_and_documents() -> None:
    class _Unavailable:
        extractor_id = "unavailable"
        extractor_version = "1"

        def extract(self, _content: str) -> Any:
            raise GlinerTransportError("offline")

    extractor = ResilientGenericMentionExtractor(_Unavailable())

    proposals = extractor.extract(
        "@maya-chen approved repository atlas-api in atlas-launch-brief.md."
    )

    assert [(item.mention.text, item.candidate_kinds[0]) for item in proposals] == [
        ("@maya-chen", ObjectKind.PERSON),
        ("atlas-api", ObjectKind.SYSTEM),
        ("atlas-launch-brief.md", ObjectKind.DOCUMENT),
    ]


def test_unicode_fallback_keeps_existing_proper_name_behavior() -> None:
    proposals = UnicodeIdentityMentionExtractor().extract("Maya Chen approved Atlas.")
    assert [item.mention.text for item in proposals] == ["Maya Chen", "Atlas"]


def test_hashing_embeddings_are_stable_normalized_and_alias_sensitive() -> None:
    transport = HashingEntityEmbeddingTransport(128)
    first = transport.embed(("Atlas API", "atlas-api", "Maya Chen"))
    second = transport.embed(("Atlas API", "atlas-api", "Maya Chen"))

    assert first == second
    assert all(abs(sum(value * value for value in vector) - 1.0) < 1e-9 for vector in first)
    alias_similarity = sum(left * right for left, right in zip(first[0], first[1], strict=True))
    unrelated_similarity = sum(left * right for left, right in zip(first[0], first[2], strict=True))
    assert alias_similarity > unrelated_similarity
