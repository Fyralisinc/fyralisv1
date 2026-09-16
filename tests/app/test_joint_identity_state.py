"""Real batch coordinator and provider parser; deterministic terminal model response."""

import json

import jsonschema
import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import (
    CodexCliConfig,
    CodexCliProtocolError,
    IdentityBatchLookup,
)
from fyralis.semantic_loop import reconciliation_request
from fyralis.workflows import SharedIdentitySessions
from tests.providers.state_review_fixture import ScriptedReviewProvider, reviewed_terminal
from tests.support.app_joint_identity_state import JointProvider, setup
from tests.support.app_shared_identity_batch import CONFIG, counts, decision, staged
from tests.support.providers_question_review import reviewed_fixture
from tests.support.providers_shared_identity_core import final


def test_joint_terminal_writes_state_in_one_model_stage_and_replays(connection_factory, tenant):
    _app, ids, viewer, model, runner = setup(connection_factory, tenant)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    before = counts(connection_factory)
    assert before[:2] == (1, 1)
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1 and counts(connection_factory) == before


@pytest.mark.parametrize(
    "point", ["after_identity_checkpoint", "after_state_commit", "after_batch_receipt"]
)
def test_joint_terminal_restart_preserves_identity_and_state(connection_factory, tenant, point):
    seen = []

    def fault(where):
        if where == point and not seen:
            seen.append(where)
            raise RuntimeError("injected process failure")

    _app, ids, viewer, model, runner = setup(connection_factory, tenant, fault=fault)
    with pytest.raises(RuntimeError, match="injected"):
        runner.run(viewer, ids)
    assert runner.run(viewer, ids).acknowledged
    assert counts(connection_factory)[:2] == (1, 1)
    assert model.calls == (2 if point == "after_identity_checkpoint" else 1)


@pytest.mark.parametrize("failure", ["unchecked", "forged", "bad_basis", "existing_entry"])
def test_invalid_joint_response_cannot_publish_state(connection_factory, tenant, failure):
    _app, ids, viewer, _model, runner = setup(connection_factory, tenant, failure=failure)
    with pytest.raises((ValueError, CodexCliProtocolError)):
        runner.run(viewer, ids)
    with connection_factory() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 0
        )
    assert counts(connection_factory)[0] == (0 if failure in {"unchecked", "bad_basis"} else 1)


@pytest.mark.parametrize("reject_second", [False, True])
def test_joint_cross_source_local_binding_and_rejected_prefix_recovery(
    connection_factory, tenant, reject_second
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = JointProvider("second_rejected" if reject_second else None)
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    if reject_second:
        with pytest.raises(CodexCliProtocolError, match="joint identity rejected"):
            runner.run(viewer, ids)
        assert counts(connection_factory)[:2] == (1, 1)
        with connection_factory() as conn:
            assert (
                conn.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                ).fetchone()[0]
                == 0
            )
        model.failure = None
    assert runner.run(viewer, ids).acknowledged
    assert counts(connection_factory)[:2] == (1, 2)
    assert model.calls == (3 if reject_second else 1)


