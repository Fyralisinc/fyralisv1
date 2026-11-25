"""Captured handoff failures through the production PostgreSQL batch coordinator."""

import json

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import (
    IdentityBatchDecisions,
    IdentityBatchLookup,
    IdentityWireBatchDecisions,
)
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, counts, decision, staged


def batch(rows=(), **kwargs):
    return IdentityBatchDecisions.model_validate_json(json.dumps({"sources": list(rows), **kwargs}))


def wire_batch(rows=(), **kwargs):
    return IdentityWireBatchDecisions.model_validate_json(
        json.dumps({"sources": list(rows), **kwargs})
    )


def test_selector_wire_locates_repeated_mentions_and_preserves_pending_occurrence(
    connection_factory, tenant, monkeypatch
):
    from fyralis.objects import ObjectKind, identity_service
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.retrieval.conftest import register_object

    content = "Jessica Payne opened the review. Jessica Payne approved the follow-up."
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    obj = register_object(
        app.objects, tenant, "Jessica Payne", "jessica-person", kind=ObjectKind.PERSON
    )
    monkeypatch.setattr(
        identity_service,
        "identity_candidate_names",
        lambda _: pytest.fail("selector path must not enumerate broad lexical candidates"),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            card = sources[0]
            assert "candidate_choices" not in card
            assert "prepared_mentions" not in card
            assert "candidates" not in card
            assert card["initial_exact_candidates"] == [
                {"selector": "S1/C1", "name": "Jessica Payne", "kind": "person"}
            ]
            assert card["initial_exact_lookup_complete"] is False
            choices = lookup(
                IdentityBatchLookup.model_validate_json(
                    '{"sources":[{"source":"S1","names":["Jessica Payne"]}]}'
                )
            )["sources"][0]["candidates"]
            assert len(choices) == 1
            assert "object_id" not in choices[0]
            assert set(choices[0]) == {"selector", "name", "kind"}
            assert choices[0]["selector"] == "S1/C1"

            def proposal(occurrence, target):
                return {
                    "action": "match",
                    "mention": {"text": "Jessica Payne", "occurrence": occurrence},
                    "targets": [target],
                    "local_id": None,
                    "name": None,
                    "kind": None,
                    "support": [],
                    "reason": "The named participant is the established person.",
                    "author_fallback": False,
                }

            bad = wire_batch(
                [{"source": "S1", "decisions": {"proposals": [proposal(1, str(obj.object_id))]}}]
            )
            result = apply(bad)
            assert result["status"] == "rejected" and "selector" in result["error"]
            wrong_source = wire_batch(
                [{"source": "S1", "decisions": {"proposals": [proposal(1, "S2/C1")]}}]
            )
            assert apply(wrong_source)["status"] == "rejected"
            assert result["pending_decisions"]["S1"]["proposals"][0]["mention"]["occurrence"] == 1
            skipped = wire_batch(
                [{"source": "S1", "decisions": {"proposals": [proposal(2, "S1/C1")]}}]
            )
            result = apply(skipped)
            assert result["status"] == "rejected" and "omitted" in result["error"]
            corrected = wire_batch(
                [
                    {
                        "source": "S1",
                        "decisions": {"proposals": [proposal(1, "S1/C1"), proposal(2, "S1/C1")]},
                    }
                ]
            )
            assert apply(corrected)["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity only."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    with connection_factory() as connection:
        starts = connection.execute(
            "SELECT mention_start FROM objects.evidence_binding_decisions "
            "WHERE tenant_id=%s ORDER BY mention_start",
            (str(tenant),),
        ).fetchall()
    assert [row[0] for row in starts] == [0, content.rfind("Jessica Payne")]
    assert runner.run(viewer, ids).replayed


def test_initial_exact_namesakes_are_candidates_not_automatic_bindings(connection_factory, tenant):
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.retrieval.conftest import register_object

    app, ids, viewer = staged(connection_factory, tenant, ("Jessica Payne joined the review.",))
    register_object(app.objects, tenant, "Jessica Payne", "namesake-one", kind=ObjectKind.PERSON)
    register_object(app.objects, tenant, "Jessica Payne", "namesake-two", kind=ObjectKind.PERSON)

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            cards = sources[0]["initial_exact_candidates"]
            assert len(cards) == 2
            assert {card["name"] for card in cards} == {"Jessica Payne"}
            assert len({card["selector"] for card in cards}) == 2
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Namesakes remain ambiguous."
                ),
            )

    assert SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids).acknowledged
    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]
    assert count == 0


