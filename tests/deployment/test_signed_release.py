import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

import scripts.publish_release as publisher
import scripts.verify_signed_release as verifier
from fyralis.app.release import build_release_manifest, load_release_policy


def artifacts(tmp_path):
    wheel = tmp_path / "wheel" / "fyralis-0.1.0-py3-none-any.whl"
    wheel.parent.mkdir()
    wheel.write_bytes(b"wheel-fixture")
    sbom, scan, manifest, bundle = (
        tmp_path / n
        for n in [
            "sbom.cdx.json",
            "grype-report.json",
            "release-manifest.json",
            "manifest.sigstore.json",
        ]
    )
    sbom.write_text(
        json.dumps(
            {
                "bomFormat": "CycloneDX",
                "specVersion": "1.6",
                "components": [{"name": "fyralis", "version": "0.1.0"}],
            }
        )
    )
    built = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    scan.write_text(
        json.dumps(
            {"descriptor": {"db": {"status": {"built": built, "valid": True}}}, "matches": []}
        )
    )

    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    value = build_release_manifest(
        source_revision="a" * 40,
        source_tree_digest="b" * 64,
        uv_lock_digest="c" * 64,
        wheel_filename=wheel.name,
        wheel_digest=sha(wheel),
        image_digest="sha256:" + "d" * 64,
        sbom_digest=sha(sbom),
        scan_report_digest=sha(scan),
        scan_database_built_at=built,
    )
    manifest.write_text(json.dumps(value))
    bundle.write_text("cryptographic-bundle-fixture")
    return manifest, bundle, wheel, sbom, scan, value


def environment(value):
    return {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REPOSITORY": "Fyralisinc/fyralisv1",
        "GITHUB_REF": "refs/tags/v0.1.0",
        "GITHUB_WORKFLOW_REF": (
            "Fyralisinc/fyralisv1/.github/workflows/release.yml@refs/tags/v0.1.0"
        ),
        "GITHUB_SHA": value["source"]["revision"],
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "test-private-token",
        "ACTIONS_ID_TOKEN_REQUEST_URL": "https://oidc.invalid",
    }


@pytest.mark.parametrize(
    "fault",
    [
        "GITHUB_ACTIONS",
        "GITHUB_EVENT_NAME",
        "GITHUB_REPOSITORY",
        "GITHUB_REF",
        "GITHUB_WORKFLOW_REF",
        "GITHUB_SHA",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
    ],
)
def test_publisher_rejects_wrong_context_then_accepts_exact_context(tmp_path, fault):
    *_, value = artifacts(tmp_path)
    env = environment(value)
    env[fault] = "wrong"
    if fault == "ACTIONS_ID_TOKEN_REQUEST_TOKEN":
        env[fault] = ""
    with pytest.raises(RuntimeError, match="exact release tag/workflow"):
        publisher.validate_publisher_identity(value, env)
    publisher.validate_publisher_identity(value, environment(value))


def test_signed_manifest_and_image_both_require_pinned_crypto_verification(tmp_path, monkeypatch):
    manifest, bundle, wheel, sbom, scan, value = artifacts(tmp_path)
    calls = []

    def run(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="verified", stderr="")

    monkeypatch.setattr(verifier, "_run", run)
    assert (
        verifier.verify_signed_release(manifest, bundle, wheel=wheel, sbom=sbom, scan_report=scan)
        == value
    )
    assert len(calls) == 2 and "verify-blob" in calls[0] and "verify" in calls[1]
    assert calls[1][-1] == value["image"]["repository"] + "@" + value["image"]["digest"]
    for command in calls:
        assert "--certificate-oidc-issuer" in command and "--certificate-identity-regexp" in command
        assert load_release_policy()["signing"]["identity_regexp"] in command
        assert not any("insecure" in arg or "ignore" in arg for arg in command)
    # Artifact correction succeeds through the same verification boundary.
    wheel.write_bytes(b"tampered")
    with pytest.raises(RuntimeError, match="artifact validation"):
        verifier.verify_signed_release(manifest, bundle, wheel=wheel, sbom=sbom, scan_report=scan)
    assert len(calls) == 2
    wheel.write_bytes(b"wheel-fixture")
    verifier.verify_signed_release(manifest, bundle, wheel=wheel, sbom=sbom, scan_report=scan)
    assert len(calls) == 4


@pytest.mark.parametrize("fault", ["signature_rejected", "during_verification"])
def test_signature_failure_and_bundle_race_cannot_complete(tmp_path, monkeypatch, fault):
    manifest, bundle, wheel, sbom, scan, _ = artifacts(tmp_path)

    def run(command):
        if fault == "signature_rejected":
            raise RuntimeError("cryptographic verification rejected")
        bundle.write_text("replacement")
        return subprocess.CompletedProcess(command, 0, stdout="verified", stderr="")

    monkeypatch.setattr(verifier, "_run", run)
    with pytest.raises(RuntimeError, match=r"rejected|changed during verification"):
        verifier.verify_signed_release(manifest, bundle, wheel=wheel, sbom=sbom, scan_report=scan)


