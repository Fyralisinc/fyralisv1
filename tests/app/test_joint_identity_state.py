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
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.providers.state_review_fixture import ScriptedReviewProvider, reviewed_terminal
from tests.support.app_joint_identity_state import JointProvider, assess_milestone_support, setup
from tests.support.app_shared_identity_batch import CONFIG, counts, decision, staged
from tests.support.providers_shared_identity_core import final


def test_joint_terminal_writes_state_in_one_model_stage_and_replays(connection_factory, tenant):
    _app, ids, viewer, model, runner = setup(connection_factory, tenant)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    before = counts(connection_factory)
    assert before[:2] == (1, 1)
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1 and counts(connection_factory) == before


def test_preissued_exact_owner_stages_identity_and_state_together(connection_factory, tenant):
    from fyralis.providers import CodexCliConfig
    from tests.evidence.conftest import candidate

    app, ids, viewer, _model, original = setup(connection_factory, tenant)
    assert original.run(viewer, ids).acknowledged
    later = app.evidence.append_for_identity(
        candidate(
            tenant,
            "decisions",
            "later-milestone-exact",
            "1",
            order=2,
            content="Project Lantern's delivery milestone moved to August 9.",
        ).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        ),
        "held:later-exact",
    ).evidence.evidence_id

    class OnePassProvider(ScriptedReviewProvider):
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            self.initial = reconciliation_request(request, identity_pending=True)
            self.sources = sources
            assert len(self.initial.objects) == 1
            assert self.initial.objects[0].beliefs
            assert sources[0]["initial_exact_candidates"][0]["name"] == "Project Lantern"
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kw
            )

        def _run_structured_stage(self, *, schema, **kwargs):
            owner = self.initial.objects[0]
            response = final(owner.object.token)
            response["response"].pop("investigation_assessment", None)
            response["response"].pop("no_change_evidence_handles", None)
            belief = response["response"]["objects"][0]["beliefs"][0]
            belief.update(
                belief=owner.beliefs[0].belief.token,
                stable_question=None,
                current_answer="Project Lantern's delivery milestone is now August 9.",
                admission_path="existing_consequence",
                basis_evidence_handles=[h.token for h in self.initial.trigger_evidence_handles],
            )
            response["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "match",
                                    "mention": {"text": "Project Lantern", "occurrence": 1},
                                    "targets": [
                                        self.sources[0]["initial_exact_candidates"][0]["selector"]
                                    ],
                                    "local_id": None,
                                    "name": None,
                                    "kind": None,
                                    "support": [],
                                    "reason": "The same named project continues.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                        "withdrawal_reason": None,
                    }
                ],
                "finish": True,
            }
            packet = self.scripted_review_tools["stage"](response)
            if packet.get("source_support_checks"):
                packet.update(
                    self.scripted_review_tools["amend"](
                        {
                            "support_checks": assess_milestone_support(
                                packet,
                                self.initial.evidence,
                                expected_answer="Project Lantern's delivery milestone is now August 9.",
                            ),
                        }
                    )
                )
            assert packet["settled"], packet
            assert packet["identity_result"]["state_ready"]
            terminal = {"result": {"done": True}}
            jsonschema.validate(terminal, schema)
            return json.dumps(terminal).encode()

    model = OnePassProvider(CodexCliConfig())
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, (later,)).acknowledged
    assert runner.run(viewer, (later,)).replayed
    with connection_factory() as connection:
        statements = connection.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
    assert len(statements) == 2
    assert "August 9" in statements[-1][0]


