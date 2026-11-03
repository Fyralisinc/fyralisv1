"""Native fixture actor provisioning; reopening performs authorized reads only."""

from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Contract,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
)
from fyralis.objects import (
    DirectoryIdentity,
    IdentityService,
    Mention,
    ObjectKind,
    SourceReferenceInput,
)
from tests.support.app_identity_ingestion import NoModel


class SessionPerson(Contract):
    principal: PrincipalContext
    actor_object_id: ObjectId


def session_person(connect, runtime, principal, *, reopen: bool = False) -> SessionPerson:
    """Create/load Observer through directory intake, without issuing any tool grant.

    The fixed native directory key, rather than a name search, identifies this fixture
    person. A read-only host must pass ``reopen=True``; missing identity then fails.
    """
    observer = PrincipalContext(
        tenant_id=principal.tenant_id,
        principal_id=PrincipalId("modular-observer"),
        policy_version=principal.policy_version,
    )
    if observer.principal_id == principal.principal_id:
        raise ValueError("Provision Observer from the distinct preparer session")
    source_id = SourceInstanceId("modular-session-directory")
    reference = SourceReferenceInput(
        source_instance_id=source_id, namespace="directory-user", value="observer"
    )
    actor = runtime.objects.resolve_source_reference(principal.tenant_id, reference, principal)
    if actor is None:
        if reopen:
            raise LookupError(
                "Saved Observer identity is unavailable; read-only reopen cannot seed"
            )
        runtime.evidence.register_source(
            SourceDescriptor(
                tenant_id=principal.tenant_id,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type="local_fixture_directory",
                semantic_role="Attributed local qualification identity",
                authority_notes="Native directory identifies this person; grants are separate",
                freshness_notes="Immutable qualification fixture identity",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        text = "- observer | @observer | Observer | Fixture observer; no tool grants"
        start = text.index("Observer")
        SourceIdentityIngestor(
            runtime.evidence,
            IdentityService(connect, runtime.evidence, runtime.objects, NoModel()),
            directory_source=source_id,
        ).ingest(
            EvidenceCandidate(
                tenant_id=principal.tenant_id,
                source_instance_id=source_id,
                source_item_key="observer",
                revision_key="r1",
                kind=EvidenceKind.DOCUMENT,
                content=text,
                author_locator="observer",
                source_locator="fixture://modular/session-directory/observer/r1",
                access=AccessLabel(tenant_id=principal.tenant_id),
            ),
            principal,
            "modular:session:observer",
            directory_entries=(
                DirectoryIdentity(
                    native_id="observer",
                    handle="@observer",
                    name="Observer",
                    mention=Mention(text="Observer", start=start, end=start + len("Observer")),
                ),
            ),
        )
        actor = runtime.objects.resolve_source_reference(principal.tenant_id, reference, principal)
    if actor is None or actor.kind != ObjectKind.PERSON or actor.canonical_name != "Observer":
        raise LookupError("The exact saved fixture identity is not the Observer Person")
    if runtime.objects.get(principal.tenant_id, actor.object_id, observer) is None:
        raise PermissionError("Observer cannot read its own native directory identity")
    return SessionPerson(principal=observer, actor_object_id=actor.object_id)
