"""Manual browser qualification server over authored data; no real company fulfillment.

Run as a module. Ctrl-C closes the host and retires its empty owned PostgreSQL fixture.
The fixture intentionally forbids physical provider dispatch and embeddings.
"""

import json
import os
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
import uvicorn
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.foundation import TenantId
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from scripts.serve_company_preview import preview_host
from tests.capabilities.test_operations_service import OperationalIntake, operations_env
from tests.goals.test_unified_goal_reasoning import postgres_database_url


def main():
    root = Path(os.environ["FYRALIS_TEST_RECEIPTS"])
    database = postgres_database_url.__wrapped__(root)
    dsn = next(database)
    patch = pytest.MonkeyPatch()
    try:
        env = operations_env.__wrapped__(
            lambda: psycopg.connect(dsn),
            TenantId("cement-browser-qualification"),
            datetime(
                2026,
                10,
                22 if os.environ.get("FYRALIS_BROWSER_POPULATE") == "1" else 23,
                10,
                tzinfo=UTC,
            ),
            patch,
        )
        intake = OperationalIntake()
        env.learning.propose_atomic_joint_batch = intake.propose_atomic_joint_batch
        if os.environ.get("FYRALIS_BROWSER_POPULATE") == "1":
            from tests.capabilities.test_operations_http import (
                test_http_request_to_accepted_delivery_and_feedback_with_four_operator_sessions,
            )

            test_http_request_to_accepted_delivery_and_feedback_with_four_operator_sessions(env)
        profiles = []
        for name, person in zip(
            ("customer", "planner", "loader", "acceptor"),
            (env.origin, env.planner, env.loader, env.acceptor),
            strict=True,
        ):
            grant = env.grants[str(person.principal_id)]
            secret = SecretStr(f"qualification-{name}-012345678901234567890123456789")
            policy = GoalHostPolicy(
                principal=person,
                actor_object_id=grant.actor_object_id,
                company_name="CementCo · authored qualification",
                capability_provider_object_id=env.owner.object_id,
                capability_roles=grant.roles,
                capability_resource_object_ids=grant.resource_object_ids,
            )
            profiles.append(
                (
                    secret,
                    ProductGoalBrowserHttpApp(
                        env.app,
                        bearer_secret=secret,
                        policy=policy,
                        origin="http://localhost:5188",
                        secure_cookie=False,
                        operation_availability={"ask": False},
                    ),
                )
            )
        (root / "browser-host.json").write_text(
            json.dumps(
                {
                    "database": dsn.rsplit("/", 1)[-1],
                    "qualification": "authored sources and model; actual native services and HTTP",
                    "physical_calls": 0,
                    "clock": "2026-10-23T10:00:00Z",
                    "port": 5188,
                    "provider": str(env.owner.object_id),
                },
                indent=2,
            )
        )
        uvicorn.run(
            preview_host(
                ProductOperatorRouter(tuple(profiles)),
                Path("plugins/web/client/dist"),
                company_writes=True,
            ),
            host="127.0.0.1",
            port=5188,
            log_level="warning",
            access_log=False,
            proxy_headers=False,
        )
    finally:
        with psycopg.connect(dsn) as c:
            records = c.execute(
                "SELECT action,record FROM semantic_runs.capability_request_versions "
                "ORDER BY request_id,version"
            ).fetchall()
            (root / ("browser-history-" + dsn.rsplit("/", 1)[-1] + ".json")).write_text(
                json.dumps(records, indent=2, default=str)
            )
        patch.undo()
        with suppress(StopIteration):
            next(database)


if __name__ == "__main__":
    main()