@pytest.mark.parametrize("joint_existing", [False, True, "terminal"])
def test_tool_continuation_still_reads_and_revises_existing_state(
    connection_factory, tenant, joint_existing
):
    from fyralis.providers import IdentityBatchDecisions
    from tests.evidence.conftest import candidate

    app, ids, viewer, _model, runner = setup(connection_factory, tenant)
    assert runner.run(viewer, ids).acknowledged
    source = candidate(
        tenant,
        "decisions",
        "later-milestone",
        "1",
        order=2,
        content="Project Lantern's delivery milestone moved to August 9.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(source, "held:later").evidence.evidence_id

    class ExistingProvider(ScriptedReviewProvider):
        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            identifier = found["sources"][0]["candidates"][0]["object_id"]
            pending = reconciliation_request(request, identity_pending=True)
            text = next(
                e.content for e in pending.evidence if e.handle in pending.trigger_evidence_handles
            )
            p = decision("match", "Project Lantern", text, (identifier,))
            self.terminal_identity = {
                "sources": [{"source": "S1", "decisions": {"proposals": [p]}}],
                "finish": True,
            }
            result = apply(
                IdentityBatchDecisions.model_validate_json(json.dumps(self.terminal_identity))
            )
            assert result["state_ready"]
            self.actual = reconciliation_request(current())
            assert self.actual.objects[0].beliefs
            return super().reconcile_identity_batch(
                current(), sources, search, apply, lookup, current, **kwargs
            )

        def _run_structured_stage(self, *, schema, **kwargs):
            obj = self.actual.objects[0]
            response = final(obj.object.token)
            belief = response["response"]["objects"][0]["beliefs"][0]
            belief.update(
                belief=obj.beliefs[0].belief.token,
                stable_question=None,
                current_answer="Project Lantern's delivery milestone is now August 9.",
                basis_evidence_handles=[h.token for h in self.actual.trigger_evidence_handles],
            )
            response["identity_batch"] = None
            if joint_existing == "terminal":
                response["identity_batch"] = IdentityBatchDecisions.model_validate_json(
                    json.dumps(self.terminal_identity)
                ).model_dump(mode="json")
            if joint_existing is True:
                response["identity_batch"] = {"sources": [], "finish": True}
                response["response"]["objects"][0]["object"] = "S1/N1"
                belief["belief"] = None
                belief["stable_question"] = obj.beliefs[0].topic
            response = reviewed_fixture(
                response, [h.token for h in self.actual.trigger_evidence_handles]
            )
            response = reviewed_terminal(self, response, schema)
            jsonschema.validate(json.loads(json.dumps(response)), schema)
            return json.dumps(response).encode()

    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), ExistingProvider(CodexCliConfig()), CONFIG
    )
    if joint_existing is True:
        with pytest.raises(ValueError, match="accepted new Object"):
            runner.run(viewer, (later,))
    else:
        assert runner.run(viewer, (later,)).acknowledged
    assert counts(connection_factory)[:2] == (1, 2)
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT entry_version, statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
    assert rows[-1][0] == (1 if joint_existing is True else 2)
    assert ("August 7" if joint_existing is True else "August 9") in rows[-1][1]


class JointInvestigationProvider(JointProvider):
    def _run_structured_stage(self, *, schema, **kwargs):
        payload = json.loads(super()._run_structured_stage(schema=schema, **kwargs))["result"]
        payload["response"]["open_investigations"] = [
            {
                "focus_objects": ["S1/missing" if self.failure == "bad_focus" else "S1/N1"],
                "question": "Has Project Lantern met its August 7 delivery milestone?",
                "materiality": "Determines whether the planned project delivery was achieved.",
                "resolution_need": "An authoritative delivery result is required.",
                "reviewed_investigation_ids": [],
                "novelty_reason": "New project has no prior delivery inquiry.",
                "reuse_investigation_id": None,
                "seed_evidence_handles": [
                    "S1/N1"
                    if self.failure == "local_citation"
                    else self.initial.evidence[0].handle.token
                ],
            }
        ]
        payload["response"]["investigation_assessment"].update(
            disposition="open", reason="The milestone is documented but its outcome is unknown."
        )
        if self.failure != "local_citation":
            jsonschema.validate({"result": payload}, schema)
        return json.dumps({"result": payload}).encode()


