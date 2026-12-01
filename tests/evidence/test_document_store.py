import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentCommandConflict,
    DocumentEntitlement,
    DocumentHeadConflict,
    DocumentOccurrence,
    DocumentOutboxClaimConflict,
    DocumentRevisionConflict,
    DocumentRouteStatus,
    EntitlementCapability,
    EvidenceLedger,
    PriorDocumentSection,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.evidence.document_payload import (
    document_entitlement_digest,
    document_entitlement_state_digest,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)


class InjectedFailure(RuntimeError):
    pass


class FailAt:
    def __init__(self, point: str) -> None:
        self.point = point

    def hit(self, point: str) -> None:
        if point == self.point:
            raise InjectedFailure(point)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _principal(tenant: TenantId, name: str = "reader", *groups: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(name),
        compartments=frozenset(groups),
        policy_version=1,
    )


def _entitlement(
    *,
    principals: tuple[str, ...] = ("reader",),
    groups: tuple[str, ...] = (),
    capability: EntitlementCapability = EntitlementCapability.FINE_GRAINED,
    observed_at: datetime = datetime(2026, 8, 12, tzinfo=UTC),
    source_acl_version: str | None = None,
) -> DocumentEntitlement:
    return DocumentEntitlement(
        capability=capability,
        tenant_visible=capability == EntitlementCapability.COARSE_ORGANIZATION,
        allowed_principal_ids=(
            principals if capability == EntitlementCapability.FINE_GRAINED else ()
        ),
        allowed_group_ids=groups if capability == EntitlementCapability.FINE_GRAINED else (),
        source_acl_version=source_acl_version,
        observed_at=observed_at,
    )


def _occurrence(
    tenant: TenantId,
    blocks: tuple[DocumentBlock, ...],
    *,
    revision: str,
    predecessor: str | None = None,
    entitlement: DocumentEntitlement | None = None,
    deleted: bool = False,
    attributes: tuple[tuple[str, str], ...] = (),
) -> DocumentOccurrence:
    return DocumentOccurrence(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("docs"),
        document_key="operating-plan",
        revision_key=revision,
        predecessor_revision_key=predecessor,
        revision_order=int(revision[1:]),
        title="Operating Plan",
        source_locator="https://docs.example/operating-plan",
        mime_type="application/vnd.example.document",
        source_updated_at=datetime(2026, 8, 12, tzinfo=UTC),
        access=AccessLabel(tenant_id=tenant),
        entitlement=entitlement or _entitlement(),
        is_deleted=deleted,
        raw_content_digest=_digest(revision + "-raw"),
        blocks=blocks,
        attributes=attributes,
    )


def _first_blocks() -> tuple[DocumentBlock, ...]:
    return (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Support",
            heading_level=1,
            native_block_id="h-support",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="Support plans to hire twelve people.",
            native_block_id="support",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Sales",
            heading_level=1,
            native_block_id="h-sales",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="Sales plans to hire eight people.",
            native_block_id="sales",
        ),
    )


def _prior(manifest: object) -> tuple[PriorDocumentSection, ...]:
    return tuple(
        PriorDocumentSection(
            section_key=section.section_key,
            ordinal=section.ordinal,
            heading_path=section.heading_path,
            content_digest=section.content_digest,
            native_block_ids=section.native_block_ids,
            evidence_id=section.evidence_id,
        )
        for section in manifest.sections  # type: ignore[attr-defined]
    )


def _ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    *,
    fault: FailAt | None = None,
) -> EvidenceLedger:
    ledger = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=fault,
    )
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("docs"),
            descriptor_version=1,
            source_type="synthetic-documents",
            semantic_role="company knowledge base",
            authority_notes="authoritative source documents",
            freshness_notes="provider-free fixture",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    return ledger


def test_document_revision_activates_atomically_without_singleton_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    normalized = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    receipt = ledger.append_document_revision(normalized, "doc-r1")

    assert receipt.section_count == 2
    assert receipt.added_sections == 2
    assert len(receipt.inserted_evidence) == 2
    assert receipt.route_event_id is not None
    manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
    )
    assert manifest is not None
    assert manifest.revision_key == "r1"
    assert tuple(section.evidence_id for section in manifest.sections) == tuple(
        evidence.evidence_id for evidence in receipt.inserted_evidence
    )
    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant, "outsider"),
        )
        is None
    )

    with psycopg.connect(postgres_database_url) as connection:
        generic = connection.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()
        document = connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox"
        ).fetchone()
        assert generic == (0,)
        assert document == (1,)


