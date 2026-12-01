"""Explicitly enabled team profile over the existing roster, native host and shared allowance."""

import argparse
import hashlib
import json
from pathlib import Path

import uvicorn
from psycopg_pool import ConnectionPool

from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.browser_origin import https_origin
from scripts.company_host_config import CompanyOperators, read_operators, validate_operator_records
from scripts.company_release import verify_release
from scripts.company_work_preview import FiniteWorkLoop, ReviewedCompanyWork, read_work_config
from scripts.serve_company_preview import (
    AskCalls,
    NoModel,
    assert_preview_schema,
    compose_company_profile,
    preview_host,
)
from scripts.work_system_gate import ROOT, config_digest, require_work_proof


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("database", "tenant", "company", "model", "proof-run-id"):
        parser.add_argument("--" + name, required=True)
    for name in ("operators-config", "proof", "receipts", "static-root"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--authorize-work", action="store_true", required=True)
    parser.add_argument("--max-calls", type=int, required=True)
    parser.add_argument("--goal-loop-proof", type=Path)
    parser.add_argument("--release-manifest", type=Path)
    parser.add_argument("--worker-seconds", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--port", type=int, default=5279)
    parser.add_argument("--origin", type=https_origin)
    parser.add_argument("--reasoning-effort", default="xhigh")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    args = parser.parse_args()
    if args.max_calls <= 0 or (
        args.worker_seconds is not None and not 1 <= args.worker_seconds <= 3600
    ):
        parser.error("Use a positive shared allowance and an optional finite 1-3600 second worker")
    if args.static_root.resolve() != ROOT / "web/dist":
        parser.error("Enabled Work must use the exact source-qualified frontend build")
    release = None
    if args.release_manifest is not None:
        release = verify_release(args.release_manifest, static_root=args.static_root)
        if release.work_qualification is None:
            parser.error("Enabled Work requires a release prepared with --work")
    elif (ROOT / "release.json").exists():
        parser.error("Installed Work requires its --release-manifest")
    roster_bytes = args.operators_config.read_bytes()
    roster = CompanyOperators.model_validate_json(roster_bytes)
    configurations = []
    pinned = {args.operators_config.resolve(): hashlib.sha256(roster_bytes).hexdigest()}
    for operator in roster.operators:
        if operator.work_config is None:
            configurations.append(None)
            continue
        path = operator.work_config
        if not path.is_absolute():
            path = args.operators_config.resolve().parent / path
        config, digest = read_work_config(path)
        if config.max_model_calls > args.max_calls:
            parser.error("Each Work ceiling must fit the original shared allowance")
        if pinned.setdefault(path.resolve(), digest) != digest:
            raise PermissionError("The reviewed Work configuration changed between operators")
        configurations.append(config)
    if not any(configurations):
        parser.error("At least one Work operator needs an exact reviewed work_config")

    def guard() -> None:
        if any(config_digest(path) != digest for path, digest in pinned.items()):
            raise PermissionError("The reviewed operator or Work configuration changed")
        if (
            release is not None
            and verify_release(args.release_manifest, static_root=args.static_root) != release
        ):
            raise PermissionError("Installed Work release changed after startup")
        require_work_proof(
            args.proof,
            run_id=args.proof_run_id,
            configuration_sha256=frozenset(pinned.values()),
            qualification=release.work_qualification if release is not None else None,
        )

    goal_guard = None
    if any(
        config is not None and config.goal_completion_scope is not None for config in configurations
    ):
        if args.goal_loop_proof is None:
            parser.error("Goal execution requires --goal-loop-proof")
        from scripts.qualify_goal_work_loop import require_goal_loop_proof

        def goal_guard() -> None:
            require_goal_loop_proof(
                args.goal_loop_proof,
                qualification=release.work_qualification if release else None,
            )

        goal_guard()

    # This precedes credentials, database construction, provider construction and allowance.
    guard()
    operators = read_operators(
        args.operators_config,
        tenant=args.tenant,
        company=args.company,
        work_enabled=True,
        roster=roster,
    )
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    settings = {
        "database": args.database,
        "tenant": args.tenant,
        "company": args.company,
        "configuration_sha256": sorted(pinned.values()),
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "timeout_seconds": args.timeout_seconds,
        "proof_run_id": args.proof_run_id,
        "origin": origin,
    }
    if release is not None:
        settings["release_id"] = release.release_id
        settings["release_manifest_sha256"] = config_digest(args.release_manifest)
    if args.resume and json.loads((args.receipts / "host.json").read_bytes()) != settings:
        parser.error(
            "Restart must preserve the exact host, identities, model and original allowance"
        )
    pool = ConnectionPool(
        min_size=2,
        max_size=8,
        kwargs={
            "dbname": args.database,
            "application_name": "fyralis-enabled-work-team",
            "options": "-c statement_timeout=30000",
        },
    )
    calls = model = None
    workers = []
    try:
        pool.wait(timeout=10)
        with pool.connection() as conn:
            assert_preview_schema(conn)
        validate_operator_records(pool.connection, operators)
        model_config = CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
        calls = AskCalls(
            args.receipts, calls=args.max_calls, resume=args.resume, before_contact=guard
        )
        if not args.resume:
            calls.save("host.json", settings)
        model = ProductAskCliProvider(
            model_config,
            stage_preflight=calls.stage_preflight,
            runner=calls.invoke,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
        )
        if goal_guard is not None:
            calls.configure_pursuits(model_config, goal_guard)
        profiles = []
        for (operator, secret), reviewed_config in zip(operators, configurations, strict=True):
            policy = operator.policy
            reviewed = (
                ReviewedCompanyWork(
                    pool.connection,
                    reviewed_config,
                    policy,
                    CodexWorkModel(model_config, runner=calls.invoke),
                    pursuit_gate=calls.pursuit_gate,
                    workflow_authoring_model=CodexWorkflowAuthoringModel(
                        model_config, runner=calls.invoke
                    )
                    if reviewed_config.workflow_authoring
                    else None,
                )
                if reviewed_config is not None
                else None
            )
            provider = "codex-cli" if reviewed else "disabled"
            version = f"{args.model}:{args.reasoning_effort}" if reviewed else "disabled"
            runtime = compose_company_profile(
                pool.connection,
                model if reviewed else NoModel(),
                policy,
                semantic_config=SemanticExecutionConfig(
                    provider_id=provider, model_version=version
                ),
                goal_gap_config=SemanticExecutionConfig(
                    provider_id=provider, model_version=version
                ),
                reviewed_work=reviewed,
            )
            profiles.append(
                (
                    secret,
                    ProductGoalBrowserHttpApp(
                        runtime,
                        bearer_secret=secret,
                        policy=policy,
                        origin=origin,
                        secure_cookie=args.origin is not None,
                        operation_availability={"ask": reviewed is not None},
                        require_session_context=True,
                        release_id=release.release_id if release else None,
                    ),
                )
            )
            if reviewed is not None and args.worker_seconds is not None:
                workers.append(
                    FiniteWorkLoop(
                        reviewed.installation,
                        policy.principal,
                        seconds=args.worker_seconds,
                        join_timeout=args.timeout_seconds + 30,
                    )
                )
        for worker in workers:
            worker.start()

        def stop() -> None:
            for worker in workers:
                worker.close()

        uvicorn.run(
            preview_host(
                ProductOperatorRouter(tuple(profiles)),
                args.static_root,
                work_writes=True,
                on_shutdown=stop,
            ),
            host="127.0.0.1",
            port=args.port,
            timeout_graceful_shutdown=10,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            log_level="warning",
        )
    finally:
        for worker in workers:
            worker.close()
        if calls is not None:
            calls.close()
        pool.close(timeout=0)


if __name__ == "__main__":
    main()
