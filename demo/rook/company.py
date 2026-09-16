"""Rook-specific database, dates and source-channel presentation."""

import psycopg

from fyralis.app.company_view import CompanyView
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId


class Company(CompanyView):
    def __init__(self, database):
        super().__init__(
            lambda: psycopg.connect(
                "postgresql:///" + database, options="-c default_transaction_read_only=on"
            ),
            PrincipalContext(
                tenant_id=TenantId("rook-shared48"),
                principal_id=PrincipalId("object-test"),
                compartments=frozenset(),
                policy_version=1,
            ),
            "Rook Systems",
            RunId("rook-company-browser"),
        )

    def snapshot(self, day="latest"):
        if day != "latest" and not "2026-07-01" <= day <= "2026-08-31":
            raise ValueError("Choose a date in July or August 2026")
        result = super().snapshot(day)
        for source in result["sources"].values():
            source["channel"] = next(
                (
                    name
                    for name in ("slack", "jira", "notion", "standup")
                    if name in str(source["source_locator"])
                ),
                "standup",
            )
        return result
