"""Scripted identity choices; real binding persistence and Retrieval readers, no assimilation."""

import pytest
from psycopg.rows import dict_row

from fyralis.app import SourceIdentityIngestor
from fyralis.foundation import AccessLabel, RunId, SourceInstanceId
from fyralis.objects import (
    ContextualBindEvidenceRequest,
    IdentityContext,
    IdentityOutput,
    IdentityProposal,
    IdentityService,
    IdentitySupport,
    IdentityValidationError,
    Mention,
    ObjectKind,
    ResolutionKind,
    SourceReferenceInput,
    validate_identity_output,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.retrieval.postgres import _load_state
from tests.evidence.conftest import candidate
from tests.support.objects_identity_core import context
from tests.support.objects_identity_sequences import output, setup_source
from tests.support.objects_postgres_registry import _principal, _register


def test_distinct_source_spans_may_create_namesakes():
    text = "Infrastructure and infrastructure are separate assets."
    ctx = context(text)
    proposals = tuple(
        IdentityProposal(
            action="create",
            local_id=f"new:{index}",
            name="Infrastructure",
            kind=kind,
            mention=Mention(text=text[start:end], start=start, end=end),
            support=(IdentitySupport(evidence_id=ctx.trigger.evidence_id, quote=text),),
            reason="The source distinguishes these assets.",
        )
        for index, start, end, kind in (
            (1, 0, 14, ObjectKind.DOCUMENT),
            (2, 19, 33, ObjectKind.OTHER),
        )
    )
    assert validate_identity_output(ctx, IdentityOutput(proposals=proposals)).proposals == proposals


@pytest.mark.parametrize(
    "fault", ["missing_flag", "wrong_target", "no_author", "not_plural", "wrong_action"]
)
def test_fallback_cannot_be_untyped_or_forged(fault):
    from fyralis.foundation import ObjectId
    from fyralis.objects import IdentityCandidate

    ctx = context("We deployed.")
    author = ObjectId("alice")
    ctx = ctx.model_copy(
        update={
            "trigger": ctx.trigger.model_copy(update={"author_object_id": author}),
            "candidates": (
                IdentityCandidate(object_id=author, name="Alice", kind=ObjectKind.PERSON),
            ),
        }
    )
    p = IdentityProposal(
        action="match",
        targets=(str(author),),
        author_fallback=True,
        mention=Mention(text="We", start=0, end=2),
        support=(IdentitySupport(evidence_id=ctx.trigger.evidence_id, quote=ctx.trigger.text),),
        reason="author fallback; group unspecified",
    )
    if fault == "missing_flag":
        p = p.model_copy(update={"author_fallback": False})
    elif fault == "wrong_target":
        p = p.model_copy(update={"targets": ("someone-else",)})
    elif fault == "no_author":
        ctx = ctx.model_copy(
            update={"trigger": ctx.trigger.model_copy(update={"author_object_id": None})}
        )
    elif fault == "not_plural":
        p = p.model_copy(update={"mention": Mention(text="deployed", start=3, end=11)})
    else:
        p = p.model_copy(update={"action": "unresolved", "targets": ()})
    with pytest.raises(IdentityValidationError, match="author fallback"):
        validate_identity_output(ctx, IdentityOutput(proposals=(p,)))


def test_attribution_persists_replays_and_is_not_retrieval_identity(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    setup_source(evidence_ledger, tenant)
    author = _register(
        object_registry,
        tenant,
        "Alice",
        "alice",
        kind=ObjectKind.PERSON,
        reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId("source"), namespace="author", value="alice"
        ),
    ).object

    class Model:
        model_version = "attribution-control"
        calls = 0

        def identify(self, ctx: IdentityContext):
            self.calls += 1
            assert ctx.trigger.author_object_id == author.object_id
            word = ctx.trigger.text.split()[0]
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        action="match",
                        targets=(str(author.object_id),),
                        author_fallback=word == "We",
                        mention=Mention(text=word, start=0, end=len(word)),
                        support=(
                            IdentitySupport(
                                evidence_id=ctx.trigger.evidence_id, quote=ctx.trigger.text
                            ),
                        ),
                        reason="author fallback; group unknown"
                        if word == "We"
                        else "author's own singular statement",
                    ),
                )
            )

    model = Model()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    ingestor = SourceIdentityIngestor(evidence_ledger, service)
    viewer = _principal(tenant)
    sources = [
        candidate(tenant, "source", w, "1", order=1, content=w + " deployed.").model_copy(
            update={"author_locator": "alice"}
        )
        for w in ("We", "I")
    ]
    results = [ingestor.ingest(c, viewer, c.source_item_key) for c in sources]
    bindings = [
        object_registry.get_binding(tenant, r.identities.binding_ids[0], viewer) for r in results
    ]
    assert bindings[0].resolution_kind == ResolutionKind.ATTRIBUTED
    assert bindings[0].object_ids == (author.object_id,)
    assert bindings[1].resolution_kind == ResolutionKind.RESOLVED
    assert results[0].identities.unresolved_count == 1  # Group referent remains unspecified.
    assert ingestor.ingest(sources[0], viewer, "We") == results[0]
    assert model.calls == 2
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM objects.evidence_object_postings WHERE binding_id=%s",
                (bindings[0].binding_id,),
            ).fetchone()[0]
            == 0
        )
        assert (
            c.execute(
                "SELECT count(*) FROM objects.evidence_object_postings WHERE binding_id=%s",
                (bindings[1].binding_id,),
            ).fetchone()[0]
            == 1
        )
    retrieval = PostgresRetrieval(connection_factory)
    snapshot = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("attribution-reader"),
            question="Who deployed?",
        ),
    ).snapshot
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        state = _load_state(cursor, tenant, viewer, snapshot)
    assert state.evidence[results[0].evidence_id].object_ids == frozenset()
    assert state.evidence[results[1].evidence_id].object_ids == frozenset({author.object_id})
    assert state.evidence[results[0].evidence_id].content == "We deployed."

    # Model an old falsely resolved association, then exercise the actual correction writer.
    legacy = object_registry.bind(
        ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=results[0].evidence_id,
            mention=bindings[0].mention,
            resolver_version="legacy-control",
            principal=viewer,
            selected_object_ids=(author.object_id,),
            support_evidence_ids=(results[0].evidence_id,),
            expected_registry_version=object_registry.object_registry_version(tenant),
            expected_current_binding_id=bindings[0].binding_id,
        ),
        "legacy-control",
    ).binding
    repaired = service.resolve(tenant, viewer, results[0].evidence_id, "repair-attribution")
    current = object_registry.get_binding(tenant, repaired.binding_ids[0], viewer)
    assert current.resolution_kind == ResolutionKind.ATTRIBUTED
    assert current.supersedes_binding_id == legacy.binding_id
    assert (
        object_registry.get_binding(tenant, legacy.binding_id, viewer).resolution_kind
        == ResolutionKind.RESOLVED
    )
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM objects.evidence_object_postings WHERE evidence_id=%s "
                "AND valid_until_binding_sequence IS NULL",
                (results[0].evidence_id,),
            ).fetchone()[0]
            == 0
        )
    calls = model.calls
    assert service.resolve(tenant, viewer, results[0].evidence_id, "repair-attribution") == repaired
    assert model.calls == calls


