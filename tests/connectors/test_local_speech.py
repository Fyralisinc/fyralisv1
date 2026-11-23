"""Local speech routing, finite offline process, explicit setup/correction and source admission."""

import hashlib
import io
import json
import subprocess
import sys
import types

import pytest

from fyralis.app.media_reading import CliMediaReader
from fyralis.connectors import media_document, normalize_document
from fyralis.providers import LocalSpeechTransport, LocalSpeechUnavailable
from fyralis.providers import local_speech as speech
from scripts import prepare_local_speech as setup
from scripts import run_local_speech_probe as probe
from tests.connectors.test_media_reading_core import (
    FakeMediaTransport,
    FakeSpeechTransport,
    audio,
    capture,
    visual_reply,
)


def test_voice_is_never_sent_to_codex(tmp_path):
    data = audio()
    transport = FakeMediaTransport(lambda request: pytest.fail("voice reached Codex"))
    reader = CliMediaReader(transport=transport, speech=LocalSpeechTransport(directory=tmp_path))
    with pytest.raises(LocalSpeechUnavailable, match=r"prepare_local_speech\.py"):
        reader.read(capture(data), data)
    assert transport.calls == []


def pinned_fixture(tmp_path, monkeypatch):
    body = b"synthetic weights, never real inference"
    monkeypatch.setattr(speech, "MODEL_FILES", {"model.bin": hashlib.sha256(body).hexdigest()})
    directory = tmp_path / "weights"
    directory.mkdir()
    return directory, body


def test_missing_weights_feedback_then_explicit_preparation_completes_native_read(
    tmp_path, monkeypatch
):
    directory, body = pinned_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(setup, "MODEL_FILES", speech.MODEL_FILES)
    monkeypatch.setattr(setup, "model_directory", lambda: directory)
    monkeypatch.setattr(setup, "require_proof", lambda _: None)
    downloads = []

    def download(url, **kwargs):
        downloads.append(url)
        return io.BytesIO(body)

    monkeypatch.setattr(setup.urllib.request, "urlopen", download)
    reader = LocalSpeechTransport(directory=directory)
    workspace = tmp_path / "work"
    workspace.mkdir()
    original = workspace / "original.wav"
    original.write_bytes(audio())
    with pytest.raises(LocalSpeechUnavailable):
        reader.read(original=original, workspace=workspace)
    assert not downloads
    setup.prepare(tmp_path / "proof", download=True)
    assert len(downloads) == 1
    real_popen = subprocess.Popen
    worker = tmp_path / "fixture-speech-worker.py"
    worker.write_text(
        "import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text("
        + repr(
            json.dumps(
                {
                    "text": "A batch stopped; I don't know which line.",
                    "language": "en",
                    "uncertain_segments": 0,
                }
            )
        )
        + ")\n"
    )

    def process(args, **kwargs):
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        assert not {"OPENAI_API_KEY", "HF_TOKEN", "CODEX_HOME"} & kwargs["env"].keys()
        assert args[:3] == [sys.executable, "-m", "fyralis.providers.local_speech"]
        return real_popen([sys.executable, str(worker), args[-1]], **kwargs)

    monkeypatch.setattr(speech.subprocess, "Popen", process)
    receipts = []
    transport = FakeMediaTransport(lambda _: pytest.fail("voice reached Codex"))
    data = audio()
    occurrence = capture(data)
    reading = CliMediaReader(transport=transport, speech=reader, receipt_sink=receipts.append).read(
        occurrence, data
    )
    assert reading.usage.input_tokens == reading.usage.output_tokens == 0
    assert reading.usage.model.startswith("local:") and reading.usage.request_id is None
    assert not transport.calls
    assert json.loads(receipts[0])["provider_tokens_applicable"] is False
    document = media_document(occurrence, reading, revision_order=1)
    assert any(
        "don't know which line" in section.content
        for section in normalize_document(document).sections
    )
    # Corrupt weights cannot silently be used or trigger a runtime download.
    (directory / "model.bin").write_bytes(b"changed")
    with pytest.raises(LocalSpeechUnavailable):
        reader.read(original=original, workspace=workspace)
    assert len(downloads) == 1


