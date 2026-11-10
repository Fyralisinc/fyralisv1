from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.migrations import load_migration_bundle
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryEditBatch, MemoryLedger, MemoryRunContext, Support
from fyralis.objects import AddAliasRequest, AddSourceReferenceRequest, ObjectRegistry
from fyralis.objects.types import SourceReferenceInput
from scripts.migrate import MIGRATIONS, apply_migrations
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
    remember,
)

_PRE_DOCUMENT_INTEGRITY_MIGRATIONS = (
    "evidence/001_schema.sql",
    "evidence/002_ledger.sql",
    "evidence/003_search_indexes.sql",
    "evidence/004_document_revisions.sql",
    "evidence/005_document_entitlements.sql",
    "evidence/006_document_indexes.sql",
)


@pytest.mark.postgres
def test_migrations_apply_cleanly_and_replay(postgres_database_url: str) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        apply_migrations(connection)
        apply_migrations(connection)
        schemas = {
            row[0]
            for row in connection.execute(
                "SELECT schema_name FROM information_schema.schemata"
            ).fetchall()
        }
        assert {
            "evidence",
            "objects",
            "memory",
            "retrieval",
            "semantic_runs",
            "workflow_assimilation",
            "workflow_reconciliation",
            "connector_runtime",
            "ingestion",
        } <= schemas
        count = connection.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations"
        ).fetchone()
        bundle = load_migration_bundle(MIGRATIONS)
        assert count is not None and count[0] == bundle.migration_count
        assert {
            (component, path): checksum
            for component, path, checksum in connection.execute(
                "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
            )
        } == {
            (component.name, path): bundle.file_digests[path]
            for component in bundle.components
            for path in component.migrations
        }
        pull_overlay_table = connection.execute(
            "SELECT to_regclass('retrieval.code_pull_overlays')"
        ).fetchone()
        assert pull_overlay_table == ("retrieval.code_pull_overlays",)
        search_replay_columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'searches'
              AND column_name IN (
                  'replay_payload_version', 'replay_payload', 'tool_result_digest',
                  'elapsed_milliseconds'
              )
            ORDER BY column_name
            """
        ).fetchall()
        assert search_replay_columns == [
            ("elapsed_milliseconds", "YES"),
            ("replay_payload", "YES"),
            ("replay_payload_version", "YES"),
            ("tool_result_digest", "YES"),
        ]
        assert connection.execute(
            "SELECT to_regclass('semantic_runs.learning_conversations')"
        ).fetchone() == ("semantic_runs.learning_conversations",)
        assert connection.execute(
            "SELECT to_regclass('retrieval.state_text_embeddings'), "
            "to_regclass('retrieval.state_discovery_results')"
        ).fetchone() == ("retrieval.state_text_embeddings", "retrieval.state_discovery_results")
        assert connection.execute(
            "SELECT to_regclass('semantic_runs.goal_relation_versions'), "
            "to_regclass('semantic_runs.goal_route_versions'), "
            "to_regclass('semantic_runs.authority_binding_versions'), "
            "to_regclass('semantic_runs.decision_versions')"
        ).fetchone() == (
            "semantic_runs.goal_relation_versions",
            "semantic_runs.goal_route_versions",
            "semantic_runs.authority_binding_versions",
            "semantic_runs.decision_versions",
        )
        investigation_question = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'semantic_runs.investigations'::regclass
              AND conname = 'investigations_question_check'
            """
        ).fetchone()
        assert investigation_question is not None
        assert "<= 1000" in investigation_question[0]
        learning_mode = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'semantic_runs.runs'::regclass
              AND conname = 'runs_mode_check'
            """
        ).fetchone()
        assert learning_mode is not None and "'learning'::text" in learning_mode[0]
        formation_columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'object_local_state_effects'
              AND column_name IN ('formation_context', 'formation_context_digest')
            ORDER BY column_name
            """
        ).fetchall()
        assert formation_columns == [
            ("formation_context", "YES"),
            ("formation_context_digest", "YES"),
        ]
        state_entry_table = connection.execute(
            "SELECT to_regclass('semantic_runs.object_local_state_entry_versions')"
        ).fetchone()
        assert state_entry_table is not None
        assert state_entry_table[0] == "semantic_runs.object_local_state_entry_versions"
        synthesized_columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'object_local_state_entry_versions'
              AND column_name IN (
                  'formation_mode',
                  'basis_state_entry_version_ids',
                  'learning_receipt_digest'
              )
            ORDER BY column_name
            """
        ).fetchall()
        assert synthesized_columns == [
            ("basis_state_entry_version_ids", "NO"),
            ("formation_mode", "NO"),
            ("learning_receipt_digest", "YES"),
        ]
        belief_columns = connection.execute(
            """
            SELECT column_name, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'object_local_state_entry_versions'
              AND column_name IN ('dimension', 'support_mode')
            ORDER BY column_name
            """
        ).fetchall()
        assert belief_columns == [
            ("dimension", "YES", None),
            ("support_mode", "NO", "'replace'::text"),
        ]
        learning_sequence = connection.execute(
            """
            SELECT is_identity, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'object_local_state_entry_versions'
              AND column_name = 'learning_sequence'
            """
        ).fetchone()
        assert learning_sequence == ("YES", "NO")
        learning_tables = connection.execute(
            """
            SELECT to_regclass('semantic_runs.learning_checkpoints'),
                   to_regclass('semantic_runs.learning_batches'),
                   to_regclass('semantic_runs.learning_seeds')
            """
        ).fetchone()
        assert learning_tables == (
            "semantic_runs.learning_checkpoints",
            "semantic_runs.learning_batches",
            "semantic_runs.learning_seeds",
        )
        learning_batch_columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'learning_batches'
              AND column_name IN (
                  'contract_version', 'state_transition', 'state_transition_digest'
              )
            ORDER BY column_name
            """
        ).fetchall()
        assert learning_batch_columns == [
            ("contract_version", "NO"),
            ("state_transition", "YES"),
            ("state_transition_digest", "YES"),
        ]
        learning_contract_versions = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid = 'semantic_runs.learning_batches'::regclass
              AND conname = 'learning_batches_contract_version_check'
            """
        ).fetchone()
        assert learning_contract_versions is not None
        assert all(
            version in learning_contract_versions[0]
            for version in (
                "learning-runtime-v2",
                "scientific-learning-v3",
                "scientific-learning-v4",
                "scientific-learning-v5",
                "scientific-learning-v6",
                "scientific-learning-v7",
                "scientific-learning-v8",
                "scientific-learning-v9",
                "scientific-learning-v10",
                "scientific-learning-v11",
                "scientific-learning-v12",
                "scientific-learning-v13",
                "scientific-learning-v14",
                "scientific-learning-v15",
                "scientific-learning-v16",
                "scientific-learning-v17",
                "scientific-learning-v18",
                "scientific-learning-v19",
                "scientific-learning-v46",
                "scientific-learning-v47",
            )
        )
        state_entry_columns = connection.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'semantic_runs'
              AND table_name = 'object_local_state_effects'
              AND column_name IN (
                  'state_contract_version',
                  'active_entry_version_ids',
                  'active_entry_set_digest'
              )
            ORDER BY column_name
            """
        ).fetchall()
        assert state_entry_columns == [
            ("active_entry_set_digest", "YES"),
            ("active_entry_version_ids", "YES"),
            ("state_contract_version", "NO"),
        ]
        embeddings = connection.execute(
            "SELECT to_regclass('retrieval.proposition_embeddings')"
        ).fetchone()
        assert embeddings is not None
        assert embeddings[0] == "retrieval.proposition_embeddings"
        evidence_embeddings = connection.execute(
            "SELECT to_regclass('retrieval.evidence_embeddings')"
        ).fetchone()
        assert evidence_embeddings is not None
        assert evidence_embeddings[0] == "retrieval.evidence_embeddings"
        table = connection.execute(
            "SELECT to_regclass('workflow_reconciliation.targets')"
        ).fetchone()
        assert table is not None and table[0] == "workflow_reconciliation.targets"
        admissions = connection.execute(
            "SELECT to_regclass('workflow_reconciliation.admissions')"
        ).fetchone()
        assert admissions is not None
        assert admissions[0] == "workflow_reconciliation.admissions"
        journal = connection.execute("SELECT to_regclass('semantic_runs.attempts')").fetchone()
        assert journal is not None and journal[0] == "semantic_runs.attempts"
        assimilation = connection.execute(
            "SELECT to_regclass('workflow_assimilation.attempts')"
        ).fetchone()
        assert assimilation is not None and assimilation[0] == "workflow_assimilation.attempts"
        batches = connection.execute(
            "SELECT to_regclass('workflow_assimilation.batch_members')"
        ).fetchone()
        assert batches is not None and batches[0] == "workflow_assimilation.batch_members"
        document_revisions = connection.execute(
            "SELECT to_regclass('evidence.document_revisions')"
        ).fetchone()
        assert document_revisions is not None
        assert document_revisions[0] == "evidence.document_revisions"
        document_entitlements = connection.execute(
            "SELECT to_regclass('evidence.document_entitlement_transitions')"
        ).fetchone()
        assert document_entitlements is not None
        assert document_entitlements[0] == "evidence.document_entitlement_transitions"
        integrity = connection.execute(
            """
            SELECT
                (SELECT is_nullable = 'NO'
                 FROM information_schema.columns
                 WHERE table_schema = 'evidence'
                   AND table_name = 'document_revisions'
                   AND column_name = 'revision_order'),
                (SELECT is_nullable = 'NO'
                 FROM information_schema.columns
                 WHERE table_schema = 'evidence'
                   AND table_name = 'document_entitlement_heads'
                   AND column_name = 'last_observed_at'),
                EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'evidence_document_revision_order_unique'
                )
            """
        ).fetchone()
        assert integrity == (True, True, True)
        connector_checkpoints = connection.execute(
            "SELECT to_regclass('connector_runtime.document_checkpoints')"
        ).fetchone()
        assert connector_checkpoints is not None
        assert connector_checkpoints[0] == "connector_runtime.document_checkpoints"
        acquisition_tables = connection.execute(
            """
            SELECT to_regclass('connector_runtime.ingestion_installations'),
                   to_regclass('connector_runtime.ingestion_resources'),
                   to_regclass('connector_runtime.raw_capture_attempts'),
                   to_regclass('connector_runtime.ingestion_operator_events'),
                   to_regclass('connector_runtime.jira_installation_authorities'),
                   to_regclass('connector_runtime.slack_installation_authorities'),
                   to_regclass('connector_runtime.notion_installation_authorities'),
                   to_regclass('connector_runtime.notion_single_operator_authorizations'),
                   to_regclass('connector_runtime.github_installation_authorities')
            """
        ).fetchone()
        assert acquisition_tables == (
            "connector_runtime.ingestion_installations",
            "connector_runtime.ingestion_resources",
            "connector_runtime.raw_capture_attempts",
            "connector_runtime.ingestion_operator_events",
            "connector_runtime.jira_installation_authorities",
            "connector_runtime.slack_installation_authorities",
            "connector_runtime.notion_installation_authorities",
            "connector_runtime.notion_single_operator_authorizations",
            "connector_runtime.github_installation_authorities",
        )
        drive_custody_tables = connection.execute(
            """
            SELECT to_regclass('connector_runtime.google_drive_root_custody'),
                   to_regclass('connector_runtime.current_google_drive_root_custody'),
                   to_regclass('connector_runtime.google_drive_document_state'),
                   to_regclass('connector_runtime.current_google_drive_document_state')
            """
        ).fetchone()
        assert drive_custody_tables == (
            "connector_runtime.google_drive_root_custody",
            "connector_runtime.current_google_drive_root_custody",
            "connector_runtime.google_drive_document_state",
            "connector_runtime.current_google_drive_document_state",
        )
        drive_state_rls = connection.execute(
            """
            SELECT relation.relname, relation.relrowsecurity, count(policy.polname)
            FROM pg_class AS relation
            JOIN pg_namespace AS namespace ON namespace.oid=relation.relnamespace
            LEFT JOIN pg_policy AS policy
              ON policy.polrelid=relation.oid AND policy.polname='fyralis_tenant_isolation'
            WHERE namespace.nspname='connector_runtime'
              AND relation.relname IN (
                  'google_drive_document_state',
                  'current_google_drive_document_state'
              )
            GROUP BY relation.relname, relation.relrowsecurity
            ORDER BY relation.relname
            """
        ).fetchall()
        assert drive_state_rls == [
            ("current_google_drive_document_state", True, 1),
            ("google_drive_document_state", True, 1),
        ]
        settlement = connection.execute(
            """
            SELECT
                EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'semantic_runs'
                      AND table_name = 'investigations'
                      AND column_name = 'close_durability'
                ),
                EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'semantic_runs'
                      AND table_name = 'investigations'
                      AND column_name = 'represented_by_proposition_id'
                ),
                EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'semantic_investigations_settlement_status'
                ),
                EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conname = 'semantic_investigations_represented_proposition_fk'
                )
            """
        ).fetchone()
        assert settlement == (True, True, True, True)
        postings = connection.execute(
            "SELECT to_regclass('objects.evidence_object_postings')"
        ).fetchone()
        assert postings is not None
        assert postings[0] == "objects.evidence_object_postings"


