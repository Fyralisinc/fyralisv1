import hashlib
import json
from pathlib import Path

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)

ROOT = Path(__file__).resolve().parents[2] / "benchmarks" / "semantic_compiler_v1"


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def test_frozen_semantic_compiler_cases_match_their_manifest() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    cases = (ROOT / "cases.jsonl").read_bytes()

    assert manifest["benchmark_version"] == "semantic-compiler-v1"
    assert manifest["files"]["cases.jsonl"] == hashlib.sha256(cases).hexdigest()
    assert len(cases.splitlines()) == 14


def test_contract_perfect_actions_are_representable_by_the_runtime_tool_schema() -> None:
    cases = tuple(
        json.loads(line) for line in (ROOT / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    )
    evidence = _handle(HandleKind.EVIDENCE, "trigger")

    for case in cases:
        operations = case["expected_actions"]
        if operations == [{"action": "NO_CHANGE"}]:
            continue
        calls = []
        for owner in dict.fromkeys(item["owner"] for item in operations):
            owned = [item for item in operations if item["owner"] == owner]
            calls.append(
                UpdateObjectStateCall(
                    object=_handle(HandleKind.OBJECT, owner),
                    add=tuple(
                        StateEntryAdd(

                            lifecycle=ObjectLocalStateLifecycle(
                                item.get("lifecycle_mode", "continuous")
                            ),
                            dimension=item["dimension"],
                            statement=f"{owner} has the current {item['dimension']} belief.",
                            basis_evidence_handles=(evidence,),
                        )
                        for item in owned
                        if item["action"] == "ADD"
                    ),
                    revise=tuple(
                        StateEntryRevision(
                            entry=ObjectLocalStateEntryHandle(token=f"{owner}-{item['dimension']}"),
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement=f"{owner} has the revised {item['dimension']} belief.",
                            basis_evidence_handles=(evidence,),
                        )
                        for item in owned
                        if item["action"] == "REVISE"
                    ),
                    support=tuple(
                        StateEntrySupport(
                            entry=ObjectLocalStateEntryHandle(token=f"{owner}-{item['dimension']}"),
                            evidence_handle=evidence,
                            reason="The trigger corroborates the complete unchanged answer.",
                        )
                        for item in owned
                        if item["action"] == "SUPPORT"
                    ),
                    close=tuple(
                        StateEntryClosure(
                            entry=ObjectLocalStateEntryHandle(token=f"{owner}-{item['dimension']}"),
                            disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                            reason=f"{item['dimension']} ended.",
                            basis_evidence_handles=(evidence,),
                        )
                        for item in owned
                        if item["action"] == "CLOSE"
                    ),
                )
            )

        assert sum(
            len(call.add) + len(call.revise) + len(call.support) + len(call.close) for call in calls
        ) == len(operations)


def test_cases_cover_every_compiler_action_and_both_lifecycles() -> None:
    cases = tuple(
        json.loads(line) for line in (ROOT / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    )
    actions = {item["action"] for case in cases for item in case["expected_actions"]}
    lifecycles = {
        item["lifecycle_mode"]
        for case in cases
        for item in case["expected_actions"]
        if "lifecycle_mode" in item
    }

    assert actions == {"ADD", "REVISE", "SUPPORT", "CLOSE", "NO_CHANGE"}
    assert lifecycles == {"continuous", "episodic"}