@pytest.mark.parametrize(
    "failure,goal_enabled",
    [
        (None, False),
        (None, True),
        ("bad_ref", False),
        ("bad_basis", False),
        ("bad_mention", False),
        ("missing_remove", True),
    ],
)
def test_new_selector_owner_stages_creation_and_initial_state_together(
    connection_factory, tenant, failure, goal_enabled
):
    capabilities = (
        frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})
        if goal_enabled
        else None
    )
    app, ids, viewer, _model, _runner = setup(
        connection_factory, tenant, write_capabilities=capabilities
    )

    class NewJointProvider(ScriptedReviewProvider):
        supports_identity_selectors = True

        def __init__(self, failure):
            super().__init__(CodexCliConfig())
            self.calls = 0
            self.failure = failure

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            self.initial = reconciliation_request(request, identity_pending=True)
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kw
            )

        def _run_structured_stage(self, *, schema, **kwargs):
            self.calls += 1
            assert "Do not call apply_identity_decisions only to obtain a" in kwargs["prompt"]
            assert "Reconcile issued Objects' current beliefs" not in kwargs["prompt"]
            assert "Use only issued opaque\nhandles" not in kwargs["prompt"]
            assert (
                "Resolve the enduring subjects of material State and Goal changes"
                in kwargs["prompt"]
            )
            assert "Resolve material\nparticipants, enduring entities" not in kwargs["prompt"]
            if goal_enabled:
                assert (
                    "Use lowercase operation literals: add, revise, close, reopen."
                    in kwargs["prompt"]
                )
            assert (
                "Submit only material identity decisions with apply_identity_decisions"
                not in kwargs["prompt"]
            )
            response = final("S1/forged" if self.failure == "bad_ref" else "S1/N1")
            response["response"].pop("investigation_assessment", None)
            response["response"].pop("no_change_evidence_handles", None)
            response["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                "h_forged" if self.failure == "bad_basis" else self.initial.evidence[0].handle.token
            ]
            if goal_enabled:
                response["response"]["goal_updates"] = [
                    {
                        "operation": "add",
                        "goal": None,
                        "owner": "S1/N1",
                        "desired_state": "Deliver Project Lantern by August 7.",
                        "standing": "declared",
                        "grounded_objects": ["S1/N1"],
                        "basis_evidence": [self.initial.evidence[0].handle.token],
                        "inherit_prior_support": False,
                        "close_reason": None,
                        "reason": "The source states the project's continuing delivery milestone.",
                    }
                ]
            response["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "create",
                                    "mention": {
                                        "text": "Project Missing"
                                        if self.failure == "bad_mention"
                                        else "Project Lantern",
                                        "occurrence": 1,
                                    },
                                    "targets": [],
                                    "local_id": "N1",
                                    "name": "Project Lantern",
                                    "kind": "project",
                                    "support": [],
                                    "reason": "The source introduces a continuing project.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                        "withdrawal_reason": None,
                    }
                ],
                "finish": True,
            }
            if self.failure == "missing_remove":
                response["response"]["objects"][0].pop("remove")
                rejected = self.scripted_review_tools["stage"](response)
                assert not rejected["settled"] and rejected["resubmit_allowed"], rejected
                assert "remove" in rejected["error"]
                assert "Identity has not been applied" in rejected["instructions"]
                assert counts(connection_factory)[0] == 0
                response["response"]["objects"][0]["remove"] = []
            packet = self.scripted_review_tools["stage"](response)
            if self.failure not in {None, "missing_remove"}:
                assert not packet["settled"], packet
                raise RuntimeError("expected rejected joint proposal")
            assert packet["settled"], packet
            response = {"result": {"reviewed_draft": packet["draft_digest"]}}
            jsonschema.validate(response, schema)
            return json.dumps(response).encode()

    model = NewJointProvider(failure)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    if failure not in {None, "missing_remove"}:
        with pytest.raises(RuntimeError, match="expected rejected"):
            runner.run(viewer, ids)
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                ).fetchone()[0]
                == 0
            )
        assert counts(connection_factory)[0] == (0 if failure == "bad_mention" else 1)
        return
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1
    assert counts(connection_factory)[:2] == (1, 1)
    with connection_factory() as connection:
        statement = connection.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
    assert "August 7" in statement
    if goal_enabled:
        with connection_factory() as connection:
            assert (
                connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
                == 1
            )


