import hashlib
import importlib
import importlib.metadata
import json
import os
from collections.abc import Callable
from itertools import pairwise
from typing import Literal, Protocol, cast

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .selection import CodePathSelectionV1
from .tree_sitter import (
    GoStructuralAnalyzerV1,
    PythonStructuralAnalyzerV1,
    RustStructuralAnalyzerV1,
    StructuralAnalysisV1,
)
from .types import (
    CodeBlobAnalysisV1,
    CodeChunkExtractionModeV1,
    CodeChunkV1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSymbolV1,
    ExtractedCodeChunkV1,
    derive_extracted_code_chunk_id_v1,
    validate_code_blob_analysis_source_v1,
)

COCOINDEX_VERSION_V1 = "1.0.23"
COCOINDEX_EXTRACTOR_ID_V1 = "cocoindex-recursive-splitter"
COCOINDEX_GRAMMAR_PROFILE_V1 = ("cocoindex-core@1.0.23",)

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
COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-cocoindex-grammar-bundle-v1\x00"
        + COCOINDEX_VERSION_V1
        + "\x00"
        + "\x00".join(sorted(_SYNTAX_AWARE_LANGUAGES_V1023))
    ).encode("utf-8")
).hexdigest()
COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-cocoindex-code-selection-v1\x00"
        + COCOINDEX_VERSION_V1
        + "\x00syntax-aware-only\x00exclude-vcs-venv-node_modules-vendor-dist-build"
        "\x00exclude-symlink-binary-oversize"
    ).encode("utf-8")
).hexdigest()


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


COCOINDEX_CHUNKING_POLICY_DIGEST_V1 = derive_cocoindex_chunking_policy_digest_v1(
    DEFAULT_COCOINDEX_CHUNKING_POLICY_V1
)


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


class _StructuralAnalyzer(Protocol):
    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1: ...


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
        self._operations: tuple[_SplitterFactory, Callable[..., str | None]] | None = None

    @property
    def policy(self) -> CocoIndexChunkingPolicyV1:
        return self._policy

    def _text_operations(self) -> tuple[_SplitterFactory, Callable[..., str | None]]:
        installed_version = _installed_cocoindex_version()
        if installed_version != COCOINDEX_VERSION_V1:
            raise RuntimeError(
                "CocoIndex version mismatch: "
                f"expected {COCOINDEX_VERSION_V1}, found {installed_version}"
            )
        if self._operations is None:
            self._operations = _load_text_operations()
        return self._operations

    def detect_language(self, *, filename: str) -> str | None:
        _validate_filename(filename)
        _, detect_language = self._text_operations()
        return detect_language(filename=filename)

    def select_syntax_path(self, path: str) -> CodePathSelectionV1:
        language = self.detect_language(filename=path)
        if language is None:
            return CodePathSelectionV1(language=None, exclusion_reason="unsupported_language")
        if language not in _SYNTAX_AWARE_LANGUAGES_V1023:
            return CodePathSelectionV1(
                language=None,
                exclusion_reason="unsupported_syntax_language",
            )
        return CodePathSelectionV1(language=language, exclusion_reason=None)

    def analyze(self, *, filename: str, source: str) -> CodeBlobAnalysisV1:
        _validate_filename(filename)
        if type(source) is not str:
            raise TypeError("code source must be exact str")

        splitter_factory, detect_language = self._text_operations()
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


def _validate_filename(filename: str) -> None:
    if type(filename) is not str:
        raise TypeError("code filename must be exact str")
    if not filename.strip():
        raise ValueError("code filename must be non-empty")
    if "\x00" in filename or "\n" in filename or "\r" in filename:
        raise ValueError("code filename contains forbidden control characters")


def _graph_digest(domain: bytes, value: object) -> str:
    encoded = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(domain + b"\x00" + encoded).hexdigest()