@pytest.mark.parametrize(
    "point", [None, "after_identity_checkpoint", "after_state_commit", "after_batch_receipt"]
)
def test_joint_investigation_publishes_with_state_and_recovers(connection_factory, tenant, point):
    seen = []

    def fault(where):
        if where == point and not seen:
            seen.append(where)
            raise RuntimeError("injected failure")

    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)
    model = JointInvestigationProvider()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG, fault=fault
    )
    if point:
        with pytest.raises(RuntimeError, match="injected"):
            runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    assert runner.run(viewer, ids).replayed
    with connection_factory() as conn:
        focuses = conn.execute(
            "SELECT focus_object_ids FROM semantic_runs.investigations"
        ).fetchall()
        object_id = conn.execute("SELECT object_id FROM objects.objects").fetchone()[0]
        assert focuses == [([object_id],)]
    assert model.calls == (2 if point == "after_identity_checkpoint" else 1)
    assert counts(connection_factory)[:2] == (1, 1)


@pytest.mark.parametrize("failure", ["unchecked", "bad_focus", "local_citation"])
def test_joint_investigation_rejection_publishes_neither_state_nor_investigation(
    connection_factory, tenant, failure
):
    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), JointInvestigationProvider(failure), CONFIG
    )
    with pytest.raises((ValueError, CodexCliProtocolError)):
        runner.run(viewer, ids)
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone()[0] == 0
        assert (
            conn.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 0
        )


class RepairingJointProvider(JointProvider):
    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kwargs):
        self.lookup_tool = lookup
        return super().reconcile_identity_batch(
            request, sources, search, apply, lookup, current, **kwargs
        )

    def _run_structured_stage(self, *, schema, **kwargs):
        if self.calls:
            prompt = kwargs["prompt"]
            assert "TERMINAL IDENTITY REPAIR" in prompt
            assert "rejected_submission" in prompt and "current_context" in prompt
            assert 'remaining_terminal_repairs":0' in prompt
            if self.failure == "unchecked":
                assert "look up the proposed name" in prompt
                self.lookup_tool(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                    )
                )
            else:
                assert '"accepted":["S1"]' in prompt
            self.failure = None
        return super()._run_structured_stage(schema=schema, **kwargs)


@pytest.mark.parametrize("prefix", [False, True])
@pytest.mark.parametrize("staged_terminal", [False, True])
def test_terminal_identity_repair_receives_error_and_preserves_prefix(
    connection_factory, tenant, prefix, staged_terminal
):
    texts = ["Start Project Lantern, our continuing recovery engine project."]
    if prefix:
        texts.append("Project Lantern's delivery milestone is August 7.")
    app, ids, viewer = staged(connection_factory, tenant, tuple(texts))

    class StagedRepairProvider(RepairingJointProvider):
        def _run_structured_stage(self, *, schema, **kwargs):
            if self.calls:
                repair = json.loads(kwargs["prompt"].split("TERMINAL IDENTITY REPAIR\n", 1)[1])
                assert repair["rejected_submission"] == self.rejected_submission
                assert {"response", "identity_batch", "source_reviews"} == set(
                    repair["rejected_submission"]
                )
                if staged_terminal:
                    with pytest.raises(ValueError, match="no State draft"):
                        self.scripted_review_tools["amend"]({"digest": self.old_digest})
            raw = super()._run_structured_stage(schema=schema, **kwargs)
            if self.calls == 1:
                self.rejected_submission = json.loads(raw)["result"]
                if staged_terminal:
                    packet = self.scripted_review_tools["stage"](self.rejected_submission)
                    assert packet["settled"]
                    self.old_digest = packet["draft_digest"]
                    return json.dumps({"result": {"reviewed_draft": self.old_digest}}).encode()
            return raw

    model = StagedRepairProvider("second_rejected" if prefix else "unchecked")
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    assert runner.run(viewer, ids).acknowledged
    before = counts(connection_factory)
    assert before[:2] == (1, len(texts))
    assert model.calls == 2
    assert runner.run(viewer, ids).replayed
    assert model.calls == 2 and counts(connection_factory) == before


def test_terminal_identity_repair_is_bounded(connection_factory, tenant):
    _app, ids, viewer, model, runner = setup(connection_factory, tenant, failure="unchecked")
    with pytest.raises(CodexCliProtocolError, match="after one repair"):
        runner.run(viewer, ids)
    assert model.calls == 2
    assert counts(connection_factory)[:2] == (0, 0)


