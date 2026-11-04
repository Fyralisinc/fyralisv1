"""Scoped regressions: native source fencing and complete capability dependency closure.

Store fixtures retain immutable receipts with an explicit controlled basis authorizer;
these qualify currentness/execution mechanics, not a fresh Learning/model judgment.
"""

import json

import pytest

from fyralis.app.capability_execution import (
    CapabilityExecutionBinding,
    CapabilityExecutionService,
    StepTool,
)
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import PostgresCapabilityStore
from fyralis.semantic_loop.capabilities import CapabilityChange, CapabilityReference
from tests.capabilities.test_core import OWNER, apply, assessment, create, definition
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.tools.test_dispatch import REF, P, request


def chain():
    return apply(
        (
            create("leaf"),
            create("branch", CapabilityReference(capability_id="new:leaf", version=1)),
            create("root", CapabilityReference(capability_id="new:branch", version=1)),
        ),
        publication_id="closure-initial",
    )


@pytest.mark.parametrize("fault", ["wrong_version", "retired", "missing"])
def test_new_composition_requires_exact_active_transitive_closure_then_corrects(fault):
    leaf, branch, _ = chain()
    issued = {record.capability_id: record for record in (leaf, branch)}
    if fault == "wrong_version":
        issued[leaf.capability_id] = leaf.model_copy(update={"version": 2})
    elif fault == "retired":
        issued[leaf.capability_id] = leaf.model_copy(update={"status": "retired"})
    else:
        del issued[leaf.capability_id]
    change = create("new-root", CapabilityReference(capability_id=branch.capability_id, version=1))
    with pytest.raises(ValueError, match=r"component|closure"):
        apply((change,), current=issued, issued=issued, publication_id="closure-bad:" + fault)
    corrected = {record.capability_id: record for record in (leaf, branch)}
    (root,) = apply(
        (change,), current=corrected, issued=corrected, publication_id="closure-correct:" + fault
    )
    assert root.definition.steps[0].component.capability_id == branch.capability_id


def test_preexisting_component_subgraph_cycle_is_not_silently_accepted():
    leaf, branch, _ = chain()
    cyclic_leaf = leaf.model_copy(
        update={
            "definition": definition(
                CapabilityReference(capability_id=branch.capability_id, version=branch.version)
            )
        }
    )
    issued = {leaf.capability_id: cyclic_leaf, branch.capability_id: branch}
    with pytest.raises(ValueError, match="cycle"):
        apply(
            (
                create(
                    "new-root", CapabilityReference(capability_id=branch.capability_id, version=1)
                ),
            ),
            current=issued,
            issued=issued,
            publication_id="closure-child-cycle",
        )


def save_fixture_receipt(connect, store, records, publication_id):
    """Native store read fixture; publication admission is covered by pure core above."""
    payload = [record.model_dump(mode="json") for record in records]
    digest = store._basis_digest({}, {}, payload, {})
    with connect() as conn:
        conn.execute(
            "INSERT INTO semantic_runs.capability_publications "
            "(tenant_id,scope_digest,publication_id,command_digest,basis_digest,basis_cutoff,"
            "request,context,records,conversation_prefix) VALUES "
            "(%s,%s,%s,%s,%s,0,'{}'::jsonb,'{}'::jsonb,%s::jsonb,'{}'::jsonb)",
            (*store._scope(P), publication_id, publication_id, digest, json.dumps(payload)),
        )
        for record in records:
            conn.execute(
                "INSERT INTO semantic_runs.capability_versions "
                "(tenant_id,scope_digest,capability_id,version,publication_id,record) "
                "VALUES (%s,%s,%s,%s,%s,%s::jsonb)",
                (
                    *store._scope(P),
                    record.capability_id,
                    record.version,
                    publication_id,
                    record.model_dump_json(),
                ),
            )


