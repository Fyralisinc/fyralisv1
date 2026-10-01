"""Native and staged Object tools preserve a prepared delta and refresh at most once."""

import asyncio
from contextlib import contextmanager

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.providers.test_precise_repair_feedback import invoke
from tests.support.providers_native_belief_search import native_turn


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("covered", [False, True])
def test_object_lookup_refreshes_once_only_when_needed(monkeypatch, native, covered):
    provider = CodexCliProvider(CodexCliConfig())
    request = native_turn()
    reads = []

    def current():
        reads.append(True)
        return request

    def host(_):
        return {"sources": [], **({"context_delta": {}} if covered else {})}

    @contextmanager
    def runner(*args, **kwargs):
        with CodexSearchMcpServer(
            lambda _: None,
            identity_batch_tools=kwargs["identity_batch_tools"],
            refresh_context=kwargs["refresh_context"],
        ) as server:
            result = asyncio.run(
                invoke(
                    server,
                    "lookup_objects",
                    {"lookup": {"sources": [{"source": "S1", "names": ["Lantern"]}]}},
                )
            )
            assert not result.is_error, result
            assert result.structured_content["context_delta"] == {}
            assert len(reads) == (0 if covered else 1)
        raise RuntimeError("lookup refresh checked")
        yield

    monkeypatch.setattr(provider, "_search_runner", runner)
    with pytest.raises(RuntimeError, match="lookup refresh checked"):
        if native:
            provider.propose_atomic_joint_batch(request, [], lambda _: None, host, current)
        else:
            provider.reconcile_identity_batch(
                request, [], lambda _: None, lambda _: {}, host, current
            )
