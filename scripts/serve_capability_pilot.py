#!/usr/bin/env python3
"""Serve one explicitly configured provider and named operators under one browser origin.

No company onboarding, intake continuation, external messaging or actuators.
Configuration contains secret FILE paths; operator secrets never enter a model request.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any, cast

import psycopg
import uvicorn
from pydantic import Field, SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.capability_requests import CapabilityOperationGrant
from fyralis.foundation import Contract, ObjectId, PrincipalContext
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from fyralis.semantic_loop.capability_operations import Role
from scripts.serve_company_preview import AskCalls, assert_preview_schema, preview_host


class Operator(Contract):
    principal: PrincipalContext
    actor_object_id: ObjectId
    roles: frozenset[Role]
    resource_object_ids: frozenset[ObjectId] = frozenset()
    secret_file: Path
    manage_runtime_settings: bool = False


class Pilot(Contract):
    database: str = Field(min_length=1)
    company: str = Field(min_length=1)
    provider_object_id: ObjectId
    learning_principal: PrincipalContext
    operators: tuple[Operator, ...] = Field(min_length=1, max_length=20)


def policies(config: Pilot) -> tuple[GoalHostPolicy, ...]:
    if any(o.principal.tenant_id != config.learning_principal.tenant_id for o in config.operators):
        raise ValueError("All operators and company Learning must belong to the same tenant")
    if len({o.principal.principal_id for o in config.operators}) != len(config.operators):
        raise ValueError("Operator principals must be unique")
    return tuple(
        GoalHostPolicy(
            principal=o.principal,
            actor_object_id=o.actor_object_id,
            company_name=config.company,
            capability_provider_object_id=config.provider_object_id,
            capability_roles=o.roles,
            capability_resource_object_ids=o.resource_object_ids,
        )
        for o in config.operators
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--static-root", type=Path, required=True)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--max-calls", type=int, required=True)
    parser.add_argument("--port", type=int, default=5176)
    parser.add_argument("--hostname", choices=("127.0.0.1", "localhost"), default="127.0.0.1")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--reasoning-effort", default="high")
    parser.add_argument("--timeout-seconds", type=float, default=300)
    parser.add_argument("--runtime-settings", type=Path)
    parser.add_argument("--authorize-automation", action="store_true")
    args = parser.parse_args()
    if args.max_calls <= 0 or args.timeout_seconds <= 0:
        parser.error("Use a positive, explicit call limit and timeout")
    config_bytes = args.config.read_bytes()
    config = Pilot.model_validate_json(config_bytes)
    grants = policies(config)
    runtime_settings = None
    active_settings = None
    if args.runtime_settings is not None:
        from fyralis.app.runtime_settings import RuntimeSettingsService

        managers = tuple(o.principal for o in config.operators if o.manage_runtime_settings)
        runtime_settings = RuntimeSettingsService(
            args.runtime_settings,
            config.learning_principal.tenant_id,
            lambda principal: principal in managers,
        )
        active_settings = runtime_settings.active.settings
    if args.authorize_automation and active_settings is None:
        parser.error("Automatic work requires explicit --runtime-settings")
    secrets = tuple(SecretStr(o.secret_file.read_text().strip()) for o in config.operators)
    # Constructor validates credentials before admitting any sessions or inference.
    calls = AskCalls(
        args.receipts,
        calls=args.max_calls,
        **(
            {
                "input_bytes": active_settings.provider.input_bytes,
                "input_tokens": active_settings.provider.input_tokens,
            }
            if active_settings
            else {}
        ),
    )

    def connect() -> psycopg.Connection[tuple[Any, ...]]:
        return psycopg.connect(
            dbname=config.database,
            application_name="fyralis-capability-pilot",
            options="-c statement_timeout=30000",
        )

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=active_settings.provider.timeout_seconds
            if active_settings
            else args.timeout_seconds,
            **(
                {
                    "native_context_characters": active_settings.provider.native_context_characters,
                    "native_tool_calls": active_settings.provider.native_tool_calls,
                    "response_bytes": active_settings.provider.response_bytes,
                }
                if active_settings
                else {}
            ),
        ),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )
    automatic = None
    try:
        with connect() as c:
            assert_preview_schema(c)
            for operator in config.operators:
                row = c.execute(
                    "SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                    (str(operator.principal.tenant_id), str(operator.actor_object_id)),
                ).fetchone()
                if row is None or row[0] != "person":
                    raise ValueError("Each operator must be an existing canonical Person")
        by_principal = {p.principal.principal_id: p for p in grants}

        def authorize(
            principal: PrincipalContext, provider_id: ObjectId
        ) -> CapabilityOperationGrant | None:
            policy = by_principal.get(principal.principal_id)
            return (
                None
                if policy is None
                else policy.capability_operation_authorizer(principal, provider_id)
            )

        runtime = compose_runtime(
            connect,
            provider,
            runtime_settings=runtime_settings,
            scientific_learning_model=provider,
            identity_model=provider,
            capability_operation_authorizer=authorize,
            capability_operation_learning_principal=config.learning_principal,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            semantic_config=SemanticExecutionConfig(
                provider_id="codex-cli",
                model_version=f"{args.model}:{args.reasoning_effort}",
                prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
                protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            ),
        )
        if runtime_settings is not None:
            runtime_settings.automation_status = lambda: {
                "status": "disabled" if not active_settings.automation.enabled else "not_authorized"
            }
        if args.authorize_automation and active_settings.automation.enabled:
            from fyralis.app.pilot_worker import PilotAutomationLoop

            automatic = PilotAutomationLoop(
                runtime,
                config.learning_principal,
                active_settings.automation,
                authorized=True,
                record=lambda value: calls.save("automation-status.json", value),
            )
            runtime_settings.automation_status = lambda: automatic.last
            automatic.start()
        profiles = tuple(
            (
                secret,
                ProductGoalBrowserHttpApp(
                    runtime,
                    bearer_secret=secret,
                    policy=policy,
                    origin=f"http://{args.hostname}:{args.port}",
                    secure_cookie=False,
                    operation_availability={"ask": False},
                ),
            )
            for secret, policy in zip(secrets, grants, strict=True)
        )
        host = ProductOperatorRouter(profiles)
        calls.save(
            "host.json",
            {
                "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
                "database": config.database,
                "provider_object_id": str(config.provider_object_id),
                "operators": [
                    {
                        "actor": str(p.actor_object_id),
                        "principal": str(p.principal.principal_id),
                        "roles": sorted(p.capability_roles),
                    }
                    for p in grants
                ],
                "model": args.model,
                "reasoning": args.reasoning_effort,
                "timeout_seconds": provider.config.timeout_seconds,
                **(
                    {"runtime_settings": runtime_settings.active.model_dump(mode="json")}
                    if runtime_settings
                    else {}
                ),
                "origin": f"http://{args.hostname}:{args.port}",
                "scope": "bounded automatic Learning; no intake or actuator"
                if automatic is not None
                else "human-operated pilot; no actuator",
            },
        )
        uvicorn.run(
            cast(Any, preview_host(host, args.static_root, company_writes=True)),
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            log_level="warning",
        )
    finally:
        if automatic is not None:
            automatic.close(
                timeout=provider.config.timeout_seconds
                * active_settings.automation.learning_max_passes_per_cycle
                + 30
            )
        calls.close()


if __name__ == "__main__":
    main()
