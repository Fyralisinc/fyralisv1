"""Real persistence and source continuity; semantic choices are explicitly scripted."""

import pytest

from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import RevisionCapability
from fyralis.objects import (
    IdentityMention,
    IdentityModelOutput,
    IdentityModelProposal,
    IdentityOutput,
    IdentityService,
    IdentitySupport,
    ObjectKind,
    anchor_identity_output,
)
from tests.evidence.conftest import candidate, source_descriptor
from tests.objects.test_postgres_registry import _principal


def output(context, mention, *, target=None, name=None, kind=ObjectKind.DOCUMENT, support=()):
    fields = (
        dict(action="match", targets=(str(target),))
        if target
        else dict(
            action="create",
            local_id="new",
            name=name or mention,
            kind=kind,
        )
    )
    return anchor_identity_output(
        context,
        IdentityModelOutput(
            proposals=(
                IdentityModelProposal(
                    mention=IdentityMention(text=mention, quote=context.trigger.text),
                    reason="Scripted interpretation for integration; not model quality proof.",
                    support=(
                        IdentitySupport(
                            evidence_id=context.trigger.evidence_id, quote=context.trigger.text
                        ),
                        *support,
                    ),
                    **fields,
                ),
            )
        ),
    )


def setup_source(ledger, tenant):
    ledger.register_source(
        source_descriptor(
            tenant,
            "source",
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )


def test_experiment_revision_reuses_prior_mapping_and_preserves_native_context(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    setup_source(evidence_ledger, tenant)

    class Model:
        model_version = "sequence-experiment"
        calls = 0

        def identify(self, ctx):
            self.calls += 1
            if self.calls == 1:
                return output(ctx, "Beam exp7", kind=ObjectKind.OTHER)
            prior = next(c for c in ctx.candidates if c.name == "Beam exp7")
            if self.calls == 3:
                assert ctx.trigger.source_item_key == "beam-exp7"
                assert ctx.trigger.revision_key == "2"
                assert dict(ctx.trigger.attributes)["surface"] == "Beam / experiment 7"
                assert any(
                    s.source_item_key == "beam-exp7" and s.revision_key == "1" and s.historical
                    for s in ctx.context
                )
                assert any(
                    b.mention == "Experiment 7" and prior.object_id in b.object_ids
                    for s in prior.evidence
                    for b in s.prior_bindings
                )
            return output(ctx, "Experiment 7", target=prior.object_id)

    model = Model()
    ingestor = SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(
            connection_factory,
            evidence_ledger,
            object_registry,
            model,
        ),
    )
    first = ingestor.ingest(
        candidate(
            tenant,
            "source",
            "slack1",
            "1",
            order=1,
            content="Beam exp7 reports a 41% compute-stage reduction.",
        ),
        _principal(tenant),
        "first",
    )
    page = candidate(
        tenant,
        "source",
        "beam-exp7",
        "1",
        order=1,
        content="Experiment 7: initial compute-stage result, 41%.",
    ).model_copy(
        update={
            "attributes": (("surface", "Beam / experiment 7"),),
        }
    )
    old = ingestor.ingest(page, _principal(tenant), "page:1")
    revised = page.model_copy(
        update={
            "revision_key": "2",
            "revision_order": 2,
            "content": "Experiment 7: corrected measurement is 7%, not the original 41%.",
        }
    )
    new = ingestor.ingest(revised, _principal(tenant), "page:2")
    assert new.identities.created_object_ids == ()
    b = object_registry.get_binding(tenant, new.identities.binding_ids[0], _principal(tenant))
    assert b.object_ids == first.identities.created_object_ids
    historical = object_registry.get_binding(
        tenant, old.identities.binding_ids[0], _principal(tenant)
    )
    assert (
        historical.object_ids == first.identities.created_object_ids and not historical.is_current
    )
    assert ingestor.ingest(revised, _principal(tenant), "page:2") == new
    assert model.calls == 3


def test_changed_parent_reconsiders_reply_and_recovers_after_interruption(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    setup_source(evidence_ledger, tenant)

    class Model:
        model_version = "sequence-parent"
        calls = 0
        fail_reconsideration = True

        def identify(self, ctx):
            self.calls += 1
            if not ctx.candidates:
                return output(ctx, "recording", name="Helix replay recording")
            record = next(c for c in ctx.candidates if c.name == "Helix replay recording")
            if ctx.trigger.text == "Keep the recording.":
                versions = {s.revision_key for s in ctx.context if s.source_item_key == "parent"}
                if "2" in versions and self.fail_reconsideration:
                    self.fail_reconsideration = False
                    raise RuntimeError("interrupted reconsideration")
                parent = next(
                    s for s in ctx.context if s.source_item_key == "parent" and not s.historical
                )
                return output(
                    ctx,
                    "recording",
                    target=record.object_id,
                    support=(IdentitySupport(evidence_id=parent.evidence_id, quote=parent.text),),
                )
            return output(ctx, "recording", target=record.object_id)

    model = Model()
    ingestor = SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(
            connection_factory,
            evidence_ledger,
            object_registry,
            model,
        ),
    )
    parent = candidate(
        tenant, "source", "parent", "1", order=1, content="The Helix recording is live!"
    )
    original = ingestor.ingest(parent, _principal(tenant), "parent1")
    reply = candidate(
        tenant, "source", "reply", "1", order=1, content="Keep the recording."
    ).model_copy(update={"attributes": (("parent_item_id", "parent"),)})
    before = ingestor.ingest(reply, _principal(tenant), "reply")
    corrected = parent.model_copy(
        update={
            "revision_key": "2",
            "revision_order": 2,
            "content": "The Helix recording shows a replay; it is not a deployment.",
        }
    )
    with pytest.raises(RuntimeError, match="interrupted reconsideration"):
        ingestor.ingest(corrected, _principal(tenant), "parent2")
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE NOT identity_ready"
            ).fetchone()[0]
            == 1
        )
    after = ingestor.ingest(corrected, _principal(tenant), "parent2")
    assert len(after.reconsidered) == 1 and after.reconsidered[0][0] == before.evidence_id
    b = object_registry.get_binding(
        tenant, after.reconsidered[0][1].binding_ids[0], _principal(tenant)
    )
    assert b.object_ids == original.identities.created_object_ids
    assert b.supersedes_binding_id is not None
    calls = model.calls
    assert ingestor.ingest(corrected, _principal(tenant), "parent2") == after
    assert model.calls == calls
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE NOT identity_ready"
            ).fetchone()[0]
            == 0
        )


