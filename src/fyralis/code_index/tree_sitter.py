import hashlib
import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import PurePosixPath

import tree_sitter_python
from tree_sitter import Language, Node, Parser

from fyralis.code_index.types import (
    CodeChunkV1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSymbolV1,
)

PYTHON_GRAMMAR_ID_V1 = "python@tree-sitter-python-0.25.0"
PYTHON_GRAMMAR_BUNDLE_DIGEST_V1 = hashlib.sha256(
    b"fyralis-tree-sitter-grammar-bundle-v1\x00tree-sitter-python==0.25.0"
).hexdigest()
PYTHON_CHUNKING_POLICY_DIGEST_V1 = hashlib.sha256(
    b"fyralis-python-chunking-v1\x00module-class-function-method-inclusive-lines-lexical-parent-locator"
).hexdigest()
_PRODUCER = "fyralis-tree-sitter-python"
_PRODUCER_VERSION = "v1/tree-sitter-0.25.2/tree-sitter-python-0.25.0"


@dataclass(frozen=True)
class PythonStructuralAnalysisV1:
    chunks: tuple[CodeChunkV1, ...]
    symbols: tuple[CodeSymbolV1, ...]
    edges: tuple[CodeEdgeV1, ...]
    parse_error_digests: tuple[str, ...]


@dataclass(frozen=True)
class _Definition:
    node: Node
    name: str
    kind: str
    qualified_name: str
    structural_path: tuple[str, ...]
    parent_structural_path: tuple[str, ...] | None


def _digest(domain: bytes, value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(domain + b"\x00" + raw).hexdigest()


def _module_name(path: str) -> str:
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) or "__init__"


def _inclusive_lines(node: Node) -> tuple[int, int]:
    return node.start_point.row + 1, max(node.start_point.row + 1, node.end_point.row + 1)


