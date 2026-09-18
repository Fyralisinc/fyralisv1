import hashlib
import importlib
import importlib.metadata
import json
import os
from collections.abc import Callable
from typing import Literal, Protocol, cast

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .types import (
    CodeBlobAnalysisV1,
    CodeChunkExtractionModeV1,
    ExtractedCodeChunkV1,
    derive_extracted_code_chunk_id_v1,
    validate_code_blob_analysis_source_v1,
)

COCOINDEX_VERSION_V1 = "1.0.23"
COCOINDEX_EXTRACTOR_ID_V1 = "cocoindex-recursive-splitter"

# Exact built-in Tree-sitter capability of CocoIndex Core 1.0.23. Language detection covers
# additional extensions, but those languages deliberately report separator fallback.
_SYNTAX_AWARE_LANGUAGES_V1023 = frozenset(
    {
        "astro",
        "bash",
        "c",
        "cmake",
        "cpp",
        "csharp",
        "css",
        "dart",
        "dtd",
        "elm",
        "fortran",
        "go",
        "hcl",
        "html",
        "java",
        "javascript",
        "json",
        "julia",
        "kotlin",
        "lua",
        "markdown",
        "pascal",
        "php",
        "python",
        "r",
        "ruby",
        "rust",
        "scala",
        "solidity",
        "sql",
        "svelte",
        "swift",
        "toml",
        "tsx",
        "typescript",
        "vue",
        "xml",
        "yaml",
    }
)


class CocoIndexChunkingPolicyV1(Contract):
    schema_version: Literal["cocoindex-chunking-policy-v1"] = "cocoindex-chunking-policy-v1"
    chunk_size: int = Field(default=1_600, ge=1)
    min_chunk_size: int = Field(default=640, ge=1)
    chunk_overlap: int = Field(default=160, ge=0)

    @model_validator(mode="after")
    def sizes_are_coherent(self) -> "CocoIndexChunkingPolicyV1":
        if self.min_chunk_size > self.chunk_size:
            raise ValueError("min_chunk_size must be no larger than chunk_size")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be less than chunk_size")
        return self


DEFAULT_COCOINDEX_CHUNKING_POLICY_V1 = CocoIndexChunkingPolicyV1()


