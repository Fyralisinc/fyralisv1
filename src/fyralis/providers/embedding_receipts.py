"""Bounded, reserved-before-contact receipts for explicit embedding preparation/use."""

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

    def __init__(self, transport: EmbeddingTransport, directory: Path, *, calls: int = 100) -> None:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        self._transport, self._directory, self._limit = transport, directory, calls
        self.model_digest, self.dimensions = transport.model_digest, transport.dimensions
        self._calls, self._bytes, self._lock = 0, 0, Lock()
        self._save(
            "allowance.json",
            {
                "physical_calls": calls,
                "input_bytes": 5_000_000,
                "model_digest": self.model_digest,
                "dimensions": self.dimensions,
            },
        )
        self._save("usage.json", {"physical_calls": 0, "input_bytes": 0})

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
        except Exception as error:
            self._save(
                prefix + "-failure.json",
                {
                    "error": type(error).__name__,
                    "elapsed_ms": (time.perf_counter() - started) * 1000,
                },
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
