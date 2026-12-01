"""Native output does not construct rich-only data and discard it afterward."""

import ast
import copy
import inspect
import json
import sys

from fyralis.providers import codex_cli
from fyralis.semantic_loop.belief_reconciliation import ReconciliationBeliefContext
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
)
from tests.support.providers_question_review import fixture


def test_native_joint_builds_zero_discarded_previews_and_preserves_exact_material(monkeypatch):
    request, _ = fixture()
    beliefs = tuple(
        ReconciliationBeliefContext(
            belief=ObjectLocalStateEntryHandle(token=f"belief-{index}"),
            topic=f"Question {index}?",
            lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
            statement="A retained supported answer.",
            basis_evidence_handles=(request.evidence[0].handle,),
        )
        for index in range(500)
    )
    request = request.model_copy(
        update={
            "objects": (request.objects[0].model_copy(update={"beliefs": beliefs}),),
        }
    )
    before = request.model_dump_json()
    calls = []

    def profile(frame, event, value):
        if (
            event == "return"
            and frame.f_code.co_name == "basis_preview"
            and frame.f_code.co_filename.endswith("providers/codex_cli.py")
        ):
            calls.append(len(value))

    sys.setprofile(profile)
    try:
        current = codex_cli._native_joint_payload(request)
    finally:
        sys.setprofile(None)
    assert calls == []
    rich = codex_cli._belief_reconciliation_payload(request)
    assert all(
        row["basis_preview"]
        == [
            {
                "handle": request.evidence[0].handle.token,
                "source_handle": request.evidence[0].source_handle.token,
                "signal_type": request.evidence[0].signal_type,
                "content": request.evidence[0].content,
                "event_time": None,
            }
        ]
        for owner in rich["objects"]
        for row in owner["current_beliefs"]
    )
    build = codex_cli._belief_reconciliation_payload

    def old_rich_then_strip(value, **_):
        old = copy.deepcopy(build(value))
        for owner in old["objects"]:
            for belief in owner["current_beliefs"]:
                belief.pop("basis_preview", None)
        return old

    monkeypatch.setattr(codex_cli, "_belief_reconciliation_payload", old_rich_then_strip)
    assert json.dumps(codex_cli._native_joint_payload(request), separators=(",", ":")) == (
        json.dumps(current, separators=(",", ":"))
    )
    assert request.model_dump_json() == before


def test_every_native_original_reader_producer_forwards_the_batch_owner():
    from fyralis.app import shared_identity_batch

    for module in (codex_cli, shared_identity_batch):
        producers = [
            node
            for node in ast.walk(ast.parse(inspect.getsource(module)))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "EvidenceNavigation"
            and any(key.arg == "read_state_originals" for key in node.keywords)
        ]
        assert len(producers) == (3 if module is codex_cli else 1)
        assert all(
            any(key.arg == "read_state_originals_many" for key in node.keywords)
            for node in producers
        )
    runner = inspect.getsource(shared_identity_batch.SharedIdentityBatchRunner)
    assert runner.count('"read_state_originals_many"') == 3