@pytest.mark.postgres
def test_document_revision_attributes_have_tenant_policy(
    postgres_database_url: str,
) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            """
            SELECT relation.relrowsecurity, count(policy.policyname)
            FROM pg_class AS relation
            JOIN pg_namespace AS namespace ON namespace.oid = relation.relnamespace
            LEFT JOIN pg_policies AS policy
              ON policy.schemaname = namespace.nspname
             AND policy.tablename = relation.relname
             AND policy.policyname = 'fyralis_tenant_isolation'
            WHERE namespace.nspname = 'evidence'
              AND relation.relname = 'document_revision_attributes'
            GROUP BY relation.relrowsecurity
            """
        ).fetchone() == (True, 1)


def test_object_posting_migration_rebuilds_populated_binding_history(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
    )
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "posting-migration-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="posting-migration",
        item="atlas",
        content="Atlas is ready.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)

    with psycopg.connect(postgres_database_url) as connection:
        expected = connection.execute(
            """
            SELECT tenant_id, object_id, evidence_id, evidence_sequence,
                   valid_from_binding_sequence, valid_until_binding_sequence
            FROM objects.evidence_object_postings
            """
        ).fetchall()
        connection.execute("DROP INDEX objects.evidence_binding_decisions_evidence_snapshot_idx")
        connection.execute("DROP TABLE objects.evidence_object_postings")
        connection.execute((MIGRATIONS / "objects/006_evidence_object_postings.sql").read_text())
        rebuilt = connection.execute(
            """
            SELECT tenant_id, object_id, evidence_id, evidence_sequence,
                   valid_from_binding_sequence, valid_until_binding_sequence
            FROM objects.evidence_object_postings
            """
        ).fetchall()
    assert rebuilt == expected


