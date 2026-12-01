"""Source-shaped native publication/replay; transport decisions are scripted, not live."""

import asyncio
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest
from psycopg.types.json import Jsonb

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import AddAliasRequest, BindEvidenceRequest, Mention, ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    GoalOperation,
    RunCapability,
    SemanticModelPreflightError,
    reconciliation_request,
)
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, short_context
from tests.support.semantic_loop_object_states import _start_run

FIXTURE = (
    Path(__file__).parents[1]
    / "providers/fixtures/goal_selection/alpen-participation-scope-v12.json"
)
PROGRESS = (
    "STR-4030 reports a rejected/done past feasibility investigation into recovering the "
    "pre-regenesis Testnet III EE fullnode from backups. Recovery and shared access are "
    "conditional in that scope; the record does not establish that either happened or "
    "that an ongoing recovery pursuit exists."
)

FEE_PROGRESS = (
    "The Alpen max_fee request concerns sequencer payments to Bitcoin miners. "
    "Signoff was requested; no granted approval or selected number is established."
)


def historical_review_receipt(connection_factory, version=None):
    """Synthetic pre-version-binding receipt; no production record is rewritten."""
    with connection_factory() as c:
        batch_id, request, recovery = c.execute(
            "SELECT batch_id,request_json,recovery_json "
            "FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone()
        request["contract"] = "shared-identity-batch-v33-acquisition-continuation"
        request["native_author_contract"] = "native-subject-state-v1"
        if version is None:
            request.pop("core_goal_participation_contract", None)
        else:
            request["core_goal_participation_contract"] = version
        review = recovery["state_draft"].setdefault(
            "core_participation_review",
            {
                "contract": "historical",
                "input_digest": "retained-historical-view",
                "review": {"complete": True, "gaps": []},
            },
        )
        review["contract"] = version or "core-goal-participation-v10-bounded-goal-appends"
        review["review"].pop("observations", None)
        c.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions "
            "SET request_json=%s,recovery_json=%s WHERE batch_id=%s",
            (Jsonb(request), Jsonb(recovery), batch_id),
        )


