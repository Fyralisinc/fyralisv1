"""Controlled published inputs and real native Goal/Work services; no live providers.

Only fixture setup authors the existing published capability dataset. The serving runtime
has no Learning worker; its protected Learning tables are frozen before any user journey.
"""

import base64
import hashlib
import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import SecretStr

from fyralis.answering import GoalNextResolveRequest
from fyralis.app import CreateGoalRequest, GoalHostPolicy, compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.execution import CompanyReferenceCandidate, GroundedReference, PreparationAuthority
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.artifacts import ArtifactUpload
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    GoalNextAction,
    GoalNextAnswer,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from scripts.serve_company_preview import preview_host
from tests.retrieval.conftest import principal
from tests.support.modular_company_seed import seed_modular_company
from tests.support.modular_company_workflows import AuthoredCompanyWorkModel, default_seed_abilities

SECRET = "synthetic-goal-work-proof-operator-0123456789"
TITLE = "Verify supplier exceptions from current orders and receipts"
PROTECTED = (
    "semantic_runs.learning_passes",
    "semantic_runs.capability_versions",
    "semantic_runs.capability_publications",
    "semantic_runs.background_learning_jobs",
)


class GoalChoices:
    """Authored choices qualify mechanics, not model judgment or commercial correctness."""

    def __init__(self):
        self.calls = []
        self.binding = None
        self.allowed = True

    def deliberate(self, request):
        assert self.allowed, "Saved app reads and Work must not contact a semantic model"
        self.calls.append(request)
        visible = [
            e
            for c in (request.context, *(r.results for r in request.search_results))
            for e in c.visible_evidence
            if "purchase-orders.csv" in e.content
        ]
        if not visible:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("supplier procedure orders receipts",)),)
            )
        source = visible[0]
        next_answer = None
        if request.goal_next_context is not None:
            next_answer = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextAction(
                    execution=GoalNextExecutionRef(
                        capability=self.binding.capability, binding_version=self.binding.version
                    ),
                    no_expectation_reason=(
                        "This fixture verifies a bounded artifact, not business fulfillment."
                    ),
                    statement=TITLE,
                    intended_effect="Produce an independently verified exceptions workbook.",
                    rationale="Use the published source-backed reconciliation procedure.",
                    constraints="Only the installed synthetic company-files workspace.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=(source.handle,),
                    target_condition_ids=(request.goal_next_context.gap_conditions[0].condition_id,)
                    if request.repair_scope is not None
                    else (),
                ),
            )
        gap = (
            GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Verify supplier exceptions",
                    position=(
                        "The reported procedure compares exact orders and receipts; "
                        "verification still needs to run."
                    ),
                    basis_evidence=(source.handle,),
                ),
                conditions=(
                    GoalGapCondition(
                        label="Verified reconciliation artifact",
                        status="unsatisfied",
                        summary="Run the source-backed procedure and verify its saved output.",
                        basis_evidence=(source.handle,),
                    ),
                ),
            )
            if request.allow_goal_gap
            else None
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=(
                                "The reported procedure reads orders and receipts, reconciles "
                                "quantities, and independently verifies the exceptions report."
                            ),
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement="Controlled synthetic procedure and declared Goal only.",
                    goal_gap=gap,
                    goal_next=next_answer,
                ),
            )
        )


@dataclass
class ProofEnvironment:
    runtime: object
    installation: CompanyWorkInstallation
    principal: object
    seeded: object
    work_model: AuthoredCompanyWorkModel
    goal_model: GoalChoices
    policy: GoalHostPolicy
    root: Path
    now: datetime
    goal: object = None
    next: object = None

    def browser(self, origin, static_root):
        return preview_host(
            ProductGoalBrowserHttpApp(
                self.runtime,
                bearer_secret=SecretStr(SECRET),
                policy=self.policy,
                origin=origin,
                secure_cookie=False,
                operation_availability={"ask": False},
            ),
            static_root,
            company_writes=False,
            work_writes=True,
        )

    def protected(self):
        with self.runtime.connect() as c:
            result = {}
            for table in PROTECTED:
                rows = c.execute(
                    "SELECT to_jsonb(record)::text FROM " + table + " record ORDER BY 1"
                ).fetchall()
                result[table] = {
                    "count": len(rows),
                    "sha256": hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
                }
            return result

    def source_grant(self, revoked):
        binding = next(b for b in self.installation.bindings if b.ref.tool_id == "artifact.head")
        old = self.installation.authority.grant(self.principal, binding.ref)
        self.installation.authority.put_grant(
            self.principal, old.model_copy(update={"revoked": revoked}), expected=old
        )


