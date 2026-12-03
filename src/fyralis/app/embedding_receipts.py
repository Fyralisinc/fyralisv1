"""Bounded, reserved-before-contact receipts for explicit embedding preparation/use."""

import fcntl
import hashlib
import json
import time
from pathlib import Path
from threading import Lock

from fyralis.retrieval import EmbeddingTransport


class EmbeddingReceipts:
    @property
    def model_id(self) -> str:
        return self._transport.model_id

    def __init__(
        self,
        transport: EmbeddingTransport,
        directory: Path,
        *,
        calls: int = 100,
        resume: bool = False,
    ) -> None:
        if not resume:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        self._transport, self._directory, self._limit = transport, directory, calls
        self.model_digest, self.dimensions = transport.model_digest, transport.dimensions
        self._calls, self._bytes, self._lock = 0, 0, Lock()
        allowance = {
            "physical_calls": calls,
            "input_bytes": 5_000_000,
            "model_digest": self.model_digest,
            "dimensions": self.dimensions,
        }
        self._lease = (directory / "host.lock").open("a+")
        try:
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if resume:
                if json.loads((directory / "allowance.json").read_text()) != allowance:
                    raise ValueError("Embedding restart must preserve the original allowance/model")
                usage = json.loads((directory / "usage.json").read_text())
                self._calls, self._bytes = usage["physical_calls"], usage["input_bytes"]
                if (
                    type(self._calls) is not int
                    or type(self._bytes) is not int
                    or not 0 <= self._calls <= calls
                    or not 0 <= self._bytes <= 5_000_000
                    or len(tuple(directory.glob("call-*-request.json"))) != self._calls
                    or any(
                        not (directory / f"call-{i:04d}-request.json").exists()
                        or not any(
                            (directory / f"call-{i:04d}-{kind}.json").exists()
                            for kind in ("response", "failure")
                        )
                        for i in range(1, self._calls + 1)
                    )
                ):
                    raise ValueError("Unsettled or invalid embedding usage; preserve receipts")
            else:
                self._save("allowance.json", allowance)
                self._save("usage.json", {"physical_calls": 0, "input_bytes": 0})
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._lease.close()

    def _save(self, name: str, value: object) -> None:
        path = self._directory / name
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, indent=2) + "\n")
        temporary.replace(path)

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        with self._lock:
            size = sum(len(t.encode()) for t in texts)
            if self._calls >= self._limit or self._bytes + size > 5_000_000:
                raise RuntimeError("Embedding allowance exhausted")
            self._calls += 1
            self._bytes += size
            prefix = f"call-{self._calls:04d}"
            self._save(
                prefix + "-request.json", {"texts": texts, "model_digest": self.model_digest}
            )
            self._save("usage.json", {"physical_calls": self._calls, "input_bytes": self._bytes})
        started = time.perf_counter()
        try:
            vectors = self._transport.embed(texts)
        except BaseException as error:
            try:
                self._save(
                    prefix + "-failure.json",
                    {
                        "error": type(error).__name__,
                        "elapsed_ms": (time.perf_counter() - started) * 1000,
                    },
                )
            except BaseException as receipt_error:
                error.add_note(
                    "Embedding failure receipt also failed: " + type(receipt_error).__name__
                )
            raise
        self._save(
            prefix + "-response.json",
            {
                "vector_count": len(vectors),
                "dimensions": self.dimensions,
                "vectors_sha256": hashlib.sha256(
                    json.dumps(vectors, separators=(",", ":")).encode()
                ).hexdigest(),
                "elapsed_ms": (time.perf_counter() - started) * 1000,
            },
        )
        return vectors
