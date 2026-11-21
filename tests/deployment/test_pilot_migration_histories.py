"""Upgrade the exact, immutable migration bundles that preceded the consolidated pilot."""

import hashlib
import json
import subprocess
from pathlib import Path

import psycopg
import pytest

from fyralis.app.migrations import MigrationBundle, apply_migrations, load_migration_bundle
from tests.conftest import owned_postgres_database

# Length in each manifest component, followed by the original manifest + SQL digest.
# The digest independently verifies ordering, selected paths and every byte used below.
HISTORIES = {
    "goal-work": ([11, 14, 1, 1, 5, 4, 100, 8, 3, 15],
                  "38fa318f7cb273f9a1290b371822f917dac6e56d46e0a0b05139bbe08461ea10"),
    "founder": ([13, 19, 6, 25, 5, 10, 113, 8, 3, 9, 18],
                "42ad64a7a626209af17294144617d3d20ecaaa180ef45a9fc33bca799304364e"),
    "manufacturing": ([13, 19, 6, 25, 5, 10, 110, 8, 3, 9, 18],
                       "58ccb9ca9bfaa78f10a00c91dc23122a75de9b41515aca1c59f931e55bdd9f1f"),
    "native": ([13, 16, 6, 25, 5, 10, 100, 8, 3, 9, 18],
               "31770f6d67f60816acc6759be50988787f7be8980ca3292276cc755e90df633e"),
    "design-partner": ([13, 16, 7, 49, 5, 13, 100, 8, 3, 9, 22],
                       "eb993dc0a67be0270041d5ed9c3a83f9ab469bc58ad5e5c63adfd90bd467b01b"),
    "whatsapp": ([13, 16, 7, 55, 5, 13, 100, 8, 3, 9, 22],
                 "75273722faf249961d417f28fc73465d290e052d9210b935bebd802c763e2544"),
}
LEDGER = """
    SELECT component, migration_id, checksum, applied_at
    FROM fyralis_migrations.applied_migrations ORDER BY 1, 2
"""


def historical_bundle(name: str, root: Path) -> MigrationBundle:
    current = load_migration_bundle()
    counts, digest = HISTORIES[name]
    components = []
    for component, count in zip(current.components, counts, strict=False):
        paths = list(component.migrations)
        if name in {"founder", "manufacturing"} and component.name == "objects":
            # Both branches installed native identity before the two connector kinds.
            kinds = ["objects/007_repository_kind.sql", "objects/008_meeting_kind.sql"]
            paths = [path for path in paths[:count] if path not in kinds] + kinds
        if name == "founder" and component.name == "semantic_runs":
            paths.remove("semantic_runs/106_human_requests.sql")
            paths.remove("semantic_runs/107_media_contributions.sql")
        paths = paths[:count]
        for path in paths:
            destination = root / path
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(current.root.joinpath(*path.split("/")).read_bytes())
        components.append({"name": component.name, "migrations": paths})
    (root / "manifest.json").write_text(json.dumps({"components": components}, indent=2) + "\n")
    bundle = load_migration_bundle(root)
    assert bundle.migration_set_digest == digest
    return bundle


def _schema_digest(url: str) -> str:
    dump = subprocess.check_output(
        ["pg_dump", "--schema-only", "--no-owner", "--no-acl", "--dbname", url]
    )
    # PostgreSQL assigns new psql restriction tokens for each dump.
    return hashlib.sha256(b"\n".join(
        line for line in dump.splitlines() if not line.startswith((b"\\restrict ", b"\\unrestrict "))
    )).hexdigest()


@pytest.fixture(scope="module")
def fresh_schema_digest(request: pytest.FixtureRequest) -> str:
    with owned_postgres_database(request) as url:
        with psycopg.connect(url) as connection:
            apply_migrations(connection)
        return _schema_digest(url)


@pytest.mark.postgres
@pytest.mark.parametrize("name", HISTORIES)
def test_historical_pilot_restarts_with_current_schema(
    name: str, tmp_path: Path, empty_postgres_database_url: str, fresh_schema_digest: str
) -> None:
    url = empty_postgres_database_url
    with psycopg.connect(url, autocommit=True) as connection:
        apply_migrations(connection, historical_bundle(name, tmp_path))
        prior = set(connection.execute(LEDGER).fetchall())
        connection.execute("INSERT INTO evidence.tenant_sequences VALUES ('pilot', 47)")
        apply_migrations(connection)
        complete = connection.execute(LEDGER).fetchall()
        assert len(complete) == load_migration_bundle().migration_count
        assert prior <= set(complete)

    with psycopg.connect(url, autocommit=True) as connection:
        apply_migrations(connection)
        assert connection.execute(LEDGER).fetchall() == complete
        assert connection.execute(
            "SELECT last_evidence_sequence FROM evidence.tenant_sequences WHERE tenant_id='pilot'"
        ).fetchone() == (47,)
        visibility = """
            SELECT evidence.document_evidence_visible_at('pilot','sample','reader','{}',0,0),
                   evidence.current_document_evidence_visible('pilot','sample','reader','{}'),
                   evidence.current_grounding_evidence_visible('pilot','sample','reader','{}')
        """
        assert connection.execute(visibility).fetchone() == (True, True, True)
        connection.execute("""
            INSERT INTO semantic_runs.human_request_events
                (tenant_id,principal_id,command_id,payload_digest,action,payload,created_at,
                 media_context,media_evidence_ids)
            VALUES ('pilot','reader','command','digest','attach','{}',now(),
                    '{"origin":"slack","retired":true}',ARRAY['sample'])
        """)
        assert connection.execute(visibility).fetchone() == (False, False, False)
    assert _schema_digest(url) == fresh_schema_digest


@pytest.mark.postgres
def test_founder_compatibility_rejects_corruption_and_retries_atomically(
    tmp_path: Path, empty_postgres_database_url: str
) -> None:
    with psycopg.connect(empty_postgres_database_url, autocommit=True) as connection:
        apply_migrations(connection, historical_bundle("founder", tmp_path))
        prior = connection.execute(LEDGER).fetchall()
        for mutation, error in [
            ("UPDATE fyralis_migrations.applied_migrations SET migration_id='unknown' "
             "WHERE migration_id='semantic_runs/108_ask_control_requests.sql'", "unknown applied"),
            ("UPDATE fyralis_migrations.applied_migrations SET checksum='mutated' "
             "WHERE migration_id='semantic_runs/108_ask_control_requests.sql'", "changed applied"),
            ("DELETE FROM fyralis_migrations.applied_migrations "
             "WHERE migration_id='semantic_runs/108_ask_control_requests.sql'", "artifact-order prefix"),
        ]:
            with connection.transaction(force_rollback=True):
                connection.execute(mutation)
                damaged = connection.execute(LEDGER).fetchall()
                with pytest.raises(RuntimeError, match=error):
                    apply_migrations(connection)
                assert connection.execute(LEDGER).fetchall() == damaged

        with connection.transaction(force_rollback=True):
            connection.execute("CREATE TABLE semantic_runs.human_requests (fixture integer)")
            with pytest.raises(psycopg.errors.DuplicateTable):
                apply_migrations(connection)
            assert connection.execute(LEDGER).fetchall() == prior
            assert connection.execute(
                "SELECT to_regclass('connector_runtime.source_credential_versions')"
            ).fetchone() == (None,)
    with psycopg.connect(empty_postgres_database_url) as connection:
        apply_migrations(connection)
        assert set(prior) <= set(connection.execute(LEDGER).fetchall())
