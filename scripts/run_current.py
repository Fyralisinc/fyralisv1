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
from threading import RLock
from typing import Any, cast

import psycopg
from pydantic import SecretStr

from fyralis.app import GoalApiHttpApp, GoalHostPolicy, SharedIdentityBatchRunner, compose_runtime
from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
from fyralis.app.shared_identity_batch import SharedBatchModel
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    ConversationBudget,
    atomic_contact_minimum,
    stage_contact_minimum,
)
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inspect",
            "assimilate",
            "learn",
            "review-identities",
            "review-goals",
            "review-person-goals",
            "consolidate-goals",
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
    parser.add_argument(
        "--max-learning-passes",
        type=int,
        default=1,
        help="Completed native Learning passes per maintenance cycle; backlog remains pending",
    )
    parser.add_argument(
        "--process-feedback",
        action="store_true",
        help="Explicitly permit native identity/State processing of attributed Goal feedback "
        "in this maintenance scope before assessments",
    )
    parser.add_argument(
        "--goal-id",
        action="append",
        default=[],
        help="Limit assessment and Next maintenance to these Goals; owner authority still applies",
    )
    parser.add_argument("--review-goal-owner-object-id", action="append", default=[])
    parser.add_argument("--person-goal-object-id")
    parser.add_argument("--person-goal-owner-object-id", action="append", default=[])
    parser.add_argument("--consolidate-goal-owner-object-id", action="append", default=[])
    parser.add_argument("--review-id")
    parser.add_argument("--goal-pair")
    parser.add_argument("--survivor-goal-id")
    parser.add_argument("--review-command-id")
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
    parser.add_argument(
        "--route-event-id",
        action="append",
        default=[],
        help="Exact prepared ASSIMILATE route membership; one per source",
    )
    parser.add_argument("--company-state-owner-object-id")
    parser.add_argument("--bootstrap-max-characters", type=int, default=20_000)
    parser.add_argument("--max-open-investigations", type=int, default=1_000)
    parser.add_argument("--fallback-owner-object-id")
    parser.add_argument("--identity-after-object-id", default="")
    parser.add_argument("--identity-changed-after-version", type=int, default=0)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    parser.add_argument(
        "--runtime-settings", type=Path, help="Use the same saved pilot defaults as the app host"
    )
    parser.add_argument("--receipts", type=Path, help="New private directory for this invocation")
    parser.add_argument(
        "--watch", action="store_true", help="Poll configured Goal maintenance or Learning"
    )
    parser.add_argument("--max-calls", type=int, default=100)
    parser.add_argument(
        "--require-correction",
        action="store_true",
        help="Require one additional corrective-author contact before starting "
        "atomic authoring; core publication has no separate LLM reviewer",
    )
    parser.add_argument("--max-input-bytes", type=int, default=20_000_000)
    parser.add_argument("--max-input-tokens", type=int, default=2_000_000)
    args = parser.parse_args(argv)
    if args.identity_changed_after_version < 0:
        parser.error("--identity-changed-after-version must be nonnegative")
    if args.action != "review-identities" and (
        args.identity_after_object_id or args.identity_changed_after_version
    ):
        parser.error("identity review cursors apply only to review-identities")
    if args.goals and args.action not in {"inspect", "assimilate"}:
        parser.error("--goals applies only to inspect or assimilate")
    if args.require_correction and args.action not in {"inspect", "assimilate"}:
        parser.error("--require-correction applies only to inspect or assimilate")
    if args.action == "refresh-gaps" and not args.gap_owner_object_id:
        parser.error("refresh-gaps requires at least one --gap-owner-object-id")
    if args.process_feedback and (
        args.action not in {"refresh-gaps", "learn"} or not args.gap_owner_object_id
    ):
        parser.error("--process-feedback requires scoped refresh-gaps or learn maintenance")
    if args.person_goal_object_id or args.person_goal_owner_object_id:
        if args.action not in {"review-person-goals", "refresh-gaps", "learn"}:
            parser.error("Personal Goal review applies to review-person-goals or maintenance")
        if not args.person_goal_object_id or not args.person_goal_owner_object_id:
            parser.error("Personal Goal review requires a canonical Person and owner scope")
        if args.action in {"learn", "refresh-gaps"} and not args.gap_owner_object_id:
            parser.error("Personal maintenance requires the existing Goal worker owner scope")
    if args.action == "review-person-goals" and not args.person_goal_object_id:
        parser.error("review-person-goals requires --person-goal-object-id and owner scope")
    if args.goal_id and args.action not in {"learn", "refresh-gaps"}:
        parser.error("--goal-id applies only to learn or refresh-gaps maintenance")
    if (
        args.action in {"review-goals", "consolidate-goals"}
        and not args.review_goal_owner_object_id
    ):
        parser.error(
            "Goal maintenance requires --review-goal-owner-object-id and --gap-owner-object-id"
        )
    if not set(args.review_goal_owner_object_id) <= set(args.gap_owner_object_id):
        parser.error("Reviewed owners also require Goal gap refresh authority")
    if args.action in {"learn", "refresh-gaps"} and not set(args.next_owner_object_id) <= set(
        args.gap_owner_object_id
    ):
        parser.error("Maintained Next owners also require Goal gap refresh authority")
    if args.action in {"learn", "refresh-gaps"} and not set(args.outcome_owner_object_id) <= set(
        args.gap_owner_object_id
    ):
        parser.error("Maintained outcome owners also require Goal gap refresh authority")
    if args.action == "consolidate-goals" and not (
        args.review_id
        and args.goal_pair
        and args.survivor_goal_id
        and args.consolidate_goal_owner_object_id
    ):
        parser.error(
            "Consolidation requires --review-id, --goal-pair, "
            "--survivor-goal-id and owner authority"
        )
    if not 1 <= args.max_gap_refreshes <= 16:
        parser.error("--max-gap-refreshes must be between 1 and 16")
    if not 1 <= args.max_learning_passes <= 16:
        parser.error("--max-learning-passes must be between 1 and 16")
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
    if args.route_event_id and args.action != "assimilate":
        parser.error("--route-event-id applies only to assimilate")
    runtime_settings = None
    active_settings = None
    if args.runtime_settings is not None:
        from fyralis.app.runtime_settings import RuntimeSettingsService

        if not args.tenant:
            parser.error("--runtime-settings requires the explicit --tenant")
        runtime_settings = RuntimeSettingsService(
            args.runtime_settings, TenantId(args.tenant), lambda p: False
        )
        active_settings = runtime_settings.active.settings
        args.timeout_seconds = active_settings.provider.timeout_seconds
        args.max_input_bytes = active_settings.provider.input_bytes
        args.max_input_tokens = active_settings.provider.input_tokens
        args.max_learning_passes = active_settings.automation.learning_max_passes_per_cycle
    budget = ConversationBudget(
        calls=args.max_calls, input_bytes=args.max_input_bytes, input_tokens=args.max_input_tokens
    )
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if args.watch and args.action not in {"learn", "refresh-gaps"}:
        parser.error("--watch applies only to learn or refresh-gaps")
    goal_watch_seconds = active_settings.automation.lifetime_seconds if active_settings else 3600
    goal_poll_seconds = active_settings.automation.poll_seconds if active_settings else 5
    if (
        args.watch
        and args.action == "refresh-gaps"
        and active_settings is not None
        and not active_settings.automation.enabled
    ):
        parser.error("Goal polling requires automatic work enabled in the active settings")
    writes_receipts = args.action not in {"inspect", "learning-status"}
    if args.action != "inspect":
        if not all((args.tenant, args.principal, database_url)):
            parser.error("provide --tenant, --principal and FYRALIS_DATABASE_URL")
        if args.action in {"learning-status", "resume-learning"} and not args.job_id:
            parser.error("provide --job-id")
        if writes_receipts:
            if not args.authorize_live or args.receipts is None:
                parser.error("execution needs --authorize-live and --receipts")
            if args.action == "assimilate":
                maximum = 100 if args.route_event_id else 8
                if not 1 <= len(set(args.source)) == len(args.source) <= maximum:
                    parser.error(f"assimilate requires one to {maximum} distinct --source IDs")
                if args.route_event_id and (
                    len(set(args.route_event_id)) != len(args.route_event_id)
                    or len(args.route_event_id) != len(args.source)
                ):
                    parser.error("exact routes must distinctly cover every source")
            args.receipts.mkdir(mode=0o700, parents=True, exist_ok=False)

    def connect() -> psycopg.Connection[Any]:
        assert database_url is not None
        return psycopg.connect(database_url)

    receipt_lock = RLock()

    def save(name: str, value: object) -> None:
        if writes_receipts:
            with receipt_lock:
                path = args.receipts / name
                temporary = path.with_suffix(".next")
                descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(descriptor, "w") as stream:
                    json.dump(value, stream, sort_keys=True, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)

    def save_budget() -> None:
        with receipt_lock:
            save("usage.json", budget.snapshot())
            save("budget-status.json", budget.admission_status())

    def hold(error: ConversationAllowanceExceeded, stage: str, *, charged: bool) -> None:
        save_budget()
        save(
            "budget-hold.json",
            {
                "status": "budget_paused",
                "error_code": error.error_code,
                "reason": str(error),
                "stage": stage,
                "dispatch_attempt_charged": charged,
                "work": "Existing native checkpoints, publication receipts and call artifacts "
                "are retained; this receipt does not restart or replace them.",
                "continuation": "Requires explicit accounted authorization; no automatic retry "
                "or allowance increase.",
            },
        )

    def event(value: dict[str, object]) -> None:
        budget.observe(value)
        if writes_receipts:
            with receipt_lock, (args.receipts / "events.jsonl").open("a") as stream:
                stream.write(json.dumps(value, sort_keys=True) + "\n")
                save_budget()

    def run_process(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: dict[str, str] | None = None,
        abort: Callable[[], None] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        schema = Path(command[command.index("--output-schema") + 1])
        response = Path(command[command.index("--output-last-message") + 1])
        try:
            ordinal = budget.begin_call(prompt, schema.read_bytes())
        except ConversationAllowanceExceeded as error:
            try:
                hold(error, schema.name, charged=False)
            except BaseException as receipt_error:
                error.add_note("Budget hold receipt also failed: " + type(receipt_error).__name__)
            raise
        provider_environment = dict(environment or {})
        # Transport merges overrides with the parent environment; blank the host credential.
        provider_environment["FYRALIS_GOAL_API_TOKEN"] = ""

        def call_event(value: dict[str, object]) -> None:
            event({**value, "physical_call_ordinal": ordinal})

        def check_abort() -> None:
            if abort is not None:
                abort()
            budget.check_observed_input_bytes()

        primary_error: BaseException | None = None
        try:
            save_budget()
            save(
                f"call-{ordinal:04d}-request.json",
                {
                    "prompt": prompt,
                    "schema": json.loads(schema.read_text()),
                    "timeout_seconds": timeout,
                },
            )
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=provider_environment,
                abort=check_abort,
                diagnostic_sink=call_event,
            )
        except BaseException as error:
            primary_error = error
            try:
                save(
                    f"call-{ordinal:04d}-failure.json",
                    {
                        "type": type(error).__name__,
                        "message": str(error),
                    },
                )
                if isinstance(error, ConversationAllowanceExceeded):
                    hold(error, schema.name, charged=True)
            except BaseException as receipt_error:
                error.add_note("Failure receipt also failed: " + type(receipt_error).__name__)
            raise
        finally:
            budget.finish_call(ordinal)
            try:
                if response.exists():
                    output = response.read_bytes()
                    budget.record_output(output)
                    (args.receipts / f"call-{ordinal:04d}-response.json").write_bytes(output)
                save_budget()
                if budget.admission_status()["reason"] == "conversation_unknown_input_usage":
                    hold(
                        ConversationAllowanceExceeded(
                            "Input usage for this charged invocation is unknown; "
                            "preserve its artifacts before an explicit accounted handoff.",
                            error_code="conversation_unknown_input_usage",
                        ),
                        schema.name,
                        charged=True,
                    )
            except BaseException as receipt_error:
                if primary_error is None:
                    raise
                primary_error.add_note(
                    "Final call receipt also failed: " + type(receipt_error).__name__
                )

    def stage_preflight(stage: str) -> None:
        minimum = stage_contact_minimum(
            stage, goals=bool(args.goals), correction=args.require_correction
        )
        try:
            budget.require_calls(minimum, stage)
        except ConversationAllowanceExceeded as error:
            try:
                hold(error, stage, charged=False)
            except BaseException as receipt_error:
                error.add_note("Budget hold receipt also failed: " + type(receipt_error).__name__)
            raise

    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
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
        runner=run_process,
        tool_runner=run_process,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
        stage_preflight=stage_preflight,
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
            review_owner_object_ids=frozenset(
                ObjectId(x) for x in args.review_goal_owner_object_id
            ),
            product_goal_owner_object_ids=frozenset(
                ObjectId(x) for x in {*args.person_goal_owner_object_id, *args.gap_owner_object_id}
            ),
            consolidate_owner_object_ids=frozenset(
                ObjectId(x) for x in args.consolidate_goal_owner_object_id
            ),
            outcome_owner_object_ids=frozenset(ObjectId(x) for x in args.outcome_owner_object_id),
            outcome_observation_owner_object_ids=frozenset(
                ObjectId(x) for x in args.outcome_observation_owner_object_id
            ),
            next_owner_object_ids=frozenset(ObjectId(x) for x in args.next_owner_object_id),
            next_inquiry_owner_object_ids=frozenset(
                ObjectId(x) for x in args.next_inquiry_owner_object_id
            ),
        )
        if principal is not None
        and (
            args.action
            in {
                "serve-goals",
                "refresh-gaps",
                "review-goals",
                "consolidate-goals",
                "review-person-goals",
            }
            or args.gap_owner_object_id
        )
        else None
    )
    app = compose_runtime(
        connect,
        provider,
        runtime_settings=runtime_settings,
        identity_model=provider,
        goal_gap_authorizer=goal_policy.gap_authorizer if goal_policy else None,
        goal_gap_reader_authorizer=(
            goal_policy.product_goal_authorizer
            if goal_policy and args.person_goal_object_id
            else None
        ),
        person_goal_model=provider if args.person_goal_object_id else None,
        person_goal_actor_object_id=ObjectId(args.person_goal_object_id)
        if args.person_goal_object_id
        else None,
        person_goal_owner_object_ids=frozenset(
            ObjectId(x) for x in args.person_goal_owner_object_id
        ),
        person_goal_authorizer=(
            lambda p, o: p == principal and str(o) == args.person_goal_object_id
        )
        if args.person_goal_object_id
        else None,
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
        identity_review_model=provider,
        goal_review_model=provider if args.review_goal_owner_object_id else None,
        goal_review_authorizer=goal_policy.review_authorizer if goal_policy else None,
        goal_consolidation_authorizer=goal_policy.consolidation_authorizer if goal_policy else None,
        belief_reconciliation_model=provider,
        normal_write_capabilities=(
            frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL})
            if args.goals
            else None
        ),
        semantic_config=SemanticExecutionConfig(
            bootstrap_max_characters=args.bootstrap_max_characters,
            max_open_investigations_per_tenant=args.max_open_investigations,
            company_state_owner_object_id=(
                ObjectId(args.company_state_owner_object_id)
                if args.company_state_owner_object_id
                else None
            ),
            provider_id="codex-cli",
            model_version=f"{args.model}:{args.reasoning_effort}",
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    selected_capabilities = sorted(capability.value for capability in app.normal_write_capabilities)
    selection = {
        "normal_write_capabilities": selected_capabilities,
        "goal_contract_version": "goal-v2" if args.goals else None,
        "ingestion": "canonical Evidence held with append_for_identity",
        "identity_and_assimilation": (
            "SharedIdentityBatchRunner.run -> propose_atomic_joint_batch"
            if provider.supports_identity_selectors and provider.supports_atomic_joint_submission
            else "SharedIdentityBatchRunner.run -> reconcile_identity_batch"
        ),
        "question_semantics": "ReconciliationSemanticModel with native Search",
        "learning": (
            f"native research and Goal reasoning; "
            f"{active_settings.automation.learning_every_batches if active_settings else 5}"
            "-batch trigger; resumable tool budget"
        ),
        "identity_review": (
            "explicit read-only Learning maintenance; no automatic scheduling or merges"
        ),
        "embeddings": "disabled",
        "goal_gaps": "shared Learning conversation; native Goal QA/Search and bounded due-work",
        "gap_owner_object_ids": args.gap_owner_object_id,
        "max_gap_refreshes": args.max_gap_refreshes,
        "max_learning_passes": args.max_learning_passes,
        "maintained_goal_ids": args.goal_id,
        "personal_goal_actor_object_id": args.person_goal_object_id,
        "personal_goal_tag_owner_object_ids": args.person_goal_owner_object_id,
        "goal_next_maintenance": "same conversation; current assessment and native Next authority",
        "goal_feedback_processing": args.process_feedback,
        **(
            {"goal_poll_seconds": goal_poll_seconds, "goal_watch_seconds": goal_watch_seconds}
            if args.action == "refresh-gaps" and args.watch
            else {}
        ),
        "goal_outcome_maintenance": bool(args.outcome_owner_object_id),
        "goal_host_policy": goal_policy.model_dump(mode="json") if goal_policy else None,
        "goal_api_bind": f"127.0.0.1:{args.port}" if args.action == "serve-goals" else None,
        "workflow_lease_seconds": app.workflow_lease_duration.total_seconds(),
        "provider": asdict(provider.config),
        **(
            {"runtime_settings": runtime_settings.active.model_dump(mode="json")}
            if runtime_settings
            else {}
        ),
        "conversation_allowances": {
            "physical_calls": args.max_calls,
            "input_bytes": args.max_input_bytes,
            "reported_input_tokens": args.max_input_tokens,
            "enforcement": "charge before dispatch; stop unknown-usage continuations; "
            "check observed input bytes at native process polls; reported "
            "tokens are admission thresholds, not backend in-flight hard caps",
        },
        "atomic_contact_profile": {
            "clean_minimum": atomic_contact_minimum("atomic-joint-batch", goals=args.goals),
            "one_substantive_correction_minimum": atomic_contact_minimum(
                "atomic-joint-batch", goals=args.goals, correction=True
            ),
            "require_correction": args.require_correction,
            "mechanical_correction": "native staging within the author interaction",
            "scope": "lower bounds; semantic review errors or concurrent change can need more",
        },
        "semantic_config": app.config.model_dump(mode="json"),
    }
    if args.action == "inspect":
        print(json.dumps(selection, sort_keys=True, indent=2))
        return 0
    save("configuration.json", selection)
    save_budget()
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
            "route_event_ids": args.route_event_id,
            "fallback_owner": args.fallback_owner_object_id,
            "job_id": args.job_id,
            "identity_after_object_id": args.identity_after_object_id,
            "identity_changed_after_version": args.identity_changed_after_version,
        },
    )
    if args.action == "serve-goals":
        import uvicorn

        assert goal_policy is not None
        host = GoalApiHttpApp(app, bearer_secret=SecretStr(host_secret), policy=goal_policy)
        save_budget()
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
            save_budget()
        return 0
    if args.action == "assimilate":
        result = SharedIdentityBatchRunner(
            app,
            provider,
            app.config,
        ).run(
            principal,
            tuple(EvidenceId(source) for source in args.source),
            route_event_ids=tuple(args.route_event_id) if args.route_event_id else None,
        )
        save("result.json", result.model_dump(mode="json"))
        print(result.model_dump_json())
        return 0 if result.acknowledged and result.batch.status == "complete" else 1
    feedback = (
        GoalFeedbackMaintenance(
            app,
            SharedIdentityBatchRunner(app, cast(SharedBatchModel, provider), app.config),
            owner_object_ids=frozenset(ObjectId(x) for x in args.gap_owner_object_id),
            authorizer=goal_policy.gap_authorizer,
        )
        if args.process_feedback and goal_policy is not None
        else None
    )
    if args.action == "refresh-gaps":
        deadline = time.monotonic() + goal_watch_seconds

        def pause_goal_poll() -> None:
            time.sleep(min(goal_poll_seconds, max(0, deadline - time.monotonic())))

        def watch_stopped() -> bool:
            if not args.watch or time.monotonic() < deadline:
                return False
            stopped = {"status": "stopped", "reason": "polling_lifetime_elapsed"}
            save("stopped.json", stopped)
            print(json.dumps(stopped, sort_keys=True), flush=True)
            return True

        try:
            for poll in count(1):
                if watch_stopped():
                    return 0
                feedback_result = (
                    feedback.run_once(
                        principal, limit=args.max_gap_refreshes, goal_ids=tuple(args.goal_id)
                    ).model_dump(mode="json")
                    if feedback is not None
                    else None
                )
                if feedback_result is not None and feedback_result["pending"]:
                    pending_result = {
                        "status": feedback_result["status"],
                        "goal_feedback": feedback_result,
                    }
                    save(f"poll-{poll:04d}.json" if args.watch else "result.json", pending_result)
                    save_budget()
                    print(json.dumps(pending_result, sort_keys=True), flush=True)
                    if feedback_result["status"] in {"failed", "needs_attention"}:
                        return 1
                    if not args.watch:
                        return 0
                    pause_goal_poll()
                    continue
                if watch_stopped():
                    return 0
                gap_outcome = app.goal_gap_worker.run_once(
                    principal,
                    max_refreshes=args.max_gap_refreshes,
                    goal_ids=tuple(args.goal_id),
                    maintain_outcomes=bool(args.outcome_owner_object_id),
                    stop_on_failure=True,
                )
                gap_result = gap_outcome.model_dump(mode="json")
                if feedback_result is not None:
                    gap_result["goal_feedback"] = feedback_result
                save(f"poll-{poll:04d}.json" if args.watch else "result.json", gap_result)
                save_budget()
                print(json.dumps(gap_result, sort_keys=True), flush=True)
                review_status = (gap_outcome.goal_review or {}).get("status")
                failed = (
                    gap_outcome.failed
                    or gap_outcome.next_failed
                    or gap_outcome.outcome_failed
                    or review_status in {"failed", "needs_attention"}
                    or (gap_outcome.person_goal_review or {}).get("status")
                    in {"failed", "attention_required"}
                )
                if failed or not args.watch:
                    return 1 if failed else 0
                pause_goal_poll()
        finally:
            save_budget()
    if args.action == "review-person-goals":
        try:
            reviewed = (
                app.person_goals.prepare(
                    principal, ObjectId(args.person_goal_object_id), args.review_command_id
                )
                if args.review_command_id
                else app.person_goals.run_once(principal)
            )
            save("result.json", reviewed)
            print(json.dumps(reviewed, sort_keys=True))
            return 0 if reviewed["status"] in {"completed", "idle"} else 1
        finally:
            save_budget()
    if args.action in {"review-goals", "consolidate-goals"}:
        try:
            if args.action == "consolidate-goals":
                reviewed = app.goal_reviews.consolidate(
                    principal, args.review_id, args.goal_pair, args.survivor_goal_id
                )
            elif args.review_command_id:
                reviewed = app.goal_reviews.review(principal, args.review_command_id)
            else:
                reviewed = app.goal_reviews.run_once(principal)
            save("result.json", reviewed)
            print(json.dumps(reviewed, sort_keys=True))
            return 0 if reviewed["status"] in {"completed", "consolidated", "not_due"} else 1
        finally:
            save_budget()
    assert app.learning_worker is not None
    if args.action == "review-identities":
        try:
            reviewed = app.learning_worker.review_identities(
                principal,
                changed_after_version=args.identity_changed_after_version,
                after_object_id=args.identity_after_object_id,
            )
            save("result.json", reviewed)
            print(json.dumps(reviewed, sort_keys=True))
            return 0 if reviewed["status"] in {"reviewed", "no_pairs"} else 1
        finally:
            save_budget()
    if args.action == "resume-learning":
        resumed = app.learning_worker.resume_failed(
            principal, args.job_id, max_passes=args.max_learning_passes
        )
        save("result.json", resumed)
        print(json.dumps(resumed, sort_keys=True))
        return 0 if resumed["status"] in {"completed", "running"} else 1
    for poll in count(1):
        feedback_result = (
            feedback.run_once(
                principal, limit=args.max_gap_refreshes, goal_ids=tuple(args.goal_id)
            ).model_dump(mode="json")
            if feedback is not None
            else None
        )
        if feedback_result is not None and feedback_result["pending"]:
            pending_result = {"status": feedback_result["status"], "goal_feedback": feedback_result}
            save(f"poll-{poll:04d}.json", pending_result)
            save_budget()
            print(json.dumps(pending_result, sort_keys=True), flush=True)
            if feedback_result["status"] in {"failed", "needs_attention"}:
                return 1
            if not args.watch:
                return 0
            time.sleep(5)
            continue
        maintenance = None
        if args.gap_owner_object_id:
            # Prepare due Goal work before the shared reasoning conversation.
            maintenance = app.goal_gap_worker.run_once(
                principal,
                max_refreshes=args.max_gap_refreshes,
                goal_ids=tuple(args.goal_id),
                maintain_outcomes=bool(args.outcome_owner_object_id),
                defer_reasoning=app.goal_reasoning is not None,
            ).model_dump(mode="json")
        maintenance_failed = maintenance is not None and (
            maintenance["failed"] or maintenance["next_failed"] or maintenance["outcome_failed"]
        )
        run_learning = app.learning_worker.run_once
        if app.goal_reasoning is not None:
            from functools import partial

            run_learning = partial(
                app.goal_reasoning.run_cycle,
                app.learning_worker,
                limit=args.max_gap_refreshes if args.gap_owner_object_id else 0,
                goal_ids=tuple(args.goal_id),
            )
        outcome: dict[str, Any] = (
            {"status": "needs_attention"}
            if maintenance_failed
            else run_learning(
                principal,
                max_passes=args.max_learning_passes,
                fallback_owner_object_id=(
                    ObjectId(args.fallback_owner_object_id)
                    if args.fallback_owner_object_id
                    else None
                ),
            )
        )
        if maintenance is not None:
            outcome["goal_maintenance"] = maintenance
            outcome["maintenance_needs_attention"] = any(
                (maintenance.get(key) or {}).get("status")
                in {"failed", "needs_attention", "attention_required"}
                for key in ("goal_review", "person_goal_review")
            )
        if feedback_result is not None:
            outcome["goal_feedback"] = feedback_result
        save(f"poll-{poll:04d}.json", outcome)
        save_budget()
        print(json.dumps(outcome, sort_keys=True), flush=True)
        maintenance = outcome.get("goal_maintenance", {})
        failed = (
            outcome["status"] in {"failed", "needs_attention", "budget_paused"}
            or maintenance.get("failed")
            or maintenance.get("next_failed")
            or maintenance.get("outcome_failed")
        )
        if failed:
            return 1
        if not args.watch:
            return 0
        time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
