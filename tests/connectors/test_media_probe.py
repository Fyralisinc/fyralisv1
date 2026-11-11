"""No live dispatch through missing proof, authority, key, changed input or reused study."""

import ast
import hashlib
import json
import subprocess

import httpx2
import pytest

from fyralis.connectors.openai_media import OpenAIMediaReader
from scripts import qualify_media_reading as qualification
from scripts import run_media_reading_probe as probe
from tests.connectors.test_media_reading_core import audio, image, pdf, visual_reply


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
    monkeypatch.setattr(probe, "OpenAIMediaReader", lambda **kw: touched.append(kw))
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


def test_authority_key_and_changed_original_block_before_contact(tmp_path, monkeypatch):
    directory = fixtures(tmp_path / "fixtures")
    monkeypatch.setattr(probe, "require_proof", lambda _: None)
    touched = []
    monkeypatch.setattr(probe, "OpenAIMediaReader", lambda **kw: touched.append(kw))
    proof = tmp_path / "proof"
    proof.write_text("proof")
    with pytest.raises(PermissionError, match="authority"):
        probe.run(directory, proof, tmp_path / "run", authorize_live=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(PermissionError, match="OPENAI_API_KEY"):
        probe.run(directory, proof, tmp_path / "run", authorize_live=True)
    (directory / probe.NAMES[0]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest changed"):
        probe.plan(directory, proof)
    assert not touched
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("fail", [False, "http", "protocol"])
def test_probe_saves_outputs_closes_allowance_and_never_reopens(tmp_path, monkeypatch, fail):
    directory = fixtures(tmp_path / "fixtures")
    proof, output = tmp_path / "proof", tmp_path / "run"
    proof.write_text("proof")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-only")
    gates, calls = [], []
    monkeypatch.setattr(probe, "require_proof", lambda _: gates.append(True))

    def send(request):
        calls.append(request)
        assert b"DO NOT SEND THIS PRIVATE ANSWER" not in request.content
        if fail == "http":
            return httpx2.Response(500, json={"error": "synthetic"})
        if fail == "protocol":
            return httpx2.Response(200, json={"text": "", "usage": {"input_tokens": 77}})
        if request.url.path.endswith("transcriptions"):
            return httpx2.Response(200, json={"text": "Some spoken source material"})
        body = json.loads(request.content)
        part = body["input"][0]["content"][1]
        pages = 2 if len(calls) == 6 else 1
        assert part["type"] in {"input_image", "input_file"}
        return httpx2.Response(200, json=visual_reply(pages))

    def factory(**kwargs):
        return OpenAIMediaReader(
            **kwargs, client=httpx2.Client(transport=httpx2.MockTransport(send))
        )

    monkeypatch.setattr(probe, "OpenAIMediaReader", factory)
    if fail:
        from fyralis.connectors.openai_media import MediaReadError

        with pytest.raises(MediaReadError):
            probe.run(directory, proof, output, authorize_live=True)
    else:
        result = probe.run(directory, proof, output, authorize_live=True)
        assert len(result["calls"]) == 6
        assert len(list(output.glob("*/interpretation.json"))) == 6
        assert len(list(output.glob("*/original.*"))) == 6
    close = json.loads((output / "allowance-closeout.json").read_text())
    assert close["closed"] is True
    assert close["contacts_used"] == (1 if fail else 6)
    assert close["reported_input_tokens"] == (77 if fail == "protocol" else 0 if fail else 492)
    assert len(gates) >= 2
    previous = len(calls)
    with pytest.raises(FileExistsError):
        probe.run(directory, proof, output, authorize_live=True)
    assert len(calls) == previous
