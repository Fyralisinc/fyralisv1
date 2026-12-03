import hashlib
import json
from dataclasses import dataclass
from itertools import pairwise
from pathlib import PurePosixPath

import tree_sitter_go
import tree_sitter_python
import tree_sitter_rust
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
RUST_GRAMMAR_ID_V1 = "rust@tree-sitter-rust-0.24.2"
RUST_CHUNKING_POLICY_DIGEST_V1 = hashlib.sha256(
    b"fyralis-rust-chunking-v1\x00module-item-impl-method-inclusive-lines-lexical-parent-locator"
).hexdigest()
RUST_GRAMMAR_BUNDLE_DIGEST_V1 = hashlib.sha256(
    b"fyralis-tree-sitter-grammar-bundle-v1\x00tree-sitter-rust==0.24.2"
).hexdigest()
GO_GRAMMAR_ID_V1 = "go@tree-sitter-go-0.25.0"
GO_CHUNKING_POLICY_DIGEST_V1 = hashlib.sha256(
    b"fyralis-go-chunking-v1\x00package-type-function-receiver-method-inclusive-lines-locator"
).hexdigest()
GO_GRAMMAR_BUNDLE_DIGEST_V1 = hashlib.sha256(
    b"fyralis-tree-sitter-grammar-bundle-v1\x00tree-sitter-go==0.25.0"
).hexdigest()
MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1 = hashlib.sha256(
    b"fyralis-tree-sitter-grammar-bundle-v1\x00tree-sitter-go==0.25.0\x00"
    b"tree-sitter-python==0.25.0\x00tree-sitter-rust==0.24.2"
).hexdigest()
MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-multi-language-chunking-v1\x00"
        + GO_CHUNKING_POLICY_DIGEST_V1
        + "\x00"
        + PYTHON_CHUNKING_POLICY_DIGEST_V1
        + "\x00"
        + RUST_CHUNKING_POLICY_DIGEST_V1
    ).encode()
).hexdigest()


@dataclass(frozen=True)
class StructuralAnalysisV1:
    chunks: tuple[CodeChunkV1, ...]
    symbols: tuple[CodeSymbolV1, ...]
    edges: tuple[CodeEdgeV1, ...]
    parse_error_digests: tuple[str, ...]
    enrichment_error_digests: tuple[str, ...] = ()


PythonStructuralAnalysisV1 = StructuralAnalysisV1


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


def _structural_analysis_v1(
    *,
    generation_id: str,
    path: str,
    source: bytes,
    language: str,
    definitions: list[_Definition],
    producer: str,
    producer_version: str,
) -> StructuralAnalysisV1:
    chunks = PythonStructuralAnalyzerV1._chunks(generation_id, path, source, definitions)
    symbols = tuple(
        _structural_symbol_v1(generation_id, path, item, language) for item in definitions
    )
    edges = _structural_edges_v1(
        generation_id,
        path,
        chunks,
        symbols,
        definitions,
        producer=producer,
        producer_version=producer_version,
    )
    return StructuralAnalysisV1(chunks, symbols, edges, ())


def _structural_symbol_v1(
    generation_id: str, path: str, item: _Definition, language: str
) -> CodeSymbolV1:
    start, end = _inclusive_lines(item.node)
    return CodeSymbolV1(
        symbol_id="symbol_v1_"
        + _digest(
            b"fyralis-code-symbol-v1",
            [generation_id, language, item.qualified_name, path, start, end],
        ),
        generation_id=generation_id,
        language=language,
        qualified_name=item.qualified_name,
        symbol_kind=item.kind,
        path=path,
        start_line=start,
        end_line=end,
    )


def _structural_edges_v1(
    generation_id: str,
    path: str,
    chunks: tuple[CodeChunkV1, ...],
    symbols: tuple[CodeSymbolV1, ...],
    definitions: list[_Definition],
    *,
    producer: str,
    producer_version: str,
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
                producer,
                producer_version,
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
                producer=producer,
                producer_version=producer_version,
            )
        )

    file_ref = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.FILE, node_key=path)
    for item, symbol in zip(definitions, symbols, strict=True):
        symbol_ref = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.SYMBOL, node_key=symbol.symbol_id)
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


def _parse_error_digests_v1(language: str, path: str, root: Node) -> tuple[str, ...]:
    values: list[str] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            values.append(
                _digest(
                    f"fyralis-{language}-parse-error-v1".encode(),
                    [path, node.type, node.start_byte, node.end_byte],
                )
            )
        stack.extend(reversed(node.children))
    if not values:
        values.append(
            _digest(f"fyralis-{language}-parse-error-v1".encode(), [path, "root-has-error"])
        )
    return tuple(sorted(set(values)))


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


