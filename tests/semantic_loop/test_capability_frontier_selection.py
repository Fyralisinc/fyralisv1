"""Targeted reviews freeze selected context, not a provider's complete State."""

import json

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
    CapabilitySupport,
)
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_inquiry_loop import observed
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.retrieval.conftest import bind_objects, commit_evidence


def _observed_batch(e, key, statements):
    """One attributed source/State effect; no repeated evidence or preparation calls."""
    evidence = commit_evidence(
        e.app.evidence,
        e.tenant,
        source="plant-paper",
        item=key,
        content="\n".join(statements.values()),
        attributes=(("native_signal_type", "local_session.transcript.content"),),
    )
    bind_objects(e.app.objects, evidence, (e.owner,), e.origin)
    context = e.app.retrieval.bootstrap(
        e.tenant,
        e.origin,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(key),
            trigger_evidence_id=evidence.evidence_id,
            object_ids=(e.owner.object_id,),
        ),
    )
    e.app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=e.tenant,
            semantic_run_id=RunId(key),
            principal=e.origin,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=context,
        )
    )
    head = (
        e.app.object_states.load(e.tenant, e.origin, context.snapshot, (e.owner.object_id,))
        .targets[0]
        .current
    )
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=index,
            operation="add",
            dimension=identifier,
            entry_id=identifier,
            entry_version=1,
            entry_version_id=identifier + ":1",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(e.owner.object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for index, (identifier, statement) in enumerate(statements.items(), 1)
    )
    e.app.object_states.apply_effects(
        e.tenant,
        RunId(key),
        e.origin,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=e.owner.object_id,
                expected_object_version=e.owner.object_version,
                expected_state_version=head.state_version if head else 0,
                expected_prior_effect_digest=head.effect_digest if head else None,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(e.owner.object_id,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(
                    sorted(
                        (
                            *(head.active_entry_version_ids if head else ()),
                            *(mutation.entry_version_id for mutation in mutations),
                        )
                    )
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            ),
        ),
    )
    return evidence


def _publish_wide_capability(e, monkeypatch):
    """Create a legal65support record through native history/read/publication boundaries."""
    published = []

    def author(discovery, select, prepare, **kwargs):
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="What plant paperwork supports the dispatch procedure?",
                        why_useful="Preserve a legal capability with more than64exact sources.",
                        focus_object_ids=(e.owner.object_id,),
                        source_entry_version_ids=tuple(
                            entry.entry_version_id for entry in discovery.frontier_entries
                        ),
                    ),
                )
            )
        )
        question = prepare(ids[0])
        first = next(
            entry.entry_version_id
            for trajectory in question.current().trajectories
            for entry in trajectory.entries
            if entry.object_id == e.owner.object_id
        )
        after = 0
        while True:
            page = question.read_history(first, after)
            if page["next_after_sequence"] is None:
                break
            after = page["next_after_sequence"]
        # This exact old support is issued by the existing capability, even when
        # its Person body was not among this new question's selected histories.
        question.bind_material(("role:1",))
        support_ids = ("stock:1", "role:1", *(f"unrelated-history-{i}:1" for i in range(63)))
        refs = tuple(CapabilitySupport(entry_version_id=identifier) for identifier in support_ids)
        question.explain("The attributed paperwork describes steps, not verified capacity.")
        result = question.publish_capabilities(
            CapabilityPublication(
                command_id="legal-wide-definition",
                changes=(
                    CapabilityChange(
                        key="wide-dispatch",
                        operation="create",
                        provider_object_id=e.owner.object_id,
                        definition=CapabilityDefinition(
                            name="Dispatch cement through documented plant steps",
                            outcome="Reported dispatch procedure",
                            unknowns=(
                                "Physical performance and current availability are unverified",
                            ),
                            steps=tuple(
                                CapabilityStep(
                                    key=f"step-{index}",
                                    action="Perform the documented dispatch step",
                                    role="Plant operator",
                                    support=refs[index * 16 : (index + 1) * 16],
                                )
                                for index in range(5)
                            ),
                        ),
                        assessment=CapabilityGrounding(
                            basis="documented_program",
                            scope="Attributed procedure paperwork",
                            observations=refs[:64],
                            limits=("Physical performance remains unverified",),
                        ),
                    ),
                ),
            ).model_dump(mode="json")
        )
        published.extend(result["capabilities"])
        question.explain("The complete65source capability is published with qualifications.")
        assert (
            question.submit(
                LearningHypothesisOutput(
                    decision="no_candidate",
                    reason="No scientific generalization beyond the procedure.",
                )
            )["status"]
            == "accepted"
        )

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", author)
    run = RunId("publish-legal-wide-capability")
    snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, run)
    result = e.app.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=e.tenant, principal=e.origin, learning_run_id=run, learning_scope="company"
        ),
        ScientificLearningSeedRequest(
            tenant_id=e.tenant, principal=e.origin, snapshot=snapshot, learning_scope="company"
        ),
    )
    assert result.status == "completed" and len(published) == 1
    return CapabilityReference.model_validate(
        {key: published[0]["record"][key] for key in ("capability_id", "version")}
    )


