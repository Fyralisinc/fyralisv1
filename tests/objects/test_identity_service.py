import pytest

from fyralis.objects import (
    IdentityOutput,
    IdentityProposal,
    IdentityService,
    IdentitySupport,
    IdentityValidationError,
    Mention,
    ObjectKind,
    ObjectRegistry,
)
from tests.support.objects_identity_service import NewProject
from tests.support.objects_postgres_registry import _commit_evidence, _principal


def test_atomic_creation_binding_replay_and_private_visibility(
    connection_factory, evidence_ledger, object_registry, tenant
):
    evidence = _commit_evidence(
        evidence_ledger, tenant, "Start Lantern.", "start", compartments=frozenset({"private"})
    )
    private = _principal(tenant, "private")
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    result = service.resolve(tenant, private, evidence.evidence_id, "id:1")
    assert len(result.created_object_ids) == 1 and len(result.binding_ids) == 1
    assert service.resolve(tenant, private, evidence.evidence_id, "id:1") == result
    assert model.calls == 1
    obj = result.created_object_ids[0]
    assert object_registry.get(tenant, obj, _principal(tenant)) is None
    assert not object_registry.resolve(tenant, "Lantern", _principal(tenant)).object_handles
    assert object_registry.get(tenant, obj, private).canonical_name == "Lantern"
    assert object_registry.get_binding(tenant, result.binding_ids[0], _principal(tenant)) is None
    public_source = _commit_evidence(evidence_ledger, tenant, "Lantern is mentioned.", "public")
    assert not service.preview_exact_source_names(
        tenant,
        _principal(tenant),
        public_source.evidence_id,
        as_of_sequence=public_source.evidence_sequence,
    ).candidates
    assert {
        candidate.object_id
        for candidate in service.preview_exact_source_names(
            tenant,
            private,
            evidence.evidence_id,
            as_of_sequence=public_source.evidence_sequence,
        ).candidates
    } == {obj}
    late_source = _commit_evidence(
        evidence_ledger,
        tenant,
        ("Joseph Rosenfield: Yes. David Seroy: Okay. " * 80) + "lantern remains active.",
        "late-name",
        compartments=frozenset({"private"}),
    )
    assert obj in {
        candidate.object_id
        for candidate in service.preview_exact_source_names(
            tenant,
            private,
            late_source.evidence_id,
            as_of_sequence=late_source.evidence_sequence,
        ).candidates
    }


def test_exact_source_lookup_prioritizes_lowercase_organization_over_speakers(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import RegisterObjectRequest

    for name, kind in (
        ("Joseph Rosenfield", ObjectKind.PERSON),
        ("David Seroy", ObjectKind.PERSON),
        ("Michael Lewellen", ObjectKind.PERSON),
        ("Stefano Pepe", ObjectKind.PERSON),
        ("Turnkey", ObjectKind.ORGANIZATION),
    ):
        object_registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"register:{name}",
        )
    source = _commit_evidence(
        evidence_ledger,
        tenant,
        ("Joseph Rosenfield: David Seroy and Michael Lewellen met Stefano Pepe. " * 20)
        + "Later, turnkey discussed its wallet integration.",
        "lowercase-org",
    )
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    context = service.preview_exact_source_names(
        tenant,
        _principal(tenant),
        source.evidence_id,
        as_of_sequence=source.evidence_sequence,
    )
    assert context.candidates[0].name == "Turnkey"


def test_fault_rolls_back_objects_and_reuses_saved_model_output(
    connection_factory, evidence_ledger, tenant
):
    class FailOnce:
        enabled = True

        def hit(self, point):
            if self.enabled and point == "after_identity_commit_writes":
                self.enabled = False
                raise RuntimeError("injected")

    fault = FailOnce()
    registry = ObjectRegistry(connection_factory, evidence_ledger, fault_injector=fault)
    evidence = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, registry, model)
    with pytest.raises(RuntimeError):
        service.resolve(tenant, _principal(tenant), evidence.evidence_id, "id:2")
    assert registry.object_registry_version(tenant) == 0
    result = service.resolve(tenant, _principal(tenant), evidence.evidence_id, "id:2")
    assert result.created_object_ids and model.calls == 1


