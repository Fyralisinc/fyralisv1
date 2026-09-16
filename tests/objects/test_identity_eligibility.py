import pytest

from fyralis.app import SourceIdentityIngestor
from fyralis.foundation import AccessLabel
from fyralis.objects import (
    IdentityOutput,
    IdentityProposal,
    IdentityService,
    IdentitySupport,
    Mention,
)
from tests.evidence.conftest import candidate
from tests.support.objects_identity_sequences import output, setup_source
from tests.support.objects_postgres_registry import _principal


@pytest.mark.parametrize("initial_action", ["not_entity", "unresolved", None])
@pytest.mark.parametrize("private", [False, True])
def test_later_parent_clarification_preserves_uncertainty_and_replays_after_interruption(
    connection_factory, evidence_ledger, object_registry, tenant, initial_action, private
):
    setup_source(evidence_ledger, tenant)

    class Model:
        model_version = "late-discovery-control"
        calls = 0
        fail = True

        def identify(self, ctx):
            self.calls += 1
            if ctx.trigger.source_item_key == "early":
                if not ctx.candidates:
                    if initial_action is None:
                        return IdentityOutput(proposals=())
                    return IdentityOutput(
                        proposals=(
                            IdentityProposal(
                                mention=Mention(text="notebook", start=4, end=12),
                                action=initial_action,
                                reason="Insufficient source basis for an enduring identity.",
                            ),
                        )
                    )
                if self.fail:
                    self.fail = False
                    raise RuntimeError("interrupted late discovery")
                assert any(s.source_item_key == "later" for s in ctx.context)
                return output(
                    ctx,
                    "notebook",
                    target=ctx.candidates[0].object_id,
                    support=tuple(
                        IdentitySupport(evidence_id=s.evidence_id, quote=s.text)
                        for s in ctx.context
                    ),
                )
            return output(ctx, "notebook", name="Release notebook")

    model = Model()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    ingestor = SourceIdentityIngestor(evidence_ledger, service)
    principal = _principal(tenant, "private")
    early = candidate(tenant, "source", "early", "1", order=1, content="The notebook is ready.")
    first = ingestor.ingest(early, principal, "early")
    assert not first.identities.created_object_ids
    later = candidate(
        tenant,
        "source",
        "later",
        "1",
        order=1,
        content="The notebook in the parent is our maintained release reference.",
    )
    later = later.model_copy(
        update={
            "attributes": (("parent_item_id", "early"),),
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"private"}) if private else frozenset(),
            ),
        }
    )
    if private:
        result = ingestor.ingest(later, principal, "later")
        assert not result.reconsidered
        assert model.calls == 2
    else:
        with pytest.raises(RuntimeError, match="interrupted late discovery"):
            ingestor.ingest(later, principal, "later")
        with connection_factory() as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM evidence.route_outbox WHERE NOT identity_ready"
                ).fetchone()[0]
                == 1
            )
        result = ingestor.ingest(later, principal, "later")
        assert len(result.reconsidered) == 1
        binding = object_registry.get_binding(
            tenant, result.reconsidered[0][1].binding_ids[0], principal
        )
        assert binding.object_ids == result.identities.created_object_ids
        # Earlier exact replay remains its original receipt, not a hindsight rewrite.
        assert (
            service.resolve(tenant, principal, first.evidence_id, "early:identity")
            == first.identities
        )
        assert model.calls == 4
    calls = model.calls
    assert ingestor.ingest(later, principal, "later") == result
    assert model.calls == calls
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1
        assert (
            c.execute(
                "SELECT count(*) FROM evidence.route_outbox WHERE NOT identity_ready"
            ).fetchone()[0]
            == 0
        )