def test_document_manifest_requires_arrival_access_and_current_entitlement(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    occurrence = _occurrence(tenant, _first_blocks(), revision="r1").model_copy(
        update={
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"finance"}),
            )
        }
    )
    ledger.append_document_revision(normalize_document(occurrence), "doc-restricted-r1")

    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant),
        )
        is None
    )
    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant, "reader", "finance"),
        )
        is not None
    )


def test_revision_reuses_unchanged_and_routes_only_added_changed_removed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    first = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    first_receipt = ledger.append_document_revision(first, "doc-r1")
    first_manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
    )
    assert first_manifest is not None
    second_blocks = (
        _first_blocks()[0],
        _first_blocks()[1].model_copy(update={"text": "Support plans to hire fourteen people."}),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text="Engineering",
            heading_level=1,
            native_block_id="h-engineering",
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text="Engineering plans to hire twenty people.",
            native_block_id="engineering",
        ),
    )
    second = normalize_document(
        _occurrence(tenant, second_blocks, revision="r2", predecessor="r1"),
        prior_sections=_prior(first_manifest),
    )
    second_receipt = ledger.append_document_revision(second, "doc-r2")

    assert second_receipt.added_sections == 1
    assert second_receipt.changed_sections == 1
    assert second_receipt.removed_sections == 1
    assert len(second_receipt.inserted_evidence) == 2
    claimed = ledger.claim_document_outbox(
        tenant,
        "document-worker",
        10,
        instant + timedelta(minutes=1),
    )
    assert len(claimed) == 2
    second_route = next(item for item in claimed if item.revision_key == "r2")
    assert [member.change_kind.value for member in second_route.members] == [
        "changed",
        "added",
        "removed",
    ]
    old_sales = first_receipt.inserted_evidence[1]
    assert ledger.get(tenant, old_sales.evidence_id, _principal(tenant)) is None
    historical = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
        revision_key="r1",
    )
    assert historical is not None
    assert historical.revision_key == "r1"
    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant, "outsider"),
            revision_key="r1",
        )
        is None
    )


