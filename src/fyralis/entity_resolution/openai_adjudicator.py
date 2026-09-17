from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError

from fyralis.entity_resolution.types import (
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
)

_RESPONSES_URL = "https://api.openai.com/v1/responses"
_PROMPT_VERSION = "fyralis-er-adjudicator-v1"
_INSTRUCTIONS = """You resolve exactly one entity mention against an isolated candidate list.
Candidate IDs are opaque local handles. Never infer that separate cases are related.
Select an existing candidate only when the supplied mention, local context, kind, and evidence
reasons strongly support it. Choose new_identity only when no listed candidate is the same entity
and exactly one supplied kind is plausible. Otherwise choose ambiguous or conflict. Return only the
structured response. Deterministic Fyralis gates make the final authoritative decision."""

ResponseTransport = Callable[[dict[str, Any]], dict[str, Any]]


class OpenAIResponsesEntityResolutionAdjudicator:
    """One isolated structured-output ER call through the OpenAI Responses API."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gpt-5.6-luna",
        timeout_seconds: float = 30.0,
        transport: ResponseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("OpenAI API key cannot be blank")
        if not model.strip():
            raise ValueError("OpenAI model cannot be blank")
        if timeout_seconds <= 0:
            raise ValueError("OpenAI timeout must be positive")
        self._api_key = api_key
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._transport = transport or self._post
        self._schema = LLMEntityResolutionOutput.model_json_schema(mode="validation")
        self._model_digest = _digest(
            {
                "instructions": _INSTRUCTIONS,
                "model": model,
                "prompt_version": _PROMPT_VERSION,
                "reasoning_effort": "low",
                "schema": self._schema,
            }
        )

    @property
    def model_id(self) -> str:
        return f"openai/{self._model}"

    @property
    def model_version(self) -> str:
        return _PROMPT_VERSION

    @property
    def model_digest(self) -> str:
        return self._model_digest

    def adjudicate(
        self,
        request: LLMEntityResolutionRequest,
    ) -> LLMEntityResolutionOutput:
        payload: dict[str, Any] = {
            "model": self._model,
            "input": [
                {"role": "developer", "content": _INSTRUCTIONS},
                {"role": "user", "content": request.model_dump_json()},
            ],
            "max_output_tokens": 500,
            "reasoning": {"effort": "low"},
            "store": False,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "fyralis_entity_resolution",
                    "schema": self._schema,
                    "strict": True,
                },
                "verbosity": "low",
            },
        }
        response = self._transport(payload)
        output_text = _response_output_text(response)
        try:
            return LLMEntityResolutionOutput.model_validate_json(output_text)
        except ValidationError as error:
            raise ValueError("OpenAI ER response failed contract validation") from error

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            _RESPONSES_URL,
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self._timeout_seconds) as response:
                value = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            raise RuntimeError(f"OpenAI Responses API returned HTTP {error.code}") from error
        except (URLError, TimeoutError) as error:
            raise RuntimeError("OpenAI Responses API request failed") from error
        if not isinstance(value, dict):
            raise ValueError("OpenAI Responses API returned a non-object payload")
        return value


def _response_output_text(response: dict[str, Any]) -> str:
    for item in response.get("output", ()):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content", ()):
            if isinstance(content, dict) and content.get("type") == "output_text":
                text = content.get("text")
                if isinstance(text, str) and text:
                    return text
    raise ValueError("OpenAI Responses API returned no structured output text")


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