def test_local_timeout_reaps_child_without_retry_or_provider_fallback(tmp_path, monkeypatch):
    directory, body = pinned_fixture(tmp_path, monkeypatch)
    (directory / "model.bin").write_bytes(body)
    worker = tmp_path / "slow-fixture.py"
    worker.write_text("import time\ntime.sleep(20)\n")
    original = tmp_path / "original.wav"
    original.write_bytes(audio())
    real_popen, children = subprocess.Popen, []

    def process(args, **kwargs):
        child = real_popen([sys.executable, str(worker)], **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(speech.subprocess, "Popen", process)
    receipts = []
    with pytest.raises(speech.LocalSpeechError, match="timed out"):
        LocalSpeechTransport(directory=directory, timeout_seconds=0.05).read(
            original=original, workspace=tmp_path, receipt_sink=receipts.append
        )
    assert len(children) == 1 and children[0].poll() is not None
    failed = json.loads(receipts[0])
    assert failed["reading"] is None and failed["exit_code"] != 0
    assert failed["provider_contacts"] == 0


def test_asr_uses_original_language_no_company_hints_and_marks_unclear(monkeypatch, tmp_path):
    calls = []

    class Model:
        def __init__(self, *args, **kwargs):
            assert kwargs["local_files_only"] and kwargs["device"] == "cpu"

        def transcribe(self, original, **options):
            calls.append(options)
            return iter(
                [
                    types.SimpleNamespace(
                        text="Quantity complete does not mean ready.",
                        avg_logprob=-0.2,
                        compression_ratio=1.0,
                    ),
                    types.SimpleNamespace(
                        text="a guessed name", avg_logprob=-1.2, compression_ratio=1.0
                    ),
                ]
            ), types.SimpleNamespace(language="en")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    result = speech.transcribe(tmp_path / "original.wav", tmp_path)
    assert result.text == "Quantity complete does not mean ready. [unclear speech]"
    assert result.uncertain_segments == 1
    assert calls[0]["task"] == "transcribe" and calls[0]["initial_prompt"] is None
    assert calls[0]["hotwords"] is None and not calls[0]["condition_on_previous_text"]


def test_local_probe_requires_fresh_proof_before_model_or_output(tmp_path):
    with pytest.raises(PermissionError, match="dispatch held"):
        probe.run(tmp_path, tmp_path / "missing-proof", tmp_path / "out", authorize_local=True)
    assert not (tmp_path / "out").exists()
    with pytest.raises(PermissionError):
        setup.prepare(tmp_path / "missing-proof", download=True)


def test_local_only_probe_saves_typed_result_and_closed_bounds(tmp_path, monkeypatch):
    originals, output = tmp_path / "originals", tmp_path / "output"
    for name in probe.NAMES:
        folder = originals / name
        folder.mkdir(parents=True)
        data = audio()
        (folder / "original.wav").write_bytes(data)
        (folder / "occurrence.json").write_text(capture(data).model_dump_json())
    proof = tmp_path / "proof"
    proof.write_text("fixture proof")
    monkeypatch.setattr(probe, "require_proof", lambda _: None)
    monkeypatch.setattr(
        probe, "LocalSpeechTransport", lambda: FakeSpeechTransport(lambda _: visual_reply(1))
    )
    with pytest.raises(PermissionError):
        probe.run(originals, proof, output, authorize_local=False)
    result = probe.run(originals, proof, output, authorize_local=True)
    assert len(result["calls"]) == 2
    assert len(list(output.glob("*/document.json"))) == 2
    close = json.loads((output / "closeout.json").read_text())
    assert close["closed"] and close["provider_contacts"] == 0
    assert close["local_transcriptions_initiated"] == 2
    with pytest.raises(FileExistsError):
        probe.run(originals, proof, output, authorize_local=True)


def test_real_speech_decoder_accepts_captured_wav_without_model():
    from faster_whisper.audio import decode_audio

    samples = decode_audio(io.BytesIO(audio()))
    assert samples.shape == (1600,)
