"""Actual rebased driver/staging correction, with injected IO and no providers or DB."""

import copy
import hashlib
import json
from types import SimpleNamespace

import pytest

from fyralis.app.semantic_workspace import transition
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.providers import goal_participation_review
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import reconciliation_request
from tests.providers.test_goal_participation_source_prerequisite import native_case, proposed


@pytest.mark.parametrize("malformed_first", [False, True])
def test_rebased_missing_pursuit_original_gets_read_and_unchanged_proposal_revalidates(
    monkeypatch, malformed_first
):
    initial, basis, goal = native_case()
    candidate = proposed(goal, "h_person")
    latest = initial
    admitted = []
    checkpoints = []

    class Sessions:
        workspace = None

        def load(self, *args):
            return {"recovery": {"workspace": self.workspace}}

        def update_workspace(self, tenant, batch, revision, digest, updated):
            self.workspace = updated

    class Session:
        tenant = TenantId("fixture")
        batch_id = "rebased-source-prerequisite"
        principal = PrincipalContext(
            tenant_id=TenantId("fixture"),
            principal_id=PrincipalId("fixture"),
            policy_version=1,
        )
        snapshot = initial.context.snapshot
        ready = True
        state_draft = None

        def __init__(self):
            self.refs = {"S1": "trigger-source"}

        def turn(self):
            return latest

        def read_evidence_contents(self, handles):
            visible = {e.handle.token: e.content for e in reconciliation_request(latest).evidence}
            if not set(handles) <= set(visible):
                raise ValueError("Evidence is not currently issued and authorized")
            return {handle: visible[handle] for handle in handles}

        def read_state_originals(self, *args):
            raise AssertionError("Source-only rebased flow must not read State originals")

        def read_state_originals_many(self, *args):
            raise AssertionError("Source-only rebased flow must not batch State-original reads")

        def validate_proposal(self, response):
            admitted.append(response)
            return ()

        def checkpoint_state(self, value):
            self.state_draft = copy.deepcopy(value)
            checkpoints.append(copy.deepcopy(value))

        def search(self, query):
            nonlocal latest
            assert query.questions == ("Read the existing EE user fee pursuit source",)
            latest = initial.model_copy(
                update={
                    "context": initial.context.model_copy(
                        update={
                            "visible_evidence": (*initial.context.visible_evidence, basis),
                        }
                    ),
                    "model_evidence_handles": (*initial.model_evidence_handles, basis.handle),
                }
            )
            return SimpleNamespace(model_dump=lambda **kwargs: {"source": basis.handle.token})

    class Model:
        calls = 0
        repair = None

        def rebased_identity_turn(self, request, rendered, schema):
            self.calls += 1
            body = json.loads(rendered.split("\nCURRENT REBASED TURN\n", 1)[1])
            workspace = body["workspace"]
            ordinal = self.calls - int(malformed_first)
            if malformed_first and self.calls == 1:
                kind, arguments = "stage_state", {**candidate, "invented": "not a wire field"}
            elif ordinal == 1:
                if malformed_first:
                    assert not workspace["new_material"]["settled"]
                    assert "additionalProperties" in json.dumps(workspace["new_material"])
                    assert not admitted
                assert basis.handle.token not in {
                    item["handle"] for item in body["current_context"]["evidence"]
                }
                kind, arguments = "stage_state", candidate
            elif ordinal == 2:
                rejection = workspace["new_material"]
                assert not rejection["settled"]
                assert "issued basis" in json.dumps(rejection)
                assert not admitted
                self.repair = rejection["repair_digest"]
                kind = "search_memory"
                arguments = {"questions": ["Read the existing EE user fee pursuit source"]}
            elif ordinal == 3:
                kind = "read_evidence"
                arguments = {"reads": [{"evidence": basis.handle.token, "start": 0, "end": 70}]}
            elif ordinal == 4:
                assert workspace["new_material"]["reads"][0]["evidence"] == basis.handle.token
                kind = "amend_state"
                arguments = {"repair_digest": self.repair, "replacements": []}
            else:
                raise AssertionError("Settled rebased draft must finish without another model turn")
            return {
                "expected_revision": workspace["revision"],
                "expected_digest": workspace["context_digest"],
                "working_account": "Compare existing pursuit scope before adding a Person link.",
                "open_needs": [],
                "pin_requests": [],
                "actions": [{"kind": kind, "arguments_json": json.dumps(arguments)}],
            }

    runner = object.__new__(SharedIdentityBatchRunner)
    runner.model = Model()
    runner.sessions = Sessions()
    runner.identity_selectors = False
    runner.fault = lambda where: None
    runner.app = SimpleNamespace(
        database_scope=SimpleNamespace(renew_owned=lambda duration: None),
        workflow_lease_duration=None,
    )
    session = Session()
    result = runner._run_rebased(session, [])
    assert runner.model.calls == 4 + int(malformed_first) and admitted
    assert result.goal_rejection is None, result.goal_rejection
    assert result.goal_updates[0].contextual_objects[0].token == "h_person"
    assert reconciliation_request(latest).goals[0].contextual_objects == ()
    assert candidate["response"]["goal_updates"][0]["contextual_objects"] == ["h_person"]
    assert any(value.get("evidence_reads") for value in checkpoints)
    assert runner.sessions.workspace["new_material"]["settled"]

    # A settled saved draft must reauthorize historical reads BEFORE restaging and
    # complete without model interaction. A prior read receipt alone is not authority.
    chronology = []
    read = EvidenceNavigation.read
    source_guard = goal_participation_review.validate_proposal_sources

    def observe_read(self, reads):
        chronology.append("read")
        return read(self, reads)

    def observe_guard(*args):
        chronology.append("source_guard")
        return source_guard(*args)

    def forbidden(*args):
        raise AssertionError("Saved settled rebased result needs no fresh model turn")

    monkeypatch.setattr(EvidenceNavigation, "read", observe_read)
    monkeypatch.setattr(goal_participation_review, "validate_proposal_sources", observe_guard)
    runner.model = SimpleNamespace(rebased_identity_turn=forbidden)
    replay = runner._run_rebased(session, [])
    assert replay == result
    assert chronology.index("read") < chronology.index("source_guard")
    latest = initial  # The current authority projection no longer issues the basis.
    with pytest.raises(ValueError, match="not currently issued and authorized"):
        runner._run_rebased(session, [])

    # Old complete full-wire checkpoints omitted the empty participant field.
    # The host may apply its preexisting empty default only in a validation copy.
    legacy = copy.deepcopy(candidate)
    legacy["response"]["goal_updates"][0].pop("contextual_objects")
    legacy_bytes = json.dumps(legacy, sort_keys=True).encode()
    old = StateReviewSession(lambda: reconciliation_request(initial, identity_pending=False))
    old_feedback = old.stage(legacy)
    assert old_feedback["settled"]
    session.state_draft = {"payload": legacy, "feedback": old_feedback}
    # This old checkpoint did not depend on the subsequently acquired original.
    last = copy.deepcopy(runner.sessions.workspace["turns"][-1])
    last["response"]["actions"] = [{"kind": "stage_state", "arguments_json": legacy_bytes.decode()}]
    runner.sessions.workspace = transition(
        runner.sessions.workspace, turns=[last], new_material=old_feedback
    )
    old_replay = runner._run_rebased(session, [])
    assert old_replay.goal_rejection is None
    assert old_replay.goal_updates[0].contextual_objects == ()
    assert (
        hashlib.sha256(json.dumps(legacy, sort_keys=True).encode()).digest()
        == hashlib.sha256(legacy_bytes).digest()
    )
    assert "contextual_objects" not in session.state_draft["payload"]["response"]["goal_updates"][0]
