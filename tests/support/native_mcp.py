"""Native SDK connection for injected provider-free transport decisions."""

import json
from contextlib import asynccontextmanager

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


def reference_choices(request, sources=()):
    """Give scripted authors the same issued choices as the real model packet.

    The separate actual-wire gate checks the prompt and server map. This fixture
    adapter changes identifiers only; its semantic decisions/assertions stay exact.
    """
    from fyralis.providers.assimilation_handles import AssimilationHandles
    from fyralis.providers.codex_cli import _native_joint_payload

    references = AssimilationHandles()
    references.issue(_native_joint_payload(request, source_cards=sources))
    references.issue(sources)
    return references


def short_context(request, sources):
    references = reference_choices(request, sources)
    return type(request).model_validate_json(
        json.dumps(references.display(request.model_dump(mode="json")))
    )


@asynccontextmanager
async def client(command, environment):
    config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
    prefix = "mcp_servers.fyralis_search"
    token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]
    tool_timeout = float(config[prefix + ".tool_timeout_sec"])
    # Match the actual issued CLI tool deadline. A plain HTTPX client silently
    # uses 5s for SSE reads, which can abandon a still-running valid tool call.
    # Keep the existing 5s connect/write/pool bounds and bound the whole MCP call too.
    timeout = httpx2.Timeout(5.0, read=tool_timeout)
    async with (
        httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}, timeout=timeout) as http,
        streamable_http_client(json.loads(config[prefix + ".url"]), http_client=http) as streams,
        ClientSession(*streams, read_timeout_seconds=tool_timeout) as sdk,
    ):
        await sdk.initialize()
        yield sdk


class LearningMaterialClient:
    """Scripted actor resolves only issued pages of its response, without private state."""

    def __init__(self, sdk, pages):
        self.sdk, self.pages = sdk, pages

    def __getattr__(self, name):
        return getattr(self.sdk, name)

    async def call_tool(self, name, arguments, **kwargs):
        from copy import deepcopy

        def merge(target, changes):
            for key, value in changes.items():
                if isinstance(value, dict):
                    merge(target.setdefault(key, {}), value)
                elif isinstance(value, list):
                    target.setdefault(key, []).extend(deepcopy(value))
                else:
                    target[key] = value

        response = await self.sdk.call_tool(name, arguments, **kwargs)
        if not isinstance(response.structured_content, dict) or (
            response.structured_content.get("status") != "material_page"
        ):
            return response
        data, seen = {}, set()
        source_error = response.structured_content["source_is_error"]
        while True:
            page = response.structured_content
            assert page["page"] not in seen, "A continuation did not advance"
            seen.add(page["page"])
            self.pages.append(
                {
                    "source_tool": page["source_tool"],
                    "characters": len(
                        json.dumps(response.model_dump(mode="json"), ensure_ascii=False)
                    ),
                }
            )
            merge(data, page["fields"])
            if page["continuation"] is None:
                return response.model_copy(
                    update={"structured_content": data, "is_error": source_error}
                )
            response = await self.sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": page["seed_id"],
                    "continuation": page["continuation"],
                },
            )
            assert not response.is_error, response
