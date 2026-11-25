"""Exact native question reads repair the original contaminated entry, without substitutes."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.semantic_loop import RunCapability
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run

QUESTION = "What operational availability has been confirmed?"
CONTAMINATED = "The financing archive records a EUR 900000 invoice; payment remains pending."
CORRECT = "The bridge fullnode recovered and its latest check succeeded; monitoring continues."


def _seed(app, tenant, viewer, owner, source, *, siblings):
    run_id = "exact-question-seed-" + owner.canonical_name.replace(" ", "-")
    context = _start_run(app.retrieval, app.journal, tenant, viewer, source, run_id)
    target = app.object_states.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    entries = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=index + 1,
            operation="add",
            dimension=f"Recorded baseline control {index:02}" if index < siblings else QUESTION,
            entry_id=f"{run_id}-{index}",
            entry_version=1,
            entry_version_id=f"{run_id}-{index}-v1",
            statement=(
                f"Existing baseline control {index:02} remains in effect."
                if index < siblings
                else CONTAMINATED
            ),
            basis_evidence_ids=(source.evidence_id,),
            grounded_object_ids=(owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for index in range(siblings + 1)
    )
    app.object_states.apply_effects(
        tenant,
        RunId(run_id),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(source.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                entry_mutations=entries,
                active_entry_version_ids=tuple(entry.entry_version_id for entry in entries),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(source.evidence_id,),
                    trigger_evidence_ids=(source.evidence_id,),
                ),
            ),
        ),
    )
    return entries


def _rows(connect):
    with connect() as connection:
        return connection.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.object_local_state_entry_versions t "
            "ORDER BY entry_version_id"
        ).fetchall()


def test_native_exact_question_repairs_same_entry_and_cold_publication_preserves_siblings(
    connection_factory,
    tenant,
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Operations Log reports: " + CORRECT,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    log = register_object(app.objects, tenant, "Operations Log", "exact-question-log")
    target = register_object(app.objects, tenant, "Alpen Bridge", "exact-question-owner")
    decoy = register_object(app.objects, tenant, "Testnet Delta", "exact-question-decoy")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (log,), viewer)
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement(str(viewer.principal_id)),
        document_key="exact-state-archive",
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                native_block_id="archive",
                text=target.canonical_name + " and " + decoy.canonical_name + ": " + CONTAMINATED,
            ),
        ),
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    ledger.append_document_revision(normalize_document(occurrence), "exact-state-original")
    original_id = (
        ledger.document_manifest(
            tenant,
            occurrence.source_instance_id,
            occurrence.document_key,
            viewer,
        )
        .sections[0]
        .evidence_id
    )
    original = app.evidence.get(tenant, original_id, viewer)
    bind_objects(app.objects, original, (target, decoy), viewer)
    entries = {}
    for owner in (target, decoy):
        entries[owner.object_id] = _seed(
            app,
            tenant,
            viewer,
            owner,
            original,
            siblings=34 if owner == target else 1,
        )
    before = _rows(connection_factory)
    contacts = []
    proof = {}

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("Independent semantic reviewer is disabled")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            contacts.append("native-author")
            packet = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
                )[0]
            )
            initial_owner = next(
                (
                    row["handle"]
                    for row in packet["object_catalog"]
                    if row["canonical_name"] == "Alpen Bridge"
                ),
                None,
            )
            assert not any(
                belief["stable_question"] == QUESTION
                for owner in packet["objects"]
                if owner["object"] == initial_owner
                for belief in owner["current_beliefs"]
            )

            async def drive():
                async with client(command, environment) as sdk:
                    tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}
                    assert "questions" in json.dumps(tools["lookup_objects"].input_schema)
                    lookup_request = {
                        "lookup": {
                            "sources": [
                                {
                                    "source": "S1",
                                    "names": ["Alpen Bridge"],
                                    "questions": [QUESTION],
                                }
                            ]
                        }
                    }
                    looked = await sdk.call_tool("lookup_objects", lookup_request)
                    assert not looked.is_error, looked
                    result = looked.structured_content
                    (source,) = result["sources"]
                    (question,) = source["state_questions"]
                    assert question["question"] == QUESTION
                    (match,) = question["matches"]
                    owner, belief = match["object"], match["belief"]
                    assert owner.startswith("R") and belief.startswith("R")
                    repeated = await sdk.call_tool("lookup_objects", lookup_request)
                    assert not repeated.is_error, repeated
                    assert repeated.structured_content["sources"][0]["state_questions"] == [
                        question
                    ]
                    delivered = next(
                        row
                        for row in result["context_delta"]["objects"]["upsert"]
                        if row["object"] == owner
                    )
                    existing = next(
                        row for row in delivered["current_beliefs"] if row["belief"] == belief
                    )
                    assert existing["stable_question"] == QUESTION
                    assert existing["current_answer"] == CONTAMINATED
                    assert delivered["state_read"]["total_entries"] == 35
                    sibling = next(
                        row
                        for row in delivered["current_beliefs"]
                        if row["stable_question"].startswith("Recorded baseline")
                    )
                    read = await sdk.call_tool(
                        "read_evidence",
                        {
                            "reads": [
                                {
                                    "evidence": packet["trigger_evidence_handles"][0],
                                    "part": "full",
                                }
                            ]
                        },
                    )
                    assert not read.is_error, read
                    # A concrete mistaken answer is staged on the issued existing entry.
                    # Its later edit supplies only changed meaning, never a replacement list.
                    proposal = {
                        "identity_batch": None,
                        "response": {
                            "kind": "finalize",
                            "objects": [
                                {
                                    "object": owner,
                                    "beliefs": [
                                        {
                                            "decision": "current",
                                            "belief": belief,
                                            "current_answer": CONTAMINATED,
                                            "inherit_prior_support": False,
                                            "admission_path": "existing_consequence",
                                            "consequence": (
                                                "Updates the latest bridge incident report."
                                            ),
                                            "basis_evidence_handles": [
                                                packet["trigger_evidence_handles"][0]
                                            ],
                                            "contextual_objects": [],
                                        },
                                        {"decision": "unaffected", "belief": sibling["belief"]},
                                    ],
                                    "remove": [],
                                }
                            ],
                            "open_investigations": [],
                            "investigation_decisions": [],
                        },
                    }
                    staged = await assess_fixture_support(
                        sdk, await sdk.call_tool("stage_state_changes", {"submission": proposal})
                    )
                    assert not staged.is_error, staged
                    assert staged.structured_content["settled"], staged
                    choice = next(
                        row
                        for row in staged.structured_content["edit_targets"]
                        if row.get("belief") == belief and row["kind"] == "fields"
                    )
                    assert choice["owner"] == owner and choice["question"] == QUESTION
                    bad = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "updates": [
                                        {"target": choice["target"], "fields": {"belief": None}}
                                    ],
                                }
                            },
                        ),
                    )
                    assert not bad.is_error and not bad.structured_content["settled"], bad
                    assert "identity" in json.dumps(bad.structured_content).lower()
                    choice = next(
                        row
                        for row in bad.structured_content["edit_targets"]
                        if row.get("belief") == belief and row["kind"] == "fields"
                    )
                    corrected = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "updates": [
                                        {
                                            "target": choice["target"],
                                            "fields": {
                                                "current_answer": CORRECT,
                                                "consequence": (
                                                    "Restores the source-grounded incident answer."
                                                ),
                                            },
                                        }
                                    ],
                                }
                            },
                        ),
                    )
                    assert not corrected.is_error and corrected.structured_content["settled"], (
                        corrected
                    )
                    proof.update(owner=owner, belief=belief, sibling=sibling["belief"])
                    return {"result": {"done": True}}

            result = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    def interrupted(stage):
        if stage == "after_state_commit":
            raise RuntimeError("exact-question publication interrupted")

    with pytest.raises(RuntimeError, match="exact-question publication interrupted"):
        SharedIdentityBatchRunner(app, Model(), CONFIG, fault=interrupted).run(viewer, ids)
    assert _rows(connection_factory) == before

    def forbidden(*args, **kwargs):
        raise AssertionError("Cold publication/replay must not contact a model")

    cold = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    runner = SharedIdentityBatchRunner(
        cold,
        CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden),
        CONFIG,
    )
    assert runner.run(viewer, ids).acknowledged
    after = _rows(connection_factory)
    prior = {row[0]["entry_version_id"]: row[0] for row in before}
    current = {row[0]["entry_version_id"]: row[0] for row in after}
    assert all(current[key] == row for key, row in prior.items())
    assert len(current) == len(prior) + 1
    (revision,) = [row for key, row in current.items() if key not in prior]
    original = entries[target.object_id][-1]
    assert revision["object_id"] == str(target.object_id)
    assert revision["entry_id"] == original.entry_id and revision["entry_version"] == 2
    assert revision["predecessor_version_id"] == original.entry_version_id
    assert revision["dimension"] == QUESTION and revision["statement"] == CORRECT
    with connection_factory() as connection:
        (active,) = connection.execute(
            "SELECT active_entry_version_ids FROM semantic_runs.object_local_state_effects "
            "WHERE object_id=%s ORDER BY state_version DESC LIMIT 1",
            (str(target.object_id),),
        ).fetchone()
    assert original.entry_version_id not in active and revision["entry_version_id"] in active
    assert set(active) == {entry.entry_version_id for entry in entries[target.object_id][:-1]} | {
        revision["entry_version_id"],
    }
    assert runner.run(viewer, ids).replayed and _rows(connection_factory) == after
    assert contacts == ["native-author"] and proof

    # Entitlement changes invalidate frozen native conversations. Use fresh current
    # snapshots for the reader's independent authorization gate, preserving that fence.
    def read_original(label):
        context = _start_run(
            cold.retrieval, cold.journal, tenant, viewer, trigger, "exact-question-acl-" + label
        )
        return cold.object_states.lookup_answers(
            tenant,
            viewer,
            context.snapshot,
            QUESTION,
            object_ids=(decoy.object_id,),
        )

    (visible,) = read_original("allowed")
    assert visible.entry.entry_id == entries[decoy.object_id][-1].entry_id
    assert visible.entry.statement == CONTAMINATED
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-exact-state-original",
    )
    assert read_original("revoked") == ()
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement(str(viewer.principal_id), observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "restore-exact-state-original",
    )
    (restored,) = read_original("restored")
    assert restored == visible and _rows(connection_factory) == after