def test_exact_replay_is_idempotent_and_changed_replay_fails(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    normalized = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    first = ledger.append_document_revision(normalized, "doc-r1")
    assert ledger.append_document_revision(normalized, "doc-r1") == first
    duplicate_delivery = ledger.append_document_revision(normalized, "doc-r1-duplicate")
    assert duplicate_delivery.generation == first.generation
    assert duplicate_delivery.inserted_evidence == first.inserted_evidence

    changed = normalized.model_copy(
        update={"occurrence": normalized.occurrence.model_copy(update={"title": "Changed title"})}
    )
    with pytest.raises(DocumentCommandConflict, match="command replay"):
        ledger.append_document_revision(changed, "doc-r1")
    with pytest.raises(DocumentRevisionConflict, match="immutable"):
        ledger.append_document_revision(changed, "another-command")


@pytest.mark.parametrize(
    "changed_field",
    (
        "access",
        "attributes",
        "entitlement",
        "mime_type",
        "revision_order",
        "source_locator",
        "source_updated_at",
    ),
)
def test_revision_identity_replay_rejects_every_changed_immutable_request_field(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    changed_field: str,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    normalized = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    ledger.append_document_revision(normalized, "doc-r1")
    updates: dict[str, object] = {
        "access": AccessLabel(
            tenant_id=tenant,
            required_compartments=frozenset({"finance"}),
        ),
        "attributes": (("classification", "internal"),),
        "entitlement": _entitlement(
            principals=("other-reader",),
            observed_at=datetime(2026, 8, 13, tzinfo=UTC),
        ),
        "mime_type": "text/plain",
        "revision_order": 99,
        "source_locator": "https://docs.example/changed-location",
        "source_updated_at": datetime(2026, 8, 13, tzinfo=UTC),
    }
    changed = normalized.model_copy(
        update={
            "occurrence": normalized.occurrence.model_copy(
                update={changed_field: updates[changed_field]}
            )
        }
    )

    with pytest.raises(DocumentRevisionConflict, match="immutable"):
        ledger.append_document_revision(changed, f"doc-r1-changed-{changed_field}")


def test_document_occurrence_contract_and_store_require_total_revision_order(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    occurrence = _occurrence(tenant, _first_blocks(), revision="r1")
    payload = occurrence.model_dump(mode="python")
    del payload["revision_order"]
    with pytest.raises(ValidationError, match="revision_order"):
        DocumentOccurrence.model_validate(payload)

    ledger = _ledger(connection_factory, instant, tenant)
    unchecked = occurrence.model_copy(update={"revision_order": None})
    with pytest.raises(DocumentHeadConflict, match="total revision order"):
        ledger.append_document_revision(normalize_document(unchecked), "doc-without-order")


@pytest.mark.parametrize("attributes", [((" ", "value"),), (("key", " "),)])
def test_document_occurrence_rejects_blank_lineage_attributes(
    tenant: TenantId,
    attributes: tuple[tuple[str, str], ...],
) -> None:
    with pytest.raises(ValidationError, match="document attributes cannot be blank"):
        _occurrence(tenant, _first_blocks(), revision="r1", attributes=attributes)


def test_document_revision_order_must_strictly_increase(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    first = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    ledger.append_document_revision(first, "doc-r1")
    first_manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
    )
    assert first_manifest is not None
    nonadvancing = _occurrence(
        tenant,
        _first_blocks(),
        revision="r2",
        predecessor="r1",
    ).model_copy(update={"revision_order": 1})

    with pytest.raises(DocumentHeadConflict, match="order did not advance"):
        ledger.append_document_revision(
            normalize_document(nonadvancing, prior_sections=_prior(first_manifest)),
            "doc-r2",
        )


@pytest.mark.parametrize(
    "point",
    (
        "after_document_catalog_increment",
        "after_document_revision_insert",
        "after_document_revision_attributes",
        "after_document_evidence_sequence",
        "after_document_evidence_insert",
        "after_document_manifest_insert",
        "after_document_head_transition",
        "after_document_head_update",
        "after_document_route_insert",
        "after_document_receipt_insert",
    ),
)
def test_document_write_faults_leave_no_partial_revision(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
    point: str,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant, fault=FailAt(point))
    normalized = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    with pytest.raises(InjectedFailure, match=point):
        ledger.append_document_revision(normalized, "doc-r1")

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revisions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_revision_attributes"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM evidence.document_heads").fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox"
        ).fetchone() == (0,)


def test_current_document_attribute_lineage_is_atomic_and_tracks_the_head(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    first = normalize_document(
        _occurrence(
            tenant,
            _first_blocks(),
            revision="r1",
            attributes=(("provider_parent", "scope-a"),),
        )
    )
    ledger.append_document_revision(first, "doc-r1")
    other_tenant = TenantId("tenant-other")
    other_ledger = _ledger(connection_factory, instant, other_tenant)
    other_ledger.append_document_revision(
        normalize_document(
            _occurrence(
                other_tenant,
                _first_blocks(),
                revision="r1",
                attributes=(("provider_parent", "scope-a"),),
            )
        ),
        "other-doc-r1",
    )

    assert ledger.current_document_keys_by_attribute(
        tenant,
        SourceInstanceId("docs"),
        "provider_parent",
        "scope-a",
    ) == ("operating-plan",)
    assert other_ledger.current_document_keys_by_attribute(
        other_tenant,
        SourceInstanceId("docs"),
        "provider_parent",
        "scope-a",
    ) == ("operating-plan",)
    with pytest.raises(ValueError, match="attribute_key cannot be blank"):
        ledger.current_document_keys_by_attribute(tenant, SourceInstanceId("docs"), " ", "scope-a")
    with pytest.raises(ValueError, match="attribute_value cannot be blank"):
        ledger.current_document_keys_by_attribute(
            tenant, SourceInstanceId("docs"), "provider_parent", " "
        )

    first_manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
    )
    assert first_manifest is not None
    second = normalize_document(
        _occurrence(
            tenant,
            _first_blocks(),
            revision="r2",
            predecessor="r1",
            attributes=(("provider_parent", "scope-b"),),
        ),
        prior_sections=_prior(first_manifest),
    )
    ledger.append_document_revision(second, "doc-r2")

    assert (
        ledger.current_document_keys_by_attribute(
            tenant,
            SourceInstanceId("docs"),
            "provider_parent",
            "scope-a",
        )
        == ()
    )
    assert ledger.current_document_keys_by_attribute(
        tenant,
        SourceInstanceId("docs"),
        "provider_parent",
        "scope-b",
    ) == ("operating-plan",)
    skipped = ledger.append_document_entitlement_if_current_attribute(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=datetime(2026, 8, 12, 0, 2, tzinfo=UTC),
        ),
        "stale-scope-a-restriction",
        attribute_key="provider_parent",
        attribute_value="scope-a",
    )
    assert skipped is None
    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant),
        )
        is not None
    )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            """
            SELECT revision_key, attribute_key, attribute_value
            FROM evidence.document_revision_attributes
            WHERE tenant_id = %s
            ORDER BY revision_key, attribute_key
            """,
            (str(tenant),),
        ).fetchall() == [
            ("r1", "provider_parent", "scope-a"),
            ("r2", "provider_parent", "scope-b"),
        ]


