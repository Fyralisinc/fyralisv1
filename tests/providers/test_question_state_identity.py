"""The provider must be able to associate schema version choices with actual State facts."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, ContextTrigger
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticToolName,
)
from tests.support.providers_codex_cli import _output_path, _request


@pytest.mark.parametrize("formation", ["observed", "synthesized"])
def test_state_identity_roundtrips_actual_prompt_schema_and_parser(formation):
    base = _request()
    support = RunHandle(kind=HandleKind.EVIDENCE, token="state-only-evidence")
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="durable-lineage"),
        entry_version_id="immutable-version-7",
        dimension="January approval duration",
        statement="Cedar's January approval took five days.",
        formation_mode=formation,
        learning_receipt_digest="7" * 64 if formation == "synthesized" else None,
        supporting_evidence_handles=(support,),
    )
    request = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "capabilities": frozenset({RunCapability.ANSWER}),
            "context": base.context.model_copy(
                update={
                    "mode": BootstrapMode.ANSWER,
                    "trigger": ContextTrigger(
                        mode=BootstrapMode.ANSWER, question="How long was the January review?"
                    ),
                }
            ),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
            "object_dossiers": (),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            ),
            "remaining_search_rounds": 0,
        }
    )

    def runner(command, prompt, workspace, timeout):
        payload = json.JSONDecoder().raw_decode(
            prompt.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1]
        )[0]
        fact = payload["object_local_states"][0]["entries"][0]
        assert fact["entry_version_id"] == entry.entry_version_id
        assert fact["entry"] == entry.entry.token
        assert fact["statement"] == entry.statement
        assert fact["supporting_evidence_handles"] == [support.token]
        assert support.token not in {e["handle"] for e in payload["record_catalog"]["evidence"]}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        answer = schema["properties"]["calls"]["items"]["anyOf"][0]
        props = answer["properties"]["segments"]["items"]["properties"]
        assert props["state_entry_version_ids"]["items"]["enum"] == [fact["entry_version_id"]]
        assert support.token in props["citation_handles"]["items"]["enum"]
        # Select the fact's ID from the rendered payload, not the typed request or test oracle.
        _output_path(command).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": fact["statement"],
                                    "factual": True,
                                    "state_entry_version_ids": [fact["entry_version_id"]],
                                    "citation_handles": fact["supporting_evidence_handles"],
                                }
                            ],
                            "coverage_statement": "One January outcome.",
                        }
                    ]
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    response = CodexCliProvider(CodexCliConfig(), runner=runner).deliberate(request)
    segment = response.calls[0].segments[0]
    assert segment.state_entry_version_ids == (entry.entry_version_id,)
    assert segment.citation_handles == (support,)
    assert segment.text == entry.statement


@pytest.mark.parametrize("presentation", ["catalog", "detailed"])
def test_compaction_keeps_exact_read_only_identity_without_changing_mutation_or_legacy_shape(
    presentation,
):
    from fyralis.providers.codex_cli import _compact_object_local_state

    entry = {
        "entry": {"token": "lineage"},
        "entry_version_id": "version-2",
        "presentation": presentation,
        "statement": "A fact.",
        "dimension": "status",
    }
    value = {"entries": [entry]}
    assert (
        _compact_object_local_state(value, read_only=True)["entries"][0]["entry_version_id"]
        == "version-2"
    )
    assert "entry_version_id" not in _compact_object_local_state(value)["entries"][0]
    del entry["entry_version_id"]
    assert (
        "entry_version_id" not in _compact_object_local_state(value, read_only=True)["entries"][0]
    )