class RustStructuralAnalyzerV1:
    _PRODUCER = "fyralis-tree-sitter-rust"
    _PRODUCER_VERSION = "v1/tree-sitter-0.25.2/tree-sitter-rust-0.24.2"

    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1:
        tree = Parser(Language(tree_sitter_rust.language())).parse(source)
        if tree.root_node.has_error:
            return StructuralAnalysisV1(
                (), (), (), _parse_error_digests_v1("rust", path, tree.root_node)
            )
        definitions: list[_Definition] = []
        self._definitions(
            tree.root_node,
            source,
            namespace="::".join(PurePosixPath(path).with_suffix("").parts),
            parent=None,
            structural_path=(),
            output=definitions,
        )
        definitions.sort(
            key=lambda item: (item.node.start_byte, item.node.end_byte, item.qualified_name)
        )
        return _structural_analysis_v1(
            generation_id=generation_id,
            path=path,
            source=source,
            language="rust",
            definitions=definitions,
            producer=self._PRODUCER,
            producer_version=self._PRODUCER_VERSION,
        )

    def _definitions(
        self,
        node: Node,
        source: bytes,
        *,
        namespace: str,
        parent: _Definition | None,
        structural_path: tuple[str, ...],
        output: list[_Definition],
    ) -> None:
        named_kinds = {
            "struct_item": "struct",
            "enum_item": "enum",
            "union_item": "union",
            "trait_item": "trait",
            "type_item": "type",
            "mod_item": "module",
            "const_item": "constant",
            "static_item": "static",
        }
        current_parent = parent
        current_path = structural_path
        kind = named_kinds.get(node.type)
        name_node = node.child_by_field_name("name")
        name: str | None = None
        if node.type == "impl_item":
            type_node = node.child_by_field_name("type")
            if type_node is not None:
                name = _node_text(type_node, source)
                kind = "impl"
        elif node.type in {"function_item", "function_signature_item"} and name_node is not None:
            name = _node_text(name_node, source)
            kind = (
                "method" if parent is not None and parent.kind in {"impl", "trait"} else "function"
            )
        elif kind is not None and name_node is not None:
            name = _node_text(name_node, source)
        if kind is not None and name is not None:
            qualified = (
                f"{parent.qualified_name}::{name}" if parent is not None else f"{namespace}::{name}"
            )
            if kind == "impl":
                qualified = f"{namespace}::{name}"
            current_path = (*structural_path, f"{kind}:{name}@{node.start_point.row + 1}")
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
                namespace=namespace,
                parent=current_parent,
                structural_path=current_path,
                output=output,
            )


class GoStructuralAnalyzerV1:
    _PRODUCER = "fyralis-tree-sitter-go"
    _PRODUCER_VERSION = "v1/tree-sitter-0.25.2/tree-sitter-go-0.25.0"

    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1:
        tree = Parser(Language(tree_sitter_go.language())).parse(source)
        if tree.root_node.has_error:
            return StructuralAnalysisV1(
                (), (), (), _parse_error_digests_v1("go", path, tree.root_node)
            )
        package = self._package_name(tree.root_node, source, path)
        definitions: list[_Definition] = []
        self._definitions(tree.root_node, source, package=package, output=definitions)
        definitions.sort(
            key=lambda item: (item.node.start_byte, item.node.end_byte, item.qualified_name)
        )
        return _structural_analysis_v1(
            generation_id=generation_id,
            path=path,
            source=source,
            language="go",
            definitions=definitions,
            producer=self._PRODUCER,
            producer_version=self._PRODUCER_VERSION,
        )

    @staticmethod
    def _package_name(root: Node, source: bytes, path: str) -> str:
        for child in root.named_children:
            if child.type == "package_clause":
                for item in child.named_children:
                    if item.type == "package_identifier":
                        return _node_text(item, source)
        return PurePosixPath(path).parent.name or "main"

    def _definitions(
        self, node: Node, source: bytes, *, package: str, output: list[_Definition]
    ) -> None:
        kind: str | None = None
        qualified: str | None = None
        name_node = node.child_by_field_name("name")
        name = None if name_node is None else _node_text(name_node, source)
        if node.type == "type_spec" and name is not None:
            kind = "type"
            qualified = f"{package}.{name}"
        elif node.type == "function_declaration" and name is not None:
            kind = "function"
            qualified = f"{package}.{name}"
        elif node.type == "method_declaration" and name is not None:
            receiver = node.child_by_field_name("receiver")
            receiver_type = None if receiver is None else self._receiver_type(receiver, source)
            if receiver_type is not None:
                kind = "method"
                qualified = f"{package}.{receiver_type}.{name}"
        if kind is not None and name is not None and qualified is not None:
            structural_path = (f"{kind}:{qualified}@{node.start_point.row + 1}",)
            output.append(
                _Definition(
                    node=node,
                    name=name,
                    kind=kind,
                    qualified_name=qualified,
                    structural_path=structural_path,
                    parent_structural_path=None,
                )
            )
        for child in node.children:
            self._definitions(child, source, package=package, output=output)

    @staticmethod
    def _receiver_type(receiver: Node, source: bytes) -> str | None:
        stack = list(receiver.named_children)
        while stack:
            node = stack.pop(0)
            if node.type == "type_identifier":
                return _node_text(node, source)
            stack[0:0] = list(node.named_children)
        return None


def rebind_structural_analysis_v1(
    analysis: StructuralAnalysisV1, generation_id: str
) -> StructuralAnalysisV1:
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

    references: dict[tuple[CodeNodeKindV1, str], CodeNodeReferenceV1] = {}

    def reference(value: CodeNodeReferenceV1) -> CodeNodeReferenceV1:
        key = value.node_key
        if value.node_kind is CodeNodeKindV1.CHUNK:
            key = chunk_ids[key]
        elif value.node_kind is CodeNodeKindV1.SYMBOL:
            key = symbol_ids[key]
        identity = (value.node_kind, key)
        result = references.get(identity)
        if result is None:
            result = CodeNodeReferenceV1(node_kind=value.node_kind, node_key=key)
            references[identity] = result
        return result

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
    return StructuralAnalysisV1(
        chunks=tuple(chunks),
        symbols=tuple(symbols),
        edges=tuple(sorted(edges, key=lambda item: item.edge_id)),
        parse_error_digests=analysis.parse_error_digests,
    )


def rebind_python_analysis_v1(
    analysis: PythonStructuralAnalysisV1, generation_id: str
) -> PythonStructuralAnalysisV1:
    return rebind_structural_analysis_v1(analysis, generation_id)