def test_permission_tightening_immediately_hides_document_evidence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    normalized = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    receipt = ledger.append_document_revision(normalized, "doc-r1")
    evidence_id = receipt.inserted_evidence[0].evidence_id
    assert ledger.get(tenant, evidence_id, _principal(tenant)) is not None

    revoked = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC),
        ),
        "revoke",
    )
    assert revoked.changed
    assert ledger.get(tenant, evidence_id, _principal(tenant)) is None
    assert ledger.through_sequence(tenant, 100, _principal(tenant)) == ()

    group_grant = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            principals=(),
            groups=("group:support",),
            observed_at=datetime(2026, 8, 12, 0, 2, tzinfo=UTC),
        ),
        "grant-support",
    )
    assert group_grant.entitlement_version > revoked.entitlement_version
    assert (
        ledger.get(
            tenant,
            evidence_id,
            _principal(tenant, "support-user", "group:support"),
        )
        is not None
    )
    assert ledger.get(tenant, evidence_id, _principal(tenant, "outsider")) is None


def test_current_heads_match_historical_visibility_through_acl_and_revision_lifecycle(
    connection_factory, instant, tenant
):
    ledger = _ledger(connection_factory, instant, tenant)
    source = SourceInstanceId("docs")
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")), "heads-r1"
    )
    original = tuple(item.evidence_id for item in receipt.inserted_evidence)
    readers = (
        _principal(tenant),
        _principal(tenant, "outsider"),
        _principal(tenant, "support", "group:support"),
    )
    with connection_factory() as c:
        frozen_catalog = c.execute(
            "SELECT last_catalog_version FROM evidence.document_catalog_versions WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]
        frozen_acl = c.execute(
            "SELECT last_entitlement_version FROM evidence.document_entitlement_versions "
            "WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]

    def check(ids, allowed):
        for reader, expected in zip(readers, allowed, strict=True):
            with connection_factory() as c:
                rows = c.execute(
                    "SELECT evidence_id,evidence.current_document_evidence_visible("
                    "tenant_id,evidence_id,%s,%s),evidence.document_evidence_visible_at("
                    "tenant_id,evidence_id,%s,%s,"
                    "(SELECT last_catalog_version FROM evidence.document_catalog_versions "
                    "WHERE tenant_id=%s),(SELECT last_entitlement_version "
                    "FROM evidence.document_entitlement_versions WHERE tenant_id=%s)) "
                    "FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                    (
                        str(reader.principal_id),
                        sorted(reader.compartments),
                        str(reader.principal_id),
                        sorted(reader.compartments),
                        str(tenant),
                        str(tenant),
                        str(tenant),
                        list(ids),
                    ),
                ).fetchall()
            assert len(rows) == len(ids)
            assert all(current == historical == expected for _, current, historical in rows)
            assert ledger.visible_ids(tenant, ids, reader) == (
                frozenset(ids) if expected else set()
            )
            assert len(ledger.get_many(tenant, ids, reader)) == (len(ids) if expected else 0)

    check(original, (True, False, False))
    for minute, entitlement, expected in (
        (1, _entitlement(capability=EntitlementCapability.UNAVAILABLE), (False, False, False)),
        (2, _entitlement(principals=(), groups=("group:support",)), (False, False, True)),
        (3, _entitlement(capability=EntitlementCapability.COARSE_ORGANIZATION), (True, True, True)),
        (4, _entitlement(), (True, False, False)),
    ):
        ledger.append_document_entitlement(
            tenant,
            source,
            "operating-plan",
            entitlement.model_copy(
                update={"observed_at": datetime(2026, 8, 12, 0, minute, tzinfo=UTC)}
            ),
            f"heads-acl-{minute}",
        )
        check(original, expected)
    blocks = tuple(
        block.model_copy(update={"text": block.text + " Revised."}) for block in _first_blocks()
    )
    first_manifest = ledger.document_manifest(tenant, source, "operating-plan", readers[0])
    assert first_manifest is not None
    revised = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                blocks,
                revision="r2",
                predecessor="r1",
                entitlement=_entitlement(observed_at=datetime(2026, 8, 12, 0, 5, tzinfo=UTC)),
            ),
            prior_sections=_prior(first_manifest),
        ),
        "heads-r2",
    )
    revised_ids = tuple(item.evidence_id for item in revised.inserted_evidence)
    assert revised_ids and set(revised_ids).isdisjoint(original)
    check(original, (False, False, False))
    check(revised_ids, (True, False, False))
    revised_manifest = ledger.document_manifest(tenant, source, "operating-plan", readers[0])
    assert revised_manifest is not None
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                (),
                revision="r3",
                predecessor="r2",
                deleted=True,
                entitlement=_entitlement(observed_at=datetime(2026, 8, 12, 0, 6, tzinfo=UTC)),
            ),
            prior_sections=_prior(revised_manifest),
        ),
        "heads-delete",
    )
    check(revised_ids, (False, False, False))
    with connection_factory() as c:
        assert c.execute(
            "SELECT bool_and(evidence.document_evidence_visible_at(tenant_id,evidence_id,"
            "%s,'{}',%s,%s)) FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)",
            (str(readers[0].principal_id), frozen_catalog, frozen_acl, str(tenant), list(original)),
        ).fetchone() == (True,)
    assert not ledger.visible_ids(TenantId("other"), original, readers[0])
    assert ledger.get(tenant, original[0], _principal(TenantId("other"))) is None


