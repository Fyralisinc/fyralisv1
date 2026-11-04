from datetime import UTC

from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import EvidenceLedger
from fyralis.objects import IdentityService, ObjectRegistry
from fyralis_evaluation.native_sources import parse_employee_directory
from tests.evidence.conftest import candidate, source_descriptor
from tests.support.app_identity_ingestion import NoModel
from tests.support.objects_postgres_registry import _principal


def test_directory_source_only_registration_and_replay(connection_factory, tenant):
    evidence_ledger = EvidenceLedger(connection_factory)
    evidence_ledger.register_source(source_descriptor(tenant, "directory"))
    registry = ObjectRegistry(connection_factory, evidence_ledger)
    service = IdentityService(connection_factory, evidence_ledger, registry, NoModel())
    from fyralis.foundation import SourceInstanceId

    ingestor = SourceIdentityIngestor(
        evidence_ledger, service, directory_source=SourceInstanceId("directory")
    )
    c = candidate(
        tenant,
        "directory",
        "people",
        "1",
        content="- U01 | @achen | Alex Chen | Engineer\n- U02 | @amorgan | Alex Morgan | Engineer",
    )
    c = c.model_copy(update={"author_locator": "U01"})
    result = ingestor.ingest(
        c, _principal(tenant), "directory:1", directory_entries=parse_employee_directory(c.content)
    )

    def snapshot():
        from psycopg import sql

        with connection_factory() as connection:
            tables = connection.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema='objects' AND table_type='BASE TABLE' ORDER BY table_name"
            ).fetchall()
            return {
                table: sorted(
                    row[0]
                    for row in connection.execute(
                        sql.SQL("SELECT row_to_json(t)::text FROM objects.{} t").format(
                            sql.Identifier(table)
                        )
                    )
                )
                for (table,) in tables
            }

    before = snapshot()
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM objects.object_command_receipts "
                "WHERE command_id='directory:1:author'"
            ).fetchone()[0]
            == 1
        )
    assert len(result.identities.created_object_ids) == 2
    assert (
        ingestor.ingest(
            c,
            _principal(tenant),
            "directory:1",
            directory_entries=parse_employee_directory(c.content),
        )
        == result
    )
    assert snapshot() == before
    assert len(registry.resolve(tenant, "@achen", _principal(tenant)).object_handles) == 1
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2


def test_private_directory_alias_does_not_become_public(connection_factory, tenant):
    from fyralis.evidence import RevisionCapability
    from fyralis.foundation import SourceInstanceId

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(
        source_descriptor(
            tenant, "directory", capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        )
    )
    registry = ObjectRegistry(connection_factory, ledger)
    ingestor = SourceIdentityIngestor(
        ledger,
        IdentityService(connection_factory, ledger, registry, NoModel()),
        directory_source=SourceInstanceId("directory"),
    )
    old = candidate(
        tenant, "directory", "people", "1", order=1, content="- U01 | @achen | Alex Chen | Engineer"
    )
    first = ingestor.ingest(
        old, _principal(tenant), "dir:1", directory_entries=parse_employee_directory(old.content)
    )
    new = candidate(
        tenant,
        "directory",
        "people",
        "2",
        order=2,
        content="- U01 | @secret | Alex Chen | Engineer",
        compartments=frozenset({"private"}),
    )
    second = ingestor.ingest(
        new,
        _principal(tenant, "private"),
        "dir:2",
        directory_entries=parse_employee_directory(new.content),
    )
    assert second.identities.created_object_ids == ()
    assert not registry.resolve(tenant, "@secret", _principal(tenant)).object_handles
    assert registry.resolve(tenant, "@secret", _principal(tenant, "private")).object_handles
    obj = registry.get(tenant, first.identities.created_object_ids[0], _principal(tenant))
    assert "@secret" not in obj.aliases


def test_invalid_directory_is_atomic(connection_factory, tenant):
    import pytest

    from fyralis.objects import IdentityValidationError

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(source_descriptor(tenant, "directory"))
    registry = ObjectRegistry(connection_factory, ledger)
    ingestor = SourceIdentityIngestor(
        ledger, IdentityService(connection_factory, ledger, registry, NoModel())
    )
    c = candidate(
        tenant,
        "directory",
        "people",
        "1",
        content="- U01 | @achen | Alex Chen | Engineer\n- U01 | @amorgan | Alex Morgan | Engineer",
    )
    with pytest.raises(IdentityValidationError):
        ingestor.ingest(
            c, _principal(tenant), "invalid", directory_entries=parse_employee_directory(c.content)
        )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 0


