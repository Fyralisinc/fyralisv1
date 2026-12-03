"""A saved account is a draft; actual input checks govern publication and replay."""

import json
from unittest.mock import patch

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import SemanticRunConflict
from fyralis.semantic_loop.capabilities import CapabilityPublication
from fyralis.semantic_loop.scientific_learning import learning_explanation_current
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_legacy_activity_marker_does_not_decide_working_account_validity():
    payload = request_with_entries().model_dump(mode="json")
    payload.update(working_explanation="The same bounded draft.", explanation_search_count=99)
    request = type(request_with_entries()).model_validate_json(json.dumps(payload))
    assert learning_explanation_current(request)
    assert request.explanation_search_count == 99
    assert type(request).model_validate_json(request.model_dump_json()) == request
    empty = request.model_dump(mode="json")
    empty.pop("working_explanation")
    assert not learning_explanation_current(type(request).model_validate_json(json.dumps(empty)))


def test_native_draft_survives_reads_withdrawal_restoration_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    account = "The records support bounded reported approval work; reliability remains unverified."

    class Model(ScientificModel):
        def __init__(self):
            super().__init__()
            self.sessions = 0
            self.saved = None
            self.refs = ()

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            self.sessions += 1
            question = prepare(select(self.discover_learning(discovery))[0])
            question.explain(account)
            before = question.current().model_dump(mode="json")
            catalog = question.read_capabilities({"query": "no existing fixture capability"})
            assert catalog["capabilities"] == []
            assert question.current().model_dump(mode="json") == before
            question.search(("Which recorded rollback ownership observations qualify the draft?",))
            assert question.current().working_explanation == account
            assert learning_explanation_current(question.current())
            observed = question.current().trajectories[0].entries[0]
            sequence = 0
            while True:
                page = question.read_history(observed.entry_version_id, after_sequence=sequence)
                if page["next_after_sequence"] is None:
                    break
                sequence = page["next_after_sequence"]
            offset = 0
            while True:
                page = question.read_source(observed.source_metadata[0].source_locator, offset)
                if page["next_offset"] is None:
                    break
                offset = page["next_offset"]
            current = question.current()
            assert current.working_explanation == account
            assert learning_explanation_current(current)
            assert current.explanation_search_count is None
            publication = _publication(current)
            quoted = publication.changes[0].assessment.observations[0].entry_version_id
            uncited = next(
                e
                for h in current.trajectories
                for e in h.entries
                if e.entry_version_id != quoted
                and set(e.source_lineage_ids)
                - set(current.trajectories[0].entries[0].source_lineage_ids)
            )
            source = next(
                value
                for value in uncited.source_lineage_ids
                if value not in current.trajectories[0].entries[0].source_lineage_ids
            )
            with connection_factory() as connection:
                original = connection.execute(
                    "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s",
                    (source,),
                ).fetchone()[0]
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                    (["withdrawn-draft-input"], source),
                )
            try:
                with pytest.raises(SemanticRunConflict, match="authorized"):
                    question.publish_capabilities(publication.model_dump(mode="json"))
            finally:
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                        (original, source),
                    )
            assert question.current().working_explanation == account
            accepted = question.publish_capabilities(publication.model_dump(mode="json"))
            assert accepted["status"] == "published"
            self.refs = question.current().capability_writes
            question.submit(self.test_learning_hypothesis(question.current()))
            self.saved = question.current()

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed" and len(result.outcomes) == 1
    assert model.sessions == 1 and len(model.refs) == 1
    assert model.saved.working_explanation == account
    assert account in result.outcomes[0].reason
    fresh = restart(loop, Model())
    with patch.object(
        fresh._model, "run_learning_pass_with_tools", side_effect=AssertionError("model")
    ):
        replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
    assert fresh.capabilities.get_many(request.principal, model.refs)[0].record == (
        loop.capabilities.get_many(request.principal, model.refs)[0].record
    )