@pytest.mark.parametrize("change_kind", ["revise", "retire"])
def test_grandchild_change_blocks_root_binding_then_corrected_rebind_executes(
    connection_factory, change_kind
):
    leaf, branch, root = chain()
    store = PostgresCapabilityStore(connection_factory, lambda *args: None)
    save_fixture_receipt(connection_factory, store, (leaf, branch, root), "closure-native-initial")
    work, state, _ = service(connection_factory, [])
    bindings = CapabilityExecutionService(
        connection_factory,
        capabilities=store,
        work=work,
        tools=work.runner.dispatcher,
        authorize=lambda p, binding: p == P,
        read_demonstration=lambda p, evidence_id: None,
    )
    original_binding = CapabilityExecutionBinding(
        capability=CapabilityReference(capability_id=root.capability_id, version=1),
        version=1,
        step_tools=(StepTool(step_key="deploy", tool=REF),),
        demonstrations=(EvidenceId("controlled-demonstration"),),
    )
    bindings.publish(P, original_binding)
    assert not store.current(P, root.capability_id).needs_review
    records = {record.capability_id: record for record in (leaf, branch, root)}
    (changed_leaf,) = apply(
        (
            CapabilityChange(
                key="leaf-change",
                operation=change_kind,
                capability_id=leaf.capability_id,
                expected_version=leaf.version,
                provider_object_id=OWNER,
                assessment=assessment(),
                definition=leaf.definition.model_copy(
                    update={"conditions": ("Verify new test requirement",)}
                )
                if change_kind == "revise"
                else None,
            ),
        ),
        current=records,
        issued=records,
        publication_id="closure-leaf-change",
    )
    save_fixture_receipt(connection_factory, store, (changed_leaf,), "closure-native-leaf-change")
    invalid = store.current(P, root.capability_id)
    assert invalid.needs_review and "component_needs_review:deploy" in invalid.review_reasons
    with pytest.raises(PermissionError, match="Reassess"):
        bindings.read(P, original_binding.capability, 1)
    records[leaf.capability_id] = changed_leaf
    if change_kind == "retire":
        (usable_leaf,) = apply(
            (create("replacement-leaf"),),
            current=records,
            issued=records,
            publication_id="closure-replacement",
        )
        records[usable_leaf.capability_id] = usable_leaf
        save_fixture_receipt(
            connection_factory, store, (usable_leaf,), "closure-native-replacement"
        )
    else:
        usable_leaf = changed_leaf
    (new_branch,) = apply(
        (
            CapabilityChange(
                key="repair-branch",
                operation="revise",
                capability_id=branch.capability_id,
                expected_version=branch.version,
                provider_object_id=OWNER,
                definition=definition(
                    CapabilityReference(
                        capability_id=usable_leaf.capability_id, version=usable_leaf.version
                    )
                ),
                assessment=assessment(),
            ),
        ),
        current=records,
        issued=records,
        publication_id="closure-repair-branch",
    )
    records[branch.capability_id] = new_branch
    (new_root,) = apply(
        (
            CapabilityChange(
                key="repair-root",
                operation="revise",
                capability_id=root.capability_id,
                expected_version=root.version,
                provider_object_id=OWNER,
                definition=definition(
                    CapabilityReference(
                        capability_id=new_branch.capability_id, version=new_branch.version
                    )
                ),
                assessment=assessment(),
            ),
        ),
        current=records,
        issued=records,
        publication_id="closure-repair-root",
    )
    save_fixture_receipt(connection_factory, store, (new_branch, new_root), "closure-native-repair")
    assert not store.current(P, root.capability_id).needs_review
    corrected_binding = original_binding.model_copy(
        update={
            "capability": CapabilityReference(
                capability_id=new_root.capability_id, version=new_root.version
            )
        }
    )
    bindings.publish(P, corrected_binding)
    assert bindings.read(P, corrected_binding.capability, 1) == corrected_binding
    # Native work executes the corrected binding through the actual shared dispatcher.
    from fyralis.execution import WorkDecision
    from tests.execution.test_runner import Script

    work.runner.model = Script(
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ]
    )
    work.authorize_input = bindings.authorize_input
    work.inputs = bindings.work_inputs
    req = frame(
        command_id="closure-corrected-execution:" + change_kind,
        capability_id=new_root.capability_id,
        capability_version=new_root.version,
        execution_binding_version=1,
    ).request
    bindings.submit(P, corrected_binding.capability, 1, req)
    work.tick(P, req.command_id)
    assert work.tick(P, req.command_id).status == "completed"
    assert len(state["calls"]) == 1
    # Original definition and exact old records remain authorized historical evidence.
    assert store.get(P, original_binding.capability, review=False).record == root


def test_episode_only_grandchild_progress_preserves_compatible_parent_currentness(
    connection_factory,
):
    leaf, branch, root = chain()
    store = PostgresCapabilityStore(connection_factory, lambda *args: None)
    save_fixture_receipt(connection_factory, store, (leaf, branch, root), "closure-episode-initial")
    advanced = leaf.model_copy(update={"version": 2})
    save_fixture_receipt(connection_factory, store, (advanced,), "closure-episode-progress")
    assert not store.current(P, root.capability_id).needs_review


def test_recursive_currentness_releases_connections_before_child_reads(connection_factory):
    from psycopg_pool import ConnectionPool

    leaf, branch, root = chain()
    store = PostgresCapabilityStore(connection_factory, lambda *args: None)
    save_fixture_receipt(connection_factory, store, (leaf, branch, root), "closure-single-pool")
    with connection_factory() as connection:
        dsn = connection.info.dsn
    with ConnectionPool(dsn, min_size=1, max_size=1, timeout=1) as pool:
        pooled = PostgresCapabilityStore(pool.connection, lambda *args: None)
        assert not pooled.current(P, root.capability_id).needs_review