class CocoIndexStructuralAnalyzerV1:
    _PRODUCER = "fyralis-cocoindex-structure"
    _PRODUCER_VERSION = "1"

    def __init__(
        self,
        *,
        analyzer: CocoIndexCodeAnalyzerV1 | None = None,
    ) -> None:
        self._analyzer = analyzer or CocoIndexCodeAnalyzerV1()
        self._symbol_analyzers: dict[str, _StructuralAnalyzer] = {
            "go": GoStructuralAnalyzerV1(),
            "python": PythonStructuralAnalyzerV1(),
            "rust": RustStructuralAnalyzerV1(),
        }

    @property
    def blob_analyzer(self) -> CocoIndexCodeAnalyzerV1:
        return self._analyzer

    @property
    def symbol_enrichment_languages(self) -> frozenset[str]:
        return frozenset(self._symbol_analyzers)

    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1:
        if type(source) is not bytes:
            raise TypeError("CocoIndex structural source must be exact bytes")
        text = source.decode("utf-8", errors="strict")
        blob_analysis = self._analyzer.analyze(filename=path, source=text)
        if blob_analysis.extraction_mode is not CodeChunkExtractionModeV1.SYNTAX_AWARE:
            raise ValueError("CocoIndex generation analysis requires syntax-aware capability")

        chunks = tuple(
            CodeChunkV1(
                chunk_id="chunk_v1_"
                + _graph_digest(
                    b"fyralis-code-chunk-v1",
                    [
                        generation_id,
                        path,
                        ("cocoindex", item.chunk_id),
                        item.start_line,
                        (
                            max(item.start_line, item.end_line - 1)
                            if item.end_column == 1
                            else item.end_line
                        ),
                        item.content_digest,
                    ],
                ),
                generation_id=generation_id,
                path=path,
                structural_path=("cocoindex", item.chunk_id),
                start_line=item.start_line,
                end_line=(
                    max(item.start_line, item.end_line - 1)
                    if item.end_column == 1
                    else item.end_line
                ),
                content_digest=item.content_digest,
                text=item.text,
            )
            for item in blob_analysis.chunks
        )
        edges = list(self._chunk_edges(generation_id, path, chunks))
        symbols: tuple[CodeSymbolV1, ...] = ()
        enrichment_errors: tuple[str, ...] = ()
        language = blob_analysis.detected_language
        if language in self._symbol_analyzers:
            enrichment = self._symbol_analyzers[language].analyze(generation_id, path, source)
            symbols = enrichment.symbols
            enrichment_errors = enrichment.parse_error_digests
            edges.extend(
                self._remap_enrichment_edges(
                    generation_id=generation_id,
                    generic_chunks=chunks,
                    enrichment=enrichment,
                )
            )
        return StructuralAnalysisV1(
            chunks=chunks,
            symbols=symbols,
            edges=tuple(sorted(edges, key=lambda item: item.edge_id)),
            # CocoIndex owns generic chunk extraction in this profile. The owned
            # language analyzers add symbols and relationships opportunistically;
            # their diagnostics must not turn successfully extracted chunks into
            # a failed file claim.
            parse_error_digests=(),
            enrichment_error_digests=enrichment_errors,
        )

    @staticmethod
    def _remap_enrichment_edges(
        *,
        generation_id: str,
        generic_chunks: tuple[CodeChunkV1, ...],
        enrichment: StructuralAnalysisV1,
    ) -> tuple[CodeEdgeV1, ...]:
        generic_by_owned: dict[str, CodeChunkV1] = {}
        for owned in enrichment.chunks:
            candidates = [
                generic
                for generic in generic_chunks
                if generic.start_line <= owned.end_line and generic.end_line >= owned.start_line
            ]
            if not candidates:
                continue

            def rank(
                generic: CodeChunkV1,
                owned_start_line: int = owned.start_line,
                owned_end_line: int = owned.end_line,
            ) -> tuple[int, int, int, int, str]:
                contains = (
                    generic.start_line <= owned_start_line and generic.end_line >= owned_end_line
                )
                overlap = (
                    min(generic.end_line, owned_end_line)
                    - max(generic.start_line, owned_start_line)
                    + 1
                )
                return (
                    0 if contains else 1,
                    -overlap,
                    generic.end_line - generic.start_line,
                    generic.start_line,
                    generic.chunk_id,
                )

            generic_by_owned[owned.chunk_id] = min(candidates, key=rank)

        def remap(reference: CodeNodeReferenceV1) -> CodeNodeReferenceV1 | None:
            if reference.node_kind is not CodeNodeKindV1.CHUNK:
                return reference
            replacement = generic_by_owned.get(reference.node_key)
            if replacement is None:
                return None
            return CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.CHUNK,
                node_key=replacement.chunk_id,
            )

        output: list[CodeEdgeV1] = []
        seen: set[tuple[str, str, str, str, str, str]] = set()
        for edge in enrichment.edges:
            source = remap(edge.source)
            target = None if edge.target is None else remap(edge.target)
            if source is None or (edge.target is not None and target is None) or source == target:
                continue
            target_key = edge.unresolved_target_locator if target is None else target.node_key
            target_kind = "unresolved" if target is None else target.node_kind.value
            key = (
                source.model_dump_json(),
                edge.relationship.value,
                target_kind,
                target_key or "",
                edge.producer,
                edge.producer_version,
            )
            if key in seen:
                continue
            seen.add(key)
            edge_id = "edge_v1_" + _graph_digest(
                b"fyralis-code-edge-v1",
                [
                    generation_id,
                    source.model_dump(mode="json"),
                    edge.relationship.value,
                    None if target is None else target.model_dump(mode="json"),
                    edge.producer,
                    edge.producer_version,
                ],
            )
            output.append(
                edge.model_copy(
                    update={
                        "edge_id": edge_id,
                        "source": source,
                        "target": target,
                    }
                )
            )
        return tuple(output)

    @classmethod
    def _chunk_edges(
        cls,
        generation_id: str,
        path: str,
        chunks: tuple[CodeChunkV1, ...],
    ) -> tuple[CodeEdgeV1, ...]:
        edges: list[CodeEdgeV1] = []

        def add(
            source: CodeNodeReferenceV1,
            relationship: CodeEdgeRelationshipV1,
            target: CodeNodeReferenceV1,
        ) -> None:
            edge_id = "edge_v1_" + _graph_digest(
                b"fyralis-code-edge-v1",
                [
                    generation_id,
                    source.model_dump(mode="json"),
                    relationship.value,
                    target.model_dump(mode="json"),
                    cls._PRODUCER,
                    cls._PRODUCER_VERSION,
                ],
            )
            edges.append(
                CodeEdgeV1(
                    edge_id=edge_id,
                    generation_id=generation_id,
                    source=source,
                    relationship=relationship,
                    target=target,
                    unresolved_target_locator=None,
                    authority=CodeEdgeAuthorityV1.STRUCTURAL_EXACT,
                    producer=cls._PRODUCER,
                    producer_version=cls._PRODUCER_VERSION,
                )
            )

        file_ref = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.FILE, node_key=path)
        chunk_refs = tuple(
            CodeNodeReferenceV1(node_kind=CodeNodeKindV1.CHUNK, node_key=chunk.chunk_id)
            for chunk in chunks
        )
        for chunk_ref in chunk_refs:
            add(file_ref, CodeEdgeRelationshipV1.CONTAINS, chunk_ref)
        for previous, following in pairwise(chunk_refs):
            add(previous, CodeEdgeRelationshipV1.NEXT, following)
            add(following, CodeEdgeRelationshipV1.PREVIOUS, previous)
        return tuple(edges)