def test_jira_container_context_is_loaded_without_conflating_ticket_with_project(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    setup_source(evidence_ledger, tenant)

    class Model:
        model_version = "jira-source-context"

        def identify(self, ctx):
            assert ctx.trigger.source_item_key == "comment2"
            assert ctx.trigger.source_locator.endswith("comment2/1")
            assert any("REL-17" in s.text for s in ctx.context)
            return IdentityOutput(proposals=())

    # A source-linked record need not already have an Object to provide identity context.
    first = candidate(
        tenant, "source", "issue1", "1", order=1, content="REL-17 concerns the client iterator."
    ).model_copy(update={"attributes": (("source_container", "REL-17"),)})
    evidence_ledger.append(first, "first")
    second = candidate(
        tenant, "source", "comment2", "1", order=1, content="The pinned example now passes."
    ).model_copy(update={"attributes": (("source_container", "REL-17"),)})
    SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(
            connection_factory,
            evidence_ledger,
            object_registry,
            Model(),
        ),
    ).ingest(second, _principal(tenant), "second")


def test_candidate_history_and_aliases_cannot_broaden_public_trigger_authority(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.objects import IdentityOutput

    setup_source(evidence_ledger, tenant)

    class Never:
        model_version = "directory-only"

        def identify(self, context):
            raise AssertionError("native directory does not need a model")

    directory = SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(connection_factory, evidence_ledger, object_registry, Never()),
    )
    first = candidate(
        tenant, "source", "people", "1", order=1, content="- U01 | @alex | Alex Chen | Engineer"
    )
    directory.ingest(first, _principal(tenant), "directory1", directory=True)
    second = first.model_copy(
        update={
            "revision_key": "2",
            "revision_order": 2,
            "content": "- U01 | @confidential | Alex Chen | Engineer",
        }
    )
    from fyralis.foundation import AccessLabel

    second = second.model_copy(
        update={
            "access": AccessLabel(tenant_id=tenant, required_compartments=frozenset({"private"}))
        }
    )
    directory.ingest(second, _principal(tenant, "private"), "directory2", directory=True)

    class Public:
        model_version = "public-context-check"

        def identify(self, ctx):
            alex = next(c for c in ctx.candidates if c.name == "Alex Chen")
            assert "@confidential" not in alex.aliases
            assert all("@confidential" not in s.text for s in ctx.sources)
            return IdentityOutput(proposals=())

    source = candidate(
        tenant, "source", "public", "1", order=1, content="Alex Chen posted an update."
    )
    SourceIdentityIngestor(
        evidence_ledger,
        IdentityService(
            connection_factory,
            evidence_ledger,
            object_registry,
            Public(),
        ),
    ).ingest(source, _principal(tenant, "private"), "public")