@pytest.mark.parametrize("omit_identity", [False, True])
def test_terminal_repair_cannot_silently_drop_rejected_sources(
    connection_factory, tenant, omit_identity
):
    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)

    class DroppingRepair(JointProvider):
        def _run_structured_stage(self, *, schema, **kwargs):
            payload = json.loads(super()._run_structured_stage(schema=schema, **kwargs))["result"]
            if self.calls == 2:
                payload["identity_batch"] = (
                    None if omit_identity else {"sources": [], "finish": True}
                )
            return json.dumps({"result": payload}).encode()

    model = DroppingRepair("unchecked")
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    with pytest.raises(CodexCliProtocolError):
        runner.run(viewer, ids)
    assert model.calls == 2 and counts(connection_factory)[:2] == (0, 0)


@pytest.mark.parametrize("correction", ["valid", "invalid", "abstain", "none", "duplicate"])
def test_existing_state_reference_repair_is_bounded_and_admitted_normally(
    connection_factory, tenant, correction
):
    from fyralis.providers import IdentityBatchDecisions
    from tests.evidence.conftest import candidate

    app, ids, viewer, _model, runner = setup(connection_factory, tenant)
    assert runner.run(viewer, ids).acknowledged
    source = candidate(
        tenant,
        "decisions",
        "corrected-milestone",
        "1",
        order=2,
        content="Project Lantern's delivery milestone moved to August 9.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(source, "held:reference-test").evidence.evidence_id

    class ReferenceProvider(ScriptedReviewProvider):
        calls = 0

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            obj = found["sources"][0]["candidates"][0]["object_id"]
            p = decision("match", "Project Lantern", source.content, (obj,))
            assert apply(
                IdentityBatchDecisions.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "decisions": {"proposals": [p]}}]})
                )
            )["state_ready"]
            self.actual = reconciliation_request(current())
            return super().reconcile_identity_batch(
                current(), sources, search, apply, lookup, current, **kwargs
            )

        def _run_structured_stage(self, *, schema, stage_slug, **kwargs):
            self.calls += 1
            obj = self.actual.objects[0]
            token = obj.beliefs[0].belief.token
            if stage_slug == "shared-belief-reference-repair":
                assert self.calls == 2
                assert "rejected_decision" in kwargs["prompt"]
                payload = (
                    None
                    if correction == "abstain"
                    else {"r0": token if correction in {"valid", "duplicate"} else token[:-1]}
                )
                if correction == "duplicate":
                    payload["r1"] = token
                payload = {"corrections": payload}
            else:
                payload = final(obj.object.token)
                b = payload["response"]["objects"][0]["beliefs"][0]
                b.update(
                    belief=token if correction == "none" else token[:-1],
                    stable_question=None,
                    current_answer="Project Lantern's delivery milestone is now August 9.",
                    basis_evidence_handles=[h.token for h in self.actual.trigger_evidence_handles],
                )
                if correction == "duplicate":
                    payload["response"]["objects"][0]["beliefs"].append({**b, "belief": token[:-2]})
                payload["identity_batch"] = None
                payload = reviewed_fixture(
                    payload, [h.token for h in self.actual.trigger_evidence_handles]
                )
            payload = reviewed_terminal(self, payload, schema)
            if correction != "invalid":
                jsonschema.validate(payload, schema)
            return json.dumps(payload).encode()

    model = ReferenceProvider(CodexCliConfig())
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    if correction in {"invalid", "abstain", "duplicate"}:
        with pytest.raises(ValueError):
            runner.run(viewer, (later,))
    else:
        assert runner.run(viewer, (later,)).acknowledged
        before = model.calls
        assert runner.run(viewer, (later,)).replayed
        assert model.calls == before
    assert model.calls == (1 if correction == "none" else 2)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT entry_version, statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
    assert rows[-1][0] == (2 if correction in {"valid", "none"} else 1)