def test_targeted_frontier_selects_relevant_state_and_keeps_exact_answer(
    operations_env, monkeypatch
):
    e = operations_env
    # The old provider-wide union raises as soon as this ordinary current State grows past64.
    _observed_batch(
        e,
        "provider-history",
        {
            f"unrelated-history-{index}": (
                f"CementCo historical boilerplate filing serial{index}; no dispatch commitment."
            )
            for index in range(65)
        },
    )
    observed(
        e.app,
        e.origin,
        e.owner,
        "CementCo dispatch grade43 destination gate A: loading capacity is zero tomorrow.",
        "dispatch-conflict",
    )
    answer, _ = observed(
        e.app,
        e.origin,
        e.owner,
        "CementCo ZXQ-episode-marker: signed exact report.",
        "exact-answer",
    )
    run = RunId("selective-capability-review")
    snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, run)
    request = ScientificLearningFrontierRequest(
        tenant_id=e.tenant,
        principal=e.origin,
        learning_run_id=run,
        learning_scope="targeted-selective-proof",
        capability_need=CapabilityNeed(
            capability=e.terms.capability,
            requested_outcome="Dispatch grade43 cement to destination gate A tomorrow",
            materiality="Loading capacity determines whether the dispatch can be promised.",
            answer_evidence_id=answer.evidence_id,
        ),
        capability_snapshot=snapshot,
    )
    loop = e.app.scientific_learning_loop
    batch, replayed = loop._claim_capability_frontier(request)
    assert not replayed
    discovery = LearningDiscoveryRequest.model_validate_json(json.dumps(batch["model_request"]))
    selected = {entry.entry_version_id for entry in discovery.frontier_entries}
    assert {"stock:1", "dispatch-conflict:1", "exact-answer:1"} <= selected
    assert "role:1" in {
        ref.entry_version_id
        for ref in discovery.requested_capability.record.assessment.observations
    }
    assert len(selected) <= 64
    assert len(selected & {f"unrelated-history-{index}:1" for index in range(65)}) < 65

    # Membership is a durable frozen selection. A cold coordinator must not reacquire it.
    def forbidden(*args, **kwargs):
        raise AssertionError("A replay must not rerun selective State acquisition")

    fresh = e.compose()
    monkeypatch.setattr(fresh.scientific_learning_loop._object_states, "search", forbidden)
    replay, replayed = fresh.scientific_learning_loop._claim_capability_frontier(request)
    assert replayed and replay["model_request"] == batch["model_request"]
    # Exact cap support retains its independent fresh authorization on replay.
    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE evidence_id=%s",
            (str(e.private.evidence_id),),
        )
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        fresh.scientific_learning_loop._claim_capability_frontier(request)
    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(e.private.evidence_id),),
        )
    restored, replayed = fresh.scientific_learning_loop._claim_capability_frontier(request)
    assert replayed and restored["model_request"] == batch["model_request"]

    wide = _publish_wide_capability(e, monkeypatch)
    wide_run = RunId("review-legal-wide-capability")
    wide_request = request.model_copy(
        update={
            "learning_run_id": wide_run,
            "learning_scope": "wide-selective-proof",
            "capability_snapshot": e.app.retrieval.freeze_snapshot(e.tenant, e.origin, wide_run),
            "capability_need": request.capability_need.model_copy(
                update={
                    "capability": wide,
                    "answer_evidence_id": None,
                }
            ),
        }
    )
    wide_batch, replayed = loop._claim_capability_frontier(wide_request)
    assert not replayed
    wide_discovery = LearningDiscoveryRequest.model_validate_json(
        json.dumps(wide_batch["model_request"])
    )
    record = wide_discovery.requested_capability.record
    support_ids = {ref.entry_version_id for step in record.definition.steps for ref in step.support}
    assert len(support_ids) == 65
    assert 0 < len(wide_discovery.frontier_entries) <= 64
    assert support_ids - {entry.entry_version_id for entry in wide_discovery.frontier_entries}
    cold_batch, replayed = fresh.scientific_learning_loop._claim_capability_frontier(wide_request)
    assert replayed and cold_batch["model_request"] == wide_batch["model_request"]

    # Empty selective Search still obtains a single relevant exact support anchor.
    empty = e.app.object_states.search(
        e.tenant, e.origin, wide_request.capability_snapshot, "no-match"
    ).model_copy(update={"targets": (), "discovered_entries": ()})
    monkeypatch.setattr(loop._object_states, "search", lambda *args, **kwargs: empty)
    anchor_request = wide_request.model_copy(
        update={"learning_run_id": RunId("wide-anchor-only"), "learning_scope": "wide-anchor-proof"}
    )
    anchor_batch, _ = loop._claim_capability_frontier(anchor_request)
    anchor = LearningDiscoveryRequest.model_validate_json(json.dumps(anchor_batch["model_request"]))
    assert len(anchor.frontier_entries) == 1
    assert anchor.frontier_entries[0].entry_version_id in support_ids


