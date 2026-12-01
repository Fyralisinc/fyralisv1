import pytest

from fyralis.foundation import EvidenceId, ObjectId, SourceInstanceId
from fyralis.objects import (
    IdentityCandidate,
    IdentityContext,
    IdentityOutput,
    IdentityProposal,
    IdentityService,
    IdentitySource,
    IdentitySupport,
    IdentityValidationError,
    Mention,
    ObjectKind,
    SourceReferenceInput,
    validate_identity_output,
)
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


class NoModel:
    model_version = "admission-test-v1"

    def identify(self, context):
        raise AssertionError("this correction uses the existing conversation, no inference")


def proposal(source, mention_text="Alex Chen", **changes):
    start = source.text.index(mention_text)
    return IdentityProposal(
        **(
            dict(
                action="create",
                mention=Mention(text=mention_text, start=start, end=start + len(mention_text)),
                name=mention_text,
                kind=ObjectKind.PERSON,
                local_id="N1",
                support=(IdentitySupport(evidence_id=source.evidence_id, quote=source.text),),
                reason="Source explicitly introduces a new employee.",
            )
            | changes
        )
    )


def test_same_label_requires_explicit_supported_distinction_without_name_uniqueness():
    source = IdentitySource(
        evidence_id=EvidenceId("e1"),
        text="A different Alex Chen joins the plant; the existing Alex stays.",
    )
    context = IdentityContext(
        trigger=source,
        creation_policy="native-and-distinct-v1",
        candidates=(
            IdentityCandidate(
                object_id=ObjectId("alex1"), name="Alex Chen", kind=ObjectKind.PERSON
            ),
        ),
    )
    create = proposal(source)
    with pytest.raises(IdentityValidationError, match="account for known matching labels"):
        validate_identity_output(context, IdentityOutput(proposals=(create,)))
    distinguished = create.model_copy(update={"distinct_from": ("alex1",)})
    assert validate_identity_output(context, IdentityOutput(proposals=(distinguished,)))
    with pytest.raises(IdentityValidationError, match="issued identity candidates"):
        validate_identity_output(
            context,
            IdentityOutput(
                proposals=(create.model_copy(update={"distinct_from": ("not-issued",)}),)
            ),
        )
    # Pre-policy saved commands retain their original meaning, without adding wire fields.
    old = context.model_copy(update={"creation_policy": None})
    assert validate_identity_output(old, IdentityOutput(proposals=(create,)))
    assert "distinct_from" not in create.model_dump()
    assert "creation_policy" not in old.model_dump()


def test_native_account_duplicate_rejected_then_same_prepared_request_matches_and_replays(
    connection_factory, evidence_ledger, object_registry, tenant
):
    account = "712020:40734b24-84ee-4561-8e6f-d7212321e85c"
    name = "Jira user " + account
    native = _register(
        object_registry,
        tenant,
        name,
        "native",
        kind=ObjectKind.PERSON,
        reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId("object-test-source"),
            namespace="jira.user.id",
            value=account,
        ),
    ).object
    evidence = _commit_evidence(
        evidence_ledger, tenant, f"cc [~accountid:{account}], the new owner for this task", "cc"
    )
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NoModel())
    principal = _principal(tenant)
    prepared = service.prepare(tenant, principal, evidence.evidence_id, "correctable")
    assert prepared.context.candidates[0].native_references
    token = f"[~accountid:{account}]"
    p = proposal(prepared.context.trigger, token, name=name)
    before = object_registry.object_registry_version(tenant)
    with pytest.raises(IdentityValidationError, match="native identity already exists"):
        service.apply_prepared(
            tenant, principal, evidence.evidence_id, "correctable", IdentityOutput(proposals=(p,))
        )
    assert object_registry.object_registry_version(tenant) == before
    match = p.model_copy(
        update=dict(
            action="match", targets=(str(native.object_id),), name=None, kind=None, local_id=None
        )
    )
    output = IdentityOutput(proposals=(match,))
    result = service.apply_prepared(tenant, principal, evidence.evidence_id, "correctable", output)
    assert result.created_object_ids == ()
    assert object_registry.get_binding(tenant, result.binding_ids[0], principal).object_ids == (
        native.object_id,
    )
    assert (
        service.apply_prepared(tenant, principal, evidence.evidence_id, "correctable", output)
        == result
    )
    assert object_registry.object_registry_version(tenant) == before