def derive_cocoindex_chunking_policy_digest_v1(policy: CocoIndexChunkingPolicyV1) -> str:
    if type(policy) is not CocoIndexChunkingPolicyV1:
        raise TypeError("chunking policy digest requires exact CocoIndexChunkingPolicyV1")
    validated = CocoIndexChunkingPolicyV1.model_validate(
        policy.model_dump(mode="python"), strict=True
    )
    encoded = json.dumps(
        validated.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(b"fyralis-cocoindex-chunking-policy-v1\x00" + encoded).hexdigest()


class _Position(Protocol):
    line: int
    column: int
    char_offset: int


class _Chunk(Protocol):
    text: str
    start: _Position
    end: _Position


class _Splitter(Protocol):
    def split(
        self,
        text: str,
        chunk_size: int,
        *,
        min_chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        language: str | None = None,
    ) -> list[_Chunk]: ...


class _SplitterFactory(Protocol):
    def __call__(self) -> _Splitter: ...


def _installed_cocoindex_version() -> str:
    try:
        return importlib.metadata.version("cocoindex")
    except importlib.metadata.PackageNotFoundError as error:
        raise RuntimeError(
            "CocoIndex code analysis requires the 'code-index' optional dependency"
        ) from error


def _load_text_operations() -> tuple[_SplitterFactory, Callable[..., str | None]]:
    # CocoIndex checks this before package initialization. Fyralis never permits anonymous usage
    # tracking from this local parsing adapter, regardless of ambient process configuration.
    os.environ["COCOINDEX_DISABLE_USAGE_TRACKING"] = "1"
    try:
        module = importlib.import_module("cocoindex.ops.text")
    except ModuleNotFoundError as error:
        if error.name == "cocoindex":
            raise RuntimeError(
                "CocoIndex code analysis requires the 'code-index' optional dependency"
            ) from error
        raise
    splitter_factory = cast(_SplitterFactory, module.RecursiveSplitter)
    detect_language = cast(Callable[..., str | None], module.detect_code_language)
    return splitter_factory, detect_language


def _line_and_column(source: str, offset: int) -> tuple[int, int]:
    prefix = source[:offset]
    last_newline = prefix.rfind("\n")
    return prefix.count("\n") + 1, offset - last_newline


class CocoIndexCodeAnalyzerV1:
    def __init__(
        self,
        *,
        policy: CocoIndexChunkingPolicyV1 = DEFAULT_COCOINDEX_CHUNKING_POLICY_V1,
    ) -> None:
        if type(policy) is not CocoIndexChunkingPolicyV1:
            raise TypeError("CocoIndex analyzer policy must be exact CocoIndexChunkingPolicyV1")
        self._policy = CocoIndexChunkingPolicyV1.model_validate(
            policy.model_dump(mode="python"), strict=True
        )

    @property
    def policy(self) -> CocoIndexChunkingPolicyV1:
        return self._policy

    def analyze(self, *, filename: str, source: str) -> CodeBlobAnalysisV1:
        if type(filename) is not str:
            raise TypeError("code filename must be exact str")
        if not filename.strip():
            raise ValueError("code filename must be non-empty")
        if "\x00" in filename or "\n" in filename or "\r" in filename:
            raise ValueError("code filename contains forbidden control characters")
        if type(source) is not str:
            raise TypeError("code source must be exact str")

        installed_version = _installed_cocoindex_version()
        if installed_version != COCOINDEX_VERSION_V1:
            raise RuntimeError(
                "CocoIndex version mismatch: "
                f"expected {COCOINDEX_VERSION_V1}, found {installed_version}"
            )
        splitter_factory, detect_language = _load_text_operations()
        language = detect_language(filename=filename)
        mode = (
            CodeChunkExtractionModeV1.SYNTAX_AWARE
            if language in _SYNTAX_AWARE_LANGUAGES_V1023
            else CodeChunkExtractionModeV1.SEPARATOR_FALLBACK
        )
        split_chunks = splitter_factory().split(
            source,
            chunk_size=self._policy.chunk_size,
            min_chunk_size=self._policy.min_chunk_size,
            chunk_overlap=self._policy.chunk_overlap,
            language=language,
        )
        source_bytes = source.encode("utf-8")
        blob_digest = hashlib.sha256(source_bytes).hexdigest()
        policy_digest = derive_cocoindex_chunking_policy_digest_v1(self._policy)
        chunks: list[ExtractedCodeChunkV1] = []
        for split_chunk in split_chunks:
            text = split_chunk.text
            start_char = split_chunk.start.char_offset
            end_char = split_chunk.end.char_offset
            start_byte = len(source[:start_char].encode("utf-8"))
            end_byte = len(source[:end_char].encode("utf-8"))
            start_line, start_column = _line_and_column(source, start_char)
            end_line, end_column = _line_and_column(source, end_char)
            if (split_chunk.start.line, split_chunk.start.column) != (
                start_line,
                start_column,
            ) or (split_chunk.end.line, split_chunk.end.column) != (end_line, end_column):
                raise RuntimeError("CocoIndex returned inconsistent source positions")
            content_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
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

        analysis = CodeBlobAnalysisV1(
            blob_digest=blob_digest,
            source_byte_size=len(source_bytes),
            detected_language=language,
            extraction_mode=mode,
            extractor_id=COCOINDEX_EXTRACTOR_ID_V1,
            extractor_version=COCOINDEX_VERSION_V1,
            chunking_policy_digest=policy_digest,
            chunks=tuple(chunks),
        )
        validate_code_blob_analysis_source_v1(analysis, source)
        return analysis