@pytest.mark.parametrize("interrupt_after_prefix", [False, True])
def test_joint_creation_stage_repairs_unfinished_source_without_recreating_prefix(
    connection_factory, tenant, interrupt_after_prefix
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery project. Its milestone is August 7.",
            "Project Lantern's delivery milestone remains August 7.",
        ),
    )

    class PrefixRepairProvider(ScriptedReviewProvider):
        supports_identity_selectors = True

        def __init__(self):
            super().__init__(CodexCliConfig())
            self.calls = 0

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            self.initial = reconciliation_request(request, identity_pending=True)
            self.sources = sources
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kw
            )

        def _run_structured_stage(self, *, schema, **kwargs):
            self.calls += 1
            response = final("S1/N1")
            response["response"].pop("investigation_assessment", None)
            response["response"].pop("no_change_evidence_handles", None)
            response["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                self.initial.evidence[0].handle.token
            ]
            create = {
                "action": "create",
                "mention": {"text": "Project Lantern", "occurrence": 1},
                "targets": [],
                "local_id": "N1",
                "name": "Project Lantern",
                "kind": "project",
                "support": [],
                "reason": "An enduring recovery project is introduced.",
                "author_fallback": False,
            }
            second_proposal = {
                "action": "create",
                "mention": {"text": "Project Lantern", "occurrence": 1},
                "targets": [],
                "local_id": "N2",
                "name": "Project Lantern",
                "kind": "project",
                "support": [],
                "reason": "Initially proposed as a distinct project.",
                "author_fallback": False,
            }
            response["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {"proposals": [create]},
                        "withdrawal_reason": None,
                    },
                    {
                        "source": "S2",
                        "decisions": {"proposals": [second_proposal]},
                        "withdrawal_reason": None,
                    },
                ],
                "finish": True,
            }
            if self.sources[0]["accepted"]:
                second_proposal.update(
                    action="match",
                    targets=["S1/N1"],
                    local_id=None,
                    name=None,
                    kind=None,
                    reason="The same project continues.",
                )
                response["identity_batch"]["sources"] = response["identity_batch"]["sources"][1:]
                settled = self.scripted_review_tools["stage"](response)
                assert settled["settled"], settled
                return json.dumps({"result": {"reviewed_draft": settled["draft_digest"]}}).encode()
            first = self.scripted_review_tools["stage"](response)
            assert not first["settled"] and first["identity_result"]["accepted"] == ["S1"]
            second_proposal.update(
                action="match",
                targets=["S1/N1"],
                local_id=None,
                name=None,
                kind=None,
                reason="The same project continues.",
            )
            response["identity_batch"]["sources"] = response["identity_batch"]["sources"][1:]
            second = self.scripted_review_tools["stage"](response)
            assert second["settled"], second
            terminal = {"result": {"reviewed_draft": second["draft_digest"]}}
            jsonschema.validate(terminal, schema)
            return json.dumps(terminal).encode()

    model = PrefixRepairProvider()
    seen = []

    def fault(point):
        if interrupt_after_prefix and point == "after_identity_checkpoint" and not seen:
            seen.append(point)
            raise RuntimeError("injected prefix interruption")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    if interrupt_after_prefix:
        with pytest.raises(RuntimeError, match="injected prefix interruption"):
            runner.run(viewer, ids)
    assert runner.run(viewer, ids).acknowledged
    assert model.calls == (2 if interrupt_after_prefix else 1)
    assert counts(connection_factory)[:2] == (1, 2)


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


@pytest.mark.parametrize("failure", ["invalid_target", "forged", "bad_basis", "existing_entry"])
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
    assert counts(connection_factory)[0] == (0 if failure in {"invalid_target", "bad_basis"} else 1)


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
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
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
        # Deliberately exercise legacy joint-terminal admission/recovery.
        supports_proposal_validation = False

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            identifier = (sources[0]["candidates"] + found["sources"][0]["candidates"])[0][
                "object_id"
            ]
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
            response["response"].pop("investigation_assessment", None)
            response["response"].pop("no_change_evidence_handles", None)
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
            response = reviewed_terminal(self, response, schema)
            jsonschema.validate(json.loads(json.dumps(response)), schema)
            return json.dumps(response).encode()

    runner = SharedIdentityBatchRunner(app, ExistingProvider(CodexCliConfig()), CONFIG)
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
                "novelty_reason": "New project has no prior delivery inquiry.",
                "reuse_investigation_id": None,
                "seed_evidence_handles": [
                    "S1/N1"
                    if self.failure == "local_citation"
                    else self.initial.evidence[0].handle.token
                ],
            }
        ]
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
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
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


