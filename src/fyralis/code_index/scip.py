import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import field_validator, model_validator

from fyralis.code_index.types import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeReferenceV1,
    CodeSymbolV1,
)
from fyralis.foundation import Contract

SCIP_PYTHON_VERSION_V1 = "0.6.6"
SCIP_CLI_VERSION_V1 = "0.5.1"
SCIP_PYTHON_NPM_TARBALL_SHA256_V1 = (
    "be8e0a1ec180423c60e9f2c2672c208f49a35ab690ac0f8f1259e4223dbd6e42"
)
SCIP_CLI_LINUX_AMD64_TARBALL_SHA256_V1 = (
    "24b0ba8ee16bca11e7a54b4f289c3783ca81842ebcf5e82844eb3920fe059e04"
)
SCIP_CLI_LINUX_AMD64_BINARY_SHA256_V1 = (
    "234383e78a6582af5f05323924ee9946862cb4efc5da640d06b03389411e55b4"
)
SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1 = (
    "c9f1c9b57162069902771ec76b5f0c4d534346401dee549115dfd5a5b505a87b"
)

_DEFINITION_ROLE = 0x1
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_GENERATION_ID = re.compile(r"^gix_v1_[a-f0-9]{64}$")


class ScipEnrichmentModeV1(StrEnum):
    DISABLED = "disabled"
    QUALIFIED = "qualified"


class ScipIndexerSpecV1(Contract):
    schema_version: Literal["scip-indexer-spec-v1"] = "scip-indexer-spec-v1"
    language: str
    tool_name: str
    tool_version: str
    runner_artifact_sha256: str
    scip_cli_version: str
    scip_cli_artifact_sha256: str
    position_encoding: Literal["utf8_code_unit", "utf16_code_unit"]
    requires_build_environment: bool

    @field_validator("language")
    @classmethod
    def language_is_canonical(cls, value: str) -> str:
        if re.fullmatch(r"[a-z][a-z0-9_+.-]*", value) is None:
            raise ValueError("SCIP language must be a canonical lowercase identifier")
        return value

    @field_validator("tool_name", "tool_version", "scip_cli_version")
    @classmethod
    def tool_identity_is_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("SCIP tool identity must be nonblank")
        return value

    @field_validator("runner_artifact_sha256", "scip_cli_artifact_sha256")
    @classmethod
    def artifact_digest_is_sha256(cls, value: str) -> str:
        if _SHA256.fullmatch(value) is None:
            raise ValueError("SCIP tool artifact digest must be lowercase SHA-256")
        return value


class ScipIndexerMatrixV1(Contract):
    schema_version: Literal["scip-indexer-matrix-v1"] = "scip-indexer-matrix-v1"
    entries: tuple[ScipIndexerSpecV1, ...]

    @field_validator("entries", mode="before")
    @classmethod
    def entries_are_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)):
            return tuple(
                sorted(
                    value,
                    key=lambda item: (
                        item.language
                        if isinstance(item, ScipIndexerSpecV1)
                        else str(item.get("language", ""))
                        if isinstance(item, dict)
                        else ""
                    ),
                )
            )
        return value

    @model_validator(mode="after")
    def has_one_indexer_per_language(self) -> "ScipIndexerMatrixV1":
        if not self.entries:
            raise ValueError("SCIP indexer matrix cannot be empty")
        languages = [entry.language for entry in self.entries]
        if len(languages) != len(set(languages)):
            raise ValueError("SCIP indexer matrix requires one indexer per language")
        return self