def test_failed_identity_holds_both_route_claim_paths(connection_factory, tenant):
    from datetime import datetime, timedelta

    import pytest

    from fyralis.evidence import EvidenceCommandConflict

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(source_descriptor(tenant, "source"))
    source = candidate(tenant, "source", "item", "1", order=1, content="Start Lantern.")
    appended = ledger.append_for_identity(source, "held")
    with connection_factory() as c:
        event_id = c.execute("SELECT event_id FROM evidence.route_outbox").fetchone()[0]
    until = datetime.now(UTC) + timedelta(minutes=5)
    assert ledger.claim_outbox(tenant, "probe", 10, until) == ()
    assert ledger.claim_outbox_events(tenant, (event_id,), "probe", until) == ()
    assert ledger.append_for_identity(source, "held") == appended
    with pytest.raises(EvidenceCommandConflict):
        ledger.append_for_identity(source, "another-owner")
    ledger.release_identity_route(tenant, "held")
    ledger.release_identity_route(tenant, "held")
    assert len(ledger.claim_outbox_events(tenant, (event_id,), "probe", until)) == 1


def test_ingestion_failure_keeps_route_held_until_success(connection_factory, tenant):
    import pytest

    from tests.support.objects_identity_service import NewProject

    class Recovering(NewProject):
        unavailable = True

        def identify(self, context):
            if self.unavailable:
                raise RuntimeError("offline")
            return super().identify(context)

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(source_descriptor(tenant, "source"))
    registry = ObjectRegistry(connection_factory, ledger)
    model = Recovering()
    service = IdentityService(connection_factory, ledger, registry, model)
    ingestor = SourceIdentityIngestor(ledger, service)
    source = candidate(tenant, "source", "item", "1", order=1, content="Start Lantern.")
    with pytest.raises(RuntimeError, match="offline"):
        ingestor.ingest(source, _principal(tenant), "retry")
    with connection_factory() as c:
        assert c.execute("SELECT identity_ready FROM evidence.route_outbox").fetchone()[0] is False
    model.unavailable = False
    result = ingestor.ingest(source, _principal(tenant), "retry")
    assert len(result.identities.created_object_ids) == 1
    with connection_factory() as c:
        assert c.execute("SELECT identity_ready FROM evidence.route_outbox").fetchone()[0] is True


def test_private_directory_preserves_existing_administrator_identity(connection_factory, tenant):
    from fyralis.foundation import SourceInstanceId
    from fyralis.objects import (
        AddAliasRequest,
        ObjectKind,
        RegisterObjectRequest,
        SourceReferenceInput,
    )

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(source_descriptor(tenant, "directory"))
    registry = ObjectRegistry(connection_factory, ledger)
    ref = SourceReferenceInput(
        source_instance_id=SourceInstanceId("directory"), namespace="directory-user", value="U01"
    )
    obj = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Alex Chen",
            source_reference=ref,
        ),
        "admin",
    ).object
    registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=obj.object_id, alias="@achen"), "admin:alias"
    )
    ingestor = SourceIdentityIngestor(
        ledger, IdentityService(connection_factory, ledger, registry, NoModel())
    )
    source = candidate(
        tenant,
        "directory",
        "people",
        "1",
        order=1,
        content="- U01 | @achen | Alex Chen | Engineer",
        compartments=frozenset({"private"}),
    )
    result = ingestor.ingest(
        source,
        _principal(tenant, "private"),
        "private",
        directory_entries=parse_employee_directory(source.content),
    )
    assert result.identities.created_object_ids == ()
    assert registry.get(tenant, obj.object_id, _principal(tenant)) is not None
    assert registry.resolve(tenant, "@achen", _principal(tenant)).object_handles
    assert registry.resolve_source_reference(tenant, ref, _principal(tenant)) is not None


def test_rejected_response_can_use_fresh_decision_without_changing_route_owner(
    connection_factory, tenant
):
    import pytest

    from fyralis.providers import CodexCliProtocolError
    from tests.support.objects_identity_service import NewProject

    class RejectOnce(NewProject):
        bad = True

        def identify(self, context):
            if self.bad:
                raise CodexCliProtocolError("bad output", diagnostic_response_bytes=b"{}")
            return super().identify(context)

    ledger = EvidenceLedger(connection_factory)
    ledger.register_source(source_descriptor(tenant, "source"))
    model = RejectOnce()
    service = IdentityService(
        connection_factory, ledger, ObjectRegistry(connection_factory, ledger), model
    )
    ingestor = SourceIdentityIngestor(ledger, service)
    source = candidate(tenant, "source", "item", "1", order=1, content="Start Lantern.")
    with pytest.raises(CodexCliProtocolError):
        ingestor.ingest(source, _principal(tenant), "stable", identity_command_id="attempt1")
    model.bad = False
    result = ingestor.ingest(source, _principal(tenant), "stable", identity_command_id="attempt2")
    assert (
        ingestor.ingest(source, _principal(tenant), "stable", identity_command_id="attempt2")
        == result
    )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
        assert c.execute("SELECT identity_ready FROM evidence.route_outbox").fetchone()[0]
        assert c.execute(
            "SELECT status,output_json FROM objects.identity_runs WHERE command_id='attempt1'"
        ).fetchone() == ("failed", {"unvalidated_response": "{}"})
