import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.code_index import (
    CodeBlobAnalysisV1,
    CodeChunkExtractionModeV1,
    ExtractedCodeChunkV1,
    canonical_code_blob_analysis_bytes_v1,
    derive_extracted_code_chunk_id_v1,
    validate_code_blob_analysis_source_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "generic_chunking_v1"
CORPUS_SHA256 = "f664b1301b4400ccb041475cc91e9b24b5f7fed989ffefd23f0a3482235aa75e"


def _analysis(source: str) -> CodeBlobAnalysisV1:
    source_bytes = source.encode("utf-8")
    text = "export function café(): string { return '☕'; }"
    start_char = source.index(text)
    end_char = start_char + len(text)
    start_byte = len(source[:start_char].encode("utf-8"))
    end_byte = len(source[:end_char].encode("utf-8"))
    chunk_id = derive_extracted_code_chunk_id_v1(
        blob_digest=hashlib.sha256(source_bytes).hexdigest(),
        chunking_policy_digest="2" * 64,
        start_byte_offset=start_byte,
        end_byte_offset=end_byte,
        content_digest=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    return CodeBlobAnalysisV1(
        blob_digest=hashlib.sha256(source_bytes).hexdigest(),
        source_byte_size=len(source_bytes),
        detected_language="typescript",
        extraction_mode=CodeChunkExtractionModeV1.SYNTAX_AWARE,
        extractor_id="cocoindex-recursive-splitter",
        extractor_version="1.0.23",
        chunking_policy_digest="2" * 64,
        chunks=(
            ExtractedCodeChunkV1(
                chunk_id=chunk_id,
                start_line=2,
                start_column=1,
                end_line=2,
                end_column=len(text) + 1,
                start_char_offset=start_char,
                end_char_offset=end_char,
                start_byte_offset=start_byte,
                end_byte_offset=end_byte,
                content_digest=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                text=text,
            ),
        ),
    )


def test_blob_analysis_is_versioned_deterministic_and_unicode_exact() -> None:
    source = "// naïve fixture\nexport function café(): string { return '☕'; }\n"
    analysis = _analysis(source)

    validate_code_blob_analysis_source_v1(analysis, source)
    encoded = canonical_code_blob_analysis_bytes_v1(analysis)
    replay = CodeBlobAnalysisV1.model_validate_json(encoded, strict=True)

    assert replay == analysis
    assert encoded == canonical_code_blob_analysis_bytes_v1(replay)
    assert analysis.chunks[0].start_byte_offset > analysis.chunks[0].start_char_offset
    assert analysis.chunks[0].text == "export function café(): string { return '☕'; }"


def test_blob_analysis_rejects_unknown_fields_invalid_modes_and_forged_ids() -> None:
    source = "// naïve fixture\nexport function café(): string { return '☕'; }\n"
    analysis = _analysis(source)
    value = analysis.model_dump(mode="python")

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CodeBlobAnalysisV1.model_validate({**value, "tenant_id": "forbidden"}, strict=True)
    with pytest.raises(ValidationError, match="syntax-aware"):
        CodeBlobAnalysisV1.model_validate(
            {**value, "detected_language": None},
            strict=True,
        )
    chunk = value["chunks"][0]
    with pytest.raises(ValidationError, match="chunk ID"):
        CodeBlobAnalysisV1.model_validate(
            {**value, "chunks": ({**chunk, "chunk_id": "xchunk_v1_" + "0" * 64},)},
            strict=True,
        )


def test_source_validation_rejects_digest_span_and_content_conflicts() -> None:
    source = "// naïve fixture\nexport function café(): string { return '☕'; }\n"
    analysis = _analysis(source)

    with pytest.raises(ValueError, match="source digest"):
        validate_code_blob_analysis_source_v1(analysis, source + "// changed")
    chunk = analysis.chunks[0]
    different = chunk.text.replace("return", "RETURN")
    different_digest = hashlib.sha256(different.encode("utf-8")).hexdigest()
    forged_chunk = ExtractedCodeChunkV1(
        **{
            **chunk.model_dump(mode="python"),
            "chunk_id": derive_extracted_code_chunk_id_v1(
                blob_digest=analysis.blob_digest,
                chunking_policy_digest=analysis.chunking_policy_digest,
                start_byte_offset=chunk.start_byte_offset,
                end_byte_offset=chunk.end_byte_offset,
                content_digest=different_digest,
            ),
            "content_digest": different_digest,
            "text": different,
        }
    )
    forged = analysis.model_copy(update={"chunks": (forged_chunk,)})
    with pytest.raises(ValueError, match="source text"):
        validate_code_blob_analysis_source_v1(forged, source)


def test_cross_language_corpus_is_immutable_and_covers_fallback() -> None:
    corpus_bytes = (FIXTURES / "corpus.json").read_bytes()
    assert hashlib.sha256(corpus_bytes).hexdigest() == CORPUS_SHA256
    value = json.loads(corpus_bytes)

    assert value["chunk_size"] == 180
    assert value["min_chunk_size"] == 60
    assert value["chunk_overlap"] == 40
    assert [case["expected_language"] for case in value["cases"]] == [
        "python",
        "rust",
        "go",
        "typescript",
        "java",
        "solidity",
        "hcl",
        None,
    ]
    assert {case["expected_mode"] for case in value["cases"]} == {
        "syntax_aware",
        "separator_fallback",
    }
