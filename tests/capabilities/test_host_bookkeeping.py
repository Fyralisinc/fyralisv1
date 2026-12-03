"""Host-owned capability paging, graph and replay identities; no provider transport."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator, ValidationError

from fyralis.providers.capability_wire import capability_publication_schema
from fyralis.semantic_loop.capabilities import (
    CapabilityPublication,
    CapabilityView,
    normalize_capability_publication,
    normalize_native_capability_publication,
)
from fyralis.semantic_loop.capability_store import PostgresCapabilityStore
from tests.capabilities.test_core import apply, create


def test_current_author_schema_and_host_identity_preserve_exact_retry_and_graph_order():
    changes = [create("a").model_dump(mode="json"), create("b").model_dump(mode="json")]
    raw = CapabilityPublication(
        command_id="not-authoritative", changes=tuple(create(key) for key in ("a", "b"))
    ).model_dump(mode="json")
    first = normalize_native_capability_publication(raw, ())
    raw["command_id"] = "a-different-model-choice"
    raw["changes"].reverse()
    second = normalize_native_capability_publication(raw, ())
    assert first == second
    assert first.command_id.startswith("native-capability:")
    raw["changes"][0]["definition"]["name"] = "A meaningful changed definition"
    assert normalize_native_capability_publication(raw, ()).command_id != first.command_id
    current = capability_publication_schema()
    assert "command_id" not in current["properties"]
    proposal = {
        "changes": [
            {
                k: v
                for k, v in c.items()
                if k not in {"capability_id", "expected_version"} and v is not None
            }
            for c in changes
        ]
    }
    Draft202012Validator(current).validate(proposal)
    with pytest.raises(ValidationError, match="command_id"):
        Draft202012Validator(current).validate({**proposal, "command_id": "chosen"})
    # The saved canonical/internal contract is deliberately unchanged.
    legacy = CapabilityPublication(command_id="original", changes=(create(),))
    assert normalize_capability_publication(legacy.model_dump(mode="json"), ()) == legacy
    Draft202012Validator(capability_publication_schema(legacy=True)).validate(
        legacy.model_dump(mode="json")
    )


def _catalog(records, denied=()):
    rows = [(record.capability_id, record.version) for record in records]
    by_id = {record.capability_id: record for record in records}
    reads = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def execute(self, query, params):
            limit, offset = params[-2:]
            assert 1 <= limit <= 9
            self.rows = rows[offset : offset + limit]
            return self

        def fetchall(self):
            return self.rows

    def get(principal, reference, **kwargs):
        reads.append(reference.capability_id)
        if reference.capability_id in denied:
            raise PermissionError("withdrawn source")
        return CapabilityView(record=by_id[reference.capability_id])

    store = SimpleNamespace(
        _connect=Connection,
        _scope=lambda _: ("tenant", "scope"),
        get=get,
        authorization_boundary=nullcontext,
    )
    return store, reads


def test_catalog_requested_size_and_visibility_underfilled_prefix_never_claim_false_eof():
    records = apply(tuple(create(str(i)) for i in range(5)))
    store, reads = _catalog(records)
    result = []
    offset = 0
    while offset is not None:
        page, offset = PostgresCapabilityStore.catalog_page(store, None, (), limit=2, offset=offset)
        result.extend(page)
    assert [v.record for v in result] == list(records)
    assert len(reads) <= 7  # One current-authorized lookahead per nonterminal page.

    # Every row in the first bounded prefix is denied. More authorized candidates
    # still exist: an empty page must carry a progressing continuation.
    store, reads = _catalog(records, {record.capability_id for record in records[:3]})
    first, offset = PostgresCapabilityStore.catalog_page(store, None, (), limit=2)
    assert first == () and offset == 3
    last, offset = PostgresCapabilityStore.catalog_page(store, None, (), limit=2, offset=offset)
    assert [v.record for v in last] == list(records[3:]) and offset is None
    assert len(reads) == 5


@pytest.mark.parametrize("legacy", [False, True])
def test_native_capability_publication_corrects_replays_and_pages_without_model_command_id(
    connection_factory,
    instant,
    tenant,
    monkeypatch,
    legacy,
):
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock
    from fyralis.objects import ObjectRegistry
    from fyralis.semantic_loop.capabilities import CapabilityPublicationRejected
    from fyralis.semantic_loop.learning_assessment import LearningObservation
    from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            ids = select(self.discover_learning(request))
            if legacy:
                # A saved native v50 question retains its issued authoring wire.
                with connection_factory() as c:
                    c.execute(
                        "UPDATE semantic_runs.learning_batches SET contract_version=%s",
                        ("scientific-learning-v50",),
                    )
            question = prepare(ids[0])
            assert ("command_id" in question.capability_publication_schema["properties"]) is legacy
            context = question.current()
            entry = context.trajectories[0].entries[0]
            owner = context.owner_candidates[0].object_id
            changes = []
            for i in range(5):
                change = create(str(i)).model_copy(update={"provider_object_id": owner})
                observation = LearningObservation(
                    entry_version_id=entry.entry_version_id,
                    quote=entry.statement,
                )
                change = change.model_copy(
                    update={
                        "assessment": change.assessment.model_copy(
                            update={"observations": (observation,)}
                        ),
                        "definition": change.definition.model_copy(
                            update={
                                "name": f"Bounded practice {i}",
                                "steps": (
                                    change.definition.steps[0].model_copy(
                                        update={"support": (observation,)}
                                    ),
                                ),
                            }
                        ),
                    }
                )
                changes.append(change)
            wire = {
                "changes": [
                    {
                        k: v
                        for k, v in change.model_dump(mode="json").items()
                        if k not in {"capability_id", "expected_version"} and v is not None
                    }
                    for change in changes
                ],
            }
            if legacy:
                wire["command_id"] = "saved-v50-command"
            question.explain(
                "Describe five bounded practices from the issued observed record; "
                "no general reliability claim."
            )
            broken = __import__("copy").deepcopy(wire)
            broken["changes"][0].pop("assessment")
            with pytest.raises(CapabilityPublicationRejected, match="descriptive grounding"):
                question.publish_capabilities(broken)
            with connection_factory() as c:
                assert c.execute(
                    "SELECT count(*) FROM semantic_runs.capability_publications"
                ).fetchone() == (0,)
            # Lose the response after the durable write. This host fault remains a
            # host fault; retrying the unchanged meaning must find one receipt.
            original_publish = loop.capabilities.publish
            with monkeypatch.context() as scoped:

                def lost_ack(*args, **kwargs):
                    command = args[3]
                    if legacy:
                        assert command.command_id == "saved-v50-command"
                    else:
                        assert command.command_id.startswith("native-capability:")
                    original_publish(*args, **kwargs)
                    raise RuntimeError("response lost after publication commit")

                scoped.setattr(loop.capabilities, "publish", lost_ack)
                with pytest.raises(RuntimeError, match="response lost"):
                    question.publish_capabilities(wire)
            assert loop.capabilities.publish == original_publish
            with connection_factory() as c:
                assert c.execute(
                    "SELECT count(*) FROM semantic_runs.capability_publications"
                ).fetchone() == (1,)
            accepted = question.publish_capabilities(wire)
            assert accepted["status"] == "published" and len(accepted["capabilities"]) == 5
            assert question.publish_capabilities(wire) == accepted
            seen = []
            offset = 0
            sizes = []
            while offset is not None:
                page = question.read_capabilities({"limit": 2, "offset": offset})
                sizes.append(len(page["capabilities"]))
                seen.extend(v["record"]["capability_id"] for v in page["capabilities"])
                offset = page["next_offset"]
                assert page["complete"] is (offset is None)
            assert sizes == [2, 2, 1]
            assert sorted(seen) == sorted(
                v["record"]["capability_id"] for v in accepted["capabilities"]
            )
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            assert question.submit(output)["status"] == "accepted"

    model = Model()
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory, evidence_ledger, clock=FrozenClock(instant)
    )
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed" and len(result.outcomes) == 1
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.capability_publications"
        ).fetchone() == (1,)
        assert c.execute("SELECT count(*) FROM semantic_runs.capability_versions").fetchone() == (
            5,
        )
    model.run_learning_pass_with_tools = lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("replay must not call model")
    )
    replay = loop.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
