"""Known references retain read continuity without becoming another question's input."""

from unittest.mock import patch

import pytest

from fyralis.foundation import RunId
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import LearningMaterialDelivery
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed, CapabilityRequestAssessment
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_inquiry_loop import observed
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.retrieval.conftest import register_object
from tests.semantic_loop.test_capability_frontier_selection import (
    _observed_batch,
    _publish_wide_capability,
)
from tests.support.semantic_loop_native_learning_effect import capability_review


def test_known_uncached_other_question_reference_does_not_hydrate_current_capability(
    operations_env, monkeypatch
):
    e = operations_env
    _observed_batch(
        e,
        "hydration-wide-paperwork",
        {
            f"unrelated-history-{index}": f"CementCo attributed filing serial{index}."
            for index in range(65)
        },
    )
    wide = _publish_wide_capability(e, monkeypatch)
    foreign_owner = register_object(e.app.objects, e.tenant, "Quartz Research", "quartz")
    observed(
        e.app,
        e.origin,
        foreign_owner,
        "Quartz Research sensor alignment is recorded separately.",
        "other-question-only",
    )
    loop = e.app.scientific_learning_loop
    handles = LearningHandles()
    known_context = []

    def known_author(discovery, select, prepare, **options):
        seeds = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="What alignment was reported for Quartz?",
                        why_useful="Keep the independent attributed observation available.",
                        focus_object_ids=(foreign_owner.object_id,),
                        source_entry_version_ids=("other-question-only:1",),
                    ),
                )
            )
        )
        question = prepare(seeds[0])
        context = question.current()
        assert "other-question-only:1" in {
            entry.entry_version_id for history in context.trajectories for entry in history.entries
        }
        known_context.append(context)
        handles.issue(context.model_dump(mode="json"))
        question.explain("Quartz's attributed report does not establish a reusable capability.")
        assert (
            question.submit(
                LearningHypothesisOutput(
                    decision="no_candidate",
                    reason="Preserve the reported local fact without inference.",
                    capability_review=capability_review(question.current()),
                )
            )["status"]
            == "accepted"
        )

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", known_author)
    known_run = RunId("known-other-question")
    known_snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, known_run)
    assert (
        loop.run_pass_with_tools(
            ScientificLearningFrontierRequest(
                tenant_id=e.tenant,
                principal=e.origin,
                learning_run_id=known_run,
                learning_scope="workflow_authoring:known-other-question",
                source_entry_version_ids=("other-question-only:1",),
            ),
            ScientificLearningSeedRequest(
                tenant_id=e.tenant,
                principal=e.origin,
                snapshot=known_snapshot,
                learning_scope="workflow_authoring:known-other-question",
            ),
        ).status
        == "completed"
    )

    foreign_id = handles.decode(
        handles.issue(
            {
                "entry_version_ids": ["other-question-only:1"],
            }
        )
    )["entry_version_ids"][0]
    assert foreign_id == "other-question-only:1"
    checks = []

    def current_author(discovery, select, prepare, **options):
        seeds = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Does the procedure establish dispatch capacity?",
                        why_useful="Keep procedure separate from unknown current capacity.",
                        focus_object_ids=(e.owner.object_id,),
                        source_entry_version_ids=tuple(
                            entry.entry_version_id for entry in discovery.frontier_entries
                        ),
                    ),
                )
            )
        )
        question = prepare(seeds[0])
        context = question.current()
        eligible = {
            entry.entry_version_id for history in context.trajectories for entry in history.entries
        }
        support = {
            ref.entry_version_id
            for view in context.capability_context
            for step in view.record.definition.steps
            for ref in step.support
        }
        assert foreign_id not in eligible | support
        legitimate = sorted(support - eligible)[0]
        original = context.model_dump(mode="json")
        connect = loop._connect

        def readonly_connect():
            connection = connect()
            connection.read_only = True
            return connection

        with (
            patch.object(loop, "_connect", side_effect=readonly_connect),
            patch.object(
                loop, "_read_selected_material", wraps=loop._read_selected_material
            ) as read,
        ):
            # This is an issued, currently authorized S reference, not an unknown codec ID.
            # The exact body was delivered to another question but is absent here.
            assert question.authorize_material((foreign_id,), hydrate_ids=(foreign_id,)) is None
            read.assert_not_called()
            empty = LearningMaterialDelivery()
            with pytest.raises(ValueError, match="Unissued entry version IDs"):
                empty.read(context, (foreign_id,), conversation_known=True)
            assert question.current().model_dump(mode="json") == original

            # Previously delivered complete bodies remain readable across questions;
            # ordinary reading still grants no selected-support eligibility.
            cached = LearningMaterialDelivery()
            cached.entries(known_context[0])
            assert question.authorize_material((foreign_id,)) is None
            material = cached.read(context, (foreign_id,), conversation_known=True)
            assert material.entries[0].entry_version_id == foreign_id
            assert foreign_id not in cached.entries(context)
            read.assert_not_called()

            acquired = question.authorize_material((legitimate,), hydrate_ids=(legitimate,))
            assert acquired and read.call_count == 1
            material = empty.read(
                context, (legitimate,), conversation_known=True, acquired_trajectories=acquired
            )
            assert material.entries[0].entry_version_id == legitimate
            assert legitimate not in empty.entries(context)
            assert question.current().model_dump(mode="json") == original
            checks.append((foreign_id, legitimate))

        entry = context.trajectories[0].entries[0]
        question.explain("The qualified procedure does not establish available dispatch capacity.")
        assert (
            question.submit(
                LearningHypothesisOutput(
                    decision="no_candidate",
                    reason="No new scientific claim follows from these reads.",
                    capability_review=capability_review(question.current()),
                    request_assessment=CapabilityRequestAssessment(
                        capability=wide,
                        status="unknown",
                        summary="Available capacity remains unknown.",
                        observations=(
                            LearningObservation(
                                entry_version_id=entry.entry_version_id,
                                quote=entry.statement,
                            ),
                        ),
                    ),
                )
            )["status"]
            == "accepted"
        )

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", current_author)
    current_run = RunId("current-capability-hydration")
    snapshot = e.app.retrieval.freeze_snapshot(e.tenant, e.origin, current_run)
    result = loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=e.tenant,
            principal=e.origin,
            learning_run_id=current_run,
            learning_scope="current-capability-hydration",
            capability_snapshot=snapshot,
            capability_need=CapabilityNeed(
                capability=wide,
                requested_outcome="Confirm dispatch capacity",
                materiality="Procedure does not establish current available capacity.",
            ),
        ),
        ScientificLearningSeedRequest(
            tenant_id=e.tenant,
            principal=e.origin,
            snapshot=snapshot,
            learning_scope="current-capability-hydration",
        ),
    )
    assert result.status == "completed" and len(checks) == 1