def derive_scip_indexer_matrix_digest_v1(matrix: ScipIndexerMatrixV1) -> str:
    if type(matrix) is not ScipIndexerMatrixV1:
        raise TypeError("SCIP matrix digest requires exact ScipIndexerMatrixV1")
    validated = ScipIndexerMatrixV1.model_validate(matrix.model_dump(mode="python"), strict=True)
    encoded = json.dumps(
        validated.model_dump(mode="json"),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(b"fyralis-scip-indexer-matrix-v1\x00" + encoded).hexdigest()


class ScipEnrichmentPolicyV1(Contract):
    schema_version: Literal["scip-enrichment-policy-v1"] = "scip-enrichment-policy-v1"
    mode: ScipEnrichmentModeV1 = ScipEnrichmentModeV1.DISABLED
    indexer_matrix: ScipIndexerMatrixV1 | None = None

    @model_validator(mode="after")
    def mode_and_matrix_are_coherent(self) -> "ScipEnrichmentPolicyV1":
        if self.mode is ScipEnrichmentModeV1.DISABLED and self.indexer_matrix is not None:
            raise ValueError("disabled SCIP cannot configure an indexer matrix")
        if self.mode is ScipEnrichmentModeV1.QUALIFIED and self.indexer_matrix is None:
            raise ValueError("qualified SCIP requires an indexer matrix")
        return self

    @property
    def indexer_matrix_digest(self) -> str | None:
        if self.indexer_matrix is None:
            return None
        return derive_scip_indexer_matrix_digest_v1(self.indexer_matrix)


SCIP_PYTHON_INDEXER_SPEC_V1 = ScipIndexerSpecV1(
    language="python",
    tool_name="scip-python",
    tool_version=SCIP_PYTHON_VERSION_V1,
    runner_artifact_sha256=SCIP_PYTHON_NPM_TARBALL_SHA256_V1,
    scip_cli_version=SCIP_CLI_VERSION_V1,
    scip_cli_artifact_sha256=SCIP_CLI_LINUX_AMD64_BINARY_SHA256_V1,
    position_encoding="utf16_code_unit",
    requires_build_environment=True,
)


@dataclass(frozen=True)
class ScipImportV1:
    indexer: ScipIndexerSpecV1
    indexer_matrix_digest: str
    index_digest: str
    lint_clean: bool
    document_paths: tuple[str, ...]
    document_count: int
    definition_count: int
    mapped_definition_count: int
    reference_count: int
    resolved_reference_count: int
    unresolved_reference_count: int
    references: tuple[CodeReferenceV1, ...]
    edges: tuple[CodeEdgeV1, ...]

    @property
    def language(self) -> str:
        return self.indexer.language

    @property
    def tool_name(self) -> str:
        return self.indexer.tool_name

    @property
    def tool_version(self) -> str:
        return self.indexer.tool_version


# Historical public name retained for callers of the original Python-only adapter.
ScipPythonImportV1 = ScipImportV1


@dataclass(frozen=True)
class ScipImportBundleV1:
    indexer_matrix_digest: str
    index_digest: str
    lint_clean: bool
    document_paths: tuple[str, ...]
    document_count: int
    definition_count: int
    mapped_definition_count: int
    reference_count: int
    resolved_reference_count: int
    unresolved_reference_count: int
    references: tuple[CodeReferenceV1, ...]
    edges: tuple[CodeEdgeV1, ...]
    imports: tuple[ScipImportV1, ...]


def compose_scip_import_bundle_v1(
    *,
    matrix: ScipIndexerMatrixV1,
    imports: tuple[ScipImportV1, ...],
) -> ScipImportBundleV1:
    if type(matrix) is not ScipIndexerMatrixV1:
        raise TypeError("SCIP bundle requires exact ScipIndexerMatrixV1")
    if type(imports) is not tuple or any(type(item) is not ScipImportV1 for item in imports):
        raise TypeError("SCIP bundle requires exact validated import artifacts")
    expected_digest = derive_scip_indexer_matrix_digest_v1(matrix)
    expected = {item.language: item for item in matrix.entries}
    actual = {item.language: item.indexer for item in imports}
    if len(imports) != len(matrix.entries) or actual != expected:
        raise ValueError("SCIP bundle requires exactly one artifact per matrix language")
    if any(
        item.indexer_matrix_digest != expected_digest or item.lint_clean is not True
        for item in imports
    ):
        raise ValueError("SCIP bundle artifact does not match its clean indexer matrix")
    ordered = tuple(sorted(imports, key=lambda item: item.language))
    document_paths = tuple(path for item in ordered for path in item.document_paths)
    if len(document_paths) != len(set(document_paths)):
        raise ValueError("SCIP bundle document coverage overlaps between languages")
    references = tuple(
        sorted(
            (item for value in ordered for item in value.references),
            key=lambda item: item.reference_id,
        )
    )
    edges = tuple(
        sorted((item for value in ordered for item in value.edges), key=lambda item: item.edge_id)
    )
    if len(references) != len({item.reference_id for item in references}):
        raise ValueError("SCIP bundle contains duplicate references")
    if len(edges) != len({item.edge_id for item in edges}):
        raise ValueError("SCIP bundle contains duplicate edges")
    bundle_digest = _digest(
        b"fyralis-scip-import-bundle-v1",
        [[item.language, item.index_digest] for item in ordered],
    )
    return ScipImportBundleV1(
        indexer_matrix_digest=expected_digest,
        index_digest=bundle_digest,
        lint_clean=True,
        document_paths=tuple(sorted(document_paths)),
        document_count=sum(item.document_count for item in ordered),
        definition_count=sum(item.definition_count for item in ordered),
        mapped_definition_count=sum(item.mapped_definition_count for item in ordered),
        reference_count=len(references),
        resolved_reference_count=sum(item.resolved_reference_count for item in ordered),
        unresolved_reference_count=sum(item.unresolved_reference_count for item in ordered),
        references=references,
        edges=edges,
        imports=ordered,
    )


def _digest(domain: bytes, value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(domain + b"\x00" + raw).hexdigest()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _object(value: object, *, context: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{context} must be an object")
    return value


def _array(value: object, *, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{context} must be an array")
    return value


def _only_fields(value: dict[str, Any], allowed: set[str], *, context: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"{context} has unknown field: {sorted(unknown)[0]}")


def _spelling(value: dict[str, Any], camel: str, snake: str, *, default: object = None) -> object:
    if camel in value and snake in value:
        raise ValueError(f"SCIP JSON has ambiguous field spelling: {camel}")
    if camel in value:
        return value[camel]
    return value.get(snake, default)


def _repository_path(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("SCIP document path must be a string")
    segments = value.split("/")
    if (
        value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or any(segment in {"", ".", ".."} for segment in segments)
    ):
        raise ValueError("SCIP document path must be repository-relative")
    return value


def _utf16_offset(line: str, offset: int) -> int:
    if type(offset) is not int or offset < 0:
        raise ValueError("SCIP range offset must be a nonnegative integer")
    units = 0
    for index, character in enumerate(line):
        if units == offset:
            return index
        units += 2 if ord(character) > 0xFFFF else 1
        if units > offset:
            raise ValueError("SCIP UTF-16 offset splits a surrogate pair")
    if units == offset:
        return len(line)
    raise ValueError("SCIP UTF-16 offset exceeds its source line")


def _utf8_offset(line: str, offset: int) -> int:
    if type(offset) is not int or offset < 0:
        raise ValueError("SCIP range offset must be a nonnegative integer")
    units = 0
    for index, character in enumerate(line):
        if units == offset:
            return index
        units += len(character.encode("utf-8"))
        if units > offset:
            raise ValueError("SCIP UTF-8 offset splits a code unit")
    if units == offset:
        return len(line)
    raise ValueError("SCIP UTF-8 offset exceeds its source line")


def _character_offset(line: str, offset: int, position_encoding: str) -> int:
    if position_encoding == "utf8_code_unit":
        return _utf8_offset(line, offset)
    if position_encoding == "utf16_code_unit":
        return _utf16_offset(line, offset)
    raise ValueError("SCIP position encoding is unsupported")


def _range(value: object, source: str, position_encoding: str) -> tuple[int, int, int, int]:
    items = _array(value, context="SCIP range")
    if len(items) == 3:
        start_line, start_character, end_character = items
        end_line = start_line
    elif len(items) == 4:
        start_line, start_character, end_line, end_character = items
    else:
        raise ValueError("SCIP range must contain three or four integers")
    if not all(type(item) is int and item >= 0 for item in items):
        raise ValueError("SCIP range must contain nonnegative integers")
    lines = source.splitlines()
    if start_line >= len(lines) or end_line >= len(lines):
        raise ValueError("SCIP range line exceeds its source document")
    _character_offset(lines[start_line], start_character, position_encoding)
    _character_offset(lines[end_line], end_character, position_encoding)
    if (end_line, end_character) < (start_line, start_character):
        raise ValueError("SCIP range is not ordered")
    return start_line + 1, start_character, end_line + 1, end_character


def _validate_symbol_information(value: object, *, context: str) -> dict[str, Any]:
    item = _object(value, context=context)
    _only_fields(
        item,
        {
            "symbol",
            "documentation",
            "relationships",
            "kind",
            "displayName",
            "display_name",
            "signatureDocumentation",
            "signature_documentation",
            "enclosingSymbol",
            "enclosing_symbol",
        },
        context=context,
    )
    if not isinstance(item.get("symbol"), str) or not item["symbol"]:
        raise ValueError(f"{context} symbol must be nonblank")
    normalized_relationships: list[dict[str, Any]] = []
    for relationship in _array(item.get("relationships", []), context=f"{context} relationships"):
        relation = _object(relationship, context=f"{context} relationship")
        _only_fields(
            relation,
            {
                "symbol",
                "isReference",
                "is_reference",
                "isImplementation",
                "is_implementation",
                "isTypeDefinition",
                "is_type_definition",
                "isDefinition",
                "is_definition",
            },
            context=f"{context} relationship",
        )
        symbol = relation.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            raise ValueError(f"{context} relationship symbol must be nonblank")
        flags = {
            "isReference": _spelling(relation, "isReference", "is_reference", default=False),
            "isImplementation": _spelling(
                relation, "isImplementation", "is_implementation", default=False
            ),
            "isTypeDefinition": _spelling(
                relation, "isTypeDefinition", "is_type_definition", default=False
            ),
            "isDefinition": _spelling(relation, "isDefinition", "is_definition", default=False),
        }
        if any(type(flag) is not bool for flag in flags.values()):
            raise ValueError(f"{context} relationship flags must be booleans")
        normalized_relationships.append({"symbol": symbol, **flags})
    return {"symbol": item["symbol"], "relationships": normalized_relationships}


def _range_text(value: object, source: str, position_encoding: str) -> str:
    start_line, start_character, end_line, end_character = _range(value, source, position_encoding)
    lines = source.splitlines()
    start_offset = _character_offset(lines[start_line - 1], start_character, position_encoding)
    end_offset = _character_offset(lines[end_line - 1], end_character, position_encoding)
    if start_line == end_line:
        return lines[start_line - 1][start_offset:end_offset]
    parts = [lines[start_line - 1][start_offset:]]
    parts.extend(lines[start_line : end_line - 1])
    parts.append(lines[end_line - 1][:end_offset])
    return "\n".join(parts)


def _source_node(path: str, line: int, symbols: tuple[CodeSymbolV1, ...]) -> CodeNodeReferenceV1:
    candidates = [
        symbol
        for symbol in symbols
        if symbol.path == path and symbol.start_line <= line <= symbol.end_line
    ]
    if not candidates:
        return CodeNodeReferenceV1(node_kind=CodeNodeKindV1.FILE, node_key=path)
    selected = min(
        candidates,
        key=lambda item: (item.end_line - item.start_line, -item.start_line, item.symbol_id),
    )
    return CodeNodeReferenceV1(node_kind=CodeNodeKindV1.SYMBOL, node_key=selected.symbol_id)


def import_scip_json_v1(
    payload: bytes,
    *,
    index_digest: str,
    lint_clean: bool,
    generation_id: str,
    sources: dict[str, str],
    symbols: tuple[CodeSymbolV1, ...],
    indexer: ScipIndexerSpecV1,
    indexer_matrix_digest: str | None = None,
) -> ScipImportV1:
    if type(indexer) is not ScipIndexerSpecV1:
        raise TypeError("SCIP import requires exact ScipIndexerSpecV1")
    indexer = ScipIndexerSpecV1.model_validate(indexer.model_dump(mode="python"), strict=True)
    matrix_digest = indexer_matrix_digest or derive_scip_indexer_matrix_digest_v1(
        ScipIndexerMatrixV1(entries=(indexer,))
    )
    if _SHA256.fullmatch(matrix_digest) is None:
        raise ValueError("SCIP indexer matrix digest must be SHA-256")
    if lint_clean is not True:
        raise ValueError("SCIP import requires a clean pinned-CLI lint result")
    if not _SHA256.fullmatch(index_digest):
        raise ValueError("SCIP index digest must be SHA-256")
    if not _GENERATION_ID.fullmatch(generation_id):
        raise ValueError("SCIP import requires a V1 generation ID")
    if not payload:
        raise ValueError("SCIP JSON payload cannot be empty")
    try:
        raw = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("SCIP JSON payload is invalid") from error
    root = _object(raw, context="SCIP index")
    _only_fields(
        root, {"metadata", "documents", "externalSymbols", "external_symbols"}, context="SCIP index"
    )
    metadata = _object(root.get("metadata"), context="SCIP metadata")
    _only_fields(
        metadata,
        {
            "toolInfo",
            "tool_info",
            "projectRoot",
            "project_root",
            "textDocumentEncoding",
            "text_document_encoding",
        },
        context="SCIP metadata",
    )
    tool = _object(_spelling(metadata, "toolInfo", "tool_info"), context="SCIP tool info")
    _only_fields(tool, {"name", "version", "arguments"}, context="SCIP tool info")
    if tool.get("name") != indexer.tool_name or tool.get("version") != indexer.tool_version:
        raise ValueError("SCIP tool identity does not match the pinned indexer")
    arguments = tool.get("arguments", [])
    if not isinstance(arguments, list) or not all(isinstance(item, str) for item in arguments):
        raise ValueError("SCIP tool arguments must be strings")
    if _spelling(metadata, "textDocumentEncoding", "text_document_encoding") not in {"UTF8", 1}:
        raise ValueError("SCIP source encoding must report UTF8")
    project_root = _spelling(metadata, "projectRoot", "project_root")
    if not isinstance(project_root, str) or not project_root.startswith("file:///"):
        raise ValueError("SCIP project root must be an absolute file URI")

    validated_sources = {_repository_path(path): text for path, text in sources.items()}
    if len(validated_sources) != len(sources) or not all(
        isinstance(text, str) for text in validated_sources.values()
    ):
        raise ValueError("SCIP source documents must be unique UTF-8 text")
    validated_symbols = tuple(
        CodeSymbolV1.model_validate(symbol.model_dump(mode="python"), strict=True)
        for symbol in symbols
    )
    if any(symbol.generation_id != generation_id for symbol in validated_symbols):
        raise ValueError("SCIP symbols must belong to the imported generation")

    documents = _array(root.get("documents"), context="SCIP documents")
    parsed_documents: list[tuple[str, list[dict[str, Any]], list[dict[str, Any]]]] = []
    seen_paths: set[str] = set()
    for raw_document in documents:
        document = _object(raw_document, context="SCIP document")
        _only_fields(
            document,
            {
                "relativePath",
                "relative_path",
                "language",
                "positionEncoding",
                "position_encoding",
                "occurrences",
                "symbols",
            },
            context="SCIP document",
        )
        path = _repository_path(_spelling(document, "relativePath", "relative_path"))
        if path in seen_paths:
            raise ValueError("SCIP document paths must be unique")
        seen_paths.add(path)
        if path not in validated_sources:
            raise ValueError("SCIP document path is outside the selected source inventory")
        language = document.get("language")
        if language is not None and language != indexer.language:
            raise ValueError("SCIP document language does not match its pinned indexer")
        raw_position_encoding = _spelling(
            document, "positionEncoding", "position_encoding", default=None
        )
        expected_position_encoding = 1 if indexer.position_encoding == "utf8_code_unit" else 2
        if raw_position_encoding not in {None, expected_position_encoding}:
            raise ValueError("SCIP document position encoding does not match the indexer matrix")
        occurrences: list[dict[str, Any]] = []
        for raw_occurrence in _array(document.get("occurrences", []), context="SCIP occurrences"):
            occurrence = _object(raw_occurrence, context="SCIP occurrence")
            _only_fields(
                occurrence,
                {
                    "range",
                    "TypedRange",
                    "symbol",
                    "symbolRoles",
                    "symbol_roles",
                    "enclosingRange",
                    "enclosing_range",
                    "TypedEnclosingRange",
                    "overrideDocumentation",
                    "override_documentation",
                    "syntaxKind",
                    "syntax_kind",
                    "diagnostics",
                },
                context="SCIP occurrence",
            )
            normalized = {
                "range": occurrence.get("range"),
                "symbol": occurrence.get("symbol"),
                "symbolRoles": _spelling(occurrence, "symbolRoles", "symbol_roles", default=0),
            }
            enclosing = _spelling(occurrence, "enclosingRange", "enclosing_range", default=None)
            if enclosing is not None:
                normalized["enclosingRange"] = enclosing
            occurrences.append(normalized)
        symbol_information = [
            _validate_symbol_information(symbol, context="SCIP symbol information")
            for symbol in _array(document.get("symbols", []), context="SCIP symbols")
        ]
        parsed_documents.append((path, occurrences, symbol_information))
    if seen_paths != set(validated_sources):
        raise ValueError("SCIP documents do not exactly cover selected source files")
    for symbol in _array(
        _spelling(root, "externalSymbols", "external_symbols", default=[]),
        context="SCIP external symbols",
    ):
        _validate_symbol_information(symbol, context="SCIP external symbol")

    definitions: dict[str, CodeNodeReferenceV1] = {}
    global_definition_locators: set[str] = set()
    definition_count = 0
    for path, occurrences, _ in parsed_documents:
        source = validated_sources[path]
        for raw_occurrence in occurrences:
            occurrence = raw_occurrence
            symbol_locator = occurrence.get("symbol")
            roles = occurrence.get("symbolRoles")
            if not isinstance(symbol_locator, str) or not symbol_locator:
                raise ValueError("SCIP occurrence symbol must be nonblank")
            if type(roles) is not int or roles < 0:
                raise ValueError("SCIP occurrence roles must be a nonnegative integer")
            start_line, _, _, _ = _range(occurrence.get("range"), source, indexer.position_encoding)
            if "enclosingRange" in occurrence:
                _range(occurrence["enclosingRange"], source, indexer.position_encoding)
            if not roles & _DEFINITION_ROLE:
                continue
            definition_count += 1
            if not symbol_locator.startswith("local "):
                if symbol_locator in global_definition_locators:
                    raise ValueError("SCIP index contains a duplicate global definition")
                global_definition_locators.add(symbol_locator)
            name = _range_text(occurrence.get("range"), source, indexer.position_encoding)
            if not name or "\n" in name:
                continue
            matches = [
                symbol
                for symbol in validated_symbols
                if symbol.path == path
                and symbol.start_line == start_line
                and symbol.language == indexer.language
                and symbol.qualified_name.rsplit(".", 1)[-1] == name
            ]
            if len(matches) > 1:
                raise ValueError("SCIP definition maps ambiguously to structural symbols")
            if matches:
                definitions[symbol_locator] = CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.SYMBOL,
                    node_key=matches[0].symbol_id,
                )

    references: list[CodeReferenceV1] = []
    edges: list[CodeEdgeV1] = []
    for path, occurrences, _ in parsed_documents:
        source_text = validated_sources[path]
        for raw_occurrence in occurrences:
            occurrence = raw_occurrence
            symbol_locator = occurrence["symbol"]
            roles = occurrence["symbolRoles"]
            if roles & _DEFINITION_ROLE or symbol_locator.startswith("local "):
                continue
            start_line, start_character, end_line, end_character = _range(
                occurrence["range"], source_text, indexer.position_encoding
            )
            source_node = _source_node(path, start_line, validated_symbols)
            target = definitions.get(symbol_locator)
            unresolved = None if target is not None else symbol_locator
            reference_value = [
                generation_id,
                path,
                start_line,
                start_character,
                end_line,
                end_character,
                symbol_locator,
                source_node.model_dump(mode="json"),
                None if target is None else target.model_dump(mode="json"),
                unresolved,
                indexer.tool_name,
                f"{indexer.tool_version}/scip-cli-{indexer.scip_cli_version}",
            ]
            reference = CodeReferenceV1(
                reference_id="reference_v1_"
                + _digest(b"fyralis-code-reference-v1", reference_value),
                generation_id=generation_id,
                path=path,
                start_line=start_line,
                start_character=start_character,
                end_line=end_line,
                end_character=end_character,
                position_encoding=indexer.position_encoding,
                symbol_locator=symbol_locator,
                source=source_node,
                target=target,
                unresolved_target_locator=unresolved,
                authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                producer=indexer.tool_name,
                producer_version=f"{indexer.tool_version}/scip-cli-{indexer.scip_cli_version}",
            )
            edge = CodeEdgeV1(
                edge_id="edge_v1_" + _digest(b"fyralis-code-scip-edge-v1", reference_value),
                generation_id=generation_id,
                source=source_node,
                relationship=CodeEdgeRelationshipV1.REFERENCES,
                target=target,
                unresolved_target_locator=unresolved,
                authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                producer=indexer.tool_name,
                producer_version=f"{indexer.tool_version}/scip-cli-{indexer.scip_cli_version}",
            )
            references.append(reference)
            edges.append(edge)
    relationship_edges: list[CodeEdgeV1] = []
    for _, _, symbol_information in parsed_documents:
        for information in symbol_information:
            source_locator = information["symbol"]
            implementation_source = definitions.get(source_locator)
            if implementation_source is None:
                continue
            for raw_relationship in _array(
                information.get("relationships", []), context="SCIP relationships"
            ):
                relationship = _object(raw_relationship, context="SCIP relationship")
                if relationship.get("isImplementation") is not True:
                    continue
                target_locator = relationship.get("symbol")
                if not isinstance(target_locator, str) or not target_locator:
                    raise ValueError("SCIP relationship symbol must be nonblank")
                target = definitions.get(target_locator)
                unresolved = None if target is not None else target_locator
                relationship_value = [
                    generation_id,
                    source_locator,
                    implementation_source.model_dump(mode="json"),
                    target_locator,
                    None if target is None else target.model_dump(mode="json"),
                    indexer.tool_name,
                    indexer.tool_version,
                ]
                relationship_edges.append(
                    CodeEdgeV1(
                        edge_id="edge_v1_"
                        + _digest(b"fyralis-code-scip-implementation-edge-v1", relationship_value),
                        generation_id=generation_id,
                        source=implementation_source,
                        relationship=CodeEdgeRelationshipV1.IMPLEMENTS,
                        target=target,
                        unresolved_target_locator=unresolved,
                        authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                        producer=indexer.tool_name,
                        producer_version=(
                            f"{indexer.tool_version}/scip-cli-{indexer.scip_cli_version}"
                        ),
                    )
                )
    edges.extend(relationship_edges)
    references.sort(key=lambda item: item.reference_id)
    edges.sort(key=lambda item: item.edge_id)
    if len({item.reference_id for item in references}) != len(references):
        raise ValueError("SCIP import produced duplicate references")
    if len({item.edge_id for item in edges}) != len(edges):
        raise ValueError("SCIP import produced duplicate edges")
    resolved = sum(item.target is not None for item in references)
    return ScipImportV1(
        indexer=indexer,
        indexer_matrix_digest=matrix_digest,
        index_digest=index_digest,
        lint_clean=True,
        document_paths=tuple(sorted(seen_paths)),
        document_count=len(parsed_documents),
        definition_count=definition_count,
        mapped_definition_count=len(definitions),
        reference_count=len(references),
        resolved_reference_count=resolved,
        unresolved_reference_count=len(references) - resolved,
        references=tuple(references),
        edges=tuple(edges),
    )


def import_scip_python_json_v1(
    payload: bytes,
    *,
    index_digest: str,
    lint_clean: bool,
    generation_id: str,
    sources: dict[str, str],
    symbols: tuple[CodeSymbolV1, ...],
) -> ScipImportV1:
    """Compatibility wrapper for the historical pinned Python SCIP fixture."""

    return import_scip_json_v1(
        payload,
        index_digest=index_digest,
        lint_clean=lint_clean,
        generation_id=generation_id,
        sources=sources,
        symbols=symbols,
        indexer=SCIP_PYTHON_INDEXER_SPEC_V1,
        indexer_matrix_digest=SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1,
    )