@pytest.mark.parametrize("fault", [None, "archive", "push_digest", "signature"])
def test_publisher_qualifies_before_remote_actions_and_verifies_before_receipt(
    tmp_path, monkeypatch, fault
):
    _manifest, bundle, _wheel, _sbom, _scan, value = artifacts(tmp_path)
    bundle.unlink()
    calls = []
    for k, v in environment(value).items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(publisher, "_source_snapshot", lambda _: ("a" * 40, "", "b" * 64))

    def run(command):
        calls.append(command)
        if command[:2] == ["git", "rev-parse"]:
            out = "a" * 40
        elif command[:2] == ["docker", "load"]:
            out = "Loaded image: qualified:local\n"
        elif command[:3] == ["docker", "image", "inspect"]:
            out = json.dumps({"digest": "sha256:" + ("e" if fault == "archive" else "d") * 64})
        elif command[:2] == ["docker", "push"]:
            out = "digest: sha256:" + ("e" if fault == "push_digest" else "d") * 64
        else:
            out = ""
        return subprocess.CompletedProcess(command, 0, stdout=out, stderr="")

    monkeypatch.setattr(publisher, "_run", run)

    def verify(*args, **kwargs):
        assert any("sign-blob" in command for command in calls)
        if fault == "signature":
            raise RuntimeError("signature rejected")
        return value

    monkeypatch.setattr(publisher, "verify_signed_release", verify)
    if fault:
        with pytest.raises(RuntimeError, match=r"digest|signature"):
            publisher.publish_release(tmp_path)
        assert not (tmp_path / "published-release.json").exists()
        if fault == "archive":
            assert not any(c[:2] == ["docker", "push"] for c in calls)
        if fault == "push_digest":
            assert not any("sign" in c for c in calls)
    else:
        publisher.publish_release(tmp_path)
        assert json.loads((tmp_path / "published-release.json").read_text())["image"].endswith(
            value["image"]["digest"]
        )
        sign = next(c for c in calls if "sign" in c)
        assert sign[-1].endswith("@" + value["image"]["digest"])
        assert "test-private-token" not in json.dumps(calls)


def test_release_workflow_is_tag_only_pinned_and_orders_build_before_publish():
    p = Path(".github/workflows/release.yml")
    doc = yaml.safe_load(p.read_text())
    trigger = doc.get("on", doc.get(True))
    assert trigger == {"push": {"tags": ["v*"]}}
    job = doc["jobs"]["release"]
    assert job["permissions"] == {"contents": "read", "packages": "write", "id-token": "write"}
    assert job["environment"] == "release"
    steps = job["steps"]
    commands = [s.get("run", "") for s in steps]
    assert next(i for i, c in enumerate(commands) if "scripts.build_release" in c) < next(
        i for i, c in enumerate(commands) if "scripts.publish_release" in c
    )
    for step in steps:
        if "uses" in step:
            assert len(step["uses"].split("@")[1]) == 40
    # Runner paths must be evaluated after a runner exists, at the consuming step.
    assert "env" not in job
    stage = next(s for s in steps if "scripts.fetch_pinned_code_model" in s.get("run", ""))
    build = next(s for s in steps if "scripts.build_release" in s.get("run", ""))
    publish = next(s for s in steps if "scripts.publish_release" in s.get("run", ""))
    assert build["env"]["RELEASE_OUTPUT"].startswith("${{ runner.temp }}")
    assert build["env"]["RELEASE_OUTPUT"] == "${{ runner.temp }}/fyralis-release"
    assert publish["env"]["RELEASE_OUTPUT"] == build["env"]["RELEASE_OUTPUT"]
    assert stage["env"]["CODE_MODEL_ROOT"] == "${{ runner.temp }}/fyralis-code-model"
    assert build["env"]["CODE_MODEL_ROOT"] == stage["env"]["CODE_MODEL_ROOT"]


def test_deployment_rejects_unverified_signature_before_rendering(tmp_path, monkeypatch):
    import scripts.check_deployment as deployment

    manifest, bundle, wheel, sbom, scan, _value = artifacts(tmp_path)
    calls = []

    def reject(*args, **kwargs):
        calls.append(True)
        raise RuntimeError("signature not verified")

    def never_render(*args, **kwargs):
        raise AssertionError("unverified release reached deployment rendering")

    monkeypatch.setattr(deployment, "verify_signed_release", reject)
    monkeypatch.setattr(deployment, "render_chart", never_render)
    result = deployment.main(
        [
            "--helm",
            str(tmp_path / "helm"),
            "--values",
            str(tmp_path / "values.json"),
            "--manifest",
            str(manifest),
            "--signature-bundle",
            str(bundle),
            "--wheel",
            str(wheel),
            "--sbom",
            str(sbom),
            "--scan-report",
            str(scan),
        ]
    )
    assert result == 1 and calls == [True]


@pytest.mark.parametrize("fault", ["repository", "self_reported_signature", "runtime"])
def test_signed_release_rejects_invalid_full_manifest_before_crypto(tmp_path, monkeypatch, fault):
    manifest, bundle, wheel, sbom, scan, value = artifacts(tmp_path)
    if fault == "repository":
        value["image"]["repository"] = "registry.invalid/another-image"
    elif fault == "self_reported_signature":
        value["signature"]["status"] = "verified_keyless"
    else:
        value["runtime"]["python_version"] = "3.12.14"
    manifest.write_text(json.dumps(value))

    def never(*args, **kwargs):
        raise AssertionError("invalid candidate reached native signing/verification")

    monkeypatch.setattr(verifier, "_run", never)
    monkeypatch.setattr(publisher, "_run", never)
    with pytest.raises(ValueError):
        verifier.verify_signed_release(manifest, bundle, wheel=wheel, sbom=sbom, scan_report=scan)
    with pytest.raises(ValueError):
        publisher.publish_release(tmp_path)
