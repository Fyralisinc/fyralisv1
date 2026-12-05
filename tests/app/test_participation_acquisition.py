"""Reviewer acquisition retains source authority through canonical publication and replay."""

import copy
from datetime import UTC, datetime

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.goal_participation_review import context
from fyralis.retrieval import RetrievalHandleError, RetrievalStaleSnapshot
from fyralis.semantic_loop import (
    GoalOperation,
    InlineSearchQuestions,
    ObjectLocalStateFormationContext,
    RunCapability,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    reconciliation_request,
)
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run

SOURCE = "Project Lantern's launch plan still needs review; no approval is reported."


@pytest.mark.parametrize(
    "revoke,new_context,interrupted",
    [
        (None, None, False),
        ("before_publication", None, False),
        ("replay", None, False),
        (None, "goal", False),
        (None, "state", False),
        (None, "goal", True),
        (None, "state", True),
    ],
)
def test_acquired_uncited_original_is_checked_at_publication_and_reauthorized(
    connection_factory, tenant, revoke, new_context, interrupted
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.OBJECT_STATE, RunCapability.GOAL, RunCapability.SEARCH}
        ),
    )
    project = register_object(
        app.objects, tenant, "Project Lantern", "project", kind=ObjectKind.PROJECT
    )
    original = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, original, (project,), viewer)
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement(str(viewer.principal_id)),
        document_key="pursuit-scope",
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                native_block_id="scope",
                text="The launch plan concerns release review, not miner fees. "
                "Project Specter is a separate pursuit with a blocked release.",
            ),
        ),
    )
    occurrence = occurrence.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    ledger.append_document_revision(normalize_document(occurrence), "scope-document")
    document = (
        ledger.document_manifest(
            tenant, occurrence.source_instance_id, occurrence.document_key, viewer
        )
        .sections[0]
        .evidence_id
    )
    seeded = _start_run(app.retrieval, app.journal, tenant, viewer, original, "seed-pursuit")
    app.goals.apply(
        tenant,
        RunId("seed-pursuit"),
        viewer,
        (
            GoalOperation(
                goal_id="launch-plan",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=project.object_id,
                desired_state="Deliver the reviewed launch plan.",
                standing="inferred",
                grounded_object_ids=(project.object_id,),
                operation_evidence_ids=(ids[0], document),
                supporting_evidence_ids=(ids[0], document),
                reason="Scoped synthetic pursuit.",
                access_scope_digest=seeded.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    if new_context:
        other = register_object(
            app.objects, tenant, "Project Specter", "separate-project", kind=ObjectKind.PROJECT
        )
        original_document = app.evidence.get(tenant, document, viewer)
        bind_objects(app.objects, original_document, (other,), viewer)
        other_run = RunId("seed-separate-pursuit")
        other_context = _start_run(
            app.retrieval, app.journal, tenant, viewer, original_document, str(other_run)
        )
        if new_context == "goal":
            app.goals.apply(
                tenant,
                other_run,
                viewer,
                (
                    GoalOperation(
                        goal_id="separate-pursuit",
                        operation="add",
                        ordinal=1,
                        expected_version=0,
                        owner_object_id=other.object_id,
                        desired_state="Deliver the separate Project Specter release.",
                        standing="inferred",
                        grounded_object_ids=(other.object_id,),
                        contextual_object_ids=(project.object_id,),
                        operation_evidence_ids=(document,),
                        supporting_evidence_ids=(document,),
                        reason="Separate pursuit sharing the Lantern review participant.",
                        access_scope_digest=other_context.snapshot.access_scope_digest,
                    ),
                ),
                expected_publication_sequence=1,
            )
        else:
            target = app.object_states.load(
                tenant, viewer, other_context.snapshot, (other.object_id,)
            ).targets[0]
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="add",
                entry_id="separate-status",
                entry_version=1,
                entry_version_id="separate-status-v1",
                dimension="What is Project Specter's release status?",
                statement="Project Specter's release remains blocked.",
                basis_evidence_ids=(document,),
                grounded_object_ids=(other.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            effect = make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=other.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(document,),
                grounded_object_ids=(other.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=other_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="a" * 64,
                    model_evidence_ids=(document,),
                    trigger_evidence_ids=(document,),
                ),
            )
            app.object_states.apply_effects(tenant, other_run, viewer, (effect,))

    class Model(CodexCliProvider):
        # This test injects semantic decisions at the app callback; default native SDK
        # transport is separately exercised by the source-scope/participation provider gates.
        supports_atomic_joint_staging = False
        supports_core_goal_participation_acquisition = True

        def __init__(self, forbidden=False):
            super().__init__(CodexCliConfig())
            self.forbidden, self.authors, self.reviews = forbidden, 0, 0
            self.corrections = 0

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            assert not self.forbidden
            self.authors += 1
            issued = reconciliation_request(request, identity_pending=True)
            assert context(issued)["current_goals"][0]["basis_evidence"]
            assert len(issued.goals) == 1
            visible_beliefs = {b.belief.token for o in issued.objects for b in o.beliefs}
            # Bounded bootstrap may surface the unrelated entry before the original.
            # Neither an incidental State row nor its basis can enter the authored patch.
            assert visible_beliefs <= ({"separate-status"} if new_context == "state" else set())
            assert not any(
                "The launch plan concerns release review" in e.content for e in issued.evidence
            )
            return {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [
                        {
                            "object": issued.goals[0].owner.token,
                            "beliefs": [
                                {
                                    "belief": None,
                                    "decision": "current",
                                    "stable_question": "What is approved?",
                                    "current_answer": SOURCE,
                                    "retains_existing_meaning": False,
                                    "admission_path": "direct_durable",
                                    "consequence": "Preserves the approval uncertainty.",
                                    "basis_evidence_handles": [
                                        issued.trigger_evidence_handles[0].token
                                    ],
                                    "contextual_objects": [],
                                }
                            ],
                            "remove": [],
                        }
                    ],
                    "goal_updates": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }

        def review_core_goal_participation(self, *args, **kwargs):
            self.reviews += 1
            raise AssertionError("Independent Goal reviewer must not run")

        def review_atomic_joint_proposal(self, request, proposal, feedback, **kwargs):
            assert new_context and not self.forbidden
            self.corrections += 1
            assert feedback["code"] == "new_context_requires_review"
            assert bool(feedback["new_goals"]) == (new_context == "goal")
            assert bool(feedback["new_state"]) == (new_context == "state")
            # Explicit source-aware review confirms that separate existing work is
            # unaffected. Its canonical rows must remain unchanged, not copied/dropped.
            return copy.deepcopy(proposal)

    def revoke_document():
        ledger.append_document_entitlement(
            tenant,
            occurrence.source_instance_id,
            occurrence.document_key,
            _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
            "revoke-scope-document",
        )

    class Runner(SharedIdentityBatchRunner):
        prechecks = 0

        def _check_atomic_native(self, *args, **kwargs):
            self.prechecks += 1
            return super()._check_atomic_native(*args, **kwargs)

        def _admit_atomic_native(self, session, proposal, **kwargs):
            if kwargs.get("batch") is not None and not session.searches:
                current = reconciliation_request(session.turn(), identity_pending=True)
                pursuit = next(
                    g
                    for g in current.goals
                    if g.desired_state == "Deliver the reviewed launch plan."
                )
                basis = next(
                    h.token
                    for h in pursuit.basis_evidence
                    if h not in current.trigger_evidence_handles
                )
                session.search(InlineSearchQuestions(questions=("evidence:" + basis,)))
                if revoke == "before_publication":
                    revoke_document()
                if interrupted:
                    raise RuntimeError("interrupt after source acquisition")
            return super()._admit_atomic_native(session, proposal, **kwargs)

    model = Model()
    runner = Runner(app, model, CONFIG)
    if interrupted:
        with pytest.raises(RuntimeError, match="interrupt after source acquisition"):
            runner.run(viewer, ids)
        runner = Runner(app, model, CONFIG)
    if revoke == "before_publication":
        with pytest.raises((RetrievalStaleSnapshot, RetrievalHandleError)):
            runner.run(viewer, ids)
        with connection_factory() as c:
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_effects"
            ).fetchone() == (0,)
        assert (model.authors, model.reviews) == (1, 0)
        return
    result = runner.run(viewer, ids)
    assert result.acknowledged and runner.prechecks == 0
    saved = runner.sessions.load(tenant, result.batch.batch_id)
    assert saved["recovery"]["state_draft"].get("core_participation_review") is None
    assert len(saved["searches"]) == 1
    assert model.authors == 1
    assert model.corrections == int(new_context == "goal")
    assert model.reviews == 0
    cold = SharedIdentityBatchRunner(app, Model(forbidden=True), CONFIG)
    assert cold.run(viewer, ids).replayed
    if revoke == "replay":
        revoke_document()
        with pytest.raises((RetrievalStaleSnapshot, RetrievalHandleError)):
            cold.run(viewer, ids)
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (
            1 + int(new_context == "goal"),
        )
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1 + int(new_context == "state"),)
