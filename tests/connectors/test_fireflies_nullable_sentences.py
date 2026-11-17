"""Nullable provider sentence arrays preserve existing empty-body semantics."""

import base64
import hashlib
import json

import pytest

from fyralis.connectors import (
    FirefliesNormalizationError,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.fireflies.replay import replay_fireflies_documents_v1
from tests.connectors.test_document_source_replay import _case
from tests.connectors.test_fireflies_normalization import _capture, _provider


def test_null_sentences_preserve_empty_metadata_only_runtime_document():
    configuration, original, message, _ = _case("fireflies")
    outputs = []
    for sentences in ([], None):
        capture = json.loads(original)
        provider = json.loads(base64.b64decode(capture["provider_response_base64"]))
        provider["data"]["transcript"]["sentences"] = sentences
        body = json.dumps(provider).encode()
        capture["provider_response_base64"] = base64.b64encode(body).decode()
        capture["provider_response_sha256"] = hashlib.sha256(body).hexdigest()
        raw = json.dumps(capture).encode()
        dossier = normalize_fireflies_transcript_capture_v1(raw)
        assert dossier.sentences == dossier.transcript_sections == ()
        bound = message.model_copy(
            update={
                "object_content_digest": hashlib.sha256(raw).hexdigest(),
                "object_content_length": len(raw),
            }
        )
        documents = replay_fireflies_documents_v1(
            bound,
            raw,
            configuration=configuration,
            revision_order=1,
        )
        # Existing runtime keeps the meeting title/header, without invented spoken text.
        assert len(documents[0].occurrence.blocks) == 2
        outputs.append(documents)
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize("malformed", ("", "sentence", 0, False, {}))
def test_nonarray_sentence_scalars_remain_rejected(malformed):
    provider = _provider()
    provider["data"]["transcript"]["sentences"] = malformed
    with pytest.raises(FirefliesNormalizationError, match="invalid sentences"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


def test_missing_selected_sentences_field_remains_rejected():
    provider = _provider()
    del provider["data"]["transcript"]["sentences"]
    with pytest.raises(FirefliesNormalizationError, match="invalid sentences"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))
