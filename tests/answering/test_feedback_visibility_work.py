"""Complete feedback access is ID-only, batched and fresh at the native boundary."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.answering import QuestionAnsweringService, QuestionNotAnswered, QuestionRequest
from fyralis.answering.types import GoalFeedbackInput
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId
from fyralis.retrieval import CanonicalExposure
from fyralis.semantic_loop import (
    PostgresCapabilityStore,
    QuestionInputClosure,
    SemanticHostDefect,
    SemanticInputDenied,
    SemanticRunConflict,
)
from tests.providers.test_native_goal_hardening import saved_next


class VisibilityReader:
    def __init__(self, visible):
        self.visible = frozenset(visible)
        self.calls = []

    def visible_ids(self, tenant, ids, principal):
        self.calls.append((tenant, ids, principal))
        return self.visible.intersection(ids)

    def get(self, *args, **kwargs):
        raise AssertionError("Permission checks must not load Object bodies/names")

    def get_many(self, *args, **kwargs):
        raise AssertionError("Permission checks must not load Evidence bodies")


def case():
    _, turn, _ = saved_next()
    context = turn.context
    principal = PrincipalContext(
        tenant_id=context.tenant_id,
        principal_id=PrincipalId("feedback-reader"),
        policy_version=context.snapshot.access_policy_version,
    )
    evidence = VisibilityReader((EvidenceId("context"), EvidenceId("uncited")))
    objects = VisibilityReader((ObjectId("actor"), ObjectId("uncited-object")))
    inputs = QuestionInputClosure(
        exposure=CanonicalExposure(
            snapshot=context.snapshot, evidence=(), objects=(), propositions=()
        ),
        contexts=(context,),
        evidence_ids=(EvidenceId("uncited"),),
        object_ids=(ObjectId("uncited-object"),),
    )
    dependency = GoalFeedbackInput(
        principal=principal,
        inputs=inputs,
        evidence_ids=(EvidenceId("context"), EvidenceId("uncited")),
        object_ids=(ObjectId("actor"), ObjectId("uncited-object")),
    )
    request = QuestionRequest(
        tenant_id=context.tenant_id,
        principal=principal,
        question_run_id=context.snapshot.scope_id,
        question="What changed?",
        snapshot=context.snapshot,
        context_evidence_ids=(EvidenceId("context"),),
        context_object_ids=(ObjectId("actor"),),
        actor_object_id=ObjectId("actor"),
        goal_feedback_inputs=(dependency, dependency),
    )
    verifier = Mock()
    capabilities = PostgresCapabilityStore(
        Mock(side_effect=AssertionError("No capability DB call is needed")), Mock()
    )
    service = QuestionAnsweringService(
        Mock(),
        SimpleNamespace(reauthorize_question_inputs=verifier),
        Mock(),
        evidence,
        object_reader=objects,
        capability_reader=capabilities,
    )
    return service, request, evidence, objects, verifier


def test_complete_feedback_ids_are_batched_and_reused_only_inside_one_boundary():
    service, request, evidence, objects, verifier = case()
    with service.authorization_boundary():
        service.reauthorize_feedback(request)
        service.reauthorize_feedback(request)
    assert [call[1] for call in evidence.calls] == [(EvidenceId("context"), EvidenceId("uncited"))]
    assert [call[1] for call in objects.calls] == [(ObjectId("actor"), ObjectId("uncited-object"))]
    # Both feedback rows carry the same complete input receipt. Its consistency
    # check still runs, once per fresh boundary rather than once per caller.
    assert verifier.call_count == 1
    service.reauthorize_feedback(request)
    assert len(evidence.calls) == len(objects.calls) == 2
    assert verifier.call_count == 2


def test_failed_input_verification_cannot_authorize_a_later_correction():
    service, request, _, _, verifier = case()
    verifier.side_effect = [ValueError("changed receipt"), None]
    with service.authorization_boundary():
        with pytest.raises(ValueError, match="changed receipt"):
            service.reauthorize_feedback(request)
        service.reauthorize_feedback(request)
        service.reauthorize_feedback(request)
    assert verifier.call_count == 2


@pytest.mark.parametrize("deferred", [False, True])
def test_learning_denial_translates_after_native_cleanup_and_restores(deferred):
    service, request, _, _, verifier = case()
    native = service.capability_reader.authorization_boundary

    @contextmanager
    def denied_at_exit():
        with native() as checked:
            yield checked
            raise SemanticInputDenied("Saved Learning research is no longer authorized")

    if deferred:
        service.capability_reader.authorization_boundary = denied_at_exit
    else:
        verifier.side_effect = SemanticInputDenied(
            "Saved Learning research is no longer authorized"
        )
    with pytest.raises(QuestionNotAnswered, match="no longer authorized"):
        service.reauthorize_feedback(request)
    assert service.capability_reader._authorized.get() is None
    service.capability_reader.authorization_boundary = native
    verifier.side_effect = None
    service.reauthorize_feedback(request)
    assert service.capability_reader._authorized.get() is None


@pytest.mark.parametrize(
    "error",
    [
        SemanticRunConflict("Saved receipt changed"),
        SemanticHostDefect("invalid native input"),
        ValueError("changed receipt"),
    ],
)
def test_question_authorization_preserves_actual_faults(error):
    service, request, _, _, verifier = case()
    verifier.side_effect = error
    with pytest.raises(type(error)) as caught:
        service.reauthorize_feedback(request)
    assert caught.value is error
    assert service.capability_reader._authorized.get() is None


@pytest.mark.parametrize("kind", ["evidence", "object"])
def test_uncited_withdrawal_rejects_then_restores_without_loading_bodies(kind):
    service, request, evidence, objects, _ = case()
    service.reauthorize_feedback(request)
    reader = evidence if kind == "evidence" else objects
    visible = reader.visible
    reader.visible -= {EvidenceId("uncited") if kind == "evidence" else ObjectId("uncited-object")}
    with pytest.raises(QuestionNotAnswered, match="inaccessible"):
        service.reauthorize_feedback(request)
    reader.visible = visible
    service.reauthorize_feedback(request)
    assert service.capability_reader._authorized.get() is None


def test_failed_nested_consistency_check_clears_tentative_access_before_correction():
    service, request, evidence, _, verifier = case()
    with service.authorization_boundary():
        service.reauthorize_feedback(request)
        dependency = request.goal_feedback_inputs[0]
        # A new input receipt must be verified even when its visibility IDs are
        # already checked. An identical receipt is deliberately reused now.
        changed = request.model_copy(
            update={
                "goal_feedback_inputs": (
                    dependency.model_copy(
                        update={
                            "inputs": dependency.inputs.model_copy(
                                update={
                                    "contexts": (
                                        *dependency.inputs.contexts,
                                        *dependency.inputs.contexts,
                                    ),
                                }
                            )
                        }
                    ),
                )
            }
        )
        verifier.side_effect = QuestionNotAnswered("Saved State dependency changed")
        with pytest.raises(QuestionNotAnswered, match="State dependency"):
            service.reauthorize_feedback(changed)
        evidence.visible -= {EvidenceId("uncited")}
        verifier.side_effect = None
        with pytest.raises(QuestionNotAnswered, match="Evidence is inaccessible"):
            service.reauthorize_feedback(request)
        evidence.visible |= {EvidenceId("uncited")}
        service.reauthorize_feedback(request)
    assert len(evidence.calls) == 3


def test_feedback_cross_principal_is_rejected_before_acquiring_inputs():
    service, request, evidence, objects, verifier = case()
    foreign = request.goal_feedback_inputs[0].model_copy(
        update={
            "principal": request.principal.model_copy(update={"principal_id": PrincipalId("other")})
        }
    )
    with pytest.raises(QuestionNotAnswered, match="another scope"):
        service.reauthorize_feedback(
            request.model_copy(update={"goal_feedback_inputs": (foreign,)})
        )
    assert not evidence.calls and not objects.calls and not verifier.called


def test_permission_deduplication_does_not_share_a_grant_with_another_principal():
    service, request, evidence, _, _ = case()
    other = request.principal.model_copy(update={"principal_id": PrincipalId("other")})
    scoped = request.model_copy(
        update={
            "principal": other,
            "goal_feedback_inputs": tuple(
                d.model_copy(update={"principal": other}) for d in request.goal_feedback_inputs
            ),
        }
    )
    with service.authorization_boundary():
        service.reauthorize_feedback(request)
        evidence.visible = frozenset()
        with pytest.raises(QuestionNotAnswered, match="Evidence is inaccessible"):
            service.reauthorize_feedback(scoped)
    assert len(evidence.calls) == 2
    assert evidence.calls[0][2] == request.principal
    assert evidence.calls[1][2] == other


def test_original_read_access_uses_exact_visibility_and_recovers_after_withdrawal():
    service, request, evidence, _, _ = case()
    _, turn, _ = saved_next()
    selected = turn.context.visible_evidence[0]
    service._bootstrapper = SimpleNamespace(
        expose=lambda *a: SimpleNamespace(
            evidence=(SimpleNamespace(evidence_id=EvidenceId("context")),)
        )
    )
    assert service.reauthorize_original(request.principal, turn.context, selected) == "context"
    evidence.visible = frozenset()
    with pytest.raises(QuestionNotAnswered, match="no longer authorized"):
        service.reauthorize_original(request.principal, turn.context, selected)
    evidence.visible = frozenset({EvidenceId("context")})
    assert service.reauthorize_original(request.principal, turn.context, selected) == "context"
