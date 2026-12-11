"""Native proof that original follow-up predicates survive parser-only convergence."""

from pathlib import Path

from scripts.rehearse_deployment_recovery import database_schema_digest

ROOT = Path(__file__).resolve().parents[2]


def test_original_follow_up_policies_roundtrip_without_losing_roles_commands_or_predicates(
    connection_factory,
):
    original = (ROOT / "migrations/tool_execution/030_record_follow_up_shares.sql").read_text()
    normalize = (ROOT / "migrations/tool_execution/034_follow_up_policy_roundtrip.sql").read_text()
    names = ("follow_up_share_issue", "follow_up_shared_acceptance")

    def catalog(connection):
        return connection.execute(
            "SELECT tablename,policyname,permissive,roles::text,cmd,qual,with_check "
            "FROM pg_policies WHERE schemaname='tool_execution' AND policyname=ANY(%s) "
            "ORDER BY policyname",
            (list(names),),
        ).fetchall()

    with connection_factory() as connection:
        expected = catalog(connection)
        expected_digest = database_schema_digest(connection)
        for table, name, *_ in expected:
            connection.execute(f'DROP POLICY "{name}" ON tool_execution."{table}"')
            # Exact original trusted migration statement, not a reconstructed weaker predicate.
            statement = original.split("CREATE POLICY " + name + " ", 1)[1].split(";", 1)[0]
            connection.execute("CREATE POLICY " + name + " " + statement)
        historical = catalog(connection)
        assert [row[:5] for row in historical] == [row[:5] for row in expected]
        assert database_schema_digest(connection) != expected_digest
        connection.execute(normalize)
        assert catalog(connection) == expected
        assert database_schema_digest(connection) == expected_digest
        connection.execute(normalize)
        assert catalog(connection) == expected
        assert database_schema_digest(connection) == expected_digest