def test_repository_kind_migration_preserves_populated_objects(
    postgres_database_url: str,
) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute("ALTER TABLE objects.objects DROP CONSTRAINT objects_object_kind_check")
        connection.execute(
            """
            ALTER TABLE objects.objects ADD CONSTRAINT objects_object_kind_check CHECK (
                object_kind IN (
                    'person', 'organization', 'project', 'system', 'document', 'other'
                )
            )
            """
        )
        connection.execute(
            "INSERT INTO objects.registry_versions (tenant_id, last_object_version) "
            "VALUES ('migration-tenant', 1)"
        )
        connection.execute(
            """
            INSERT INTO objects.objects (
                tenant_id, object_id, object_kind, canonical_name, normalized_name,
                object_version, created_at, created_registry_version
            ) VALUES (
                'migration-tenant', 'project-before', 'project', 'Project before',
                'project before', 1, '2026-09-16T00:00:00Z', 1
            )
            """
        )

        connection.execute((MIGRATIONS / "objects/007_repository_kind.sql").read_text())
        connection.execute(
            """
            INSERT INTO objects.objects (
                tenant_id, object_id, object_kind, canonical_name, normalized_name,
                object_version, created_at, created_registry_version
            ) VALUES (
                'migration-tenant', 'repository-after', 'repository', 'Repository after',
                'repository after', 2, '2026-09-16T00:00:01Z', 2
            )
            """
        )
        kinds = connection.execute(
            "SELECT object_kind FROM objects.objects "
            "WHERE tenant_id = 'migration-tenant' ORDER BY object_id"
        ).fetchall()

    assert kinds == [("project",), ("repository",)]


