import hashlib
from pathlib import Path

import pytest

from fyralis.code_index import (
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    PINNED_JINA_CODE_MODEL_FILES_V1,
    CodeChunkV1,
    PinnedJinaCodeEmbedderV1,
    canonical_code_embedding_input_bytes_v1,
    derive_code_embedding_input_digest_v1,
)


def _chunk() -> CodeChunkV1:
    return CodeChunkV1(
        chunk_id="chunk_v1_" + "1" * 64,
        generation_id="gix_v1_" + "2" * 64,
        path="src/résumé.py",
        structural_path=("class:CaféLimiter", "method:resume"),
        start_line=2,
        end_line=4,
        content_digest="3" * 64,
        text="def resume(self):\n    return 'réessayez'\n",
    )


def test_embedding_input_is_deterministic_unicode_safe_and_generation_independent() -> None:
    chunk = _chunk()
    rebound = chunk.model_copy(
        update={
            "chunk_id": "chunk_v1_" + "4" * 64,
            "generation_id": "gix_v1_" + "5" * 64,
        }
    )

    assert canonical_code_embedding_input_bytes_v1(chunk) == (
        b"src/r\xc3\xa9sum\xc3\xa9.py\nclass:Caf\xc3\xa9Limiter/method:resume\n"
        b"def resume(self):\n    return 'r\xc3\xa9essayez'\n"
    )
    assert (
        derive_code_embedding_input_digest_v1(chunk)
        == hashlib.sha256(canonical_code_embedding_input_bytes_v1(chunk)).hexdigest()
    )
    assert derive_code_embedding_input_digest_v1(rebound) == (
        derive_code_embedding_input_digest_v1(chunk)
    )


def test_pinned_model_loader_fails_closed_before_optional_runtime_imports(tmp_path: Path) -> None:
    assert JINA_CODE_MODEL_DIMENSIONS_V1 == 768
    assert JINA_CODE_MODEL_DIGEST_V1 == (
        "5a61ebfb132e7b68793af480dff3386e1ce6f4c6b7370a4a2f75bc860bf5f795"
    )
    assert "onnx/model_quantized.onnx" in PINNED_JINA_CODE_MODEL_FILES_V1

    with pytest.raises(ValueError, match="missing"):
        PinnedJinaCodeEmbedderV1(tmp_path)


def test_pinned_model_loader_rejects_changed_artifact_before_loading_runtime(
    tmp_path: Path,
) -> None:
    for relative_path in PINNED_JINA_CODE_MODEL_FILES_V1:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"wrong")

    with pytest.raises(ValueError, match="digest mismatch"):
        PinnedJinaCodeEmbedderV1(tmp_path)
