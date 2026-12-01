"""Exact Alpen excerpts through native correction/publication/replay; decisions are scripted."""

import asyncio
import copy
import hashlib
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.objects import AddAliasRequest, BindEvidenceRequest, Mention, ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, short_context
from tests.support.semantic_loop_object_states import _start_run

FIXTURE = Path(__file__).parents[1] / (
    "providers/fixtures/goal_selection/alpen-participation-adjudicated-v13.json"
)
UNCERTAINTY = (
    "Simanta named Abhishek as the fee-model contact and asked Stefano to coordinate. "
    "The source does not establish that Abhishek is canonical Abishkar Chhetri; that "
    "identity remains unresolved. Costs, commitment and completion are not established."
)


@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "lost-acknowledgment"])
@pytest.mark.parametrize("mistake", ["source-reference", "goal-reference"])
def test_source_adjudicated_role_correction_retains_identity_uncertainty_and_cold_replays(
    connection_factory, tenant, interrupt, mistake
):
    case = json.loads(FIXTURE.read_text())
    for source in case["sources"].values():
        assert hashlib.sha256(source["content"].encode()).hexdigest() == source["content_sha256"]
    names = tuple(case["sources"])
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        tuple(case["sources"][k]["content"] for k in names),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    evidence = dict(zip(names, ids, strict=True))
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    reviewer = register_object(
        app.objects, tenant, case["role"]["person_name"], "report-reviewer", kind=ObjectKind.PERSON
    )
    existing = register_object(
        app.objects,
        tenant,
        "Existing audit participant",
        "earlier-participant",
        kind=ObjectKind.PERSON,
    )
    candidate = register_object(
        app.objects, tenant, "Abishkar Chhetri", "identity-candidate", kind=ObjectKind.PERSON
    )
    app.objects.add_alias(
        AddAliasRequest(
            tenant_id=tenant, object_id=reviewer.object_id, alias="reviewer@alpenlabs.io"
        ),
        "issued-reviewer-alias",
    )
    candidate_alias = "abishkar@alpenlabs.io"
    app.objects.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=candidate.object_id, alias=candidate_alias),
        "issued-meeting-attendee-alias",
    )
    for name, identifier in evidence.items():
        source = app.evidence.get(tenant, identifier, viewer)
        known = (company, reviewer) if name == "audit_report" else (company,)
        bind_objects(
            app.objects,
            source,
            tuple(o for o in known if o.canonical_name in source.candidate.content),
            viewer,
        )
        if name == "fee_contact":
            start = source.candidate.content.index(candidate_alias)
            app.objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=identifier,
                    mention=Mention(
                        text=candidate_alias, start=start, end=start + len(candidate_alias)
                    ),
                    resolver_version="exact-v1",
                    principal=viewer,
                ),
                "source-meeting-attendee",
            )
    original = app.evidence.get(tenant, ids[0], viewer)
    context = _start_run(
        app.retrieval, app.journal, tenant, viewer, original, "seed-adjudicated-goals"
    )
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
            contextual_object_ids=(existing.object_id,) if key == "audit" else (),
            operation_evidence_ids=(evidence["audit_basis" if key == "audit" else "fee_contact"],),
            supporting_evidence_ids=(evidence["audit_basis" if key == "audit" else "fee_contact"],),
            reason="Source-qualified isolated prior pursuit with preserved scope and participants.",
            access_scope_digest=context.snapshot.access_scope_digest,
        )
        for i, (key, goal) in enumerate(case["goals"].items(), 1)
    )
    app.goals.apply(
        tenant, RunId("seed-adjudicated-goals"), viewer, seed, expected_publication_sequence=0
    )
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("prior-adjudicated-goals"))
    prior = {
        g.goal_id: g
        for g in app.goals.load(tenant, viewer, snapshot, object_ids=(company.object_id,)).goals
    }

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)
            self.stages = []
            self.reviews = []
            self.quote_corrections = 0
            self.reference_corrections = 0

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            self.request = short_context(
                reconciliation_request(request, identity_pending=True),
                sources,
            )
            return super().propose_atomic_joint_batch(request, sources, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            terminal = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
                self.stages.append("author")
                owner = next(
                    o.object.token
                    for o in self.request.object_catalog
                    if o.canonical_name == "Alpen"
                )
                self.basis = {
                    key: next(
                        e.handle.token
                        for e in self.request.evidence
                        if e.content == source["content"]
                    )
                    for key, source in case["sources"].items()
                }
                proposal = {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "goal_updates": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "objects": [
                            {
                                "object": owner,
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "Who is the fee-model contact?",
                                        "current_answer": UNCERTAINTY,
                                        "admission_path": "direct_durable",
                                        "basis_evidence_handles": [self.basis["fee_contact"]],
                                        "contextual_objects": [],
                                        "consequence": "Retain source role and identity gap.",
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                    },
                }
                tool, argument = "stage_state_changes", {"submission": proposal}
            else:
                raise AssertionError("Source-adjudicated author flow invoked a reviewer")

            async def invoke():
                async with client(command, environment) as sdk:
                    person = next(
                        o
                        for o in self.request.object_catalog
                        if o.canonical_name == case["role"]["person_name"]
                    )
                    candidate_person = next(
                        o
                        for o in self.request.object_catalog
                        if o.canonical_name == "Abishkar Chhetri"
                    )
                    assert person.object != candidate_person.object
                    assert "reviewer@alpenlabs.io" in prompt
                    goal = next(
                        g
                        for g in self.request.goals
                        if g.desired_state == case["goals"]["audit"]["desired_state"]
                    )
                    row = {
                        "operation": "revise",
                        "goal": goal.handle.token,
                        "standing": goal.standing,
                        "desired_state": goal.desired_state,
                        "grounded_objects": [h.token for h in goal.grounded_objects],
                        "contextual_objects": [h.token for h in goal.contextual_objects]
                        + [person.object.token],
                        "basis_evidence": [self.basis["audit_report"]],
                        "inherit_prior_support": True,
                        "reason": case["role"]["reason"],
                    }
                    argument["submission"]["response"]["goal_updates"] = [row]
                    mistaken = copy.deepcopy(argument)
                    if mistake == "goal-reference":
                        mistaken["submission"]["response"]["goal_updates"][0]["goal"] = (
                            "goal:dd11105cf5ab5f70d98b54"
                        )
                    else:
                        mistaken["submission"]["response"]["goal_updates"][0]["basis_evidence"] = [
                            "h_not_issued"
                        ]
                    bad = await sdk.call_tool(tool, mistaken)
                    rejected = bad.structured_content or {}
                    assert bad.is_error or not rejected.get("settled", False), bad
                    self.reference_corrections += 1
                    with connection_factory() as c:
                        assert c.execute(
                            "SELECT count(*) FROM semantic_runs.goal_versions"
                        ).fetchone() == (2,)
                    if rejected.get("edit_targets"):
                        receipt = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {
                                            "removals": [
                                                draft_choice(rejected, fields=("desired_state",))
                                            ],
                                            "additions": [
                                                {
                                                    "target": draft_choice(
                                                        rejected,
                                                        kind="collection",
                                                        label="goal_updates",
                                                    ),
                                                    "value": row,
                                                }
                                            ],
                                        }
                                    },
                                ),
                            )
                        ).structured_content
                    else:
                        receipt = (await sdk.call_tool(tool, argument)).structured_content
                    assert receipt.get("settled"), receipt
                    return {"result": {"done": True}}

            output = asyncio.run(invoke())
            jsonschema.validate(output, terminal)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()

    def fault(stage):
        if interrupt and stage == "after_batch_receipt":
            raise RuntimeError("lost acknowledgment after adjudicated publication")

    config = CONFIG.model_copy(update={"company_state_owner_object_id": company.object_id})
    runner = SharedIdentityBatchRunner(app, model, config, fault=fault)
    if interrupt:
        with pytest.raises(RuntimeError, match="lost acknowledgment"):
            runner.run(viewer, ids)
    else:
        assert runner.run(viewer, ids).acknowledged
    assert model.stages == ["author"]
    assert model.reference_corrections == 1
    assert model.reviews == []

    def forbidden(*args, **kwargs):
        raise AssertionError("Cold publication/replay must not call a provider")

    cold = SharedIdentityBatchRunner(
        app, CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden), config
    )
    result = cold.run(viewer, ids)
    assert result.acknowledged and cold.run(viewer, ids).replayed
    saved = cold.sessions.load(tenant, result.batch.batch_id)
    assert saved["recovery"]["state_draft"].get("core_participation_review") is None
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("read-adjudicated-publication"))
    current = {
        g.goal_id: g
        for g in app.goals.load(tenant, viewer, snapshot, object_ids=(company.object_id,)).goals
    }
    assert current["goal-fee"] == prior["goal-fee"]
    audit = current["goal-audit"]
    assert audit.contextual_object_ids == (existing.object_id, reviewer.object_id)
    assert candidate.object_id not in audit.contextual_object_ids
    assert (audit.desired_state, audit.owner_object_id, audit.standing, audit.status) == (
        prior["goal-audit"].desired_state,
        prior["goal-audit"].owner_object_id,
        prior["goal-audit"].standing,
        prior["goal-audit"].status,
    )
    assert set(audit.supporting_evidence_ids) == {evidence["audit_basis"], evidence["audit_report"]}
    states = app.object_states.load(tenant, viewer, snapshot, (company.object_id,))
    (entry,) = states.targets[0].current.active_entries
    assert entry.statement == UNCERTAINTY and entry.contextual_object_ids == ()
    assert entry.basis_evidence_ids == (evidence["fee_contact"],)
    assert app.goals.load(tenant, viewer, snapshot, object_ids=(candidate.object_id,)).goals == ()
    assert app.goals.load(tenant, viewer, snapshot, object_ids=(reviewer.object_id,)).goals == (
        audit,
    )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (3,)
