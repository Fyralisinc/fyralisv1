"""Forward060 preservation and idempotence against the complete prior bundle."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb

from fyralis.app.migrations import apply_migrations, load_migration_bundle


def test_capture_condition_migration_preserves_prior_attempts_and_is_idempotent(
    empty_postgres_database_url,
):
    root = Path(__file__).parents[2] / "migrations"
    relative = "connector_runtime/060_sap_b1_capture_condition.sql"
    bundle = load_migration_bundle(root)
    assert sum(relative in component.migrations for component in bundle.components) == 1
    prior = replace(
        bundle,
        components=tuple(
            replace(
                component,
                migrations=(
                    component.migrations[: component.migrations.index(relative)]
                    if relative in component.migrations
                    else component.migrations
                ),
            )
            for component in bundle.components
        ),
    )
    now = datetime(2026, 11, 26, 1, tzinfo=UTC)
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection, prior)
        assert connection.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema='connector_runtime' AND table_name='raw_capture_attempts' AND column_name='provider_condition'"
        ).fetchone() == (0,)
        # Fabricated prior table rows isolate the migration; no provider work is run.
        for ordinal, source in enumerate(("sap_b1", "jira"), start=1):
            installation = "prior-migration-" + source
            instance = "opaque-migration-" + str(ordinal)
            resource = "Items" if source == "sap_b1" else "issues"
            connection.execute(
                """INSERT INTO connector_runtime.ingestion_installations
                (tenant_id,source_instance_id,connector_installation_id,installation_generation,source_type,
                 authority_digest,credential_reference,enabled,max_concurrent_leases,updated_at)
                VALUES ('migration-fixture',%s,%s,1,%s,%s,'secret://fabricated/migration',true,2,%s)""",
                (instance, installation, source, "a" * 64, now),
            )
            connection.execute(
                """INSERT INTO connector_runtime.ingestion_resources
                (tenant_id,source_instance_id,connector_installation_id,installation_generation,resource_id,
                 lane,enabled,cursor_value,cursor_version,next_eligible_at,updated_at)
                VALUES ('migration-fixture',%s,%s,1,%s,'live',true,'retained-before',7,%s,%s)""",
                (instance, installation, resource, now, now),
            )
            connection.execute(
                """INSERT INTO connector_runtime.raw_capture_attempts
                (tenant_id,source_instance_id,connector_installation_id,installation_generation,capture_id,
                 resource_id,lane,page_digest,cursor_before,cursor_after,cursor_version_before,cycle_complete,
                 next_eligible_at,command_digest,command_payload,status,created_at,updated_at)
                VALUES ('migration-fixture',%s,%s,1,%s,%s,'live',%s,'retained-before','retained-after',7,false,
                        %s,%s,%s,'prepared',%s,%s)""",
                (
                    instance,
                    installation,
                    f"{ordinal:032x}",
                    resource,
                    "b" * 64,
                    now,
                    "c" * 64,
                    Jsonb({"fabricated_prior_row": source, "retained_value": 37}),
                    now,
                    now,
                ),
            )
        before = connection.execute(
            "SELECT to_jsonb(attempt) FROM connector_runtime.raw_capture_attempts attempt ORDER BY source_instance_id"
        ).fetchall()
        resources_before = connection.execute(
            "SELECT to_jsonb(resource) FROM connector_runtime.ingestion_resources resource ORDER BY source_instance_id"
        ).fetchall()
        apply_migrations(connection, bundle)
        after = connection.execute(
            "SELECT to_jsonb(attempt) FROM connector_runtime.raw_capture_attempts attempt ORDER BY source_instance_id"
        ).fetchall()
        assert len(after) == len(before) == 2
        assert all(row[0]["provider_condition"] is None for row in after)
        assert [
            ({key: value for key, value in row[0].items() if key != "provider_condition"},)
            for row in after
        ] == before
        assert connection.execute(
            "SELECT data_type,is_nullable,column_default FROM information_schema.columns WHERE table_schema='connector_runtime' AND table_name='raw_capture_attempts' AND column_name='provider_condition'"
        ).fetchone() == ("text", "YES", None)
        connection.execute(
            "UPDATE connector_runtime.raw_capture_attempts SET provider_condition='sap_session_cleanup_required' WHERE source_instance_id='opaque-migration-1'"
        )
        retained = connection.execute(
            "SELECT to_jsonb(attempt) FROM connector_runtime.raw_capture_attempts attempt ORDER BY source_instance_id"
        ).fetchall()
        for _ in range(2):
            connection.execute((root / relative).read_text())
            assert (
                connection.execute(
                    "SELECT to_jsonb(attempt) FROM connector_runtime.raw_capture_attempts attempt ORDER BY source_instance_id"
                ).fetchall()
                == retained
            )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE connector_runtime.raw_capture_attempts SET provider_condition='unrecognized_condition'"
            )
        assert (
            connection.execute(
                "SELECT to_jsonb(attempt) FROM connector_runtime.raw_capture_attempts attempt ORDER BY source_instance_id"
            ).fetchall()
            == retained
        )
        assert (
            connection.execute(
                "SELECT to_jsonb(resource) FROM connector_runtime.ingestion_resources resource ORDER BY source_instance_id"
            ).fetchall()
            == resources_before
        )