@pytest.mark.parametrize(
    "desired,readiness,acceptance,expected",
    [
        ("review_ready", "unsatisfied", "satisfied", "needs_work"),
        ("review_ready", "unknown", "satisfied", "unknown"),
        ("review_accepted", "satisfied", "unsatisfied", "needs_work"),
        ("review_accepted", "satisfied", "unknown", "unknown"),
    ],
)
def test_matching_revision_cannot_override_failed_or_unknown_source_verification(
    desired, readiness, acceptance, expected
):
    from datetime import timedelta

    from fyralis.execution.outcomes import MaintainedOutcome, ReviewObservation, assess_outcome
    from tests.tools.test_dispatch import NOW

    mandate = MaintainedOutcome(
        release="audit",
        finding_ids=("F-77",),
        desired=desired,
        fresh_for_seconds=60,
        ends_at=NOW + timedelta(hours=1),
        max_repairs=2,
    )
    previous = ReviewObservation(
        finding_id="F-77",
        cursor=1,
        observed_at=NOW,
        complete=True,
        repository="alpen/bridge",
        fix_revision="R3",
        executed_revision="R3",
        test_artifact_id="ci:R3",
        accepted_revision="R3",
        acceptance_source_id="review:R3",
        readiness_status="satisfied",
        acceptance_status="satisfied",
    )
    incoming = previous.model_copy(
        update={"cursor": 2, "readiness_status": readiness, "acceptance_status": acceptance}
    )
    result = assess_outcome(mandate, (previous,), (incoming,), NOW)
    assert result.condition == expected and result.repair_findings == ("F-77",)


def test_source_advance_during_completion_requires_native_refresh_replan_and_new_evidence(
    connection_factory,
):
    from datetime import timedelta

    from fyralis.app.review_observer import ReviewEvidenceObserver, ReviewSource
    from fyralis.evidence import EvidenceLedger, RevisionCapability
    from fyralis.execution import MaintainedOutcome, ReviewObservation, WorkDecision
    from fyralis.foundation import FrozenClock, SourceInstanceId
    from tests.execution.test_planning import plan
    from tests.execution.test_runner import Script
    from tests.retrieval.conftest import commit_evidence
    from tests.tools.test_dispatch import NOW

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    work, state, _ = service(connection_factory, [])
    observer = ReviewEvidenceObserver(ledger, work)
    work.authorize_input = observer.authorize_input
    work.input_is_current = observer.input_is_current
    req = frame(
        command_id="source-final-completion",
        planning_required=True,
        checks=tuple(
            check.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
            for check in frame().request.checks
        ),
        maintenance=MaintainedOutcome(
            release="audit",
            finding_ids=("F-1",),
            desired="review_ready",
            fresh_for_seconds=60,
            ends_at=NOW + timedelta(hours=1),
            max_repairs=4,
        ),
    ).request
    work.submit(P, req)

    def publish(revision, order):
        return commit_evidence(
            ledger,
            P.tenant_id,
            source="completion-source",
            item="F-1",
            revision=revision,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps(
                {
                    "finding_id": "F-1",
                    "repository": "alpen/bridge",
                    "fix_revision": revision,
                    "executed_revision": revision,
                    "test_artifact_id": "ci:" + revision,
                    "readiness_status": "satisfied",
                }
            ),
        )

    source = ReviewSource(
        "F-1",
        SourceInstanceId("completion-source"),
        "F-1",
        lambda ev: ReviewObservation(
            cursor=1, observed_at=ev.recorded_at, complete=True, **json.loads(ev.candidate.content)
        ),
    )
    old = publish("R3", 1)
    observer.poll(P, req.command_id, (source,))
    scripted = Script(
        [
            WorkDecision(kind="plan", plan=plan()),
            WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="old-proof"),
            ),
            WorkDecision(kind="complete", evidence_commands=("old-proof",)),
            WorkDecision(kind="plan", plan=plan(version=2)),
            WorkDecision(
                kind="invoke",
                step_key="inspect",
                invocation=request('{"resource_id":"F-1","count":2}', command="new-proof"),
            ),
            WorkDecision(kind="complete", evidence_commands=("new-proof",)),
        ]
    )

    class ChangingModel:
        contacts = 0

        def next(self, context):
            self.contacts += 1
            if self.contacts == 3:
                publish("R4", 2)
            return scripted.next(context)

    work.runner.model = ChangingModel()
    work.tick(P, req.command_id)
    work.tick(P, req.command_id)
    blocked = work.tick(P, req.command_id)
    assert blocked.status == "running" and not blocked.completion_commands
    assert blocked.plan_needs_revision and blocked.model_calls == 3
    refreshed = observer.poll(P, req.command_id, (source,))
    assert refreshed.invalidated_commands
    assert any(
        item.reference == old.evidence_id and item.key.startswith("history:")
        for item in refreshed.inputs
    )
    for _ in range(3):
        done = work.tick(P, req.command_id)
    assert done.status == "waiting" and done.model_calls == 6 and done.tool_calls == 2
    assert len(state["calls"]) == 2 and len(done.plan_history) == 2
    assert done.request == req
