"""Native authorship is attributed context, separate from Evidence subject bindings."""

from fyralis.foundation import RunId, SourceInstanceId
from fyralis.objects import AddSourceReferenceRequest, ObjectKind, SourceReferenceInput
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def test_registered_author_is_projected_without_becoming_subject(
    retrieval, evidence_ledger, object_registry, tenant
):
    owner = register_object(object_registry, tenant, "Atlas", "atlas")
    author = register_object(object_registry, tenant, "Maya Rao", "maya", kind=ObjectKind.PERSON)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="update",
        author="U01",
        content='Atlas review: I need support. Sam said "I completed it." We are investigating.',
    )
    bind_objects(object_registry, evidence, (owner,), principal(tenant))
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=author.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId("chat"), namespace="author", value="U01"
            ),
        ),
        "native-author",
    )
    viewer = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("author"),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    item = context.visible_evidence[0]
    objects = {o.canonical_name: o.handle for o in context.resolved_objects}
    assert item.author_object_handle == objects["Maya Rao"]
    assert item.bound_object_handles == (objects["Atlas"],)
    exposed = retrieval.expose(tenant, viewer, context).evidence[0]
    assert exposed.author_object_id == author.object_id
    assert exposed.bound_object_ids == (owner.object_id,)
    # Trusted admission resolves canonical metadata, even if a display author is spoofed.
    forged = context.model_copy(
        update={
            "visible_evidence": (
                item.model_copy(update={"author_object_handle": objects["Atlas"]}),
            )
        }
    )
    assert retrieval.expose(tenant, viewer, forged).evidence[0].author_object_id == author.object_id
    hydration = retrieval.hydrate_evidence(
        tenant, viewer, context.snapshot, (evidence.evidence_id,)
    )
    assert hydration.evidence[0].author_object_handle == objects["Maya Rao"]


def test_unregistered_locator_and_later_registration_do_not_retroactively_attribute(
    retrieval, evidence_ledger, object_registry, tenant
):
    author = register_object(object_registry, tenant, "Maya Rao", "maya", kind=ObjectKind.PERSON)
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="chat",
        item="update",
        author="Maya Rao",
        content="I need support.",
    )
    viewer = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("before-registration"),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    assert context.visible_evidence[0].author_object_handle is None
    object_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=author.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId("chat"), namespace="author", value="Maya Rao"
            ),
        ),
        "later-author",
    )
    assert retrieval.expose(tenant, viewer, context).evidence[0].author_object_id is None
    assert (
        retrieval.hydrate_evidence(tenant, viewer, context.snapshot, (evidence.evidence_id,))
        .evidence[0]
        .author_object_handle
        is None
    )
    assert "author_object_handle" not in context.visible_evidence[0].model_dump(mode="json")
