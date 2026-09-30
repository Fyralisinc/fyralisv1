"""Captured handoff failures through the production PostgreSQL batch coordinator."""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import IdentityBatchDecisions
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, counts, decision, staged


def batch(rows=(), **kwargs):
    return IdentityBatchDecisions.model_validate_json(json.dumps({"sources": list(rows), **kwargs}))


def test_identity_support_resolves_only_issued_search_evidence_handles() -> None:
    from types import SimpleNamespace

    from fyralis.app.shared_identity_batch import _BatchSession
    from fyralis.foundation import EvidenceId, HandleKind, TenantId
    from fyralis.objects import IdentityModelOutput
    from fyralis.providers import IdentityWireBatchDecisions
    from fyralis.retrieval import make_run_handle
    from tests.support.providers_native_belief_search import native_turn

    session = object.__new__(_BatchSession)
    session.tenant = TenantId("tenant-support-test")
    session.snapshot = native_turn().context.snapshot
    session.refs = {"S1": EvidenceId("ev_trigger")}
    session.issued_evidence = set()
    session.searches = [
        SimpleNamespace(replay=SimpleNamespace(evidence_ids=(EvidenceId("ev_search"),)))
    ]
    issued = make_run_handle(
        session.tenant, session.snapshot, HandleKind.EVIDENCE, "ev_search"
    ).token
    unissued = make_run_handle(
        session.tenant, session.snapshot, HandleKind.EVIDENCE, "ev_unissued"
    ).token

    def proposal(evidence_id: str) -> dict:
        return {
            **decision("create", "Project Lantern", "Project Lantern"),
            "support": [{"evidence_id": evidence_id, "quote": "Project Lantern"}],
        }

    canonical = batch([{"source": "S1", "decisions": {"proposals": [proposal(issued)]}}])
    resolved = session._resolve_issued_identity_support(canonical)
    assert resolved.sources[0].decisions.proposals[0].support[0].evidence_id == "ev_search"
    assert canonical.sources[0].decisions.proposals[0].support[0].evidence_id == issued

    wire = IdentityWireBatchDecisions.model_validate_json(
        json.dumps(
            {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {
                            "proposals": [
                                {
                                    **{k: v for k, v in proposal(issued).items() if k != "mention"},
                                    "decision_key": "I1",
                                    "subject": "Project Lantern",
                                    "support": [{"evidence_id": issued}],
                                }
                            ]
                        },
                    }
                ],
            }
        )
    )
    assert (
        session._resolve_issued_identity_support(wire)
        .sources[0]
        .decisions.proposals[0]
        .support[0]
        .evidence_id
        == "ev_search"
    )
    correction = IdentityModelOutput.model_validate_json(
        json.dumps(
            {
                "proposals": [proposal(issued)],
            }
        )
    )
    assert (
        session._resolve_issued_identity_support(correction).proposals[0].support[0].evidence_id
        == "ev_search"
    )
    unknown = batch([{"source": "S1", "decisions": {"proposals": [proposal(unissued)]}}])
    assert session._resolve_issued_identity_support(unknown) is unknown


@pytest.mark.parametrize("withdraw", [False, True])
def test_rejected_work_cannot_be_omitted_and_accepted_prefix_survives(
    connection_factory, tenant, withdraw
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )

    class Model(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            # Use ordinary production creation/State machinery after exercising rejection.
            def intercepted(value):
                rows = value.model_dump(mode="json")["sources"]
                bad = json.loads(json.dumps(rows))
                bad[1]["decisions"]["proposals"][0]["mention"]["quote"] = "not in source"
                result = apply(batch(bad))
                assert result["status"] == "rejected" and result["accepted"] == ["S1"]
                assert apply(batch())["status"] == "rejected"
                assert (
                    apply(batch([{"source": "S2", "decisions": {"proposals": []}}]))["status"]
                    == "rejected"
                )
                if withdraw:
                    result = apply(
                        batch(
                            [
                                {
                                    "source": "S2",
                                    "decisions": {"proposals": []},
                                    "withdrawal_reason": "Unsupported locator.",
                                }
                            ]
                        )
                    )
                    assert result["withdrawals"]["S2"]
                    return result
                return apply(batch([rows[1]]))

            return super().reconcile_identity_batch(
                request, sources, search, intercepted, lookup, turn
            )

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    before = counts(connection_factory)
    assert runner.run(viewer, ids).replayed
    assert counts(connection_factory) == before


def test_restart_preserves_rejection_and_pending_later_sources(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
            "The calendar has no identity decisions.",
        ),
    )

    class Interrupted(Exception):
        pass

    class Model(TwoSources):
        attempts = 0

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            self.attempts += 1
            if self.attempts == 1:
                bad = decision("match", "Project Lantern", "absent", ("unknown",))
                apply(
                    batch(
                        [
                            {"source": "S1", "decisions": {"proposals": [bad]}},
                            {"source": "S2", "decisions": {"proposals": [bad]}},
                        ]
                    )
                )
                raise AssertionError("fault must interrupt")
            assert sources[0]["pending_decisions"] and sources[1]["pending_decisions"]
            assert apply(batch())["status"] == "rejected"
            # Explicit withdrawals are recorded separately; never invented bindings.
            result = apply(
                batch(
                    [
                        {
                            "source": ref,
                            "decisions": {"proposals": []},
                            "withdrawal_reason": "Test abandons unsupported targets.",
                        }
                        for ref in ("S1", "S2")
                    ]
                )
            )
            assert result["state_ready"] and result["withdrawals"].keys() == {"S1", "S2"}
            raise RuntimeError("recovered withdrawal proof complete")

    hit = []

    def fault(where):
        if where == "after_identity_rejection" and not hit:
            hit.append(where)
            raise Interrupted()

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    with pytest.raises(Interrupted):
        runner.run(viewer, ids)
    with pytest.raises(RuntimeError, match="recovered withdrawal proof complete"):
        runner.run(viewer, ids)
    assert counts(connection_factory)[1] == 3
    assert model.attempts == 2