def test_document_integrity_migration_backfills_valid_populated_state(
    postgres_database_url: str,
) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        _rebuild_pre_document_integrity_schema(connection)
        connection.execute(
            """
            INSERT INTO evidence.document_revisions (
                tenant_id, source_instance_id, document_key, revision_key,
                predecessor_revision_key, revision_order, title, source_locator, mime_type,
                source_created_at, source_updated_at, author_locator, raw_content_digest,
                normalized_content_digest, normalizer_policy_id, normalizer_policy_digest,
                manifest_digest, section_count, normalized_character_count, is_deleted, recorded_at
            ) VALUES (
                'tenant-a', 'docs', 'plan', 'r1', NULL, NULL, 'Plan', 'https://docs/plan',
                'text/plain', NULL, NULL, NULL, repeat('a', 64), repeat('b', 64),
                'normalizer-v1', repeat('c', 64), repeat('d', 64), 0, 0, false,
                '2026-08-12T00:00:00Z'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO evidence.document_entitlement_versions
                (tenant_id, last_entitlement_version)
            VALUES ('tenant-a', 1);
            INSERT INTO evidence.document_entitlement_transitions (
                tenant_id, source_instance_id, document_key, entitlement_version,
                capability, tenant_visible, is_active, source_acl_version, acl_digest,
                observed_at, recorded_at
            ) VALUES (
                'tenant-a', 'docs', 'plan', 1, 'fine_grained', false, true, 'acl-1',
                repeat('e', 64), '2026-08-12T01:00:00Z', '2026-08-12T01:00:01Z'
            );
            INSERT INTO evidence.document_entitlement_heads (
                tenant_id, source_instance_id, document_key, entitlement_version,
                capability, tenant_visible, is_active, acl_digest, updated_at
            ) VALUES (
                'tenant-a', 'docs', 'plan', 1, 'fine_grained', false, true,
                repeat('e', 64), '2026-08-12T01:00:01Z'
            )
            """
        )
        connection.commit()

        connection.execute((MIGRATIONS / "evidence/007_document_integrity.sql").read_text())
        connection.commit()

        migrated = connection.execute(
            """
            SELECT revision.revision_order, head.last_observed_at
            FROM evidence.document_revisions AS revision
            JOIN evidence.document_entitlement_heads AS head
              ON head.tenant_id = revision.tenant_id
             AND head.source_instance_id = revision.source_instance_id
             AND head.document_key = revision.document_key
            """
        ).fetchone()
        assert migrated == (0, datetime(2026, 8, 12, 1, tzinfo=UTC))


