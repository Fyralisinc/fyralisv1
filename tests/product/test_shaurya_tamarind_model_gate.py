"""Prove that invalid native evidence and a used allowance block model dispatch."""

from pathlib import Path

import pytest

from tests.support import shaurya_tamarind_models as models


def _proof(directory, scope):
    directory.mkdir()
    receipt = directory / "evidence.json"
    models.write_json(receipt, {"checks": {"signed_native_path": True}})
    path = directory / "result.json"
    models.write_json(
        path,
        {
            "kind": models.KIND,
            "status": "passed",
            "physical_calls": 0,
            "scope": scope,
            "evidence_sha256": models.sha(receipt),
        },
    )
    return path


def test_stale_or_missing_native_proof_blocks_transport_before_dispatch(tmp_path, monkeypatch):
    scope = {"source_sha256": "initial"}
    checks = {"signed_native_path"}

    def current_scope():
        return scope.copy()

    with pytest.raises(PermissionError):
        models.DispatchProof(tmp_path / "absent.json", current_scope, checks)
    path = _proof(tmp_path / "native", scope)
    proof = models.DispatchProof(path, current_scope, checks)
    output = tmp_path / "live"
    live = models.LiveAsk(Path("/synthetic/codex"), output, proof, ("Synthetic",), "test-gate")
    monkeypatch.setattr(live.calls, "invoke", lambda *a, **kw: pytest.fail("Model dispatched"))
    token = models._lane.set("interpretation")
    try:
        scope["source_sha256"] = "changed-after-startup"
        with pytest.raises(PermissionError):
            live.invoke(("/synthetic/codex", "exec"), "Synthetic", tmp_path, 5)
        scope["source_sha256"] = "initial"
        models.write_json(path.parent / "evidence.json", {"checks": {"signed_native_path": False}})
        with pytest.raises(PermissionError):
            live.invoke(("/synthetic/codex", "exec"), "Synthetic", tmp_path, 5)
        assert live.called.total() == 0
    finally:
        live.calls.close()
        models._lane.reset(token)


def test_single_use_allowance_cannot_dispatch_from_a_second_valid_native_receipt(
    tmp_path, monkeypatch
):
    scope = {"fixture": "exact"}
    checks = {"signed_native_path"}
    proof_a = models.DispatchProof(_proof(tmp_path / "native-a", scope), lambda: scope, checks)
    proof_b = models.DispatchProof(_proof(tmp_path / "native-b", scope), lambda: scope, checks)
    claim = tmp_path / "shared-allowance" / "name.json"
    monkeypatch.setattr(models, "allowance_claim", lambda _: claim)
    cli = Path("/synthetic/codex")
    a = models.LiveAsk(cli, tmp_path / "a", proof_a, ("Synthetic",), "synthetic-qualification")
    b = models.LiveAsk(cli, tmp_path / "b", proof_b, ("Synthetic",), "synthetic-qualification")
    dispatches = []
    for live in (a, b):
        monkeypatch.setattr(
            live.calls, "invoke", lambda *_args: dispatches.append("model-transport")
        )
    token = models._lane.set("interpretation")
    try:
        a.invoke((str(cli), "exec"), "Synthetic", tmp_path, 5)
        with pytest.raises(FileExistsError):
            b.invoke((str(cli), "exec"), "Synthetic", tmp_path, 5)
        assert dispatches == ["model-transport"]
    finally:
        a.calls.close()
        b.calls.close()
        models._lane.reset(token)
