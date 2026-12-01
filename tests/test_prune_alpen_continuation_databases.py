"""Selection proof for pruning copied Alpen continuation databases."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.prune_alpen_continuation_databases import plan_prune


def _bundle(
    root: Path,
    label: str,
    source: str | None,
    parent_hash: str | None,
    status: str = "complete",
    failure_receipt: bool = False,
) -> tuple[Path, str]:
    path = root / f"main-continuation-{label}"
    path.mkdir()
    preparation = {
        "source_database": source,
        "database": label,
        "parent_manifest_sha256": parent_hash,
        "canonical_data_edits": 0,
        "source_database_edits": 0,
    }
    preparation_raw = (json.dumps(preparation) + "\n").encode()
    (path / "preparation.json").write_bytes(preparation_raw)
    manifest = {
        "database": label,
        "source_database": source,
        "parent_manifest_sha256": parent_hash,
        "preparation_sha256": hashlib.sha256(preparation_raw).hexdigest(),
    }
    raw = (json.dumps(manifest) + "\n").encode()
    (path / "manifest.json").write_bytes(raw)
    (path / "progress.json").write_text(json.dumps({"status": status}))
    if failure_receipt:
        (path / "worker.log").write_text("saved failure\n")
    return path, hashlib.sha256(raw).hexdigest()


def test_prunes_verified_ancestors_but_keeps_head_checkpoint_and_external_source(
    tmp_path: Path,
) -> None:
    _, a_hash = _bundle(tmp_path, "a", None, None, status="failed", failure_receipt=True)
    _, b_hash = _bundle(tmp_path, "b", "a", a_hash)
    _, c_hash = _bundle(tmp_path, "c", "b", b_hash)
    head, _ = _bundle(tmp_path, "d", "c", c_hash, status="failed", failure_receipt=True)
    canary = tmp_path / "semantic-canary"
    canary.mkdir()
    (canary / "manifest.json").write_text(json.dumps({"source_database": "b"}))

    candidates, protected = plan_prune(tmp_path, head, {"a", "b", "c", "d"})

    assert [bundle.database for bundle in candidates] == ["a"]
    assert protected["b"] == "source for another run"
    assert protected["c"] == "predecessor checkpoint"
    assert protected["d"] == "current head"
    assert (tmp_path / "main-continuation-a" / "worker.log").read_text() == "saved failure\n"


def test_keeps_unconsumed_branch_and_failed_run_without_receipt(tmp_path: Path) -> None:
    _, a_hash = _bundle(tmp_path, "a", None, None, status="failed")
    _, b_hash = _bundle(tmp_path, "b", "a", a_hash)
    _, c_hash = _bundle(tmp_path, "c", "b", b_hash)
    head, _ = _bundle(tmp_path, "d", "c", c_hash)
    _bundle(tmp_path, "branch", "b", b_hash, status="prepared_not_started")

    candidates, protected = plan_prune(tmp_path, head, {"a", "b", "c", "d", "branch"})

    assert candidates == []
    assert protected["a"] == "failed run has no saved failure receipt"
    assert protected["b"] == "source for another run"
    assert "branch" not in protected  # It is outside the selected lineage.


def test_rejects_broken_parent_manifest_hash(tmp_path: Path) -> None:
    _bundle(tmp_path, "a", None, None)
    head, _ = _bundle(tmp_path, "b", "a", "wrong-hash")

    with pytest.raises(ValueError, match="Parent manifest hash mismatch"):
        plan_prune(tmp_path, head, {"a", "b"})


def test_rejects_changed_preparation_receipt(tmp_path: Path) -> None:
    _, a_hash = _bundle(tmp_path, "a", None, None)
    head, _ = _bundle(tmp_path, "b", "a", a_hash)
    (head / "preparation.json").write_text(json.dumps({"source_database": "other"}))

    with pytest.raises(ValueError, match="Preparation source mismatch"):
        plan_prune(tmp_path, head, {"a", "b"})
