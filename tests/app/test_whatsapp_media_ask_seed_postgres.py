"""Native, idempotent database preparation for the media-Ask practical matrix."""

from __future__ import annotations

from typing import Any

from scripts.seed_whatsapp_media_ask_demo import ENTRY_VERSION_ID, STATEMENT, seed


def test_juniper_seed_is_idempotent_and_does_not_precompute_product_ask(
    postgres_database_url: str, connection_factory: Any
) -> None:
    tenant = "tenant-whatsapp-media-ask-seed"
    principal = "whatsapp-reader"
    assert seed(postgres_database_url, tenant, principal) == "seeded"
    assert seed(postgres_database_url, tenant, principal) == "already_seeded"

    with connection_factory() as connection:
        statement = connection.execute(
            "SELECT dimension,statement FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND entry_version_id=%s",
            (tenant, ENTRY_VERSION_ID),
        ).fetchone()
        evidence_count = connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND content=%s",
            (tenant, STATEMENT),
        ).fetchone()[0]
        ask_count = connection.execute(
            "SELECT count(*) FROM semantic_runs.product_ask_requests WHERE tenant_id=%s",
            (tenant,),
        ).fetchone()[0]
    assert statement == ("operating schedule", STATEMENT)
    assert evidence_count == 1
    assert ask_count == 0