class PythonStructuralAnalyzerV1:
    def analyze(self, generation_id: str, path: str, source: bytes) -> PythonStructuralAnalysisV1:
        parser = Parser(Language(tree_sitter_python.language()))
        tree = parser.parse(source)
        if tree.root_node.has_error:
            errors = self._error_digests(path, tree.root_node)
            return PythonStructuralAnalysisV1((), (), (), errors)
        definitions: list[_Definition] = []
        self._definitions(
            tree.root_node,
            source,
            module=_module_name(path),
            parent=None,
            structural_path=(),
            output=definitions,
        )
        definitions.sort(
            key=lambda item: (item.node.start_byte, item.node.end_byte, item.qualified_name)
        )
        chunks = self._chunks(generation_id, path, source, definitions)
        symbols = tuple(self._symbol(generation_id, path, item) for item in definitions)
        edges = self._edges(generation_id, path, chunks, symbols, definitions)
        return PythonStructuralAnalysisV1(chunks, symbols, edges, ())

    def _definitions(
        self,
        node: Node,
        source: bytes,
        *,
        module: str,
        parent: _Definition | None,
        structural_path: tuple[str, ...],
        output: list[_Definition],
    ) -> None:
        current_parent = parent
        current_path = structural_path
        if node.type in {"class_definition", "function_definition"}:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = source[name_node.start_byte : name_node.end_byte].decode("utf-8")
                kind = (
                    "class"
                    if node.type == "class_definition"
                    else ("method" if parent is not None and parent.kind == "class" else "function")
                )
                qualified = (
                    f"{parent.qualified_name}.{name}" if parent is not None else f"{module}.{name}"
                )
                current_path = (
                    *structural_path,
                    f"{kind}:{name}@{node.start_point.row + 1}",
                )
                current_parent = _Definition(
                    node=node,
                    name=name,
                    kind=kind,
                    qualified_name=qualified,
                    structural_path=current_path,
                    parent_structural_path=None if parent is None else parent.structural_path,
                )
                output.append(current_parent)
        for child in node.children:
            self._definitions(
                child,
                source,
                module=module,
                parent=current_parent,
                structural_path=current_path,
                output=output,
            )

    @staticmethod
    def _error_digests(path: str, root: Node) -> tuple[str, ...]:
        values: list[str] = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == "ERROR" or node.is_missing:
                values.append(
                    _digest(
                        b"fyralis-python-parse-error-v1",
                        [path, node.type, node.start_byte, node.end_byte],
                    )
                )
            stack.extend(reversed(node.children))
        if not values:
            values.append(_digest(b"fyralis-python-parse-error-v1", [path, "root-has-error"]))
        return tuple(sorted(set(values)))

    @staticmethod
    def _chunks(
        generation_id: str,
        path: str,
        source: bytes,
        definitions: list[_Definition],
    ) -> tuple[CodeChunkV1, ...]:
        chunks: list[CodeChunkV1] = []
        if source.strip():
            text = source.decode("utf-8")
            lines = text.splitlines()
            chunks.append(
                CodeChunkV1(
                    chunk_id="chunk_v1_"
                    + _digest(
                        b"fyralis-code-chunk-v1",
                        [
                            generation_id,
                            path,
                            ["module"],
                            1,
                            max(1, len(lines)),
                            hashlib.sha256(source).hexdigest(),
                        ],
                    ),
                    generation_id=generation_id,
                    path=path,
                    structural_path=("module",),
                    start_line=1,
                    end_line=max(1, len(lines)),
                    content_digest=hashlib.sha256(source).hexdigest(),
                    text=text,
                )
            )
        for item in definitions:
            raw = source[item.node.start_byte : item.node.end_byte]
            text = raw.decode("utf-8")
            start, end = _inclusive_lines(item.node)
            content_digest = hashlib.sha256(raw).hexdigest()
            chunks.append(
                CodeChunkV1(
                    chunk_id="chunk_v1_"
                    + _digest(
                        b"fyralis-code-chunk-v1",
                        [generation_id, path, item.structural_path, start, end, content_digest],
                    ),
                    generation_id=generation_id,
                    path=path,
                    structural_path=item.structural_path,
                    start_line=start,
                    end_line=end,
                    content_digest=content_digest,
                    text=text,
                )
            )
        return tuple(chunks)

    @staticmethod
    def _symbol(generation_id: str, path: str, item: _Definition) -> CodeSymbolV1:
        start, end = _inclusive_lines(item.node)
        return CodeSymbolV1(
            symbol_id="symbol_v1_"
            + _digest(
                b"fyralis-code-symbol-v1",
                [generation_id, "python", item.qualified_name, path, start, end],
            ),
            generation_id=generation_id,
            language="python",
            qualified_name=item.qualified_name,
            symbol_kind=item.kind,
            path=path,
            start_line=start,
            end_line=end,
        )

    @staticmethod
    def _edges(
        generation_id: str,
        path: str,
        chunks: tuple[CodeChunkV1, ...],
        symbols: tuple[CodeSymbolV1, ...],
        definitions: list[_Definition],
    ) -> tuple[CodeEdgeV1, ...]:
        edges: list[CodeEdgeV1] = []
        symbols_by_path = {
            definition.structural_path: symbol
            for definition, symbol in zip(definitions, symbols, strict=True)
        }
        chunks_by_path = {item.structural_path: item for item in chunks}

        def add(
            source: CodeNodeReferenceV1,
            relationship: CodeEdgeRelationshipV1,
            target: CodeNodeReferenceV1,
        ) -> None:
            edge_id = "edge_v1_" + _digest(
                b"fyralis-code-edge-v1",
                [
                    generation_id,
                    source.model_dump(mode="json"),
                    relationship.value,
                    target.model_dump(mode="json"),
                    _PRODUCER,
                    _PRODUCER_VERSION,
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
                    producer=_PRODUCER,
                    producer_version=_PRODUCER_VERSION,
                )
            )

        file_ref = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.FILE, node_key=path)
        for item, symbol in zip(definitions, symbols, strict=True):
            symbol_ref = CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.SYMBOL, node_key=symbol.symbol_id
            )
            add(file_ref, CodeEdgeRelationshipV1.DECLARES, symbol_ref)
            if item.parent_structural_path is not None:
                parent = symbols_by_path[item.parent_structural_path]
                add(
                    CodeNodeReferenceV1(node_kind=CodeNodeKindV1.SYMBOL, node_key=parent.symbol_id),
                    CodeEdgeRelationshipV1.CONTAINS,
                    symbol_ref,
                )
            chunk = chunks_by_path[item.structural_path]
            parent_path = item.structural_path[:-1] or ("module",)
            parent_chunk = chunks_by_path[parent_path]
            child_ref = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.CHUNK, node_key=chunk.chunk_id)
            parent_ref = CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.CHUNK, node_key=parent_chunk.chunk_id
            )
            add(parent_ref, CodeEdgeRelationshipV1.CHILD, child_ref)
            add(child_ref, CodeEdgeRelationshipV1.PARENT, parent_ref)
        siblings: dict[tuple[str, ...] | None, list[_Definition]] = {}
        for item in definitions:
            siblings.setdefault(item.parent_structural_path, []).append(item)
        for values in siblings.values():
            for previous, following in pairwise(values):
                previous_chunk = chunks_by_path[previous.structural_path]
                following_chunk = chunks_by_path[following.structural_path]
                previous_ref = CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.CHUNK, node_key=previous_chunk.chunk_id
                )
                following_ref = CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.CHUNK, node_key=following_chunk.chunk_id
                )
                add(previous_ref, CodeEdgeRelationshipV1.NEXT, following_ref)
                add(following_ref, CodeEdgeRelationshipV1.PREVIOUS, previous_ref)
        return tuple(sorted(edges, key=lambda item: item.edge_id))