def test_ambiguous_locator_is_rejected_before_commit_then_corrected(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern handles storage; Project Lantern's delivery milestone is August 7.",
        ),
    )

    class Model(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            def intercepted(value):
                rows = value.model_dump(mode="json")["sources"]
                result = apply(value)
                assert result["status"] == "rejected" and result["unfinished_source"] == "S2"
                assert result["unanchored_mentions"][0]["reason"] == "ambiguous_location"
                assert len(result["unanchored_mentions"][0]["locations"]) == 2
                assert counts(connection_factory)[1] == 1
                rows[1]["decisions"]["proposals"][0]["mention"]["quote"] = (
                    "Project Lantern's delivery milestone is August 7."
                )
                return apply(batch([rows[1]]))

            return super().reconcile_identity_batch(
                request, sources, search, intercepted, lookup, turn
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed


@pytest.mark.parametrize("issued", [True, False])
def test_candidate_looked_up_in_other_source_is_available_across_batch(
    connection_factory, tenant, issued
):
    from fyralis.providers import IdentityBatchLookup
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.retrieval.conftest import register_object

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "The recovery work is ready.",
            "Project Lantern owns the recovery work." if issued else "No further identity detail.",
        ),
    )
    obj = register_object(app.objects, tenant, "Project Lantern", "known-project")

    class Model:
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            assert not sources[0]["candidates"]
            assert not sources[1]["candidates"]
            if issued:
                found = lookup(
                    IdentityBatchLookup.model_validate_json(
                        json.dumps({"sources": [{"source": "S2", "names": ["Project Lantern"]}]})
                    )
                )["sources"][0]["candidates"]
                assert str(obj.object_id) in {candidate["object_id"] for candidate in found}
            proposal = decision(
                "match", "recovery work", "The recovery work is ready.", (str(obj.object_id),)
            )
            if issued:
                proposal["support"] = [
                    {"evidence_id": str(ids[1]), "quote": "Project Lantern owns the recovery work."}
                ]
            result = apply(batch([{"source": "S1", "decisions": {"proposals": [proposal]}}]))
            assert result["state_ready"] is issued
            if not issued:
                assert "not issued" in result["error"]
                raise RuntimeError("negative control retained")
            # The cross-source extension is availability, never a novelty lookup.
            with connection_factory() as c:
                rows = c.execute(
                    "SELECT request_json->'context' FROM objects.identity_runs "
                    "WHERE status='completed'"
                ).fetchall()
                assert all(not row[0].get("checked_candidate_names") for row in rows)
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                objects=(),
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Only identity established."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    if issued:
        assert runner.run(viewer, ids).acknowledged
        assert runner.run(viewer, ids).replayed
    else:
        with pytest.raises(RuntimeError, match="negative control"):
            runner.run(viewer, ids)


