"""Run the native Jira/Slack roles for local qualification, with Think disabled."""

from __future__ import annotations

import os
import sys

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.local_role_entrypoint import LocalRoleLifecycle, compose_local_role_process
from fyralis.app.worker import ProbeKind
from scripts.run_local_github_role import start_code_readiness_server


def main() -> None:
    role = {
        "poll": RuntimeRole.POLL_BACKFILL,
        "raw": RuntimeRole.RAW_NORMALIZER,
        "evidence": RuntimeRole.EVIDENCE_COORDINATOR,
        "prethink": RuntimeRole.IDENTITY_REPAIR_REDRIVE,
        "webhook": RuntimeRole.WEBHOOK_API,
    }[sys.argv[1]]
    environment = dict(os.environ)
    environment.update(
        FYRALIS_ROLE=role.value,
        FYRALIS_RELEASE_VERSION=__version__,
        FYRALIS_ROLE_ENABLED="true",
        FYRALIS_SOURCE_INTAKE_ENABLED="true",
        FYRALIS_ROUTE_RELEASE_ENABLED="false",
        FYRALIS_THINK_ENABLED="false",
        FYRALIS_DATABASE_CONNECTIONS_PER_POD=str(ROLE_SPECS[role].database_connections_per_pod),
    )
    lifecycle = LocalRoleLifecycle(idle_wait_seconds=5 if sys.argv[1] == "prethink" else 0.2)
    with lifecycle.installed_shutdown_handlers():
        process = compose_local_role_process(role, environment, lifecycle=lifecycle)
        server = start_code_readiness_server(
            lambda: not lifecycle.shutdown_requested() and process.probe(ProbeKind.READY).ok
        )
        try:
            process.run()
        finally:
            server.shutdown()
            server.server_close()
            process.close()


if __name__ == "__main__":
    main()
