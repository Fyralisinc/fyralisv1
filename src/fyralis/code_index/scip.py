import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from fyralis.code_index.types import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeReferenceV1,
    CodeSymbolV1,
)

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

_PRODUCER = "sourcegraph-scip-python"
_PRODUCER_VERSION = "v1/scip-python-0.6.6/scip-cli-0.5.1"
_DEFINITION_ROLE = 0x1
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_GENERATION_ID = re.compile(r"^gix_v1_[a-f0-9]{64}$")
_PYTHON_DEFINITION = re.compile(r"(?:^|[/#])([^\s/`#()]+)(?:#|\(\)\.)$")


@dataclass(frozen=True)
class ScipPythonImportV1:
    index_digest: str
    lint_clean: bool
    document_count: int
    definition_count: int
    mapped_definition_count: int
    reference_count: int
    resolved_reference_count: int
    unresolved_reference_count: int
    references: tuple[CodeReferenceV1, ...]
    edges: tuple[CodeEdgeV1, ...]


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


def _range(value: object, source: str) -> tuple[int, int, int, int]:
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
    _utf16_offset(lines[start_line], start_character)
    _utf16_offset(lines[end_line], end_character)
    if (end_line, end_character) < (start_line, start_character):
        raise ValueError("SCIP range is not ordered")
    return start_line + 1, start_character, end_line + 1, end_character


def _validate_symbol_information(value: object, *, context: str) -> None:
    item = _object(value, context=context)
    _only_fields(
        item,
        {
            "symbol",
            "documentation",
            "relationships",
            "kind",
            "displayName",
            "signatureDocumentation",
            "enclosingSymbol",
        },
        context=context,
    )
    if not isinstance(item.get("symbol"), str) or not item["symbol"]:
        raise ValueError(f"{context} symbol must be nonblank")
    for relationship in _array(item.get("relationships", []), context=f"{context} relationships"):
        relation = _object(relationship, context=f"{context} relationship")
        _only_fields(
            relation,
            {"symbol", "isReference", "isImplementation", "isTypeDefinition", "isDefinition"},
            context=f"{context} relationship",
        )


def _definition_name(symbol: str) -> str | None:
    match = _PYTHON_DEFINITION.search(symbol)
    return None if match is None else match.group(1)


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