@pytest.mark.parametrize("reply", ["correct", "negative", "unchanged"])
@pytest.mark.parametrize("private", [False, True])
def test_linked_reply_reconsiders_resolved_parent_without_moving_unrelated_history(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    reply,
    private,
):
    setup_source(evidence_ledger, tenant)
    ben = _register(object_registry, tenant, "Ben notebook", "ben").object
    tidal = _register(object_registry, tenant, "Tidal notebook", "tidal").object

    class Model:
        model_version = "resolved-parent-control"
        calls = 0

        def identify(self, ctx):
            self.calls += 1
            if ctx.trigger.source_item_key == "reply":
                return IdentityOutput(proposals=())  # No positive reply proposal required.
            corrected = ctx.trigger.source_item_key == "parent" and any(
                s.source_item_key == "reply" for s in ctx.context
            )
            if corrected and reply == "negative":
                return IdentityOutput(
                    proposals=(
                        IdentityProposal(
                            action="not_entity",
                            mention=Mention(text="notebook", start=4, end=12),
                            reason="Only discarded scratch work.",
                        ),
                    )
                )
            return output(
                ctx,
                "notebook",
                target=tidal.object_id if corrected and reply == "correct" else ben.object_id,
            )

    model = Model()
    ingestor = SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(connection_factory, evidence_ledger, object_registry, model),
    )
    viewer = _principal(tenant, "private")
    parent = candidate(tenant, "source", "parent", "1", order=1, content="The notebook is ready.")
    original = ingestor.ingest(parent, viewer, "parent")
    unrelated = ingestor.ingest(
        parent.model_copy(update={"source_item_key": "unrelated"}), viewer, "unrelated"
    )
    text = {
        "correct": "The parent meant Tidal's notebook, not Ben's.",
        "negative": "The parent meant discarded scratch work, no maintained notebook.",
        "unchanged": "Thanks for the update.",
    }[reply]
    later = candidate(tenant, "source", "reply", "1", order=1, content=text).model_copy(
        update={
            "attributes": (("parent_item_id", "parent"),),
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"private"}) if private else frozenset(),
            ),
        }
    )
    result = ingestor.ingest(later, viewer, "reply")
    old = object_registry.get_binding(tenant, original.identities.binding_ids[0], viewer)
    other = object_registry.get_binding(tenant, unrelated.identities.binding_ids[0], viewer)
    assert other.is_current and other.object_ids == (ben.object_id,)
    if private:
        assert not result.reconsidered and old.is_current and model.calls == 3
    else:
        assert len(result.reconsidered) == 1 and model.calls == 4
        new = object_registry.get_binding(tenant, result.reconsidered[0][1].binding_ids[0], viewer)
        expected = (
            ()
            if reply == "negative"
            else (tidal.object_id,)
            if reply == "correct"
            else (ben.object_id,)
        )
        assert new.object_ids == expected
        assert old.object_ids == (ben.object_id,)
        assert old.is_current == (reply == "unchanged")
    calls = model.calls
    assert ingestor.ingest(later, viewer, "reply") == result and model.calls == calls