@pytest.mark.parametrize("failure", ["invalid_target", "bad_focus", "local_citation"])
def test_joint_investigation_rejection_publishes_neither_state_nor_investigation(
    connection_factory, tenant, failure
):
    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)
    runner = SharedIdentityBatchRunner(app, JointInvestigationProvider(failure), CONFIG)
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
            if self.failure == "invalid_target":
                assert "obj_unissued" in prompt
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
                assert {"response", "identity_batch"} == set(repair["rejected_submission"])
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

    model = StagedRepairProvider("second_rejected" if prefix else "invalid_target")
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    before = counts(connection_factory)
    assert before[:2] == (1, len(texts))
    assert model.calls == 2
    assert runner.run(viewer, ids).replayed
    assert model.calls == 2 and counts(connection_factory) == before


def test_terminal_identity_repair_is_bounded(connection_factory, tenant):
    _app, ids, viewer, model, runner = setup(connection_factory, tenant, failure="invalid_target")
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

    model = DroppingRepair("invalid_target")
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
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
        # The legacy terminal-reference repair remains replay coverage.
        supports_proposal_validation = False

        calls = 0

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            obj = (sources[0]["candidates"] + found["sources"][0]["candidates"])[0]["object_id"]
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
                payload["response"].pop("investigation_assessment", None)
                payload["response"].pop("no_change_evidence_handles", None)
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
            payload = reviewed_terminal(self, payload, schema)
            if correction != "invalid":
                jsonschema.validate(payload, schema)
            return json.dumps(payload).encode()

    model = ReferenceProvider(CodexCliConfig())
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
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


def test_joint_frozen_ready_routes_preserve_membership_and_replay(connection_factory, tenant):
    _app, ids, viewer, model, runner = setup(connection_factory, tenant)
    with connection_factory() as connection:
        rows = connection.execute(
            "UPDATE evidence.route_outbox SET identity_ready=true "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s) RETURNING event_id",
            (str(tenant), list(ids)),
        ).fetchall()
    routes = tuple(row[0] for row in rows)
    result = runner.run(viewer, ids, route_event_ids=routes)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    assert {member.event_id for member in result.batch.members} == set(routes)
    before = counts(connection_factory)
    assert runner.run(viewer, ids, route_event_ids=routes).replayed
    assert model.calls == 1 and counts(connection_factory) == before


def test_reassessment_preserves_original_batch_and_has_new_replayable_membership(
    connection_factory, tenant
):
    from fyralis.app.source_reassessment import stage_source_reassessment

    _app, ids, viewer, model, runner = setup(connection_factory, tenant)
    original = runner.run(viewer, ids)
    original_routes = tuple(member.event_id for member in original.batch.members)
    routes = stage_source_reassessment(
        connection_factory, viewer, original_event_ids=original_routes, command_id="repair-v1"
    )
    assert set(routes).isdisjoint(original_routes)
    assert (
        stage_source_reassessment(
            connection_factory, viewer, original_event_ids=original_routes, command_id="repair-v1"
        )
        == routes
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM evidence.route_outbox WHERE tenant_id=%s AND event_id=ANY(%s)",
            (str(tenant), list(original_routes)),
        ).fetchall() == [("published",)]
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batch_members "
            "WHERE tenant_id=%s AND event_id=ANY(%s)",
            (str(tenant), list(original_routes)),
        ).fetchone() == (len(original_routes),)
        assert connection.execute(
            "SELECT reassessment_of_event_id FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND event_id=ANY(%s)",
            (str(tenant), list(routes)),
        ).fetchall() == [(original_routes[0],)]
    # Staging recovery never reruns or mutates the original completed execution.
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