def test_older_acl_observation_cannot_undo_a_newer_revocation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    evidence_id = receipt.inserted_evidence[0].evidence_id
    revoked_at = datetime(2026, 8, 12, 0, 2, tzinfo=UTC)
    revoked = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=revoked_at,
            source_acl_version="acl-3",
        ),
        "revoke-newer",
    )
    delayed_grant = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC),
            source_acl_version="acl-2",
        ),
        "grant-older",
    )

    assert not delayed_grant.changed
    assert delayed_grant.entitlement_version == revoked.entitlement_version
    assert ledger.get(tenant, evidence_id, _principal(tenant)) is None
    with psycopg.connect(postgres_database_url) as connection:
        head = connection.execute(
            """
            SELECT entitlement_version, last_observed_at
            FROM evidence.document_entitlement_heads
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
        transitions = connection.execute(
            """
            SELECT count(*) FROM evidence.document_entitlement_transitions
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
    assert head == (revoked.entitlement_version, revoked_at)
    assert transitions == (2,)


def test_concurrent_acl_delivery_converges_on_newest_observation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    evidence_id = receipt.inserted_evidence[0].evidence_id
    barrier = Barrier(3)

    def append(entitlement: DocumentEntitlement, command_id: str) -> object:
        barrier.wait()
        return ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            entitlement,
            command_id,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        older = executor.submit(
            append,
            _entitlement(
                principals=("stale-reader",),
                observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC),
            ),
            "concurrent-older-grant",
        )
        newer = executor.submit(
            append,
            _entitlement(
                capability=EntitlementCapability.UNAVAILABLE,
                observed_at=datetime(2026, 8, 12, 0, 2, tzinfo=UTC),
            ),
            "concurrent-newer-revoke",
        )
        barrier.wait()
        older.result()
        newer.result()

    assert ledger.get(tenant, evidence_id, _principal(tenant)) is None
    assert ledger.get(tenant, evidence_id, _principal(tenant, "stale-reader")) is None


