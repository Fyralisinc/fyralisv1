"""Explicit API adapter; the current app selects ProductAskCliProvider.

The shared product prompt/decoder is transport-independent. This separately selected
adapter retains its HTTP accounting and does not fall back to another transport.
"""

import os
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

import httpx2

from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider, parse_product_response
from fyralis.semantic_loop import (
    RunMode,
    SemanticModelProtocolError,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class AskResponsesProvider(ProductAskCliProvider):
    def __init__(
        self,
        config: CodexCliConfig,
        *,
        invoke: Callable[
            [dict[str, Any], Callable[[dict[str, Any]], dict[str, Any]]], dict[str, Any]
        ],
        effort: str = "xhigh",
        client: httpx2.Client | None = None,
        **legacy: Any,
    ) -> None:
        super().__init__(config, **legacy)
        self._invoke, self._effort = invoke, effort
        self._usage: ContextVar[dict[str, int] | None] = ContextVar("ask_api_usage", default=None)
        self._client = client or httpx2.Client(
            headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
            timeout=config.timeout_seconds,
        )

    def close(self) -> None:
        self._pending_question.set(None)
        self._client.close()

    def render_prompt(self, request: SemanticTurnRequest) -> str:
        return super().render_prompt(request)

    def consume_reported_usage(self) -> dict[str, int] | None:
        usage = self._usage.get()
        self._usage.set(None)
        return usage if usage is not None else super().consume_reported_usage()

    def _send(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.post("https://api.openai.com/v1/responses", json=body)
        except httpx2.HTTPError:
            raise RuntimeError("Ask Responses transport failed; no automatic retry") from None
        if response.status_code != 200:
            error = response.json().get("error", {})
            raise RuntimeError(
                f"Ask Responses HTTP {response.status_code}: "
                f"{error.get('code')} {error.get('param')}"
            )
        result: dict[str, Any] = response.json()
        result["request_id"] = response.headers.get("x-request-id")
        return result

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if request.mode != RunMode.QUESTION or request.max_input_characters is None:
            return super().deliberate(request)
        try:
            prepared = self._prepared_question(request)
            instructions, _, records = prepared.prompt.partition(
                "\nQUESTION_RECORDS_JSON\n"
            )
            result = self._invoke(
                {
                    "model": self.config.model,
                    "store": False,
                    "reasoning": {"effort": self._effort},
                    "instructions": instructions,
                    "input": "QUESTION_RECORDS_JSON\n" + records,
                    "text": {
                        "verbosity": "low",
                        "format": {
                            "type": "json_schema",
                            "name": "fyralis_question",
                            "strict": True,
                            "schema": prepared.schema,
                        },
                    },
                },
                self._send,
            )
            usage = result.get("usage", {})
            self._usage.set(
                {
                    "input_tokens": usage.get("input_tokens", 0),
                    "cached_input_tokens": usage.get("input_tokens_details", {}).get(
                        "cached_tokens", 0
                    ),
                    "output_tokens": usage.get("output_tokens", 0),
                    "reasoning_output_tokens": usage.get("output_tokens_details", {}).get(
                        "reasoning_tokens", 0
                    ),
                }
            )
            if result.get("status") != "completed":
                raise SemanticModelProtocolError(("api_response_not_completed",))
            text = "".join(
                part["text"]
                for item in result.get("output", [])
                if item.get("type") == "message"
                for part in item.get("content", [])
                if part.get("type") == "output_text"
            )
            if len(text.encode()) > self.config.response_bytes:
                raise SemanticModelProtocolError(("api_response_too_large",))
            return parse_product_response(prepared.request, text)
        finally:
            self._pending_question.set(None)
