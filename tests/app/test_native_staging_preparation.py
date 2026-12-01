"""Draft prechecks stay cheap; the final writer retains current canonical authority."""

import copy

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.providers.state_review_session import StateReviewSession, StateValidationFeedback
from fyralis.semantic_loop import RunCapability, reconciliation_request
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.providers_shared_identity_core import final
from tests.support.providers_state_change_review import case


@pytest.mark.parametrize("bound_context", [False, True])
def test_native_context_binding_only_eliminates_duplicate_validation_for_exact_view(bound_context):
    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    changed = request.model_copy(
        update={
            "remaining_search_rounds": request.remaining_search_rounds + 1,
        }
    )
    current = [request]
    validations = []

    def validate(proposal, context):
        validations.append(context)
        current[0] = changed
        return StateValidationFeedback((), validated_context=changed if bound_context else request)

    session = StateReviewSession(lambda: current[0], validator=validate)
    result = session.stage(payload)
    assert result["settled"]
    assert len(validations) == (1 if bound_context else 2)
    assert session.finalize({"result": {"reviewed_draft": result["draft_digest"]}}) == payload


def test_changed_truncated_belief_decoding_requires_revalidation_even_for_bound_context():
    request, _ = case("ANC-46 is open.", "ANC-46 is accepted.", existing=True)
    owner = request.objects[1]
    prefix = "olste_current"

    def view(suffix):
        belief = owner.beliefs[0].model_copy(
            update={
                "belief": ObjectLocalStateEntryHandle(token=prefix + suffix),
            }
        )
        return request.model_copy(
            update={
                "objects": (request.objects[0], owner.model_copy(update={"beliefs": (belief,)})),
            }
        )

    before, after = view("1"), view("2")
    current = [before]
    payload = {"identity_batch": None, **final(owner.object.token)}
    payload["response"].pop("investigation_assessment")
    belief = payload["response"]["objects"][0]["beliefs"][0]
    belief.update(
        belief=prefix,
        stable_question=None,
        current_answer="ANC-46 is accepted.",
        basis_evidence_handles=[request.trigger_evidence_handles[0].token],
    )
    validated_beliefs = []

    def validate(proposal, context):
        validated_beliefs.append(proposal["response"]["objects"][0]["beliefs"][0]["belief"])
        current[0] = after
        return StateValidationFeedback((), validated_context=after)

    session = StateReviewSession(
        lambda: current[0],
        validator=validate,
        unique_native_belief_suffix_repair=True,
    )
    result = session.stage(payload)
    assert result["settled"]
    # Both are lawful one-character repairs, but identify different State entries.
    # An exact context binding must not approve a newly decoded write implicitly.
    assert validated_beliefs == [prefix + "1", prefix + "2"]
    accepted = session.finalize({"result": {"reviewed_draft": result["draft_digest"]}})
    assert accepted["response"]["objects"][0]["beliefs"][0]["belief"] == prefix + "2"
    assert payload["response"]["objects"][0]["beliefs"][0]["belief"] == prefix


@pytest.mark.parametrize("canonical_change", [False, True])
def test_no_identity_stage_amendment_and_publication_share_the_preexisting_read(
    connection_factory,
    tenant,
    monkeypatch,
    canonical_change,
):
    app, source_ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE, "Project Lantern's delivery milestone moved to August 9."),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG)
        .run(viewer, source_ids[:1])
        .acknowledged
    )
    builds = []
    preview = app.semantic_loop._preview_identity_state

    def counted(request):
        builds.append(request)
        return preview(request)

    monkeypatch.setattr(app.semantic_loop, "_preview_identity_state", counted)
    applications = []
    apply = _BatchSession.apply

    def counted_apply(session, batch):
        applications.append(batch)
        return apply(session, batch)

    monkeypatch.setattr(_BatchSession, "apply", counted_apply)

    class ExistingModel:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True
        supports_atomic_joint_staging = True
        calls = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **options):
            self.calls += 1
            context = reconciliation_request(current(), identity_pending=True)
            owner = next(owner for owner in context.objects if owner.beliefs)
            candidate = {"identity_batch": None, **final(owner.object.token)}
            response = candidate["response"]
            response.pop("investigation_assessment")
            response.pop("no_change_evidence_handles")
            response["goal_updates"] = []
            response["objects"][0]["beliefs"][0].update(
                belief=owner.beliefs[0].belief.token,
                stable_question=None,
                current_answer="Project Lantern's delivery milestone is August 9.",
                basis_evidence_handles=[context.trigger_evidence_handles[0].token],
                contextual_objects=[],
            )
            before = len(builds)
            if canonical_change:
                # A same-count, same-value update is still a new canonical row
                # version. Native staging must not adopt the earlier handoff.
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE semantic_runs.object_local_state_entry_versions "
                        "SET statement=statement WHERE tenant_id=%s",
                        (str(tenant),),
                    )
            invalid = copy.deepcopy(candidate)
            invalid["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                context.trigger_evidence_handles[0].token[:-1]
            ]
            feedback = options["validate_atomic_joint"](invalid)
            assert feedback["code"] == "joint_response_invalid"
            assert feedback["targets"] == [
                {
                    "path": "/response/objects/0/beliefs/0",
                    "kind": "state_belief",
                }
            ]
            assert applications == [], "Draft rejection ran identity writers"
            assert options["validate_atomic_joint"](candidate) is None
            amended = copy.deepcopy(candidate)
            amended["response"]["objects"][0]["beliefs"][0]["current_answer"] = (
                "Project Lantern's delivery milestone moved from August 7 to August 9."
            )
            assert options["validate_atomic_joint"](amended) is None
            # Drafts do not run or rehearse writers. The final operation refreshes
            # current authority/canonical State after any concurrent mutation.
            assert applications == []
            assert len(builds) == before
            return amended

    model = ExistingModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, source_ids[1:])
    assert result.acknowledged
    assert len(applications) == 1
    # Only the explicit canonical mutation requires another full preparation.
    assert len(builds) == 1 + canonical_change
    with connection_factory() as connection:
        answers = connection.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
    assert answers[-1] == ("Project Lantern's delivery milestone moved from August 7 to August 9.",)
    assert runner.run(viewer, source_ids[1:]).replayed
    assert len(builds) == 1 + canonical_change and model.calls == 1
    assert len(applications) == 1