def test_unchanged_acl_advances_watermark_and_blocks_intermediate_stale_change(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    evidence_id = receipt.inserted_evidence[0].evidence_id
    watermark = datetime(2026, 8, 12, 0, 3, tzinfo=UTC)
    unchanged = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(observed_at=watermark),
        "unchanged-newer",
    )
    stale_revoke = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=datetime(2026, 8, 12, 0, 2, tzinfo=UTC),
        ),
        "stale-revoke",
    )

    assert not unchanged.changed
    assert not stale_revoke.changed
    assert stale_revoke.entitlement_version == unchanged.entitlement_version
    assert ledger.get(tenant, evidence_id, _principal(tenant)) is not None
    with psycopg.connect(postgres_database_url) as connection:
        head = connection.execute(
            """
            SELECT last_observed_at FROM evidence.document_entitlement_heads
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
        transitions = connection.execute(
            """
            SELECT count(*) FROM evidence.document_entitlement_transitions
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
    assert head == (watermark,)
    assert transitions == (1,)


def test_equal_time_conflicting_acl_fails_closed_without_changing_visibility(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    evidence_id = receipt.inserted_evidence[0].evidence_id

    with pytest.raises(DocumentHeadConflict, match="conflicts at the current observation time"):
        ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _entitlement(
                capability=EntitlementCapability.UNAVAILABLE,
                observed_at=datetime(2026, 8, 12, tzinfo=UTC),
            ),
            "same-time-conflict",
        )

    assert ledger.get(tenant, evidence_id, _principal(tenant)) is not None


def test_document_revision_with_stale_acl_cannot_reopen_document(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    first = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    ledger.append_document_revision(first, "doc-r1")
    first_manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _principal(tenant),
    )
    assert first_manifest is not None
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=datetime(2026, 8, 12, 0, 2, tzinfo=UTC),
        ),
        "revoke-newer",
    )
    stale_occurrence = _occurrence(
        tenant,
        _first_blocks(),
        revision="r2",
        predecessor="r1",
        entitlement=_entitlement(observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC)),
    )
    second = ledger.append_document_revision(
        normalize_document(stale_occurrence, prior_sections=_prior(first_manifest)),
        "doc-r2",
    )

    assert second.entitlement_version == 2
    assert (
        ledger.document_manifest(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _principal(tenant),
        )
        is None
    )


def test_entitlement_command_replay_is_bound_to_document_target(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    other_occurrence = _occurrence(tenant, _first_blocks(), revision="r1").model_copy(
        update={
            "document_key": "strategy",
            "source_locator": "https://docs.example/strategy",
            "raw_content_digest": _digest("strategy-r1-raw"),
        }
    )
    ledger.append_document_revision(normalize_document(other_occurrence), "strategy-r1")
    entitlement = _entitlement(observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC))
    first = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        entitlement,
        "shared-command",
    )

    with pytest.raises(DocumentCommandConflict, match="command replay"):
        ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("docs"),
            "strategy",
            entitlement,
            "shared-command",
        )

    assert first.document_key == "operating-plan"


def test_entitlement_request_digest_binds_full_target_and_observation() -> None:
    entitlement = _entitlement()
    digests = {
        document_entitlement_digest(
            tenant,
            source,
            document,
            value,
            active=True,
        )
        for tenant, source, document, value in (
            ("tenant-a", "docs", "plan", entitlement),
            ("tenant-b", "docs", "plan", entitlement),
            ("tenant-a", "notion", "plan", entitlement),
            ("tenant-a", "docs", "strategy", entitlement),
            (
                "tenant-a",
                "docs",
                "plan",
                entitlement.model_copy(update={"observed_at": datetime(2026, 8, 13, tzinfo=UTC)}),
            ),
        )
    }

    assert len(digests) == 5


@pytest.mark.parametrize(
    "point",
    (
        "after_document_entitlement_transition",
        "after_document_entitlement_head_update",
        "after_document_entitlement_receipt",
    ),
)
def test_entitlement_transition_faults_roll_back_state_and_retry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    point: str,
) -> None:
    baseline = _ledger(connection_factory, instant, tenant)
    receipt = baseline.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    evidence_id = receipt.inserted_evidence[0].evidence_id
    entitlement = _entitlement(
        capability=EntitlementCapability.UNAVAILABLE,
        observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC),
    )
    failing = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=FailAt(point),
    )

    with pytest.raises(InjectedFailure, match=point):
        failing.append_document_entitlement(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            entitlement,
            "revoke",
        )
    assert baseline.get(tenant, evidence_id, _principal(tenant)) is not None

    retried = baseline.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        entitlement,
        "revoke",
    )
    assert retried.changed
    assert baseline.get(tenant, evidence_id, _principal(tenant)) is None


