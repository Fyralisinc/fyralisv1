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
