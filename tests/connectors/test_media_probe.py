"""No live dispatch through missing proof, authority, changed input or reused study."""

import ast
import hashlib
import json
import subprocess

import pytest

from fyralis.app.media_reading import CliMediaReader
from fyralis.providers import CodexCliProtocolError
from scripts import qualify_media_reading as qualification
from scripts import run_media_reading_probe as probe
from tests.connectors.test_media_reading_core import (
    FakeMediaTransport,
    FakeSpeechTransport,
    audio,
    image,
    pdf,
    visual_reply,
)


def test_ingestion_public_surface_only_adds_media_contracts():
    """Preserve incoming imports/exports and behavior without rerunning unrelated Learning."""
    path = "src/fyralis/ingestion/__init__.py"
    old = ast.parse(
        subprocess.check_output(
            [
                "git",
                "show",
                "89c4e68b125649ff4f6586fbb61097280489e929:" + path,
            ],
            cwd=qualification.ROOT,
            text=True,
        )
    )
    new = ast.parse((qualification.ROOT / path).read_text())

    def nodes(tree):
        return [
            ast.dump(n)
            for n in tree.body
            if not (isinstance(n, ast.ImportFrom) and n.module == "fyralis.ingestion.media")
            and not (
                isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)
            )
        ]

    def exports(tree):
        return next(
            ast.literal_eval(n.value)
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)
        )

    assert nodes(old) == nodes(new)
    original, current = exports(old), exports(new)
    assert [name for name in current if name in original] == original
    assert set(current) - set(original) == {
        "MediaFragment",
        "MediaInspection",
        "MediaInterpretation",
        "MediaOccurrence",
        "MediaPosition",
        "MediaUnitReading",
        "MediaUsage",
    }


@pytest.mark.parametrize(
    "path,module,added",
    [
        (
            "src/fyralis/connectors/__init__.py",
            (
                "fyralis.connectors.media",
                "fyralis.connectors.runtime.local_objects",
                "fyralis.connectors.slack.governed",
            ),
            {
                "capture_media",
                "inspect_media",
                "media_document",
                "LocalRawObjectStore",
                "SlackGovernedAcquisitionConfigV1",
            },
        ),
        (
            "src/fyralis/providers/__init__.py",
            ("fyralis.providers.codex_media", "fyralis.providers.local_speech"),
            {
                "CliMediaResult",
                "CodexMediaTransport",
                "LocalSpeechTransport",
                "LocalSpeechUnavailable",
                "LocalSpeechError",
                "CodexMediaUnsupportedInput",
            },
        ),
    ],
)
def test_cli_exports_preserve_existing_surface(path, module, added):
    baseline = subprocess.check_output(
        ["git", "show", "3b815cb1:" + path], cwd=qualification.ROOT, text=True
    )
    old, new = ast.parse(baseline), ast.parse((qualification.ROOT / path).read_text())

    def without_added(tree):
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module in module:
                continue
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
            ):
                node.value.elts = [e for e in node.value.elts if e.value not in added]
            yield ast.dump(node)

    assert list(without_added(old)) == list(without_added(new))


def fixtures(directory):
    directory.mkdir()
    sources = [audio(), audio(), image(), image(), pdf(1), pdf(2)]
    manifest = []
    for name, data in zip(probe.NAMES, sources, strict=True):
        (directory / name).write_bytes(data)
        manifest.append({"name": name, "sha256": hashlib.sha256(data).hexdigest()})
    (directory / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "media-reading-fixtures-v1",
                "fixtures": manifest,
            }
        )
    )
    (directory / "expected-private.json").write_text("DO NOT SEND THIS PRIVATE ANSWER")
    return directory


@pytest.mark.parametrize("flaw", ["missing", "failed", "stale", "foreign"])
def test_source_gate_blocks_before_authority_and_client(tmp_path, monkeypatch, flaw):
    proof = tmp_path / "proof.json"
    value = {
        "schema_version": "media-reading-native-proof-v1",
        "root": str(qualification.ROOT),
        "source_files": qualification.source_files(qualification.ROOT),
        "checks": dict.fromkeys(qualification.CHECKS, True),
    }
    if flaw == "failed":
        value["checks"]["native_core"] = False
    elif flaw == "stale":
        value["source_files"]["src/fyralis/ingestion/media.py"] = "0" * 64
    elif flaw == "foreign":
        value["root"] = "/other-checkout"
    if flaw != "missing":
        proof.write_text(json.dumps(value))
    touched = []
    monkeypatch.setattr(probe, "CliMediaReader", lambda **kw: touched.append(kw))
    with pytest.raises(PermissionError, match="dispatch held"):
        probe.run(tmp_path / "absent", proof, tmp_path / "run", authorize_live=True)
    assert not touched
    assert not (tmp_path / "run").exists()


def test_valid_source_proof_is_accepted_and_missing_check_is_held(tmp_path):
    proof = tmp_path / "proof.json"
    value = {
        "schema_version": "media-reading-native-proof-v1",
        "root": str(qualification.ROOT),
        "source_files": qualification.source_files(qualification.ROOT),
        "checks": dict.fromkeys(qualification.CHECKS, True),
    }
    proof.write_text(json.dumps(value))
    qualification.require_proof(proof)
    value["checks"].pop("typing")
    proof.write_text(json.dumps(value))
    with pytest.raises(PermissionError):
        qualification.require_proof(proof)


