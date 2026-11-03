"""Broader State research must fit the unchanged whole-packet input budget."""

import json

import httpx2
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunMode,
    SemanticToolName,
)
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize("remaining", [0, 1])
def test_expanded_packet_keeps_new_subject_and_whole_qualified_answers(remaining):
    base = _request()
    def entry(n):
        return ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=f"entry-{n}"),
            entry_version_id=f"version-{n}", dimension=f"What changed in area {n}?",
            statement="A supported observation. " * 60 + "Approval remains unconfirmed.",
            support_evidence_count=1,
            supporting_evidence_handles=base.model_evidence_handles[:1],
        )
    old = tuple(entry(n) for n in range(70))
    new = entry(71)
    turn = base.model_copy(update={
        "mode": RunMode.QUESTION, "max_input_characters": 100_000,
        "remaining_search_rounds": remaining, "search_max_characters": 8_000,
        "allowed_tools": (SemanticToolName.ANSWER,),
        "object_local_states": (
            ObjectLocalStateContext(object_handle=base.context.resolved_objects[0].handle,
                                    entries=old),
            ObjectLocalStateContext(object_handle=RunHandle(kind=HandleKind.OBJECT, token="new"),
                                    entries=(new,)),
        ),
    })
    provider = AskResponsesProvider(CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda *_: pytest.fail("No physical call in packet proof"),
        client=httpx2.Client(transport=httpx2.MockTransport(
            lambda _: pytest.fail("No physical call in packet proof"))))
    provider.preflight(turn)
    prompt = provider.render_prompt(turn)
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    retained = [e for s in packet["object_local_states"] for e in s["entries"]]
    assert new.entry_version_id in {e["entry_version_id"] for e in retained}
    assert 1 < len(retained) < 71 and packet["question_state_selection_truncated"]
    assert all(e["statement"] == new.statement for e in retained)
    assert len(prompt) + len(json.dumps(_strict_output_schema(turn), ensure_ascii=False)) <= 100_000
    assert len(turn.object_local_states[0].entries) == 70  # no native-history mutation
    provider.close()
