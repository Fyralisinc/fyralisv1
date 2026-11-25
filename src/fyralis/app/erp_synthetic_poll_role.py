"""Bind one retained synthetic workload to the existing poll/backfill process role.

Production environment/onboarding registration remains outside this qualification factory.
"""

from __future__ import annotations

from collections.abc import Callable

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.worker import compose_ingestion_role_process


def run_erp_synthetic_poll_role_v1[Result](
    capture: Callable[[], Result], *, readiness: Callable[[], bool]
) -> Result:
    results: list[Result] = []

    def process_one() -> Result:
        result = capture()
        results.append(result)
        return result

    role = RuntimeRole.POLL_BACKFILL
    process = compose_ingestion_role_process(
        role,
        {
            "FYRALIS_ROLE": role.value,
            "FYRALIS_RELEASE_VERSION": __version__,
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(
                ROLE_SPECS[role].database_connections_per_pod
            ),
        },
        process_one=process_one,
        shutdown_requested=lambda: bool(results),
        idle_wait=lambda: None,
        readiness=readiness,
    )
    process.run()
    return results[0]
