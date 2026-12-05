"""Exercise the ERP seam under the existing nonowner process-role policy."""

from __future__ import annotations

import uuid
from contextlib import contextmanager

import psycopg
import pytest
from psycopg import sql

from fyralis.app.database_access import (
    _function_privileges,
    _object_privileges,
    bind_tenant_session,
    database_object_inventory,
    load_database_access_policy,
)
from fyralis.app.erp_synthetic_ingestion_capability import (
    erp_synthetic_evidence_registration_v1,
)
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.erp_synthetic.acquisition import ErpCloudExecutorV1
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.erp_synthetic.synthetic import SyntheticCorpus, SyntheticErpService
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deliver_raw_message_v1,
)
from tests.support.erp_synthetic import NOW, ROOT, QueueConsumer, installation


@contextmanager
def declared_roles(database_url):
    """Apply unchanged declared grants only; this does not qualify full release admission.

    The all-role release fixture currently rejects an inherited WhatsApp relation inventory.
    Preserve that control and exercise the three affected ERP principals on an owned empty DB.
    """
    policy = load_database_access_policy()
    names = ("source-runtime", "evidence-coordinator", "identity-repair-redrive")
    suffix = uuid.uuid4().hex[:12]
    roles = {name: f"erp_{name.replace('-', '_')}_{suffix}" for name in names}
    passwords = {name: uuid.uuid4().hex for name in names}
    try:
        with psycopg.connect(database_url, autocommit=True) as connection:
            database = connection.info.dbname
            inventory = database_object_inventory(connection, schemas=tuple(policy["schemas"]))
            for name, role in roles.items():
                connection.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD {}"
                    ).format(sql.Identifier(role), sql.Literal(passwords[name]))
                )
                connection.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(database), sql.Identifier(role)
                    )
                )
                connection.execute(
                    sql.SQL("ALTER ROLE {} SET search_path=pg_catalog").format(sql.Identifier(role))
                )
            for schema in policy["schemas"]:
                connection.execute(
                    sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(sql.Identifier(schema))
                )
                for principal, role in roles.items():
                    declared = policy["principals"][principal]
                    has_grant = any(
                        object_schema == schema
                        and _object_privileges(declared, schema=object_schema, name=name, kind=kind)
                        for object_schema, name, kind in inventory
                    ) or any(
                        function["schema"] == schema
                        and _function_privileges(declared, schema=schema, name=function["name"])
                        for function in policy["functions"]
                    )
                    if has_grant:
                        connection.execute(
                            sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                                sql.Identifier(schema), sql.Identifier(role)
                            )
                        )
            for schema, name, kind in inventory:
                qualified = sql.Identifier(schema, name)
                object_type = sql.SQL("TABLE" if kind == "table" else "SEQUENCE")
                connection.execute(
                    sql.SQL("REVOKE ALL ON {} {} FROM PUBLIC").format(object_type, qualified)
                )
                for principal, role in roles.items():
                    privileges = _object_privileges(
                        policy["principals"][principal], schema=schema, name=name, kind=kind
                    )
                    if privileges:
                        connection.execute(
                            sql.SQL("GRANT {} ON {} {} TO {}").format(
                                sql.SQL(", ").join(map(sql.SQL, privileges)),
                                object_type,
                                qualified,
                                sql.Identifier(role),
                            )
                        )
            for function in policy["functions"]:
                signature = sql.SQL("{}({})").format(
                    sql.Identifier(function["schema"], function["name"]),
                    sql.SQL(function["arguments"]),
                )
                connection.execute(
                    sql.SQL("REVOKE ALL ON FUNCTION {} FROM PUBLIC").format(signature)
                )
                for principal, role in roles.items():
                    if _function_privileges(
                        policy["principals"][principal],
                        schema=function["schema"],
                        name=function["name"],
                    ):
                        connection.execute(
                            sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(
                                signature, sql.Identifier(role)
                            )
                        )
        yield database_url, roles, passwords
    finally:
        with psycopg.connect(database_url, autocommit=True) as connection:
            for role in roles.values():
                if connection.execute(
                    "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
                ).fetchone():
                    connection.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
                    connection.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
                    assert (
                        connection.execute(
                            "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
                        ).fetchone()
                        is None
                    )


@pytest.mark.postgres
def test_erp_native_roles_complete_without_acquisition_canonical_write_authority(
    postgres_database_url,
):
    current = installation()
    tenant = str(current.tenant_id)
    with declared_roles(postgres_database_url) as (database_url, roles, passwords):

        def role_connect(role):
            connection = psycopg.connect(database_url, user=roles[role], password=passwords[role])
            bind_tenant_session(connection, tenant)
            return connection

        def source_connect():
            return role_connect("source-runtime")

        def canonical_connect():
            return role_connect("evidence-coordinator")

        def authority_connect():
            return role_connect("identity-repair-redrive")

        state = PostgresAcquisitionState(source_connect)
        state.register_installation(current, now=NOW)
        state.register_resource(
            AcquisitionResourceV1(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                connector_installation_id=current.connector_installation_id,
                installation_generation=1,
                resource_id="parties",
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=NOW,
        )
        objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
        with SyntheticErpService(corpus) as service:
            result = ErpCloudExecutorV1(
                state,
                current,
                tenant,
                "parties",
                service.endpoint,
                corpus,
                lambda: f"fabricated-{tenant}",
                objects,
                objects,
                raw_broker,
                lambda: NOW,
            ).process_one()
        assert result.cursor.cursor_version == 1
        normalized = InMemoryNormalizationBroker()
        raw_offsets = QueueConsumer([])
        deliver_raw_message_v1(
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.erp_synthetic",
                partition=0,
                offset=0,
                message=raw_broker.messages[0],
            ),
            objects=objects,
            broker=normalized,
            offsets=raw_offsets,
            normalizer=normalize_erp_synthetic_raw_page_v1,
        )
        assert len(raw_offsets.commits) == 1
        output = normalized.messages[0]
        consumer = QueueConsumer(
            [
                RawDeliveryV1(
                    stream_name=output.stream_name, partition=0, offset=0, message=output.payload
                )
            ]
        )
        registration = erp_synthetic_evidence_registration_v1(
            canonical_connect,
            (current,),
            authority_connect=authority_connect,
            clock=lambda: NOW,
        )
        outcome = EvidenceCoordinatorWorker(
            consumer,
            StaticEvidenceCapabilityRegistry((registration,)),
            PostgresPipelineDeliveryStore(canonical_connect, clock=lambda: NOW),
            "erp-role-proof",
        ).process_one()
        assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert len(consumer.commits) == 1
        with source_connect() as connection:
            for statement in (
                "INSERT INTO evidence.items DEFAULT VALUES",
                "UPDATE ingestion.installation_authorization_heads SET active=false WHERE false",
                "SELECT * FROM evidence.items",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                    connection.execute(statement)
        with (
            canonical_connect() as connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
            connection.transaction(),
        ):
            connection.execute(
                "UPDATE ingestion.installation_authorization_heads SET active=false WHERE false"
            )
        with (
            authority_connect() as connection,
            pytest.raises(psycopg.errors.InsufficientPrivilege),
            connection.transaction(),
        ):
            connection.execute("INSERT INTO evidence.items DEFAULT VALUES")
        with psycopg.connect(database_url) as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.items WHERE tenant_id=%s", (tenant,)
            ).fetchone() == (1,)
            assert connection.execute(
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE tenant_id=%s",
                (tenant,),
            ).fetchone() == (1,)