def test_context_binding_invalidation_preserves_old_receipt(
    connection_factory, evidence_ledger, object_registry, tenant
):
    first = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    created = service.resolve(tenant, _principal(tenant), first.evidence_id, "id:3")
    second = _commit_evidence(evidence_ledger, tenant, "I will take that work.", "followup")

    class Reference:
        model_version = "reference-v1"

        def identify(self, context):
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        mention=Mention(text="that work", start=12, end=21),
                        action="match",
                        targets=(str(created.created_object_ids[0]),),
                        reason="explicit parent",
                        support=(
                            IdentitySupport(evidence_id=first.evidence_id, quote="Start Lantern."),
                        ),
                    ),
                )
            )

    service = IdentityService(connection_factory, evidence_ledger, object_registry, Reference())
    result = service.resolve(
        tenant, _principal(tenant), second.evidence_id, "id:4", context_ids=(first.evidence_id,)
    )
    affected = service.invalidate_support(
        tenant, _principal(tenant), first.evidence_id, "invalidate:1"
    )
    assert str(second.evidence_id) in affected
    assert (
        service.invalidate_support(tenant, _principal(tenant), first.evidence_id, "invalidate:1")
        == affected
    )
    old = object_registry.get_binding(tenant, result.binding_ids[0], _principal(tenant))
    assert old.superseded_by_binding_id is not None
    with pytest.raises(IdentityValidationError):
        service.resolve(
            tenant, _principal(tenant), second.evidence_id, "id:4", context_ids=(first.evidence_id,)
        )


def test_provider_failure_is_not_unresolved(
    connection_factory, evidence_ledger, object_registry, tenant
):
    class Broken:
        model_version = "broken"

        def identify(self, context):
            raise RuntimeError("provider failed")

    e = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, Broken())
    with pytest.raises(RuntimeError):
        service.resolve(tenant, _principal(tenant), e.evidence_id, "id:5")
    with connection_factory() as c:
        assert c.execute("SELECT status FROM objects.identity_runs").fetchone()[0] == "failed"
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 0


def test_restricted_or_future_context_never_reaches_model(
    connection_factory, evidence_ledger, object_registry, tenant
):
    parent = _commit_evidence(
        evidence_ledger, tenant, "Private Lantern.", "parent", compartments=frozenset({"private"})
    )
    trigger = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "trigger")
    future = _commit_evidence(evidence_ledger, tenant, "Future context.", "future")
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    for ref, principal in [(parent, _principal(tenant, "private")), (future, _principal(tenant))]:
        with pytest.raises(IdentityValidationError):
            service.resolve(
                tenant,
                principal,
                trigger.evidence_id,
                "blocked:" + str(ref.evidence_id),
                context_ids=(ref.evidence_id,),
            )
    assert model.calls == 0


def test_concurrent_stale_plan_does_not_create_duplicate(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = Barrier(2)

    class Concurrent(NewProject):
        def identify(self, context):
            result = super().identify(context)
            gate.wait(timeout=10)
            return result

    evidence = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, Concurrent())

    def run(command):
        try:
            return service.resolve(tenant, _principal(tenant), evidence.evidence_id, command)
        except IdentityValidationError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, ("race:1", "race:2")))
    assert sum(r is not None for r in results) == 1
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1
        assert (
            c.execute("SELECT count(*) FROM objects.current_evidence_bindings").fetchone()[0] == 1
        )


def test_same_command_concurrency_keeps_one_committed_receipt(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = Barrier(2)

    # Force both callers through an existing prepared run, representing resumed workers.
    class Fail:
        model_version = "race-model"

        def identify(self, context):
            raise RuntimeError("prepare only")

    evidence = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, Fail())
    with pytest.raises(RuntimeError):
        service.resolve(tenant, _principal(tenant), evidence.evidence_id, "same:1")

    class Race(NewProject):
        model_version = "race-model"

        def identify(self, context):
            result = super().identify(context)
            gate.wait(timeout=10)
            return result

    service = IdentityService(connection_factory, evidence_ledger, object_registry, Race())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: service.resolve(
                    tenant, _principal(tenant), evidence.evidence_id, "same:1"
                ),
                range(2),
            )
        )
    assert results[0] == results[1]
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1
        assert c.execute("SELECT status FROM objects.identity_runs").fetchone()[0] == "completed"


