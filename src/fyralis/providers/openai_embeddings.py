"""OpenAI's inexpensive embedding model behind the existing retrieval transport."""

import hashlib
import json
import math
import os
import time
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, ValidationError

from fyralis.foundation import RedactedProviderError

_ENDPOINT = "https://api.openai.com/v1/embeddings"
_MODEL = "text-embedding-3-small"
_DIMENSIONS = 512


class OpenAIEmbeddingError(RedactedProviderError):
    """A redacted provider failure; never includes request text or credentials."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class _Embedding(BaseModel):
    model_config = ConfigDict(strict=True)

    index: int = Field(ge=0)
    embedding: list[FiniteFloat] = Field(min_length=_DIMENSIONS, max_length=_DIMENSIONS)


class _EmbeddingResponse(BaseModel):
    model_config = ConfigDict(strict=True)

    model: str
    data: list[_Embedding]


class OpenAIEmbeddingTransport:
    """Explicit, synchronous API transport; construction makes no network requests.

    model_digest fingerprints this adapter's configuration, not hosted model weights.
    The hosted alias may evolve. Existing retrieval generations retain their stored vectors.
    """

    model_id = _MODEL
    dimensions = _DIMENSIONS
    model_digest = hashlib.sha256(
        f"openai-embeddings-v1:{_ENDPOINT}:{_MODEL}:{_DIMENSIONS}:float:raw-text".encode()
    ).hexdigest()

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        max_attempts: int = 1,
        diagnostic_sink: Callable[[dict[str, object]], None] | None = None,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        if not key.strip():
            raise ValueError("set OPENAI_API_KEY or provide an explicit embedding API key")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("embedding timeout must be finite and positive")
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("embedding max_attempts must be between one and three")
        self._api_key = key.strip()
        self._timeout = timeout_seconds
        self._max_attempts = max_attempts
        self._diagnostic_sink = diagnostic_sink

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        if not texts:
            return ()
        if len(texts) > 2048 or any(not text.strip() for text in texts):
            raise ValueError("embedding input requires at most 2048 nonblank texts")
        request = Request(
            _ENDPOINT,
            data=json.dumps(
                {
                    "model": self.model_id,
                    "input": texts,
                    "dimensions": self.dimensions,
                    "encoding_format": "float",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        for attempt in range(1, self._max_attempts + 1):
            self._emit(event="embedding_attempt_started", attempt=attempt, texts=len(texts))
            started = time.monotonic()
            try:
                vectors = self._embed_once(request, len(texts))
            except OpenAIEmbeddingError as error:
                self._emit(
                    event="embedding_attempt_completed",
                    attempt=attempt,
                    succeeded=False,
                    error=str(error),
                    retryable=error.retryable,
                    wall_seconds=time.monotonic() - started,
                )
                if not error.retryable or attempt == self._max_attempts:
                    raise
                time.sleep(2 ** (attempt - 1))
            else:
                self._emit(
                    event="embedding_attempt_completed",
                    attempt=attempt,
                    succeeded=True,
                    wall_seconds=time.monotonic() - started,
                )
                return vectors
        raise AssertionError("embedding attempt loop exhausted")

    def _emit(self, **event: object) -> None:
        if self._diagnostic_sink is not None:
            self._diagnostic_sink(event)

    def _embed_once(self, request: Request, count: int) -> tuple[tuple[float, ...], ...]:
        try:
            with urlopen(request, timeout=self._timeout) as response:
                body = response.read()
        except HTTPError as error:
            status = error.code
            error.close()
            raise OpenAIEmbeddingError(
                f"OpenAI embeddings HTTP {status}",
                retryable=status in (408, 409, 429) or 500 <= status < 600,
            ) from None
        except (URLError, OSError) as error:
            raise OpenAIEmbeddingError(
                f"OpenAI embeddings request failed ({type(error).__name__})", retryable=True
            ) from None
        try:
            parsed = _EmbeddingResponse.model_validate_json(body)
        except ValidationError:
            raise OpenAIEmbeddingError("OpenAI embeddings returned an invalid response") from None
        if parsed.model != self.model_id:
            raise OpenAIEmbeddingError("OpenAI embeddings returned an unexpected model")
        ordered = sorted(parsed.data, key=lambda item: item.index)
        if [item.index for item in ordered] != list(range(count)):
            raise OpenAIEmbeddingError("OpenAI embeddings returned invalid input indices")
        if any(not any(value != 0 for value in item.embedding) for item in ordered):
            raise OpenAIEmbeddingError("OpenAI embeddings returned a zero vector")
        return tuple(tuple(item.embedding) for item in ordered)
