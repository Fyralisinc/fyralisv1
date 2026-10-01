"""Real PostgreSQL batch/identity/Search/State seam, with deterministic model decisions."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigationAssessment,
    ReconciledBelief,
    ReconciledObject,
    reconciliation_request,
)
from fyralis.semantic_loop.errors import ToolRejection
from tests.evidence.conftest import candidate
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, counts, decision, staged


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
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.config.retrieval_version == app.config.retrieval_version
    assert runner.config.retrieval_version.endswith(":state-ranking-structural-v2")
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
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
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
    search_requests = []

    def search(*args):
        search_requests.append(args[2])
        result = real_search(*args)
        searches.append(result)
        return result

    app.retrieval.search = search
    preparations = []
    prepare = app.semantic_loop._preview_identity_state

    def counted_prepare(request):
        preparations.append(request)
        return prepare(request)

    app.semantic_loop._preview_identity_state = counted_prepare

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
            before_search = len(preparations)
            result = execute_search(
                InlineSearchQuestions(
                    questions=("Project Lantern delivery milestone",), breadth="focused"
                )
            )
            assert len(preparations) == before_search  # No State read for dedup bookkeeping.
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
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.batch.terminal_outcome.searches == 1
    assert search_requests[0].delivery_breadth == "focused"
    assert search_requests[0].budget.max_results == 8
    assert search_requests[0].budget.max_characters == 8_000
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
            with pytest.raises(ToolRejection, match="already searched"):
                execute_search(
                    InlineSearchQuestions(
                        questions=("Project Lantern cancellation epoch ordering",)
                    )
                )
            return super().reconcile_identity_batch(
                request, sources, execute_search, apply_batch, lookup_batch, current_turn
            )

    model = Interrupted()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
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
        SharedIdentityBatchRunner(app, Reject(), CONFIG).run(viewer, ids)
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
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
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

    SharedIdentityBatchRunner(app, Initial(), CONFIG).run(viewer, ids)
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
            assert sources[0]["candidates"] == []
            found = lookup_batch(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )["sources"][0]["candidates"]
            existing = next(c for c in found if c["name"] == "Project Lantern")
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

    runner = SharedIdentityBatchRunner(app, Revision(), CONFIG)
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
                assert "novelty lookup found candidates" in result["error"]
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

    runner = SharedIdentityBatchRunner(app, SharedLookup(), CONFIG)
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
            if failure == "unissued":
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

    runner = SharedIdentityBatchRunner(app, BatchSupport(), CONFIG)
    if failure == "unissued":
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
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, submitted)
    assert tuple(member.evidence_id for member in result.batch.members) == canonical
    assert result.acknowledged
    assert runner.run(viewer, submitted).replayed
    assert model.calls == 1


def test_unpublished_state_checkpoint_survives_batch_restart(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    checkpoint = {
        "payload": {"source_reviews": []},
        "feedback": {"settled": False, "admission_errors": ["ambiguous_object[bridge]"]},
    }

    class Recovering(TwoSources):
        supports_state_checkpoint = True
        interrupted = False

        def reconcile_identity_batch(
            self,
            request,
            sources,
            search,
            apply,
            lookup,
            current,
            *,
            state_checkpoint,
            restored_state,
        ):
            if not self.interrupted:
                assert restored_state is None
                state_checkpoint(checkpoint)
                self.interrupted = True
                raise RuntimeError("checkpoint interruption")
            assert restored_state == checkpoint
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current
            )

    model = Recovering()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    with pytest.raises(RuntimeError, match="checkpoint interruption"):
        runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged


def test_creation_performs_missing_novelty_lookup_without_model_roundtrip(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )

    class NoLookup(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            # Existing fixture requests a lookup; deliberately omit it to exercise host preparation.
            return super().reconcile_identity_batch(
                request, sources, search, apply, lambda _: {}, current
            )

    result = SharedIdentityBatchRunner(app, NoLookup(), CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert counts(connection_factory)[0] == 1


def test_frozen_bootstrap_is_reused_but_identity_refreshes_it(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    prepare = app.semantic_loop.prepare_identity_context
    preview = app.semantic_loop._preview_identity_state
    reads = []

    def counted_preview(request):
        reads.append(request.context.snapshot)
        return preview(request)

    def checked_prepare(request):
        before = len(reads)
        context = prepare(request)
        prepared, turn = context.request, context.turn
        assert len(reads) == before + 1
        assert {
            entry.entry for owner in turn.object_local_states for entry in owner.entries
        } <= set(prepared.retained_state_entry_handles)
        return context

    app.semantic_loop._preview_identity_state = counted_preview
    app.semantic_loop.prepare_identity_context = checked_prepare
    bootstrap = app.retrieval.bootstrap
    selections = []

    def traced_bootstrap(*args, **kwargs):
        value = bootstrap(*args, **kwargs)
        selections.append(value.snapshot)
        return value

    app.retrieval.bootstrap = traced_bootstrap

    class RepeatedReads(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            assert len(selections) == 1  # Initial selection is reused at conversation start.
            first = turn()
            assert turn() == first
            assert len(selections) == 1
            result = super().reconcile_identity_batch(request, sources, search, apply, lookup, turn)
            updated = turn()
            assert turn() == updated
            assert len(selections) == 2
            assert selections[0] != selections[1]
            return result

    result = SharedIdentityBatchRunner(app, RepeatedReads(), CONFIG).run(viewer, ids)
    assert result.acknowledged


def test_cached_batch_context_rejects_document_revocation(connection_factory, tenant):
    from fyralis.connectors import normalize_document
    from fyralis.foundation import SourceInstanceId
    from fyralis.retrieval import RetrievalStaleSnapshot
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, ids, viewer = staged(connection_factory, tenant, ("Project Lantern is being planned.",))
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))),
        "initial-doc",
    )

    class RevokedReader:
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            turn()  # Exercise the cached selection before access changes.
            ledger.append_document_entitlement(
                tenant,
                SourceInstanceId("knowledge-docs"),
                "annual-plan",
                _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                "revoke-during-conversation",
            )
            with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
                turn()
            raise RuntimeError("revocation verified")

    with pytest.raises(RuntimeError, match="revocation verified"):
        SharedIdentityBatchRunner(app, RevokedReader(), CONFIG).run(viewer, ids)


def test_shared_lookup_pages_past_128_and_replay_preserves_issued_candidates(
    connection_factory, tenant
):
    from fyralis.objects import ObjectKind, RegisterObjectRequest

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery engine project."
            + " Consult the Candidate roster.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    seed = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Candidate", kind=ObjectKind.PROJECT
        ),
        "candidate-seed",
    ).object
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.objects "
            "(tenant_id,object_id,object_kind,canonical_name,normalized_name,object_version,"
            "created_at,created_registry_version) "
            "SELECT tenant_id,'candidate-' || n,object_kind,'Candidate ' || n,'candidate ' || n,"
            "object_version,created_at,created_registry_version "
            "FROM objects.objects CROSS JOIN generate_series(1,150) n "
            "WHERE tenant_id=%s AND object_id=%s",
            (tenant, seed.object_id),
        )

    class Paged(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            query = IdentityBatchLookup.model_validate_json(
                json.dumps({"sources": [{"source": "S1", "names": ["Candidate"]}]})
            )
            seen = {c["object_id"] for c in sources[0]["candidates"]}
            assert not seen
            assert sources[0]["candidate_coverage_complete"] is False
            pages = ((64, True), (64, True), (23, False))
            for expected, more in pages:
                page = lookup(query)["sources"][0]
                identifiers = {c["object_id"] for c in page["candidates"]}
                assert len(identifiers) == expected
                assert not identifiers & seen
                seen.update(identifiers)
                assert page["more_candidates_available"] is more
                assert bool(page["checked_candidate_names"]) is not more
            assert len(seen) == 151
            with connection_factory() as connection:
                recovery = connection.execute(
                    "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions "
                    "WHERE tenant_id=%s",
                    (tenant,),
                ).fetchone()[0]
            assert set(recovery["lookup_seen"]["S1"]) == seen
            assert seen <= set(recovery["issued"])
            # Source S1's exhausted pages cannot hide candidates from source S2.
            other = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S2", "names": ["Candidate"]}]})
                )
            )["sources"][0]
            other_ids = {c["object_id"] for c in other["candidates"]}
            assert len(other_ids) == 64
            assert other_ids <= seen
            assert sources[1]["candidates"] == []
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current
            )

    model = Paged()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1