def test_targeted_answer_state_is_priority_selected_without_requiring_every_body(operations_env):
    e = operations_env
    statements = {
        f"answer-fact-{index}": f"CementCo signed filing serial{index}." for index in range(64)
    }
    statements["decisive-answer"] = (
        "CementCo dispatch grade43 cement tomorrow: loading capacity is blocked."
    )
    answer = _observed_batch(e, "many-fact-answer", statements)
    run = RunId("review-many-fact-answer")
    snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, run)
    request = ScientificLearningFrontierRequest(
        tenant_id=e.tenant,
        principal=e.origin,
        learning_run_id=run,
        learning_scope="answer-selective-proof",
        capability_snapshot=snapshot,
        capability_need=CapabilityNeed(
            capability=e.terms.capability,
            requested_outcome="Dispatch grade43 cement tomorrow",
            materiality="Loading capacity decides the request.",
            answer_evidence_id=answer.evidence_id,
        ),
    )
    batch, replayed = e.app.scientific_learning_loop._claim_capability_frontier(request)
    assert not replayed
    discovery = LearningDiscoveryRequest.model_validate_json(json.dumps(batch["model_request"]))
    assert len(discovery.frontier_entries) == 64
    assert "decisive-answer:1" in {entry.entry_version_id for entry in discovery.frontier_entries}
    assert discovery.capability_need.answer_evidence_id == answer.evidence_id
    with e.connection_factory() as connection:
        locator = connection.execute(
            "SELECT source_locator FROM evidence.items WHERE evidence_id=%s",
            (str(answer.evidence_id),),
        ).fetchone()[0]
    page = e.app.retrieval.read_source_page(e.tenant, e.origin, snapshot, locator, offset=0)
    complete_source = "\n".join(item.content for item in page.context.evidence)
    assert all(statement in complete_source for statement in statements.values())
    assert page.next_offset is None
    replay, replayed = e.compose().scientific_learning_loop._claim_capability_frontier(request)
    assert replayed and replay["model_request"] == batch["model_request"]