def test_rejected_proposal_retains_output_without_canonical_effects(
    connection_factory, evidence_ledger, object_registry, tenant
):
    class Wrong(NewProject):
        def identify(self, context):
            output = super().identify(context)
            bad = output.proposals[0].model_copy(update={"support": ()})
            return IdentityOutput(proposals=(bad,))

    e = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, Wrong())
    with pytest.raises(IdentityValidationError):
        service.resolve(tenant, _principal(tenant), e.evidence_id, "invalid:1")
    with connection_factory() as c:
        assert c.execute("SELECT output_json IS NOT NULL FROM objects.identity_runs").fetchone()[0]
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 0


def test_later_context_requires_explicit_new_as_of_decision(
    connection_factory, evidence_ledger, object_registry, tenant
):
    first = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NewProject())
    service.resolve(tenant, _principal(tenant), first.evidence_id, "create:1")
    old = _commit_evidence(evidence_ledger, tenant, "I will take that work.", "old")
    later = _commit_evidence(evidence_ledger, tenant, "That work means Lantern.", "later")

    class Reference:
        model_version = "reference"

        def identify(self, context):
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        mention=Mention(text="that work", start=12, end=21),
                        action="match",
                        targets=(str(context.candidates[0].object_id),),
                        reason="later clarification",
                        support=(
                            IdentitySupport(
                                evidence_id=later.evidence_id, quote=later.candidate.content
                            ),
                        ),
                    ),
                )
            )

    service = IdentityService(connection_factory, evidence_ledger, object_registry, Reference())
    with pytest.raises(IdentityValidationError):
        service.resolve(
            tenant,
            _principal(tenant),
            old.evidence_id,
            "historical",
            context_ids=(later.evidence_id,),
        )
    result = service.resolve(
        tenant,
        _principal(tenant),
        old.evidence_id,
        "clarified",
        context_ids=(later.evidence_id,),
        as_of_sequence=later.evidence_sequence,
    )
    assert result.binding_ids


def test_descriptive_exact_label_requires_contextual_decision(
    connection_factory, evidence_ledger, object_registry, tenant
):
    first = _commit_evidence(evidence_ledger, tenant, "Start Lantern.", "start")
    model = NewProject()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    initial = service.resolve(tenant, _principal(tenant), first.evidence_id, "create")
    mention = _commit_evidence(evidence_ledger, tenant, "Lantern", "mention")

    class BareLabel:
        model_version = "bare-label-v4"
        calls = 0

        def identify(self, context):
            self.calls += 1
            assert context.candidates[0].evidence
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        mention=Mention(text="Lantern", start=0, end=7),
                        action="unresolved",
                        reason="The isolated label does not identify its local referent.",
                    ),
                )
            )

    contextual = BareLabel()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, contextual)
    result = service.resolve(tenant, _principal(tenant), mention.evidence_id, "exact")
    assert contextual.calls == 1
    assert not result.created_object_ids
    binding = object_registry.get_binding(tenant, result.binding_ids[0], _principal(tenant))
    assert binding.object_ids == ()
    assert initial.created_object_ids


def test_whitespace_reanchoring_commits_and_replays_without_new_model_call(
    connection_factory, evidence_ledger, object_registry, tenant
):
    class Collapsed(NewProject):
        def identify(self, context):
            output = super().identify(context)
            p = output.proposals[0]
            return output.model_copy(
                update={
                    "proposals": (
                        p.model_copy(
                            update={
                                "support": (
                                    p.support[0].model_copy(update={"quote": "Start Lantern."}),
                                )
                            }
                        ),
                    )
                }
            )

    e = _commit_evidence(evidence_ledger, tenant, "Start\nLantern.", "wrapped")
    model = Collapsed()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    result = service.resolve(tenant, _principal(tenant), e.evidence_id, "wrapped")
    assert len(result.created_object_ids) == 1 and len(result.binding_ids) == 1
    assert service.resolve(tenant, _principal(tenant), e.evidence_id, "wrapped") == result
    assert model.calls == 1


