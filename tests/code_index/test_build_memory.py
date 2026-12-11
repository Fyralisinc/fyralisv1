import hashlib
import json
import tracemalloc

import pytest

from fyralis.code_index.service import _canonical_digest


@pytest.mark.parametrize(
    "value",
    [
        None,
        {"z": ["é", "😀", "\n", "\\", '"'], "a": {"x": -1.25, "b": True}},
        {"chunks": [], "identity": {"generation": 2}},
    ],
)
def test_streamed_graph_digest_preserves_exact_canonical_identity(value):
    expected = hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    assert _canonical_digest(value) == expected


def test_graph_digest_does_not_allocate_a_repository_sized_serialization():
    # Shared text keeps the input small while its canonical representation is64MiB.
    text = "é" * 32768
    value = {"analyses": {str(i): {"text": text} for i in range(1024)}}
    expected = hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    tracemalloc.start()
    try:
        actual = _canonical_digest(value)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert actual == expected
    assert peak < 4 * 1024 * 1024


@pytest.mark.parametrize(
    "scip,dependencies",
    [
        (None, None),
        (
            {"references": [{"path": 'é/".py'}], "edges": [], "index_digest": "x"},
            {
                "documents": 1,
                "declarations": [{"path": "é.py", "external_locator": "pkg:example"}],
                "ignored_references": 0,
                "edges": [],
            },
        ),
    ],
)
def test_incremental_graph_projection_preserves_existing_canonical_bytes(
    tmp_path, scip, dependencies
):
    from fyralis.code_index import PythonStructuralAnalyzerV1, derive_code_index_generation_id_v1
    from fyralis.code_index.selection import inventory_repository_v1
    from fyralis.code_index.service import _analysis_json, _canonical_graph_digest
    from tests.code_index.test_postgres_runtime import _identity

    identity = _identity()
    generation = derive_code_index_generation_id_v1(identity)
    (tmp_path / "é.py").write_text('def café():\n    return "😀"\n')
    (tmp_path / "z.py").write_text("value = 1\n")
    inventory = inventory_repository_v1(tmp_path, generation)
    analyzer = PythonStructuralAnalyzerV1()
    analyses = {
        entry.file.path: analyzer.analyze(generation, entry.file.path, entry.content)
        for entry in reversed(inventory)
        if not entry.file.excluded
    }
    expected = {
        "identity": identity.model_dump(mode="json"),
        "files": [entry.file.model_dump(mode="json") for entry in inventory],
        "analyses": {path: _analysis_json(value) for path, value in analyses.items()},
        "scip": scip,
        "dependencies": dependencies,
    }
    assert _canonical_graph_digest(
        identity=identity,
        inventory=inventory,
        analyses=analyses,
        scip=scip,
        dependencies=dependencies,
    ) == _canonical_digest(expected)
    assert _canonical_graph_digest(
        identity=identity, inventory=(), analyses={}, scip=scip, dependencies=dependencies
    ) == _canonical_digest(
        {
            "identity": identity.model_dump(mode="json"),
            "files": [],
            "analyses": {},
            "scip": scip,
            "dependencies": dependencies,
        }
    )


def test_graph_projection_does_not_retain_all_dumped_analyses(monkeypatch):
    from fyralis.code_index import service
    from tests.code_index.test_postgres_runtime import _identity

    def projection(_analysis):
        return {"edges": [{"ordinal": n, "text": "é" * 64} for n in range(128)]}

    monkeypatch.setattr(service, "_analysis_json", projection)
    identity = _identity()
    analyses = {f"{n}.py": object() for n in range(256)}
    expected = _canonical_digest(
        {
            "identity": identity.model_dump(mode="json"),
            "files": [],
            "analyses": {path: projection(value) for path, value in analyses.items()},
            "scip": None,
            "dependencies": None,
        }
    )
    tracemalloc.start()
    try:
        actual = service._canonical_graph_digest(
            identity=identity, inventory=(), analyses=analyses, scip=None, dependencies=None
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert actual == expected
    assert peak < 1024 * 1024


@pytest.mark.parametrize("rebound", [False, True])
def test_cached_and_rebound_graph_references_are_bounded_by_distinct_nodes(rebound):
    from pydantic import ValidationError

    from fyralis.code_index import PythonStructuralAnalyzerV1
    from fyralis.code_index.service import (
        CodeIndexIntegrityError,
        _analysis_from_json,
        _analysis_json,
    )
    from fyralis.code_index.tree_sitter import rebind_structural_analysis_v1

    source = "".join(
        f"def worker_{n}(value):\n    return value + {n}\n\n" for n in range(128)
    ).encode()
    original = PythonStructuralAnalyzerV1().analyze("gix_v1_" + "a" * 64, "worker.py", source)
    serialized = _analysis_json(original)
    decoded = _analysis_from_json(serialized)
    assert _analysis_json(decoded) == serialized
    value = rebind_structural_analysis_v1(decoded, "gix_v1_" + "b" * 64) if rebound else decoded
    references = [
        ref for edge in value.edges for ref in (edge.source, edge.target) if ref is not None
    ]
    assert len(references) > len({(r.node_kind, r.node_key) for r in references})
    assert len({id(r) for r in references}) == len({(r.node_kind, r.node_key) for r in references})
    with pytest.raises(ValidationError, match="frozen"):
        references[0].node_key = "changed"
    assert _canonical_digest(_analysis_json(value)) == (
        "c404007b2be4e305804deea27a5c8b83f360144218083aaee7412acb17be8577"
        if rebound
        else "8ad346a5633a6d8e16c29f364e16c047bbbc8d24e791ca205807f21f03888811"
    )

    corrupted = json.loads(json.dumps(serialized))
    corrupted["edges"][0]["source"]["node_kind"] = "unknown-node-kind"
    with pytest.raises(CodeIndexIntegrityError, match="cached code analysis is invalid"):
        _analysis_from_json(corrupted)