def rebind_python_analysis_v1(
    analysis: PythonStructuralAnalysisV1, generation_id: str
) -> PythonStructuralAnalysisV1:
    chunk_ids: dict[str, str] = {}
    chunks: list[CodeChunkV1] = []
    for chunk_item in analysis.chunks:
        chunk_id = "chunk_v1_" + _digest(
            b"fyralis-code-chunk-v1",
            [
                generation_id,
                chunk_item.path,
                chunk_item.structural_path,
                chunk_item.start_line,
                chunk_item.end_line,
                chunk_item.content_digest,
            ],
        )
        chunk_ids[chunk_item.chunk_id] = chunk_id
        chunks.append(
            chunk_item.model_copy(update={"generation_id": generation_id, "chunk_id": chunk_id})
        )
    symbol_ids: dict[str, str] = {}
    symbols: list[CodeSymbolV1] = []
    for symbol_item in analysis.symbols:
        symbol_id = "symbol_v1_" + _digest(
            b"fyralis-code-symbol-v1",
            [
                generation_id,
                symbol_item.language,
                symbol_item.qualified_name,
                symbol_item.path,
                symbol_item.start_line,
                symbol_item.end_line,
            ],
        )
        symbol_ids[symbol_item.symbol_id] = symbol_id
        symbols.append(
            symbol_item.model_copy(update={"generation_id": generation_id, "symbol_id": symbol_id})
        )

    def reference(value: CodeNodeReferenceV1) -> CodeNodeReferenceV1:
        key = value.node_key
        if value.node_kind is CodeNodeKindV1.CHUNK:
            key = chunk_ids[key]
        elif value.node_kind is CodeNodeKindV1.SYMBOL:
            key = symbol_ids[key]
        return CodeNodeReferenceV1(node_kind=value.node_kind, node_key=key)

    edges: list[CodeEdgeV1] = []
    for edge_item in analysis.edges:
        source = reference(edge_item.source)
        target = None if edge_item.target is None else reference(edge_item.target)
        edge_id = "edge_v1_" + _digest(
            b"fyralis-code-edge-v1",
            [
                generation_id,
                source.model_dump(mode="json"),
                edge_item.relationship.value,
                None if target is None else target.model_dump(mode="json"),
                edge_item.producer,
                edge_item.producer_version,
            ],
        )
        edges.append(
            edge_item.model_copy(
                update={
                    "generation_id": generation_id,
                    "edge_id": edge_id,
                    "source": source,
                    "target": target,
                }
            )
        )
    return PythonStructuralAnalysisV1(
        chunks=tuple(chunks),
        symbols=tuple(symbols),
        edges=tuple(sorted(edges, key=lambda item: item.edge_id)),
        parse_error_digests=analysis.parse_error_digests,
    )