def test_native_key_is_scoped_and_does_not_forbid_first_introductions_or_related_systems():
    source = IdentitySource(
        evidence_id=EvidenceId("e1"),
        source_instance_id="jira:plant-b",
        text="[~accountid:42] introduces the maintained Kiln system.",
    )
    candidate = IdentityCandidate(
        object_id=ObjectId("person42"),
        name="Jira user 42",
        kind=ObjectKind.PERSON,
        native_references=(
            SourceReferenceInput(
                source_instance_id=SourceInstanceId("jira:plant-a"),
                namespace="jira.user.id",
                value="42",
            ),
        ),
    )
    context = IdentityContext(
        trigger=source, candidates=(candidate,), creation_policy="native-and-distinct-v1"
    )
    assert validate_identity_output(
        context,
        IdentityOutput(proposals=(proposal(source, "[~accountid:42]", name="New colleague"),)),
    )
    assert validate_identity_output(
        context, IdentityOutput(proposals=(proposal(source, "Kiln", kind=ObjectKind.SYSTEM),))
    )


def test_model_introduction_keeps_exact_native_key_and_next_source_cannot_duplicate_it(
    connection_factory, evidence_ledger, object_registry, tenant
):
    from tests.evidence.conftest import candidate, source_descriptor

    source_id = "jira:plant"
    evidence_ledger.register_source(source_descriptor(tenant, source_id))
    service = IdentityService(connection_factory, evidence_ledger, object_registry, NoModel())
    principal = _principal(tenant)
    token = "[~accountid:712020:new-engineer]"
    first = evidence_ledger.append(
        candidate(
            tenant,
            source_id,
            "intro",
            "1",
            content=f"Our new engineer Alice {token} joins the kiln team.",
        ),
        "introduce",
    ).evidence
    context = service.prepare(tenant, principal, first.evidence_id, "first").context
    result = service.apply_prepared(
        tenant,
        principal,
        first.evidence_id,
        "first",
        IdentityOutput(proposals=(proposal(context.trigger, token, name="Alice"),)),
    )
    native_id = result.created_object_ids[0]
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId(source_id),
        namespace="jira.user.id",
        value="712020:new-engineer",
    )
    resolved = object_registry.resolve_source_reference(tenant, reference, principal)
    assert resolved.object_id == native_id
    later = evidence_ledger.append(
        candidate(
            tenant,
            source_id,
            "later",
            "1",
            content=f"Alice Bell {token} now owns kiln compatibility.",
        ),
        "later",
    ).evidence
    prepared = service.prepare(
        tenant, principal, later.evidence_id, "second", compact=True, candidate_names=()
    )
    assert native_id in {c.object_id for c in prepared.context.candidates}
    with pytest.raises(IdentityValidationError, match="native identity already exists"):
        service.apply_prepared(
            tenant,
            principal,
            later.evidence_id,
            "second",
            IdentityOutput(
                proposals=(proposal(prepared.context.trigger, token, name="Alice Bell"),)
            ),
        )
    match = proposal(
        prepared.context.trigger,
        token,
        name=None,
        kind=None,
        local_id=None,
        action="match",
        targets=(str(native_id),),
    )
    assert not service.apply_prepared(
        tenant, principal, later.evidence_id, "second", IdentityOutput(proposals=(match,))
    ).created_object_ids


def test_repeated_new_names_use_local_identity_or_explicit_namesake_distinction():
    source = IdentitySource(
        evidence_id=EvidenceId("e1"), text="Alex Chen joined. A different Alex Chen also joined."
    )
    first = proposal(source)
    second = first.model_copy(
        update=dict(
            local_id="N2",
            mention=Mention(
                text="Alex Chen",
                start=source.text.rindex("Alex Chen"),
                end=source.text.rindex("Alex Chen") + len("Alex Chen"),
            ),
        )
    )
    context = IdentityContext(trigger=source, creation_policy="native-and-distinct-v1")
    with pytest.raises(IdentityValidationError, match="account for known matching labels"):
        validate_identity_output(context, IdentityOutput(proposals=(first, second)))
    second = second.model_copy(update={"distinct_from": ("N1",)})
    assert validate_identity_output(context, IdentityOutput(proposals=(first, second)))
