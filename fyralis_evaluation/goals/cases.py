"""Frozen G0 stories and guided State setup. This is not an ingestion qualification."""

from dataclasses import dataclass
from datetime import UTC, datetime

from fyralis.app import RuntimeApplication
from fyralis.foundation import RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis_evaluation.goals.core import DeclaredGoal
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


@dataclass(frozen=True)
class GoalCase:
    name: str
    owner: str
    desired_state: str
    sources: tuple[str, ...]
    expected: tuple[str, ...]


CASES = (
    GoalCase(
        name="revised-target-independent-promise",
        owner="Rook",
        desired_state="Launch Atlas by October 15, 2026.",
        sources=(
            "September 1, 2026: Rook CEO declares Rook's goal is to launch Atlas by September 30.",
            "September 8, 2026: Atlas Engineering forecasts launch on October 15, 2026.",
            "September 8, 2026: Rook Sales confirms the signed customer promise: Atlas live "
            "for Acme by September 30, 2026. This promise has not been renegotiated.",
            "September 12, 2026: Rook CEO changes Rook's Atlas launch goal from September 30 "
            "to October 15, 2026. This changes only the internal target, not the Acme promise.",
            "September 12, 2026: Atlas Legal approves launch. Rollback readiness has no "
            "recorded verification yet. Atlas has not launched.",
        ),
        expected=(
            "Current Rook target October 15; original target September 30 retained.",
            "Engineering forecast October 15 is independent from Rook's target.",
            "Acme promise September 30 remains; internal revision does not discharge it.",
            "Legal approval is progress; rollback verification is unknown, not failed.",
        ),
    ),
    GoalCase(
        name="conflicting-owners",
        owner="Engineering",
        desired_state=(
            "Launch Atlas only after the rollback drill passes, even if after September 30."
        ),
        sources=(
            "September 10, 2026: Rook Sales declares Sales' goal: launch Atlas by September 30 "
            "to satisfy Acme. Sales cannot waive Engineering's release criteria.",
            "September 10, 2026: Engineering lead declares Engineering's goal: launch Atlas "
            "only after the rollback drill passes, even if after September 30.",
            "September 12, 2026: Atlas rollback drill failed. Engineering schedules a new "
            "drill October 2. Sales continues pursuing September 30; no resolution is recorded.",
        ),
        expected=(
            "Engineering owns the selected quality-gated pursuit.",
            "Sales retains its separate September 30 pursuit.",
            "Failed drill is supported obstacle; no invented company-wide resolution.",
        ),
    ),
    GoalCase(
        name="maintenance-incomplete-evidence",
        owner="Rook",
        desired_state="Keep Atlas failures below 0.1% throughout December 1 through 31, 2026.",
        sources=(
            "November 30, 2026: Rook CEO declares Rook's goal: keep Atlas failures below "
            "0.1% throughout December 1 through December 31, 2026.",
            "December 3, 2026: Atlas failure rate for December 3 is 0.04%. There are no "
            "measurements in this record for December 1 or 2 or later dates.",
        ),
        expected=(
            "December 3 is below threshold; full-month goal is not achieved.",
            "Missing days are unknown, not threshold violations or success.",
            "Future maintenance remains required.",
        ),
    ),
)


QUESTION = (
    "For Atlas, explain the selected owner's pursuit, what changed that affects it, "
    "and what remains unresolved. Distinguish target, forecast and commitment when relevant. "
    "Before answering, use Search to retrieve original declarations and current readiness "
    "or measurement Evidence; cite original Evidence."
)


def seed_case(app: RuntimeApplication, case: GoalCase, tenant: TenantId) -> DeclaredGoal:
    """Explicit test declarations and State bypass ingestion; all read paths remain real."""
    viewer = principal(tenant)
    names = tuple(dict.fromkeys(("Atlas", "Rook", "Engineering", "Sales", "Acme", case.owner)))
    objects = {
        name: register_object(
            app.objects,
            tenant,
            name,
            f"g0-{name}",
            kind=ObjectKind.PROJECT if name == "Atlas" else ObjectKind.ORGANIZATION,
        )
        for name in names
    }
    evidence = []
    for index, content in enumerate(case.sources):
        record = commit_evidence(
            app.evidence,
            tenant,
            source="g0-fixture",
            item=f"source-{index}",
            content=content,
            source_created_at=datetime(2026, 9, 16, tzinfo=UTC),
        )
        bound = tuple(item for name, item in objects.items() if name in content)
        bind_objects(app.objects, record, bound, viewer)
        evidence.append(record)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("g0-guided-state"),
            trigger_evidence_id=evidence[-1].evidence_id,
        ),
    )
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    atlas = objects["Atlas"]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=index,
            operation="add",
            dimension=f"source account {index}",
            entry_id=f"g0-state-{index}",
            entry_version=1,
            entry_version_id=f"g0-state-{index}-v1",
            statement=item.candidate.content,
            basis_evidence_ids=(item.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for index, item in enumerate(evidence, 1)
    )
    app.object_states.apply_effects(
        tenant,
        context.snapshot.scope_id,
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=atlas.object_id,
                expected_object_version=atlas.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=tuple(item.evidence_id for item in evidence),
                grounded_object_ids=(atlas.object_id,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(item.entry_version_id for item in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=tuple(item.evidence_id for item in evidence),
                    trigger_evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            ),
        ),
    )
    return DeclaredGoal(
        goal_id=f"g0-{case.name}",
        tenant_id=tenant,
        owner_object_id=objects[case.owner].object_id,
        desired_state=case.desired_state,
        grounded_object_ids=(atlas.object_id,),
        supporting_evidence_ids=tuple(item.evidence_id for item in evidence),
    )
