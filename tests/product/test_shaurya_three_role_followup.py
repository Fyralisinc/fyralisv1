"""Signed Finance, employee, and CEO acceptance with one reviewed collections record."""

import asyncio

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from tests.support.shaurya_three_role_pilot import native_gate


def test_signed_finance_staff_and_ceo_followup(postgres_database_url, tmp_path):
    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=8,
        reset=reset_pool_connection,
    ) as pool:
        assert asyncio.run(native_gate(pool.connection, tmp_path))["status"] == "pass"