@pytest.mark.parametrize("scope", ["visible", "private", "future"])
def test_author_context_requires_native_mapping_within_source_scope_and_cutoff(
    connection_factory, evidence_ledger, object_registry, tenant, scope
):
    from fyralis.foundation import AccessLabel, SourceInstanceId
    from fyralis.objects import (
        AddSourceReferenceRequest,
        RegisterObjectRequest,
        SourceReferenceInput,
    )
    from fyralis.objects.identity_context import IdentityContextReader

    setup_source(evidence_ledger, tenant)
    person = object_registry.register(
        RegisterObjectRequest(tenant_id=tenant, canonical_name="Alex Chen", kind=ObjectKind.PERSON),
        "person",
    ).object
    source = candidate(
        tenant, "source", "update", "1", order=1, content="I have a new result."
    ).model_copy(update={"author_locator": "U42"})
    proof = candidate(tenant, "source", "mapping", "1", order=1, content="U42 is Alex Chen.")
    if scope == "private":
        proof = proof.model_copy(
            update={
                "access": AccessLabel(
                    tenant_id=tenant, required_compartments=frozenset({"private"})
                )
            }
        )
    ordered = [source, proof] if scope == "future" else [proof, source]
    records = {
        value.source_item_key: evidence_ledger.append(value, value.source_item_key).evidence
        for value in ordered
    }
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=person.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId("source"), namespace="author", value="U42"
            ),
        ),
        "native-author",
    )
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s "
            "FROM objects.object_source_refs WHERE tenant_id=%s",
            ([str(records["mapping"].evidence_id)], str(tenant)),
        )
    context, _ = IdentityContextReader(connection_factory, evidence_ledger, object_registry).read(
        tenant, _principal(tenant, "private"), records["update"].evidence_id, (), None
    )
    assert context.trigger.author_object_id == (person.object_id if scope == "visible" else None)


def test_candidate_history_preserves_all_collective_members(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import ContextualBindEvidenceRequest, Mention, RegisterObjectRequest
    from fyralis.objects.identity_context import IdentityContextReader

    setup_source(evidence_ledger, tenant)
    members = tuple(
        object_registry.register(
            RegisterObjectRequest(tenant_id=tenant, canonical_name=name, kind=ObjectKind.PROJECT),
            name,
        ).object.object_id
        for name in ("Beam", "Helix")
    )
    first = evidence_ledger.append(
        candidate(tenant, "source", "group", "1", order=1, content="Both projects are delayed."),
        "group",
    ).evidence
    object_registry.bind(
        ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=first.evidence_id,
            mention=Mention(text="Both", start=0, end=4),
            resolver_version="collective-control",
            principal=_principal(tenant),
            selected_object_ids=members,
            collective=True,
            support_evidence_ids=(first.evidence_id,),
            expected_registry_version=object_registry.object_registry_version(tenant),
        ),
        "collective",
    )
    later = evidence_ledger.append(
        candidate(
            tenant, "source", "later", "1", order=1, content="Beam and Helix have new results."
        ),
        "later",
    ).evidence
    context, _ = IdentityContextReader(connection_factory, evidence_ledger, object_registry).read(
        tenant, _principal(tenant), later.evidence_id, (), None
    )
    hints = [b for c in context.candidates for s in c.evidence for b in s.prior_bindings]
    assert len(hints) == 2
    assert all(b.mention == "Both" and set(b.object_ids) == set(members) for b in hints)