def test_broad_lookup_does_not_erase_narrow_novelty_on_replay(connection_factory, tenant):
    from fyralis.objects import ObjectKind, RegisterObjectRequest

    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)
    for index in range(150):
        app.objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                canonical_name=f"Alpen document {index}",
                kind=ObjectKind.DOCUMENT,
            ),
            f"broad:{index}",
        )

    class MixedLookupProvider(JointProvider):
        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {"sources": [{"source": "S1", "names": ["Project Lantern", "Alpen"]}]}
                    )
                )
            )
            checked = found["sources"][0]["checked_candidate_names"]
            assert "project lantern" in checked
            assert "alpen" not in checked  # Overflow must still prevent unsafe creation.
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kwargs
            )

    model = MixedLookupProvider()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


def test_irrelevant_lookup_history_cannot_exhaust_creation_replay(connection_factory, tenant):
    from fyralis.objects import ObjectKind, RegisterObjectRequest

    app, ids, viewer, _model, _runner = setup(connection_factory, tenant)
    groups = ("Cohortalpha", "Cohortbeta", "Cohortgamma")
    for group in groups:
        for index in range(50):
            app.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant, canonical_name=f"{group} {index}", kind=ObjectKind.DOCUMENT
                ),
                f"unrelated:{group}:{index}",
            )

    class HistoricalLookups(JointProvider):
        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            issued = {c["object_id"] for c in sources[0]["candidates"]}
            for group in groups:
                found = lookup(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps({"sources": [{"source": "S1", "names": [group]}]})
                    )
                )
                issued.update(c["object_id"] for c in found["sources"][0]["candidates"])
            assert len(issued) == 150
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kwargs
            )

    model = HistoricalLookups()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    assert runner.run(viewer, ids).replayed and model.calls == 1


def test_older_source_preview_uses_batch_cutoff_for_known_identity(connection_factory, tenant):
    from fyralis.providers import IdentityBatchDecisions

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern's delivery milestone is August 7.",
            "Start Project Lantern, our continuing recovery engine project. "
            "Its delivery milestone is August 7.",
        ),
    )
    model = JointProvider()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, (ids[1],)).acknowledged
    known = app.identities.preview_compact(
        tenant, viewer, ids[0], names=("Project Lantern",), as_of_sequence=2
    ).candidates
    assert len(known) == 1
    assert not app.identities.preview_compact(
        tenant, viewer, ids[0], names=("Project Lantern",), as_of_sequence=1
    ).candidates  # An explicit earlier snapshot must not leak the later definition.

    class CheckOlderSource:
        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            # The initial packet omits broad cards; an explicit lookup still
            # honors the batch cutoff and agrees with canonical prepare/apply.
            assert sources[0]["candidates"] == []
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            assert str(known[0].object_id) in {
                c["object_id"] for c in found["sources"][0]["candidates"]
            }
            assert not found["sources"][0]["more_candidates_available"]
            result = apply(
                IdentityBatchDecisions.model_validate_json(
                    json.dumps(
                        {
                            "sources": [
                                {
                                    "source": "S1",
                                    "decisions": {
                                        "proposals": [
                                            decision(
                                                "match",
                                                "Project Lantern",
                                                "Project Lantern's delivery milestone is August 7.",
                                                (str(known[0].object_id),),
                                            )
                                        ]
                                    },
                                }
                            ],
                            "finish": True,
                        }
                    )
                )
            )
            assert result["state_ready"]
            raise RuntimeError("cutoff identity gate passed")

    check = SharedIdentityBatchRunner(app, CheckOlderSource(), CONFIG)
    with pytest.raises(RuntimeError, match="cutoff identity gate passed"):
        check.run(viewer, (ids[0],))
    assert counts(connection_factory)[:2] == (1, 2)  # One identity, two accepted source bindings.
