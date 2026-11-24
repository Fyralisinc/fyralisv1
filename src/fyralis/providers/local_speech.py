"""One pinned, offline Whisper runtime. No provider calls, company hints or automatic downloads."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryFile
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from fyralis.foundation import RedactedProviderError
from fyralis.providers.codex_transport import _terminate_process_group

MODEL_ID = "Systran/faster-whisper-small"
MODEL_REVISION = "536b0662742c02347bc0e980a01041f333bce120"
MODEL_FILES = {
    "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
    "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}
OPTIONS = {
    "task": "transcribe",
    "beam_size": 5,
    "temperature": 0.0,
    "condition_on_previous_text": False,
    "vad_filter": False,
    "word_timestamps": False,
    "initial_prompt": None,
    "hotwords": None,
}
PROFILE_DIGEST = hashlib.sha256(
    json.dumps(
        {
            "processor": "local-faster-whisper-v1",
            "runtime": "faster-whisper==1.2.1; ctranslate2==4.9.0; av==16.1.0",
            "model": MODEL_ID,
            "revision": MODEL_REVISION,
            "files": MODEL_FILES,
            "device": "cpu",
            "compute_type": "int8",
            "cpu_threads": 4,
            "options": OPTIONS,
            "unclear": "avg_logprob<-1 or compression_ratio>2.4; never infer missing speech",
            "positions": "whole clip; no speaker identification or verified alignment",
        },
        sort_keys=True,
    ).encode()
).hexdigest()


class LocalSpeechError(RedactedProviderError):
    """Local failure; no provider usage and no automatic retry/fallback."""


class LocalSpeechUnavailable(LocalSpeechError):
    """Weights must be explicitly prepared before any transcription is started."""


class SpeechReading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    text: Annotated[str, Field(max_length=16000)]
    language: Annotated[str, Field(min_length=1, max_length=32)]
    uncertain_segments: Annotated[int, Field(ge=0, le=512)]
    processor: Literal["local-faster-whisper-v1"] = "local-faster-whisper-v1"


def model_directory() -> Path:
    return Path.home() / ".cache" / "fyralis" / "speech" / ("small-" + MODEL_REVISION)


def verify_model(directory: Path) -> None:
    for name, expected in MODEL_FILES.items():
        try:
            with (directory / name).open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError:
            actual = None
        if actual != expected:
            raise LocalSpeechUnavailable(
                "Local speech weights missing or changed; run scripts/prepare_local_speech.py "
                "--download explicitly. No recording was sent to a provider."
            )


class LocalSpeechTransport:
    profile_digest = PROFILE_DIGEST
    model = f"local:{MODEL_ID}@{MODEL_REVISION}"

    def __init__(self, *, directory: Path | None = None, timeout_seconds: float = 180) -> None:
        if not 0 < timeout_seconds <= 180:
            raise ValueError("local speech timeout must be within 180 seconds")
        self.directory = directory if directory is not None else model_directory()
        self.timeout_seconds = timeout_seconds

    def read(
        self,
        *,
        original: Path,
        workspace: Path,
        receipt_sink: Callable[[bytes], None] | None = None,
    ) -> SpeechReading:
        verify_model(self.directory)  # Never downloads during a contribution read.
        output = workspace / "speech.json"
        env = {
            "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "DO_NOT_TRACK": "1",
            "TOKENIZERS_PARALLELISM": "false",
        }
        with TemporaryFile(mode="w+") as errors:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "fyralis.providers.local_speech",
                    "--model-directory",
                    str(self.directory.resolve()),
                    "--input",
                    str(original.resolve()),
                    "--output",
                    str(output.resolve()),
                ],
                cwd=workspace,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=errors,
                text=True,
                start_new_session=True,
            )
            result = None
            try:
                try:
                    process.wait(timeout=self.timeout_seconds)
                except subprocess.TimeoutExpired:
                    raise LocalSpeechError(
                        "Local transcription timed out; no automatic retry"
                    ) from None
                if process.returncode or not output.is_file() or output.stat().st_size > 256000:
                    raise LocalSpeechError(
                        "Local transcription failed; check media-ingestion "
                        "dependencies and original. "
                        "No automatic retry or provider fallback."
                    )
                result = SpeechReading.model_validate_json(output.read_bytes())
                return result
            finally:
                _terminate_process_group(process)
                if receipt_sink:
                    errors.seek(0)
                    receipt_sink(
                        json.dumps(
                            {
                                "transport": "offline-local-speech-v1",
                                "profile_digest": PROFILE_DIGEST,
                                "model": MODEL_ID,
                                "model_revision": MODEL_REVISION,
                                "model_file_sha256": MODEL_FILES,
                                "original_sha256": hashlib.sha256(
                                    original.read_bytes()
                                ).hexdigest(),
                                "reading": result.model_dump(mode="json") if result else None,
                                "exit_code": process.returncode,
                                "diagnostic": errors.read(16384),
                                "provider_contacts": 0,
                                "provider_tokens_applicable": False,
                            }
                        ).encode()
                    )


def transcribe(original: Path, directory: Path) -> SpeechReading:
    """Executed only in the finite child. Module import does not load weights or run inference."""
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    model = WhisperModel(
        str(directory),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        num_workers=1,
        local_files_only=True,
    )
    segments, info = model.transcribe(str(original), **OPTIONS)
    texts, uncertain = [], 0
    for index, segment in enumerate(segments):
        if index >= 512:
            raise LocalSpeechError("Local speech exceeds bounded segment count")
        if segment.avg_logprob < -1.0 or segment.compression_ratio > 2.4:
            texts.append("[unclear speech]")
            uncertain += 1
        else:
            texts.append(segment.text.strip())
        if sum(len(text) for text in texts) > 16000:
            raise LocalSpeechError("Local speech exceeds bounded output")
    return SpeechReading(
        text=" ".join(texts).strip(), language=info.language, uncertain_segments=uncertain
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-directory", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    # The parent verifies pinned weights; the child is offline and cannot fetch missing assets.
    result = transcribe(args.input, args.model_directory)
    with args.output.open("x") as stream:
        os.chmod(args.output, 0o600)
        stream.write(result.model_dump_json())


if __name__ == "__main__":
    main()
