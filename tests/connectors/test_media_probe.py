"""No live dispatch through missing proof, authority, changed input or reused study."""

import ast
import hashlib
import json
import subprocess
from importlib import import_module
from typing import NamedTuple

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

_REVIEWED_RELEASE = "7ddbc0b229401ca611974d1b9ce1accbe646ab9b"


class ImportBinding(NamedTuple):
    module: str
    symbol: str
    name: str


class PublicSurface(NamedTuple):
    bindings: tuple[ImportBinding, ...]
    exports: tuple[str, ...]


def _public_surface(source: str) -> PublicSurface:
    bindings, exports = [], []
    for node in ast.parse(source).body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            bindings.extend(
                ImportBinding(node.module, alias.name, alias.asname or alias.name)
                for alias in node.names
            )
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets
        ):
            exports = ast.literal_eval(node.value)
        elif (
            isinstance(node, ast.AugAssign)
            and isinstance(node.op, ast.Add)
            and isinstance(node.target, ast.Name)
            and node.target.id == "__all__"
        ):
            exports.extend(ast.literal_eval(node.value))
    return PublicSurface(tuple(bindings), tuple(exports))


def _historical_surface(path: str, revision: str) -> PublicSurface:
    return _public_surface(
        subprocess.check_output(
            ["git", "show", f"{revision}:{path}"],
            cwd=qualification.ROOT,
            text=True,
        )
    )


def _assert_preserved_surface(original: PublicSurface, current: PublicSurface) -> None:
    # The integrated release deduplicated and sorted facade declarations. Preserve
    # every historical name and owner without reinstating duplicate declarations.
    # Review: docs/reports/fyralis-all-branch-consolidation-20261207.md
    for name in set(original.exports):
        assert name in current.exports, f"Historical export removed: {name}"
    for binding in set(original.bindings):
        assert binding in current.bindings, f"Historical import removed: {binding}"
    original_by_name = {binding.name: binding for binding in original.bindings}
    current_by_name = {binding.name: binding for binding in current.bindings}
    for name, binding in original_by_name.items():
        assert current_by_name.get(name) == binding, f"Historical import rebound: {name}"


def _assert_media_surface(
    path: str, revision: str, modules: tuple[str, ...], added: set[str]
) -> None:
    original = _historical_surface(path, revision)
    released = _historical_surface(path, _REVIEWED_RELEASE)
    current = _public_surface((qualification.ROOT / path).read_text())
    _assert_preserved_surface(original, current)
    media = tuple(binding for binding in current.bindings if binding.module in modules)
    released_media = tuple(binding for binding in released.bindings if binding.module in modules)
    assert set(media) == set(released_media)
    assert len(media) == len(set(media)), "Duplicate media import declaration"
    media_names = {binding.name for binding in media}
    assert {name for name in current.exports if name in media_names} == {
        name for name in released.exports if name in media_names
    }
    assert all(current.exports.count(name) == 1 for name in media_names)
    assert added <= set(current.exports) - set(original.exports)
    assert added <= media_names
    package = path.removeprefix("src/").removesuffix("/__init__.py").replace("/", ".")
    runtime = import_module(package)
    assert tuple(runtime.__all__) == current.exports
    for binding in {item.name: item for item in (*original.bindings, *media)}.values():
        assert getattr(runtime, binding.name) is getattr(
            import_module(binding.module), binding.symbol
        ), f"Runtime export has a different defining object: {binding.name}"


def test_ingestion_public_surface_only_adds_media_contracts():
    _assert_media_surface(
        "src/fyralis/ingestion/__init__.py",
        "89c4e68b125649ff4f6586fbb61097280489e929",
        ("fyralis.ingestion.media",),
        {
            "MediaFragment",
            "MediaInspection",
            "MediaInterpretation",
            "MediaOccurrence",
            "MediaPosition",
            "MediaUnitReading",
            "MediaUsage",
        },
    )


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
    _assert_media_surface(path, "3b815cb1777624d56c2e1aa44cbeafc1b4ed3af6", module, added)


def test_additive_media_surface_still_rejects_historical_removal_and_rebinding():
    original = PublicSurface((ImportBinding("source", "Display", "Display"),), ("Display",))
    added = ImportBinding("new_source", "Other", "Other")
    current = PublicSurface((*original.bindings, added), (*original.exports, added.name))
    _assert_preserved_surface(original, current)
    with pytest.raises(AssertionError, match="Historical export removed"):
        _assert_preserved_surface(original, current._replace(exports=(added.name,)))
    other = ImportBinding("source", "Second", "Second")
    duplicated = PublicSurface(
        (*original.bindings, other, *original.bindings),
        (*original.exports, "Second", *original.exports),
    )
    reordered = PublicSurface((other, *current.bindings), ("Second", *current.exports))
    _assert_preserved_surface(duplicated, reordered)
    with pytest.raises(AssertionError, match="Historical import removed"):
        _assert_preserved_surface(duplicated, reordered._replace(bindings=current.bindings))
    rebound = ImportBinding("other_source", "Display", "Display")
    with pytest.raises(AssertionError, match="Historical import rebound"):
        _assert_preserved_surface(original, current._replace(bindings=(*current.bindings, rebound)))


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