def test_authority_and_changed_original_block_before_contact(tmp_path, monkeypatch):
    directory = fixtures(tmp_path / "fixtures")
    monkeypatch.setattr(probe, "require_proof", lambda _: None)
    touched = []
    monkeypatch.setattr(probe, "CliMediaReader", lambda **kw: touched.append(kw))
    proof = tmp_path / "proof"
    proof.write_text("proof")
    with pytest.raises(PermissionError, match="authority"):
        probe.run(directory, proof, tmp_path / "run", authorize_live=False)
    (directory / probe.NAMES[0]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest changed"):
        probe.plan(directory, proof)
    assert not touched
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("fail", [False, "transport", "protocol"])
def test_probe_saves_outputs_closes_allowance_and_never_reopens(tmp_path, monkeypatch, fail):
    directory = fixtures(tmp_path / "fixtures")
    proof, output = tmp_path / "proof", tmp_path / "run"
    proof.write_text("proof")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    gates, calls = [], []
    monkeypatch.setattr(probe, "require_proof", lambda _: gates.append(True))

    def send(request):
        calls.append(request)
        assert "DO NOT SEND THIS PRIVATE ANSWER" not in request["prompt"]
        if fail == "transport" and request["files"][0][0] == "localImage":
            raise CodexCliProtocolError("synthetic CLI failure")
        if fail == "protocol" and request["files"][0][0] == "localImage":
            return {"units": []}
        return visual_reply(2 if len(calls) == 6 else 1)

    def factory(**kwargs):
        assert "api_key" not in kwargs
        kwargs["transport"] = FakeMediaTransport(send)
        kwargs["speech"] = FakeSpeechTransport(send)
        return CliMediaReader(**kwargs)

    monkeypatch.setattr(probe, "CliMediaReader", factory)
    if fail:
        from fyralis.app.media_reading import MediaReadError

        with pytest.raises((MediaReadError, CodexCliProtocolError)):
            probe.run(directory, proof, output, authorize_live=True)
    else:
        result = probe.run(directory, proof, output, authorize_live=True)
        assert len(result["calls"]) == 6
        assert len(list(output.glob("*/interpretation.json"))) == 6
        assert len(list(output.glob("*/original.*"))) == 6
    close = json.loads((output / "allowance-closeout.json").read_text())
    assert close["closed"] is True
    assert close["contacts_used"] == (3 if fail else 6)
    assert close["reported_input_tokens"] == (123 if fail == "protocol" else 0 if fail else 492)
    assert len(gates) >= 2
    previous = len(calls)
    with pytest.raises(FileExistsError):
        probe.run(directory, proof, output, authorize_live=True)
    assert len(calls) == previous


def test_unreadable_source_is_a_negative_result_without_admission_or_study_abort(
    tmp_path, monkeypatch
):
    directory = fixtures(tmp_path / "fixtures")
    proof = tmp_path / "proof"
    proof.write_text("proof")
    monkeypatch.setattr(probe, "require_proof", lambda _: None)

    def factory(**kwargs):
        kwargs["transport"] = FakeMediaTransport(
            lambda request: {
                "units": [
                    {
                        "unit": n,
                        "coverage": "unreadable",
                        "limitations": ["source unavailable"],
                        "fragments": [],
                    }
                    for n in range(1, len(request["files"]) + 1)
                ]
            }
        )
        kwargs.setdefault(
            "speech", FakeSpeechTransport(lambda request: {"units": [{"fragments": []}]})
        )
        return CliMediaReader(**kwargs)

    monkeypatch.setattr(probe, "CliMediaReader", factory)
    output = tmp_path / "run"
    result = probe.run(directory, proof, output, authorize_live=True)
    assert len(result["calls"]) == 6
    assert all(c["state"] == "unreadable" for c in result["calls"])
    assert not list(output.glob("*/document.json"))


def test_unprepared_local_speech_is_held_and_visual_sources_complete(tmp_path, monkeypatch):
    from fyralis.providers import LocalSpeechUnavailable

    directory = fixtures(tmp_path / "fixtures")
    proof = tmp_path / "proof"
    proof.write_text("proof")
    monkeypatch.setattr(probe, "require_proof", lambda _: None)

    def reply(request):
        if request["files"][0][0] == "localAudio":
            raise LocalSpeechUnavailable("prepare local transcription explicitly")
        return visual_reply(len(request["files"]))

    def factory(**kwargs):
        kwargs["transport"] = FakeMediaTransport(reply)
        kwargs["speech"] = FakeSpeechTransport(reply)
        return CliMediaReader(**kwargs)

    monkeypatch.setattr(probe, "CliMediaReader", factory)
    output = tmp_path / "run"
    result = probe.run(directory, proof, output, authorize_live=True)
    assert [c["state"] for c in result["calls"]] == [
        "unsupported_before_dispatch",
        "unsupported_before_dispatch",
        "completed",
        "completed",
        "completed",
        "completed",
    ]
    assert all(c["model_turns_started"] == 0 for c in result["calls"][:2])
    assert len(list(output.glob("*/document.json"))) == 4
    close = json.loads((output / "allowance-closeout.json").read_text())
    assert close["closed"] and close["reported_input_tokens"] == 492