def test_selector_occurrence_skips_substrings_inside_longer_source_tokens(
    connection_factory, tenant
):
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.retrieval.conftest import register_object

    content = "Morphos is mentioned before Morpho in this source."
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    register_object(app.objects, tenant, "Morpho", "morpho-org", kind=ObjectKind.ORGANIZATION)

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            choices = lookup(
                IdentityBatchLookup.model_validate_json(
                    '{"sources":[{"source":"S1","names":["Morpho"]}]}'
                )
            )["sources"][0]["candidates"]
            result = apply(
                wire_batch(
                    [
                        {
                            "source": "S1",
                            "decisions": {
                                "proposals": [
                                    {
                                        "action": "match",
                                        "mention": {"text": "Morpho", "occurrence": 1},
                                        "targets": [choices[0]["selector"]],
                                        "local_id": None,
                                        "name": None,
                                        "kind": None,
                                        "support": [],
                                        "reason": "The whole-token mention identifies the person.",
                                        "author_fallback": False,
                                    }
                                ]
                            },
                        }
                    ]
                )
            )
            assert result["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity only."
                ),
            )

    assert SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids).acknowledged
    with connection_factory() as connection:
        starts = connection.execute(
            "SELECT mention_start FROM objects.evidence_binding_decisions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    assert [row[0] for row in starts] == [content.rfind("Morpho")]


def test_native_shared_prompt_exposes_selector_schema_without_model_call(
    connection_factory, tenant
):
    from fyralis.providers import CodexCliConfig, CodexCliProvider

    app, ids, viewer = staged(
        connection_factory, tenant, ("Jessica Payne: Yeah, jet lag is no fun.",)
    )

    class Inspected(Exception):
        pass

    class Model(CodexCliProvider):
        supports_proposal_validation = False

        def _run_structured_stage(self, *, prompt, schema, **kwargs):
            assert "Identity decisions bind explicit source occurrences" in prompt
            assert "Select an issued S#/P# passage" in prompt
            assert "Initial exact candidates are incomplete hints" in prompt
            assert "a clear new introduction does not require a preliminary lookup" in prompt
            assert "Copy a short unique trigger quote" not in prompt
            # The terminal only selects a staged draft; authoring shape is issued
            # in the native submission schema embedded in the actual model prompt.
            native = json.loads(
                prompt.split("NATIVE_STAGE_SUBMISSION_SCHEMA_JSON_BEGIN\n")[1].split(
                    "\nNATIVE_STAGE_SUBMISSION_SCHEMA_JSON_END"
                )[0]
            )

            def definitions(value):
                if isinstance(value, dict):
                    yield value
                    for child in value.values():
                        yield from definitions(child)
                elif isinstance(value, list):
                    for child in value:
                        yield from definitions(child)

            identity = next(
                v for v in definitions(native) if v.get("title") == "IdentityWireBatchDecisions"
            )
            mention = next(
                v for v in definitions(native) if v.get("title") == "IdentityWireMention"
            )
            assert identity["title"] == "IdentityWireBatchDecisions"
            assert set(mention["properties"]) == {"text", "passage", "choice"}
            raise Inspected()

    with pytest.raises(Inspected):
        SharedIdentityBatchRunner(app, Model(CodexCliConfig()), CONFIG).run(viewer, ids)


def test_selector_wire_can_create_an_unprepared_lowercase_name(connection_factory, tenant):
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("quartz is our continuing migration project, owned by the platform team.",),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            assert "prepared_mentions" not in sources[0]
            assert "candidate_choices" not in sources[0]
            decision = {
                "action": "create",
                "mention": {"text": "quartz", "occurrence": 1},
                "targets": [],
                "local_id": "N1",
                "name": "quartz",
                "kind": "project",
                "support": [],
                "reason": "The source establishes an enduring project.",
                "author_fallback": False,
            }
            assert apply(wire_batch([{"source": "S1", "decisions": {"proposals": [decision]}}]))[
                "state_ready"
            ]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity only."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed


def test_selector_rejection_restarts_with_same_issued_choice_and_pending_occurrence(
    connection_factory, tenant
):
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.retrieval.conftest import register_object

    app, ids, viewer = staged(connection_factory, tenant, ("Jessica Payne joined the review.",))
    register_object(app.objects, tenant, "Jessica Payne", "restart-person", kind=ObjectKind.PERSON)

    class Interrupted(Exception):
        pass

    class Model:
        supports_identity_selectors = True
        attempts = 0

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, turn):
            self.attempts += 1
            assert "candidate_choices" not in sources[0]
            if self.attempts == 1:
                choices = lookup(
                    IdentityBatchLookup.model_validate_json(
                        '{"sources":[{"source":"S1","names":["Jessica Payne"]}]}'
                    )
                )["sources"][0]["candidates"]
                assert choices[0]["selector"] == "S1/C1"
            assert bool(sources[0]["pending_decisions"]) == (self.attempts == 2)
            proposal = {
                "action": "match",
                "mention": {"text": "Jessica Payne", "occurrence": 1},
                "targets": ["obj_unissued" if self.attempts == 1 else "S1/C1"],
                "local_id": None,
                "name": None,
                "kind": None,
                "support": [],
                "reason": "The same named participant remains in the source.",
                "author_fallback": False,
            }
            result = apply(wire_batch([{"source": "S1", "decisions": {"proposals": [proposal]}}]))
            assert result["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity only."
                ),
            )

    hit = []

    def fault(where):
        if where == "after_identity_rejection" and not hit:
            hit.append(where)
            raise Interrupted()

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    with pytest.raises(Interrupted):
        runner.run(viewer, ids)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
    assert model.attempts == 2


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
                for location in result["unanchored_mentions"][0]["locations"]:
                    quote = location["suggested_unique_quote"]
                    assert quote and quote in (
                        "Project Lantern handles storage; Project Lantern's delivery milestone "
                        "is August 7."
                    )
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
                assert str(obj.object_id) in {c["object_id"] for c in found}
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
            # A source-scoped lookup issues the Object for batch-wide matching,
            # without claiming the first source checked that name for creation.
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
        supports_identity_selectors = True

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
                                for proposal in row["decisions"]["proposals"]:
                                    proposal["mention"] = {
                                        "text": proposal["mention"]["text"],
                                        "passage": next(
                                            card["passages"][0]["handle"]
                                            for card in sources
                                            if card["source"] == row["source"]
                                        ),
                                        "choice": None,
                                    }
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
                assert len(result["pending_decisions"]["proposals"]) == 2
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