def test_document_integrity_migration_fails_closed_on_ambiguous_legacy_order(
    postgres_database_url: str,
) -> None:
    with psycopg.connect(postgres_database_url) as connection:
        _rebuild_pre_document_integrity_schema(connection)
        connection.execute(
            """
            INSERT INTO evidence.document_revisions (
                tenant_id, source_instance_id, document_key, revision_key,
                predecessor_revision_key, revision_order, title, source_locator, mime_type,
                source_created_at, source_updated_at, author_locator, raw_content_digest,
                normalized_content_digest, normalizer_policy_id, normalizer_policy_digest,
                manifest_digest, section_count, normalized_character_count, is_deleted, recorded_at
            ) VALUES
            (
                'tenant-a', 'docs', 'plan', 'r1', NULL, NULL, 'Plan', 'https://docs/plan',
                'text/plain', NULL, NULL, NULL, repeat('a', 64), repeat('b', 64),
                'normalizer-v1', repeat('c', 64), repeat('d', 64), 0, 0, false,
                '2026-08-12T00:00:00Z'
            ),
            (
                'tenant-a', 'docs', 'plan', 'r2', NULL, NULL, 'Plan 2', 'https://docs/plan',
                'text/plain', NULL, NULL, NULL, repeat('e', 64), repeat('f', 64),
                'normalizer-v1', repeat('1', 64), repeat('2', 64), 0, 0, false,
                '2026-08-12T00:00:01Z'
            )
            """
        )
        connection.commit()

        with (
            pytest.raises(
                psycopg.errors.RaiseException,
                match="legacy revision graph is ambiguous",
            ),
            connection.transaction(),
        ):
            connection.execute((MIGRATIONS / "evidence/007_document_integrity.sql").read_text())


