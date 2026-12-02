from types import SimpleNamespace

import pytest

from tests.support import jagadamba_model


def test_real_model_guard_uses_same_completed_browser_release(tmp_path, monkeypatch):
    release = tmp_path / "release"
    release.mkdir()
    (release / "release.json").write_text("installed release")
    fixture = tmp_path / "browser.py"
    fixture.write_text("original browser implementation")
    proof = tmp_path / "g2.json"
    scope = {
        "release_root": release,
        "fixture_sha256": "a" * 64,
        "configuration_sha256": "b" * 64,
        "runner_sources": (fixture,),
    }
    profile = SimpleNamespace(profile="jagadamba")
    monkeypatch.setattr(jagadamba_model, "verify_release", lambda *args, **kwargs: profile)
    evidence = {
        "invoice_keys": ["tenant:supplier:A", "tenant:supplier:B", "tenant:supplier:C"],
        "source_revisions": ["imp-a-1", "imp-b-2", "imp-c-3"],
        "expectation_id": "signed-expectation-B",
        "corrected_expectation_id": "signed-expectation-B",
        "expectation_sha256": "d" * 64,
        "corrected_expectation_sha256": "d" * 64,
        "intermediate_work_id": "work-b-before",
        "corrected_work_id": "work-b-after",
        "published_version": "saved-method-v1",
        "reuse_version": "saved-method-v1",
        "physical_model_calls": 0,
        "checks": dict.fromkeys(jagadamba_model.REQUIRED_CHECKS, True),
    }

    with pytest.raises(PermissionError):
        jagadamba_model.require_deterministic_proof(proof, **scope)
    with pytest.raises(ValueError):
        jagadamba_model.write_deterministic_proof(
            proof,
            evidence=evidence | {"invoice_keys": ["A", "A", "C"]},
            **scope,
        )
    assert not proof.exists()

    jagadamba_model.write_deterministic_proof(proof, evidence=evidence, **scope)
    guard = jagadamba_model.require_deterministic_proof(proof, **scope)
    guard()
    with pytest.raises(PermissionError):
        jagadamba_model.require_deterministic_proof(
            proof,
            **(scope | {"configuration_sha256": "c" * 64}),
        )
    profile.profile = "default"
    with pytest.raises(PermissionError):
        guard()
    profile.profile = "jagadamba"
    guard()
    executable = tmp_path / "held-model-cli"
    executable.write_text("test executable")
    monkeypatch.setattr(jagadamba_model.shutil, "which", lambda name: str(executable))
    with jagadamba_model.open_real_models(
        proof_path=proof,
        receipt_dir=tmp_path / "contacts",
        **scope,
    ) as models:
        assert models.usage()["physical_calls"] == 0
        with pytest.raises(ValueError):
            models.verified_usage()
    fixture.write_text("new unverified browser implementation")
    with pytest.raises(PermissionError):
        guard()
