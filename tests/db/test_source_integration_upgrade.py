import json
from pathlib import Path

import psycopg
import pytest

from fyralis.app.migrations import load_migration_bundle
from scripts import migrate


@pytest.mark.postgres
@pytest.mark.parametrize("baseline,count", [("main", 78)])
def test_local_main_migration_history_upgrades_without_rewriting_sql(
    baseline,
    count,
    request,
    monkeypatch,
    tmp_path,
):
    current_root = migrate.MIGRATIONS
    fixture = Path(__file__).parent / "fixtures" / f"{baseline}-migration-manifest-20260916.json"
    prior = json.loads(fixture.read_text())
    for component in prior["components"]:
        for relative in component["migrations"]:
            target = tmp_path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((current_root / relative).read_bytes())
    (tmp_path / "manifest.json").write_text(json.dumps(prior))
    monkeypatch.setattr(migrate, "MIGRATIONS", Path(tmp_path))
    database_url = request.getfixturevalue("postgres_database_url")
    with psycopg.connect(database_url) as connection:
        before = connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        ).fetchall()
        assert len(before) == count
    monkeypatch.setattr(migrate, "MIGRATIONS", current_root)
    with psycopg.connect(database_url) as connection:
        migrate.apply_migrations(connection)
        migrate.apply_migrations(connection)
        after = connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        ).fetchall()
        bundle = load_migration_bundle(current_root)
        assert set(after) == {
            (component.name, path, bundle.file_digests[path])
            for component in bundle.components
            for path in component.migrations
        }
        assert set(before) <= set(after)


def test_merged_history_still_rejects_unrelated_migration_gaps(postgres_database_url):
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            "DELETE FROM fyralis_migrations.applied_migrations "
            "WHERE component='evidence' AND migration_id='evidence/005_document_entitlements.sql'"
        )
    with (
        psycopg.connect(postgres_database_url) as connection,
        pytest.raises(RuntimeError, match="not an artifact-order prefix"),
    ):
        migrate.apply_migrations(connection)