def test_historical_cutoff_migrations_reconstruct_populated_state_from_durable_events(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> None:
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
    )
    memory_ledger = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    atlas = register_object(object_registry, tenant, "Atlas", "migration-atlas")
    alias_result = object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=atlas.object_id, alias="Atlas Program"),
        "migration-atlas-alias",
    )
    object_registry.add_alias(
        AddAliasRequest(tenant_id=tenant, object_id=atlas.object_id, alias="Project Atlas"),
        "migration-atlas-second-alias-same-time",
    )
    later_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant + timedelta(seconds=1)),
    )
    reference_result = later_registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=atlas.object_id,
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId("migration-source"),
                namespace="project",
                value="atlas",
            ),
        ),
        "migration-atlas-reference",
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("migration-principal"),
        policy_version=1,
    )
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="migration-basis",
        item="atlas",
        content="Atlas entered the migration test.",
    )
    support = commit_evidence(
        evidence_ledger,
        tenant,
        source="migration-support",
        item="atlas",
        content="A second record supports Atlas.",
    )
    created = remember(
        memory_ledger,
        object_registry,
        tenant,
        principal,
        meaning="Atlas entered the migration test.",
        objects=(atlas,),
        evidence=(basis,),
        run="migration-memory-create",
    )
    proposition_id = created.created_proposition_ids[0]
    supported = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=proposition_id,
                    expected_target_version=1,
                    corroborating_evidence_ids=(support.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId("migration-memory-support"),
            principal=principal,
            expected_object_registry_version=object_registry.object_registry_version(tenant),
        ),
    )

    with connection_factory() as connection:
        connection.execute("UPDATE objects.object_aliases SET created_registry_version = 1")
        connection.execute("UPDATE objects.object_source_refs SET created_registry_version = 1")
        connection.execute(
            """
            UPDATE memory.proposition_evidence
            SET linked_semantic_version = 1
            WHERE role = 'corroborates'
            """
        )
        connection.execute((MIGRATIONS / "objects/005_historical_cutoff_integrity.sql").read_text())
        connection.execute((MIGRATIONS / "memory/005_historical_cutoff_integrity.sql").read_text())
        alias_cutoff = connection.execute(
            """
            SELECT created_registry_version FROM objects.object_aliases
            WHERE alias = 'Atlas Program'
            """
        ).fetchone()
        reference_cutoff = connection.execute(
            "SELECT created_registry_version FROM objects.object_source_refs"
        ).fetchone()
        support_cutoff = connection.execute(
            """
            SELECT linked_semantic_version
            FROM memory.proposition_evidence
            WHERE role = 'corroborates'
            """
        ).fetchone()

    assert alias_cutoff == (alias_result.object_registry_version,)
    assert reference_cutoff == (reference_result.object_registry_version,)
    assert support_cutoff == (supported.semantic_version,)