def create_environment(connect, root, tenant, *, seeded=None, now=None):
    now = now or datetime.now(UTC)
    clock, p = FrozenClock(now), principal(tenant)
    root.mkdir(parents=True, exist_ok=True)
    workspace = root / "workspace"
    workspace.mkdir(exist_ok=True)
    original = default_seed_abilities()[0]
    ability = replace(
        original,
        preparation=original.preparation.model_copy(
            update={
                "maintenance": None,
                "slots": tuple(s for s in original.preparation.slots if s.key != "ends_at"),
            }
        ),
    )
    work_model, goal_model = AuthoredCompanyWorkModel(now), GoalChoices()
    box = {"seed": seeded} if seeded is not None else {}

    def candidates(viewer):
        seed = box.get("seed")
        if seed is None or viewer != p:
            return ()
        source = host.evidence.get(tenant, seed.sources[0], viewer)
        if source is None:
            return ()
        return (
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key="workspace",
                    connection_id=host.connection_id,
                    native_kind="workspace",
                    native_id="company-files",
                    canonical_id=str(seed.company.object_id),
                    source_reference=str(source.evidence_id),
                    source_version=source.stable_payload_digest,
                    access=source.candidate.access,
                ),
                aliases=("Company files",),
                is_default=True,
            ),
        )

    def current(viewer, ref):
        from fyralis.foundation import EvidenceId

        source = host.evidence.get(tenant, EvidenceId(ref.source_reference), viewer)
        return (
            viewer == p
            and source is not None
            and source.stable_payload_digest == ref.source_version
        )

    def authority(viewer, command):
        return (
            PreparationAuthority(
                "synthetic-goal-work",
                1,
                tuple(b.ref for b in host.bindings),
                frozenset({"company-files"}),
                16,
                12,
                now + timedelta(hours=2),
            )
            if viewer == p
            else None
        )

    host = CompanyWorkInstallation(
        connect,
        tenant_id=tenant,
        model=work_model,
        workspaces={"company-files": (workspace, AccessLabel(tenant_id=tenant))},
        authority=authority,
        references=NativeSlotResolver(candidates=candidates, current=current),
        reference_authorized=current,
        authorize_binding=lambda viewer, binding: viewer == p,
        can_manage=lambda viewer, t: viewer == p and t == tenant,
        clock=clock,
        context=lambda viewer: (
            {
                "actor_object_id": str(box["seed"].actor.object_id),
                "provider_object_id": str(box["seed"].company.object_id),
                "workspace_ids": ["company-files"],
            }
            if viewer == p
            else {}
        ),
    )

    def policy():
        return box["policy"]

    app = compose_runtime(
        connect,
        goal_model,
        clock=clock,
        company_work_installation=host,
        demonstration_authorizer=lambda viewer, owner: (
            GoalDeclarationGrant(actor_object_id=box["seed"].actor.object_id)
            if viewer == p and owner == box["seed"].company.object_id
            else None
        ),
        goal_declaration_authorizer=lambda viewer, owner: policy().declaration_authorizer(
            viewer, owner
        ),
        goal_gap_authorizer=lambda viewer, goal: policy().gap_authorizer(viewer, goal),
        goal_gap_reader_authorizer=lambda viewer, goal: policy().product_goal_authorizer(
            viewer, goal
        ),
        goal_graph_reader_authorizer=lambda viewer, goal: policy().product_goal_authorizer(
            viewer, goal
        ),
        goal_next_authorizer=lambda viewer, goal: policy().next_authorizer(viewer, goal),
    )
    if seeded is None:
        host.grant_local_tools(p, (p,), valid_until=now + timedelta(days=1))
        seeded = seed_modular_company(
            connect,
            p,
            abilities=(ability,),
            execution=host.execution,
            clock=clock,
            key="goal-work-fixture",
            company_name="SYNTHETIC Cedar Procurement",
            actor_name="Fixture operator",
        )
    box["seed"] = seeded
    policy_value = GoalHostPolicy(
        principal=p,
        actor_object_id=seeded.actor.object_id,
        company_name="SYNTHETIC Goal to Work qualification",
        product_goal_owner_object_ids=frozenset({seeded.company.object_id}),
        declaration_owner_object_ids=frozenset({seeded.company.object_id}),
        refresh_owner_object_ids=frozenset({seeded.company.object_id}),
        next_owner_object_ids=frozenset({seeded.company.object_id}),
    )
    box["policy"] = policy_value
    work_model.install(seeded, (ability,))
    goal_model.binding = seeded.bindings[0]
    env = ProofEnvironment(app, host, p, seeded, work_model, goal_model, policy_value, root, now)
    assert app.learning_worker is None and app.scientific_learning_loop is None
    if env.seeded is not seeded:
        raise AssertionError("Fixture identity changed")
    return env


def prepare_inputs_and_goal(env):
    for artifact, raw in (
        (
            "purchase-orders.csv",
            b"order_id,line_id,ordered_quantity,unit,due_at\nPO-1,1,10,kg,2026-08-01T00:00:00+00:00\nPO-2,1,7,kg,\n",
        ),
        (
            "goods-receipts.csv",
            b"receipt_id,order_id,line_id,received_quantity,unit\nGR-1,PO-1,1,4,kg\nGR-2,PO-1,1,1,kg\n",
        ),
    ):
        env.installation.upload(
            env.principal,
            ArtifactUpload(
                command_id="fixture-upload:" + artifact,
                resource_id="company-files",
                artifact_id=artifact,
                media_type="text/csv",
                data_base64=base64.b64encode(raw).decode(),
            ),
            raw,
        )
    declared = env.runtime.goal_declarations.create(
        env.principal,
        CreateGoalRequest(
            command_id="fixture-goal",
            owner_object_id=env.seeded.company.object_id,
            desired_state=TITLE,
        ),
    )
    env.goal = declared.goal
    gap = env.runtime.goal_gaps.refresh(env.principal, env.goal.goal_id, "fixture-gap")
    assert gap.status == "completed", gap
    env.next = env.runtime.goal_next.resolve(
        env.principal,
        env.goal.goal_id,
        GoalNextResolveRequest(
            command_id="fixture-next",
            expected_goal_version_id=env.goal.version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    assert env.next.status == "completed", (
        env.next,
        env.goal_model.calls[-1].protocol_issues,
        env.goal_model.calls[-1].repair_scope,
    )
    env.goal_model.allowed = False


def verification(frame):
    return [
        json.loads(r.data_json)
        for r in frame.results
        if r.tool.tool_id == "table.verify_reconciliation" and r.status == "completed"
    ]