def test_large_registry_keeps_coverage_truthful_and_rejects_novelty_from_subset(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import IdentityValidationError, ObjectKind, RegisterObjectRequest

    setup_source(evidence_ledger, tenant)
    with object_registry.atomic() as registry:
        for i in range(257):
            registry.register(
                RegisterObjectRequest(
                    tenant_id=tenant, kind=ObjectKind.PROJECT, canonical_name=f"Project {i}"
                ),
                f"object:{i}",
            )

    class Model:
        model_version = "coverage-control"

        def identify(self, ctx):
            assert len(ctx.candidates) == 256 and not ctx.candidate_coverage_complete
            return output(ctx, "Lantern", kind=ObjectKind.PROJECT)

    source = evidence_ledger.append(
        candidate(tenant, "source", "new", "1", order=1, content="Launch Lantern."), "new"
    ).evidence
    service = IdentityService(connection_factory, evidence_ledger, object_registry, Model())
    with pytest.raises(IdentityValidationError, match="incomplete candidates"):
        service.resolve(tenant, _principal(tenant), source.evidence_id, "resolve")
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 257


def test_later_clarification_reconsiders_ambiguous_parent(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import ObjectKind, RegisterObjectRequest

    setup_source(evidence_ledger, tenant)
    alternatives = tuple(
        object_registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=ObjectKind.DOCUMENT, canonical_name=name),
            name,
        ).object.object_id
        for name in ("Research notebook", "Customer notebook")
    )

    class Model:
        model_version = "ambiguous-late-control"
        calls = 0

        def identify(self, ctx):
            self.calls += 1
            if ctx.trigger.source_item_key == "parent":
                target = next((c for c in ctx.candidates if c.name == "Release notebook"), None)
                if target:
                    return output(
                        ctx,
                        "notebook",
                        target=target.object_id,
                        support=tuple(
                            IdentitySupport(evidence_id=s.evidence_id, quote=s.text)
                            for s in ctx.context
                        ),
                    )
                return IdentityOutput(
                    proposals=(
                        IdentityProposal(
                            action="ambiguous",
                            mention=Mention(text="notebook", start=4, end=12),
                            targets=tuple(map(str, alternatives)),
                            reason="Two existing possibilities.",
                            support=(
                                IdentitySupport(
                                    evidence_id=ctx.trigger.evidence_id, quote=ctx.trigger.text
                                ),
                            ),
                        ),
                    )
                )
            return output(ctx, "notebook", name="Release notebook")

    model = Model()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    ingestor = SourceIdentityIngestor(evidence_ledger, service)
    principal = _principal(tenant)
    early = ingestor.ingest(
        candidate(tenant, "source", "parent", "1", order=1, content="The notebook is ready."),
        principal,
        "parent",
    )
    later = candidate(
        tenant,
        "source",
        "reply",
        "1",
        order=1,
        content="The notebook in the parent is the maintained release reference.",
    ).model_copy(update={"attributes": (("parent_item_id", "parent"),)})
    resolved = ingestor.ingest(later, principal, "reply")
    assert len(resolved.reconsidered) == 1 and model.calls == 3
    binding = object_registry.get_binding(
        tenant, resolved.reconsidered[0][1].binding_ids[0], principal
    )
    assert binding.object_ids == resolved.identities.created_object_ids
    old = object_registry.get_binding(tenant, early.identities.binding_ids[0], principal)
    assert set(old.object_ids) == set(alternatives) and not old.is_current
    assert ingestor.ingest(later, principal, "reply") == resolved and model.calls == 3


def test_no_object_reconsideration_clears_old_binding_without_deleting_identity(
    connection_factory, evidence_ledger, object_registry, tenant
):
    setup_source(evidence_ledger, tenant)

    class Model:
        model_version = "no-object-reconsideration-control"
        dismiss = False

        def identify(self, ctx):
            if not self.dismiss:
                return output(ctx, "notebook", name="Initially inferred notebook")
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        action="not_entity",
                        mention=Mention(text="notebook", start=4, end=12),
                        support=tuple(
                            IdentitySupport(evidence_id=s.evidence_id, quote=s.text)
                            for s in ctx.sources
                        ),
                        reason="Later clarification establishes an incidental scratch artifact.",
                    ),
                )
            )

    model = Model()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    principal = _principal(tenant)
    earlier = evidence_ledger.append(
        candidate(tenant, "source", "early", "1", order=1, content="The notebook is ready."),
        "early",
    ).evidence
    before = service.resolve(tenant, principal, earlier.evidence_id, "initial")
    later = evidence_ledger.append(
        candidate(
            tenant,
            "source",
            "later",
            "1",
            order=1,
            content="That was a disposable scratch notebook, discarded after the calculation.",
        ),
        "later",
    ).evidence
    model.dismiss = True
    after = service.reconsider(
        tenant,
        principal,
        earlier.evidence_id,
        earlier.evidence_id,
        later.evidence_id,
        "clarify",
        as_of_sequence=later.evidence_sequence,
    )
    assert not after.created_object_ids and after.unresolved_count == 0
    binding = object_registry.get_binding(tenant, after.binding_ids[0], principal)
    assert binding.object_ids == () and binding.supersedes_binding_id == before.binding_ids[0]
    assert object_registry.get(tenant, before.created_object_ids[0], principal) is not None
    assert not object_registry.get_binding(tenant, before.binding_ids[0], principal).is_current
    assert (
        service.reconsider(
            tenant,
            principal,
            earlier.evidence_id,
            earlier.evidence_id,
            later.evidence_id,
            "clarify",
            as_of_sequence=later.evidence_sequence,
        )
        == after
    )