def import_scip_python_json_v1(
    payload: bytes,
    *,
    index_digest: str,
    lint_clean: bool,
    generation_id: str,
    sources: dict[str, str],
    symbols: tuple[CodeSymbolV1, ...],
) -> ScipPythonImportV1:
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
    _only_fields(root, {"metadata", "documents", "externalSymbols"}, context="SCIP index")
    metadata = _object(root.get("metadata"), context="SCIP metadata")
    _only_fields(
        metadata,
        {"toolInfo", "projectRoot", "textDocumentEncoding"},
        context="SCIP metadata",
    )
    tool = _object(metadata.get("toolInfo"), context="SCIP tool info")
    _only_fields(tool, {"name", "version"}, context="SCIP tool info")
    if tool != {"name": "scip-python", "version": SCIP_PYTHON_VERSION_V1}:
        raise ValueError("SCIP tool identity does not match the pinned indexer")
    if metadata.get("textDocumentEncoding") != "UTF8":
        raise ValueError("SCIP source encoding must be UTF8")
    project_root = metadata.get("projectRoot")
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
    parsed_documents: list[tuple[str, list[Any]]] = []
    seen_paths: set[str] = set()
    for raw_document in documents:
        document = _object(raw_document, context="SCIP document")
        _only_fields(
            document,
            {"relativePath", "occurrences", "symbols"},
            context="SCIP document",
        )
        path = _repository_path(document.get("relativePath"))
        if path in seen_paths:
            raise ValueError("SCIP document paths must be unique")
        seen_paths.add(path)
        if path not in validated_sources:
            raise ValueError("SCIP document path is outside the selected source inventory")
        occurrences = _array(document.get("occurrences", []), context="SCIP occurrences")
        for symbol in _array(document.get("symbols", []), context="SCIP symbols"):
            _validate_symbol_information(symbol, context="SCIP symbol information")
        parsed_documents.append((path, occurrences))
    if seen_paths != set(validated_sources):
        raise ValueError("SCIP documents do not exactly cover selected source files")
    for symbol in _array(root.get("externalSymbols", []), context="SCIP external symbols"):
        _validate_symbol_information(symbol, context="SCIP external symbol")

    definitions: dict[str, CodeNodeReferenceV1] = {}
    global_definition_locators: set[str] = set()
    definition_count = 0
    for path, occurrences in parsed_documents:
        source = validated_sources[path]
        for raw_occurrence in occurrences:
            occurrence = _object(raw_occurrence, context="SCIP occurrence")
            _only_fields(
                occurrence,
                {"range", "symbol", "symbolRoles", "enclosingRange"},
                context="SCIP occurrence",
            )
            symbol_locator = occurrence.get("symbol")
            roles = occurrence.get("symbolRoles")
            if not isinstance(symbol_locator, str) or not symbol_locator:
                raise ValueError("SCIP occurrence symbol must be nonblank")
            if type(roles) is not int or roles < 0:
                raise ValueError("SCIP occurrence roles must be a nonnegative integer")
            start_line, _, _, _ = _range(occurrence.get("range"), source)
            if "enclosingRange" in occurrence:
                _range(occurrence["enclosingRange"], source)
            if not roles & _DEFINITION_ROLE:
                continue
            definition_count += 1
            if not symbol_locator.startswith("local "):
                if symbol_locator in global_definition_locators:
                    raise ValueError("SCIP index contains a duplicate global definition")
                global_definition_locators.add(symbol_locator)
            name = _definition_name(symbol_locator)
            if name is None:
                continue
            matches = [
                symbol
                for symbol in validated_symbols
                if symbol.path == path
                and symbol.start_line == start_line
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
    for path, occurrences in parsed_documents:
        source_text = validated_sources[path]
        for raw_occurrence in occurrences:
            occurrence = _object(raw_occurrence, context="SCIP occurrence")
            symbol_locator = occurrence["symbol"]
            roles = occurrence["symbolRoles"]
            if roles & _DEFINITION_ROLE or symbol_locator.startswith("local "):
                continue
            start_line, start_character, end_line, end_character = _range(
                occurrence["range"], source_text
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
                _PRODUCER,
                _PRODUCER_VERSION,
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
                position_encoding="utf16_code_unit",
                symbol_locator=symbol_locator,
                source=source_node,
                target=target,
                unresolved_target_locator=unresolved,
                authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                producer=_PRODUCER,
                producer_version=_PRODUCER_VERSION,
            )
            edge = CodeEdgeV1(
                edge_id="edge_v1_" + _digest(b"fyralis-code-scip-edge-v1", reference_value),
                generation_id=generation_id,
                source=source_node,
                relationship=CodeEdgeRelationshipV1.REFERENCES,
                target=target,
                unresolved_target_locator=unresolved,
                authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                producer=_PRODUCER,
                producer_version=_PRODUCER_VERSION,
            )
            references.append(reference)
            edges.append(edge)
    references.sort(key=lambda item: item.reference_id)
    edges.sort(key=lambda item: item.edge_id)
    if len({item.reference_id for item in references}) != len(references):
        raise ValueError("SCIP import produced duplicate references")
    if len({item.edge_id for item in edges}) != len(edges):
        raise ValueError("SCIP import produced duplicate edges")
    resolved = sum(item.target is not None for item in references)
    return ScipPythonImportV1(
        index_digest=index_digest,
        lint_clean=True,
        document_count=len(parsed_documents),
        definition_count=definition_count,
        mapped_definition_count=len(definitions),
        reference_count=len(references),
        resolved_reference_count=resolved,
        unresolved_reference_count=len(references) - resolved,
        references=tuple(references),
        edges=tuple(edges),
    )
