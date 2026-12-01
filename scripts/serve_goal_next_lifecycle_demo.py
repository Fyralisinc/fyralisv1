#!/usr/bin/env python3
"""Serve a preserved Goal Next lifecycle database through the real browser product host."""

import argparse
from typing import Any

import psycopg
import uvicorn
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.semantic_loop import SemanticTurnRequest, SemanticTurnResponse

TENANT = TenantId("rook-shared48")
ROOK = ObjectId("obj_d5ad5e4e04c09d564b497e5e75525502")
QUARRY = ObjectId("obj_9a25257adebcb55718966d859cc171c8")
ACTOR = ObjectId("obj_313ba3a10359f3098458f547024c0df8")


class ReadOnlyDemoModel:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        del request
        raise RuntimeError("Live model calls are disabled in this preserved lifecycle demo")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--secret", required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    def connect() -> Connection[Any]:
        return psycopg.connect(f"postgresql:///{args.database}")

    principal = PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("rook-goal-small-operator"),
        policy_version=1,
    )
    owners = frozenset({ROOK, QUARRY})
    policy = GoalHostPolicy(
        principal=principal,
        company_name="Rook Systems",
        actor_object_id=ACTOR,
        declaration_owner_object_ids=owners,
        refresh_owner_object_ids=owners,
        outcome_owner_object_ids=owners,
        outcome_observation_owner_object_ids=owners,
        next_owner_object_ids=owners,
        next_inquiry_owner_object_ids=owners,
        graph_owner_object_ids=owners,
        authority_binding_owner_object_ids=owners,
        decision_owner_object_ids=owners,
        delegation_owner_object_ids=owners,
        scenario_owner_object_ids=owners,
        product_goal_owner_object_ids=owners,
    )
    runtime = compose_runtime(
        connect,
        ReadOnlyDemoModel(),
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_gap_authorizer=policy.gap_authorizer,
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_authorizer=policy.graph_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
        authority_binding_authorizer=policy.authority_binding_authorizer,
        decision_authorizer=policy.decision_authorizer,
        delegation_authorizer=policy.delegation_authorizer,
        scenario_authorizer=policy.scenario_authorizer,
        goal_outcome_authorizer=policy.outcome_authorizer,
        goal_outcome_observation_authorizer=policy.outcome_observation_authorizer,
        goal_next_authorizer=policy.next_authorizer,
        goal_next_inquiry_authorizer=policy.next_inquiry_authorizer,
    )
    host = ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(args.secret),
        policy=policy,
        origin="http://127.0.0.1:5173",
        secure_cookie=False,
    )
    uvicorn.run(
        host,
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
        access_log=False,
        server_header=False,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
