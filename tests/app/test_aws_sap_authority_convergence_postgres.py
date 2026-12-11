"""Preserve both historical authority migrations at the actual native SQL boundary."""

import re
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_aws_sap_forward_convergence_preserves_sap_body_grants_and_invoker(connection_factory):
    legacy = (ROOT / "migrations/connector_runtime/057_aws_current_authority.sql").read_text()
    convergence = (
        ROOT / "migrations/connector_runtime/067_aws_sap_current_authority_convergence.sql"
    ).read_text()
    guard = legacy.split("guard text := $body$", 1)[1].split("$body$;", 1)[0]
    marker = "    SELECT * INTO primary_head FROM ingestion.primary_lifecycle_heads"

    def declared(name):
        return re.search(name + r" text := '(.*?)';", legacy).group(1).replace("''", "'")

    signature = "evidence.current_native_source_authority_valid(text,text)"
    with connection_factory() as connection:
        installed, owner, grants, definer = connection.execute(
            "SELECT pg_get_functiondef(oid),proowner,proacl,prosecdef FROM pg_proc WHERE oid=%s::regprocedure",
            (signature,),
        ).fetchone()
        assert not definer and installed.count(guard) == 1
        retained = installed.replace(guard, marker).replace(
            declared("current_types"), declared("previous_types")
        )
        assert retained.count(marker) > 1
        connection.execute(retained)
        connection.commit()
        # Exact original mistake: the older patch cannot distinguish SAP's lookup.
        with (
            pytest.raises(psycopg.errors.RaiseException, match="AWS guard requires"),
            connection.transaction(),
        ):
            connection.execute(legacy)
        connection.execute(convergence)
        connection.execute(legacy)
        corrected = connection.execute(
            "SELECT pg_get_functiondef(%s::regprocedure)", (signature,)
        ).fetchone()[0]
        assert corrected == installed
        assert (
            corrected.split("-- SAP_B1_CURRENT_AUTHORITY_V1_END", 1)[0]
            == retained.split("-- SAP_B1_CURRENT_AUTHORITY_V1_END", 1)[0]
        )
        assert (
            corrected.split("-- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END", 1)[0]
            == retained.split("-- ERP_SYNTHETIC_CURRENT_AUTHORITY_V1_END", 1)[0]
        )
        connection.execute(convergence)
        replay, replay_owner, replay_grants, replay_definer = connection.execute(
            "SELECT pg_get_functiondef(oid),proowner,proacl,prosecdef FROM pg_proc WHERE oid=%s::regprocedure",
            (signature,),
        ).fetchone()
        assert replay == installed
        assert (replay_owner, replay_grants, replay_definer) == (owner, grants, False)
