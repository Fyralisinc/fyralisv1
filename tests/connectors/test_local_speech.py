"""Provider-free proof that audio remains on the explicit offline speech lane."""

import sys
import types

import pytest

from fyralis.app.media_reading import CliMediaReader
from fyralis.providers import LocalSpeechTransport
from fyralis.providers import local_speech as speech
from fyralis.providers.local_speech import LocalSpeechUnavailable
from tests.connectors.test_media_reading_core import FakeMediaTransport, audio, capture


def test_missing_local_weights_never_falls_back_to_codex(tmp_path):
    data = audio()
    transport = FakeMediaTransport(lambda _: pytest.fail("audio reached Codex"))
    reader = CliMediaReader(transport=transport, speech=LocalSpeechTransport(directory=tmp_path))
    with pytest.raises(LocalSpeechUnavailable, match=r"prepare_local_speech\.py"):
        reader.read(capture(data), data)
    assert transport.calls == []


def test_asr_has_no_company_hints_and_marks_unclear(monkeypatch, tmp_path):
    calls = []

    class Model:
        def __init__(self, *args, **kwargs):
            assert kwargs["local_files_only"] and kwargs["device"] == "cpu"

        def transcribe(self, original, **options):
            calls.append(options)
            segments = [
                types.SimpleNamespace(
                    text="Quantity complete does not mean ready.",
                    avg_logprob=-0.2,
                    compression_ratio=1.0,
                ),
                types.SimpleNamespace(
                    text="a guessed name", avg_logprob=-1.2, compression_ratio=1.0
                ),
            ]
            return iter(segments), types.SimpleNamespace(language="en")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    result = speech.transcribe(tmp_path / "original.wav", tmp_path)
    assert result.text == "Quantity complete does not mean ready. [unclear speech]"
    assert result.uncertain_segments == 1
    assert calls[0]["task"] == "transcribe"
    assert calls[0]["initial_prompt"] is None and calls[0]["hotwords"] is None
    assert not calls[0]["condition_on_previous_text"]
