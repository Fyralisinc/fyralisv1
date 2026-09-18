import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from typing import cast

os.environ["COCOINDEX_DISABLE_USAGE_TRACKING"] = "1"

from cocoindex.ops.text import RecursiveSplitter, detect_code_language
from cocoindex.resources.chunk import Chunk

from fyralis.code_index import (
    CodeBlobAnalysisV1,
    CodeChunkExtractionModeV1,
    ExtractedCodeChunkV1,
    canonical_code_blob_analysis_bytes_v1,
    derive_extracted_code_chunk_id_v1,
    validate_code_blob_analysis_source_v1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "generic_chunking_v1" / "corpus.json"
COCOINDEX_QUALIFICATION_VERSION = "1.0.23"
EXTRACTOR_ID = "cocoindex-recursive-splitter"
SYNTAX_AWARE_LANGUAGES_V1023 = frozenset(
    {"go", "hcl", "java", "python", "rust", "solidity", "typescript"}
)


def _line_column(source: str, offset: int) -> tuple[int, int]:
    prefix = source[:offset]
    last_newline = prefix.rfind("\n")
    return prefix.count("\n") + 1, offset - last_newline


def _project_analysis(
    *,
    source: str,
    language: str | None,
    mode: CodeChunkExtractionModeV1,
    split_chunks: list[Chunk],
    policy_digest: str,
) -> CodeBlobAnalysisV1:
    source_bytes = source.encode("utf-8")
    blob_digest = hashlib.sha256(source_bytes).hexdigest()
    chunks: list[ExtractedCodeChunkV1] = []
    for split_chunk in split_chunks:
        text = split_chunk.text
        start_char = split_chunk.start.char_offset
        end_char = split_chunk.end.char_offset
        start_byte = len(source[:start_char].encode("utf-8"))
        end_byte = len(source[:end_char].encode("utf-8"))
        content_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        start_line, start_column = _line_column(source, start_char)
        end_line, end_column = _line_column(source, end_char)
        assert (
            split_chunk.start.line,
            split_chunk.start.column,
        ) == (start_line, start_column)
        assert (
            split_chunk.end.line,
            split_chunk.end.column,
        ) == (end_line, end_column)
        chunks.append(
            ExtractedCodeChunkV1(
                chunk_id=derive_extracted_code_chunk_id_v1(
                    blob_digest=blob_digest,
                    chunking_policy_digest=policy_digest,
                    start_byte_offset=start_byte,
                    end_byte_offset=end_byte,
                    content_digest=content_digest,
                ),
                start_line=start_line,
                start_column=start_column,
                end_line=end_line,
                end_column=end_column,
                start_char_offset=start_char,
                end_char_offset=end_char,
                start_byte_offset=start_byte,
                end_byte_offset=end_byte,
                content_digest=content_digest,
                text=text,
            )
        )
    return CodeBlobAnalysisV1(
        blob_digest=blob_digest,
        source_byte_size=len(source_bytes),
        detected_language=language,
        extraction_mode=mode,
        extractor_id=EXTRACTOR_ID,
        extractor_version=COCOINDEX_QUALIFICATION_VERSION,
        chunking_policy_digest=policy_digest,
        chunks=tuple(chunks),
    )


def test_cocoindex_v1023_is_deterministic_exact_and_broad_language_capable() -> None:
    assert os.environ["COCOINDEX_DISABLE_USAGE_TRACKING"] == "1"
    assert importlib.metadata.version("cocoindex") == COCOINDEX_QUALIFICATION_VERSION
    corpus = json.loads(FIXTURE.read_text(encoding="utf-8"))
    chunk_size = cast(int, corpus["chunk_size"])
    min_chunk_size = cast(int, corpus["min_chunk_size"])
    chunk_overlap = cast(int, corpus["chunk_overlap"])
    policy_digest = hashlib.sha256(
        json.dumps(
            {
                "chunk_overlap": chunk_overlap,
                "chunk_size": chunk_size,
                "min_chunk_size": min_chunk_size,
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    splitter = RecursiveSplitter()

    for case in corpus["cases"]:
        filename = cast(str, case["filename"])
        source = cast(str, case["source"])
        language = detect_code_language(filename=filename)
        assert language == case["expected_language"]
        mode = (
            CodeChunkExtractionModeV1.SYNTAX_AWARE
            if language in SYNTAX_AWARE_LANGUAGES_V1023
            else CodeChunkExtractionModeV1.SEPARATOR_FALLBACK
        )
        assert mode.value == case["expected_mode"]

        first = splitter.split(
            source,
            language=language,
            chunk_size=chunk_size,
            min_chunk_size=min_chunk_size,
            chunk_overlap=chunk_overlap,
        )
        second = splitter.split(
            source,
            language=language,
            chunk_size=chunk_size,
            min_chunk_size=min_chunk_size,
            chunk_overlap=chunk_overlap,
        )
        analysis = _project_analysis(
            source=source,
            language=language,
            mode=mode,
            split_chunks=first,
            policy_digest=policy_digest,
        )
        replay = _project_analysis(
            source=source,
            language=language,
            mode=mode,
            split_chunks=second,
            policy_digest=policy_digest,
        )

        validate_code_blob_analysis_source_v1(analysis, source)
        assert analysis.chunks
        assert canonical_code_blob_analysis_bytes_v1(analysis) == (
            canonical_code_blob_analysis_bytes_v1(replay)
        )
        for fragment in case["required_chunk_fragments"]:
            assert any(fragment in chunk.text for chunk in analysis.chunks), (filename, fragment)