def test_native_contrary_source_narrows_draft_before_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    initial = "Missing rollback ownership is sufficient to explain all readiness waits."
    qualified = (
        "A contrary source reports a wait despite assigned ownership. The records support only "
        "a historical reported action; a general or causal readiness conclusion is not established."
    )
    locator = "jira://offline/DRAFT-CONTRARY-1"

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            question.explain(initial)
            page = question.read_source(locator)
            assert page["next_offset"] is None
            assert any(
                "assigned rollback owner" in item["content"] for item in page["context"]["evidence"]
            )
            # The host cannot decide semantic relevance by counting reads. This
            # scripted author explicitly narrows its account on actual contrary
            # material, retaining the raw-source/observed-State distinction.
            question.explain(qualified)
            payload = _publication(question.current()).model_dump(mode="json")
            payload["changes"][0]["assessment"]["limits"].append(
                "A contrary source reports a wait with assigned ownership; no universal relation "
                "or causal mechanism is established."
            )
            publication = CapabilityPublication.model_validate_json(json.dumps(payload))
            published = question.publish_capabilities(publication.model_dump(mode="json"))
            assert published["status"] == "published"
            question.submit(self.test_learning_hypothesis(question.current()))

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    commit_evidence(
        evidence_ledger,
        tenant,
        source="draft-contradiction",
        item="one",
        locator=locator,
        content="A reviewed release had an assigned rollback owner and still waited.",
    )
    payload = request.model_dump(mode="json")
    payload["snapshot"] = (
        PostgresRetrieval(connection_factory)
        .freeze_snapshot(tenant, request.principal, RunId("draft-contradiction-snapshot"))
        .model_dump(mode="json")
    )
    request = type(request).model_validate_json(json.dumps(payload))
    outcome = loop.run_pass_with_tools(frontier, request)
    assert outcome.status == "completed"
    assert qualified in outcome.outcomes[0].reason
    assert initial not in outcome.outcomes[0].reason
    fresh = restart(loop, Model())
    with patch.object(
        fresh._model, "run_learning_pass_with_tools", side_effect=AssertionError("model")
    ):
        replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == outcome.outcomes


def test_native_search_reveals_eligible_state_then_corrects_publishes_and_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    initial = "Every reviewed project lacks assigned rollback ownership."
    qualified = (
        "Search revealed Comet's already recorded assigned ownership. The absence observed in "
        "Atlas cannot describe every project; report only Comet's bounded ownership record."
    )

    class Model(ScientificModel):
        def discover_learning(self, discovery):
            output = super().discover_learning(discovery)
            atlas = next(
                entry
                for entry in discovery.frontier_entries
                if entry.entry_version_id == "learning-runtime-entry-1-v1"
            )
            seed = output.seeds[0].model_copy(
                update={
                    "focus_object_ids": (atlas.object_id,),
                    "source_entry_version_ids": (atlas.entry_version_id,),
                }
            )
            return output.model_copy(update={"seeds": (seed,)})

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            visible_before = {
                entry.entry_version_id
                for trajectory in question.current().trajectories
                for entry in trajectory.entries
            }
            assert "learning-runtime-entry-3-v1" not in visible_before
            question.explain(initial)
            question.search(("Comet assigned rollback ownership",))
            current = question.current()
            added = {
                entry.entry_version_id: entry
                for trajectory in current.trajectories
                for entry in trajectory.entries
                if entry.entry_version_id not in visible_before
            }
            contrary = added["learning-runtime-entry-3-v1"]
            assert contrary.statement == "Comet has assigned rollback ownership."
            # A new observation updates the context, not the account by ceremony.
            # The author makes the meaningful correction from its actual content.
            assert current.working_explanation == initial
            assert learning_explanation_current(current)
            question.explain(qualified)
            payload = _publication(question.current()).model_dump(mode="json")
            observation = {
                "entry_version_id": contrary.entry_version_id,
                "quote": contrary.statement,
            }
            change = payload["changes"][0]
            change["definition"]["name"] = "Describe Comet's recorded rollback ownership"
            change["definition"]["outcome"] = "Bounded report of assigned rollback ownership"
            change["definition"]["steps"][0].update(
                {
                    "action": "Report Comet's observed assigned rollback ownership",
                    "support": [observation],
                }
            )
            change["assessment"].update(
                {
                    "scope": "Comet's historical assigned rollback ownership report",
                    "observations": [observation],
                    "limits": [
                        "Does not establish universal ownership absence, readiness or execution."
                    ],
                }
            )
            accepted = question.publish_capabilities(payload)
            assert accepted["status"] == "published"
            self.saved_context = question.current()
            question.submit(self.test_learning_hypothesis(question.current()))

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        connected=False,
    )
    outcome = loop.run_pass_with_tools(frontier, request)
    assert outcome.status == "completed"
    assert qualified in outcome.outcomes[0].reason
    assert initial not in outcome.outcomes[0].reason
    saved = model.saved_context
    record = loop.capabilities.get_many(request.principal, saved.capability_writes)[0].record
    assert record.assessment.observations[0].entry_version_id == "learning-runtime-entry-3-v1"
    fresh = restart(loop, Model())
    with patch.object(
        fresh._model, "run_learning_pass_with_tools", side_effect=AssertionError("model")
    ):
        replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == outcome.outcomes
    assert (
        fresh.capabilities.get_many(request.principal, saved.capability_writes)[0].record == record
    )