def test_actual_mcp_batch_rejection_and_correction_preserve_prefix(connection_factory, tenant):
    import asyncio

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )

    class Model(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            def via_mcp(value):
                with CodexSearchMcpServer(
                    search, identity_batch_tools={"apply": apply, "lookup": lookup}
                ) as server:

                    async def invoke():
                        async with (
                            httpx2.AsyncClient(
                                headers={"Authorization": f"Bearer {server.token}"}
                            ) as client,
                            streamable_http_client(server.url, http_client=client) as streams,
                            ClientSession(*streams) as session,
                        ):
                            await session.initialize()
                            rows = value.model_dump(mode="json")["sources"]
                            for row in rows:
                                for index, proposal in enumerate(row["decisions"]["proposals"], 1):
                                    proposal["subject"] = proposal.pop("mention")["text"]
                                    proposal["decision_key"] = f"I{index}"
                                    proposal["support"] = [
                                        {"evidence_id": item["evidence_id"]}
                                        for item in proposal["support"]
                                    ]
                            bad = json.loads(json.dumps(rows))
                            bad[1]["decisions"]["proposals"][0]["targets"] = ["S9/N1"]
                            rejected = await session.call_tool(
                                "apply_identity_decisions",
                                {"batch": {"sources": bad, "finish": True}},
                            )
                            assert (
                                not rejected.is_error
                                and rejected.structured_content["status"] == "rejected"
                            )
                            assert rejected.structured_content["accepted"] == ["S1"]
                            omitted = await session.call_tool(
                                "apply_identity_decisions",
                                {"batch": {"sources": [], "finish": True}},
                            )
                            assert omitted.structured_content["status"] == "rejected"
                            corrected = await session.call_tool(
                                "apply_identity_decisions",
                                {"batch": {"sources": [rows[1]], "finish": True}},
                            )
                            return corrected.structured_content

                    return asyncio.run(invoke())

            return super().reconcile_identity_batch(request, sources, search, via_mcp, lookup, turn)

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed and model.calls == 1


@pytest.mark.parametrize("withdraw", [False, True])
def test_nonempty_retry_cannot_silently_drop_pending_mentions(connection_factory, tenant, withdraw):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project.",
            "Project Lantern's delivery milestone is August 7. The reviewer is unnamed.",
        ),
    )

    class Model(TwoSources):
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            def intercepted(value):
                rows = value.model_dump(mode="json")["sources"]
                extra = decision("unresolved", "reviewer", "The reviewer is unnamed.")
                rows[1]["decisions"]["proposals"].append(extra)
                rows[1]["decisions"]["proposals"][0]["targets"] = ["not-issued"]
                assert apply(batch(rows))["status"] == "rejected"
                correction = value.model_dump(mode="json")["sources"][1]
                # A valid nonempty subset was the live loss: dropping the other proposed mention.
                result = apply(batch([correction]))
                assert (
                    result["status"] == "rejected"
                    and "omitted previously submitted" in result["error"]
                )
                if withdraw:
                    correction["withdrawal_reason"] = (
                        "The generic reviewer is not a durable identity; withdraw that proposal."
                    )
                else:
                    correction["decisions"]["proposals"].append(extra)
                return apply(batch([correction]))

            return super().reconcile_identity_batch(
                request, sources, search, intercepted, lookup, turn
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed


def test_initial_identity_context_is_issued_support_without_search(connection_factory, tenant):
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.evidence.conftest import candidate
    from tests.retrieval.conftest import register_object

    app, _, viewer = staged(connection_factory, tenant, ())
    obj = register_object(app.objects, tenant, "Project Lantern", "context-project")
    attrs = (
        ("native_signal_type", "architecture_decisions.adr.decision"),
        ("source_container", "shared-ticket"),
    )
    old = app.evidence.append(
        candidate(
            tenant,
            "decisions",
            "old-ticket",
            "1",
            order=1,
            content="Project Lantern owns this harness fix.",
        ).model_copy(update={"attributes": attrs}),
        "old-ticket",
    ).evidence
    current = app.evidence.append_for_identity(
        candidate(
            tenant,
            "decisions",
            "update-ticket",
            "1",
            order=1,
            content="Project Lantern harness fix is Done.",
        ).model_copy(update={"attributes": attrs}),
        "current-ticket",
    ).evidence

    class Model:
        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            assert str(old.evidence_id) in {s["evidence_id"] for s in sources[0]["context"]}
            proposal = decision(
                "match",
                "Project Lantern",
                "Project Lantern harness fix is Done.",
                (str(obj.object_id),),
            )
            proposal["support"] = [
                {
                    "evidence_id": str(old.evidence_id),
                    "quote": "Project Lantern owns this harness fix.",
                }
            ]
            result = apply(batch([{"source": "S1", "decisions": {"proposals": [proposal]}}]))
            assert result["state_ready"], result
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity seam proof."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, (current.evidence_id,)).acknowledged
    assert runner.run(viewer, (current.evidence_id,)).replayed
