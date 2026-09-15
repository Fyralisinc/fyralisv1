"""Real PostgreSQL batch/identity/Search/State seam, with deterministic model decisions."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup, ScriptedProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationOutput,
    InvestigationAssessment,
    ReconciledBelief,
    ReconciledObject,
    SemanticExecutionConfig,
    reconciliation_request,
)
from fyralis.workflows import SharedIdentitySessions
from tests.app.test_identity_ingestion import NoModel
from tests.evidence.conftest import candidate, source_descriptor
from tests.objects.test_postgres_registry import _principal

CONFIG = SemanticExecutionConfig(
    prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
)


def staged(connection_factory, tenant, contents):
    app = compose_runtime(
        connection_factory, ScriptedProvider(()), identity_model=NoModel(), semantic_config=CONFIG
    )
    app.evidence.register_source(source_descriptor(tenant, "decisions"))
    ids = []
    for i, text in enumerate(contents):
        source = candidate(tenant, "decisions", f"record-{i}", "1", order=1, content=text)
        source = source.model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        ids.append(app.evidence.append_for_identity(source, f"held:{i}").evidence.evidence_id)
    return app, tuple(ids), _principal(tenant)


def decision(action, text, quote, targets=()):
    value = {
        "action": action,
        "mention": {"text": text, "quote": quote},
        "targets": targets,
        "support": [],
        "reason": "Explicit continuing recovery project.",
    }
    if action == "create":
        value.update(local_id="N1", name="Project Lantern", kind="project")
    return value


class TwoSources:
    calls = 0

    def reconcile_identity_batch(
        self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
    ):
        self.calls += 1
        lookup_batch(
            IdentityBatchLookup.model_validate_json(
                json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
            )
        )
        source_text = {
            e.handle: e.content
            for e in reconciliation_request(request, identity_pending=True).evidence
            if e.handle in request.context.trigger.evidence_handles
        }
        proposals = []
        for ref, text in zip(("S1", "S2"), source_text.values(), strict=True):
            if not next(s for s in sources if s["source"] == ref)["accepted"]:
                proposals.append(
                    {
                        "source": ref,
                        "decisions": {
                            "proposals": [
                                decision(
                                    "create" if ref == "S1" else "match",
                                    "Project Lantern",
                                    text,
                                    () if ref == "S1" else ("S1/N1",),
                                )
                            ]
                        },
                    }
                )
        result = apply_batch(
            IdentityBatchDecisions.model_validate_json(json.dumps({"sources": proposals}))
        )
        assert result["state_ready"], result
        turn = reconciliation_request(current_turn())
        target = next(o for o in turn.objects if o.canonical_name == "Project Lantern")
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=target.object,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,
                            topic="What is the delivery milestone?",
                            statement="Project Lantern's delivery milestone is August 7.",
                            admission_path="direct_durable",
                            consequence="Sets the project's delivery milestone.",
                            basis_evidence_handles=turn.trigger_evidence_handles,
                        ),
                    ),
                ),
            ),
            investigation_assessment=InvestigationAssessment(
                disposition="none", reason="Explicit project and milestone."
            ),
        )


def counts(connect):
    with connect() as c:
        return (
            c.execute("SELECT count(*) FROM objects.objects").fetchone()[0],
            c.execute(
                "SELECT count(*) FROM objects.identity_runs WHERE status='completed'"
            ).fetchone()[0],
            c.execute("SELECT status FROM evidence.route_outbox ORDER BY evidence_id").fetchall(),
        )


def test_two_sources_reuse_new_identity_write_state_and_replay(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = TwoSources()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.object_state_receipt
    before = counts(connection_factory)
    replay = runner.run(viewer, ids)
    assert replay.replayed and model.calls == 1
    assert counts(connection_factory) == before
    assert before[0:2] == (1, 2)


@pytest.mark.parametrize(
    "point", ["after_identity_checkpoint", "after_state_commit", "after_batch_receipt"]
)
def test_restart_after_accepted_checkpoint_does_not_duplicate_effects(
    connection_factory, tenant, point
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    seen = []

    def fault(where):
        if where == point and not seen:
            seen.append(where)
            raise RuntimeError("injected process failure")

    model = TwoSources()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG, fault=fault
    )
    with pytest.raises(RuntimeError, match="injected"):
        runner.run(viewer, ids)
    assert (
        app.evidence.claim_outbox(tenant, "ordinary", 8, datetime.now(UTC) + timedelta(minutes=1))
        == ()
    )
    outcome = runner.run(viewer, ids)
    assert outcome.acknowledged
    assert counts(connection_factory)[0:2] == (1, 2)
    assert model.calls == (2 if point == "after_identity_checkpoint" else 1)


@pytest.mark.parametrize("search_first", [True, False])
def test_actual_search_is_shared_with_identity_and_state_and_not_repeated(
    connection_factory, tenant, search_first
):
    from fyralis.semantic_loop import InlineSearchQuestions
    from tests.retrieval.conftest import commit_evidence

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, a continuing recovery engine project; "
            "use the earlier delivery decision.",
        ),
    )
    commit_evidence(
        app.evidence,
        tenant,
        source="archive",
        item="milestone",
        content="The delivery decision for Project Lantern sets the milestone to August 7.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    real_search = app.retrieval.search
    searches = []

    def search(*args):
        result = real_search(*args)
        searches.append(result)
        return result

    app.retrieval.search = search

    class SearchModel:
        calls = 0

        def reconcile_identity_batch(
            self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
        ):
            self.calls += 1
            initial = reconciliation_request(request, identity_pending=True)
            assert all("August 7" not in e.content for e in initial.evidence)
            lookup_batch(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )

            def apply():
                result = apply_batch(
                    IdentityBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [
                                    {
                                        "source": "S1",
                                        "decisions": {
                                            "proposals": [
                                                decision(
                                                    "create",
                                                    "Project Lantern",
                                                    initial.evidence[0].content,
                                                )
                                            ]
                                        },
                                    }
                                ]
                            }
                        )
                    )
                )
                assert result["state_ready"], result

            if not search_first:
                apply()
            result = execute_search(
                InlineSearchQuestions(questions=("Project Lantern delivery milestone",))
            )
            assert any("August 7" in e.content for e in result.search.results.visible_evidence), (
                result.model_dump(mode="json")
            )
            if search_first:
                apply()
            turn = reconciliation_request(current_turn())
            historical = next(e.handle for e in turn.evidence if "August 7" in e.content)
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=turn.objects[0].object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="What is the delivery milestone?",
                                statement="Project Lantern's delivery milestone is August 7.",
                                admission_path="direct_durable",
                                consequence="Sets the delivery milestone.",
                                basis_evidence_handles=(*turn.trigger_evidence_handles, historical),
                            ),
                        ),
                    ),
                ),
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="The decision resolves the milestone."
                ),
            )

    model = SearchModel()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    result = runner.run(viewer, ids)
    assert result.batch.terminal_outcome.searches == 1
    assert result.batch.terminal_outcome.object_state_receipt
    assert runner.run(viewer, ids).replayed
    assert len(searches) == model.calls == 1


def test_search_receipt_survives_provider_failure_before_identity_acceptance(
    connection_factory, tenant
):
    from fyralis.semantic_loop import InlineSearchQuestions
    from tests.retrieval.conftest import commit_evidence

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    commit_evidence(
        app.evidence,
        tenant,
        source="archive",
        item="basis",
        content="Project Lantern must preserve cancellation epoch ordering.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )

    class Interrupted(TwoSources):
        started = False

        def reconcile_identity_batch(
            self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
        ):
            if not self.started:
                self.started = True
                execute_search(
                    InlineSearchQuestions(
                        questions=("Project Lantern cancellation epoch ordering",)
                    )
                )
                raise TimeoutError("provider timeout")
            assert len(request.search_results) == 1
            assert request.remaining_search_rounds == CONFIG.max_search_rounds - 1
            with pytest.raises(ValueError, match="duplicate"):
                execute_search(
                    InlineSearchQuestions(
                        questions=("Project Lantern cancellation epoch ordering",)
                    )
                )
            return super().reconcile_identity_batch(
                request, sources, execute_search, apply_batch, lookup_batch, current_turn
            )

    model = Interrupted()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    with pytest.raises(TimeoutError):
        runner.run(viewer, ids)
    app.retrieval.search = lambda *_: pytest.fail("restart must not rerank prior Search")
    result = runner.run(viewer, ids)
    assert result.acknowledged and result.batch.terminal_outcome.searches == 1


@pytest.mark.parametrize("failure", ["forged_target", "unknown_source", "concurrent_registry"])
def test_invalid_identity_and_concurrent_writes_cannot_enter_shared_state(
    connection_factory, tenant, failure
):
    from tests.retrieval.conftest import register_object

    app, ids, viewer = staged(
        connection_factory, tenant, ("Project Lantern's delivery milestone is August 7.",)
    )

    class Reject:
        def reconcile_identity_batch(
            self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
        ):
            if failure == "concurrent_registry":
                register_object(app.objects, tenant, "Unrelated", "outside-shared")
            proposal = decision(
                "match",
                "Project Lantern",
                reconciliation_request(request, identity_pending=True).evidence[0].content,
                ("forged-object",),
            )
            supplied = {
                "sources": [
                    {
                        "source": "S9" if failure == "unknown_source" else "S1",
                        "decisions": {"proposals": [proposal]},
                    }
                ]
            }
            if failure == "unknown_source":
                with pytest.raises(ValueError, match="issued"):
                    apply_batch(IdentityBatchDecisions.model_validate_json(json.dumps(supplied)))
            else:
                result = apply_batch(
                    IdentityBatchDecisions.model_validate_json(json.dumps(supplied))
                )
                assert result["status"] == "rejected", result
                assert not result["state_ready"]
            raise RuntimeError("leave rejected receipt for review")

    with pytest.raises(RuntimeError, match="leave rejected"):
        SharedIdentityBatchRunner(
            app, SharedIdentitySessions(connection_factory), Reject(), CONFIG
        ).run(viewer, ids)
    assert counts(connection_factory)[1] == 0
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.runs").fetchone()[0] == 0


def test_changed_source_order_is_not_a_new_batch(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = TwoSources()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    runner.run(viewer, ids)
    with pytest.raises(ValueError):
        runner.run(viewer, tuple(reversed(ids)))
    assert model.calls == 1


def test_real_prior_state_is_selected_and_only_changed_question_is_revised(
    connection_factory, tenant
):
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery engine project; "
            "acceptance requires zero data loss.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )

    class Initial(TwoSources):
        def reconcile_identity_batch(
            self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
        ):
            output = super().reconcile_identity_batch(
                request, sources, execute_search, apply_batch, lookup_batch, current_turn
            )
            target = output.objects[0]
            gate = ReconciledBelief(
                belief=None,
                topic="What is the acceptance requirement?",
                statement="Project Lantern requires zero data loss for acceptance.",
                admission_path="direct_durable",
                consequence="Governs project acceptance.",
                basis_evidence_handles=request.context.trigger.evidence_handles,
            )
            return output.model_copy(
                update={
                    "objects": (target.model_copy(update={"beliefs": (*target.beliefs, gate)}),)
                }
            )

    SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), Initial(), CONFIG
    ).run(viewer, ids)
    change = candidate(
        tenant,
        "decisions",
        "changed-date",
        "1",
        order=1,
        content="Project Lantern's delivery milestone is now August 9, replacing August 7.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    changed_id = app.evidence.append_for_identity(change, "held:change").evidence.evidence_id

    class Revision:
        def reconcile_identity_batch(
            self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
        ):
            existing = next(c for c in sources[0]["candidates"] if c["name"] == "Project Lantern")
            text = reconciliation_request(request, identity_pending=True).evidence[0].content
            result = apply_batch(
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
                                                text,
                                                (existing["object_id"],),
                                            )
                                        ]
                                    },
                                }
                            ]
                        }
                    )
                )
            )
            assert result["state_ready"], result
            turn = reconciliation_request(current_turn())
            target = turn.objects[0]
            assert len(target.beliefs) == 2
            old = next(b for b in target.beliefs if "August 7" in b.statement)
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=old.belief,
                                topic=None,
                                statement="Project Lantern's delivery milestone is August 9.",
                                admission_path="direct_durable",
                                consequence="Changes the project's delivery milestone.",
                                basis_evidence_handles=turn.trigger_evidence_handles,
                            ),
                        ),
                    ),
                ),
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Explicit milestone replacement."
                ),
            )

    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), Revision(), CONFIG
    )
    result = runner.run(viewer, (changed_id,))
    replay = runner.run(viewer, (changed_id,))
    assert replay.batch == result.batch
    assert result.batch.terminal_outcome.object_state_receipt.updates[0].state_version == 2
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("verify-revision"),
            trigger_evidence_id=changed_id,
        ),
    )
    object_id = result.batch.terminal_outcome.object_state_receipt.updates[0].object_id
    state = app.object_states.load(tenant, viewer, context.snapshot, (object_id,))
    assert any("zero data loss" in e.statement for e in state.targets[0].current.active_entries)
    assert any("August 9" in e.statement for e in state.targets[0].current.active_entries)


@pytest.mark.parametrize("collision", [False, True])
def test_shared_full_name_lookup_refreshes_for_earlier_source(
    connection_factory, tenant, collision
):
    """Tidal-like short/full name case; no source identity or alias is inferred by lookup."""
    texts = (
        (
            "Start Project Lantern, our continuing recovery engine project.",
            "Lantern's delivery milestone is August 7.",
            "Project Lantern is the full name used in Jira.",
        )
        if collision
        else (
            "Lantern's delivery milestone is August 7.",
            "Project Lantern is the full name used in Jira.",
        )
    )
    app, ids, viewer = staged(connection_factory, tenant, texts)

    class SharedLookup:
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {"sources": [{"source": f"S{len(texts)}", "names": ["Project Lantern"]}]}
                    )
                )
            )
            if collision:
                # The lookup above saw no Objects. Accept an earlier creation afterwards.
                p = decision("create", "Project Lantern", texts[0])
                first = apply(
                    IdentityBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [{"source": "S1", "decisions": {"proposals": [p]}}],
                                "finish": False,
                            }
                        )
                    )
                )
                assert first["accepted"] == ["S1"]
            ref = "S2" if collision else "S1"
            p = decision("create", "Lantern", texts[1 if collision else 0])
            # Name resolution is an explicit model proposal, never an automatic alias merge.
            result = apply(
                IdentityBatchDecisions.model_validate_json(
                    json.dumps(
                        {
                            "sources": [{"source": ref, "decisions": {"proposals": [p]}}],
                            "finish": False,
                        }
                    )
                )
            )
            if collision:
                assert result["status"] == "rejected"
                assert "shared lookup found candidates" in result["error"]
                assert result["candidates"][0]["name"] == "Project Lantern"
                found = lookup(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps({"sources": [{"source": ref, "names": ["Project Lantern"]}]})
                    )
                )
                p = decision(
                    "match",
                    "Lantern",
                    texts[1],
                    (found["sources"][0]["candidates"][0]["object_id"],),
                )
                result = apply(
                    IdentityBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [{"source": ref, "decisions": {"proposals": [p]}}],
                                "finish": True,
                            }
                        )
                    )
                )
                assert result["state_ready"]
            else:
                assert result["status"] == "accepted"
                apply(IdentityBatchDecisions(sources=(), finish=True))
            return BeliefReconciliationOutput(
                objects=(),
                no_change_evidence_handles=reconciliation_request(
                    current()
                ).trigger_evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity lookup regression only."
                ),
            )

    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), SharedLookup(), CONFIG
    )
    assert runner.run(viewer, ids).acknowledged
    assert counts(connection_factory)[:2] == (1, len(texts))


@pytest.mark.parametrize("failure", [None, "unissued", "bad_quote"])
def test_later_batch_source_can_ground_earlier_short_name_without_search(
    connection_factory, tenant, failure
):
    texts = (
        "Aster's retry callback is the failing customer case.",
        "Customer: Aster Robotics. The case is their retry callback.",
    )
    app, ids, viewer = staged(connection_factory, tenant, texts)
    app.retrieval.search = lambda *_: pytest.fail("already issued source needs no Search")

    class BatchSupport:
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S2", "names": ["Aster Robotics"]}]})
                )
            )
            p = decision("create", "Aster", texts[0])
            p.update(
                name="Aster Robotics",
                kind="organization",
                support=[
                    {
                        "evidence_id": str(ids[1]) if failure != "unissued" else "ev_not_issued",
                        "quote": "Customer: Aster Robotics."
                        if failure != "bad_quote"
                        else "Customer: Another Company.",
                    }
                ],
            )
            second = decision("match", "Aster Robotics", texts[1], ("S1/N1",))
            result = apply(
                IdentityBatchDecisions.model_validate_json(
                    json.dumps(
                        {
                            "sources": [
                                {"source": "S1", "decisions": {"proposals": [p]}},
                                {"source": "S2", "decisions": {"proposals": [second]}},
                            ],
                            "finish": True,
                        }
                    )
                )
            )
            if failure:
                assert result["status"] == "rejected", result
                assert result["accepted"] == [] and not result["state_ready"]
                raise RuntimeError("expected rejection")
            assert result["state_ready"], result
            return BeliefReconciliationOutput(
                objects=(),
                no_change_evidence_handles=reconciliation_request(
                    current()
                ).trigger_evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity support qualification only."
                ),
            )

    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), BatchSupport(), CONFIG
    )
    if failure:
        with pytest.raises(RuntimeError, match="expected rejection"):
            runner.run(viewer, ids)
        assert counts(connection_factory)[:2] == (0, 0)
    else:
        assert runner.run(viewer, ids).acknowledged
        assert counts(connection_factory)[:2] == (1, 2)
        assert runner.run(viewer, ids).replayed
        with connection_factory() as c:
            outputs = [
                r[0]
                for r in c.execute(
                    "SELECT output_json FROM objects.identity_runs WHERE status='completed'"
                )
            ]
        assert any(
            str(ids[1]) == s["evidence_id"]
            for o in outputs
            for p in o["proposals"]
            for s in p["support"]
        )


def test_shared_batch_canonicalizes_tied_routes_and_replays(connection_factory, tenant):
    app, _ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern is our continuing recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.route_outbox SET created_at = %s", (datetime(2026, 1, 1, tzinfo=UTC),)
        )
        canonical = tuple(
            row[0]
            for row in connection.execute(
                "SELECT evidence_id FROM evidence.route_outbox ORDER BY created_at, event_id"
            )
        )
    submitted = tuple(reversed(canonical))
    model = TwoSources()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    result = runner.run(viewer, submitted)
    assert tuple(member.evidence_id for member in result.batch.members) == canonical
    assert result.acknowledged
    assert runner.run(viewer, submitted).replayed
    assert model.calls == 1