def test_historical_cutoff_migrations_preserve_valid_same_clock_versions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    atlas = register_object(object_registry, tenant, "Atlas", "same-clock-atlas")
    references = tuple(
        object_registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=atlas.object_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId("same-clock-source"),
                    namespace="project",
                    value=value,
                ),
            ),
            f"same-clock-reference-{value}",
        )
        for value in ("atlas-primary", "atlas-secondary")
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("same-clock-principal"),
        policy_version=1,
    )
    basis = commit_evidence(
        evidence_ledger,
        tenant,
        source="same-clock-basis",
        item="atlas",
        content="Atlas entered the same-clock test.",
    )
    support_evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="same-clock-support",
            item=f"atlas-{index}",
            content=f"Same-clock support {index} for Atlas.",
        )
        for index in (1, 2)
    )
    created = remember(
        memory_ledger,
        object_registry,
        tenant,
        principal,
        meaning="Atlas entered the same-clock test.",
        objects=(atlas,),
        evidence=(basis,),
        run="same-clock-memory-create",
    )
    proposition_id = created.created_proposition_ids[0]
    support_results = []
    for index, evidence in enumerate(support_evidence, start=1):
        support_results.append(
            memory_ledger.apply(
                MemoryEditBatch(
                    edits=(
                        Support(
                            target=proposition_id,
                            expected_target_version=index,
                            corroborating_evidence_ids=(evidence.evidence_id,),
                        ),
                    )
                ),
                MemoryRunContext(
                    tenant_id=tenant,
                    semantic_run_id=RunId(f"same-clock-memory-support-{index}"),
                    principal=principal,
                    expected_object_registry_version=(
                        object_registry.object_registry_version(tenant)
                    ),
                ),
            )
        )

    with connection_factory() as connection:
        connection.execute((MIGRATIONS / "objects/005_historical_cutoff_integrity.sql").read_text())
        connection.execute((MIGRATIONS / "memory/005_historical_cutoff_integrity.sql").read_text())
        stored_references = connection.execute(
            """
            SELECT reference_value, created_registry_version
            FROM objects.object_source_refs
            WHERE tenant_id = %s AND object_id = %s
            ORDER BY reference_value
            """,
            (str(tenant), str(atlas.object_id)),
        ).fetchall()
        stored_support = connection.execute(
            """
            SELECT evidence_id, linked_semantic_version
            FROM memory.proposition_evidence
            WHERE tenant_id = %s AND proposition_id = %s AND role = 'corroborates'
            ORDER BY evidence_id
            """,
            (str(tenant), str(proposition_id)),
        ).fetchall()

    assert stored_references == sorted(
        zip(
            ("atlas-primary", "atlas-secondary"),
            (item.object_registry_version for item in references),
            strict=True,
        )
    )
    assert stored_support == sorted(
        zip(
            (str(item.evidence_id) for item in support_evidence),
            (item.semantic_version for item in support_results),
            strict=True,
        )
    )


def test_object_historical_cutoff_migration_fails_closed_without_event_receipt(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> None:
    evidence_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    object_registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
    )
    atlas = register_object(object_registry, tenant, "Atlas", "migration-missing-event")
    with connection_factory() as connection:
        connection.execute(
            """
            INSERT INTO objects.object_aliases (
                tenant_id, alias_id, object_id, alias, normalized_alias,
                created_registry_version, created_at
            ) VALUES (%s, 'legacy-alias', %s, 'Legacy Atlas', 'legacy atlas', 1, now())
            """,
            (str(tenant), str(atlas.object_id)),
        )
        connection.commit()
        with (
            pytest.raises(
                psycopg.errors.RaiseException,
                match="cannot reconstruct an Object alias historical cutoff",
            ),
            connection.transaction(),
        ):
            connection.execute(
                (MIGRATIONS / "objects/005_historical_cutoff_integrity.sql").read_text()
            )


def _rebuild_pre_document_integrity_schema(
    connection: psycopg.Connection[tuple[object, ...]],
) -> None:
    connection.execute("DROP SCHEMA evidence CASCADE")
    for relative in _PRE_DOCUMENT_INTEGRITY_MIGRATIONS:
        connection.execute((MIGRATIONS / relative).read_text())
    connection.commit()