def held_rows(connection_factory):
    tables = (
        "workflow_assimilation.shared_identity_sessions",
        "workflow_assimilation.batches",
        "workflow_assimilation.batch_attempts",
        "workflow_assimilation.batch_interruptions",
        "workflow_assimilation.tenant_leases",
        "evidence.route_outbox",
    )
    with connection_factory() as c:
        return {
            table: c.execute(
                f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            for table in tables
        }


@pytest.mark.parametrize(
    "lost_ack,legacy_hold",
    [
        (False, False),
        (True, False),
        (False, True),
        (False, "core-goal-participation-v11-actionable-source-scope"),
        (False, "core-goal-participation-v12-source-complete-pursuit-context"),
    ],
)
def test_native_source_scope_preserves_participants_state_observation_and_zero_call_replay(
    connection_factory, tenant, lost_ack, legacy_hold
):
    case = json.loads(FIXTURE.read_text())
    names = tuple(case["sources"])
    # A minimal synthetic authority context, not a reconstruction of all 30 Alpen triggers.
    # Deliberately make the historical record a trigger here: trigger != current intent.
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        tuple(case["sources"][n]["content"] for n in names),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    evidence = dict(zip(names, ids, strict=True))
    company = register_object(app.objects, tenant, "Alpen", "alpen", kind=ObjectKind.ORGANIZATION)
    asm = register_object(app.objects, tenant, "ASM", "existing-vk-context", kind=ObjectKind.SYSTEM)
    people = {
        alias: register_object(app.objects, tenant, native, alias, kind=ObjectKind.PERSON)
        for alias, native in case["people"].items()
    }
    recipient_alias = "<@U09FZUEJ5CG>"
    app.objects.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=people["fee_signoff_recipient"].object_id,
            alias=recipient_alias,
        ),
        "signoff-source-alias",
    )
    for name, identifier in evidence.items():
        actors = {actor for g in case["role_gaps"] if g["source"] == name for actor in g["people"]}
        source = app.evidence.get(tenant, identifier, viewer)
        known = [company, *(people[p] for p in actors)]
        bind_objects(
            app.objects,
            source,
            tuple(o for o in known if o.canonical_name in source.candidate.content),
            viewer,
        )
        if name == "fee_signoff":
            start = source.candidate.content.index(recipient_alias)
            app.objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=identifier,
                    mention=Mention(
                        text=recipient_alias, start=start, end=start + len(recipient_alias)
                    ),
                    resolver_version="exact-v1",
                    principal=viewer,
                ),
                "source-signoff-recipient",
            )
    original = app.evidence.get(tenant, ids[0], viewer)
    context = _start_run(app.retrieval, app.journal, tenant, viewer, original, "seed-source-goals")
    seed = tuple(
        GoalOperation(
            goal_id="goal-" + key,
            operation="add",
            ordinal=i,
            expected_version=0,
            owner_object_id=company.object_id,
            desired_state=goal["desired_state"],
            standing=goal["standing"],
            grounded_object_ids=(company.object_id,),
            contextual_object_ids=(asm.object_id,) if key == "vk" else (),
            operation_evidence_ids=tuple(
                evidence[name] for name in [case["goal_basis_source"][key]]
            ),
            supporting_evidence_ids=tuple(
                evidence[name] for name in [case["goal_basis_source"][key]]
            ),
            reason="Issued current pursuit; this proof will preserve its scope and owner.",
            access_scope_digest=context.snapshot.access_scope_digest,
        )
        for i, (key, goal) in enumerate(case["goals"].items(), 1)
    )
    app.goals.apply(
        tenant, RunId("seed-source-goals"), viewer, seed, expected_publication_sequence=0
    )

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.stages = []

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("Retired reviewer cannot dispatch")

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.context = short_context(
                reconciliation_request(request, identity_pending=True), args[0]
            )
            return super().propose_atomic_joint_batch(request, *args, **kwargs)

        def role_rows(self, goals):
            actor_handles = {o.canonical_name: o.object.token for o in self.context.object_catalog}
            by_content = {e.content: e.handle.token for e in self.context.evidence}
            rows = []
            for goal in goals:
                key = next(
                    k
                    for k, g in case["goals"].items()
                    if g["desired_state"] == goal["desired_state"]
                )
                role_gaps = [g for g in case["role_gaps"] if g["goal"] == key]
                if not role_gaps:
                    continue
                participants = sorted(
                    {actor_handles[case["people"][p]] for g in role_gaps for p in g["people"]}
                )
                rows.append(
                    {
                        "operation": "revise",
                        "goal": goal["handle"],
                        "owner": None,
                        "standing": goal["standing"],
                        "desired_state": goal["desired_state"],
                        "grounded_objects": goal["grounded_objects"],
                        "contextual_objects": goal["contextual_objects"] + participants,
                        "basis_evidence": [
                            by_content[case["sources"][g["source"]]["content"]] for g in role_gaps
                        ],
                        "inherit_prior_support": True,
                        "close_reason": None,
                        "reason": " ".join(g["reason"] for g in role_gaps),
                    }
                )
            return rows

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            terminal = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                self.stages.append("author")
                owner = next(
                    o.object.token
                    for o in self.context.object_catalog
                    if o.canonical_name == "Alpen"
                )
                basis = next(
                    e.handle.token
                    for e in self.context.evidence
                    if e.content == case["sources"]["historical_recovery"]["content"]
                )
                goals = [
                    {
                        **g.model_dump(mode="json"),
                        "handle": g.handle.token,
                        "grounded_objects": [h.token for h in g.grounded_objects],
                        "contextual_objects": [h.token for h in g.contextual_objects],
                    }
                    for g in self.context.goals
                ]
                self.proposal = {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": owner,
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "What did STR-4030 establish?",
                                        "current_answer": PROGRESS,
                                        "admission_path": "direct_durable",
                                        "consequence": "Retains past scope and uncertainty.",
                                        "basis_evidence_handles": [basis],
                                        "contextual_objects": [],
                                    },
                                    {
                                        "decision": "current",
                                        "stable_question": (
                                            "What did the max_fee signoff request establish?"
                                        ),
                                        "current_answer": FEE_PROGRESS,
                                        "admission_path": "direct_durable",
                                        "consequence": (
                                            "Preserves requested approval without a false EE role."
                                        ),
                                        "basis_evidence_handles": [
                                            next(
                                                e.handle.token
                                                for e in self.context.evidence
                                                if e.content == case["sources"][name]["content"]
                                            )
                                            for name in ("fee_signoff", "fee_parent")
                                        ],
                                        "contextual_objects": [],
                                    },
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "goal_updates": [
                            {k: v for k, v in row.items() if k not in {"owner", "close_reason"}}
                            for row in self.role_rows(goals)
                        ],
                    },
                }

                async def author():
                    async with client(command, environment) as sdk:
                        result = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "stage_state_changes",
                                    {
                                        "submission": self.proposal,
                                    },
                                ),
                            )
                        ).structured_content
                        assert result.get("settled"), result.get("issues", result)
                        return {"result": {"reviewed_draft": result["draft_digest"]}}

                result = asyncio.run(author())
            else:
                raise AssertionError("Only the original author transport is permitted")
            jsonschema.validate(result, terminal)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()

    def fault(stage):
        if legacy_hold and stage == "after_state_commit":
            raise RuntimeError("Held before author publication")
        if lost_ack and stage == "after_batch_receipt":
            raise RuntimeError("Lost acknowledgment after source-scoped publication")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    if legacy_hold:
        with pytest.raises(RuntimeError, match="Held before author publication"):
            runner.run(viewer, ids)
    elif lost_ack:
        with pytest.raises(RuntimeError, match="Lost acknowledgment"):
            runner.run(viewer, ids)
    else:
        assert runner.run(viewer, ids).acknowledged
    assert model.stages == ["author"]

    def forbidden(*args, **kwargs):
        raise AssertionError("Durable accepted source/review/publication must not call a provider")

    cold = SharedIdentityBatchRunner(
        app,
        CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden),
        CONFIG,
    )
    if legacy_hold:
        historical_review_receipt(
            connection_factory, legacy_hold if isinstance(legacy_hold, str) else None
        )
        before = held_rows(connection_factory)
        with pytest.raises(SemanticModelPreflightError) as refusal:
            cold.run(viewer, ids)
        assert refusal.value.error_code == "author_only_contract_requires_reassessment"
        assert held_rows(connection_factory) == before
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (2,)
        return
    result = cold.run(viewer, ids)
    assert result.acknowledged
    assert cold.run(viewer, ids).replayed
    saved = cold.sessions.load(tenant, result.batch.batch_id)
    assert saved["request"]["contract"] == "shared-identity-batch-v35-single-admission"
    assert "core_goal_participation_contract" not in saved["request"]
    assert "core_participation_review" not in saved["recovery"]["state_draft"]
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("inspect-source-scope"))
    goals = app.goals.load(tenant, viewer, snapshot, object_ids=(company.object_id,)).goals
    assert len(goals) == 2
    for goal in goals:
        key = goal.goal_id.removeprefix("goal-")
        original = case["goals"][key]
        expected_people = {
            people[p].object_id for g in case["role_gaps"] if g["goal"] == key for p in g["people"]
        }
        assert goal.desired_state == original["desired_state"]
        assert goal.standing == original["standing"] and goal.status == "active"
        assert goal.owner_object_id == company.object_id
        assert set(goal.contextual_object_ids) == expected_people | (
            {asm.object_id} if key == "vk" else set()
        )
        assert goal.grounded_object_ids == (company.object_id,)
        assert set(goal.supporting_evidence_ids) == {
            evidence[case["goal_basis_source"][key]],
            *(evidence[g["source"]] for g in case["role_gaps"] if g["goal"] == key),
        }
        if key == "fee":
            assert goal.version == 1 and not goal.contextual_object_ids
            continue
        assert goal.reason == " ".join(g["reason"] for g in case["role_gaps"] if g["goal"] == key)
        assert goal.version == 2
    states = app.object_states.load(tenant, viewer, snapshot, (company.object_id,))
    entries = {entry.statement: entry for entry in states.targets[0].current.active_entries}
    assert set(entries) == {PROGRESS, FEE_PROGRESS}
    assert entries[PROGRESS].basis_evidence_ids == (evidence["historical_recovery"],)
    assert set(entries[FEE_PROGRESS].basis_evidence_ids) == {
        evidence["fee_signoff"],
        evidence["fee_parent"],
    }
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (3,)
    # A completed historical receipt is still readable/replayable, without reinterpreting
    # its review, generating a new proposal or silently migrating the saved bytes.
    for version in (
        None,
        "core-goal-participation-v11-actionable-source-scope",
        "core-goal-participation-v12-source-complete-pursuit-context",
    ):
        historical_review_receipt(connection_factory, version)
        before = held_rows(connection_factory)
        assert cold.run(viewer, ids).replayed
        assert held_rows(connection_factory) == before