def test_unanchored_mentions_are_durable_unresolved_without_fake_bindings(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from fyralis.objects import (
        IdentityMention,
        IdentityModelOutput,
        IdentityModelProposal,
        anchor_identity_output,
    )

    class AmbiguousLocation:
        model_version = "test-anchor-v2"
        calls = 0

        def identify(self, context):
            self.calls += 1
            return anchor_identity_output(
                context,
                IdentityModelOutput(
                    proposals=(
                        IdentityModelProposal(
                            mention=IdentityMention(text="Alex", quote="Alex."),
                            action="unresolved",
                            reason="group ambiguous",
                        ),
                    )
                ),
            )

    e = _commit_evidence(evidence_ledger, tenant, "Alex. Alex.", "repeat")
    model = AmbiguousLocation()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    result = service.resolve(tenant, _principal(tenant), e.evidence_id, "repeat")
    assert result.unresolved_count == 1
    assert result.binding_ids == () and result.created_object_ids == ()
    assert service.resolve(tenant, _principal(tenant), e.evidence_id, "repeat") == result
    assert model.calls == 1
    with connection_factory() as c:
        saved = c.execute(
            "SELECT output_json FROM objects.identity_runs WHERE command_id='repeat'"
        ).fetchone()[0]
        assert len(saved["unanchored_mentions"]) == 1
        assert saved["model_response_json"]
        assert (
            c.execute("SELECT count(*) FROM objects.evidence_binding_decisions").fetchone()[0] == 0
        )


@pytest.mark.parametrize(
    "action,kind,posting_count,unresolved",
    [("match", "resolved", 2, 0), ("ambiguous", "ambiguous", 0, 1)],
)
def test_collective_members_and_ambiguous_alternatives_remain_distinct(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    action,
    kind,
    posting_count,
    unresolved,
):
    from fyralis.objects import RegisterObjectRequest

    ids = tuple(
        object_registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=ObjectKind.SYSTEM, canonical_name=name),
            name,
        ).object.object_id
        for name in ("Fixed", "Adaptive")
    )
    source = _commit_evidence(evidence_ledger, tenant, "Both need testing.", "collective")

    class Pair:
        model_version = "pair-test"
        calls = 0

        def identify(self, context):
            self.calls += 1
            return IdentityOutput(
                proposals=(
                    IdentityProposal(
                        mention=Mention(text="Both", start=0, end=4),
                        action=action,
                        targets=tuple(str(i) for i in ids),
                        support=(
                            IdentitySupport(
                                evidence_id=source.evidence_id, quote="Both need testing."
                            ),
                        ),
                        reason="jointly identified members"
                        if action == "match"
                        else "competing alternatives",
                    ),
                )
            )

    model = Pair()
    service = IdentityService(connection_factory, evidence_ledger, object_registry, model)
    principal = _principal(tenant)
    result = service.resolve(tenant, principal, source.evidence_id, "pair")
    binding = object_registry.get_binding(tenant, result.binding_ids[0], principal)
    assert binding.resolution_kind.value == kind
    assert set(binding.object_ids) == set(ids)
    assert result.unresolved_count == unresolved
    assert service.resolve(tenant, principal, source.evidence_id, "pair") == result
    assert model.calls == 1
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM objects.evidence_object_postings WHERE binding_id=%s",
                (binding.binding_id,),
            ).fetchone()[0]
            == posting_count
        )
    service.invalidate_support(tenant, principal, source.evidence_id, "invalidate-pair")
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM objects.evidence_object_postings WHERE binding_id=%s "
                "AND valid_until_binding_sequence IS NULL",
                (binding.binding_id,),
            ).fetchone()[0]
            == 0
        )
