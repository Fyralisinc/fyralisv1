#!/usr/bin/env python3
"""Inspect or execute the supported shared-assimilation and independent-Learning paths."""

import argparse
import json
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict
from itertools import count
from pathlib import Path

import psycopg
from pydantic import SecretStr

from fyralis.app import GoalApiHttpApp, GoalHostPolicy, SharedIdentityBatchRunner, compose_runtime
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from fyralis.workflows import SharedIdentitySessions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect",
            "assimilate",
            "learn",
            "learning-status",
            "resume-learning",
            "refresh-gaps",
            "serve-goals",
        ),
    )
    parser.add_argument(
        "--goals",
        action="store_true",
        help="Enable declared Goal updates in the shared assimilation conversation (or inspect it)",
    )
    parser.add_argument(
        "--gap-owner-object-id",
        action="append",
        default=[],
        help="Explicit owner scope authorized for this bounded gap worker invocation",
    )
    parser.add_argument("--max-gap-refreshes", type=int, default=1)
    parser.add_argument("--goal-actor-object-id")
    parser.add_argument("--declare-goal-owner-object-id", action="append", default=[])
    parser.add_argument("--outcome-owner-object-id", action="append", default=[])
    parser.add_argument("--outcome-observation-owner-object-id", action="append", default=[])
    parser.add_argument("--next-owner-object-id", action="append", default=[])
    parser.add_argument("--next-inquiry-owner-object-id", action="append", default=[])
    parser.add_argument("--clarify-goal-owner-object-id", action="append", default=[])
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--job-id")
    parser.add_argument("--tenant")
    parser.add_argument("--principal")
    parser.add_argument("--compartment", action="append", default=[])
    parser.add_argument("--policy-version", type=int, default=1)
    parser.add_argument("--source", action="append", default=[], help="Held canonical Evidence ID")
    parser.add_argument("--fallback-owner-object-id")
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    parser.add_argument("--receipts", type=Path, help="New private directory for this invocation")
    parser.add_argument("--watch", action="store_true", help="Poll Learning; no final-tail flush")
    parser.add_argument("--max-calls", type=int, default=100)
    parser.add_argument("--max-input-bytes", type=int, default=20_000_000)
    parser.add_argument("--max-input-tokens", type=int, default=2_000_000)
    args = parser.parse_args(argv)
    if args.goals and args.action not in {"inspect", "assimilate"}:
        parser.error("--goals applies only to inspect or assimilate")
    if args.action == "refresh-gaps" and not args.gap_owner_object_id:
        parser.error("refresh-gaps requires at least one --gap-owner-object-id")
    if not 1 <= args.max_gap_refreshes <= 16:
        parser.error("--max-gap-refreshes must be between 1 and 16")
    host_secret = os.environ.get("FYRALIS_GOAL_API_TOKEN", "")
    if args.action == "serve-goals":
        if len(host_secret.encode()) < 32:
            parser.error("serve-goals requires a strong FYRALIS_GOAL_API_TOKEN (at least 32 bytes)")
        if not 1 <= args.port <= 65535:
            parser.error("port must be between 1 and 65535")
        if (
            args.declare_goal_owner_object_id or args.clarify_goal_owner_object_id
        ) and not args.goal_actor_object_id:
            parser.error("human writes require --goal-actor-object-id")
    elif (
        args.goal_actor_object_id
        or args.declare_goal_owner_object_id
        or args.clarify_goal_owner_object_id
    ):
        parser.error("Goal human-write grants apply only to serve-goals")
    budget = ConversationBudget(
        calls=args.max_calls, input_bytes=args.max_input_bytes, input_tokens=args.max_input_tokens
    )
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if args.watch and args.action != "learn":
        parser.error("--watch applies only to learn")
    writes_receipts = args.action not in {"inspect", "learning-status"}
    if args.action != "inspect":
        if not all((args.tenant, args.principal, database_url)):
            parser.error("provide --tenant, --principal and FYRALIS_DATABASE_URL")
        if args.action in {"learning-status", "resume-learning"} and not args.job_id:
            parser.error("provide --job-id")
        if writes_receipts:
            if not args.authorize_live or args.receipts is None:
                parser.error("execution needs --authorize-live and --receipts")
            if (
                args.action == "assimilate"
                and not 1 <= len(set(args.source)) == len(args.source) <= 8
            ):
                parser.error("assimilate requires one to eight distinct --source IDs")
            args.receipts.mkdir(mode=0o700, parents=True, exist_ok=False)

    def connect():
        assert database_url is not None
        return psycopg.connect(database_url)

    def save(name: str, value: object) -> None:
        if writes_receipts:
            (args.receipts / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")

    def event(value: dict[str, object]) -> None:
        budget.observe(value)
        if writes_receipts:
            with (args.receipts / "events.jsonl").open("a") as stream:
                stream.write(json.dumps(value, sort_keys=True) + "\n")

    calls = count(1)

    def run_process(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: dict[str, str] | None = None,
        abort: Callable[[], None] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        ordinal = next(calls)
        schema = Path(command[command.index("--output-schema") + 1])
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema.read_bytes())
        save(
            f"call-{ordinal:04d}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema.read_text()),
                "timeout_seconds": timeout,
            },
        )
        provider_environment = dict(environment or {})
        # Transport merges overrides with the parent environment; blank the host credential.
        provider_environment["FYRALIS_GOAL_API_TOKEN"] = ""
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=provider_environment,
                abort=abort,
                diagnostic_sink=event,
            )
        finally:
            if response.exists():
                budget.record_output(response.read_bytes())
                (args.receipts / f"call-{ordinal:04d}-response.json").write_bytes(
                    response.read_bytes()
                )
            save("usage.json", budget.snapshot())

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        ),
        runner=run_process,
        tool_runner=run_process,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    principal = (
        PrincipalContext(
            tenant_id=TenantId(args.tenant),
            principal_id=PrincipalId(args.principal),
            compartments=frozenset(args.compartment),
            policy_version=args.policy_version,
        )
        if args.action != "inspect"
        else None
    )
    goal_policy = (
        GoalHostPolicy(
            principal=principal,
            actor_object_id=ObjectId(args.goal_actor_object_id)
            if args.goal_actor_object_id
            else None,
            declaration_owner_object_ids=frozenset(
                ObjectId(x) for x in args.declare_goal_owner_object_id
            ),
            clarification_owner_object_ids=frozenset(
                ObjectId(x) for x in args.clarify_goal_owner_object_id
            ),
            refresh_owner_object_ids=frozenset(ObjectId(x) for x in args.gap_owner_object_id),
            outcome_owner_object_ids=frozenset(ObjectId(x) for x in args.outcome_owner_object_id),
            outcome_observation_owner_object_ids=frozenset(
                ObjectId(x) for x in args.outcome_observation_owner_object_id
            ),
            next_owner_object_ids=frozenset(ObjectId(x) for x in args.next_owner_object_id),
            next_inquiry_owner_object_ids=frozenset(
                ObjectId(x) for x in args.next_inquiry_owner_object_id
            ),
        )
        if principal is not None and args.action in {"serve-goals", "refresh-gaps"}
        else None
    )
    app = compose_runtime(
        connect,
        provider,
        identity_model=provider,
        goal_gap_authorizer=goal_policy.gap_authorizer if goal_policy else None,
        goal_outcome_authorizer=goal_policy.outcome_authorizer if goal_policy else None,
        goal_outcome_observation_authorizer=goal_policy.outcome_observation_authorizer
        if goal_policy
        else None,
        goal_next_authorizer=goal_policy.next_authorizer if goal_policy else None,
        goal_next_inquiry_authorizer=goal_policy.next_inquiry_authorizer if goal_policy else None,
        goal_gap_worker_authorizer=goal_policy.worker_authorizer if goal_policy else None,
        goal_declaration_authorizer=goal_policy.declaration_authorizer if goal_policy else None,
        goal_clarification_authorizer=goal_policy.clarification_authorizer if goal_policy else None,
        scientific_learning_model=provider,
        belief_reconciliation_model=provider,
        normal_write_capabilities=(
            frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})
            if args.goals
            else None
        ),
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version=f"{args.model}:{args.reasoning_effort}",
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    selected_capabilities = sorted(capability.value for capability in app.normal_write_capabilities)
    selection = {
        "normal_write_capabilities": selected_capabilities,
        "goal_contract_version": "goal-v1" if args.goals else None,
        "ingestion": "canonical Evidence held with append_for_identity",
        "identity_and_assimilation": "SharedIdentityBatchRunner.reconcile_identity_batch",
        "question_semantics": "ReconciliationSemanticModel with native Search",
        "learning": "standalone frontier and seeds; independent five-batch worker",
        "embeddings": "disabled",
        "goal_gaps": "independent bounded worker; ordinary selected-Goal QA and Search",
        "gap_owner_object_ids": args.gap_owner_object_id,
        "max_gap_refreshes": args.max_gap_refreshes,
        "goal_host_policy": goal_policy.model_dump(mode="json") if goal_policy else None,
        "goal_api_bind": f"127.0.0.1:{args.port}" if args.action == "serve-goals" else None,
        "workflow_lease_seconds": app.workflow_lease_duration.total_seconds(),
        "provider": asdict(provider.config),
        "conversation_allowances": {
            "physical_calls": args.max_calls,
            "input_bytes": args.max_input_bytes,
            "reported_input_tokens": args.max_input_tokens,
            "enforcement": "before each call; an in-flight call can exceed the allowance",
        },
        "semantic_config": app.config.model_dump(mode="json"),
    }
    if args.action == "inspect":
        print(json.dumps(selection, sort_keys=True, indent=2))
        return 0
    save("configuration.json", selection)
    assert principal is not None
    if args.action == "learning-status":
        assert app.learning_worker is not None
        print(json.dumps(app.learning_worker.inspect_job(principal, args.job_id), indent=2))
        return 0
    save(
        "invocation.json",
        {
            "action": args.action,
            "normal_write_capabilities": selected_capabilities,
            "goals": args.goals,
            "principal": principal.model_dump(mode="json"),
            "sources": args.source,
            "fallback_owner": args.fallback_owner_object_id,
            "job_id": args.job_id,
        },
    )
    if args.action == "serve-goals":
        import uvicorn

        assert goal_policy is not None
        host = GoalApiHttpApp(app, bearer_secret=SecretStr(host_secret), policy=goal_policy)
        save("usage.json", budget.snapshot())
        try:
            uvicorn.run(
                host,
                host="127.0.0.1",
                port=args.port,
                proxy_headers=False,
                access_log=False,
                server_header=False,
                log_level="warning",
            )
        finally:
            save("usage.json", budget.snapshot())
        return 0
    if args.action == "assimilate":
        result = SharedIdentityBatchRunner(
            app,
            SharedIdentitySessions(connect),
            provider,
            app.config,
        ).run(principal, tuple(EvidenceId(source) for source in args.source))
        save("result.json", result.model_dump(mode="json"))
        print(result.model_dump_json())
        return 0 if result.acknowledged and result.batch.status == "complete" else 1
    if args.action == "refresh-gaps":
        gap_outcome = app.goal_gap_worker.run_once(principal, max_refreshes=args.max_gap_refreshes)
        gap_result = gap_outcome.model_dump(mode="json")
        save("result.json", gap_result)
        print(json.dumps(gap_result, sort_keys=True))
        return 1 if gap_outcome.failed else 0
    assert app.learning_worker is not None
    if args.action == "resume-learning":
        resumed = app.learning_worker.resume_failed(principal, args.job_id)
        save("result.json", resumed)
        print(json.dumps(resumed, sort_keys=True))
        return 0 if resumed["status"] == "completed" else 1
    for poll in count(1):
        outcome = app.learning_worker.run_once(
            principal,
            fallback_owner_object_id=(
                ObjectId(args.fallback_owner_object_id) if args.fallback_owner_object_id else None
            ),
        )
        save(f"poll-{poll:04d}.json", outcome)
        print(json.dumps(outcome, sort_keys=True), flush=True)
        if not args.watch:
            return 1 if outcome["status"] == "failed" else 0
        time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