def test_entitlement_watermark_fault_rolls_back_and_retry_advances_it(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    baseline = _ledger(connection_factory, instant, tenant)
    baseline.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    observed_at = datetime(2026, 8, 12, 0, 1, tzinfo=UTC)
    failing = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=FailAt("after_document_entitlement_watermark_update"),
    )

    with pytest.raises(InjectedFailure, match="watermark"):
        failing.append_document_entitlement(
            tenant,
            SourceInstanceId("docs"),
            "operating-plan",
            _entitlement(observed_at=observed_at),
            "observe",
        )
    with psycopg.connect(postgres_database_url) as connection:
        before_retry = connection.execute(
            """
            SELECT last_observed_at FROM evidence.document_entitlement_heads
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
    assert before_retry == (datetime(2026, 8, 12, tzinfo=UTC),)

    receipt = baseline.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        _entitlement(observed_at=observed_at),
        "observe",
    )
    assert not receipt.changed
    with psycopg.connect(postgres_database_url) as connection:
        after_retry = connection.execute(
            """
            SELECT last_observed_at FROM evidence.document_entitlement_heads
            WHERE tenant_id = %s AND source_instance_id = 'docs'
              AND document_key = 'operating-plan'
            """,
            (str(tenant),),
        ).fetchone()
    assert after_retry == (observed_at,)


def test_legacy_entitlement_receipt_replay_remains_target_checked(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    entitlement = _entitlement(observed_at=datetime(2026, 8, 12, 0, 1, tzinfo=UTC))
    original = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        entitlement,
        "legacy-command",
    )
    legacy_digest = document_entitlement_state_digest(entitlement, active=True)
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            """
            UPDATE evidence.document_entitlement_receipts SET request_digest = %s
            WHERE tenant_id = %s AND command_id = 'legacy-command'
            """,
            (legacy_digest, str(tenant)),
        )

    replay = ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        entitlement,
        "legacy-command",
    )
    assert replay.entitlement_version == original.entitlement_version
    assert replay.request_digest == legacy_digest


def test_document_outbox_requires_lease_owner_to_acknowledge(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")),
        "doc-r1",
    )
    event = ledger.claim_document_outbox(
        tenant,
        "worker-a",
        1,
        instant + timedelta(minutes=1),
    )[0]
    assert event.status == DocumentRouteStatus.PROCESSING
    with pytest.raises(DocumentOutboxClaimConflict):
        ledger.acknowledge_document_outbox(tenant, event.event_id, "worker-b")
    ledger.acknowledge_document_outbox(tenant, event.event_id, "worker-a")
    with connection_factory() as connection:
        routed = connection.execute(
            "SELECT semantic_route, count(*) FROM evidence.route_outbox GROUP BY semantic_route"
        ).fetchall()
    assert routed == [("assimilate", 2)]
    assert (
        ledger.claim_document_outbox(
            tenant,
            "worker-c",
            1,
            instant + timedelta(minutes=1),
        )
        == ()
    )


def test_revision_must_advance_from_current_document_head(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = _ledger(connection_factory, instant, tenant)
    first = normalize_document(_occurrence(tenant, _first_blocks(), revision="r1"))
    ledger.append_document_revision(first, "doc-r1")
    invalid = normalize_document(
        _occurrence(tenant, _first_blocks(), revision="r2", predecessor="wrong"),
        prior_sections=(),
    )
    with pytest.raises(DocumentHeadConflict, match="predecessor"):
        ledger.append_document_revision(invalid, "doc-r2")


def test_document_coordinator_requires_event_and_source_to_match(
    connection_factory, instant, tenant
):
    from fyralis.workflows import DocumentRouteCoordinator

    ledger = _ledger(connection_factory, instant, tenant)
    receipt = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _first_blocks(), revision="r1")), "plant-document"
    )
    event_id = receipt.route_event_id
    assert event_id is not None
    coordinator = DocumentRouteCoordinator(ledger, clock=FrozenClock(instant))
    source = SourceInstanceId("docs")
    wrong_source = coordinator.run_once(
        tenant, "route", event_ids=(event_id,), source_instance_id=SourceInstanceId("other")
    )
    assert wrong_source == ()
    assert coordinator.run_once(tenant, "route", event_ids=(), source_instance_id=source) == ()
    claimed = coordinator.run_once(
        tenant, "route", event_ids=(event_id,), source_instance_id=source
    )
    assert tuple(event.event_id for event in claimed) == (event_id,)
    replay = coordinator.run_once(
        tenant, "restart", event_ids=(event_id,), source_instance_id=source
    )
    assert replay == ()
