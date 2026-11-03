#!/usr/bin/env python3
"""Serve existing company records with explicitly admitted product operations."""

import argparse
import asyncio
import fcntl
import json
import logging
import os
import time
from collections.abc import Callable
from pathlib import Path
from threading import Lock, RLock
from typing import Any

import uvicorn
from pydantic import SecretStr

from fyralis.answering.errors import QuestionNotAnswered
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.migrations import load_migration_bundle
from fyralis.evidence import signal_type_catalog
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_transport import CodexCliConfig, _run_process
from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig
from scripts.browser_origin import https_origin


class NoModel:
    def deliberate(self, request: Any) -> Any:
        raise QuestionNotAnswered("Ask answering has not been enabled in this preview")


def assert_preview_schema(connection: Any) -> None:
    """Reject a mismatched release before saved reads can silently disappear."""
    bundle = load_migration_bundle()
    expected = {
        (component.name, path): bundle.file_digests[path]
        for component in bundle.components
        for path in component.migrations
    }
    applied = {
        (component, path): checksum
        for component, path, checksum in connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        )
    }
    if applied != expected:
        raise RuntimeError(
            "Preview schema does not match this runtime. Apply its existing migration "
            "bundle before starting the preview."
        )


class AskCalls:
    """Fresh, bounded preview allowance; every dispatch is reserved before contact."""

    def __init__(
        self, directory: Path, *, calls: int, runner: Any = _run_process, resume: bool = False
    ) -> None:
        self.budget = ConversationBudget(
            calls=calls, input_bytes=20_000_000, input_tokens=2_000_000
        )
        allowance = {"calls": calls, "input_bytes": 20_000_000, "input_tokens": 2_000_000}
        if not resume:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        self._lease = os.fdopen(
            os.open(directory / "host.lock", os.O_RDWR | os.O_CREAT, 0o600), "w"
        )
        try:
            fcntl.flock(self._lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if resume:
                if json.loads((directory / "allowance.json").read_text()) != allowance:
                    raise ValueError("Ask restart must preserve the original allowance")
                usage = json.loads((directory / "usage.json").read_text())
                if any(v is not None and (type(v) is not int or v < 0) for v in usage.values()):
                    raise ValueError("Invalid saved Ask usage")
                self.budget.usage = ConversationUsage(**usage)
                spent = self.budget.usage.physical_calls
                requests = sorted(directory.glob("call-*-request.json"))
                if (
                    spent > calls
                    or len(requests) != spent
                    or any(
                        not (directory / f"call-{ordinal:04d}-request.json").exists()
                        or not any(
                            (directory / f"call-{ordinal:04d}-{kind}.json").exists()
                            for kind in ("response", "failure")
                        )
                        for ordinal in range(1, spent + 1)
                    )
                ):
                    raise ValueError("Unsettled Ask dispatch; preserve receipts before restart")
        except BaseException:
            self.close()
            raise
        self.directory, self.runner = directory, runner
        self._dispatch_lock, self._receipt_lock = Lock(), RLock()
        if not resume:
            self.save("allowance.json", allowance)
            self.save("usage.json", self.budget.snapshot())

    def close(self) -> None:
        self._lease.close()

    def save(self, name: str, value: Any) -> None:
        with self._receipt_lock:
            path = self.directory / name
            temporary = path.with_suffix(".next")
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                json.dump(value, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)

    def event(self, value: dict[str, Any]) -> None:
        with self._receipt_lock:
            self.budget.observe(value)
            descriptor = os.open(
                self.directory / "events.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
            )
            with os.fdopen(descriptor, "a") as stream:
                stream.write(json.dumps(value, sort_keys=True) + "\n")
            self.save("usage.json", self.budget.snapshot())

    def invoke(
        self,
        command: Any,
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: Any = None,
        abort: Any = None,
    ) -> Any:
        with self._dispatch_lock:
            schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
            with self._receipt_lock:
                self.budget.begin_call(prompt, schema)
                ordinal = self.budget.snapshot()["physical_calls"]
                self.save("usage.json", self.budget.snapshot())
            self.save(
                f"call-{ordinal:04d}-request.json",
                {
                    "prompt": prompt,
                    "schema": json.loads(schema),
                    "timeout_seconds": timeout,
                },
            )
            child_environment = dict(environment or {})
            child_environment["FYRALIS_GOAL_API_TOKEN"] = ""
        # Maintenance's CLI process must not block independent Product API dispatch.
        # Both lanes reserve through the same short lock and the same durable allowance.
        try:
            return self.runner(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=child_environment,
                abort=abort,
                diagnostic_sink=self.event,
            )
        except Exception as error:
            self.save(
                f"call-{ordinal:04d}-failure.json",
                {"type": type(error).__name__, "message": str(error)},
            )
            raise
        finally:
            response = Path(command[command.index("--output-last-message") + 1])
            if response.exists():
                output = response.read_bytes()
                with self._receipt_lock:
                    self.budget.record_output(output)
                    self.save("usage.json", self.budget.snapshot())
                self.save(f"call-{ordinal:04d}-response.json", {"text": output.decode()})

    def invoke_response(self, body: dict[str, Any], send: Any) -> dict[str, Any]:
        """Reserve durably under the lock; independent HTTP calls may then overlap."""
        schema = json.dumps(body["text"]["format"]["schema"]).encode()
        # UTF-8 bytes conservatively bound text tokens; include envelope headroom.
        # An indeterminate transport failure retains this reservation across restart.
        reserved = len(json.dumps(body).encode()) + 1024
        with self._dispatch_lock, self._receipt_lock:
            self.budget.begin_call(
                body.get("instructions", "") + body["input"],
                schema,
                input_token_reservation=reserved,
            )
            ordinal = self.budget.snapshot()["physical_calls"]
            self.save("usage.json", self.budget.snapshot())
            self.save(f"call-{ordinal:04d}-request.json", body)
        started = time.perf_counter()
        try:
            result: dict[str, Any] = send(body)
        except Exception as error:
            self.save(
                f"call-{ordinal:04d}-failure.json",
                {
                    "type": type(error).__name__,
                    "message": str(error),
                    "elapsed_seconds": time.perf_counter() - started,
                },
            )
            raise
        usage = result.get("usage", {})
        self.save(f"call-{ordinal:04d}-response.json", result)
        self.budget.record_output(json.dumps(result).encode())
        self.event(
            {
                "event": "provider_completed",
                "ordinal": ordinal,
                "elapsed_seconds": time.perf_counter() - started,
                "request_id": result.get("request_id"),
                "response_id": result.get("id"),
                "model": result.get("model"),
                "effort": body["reasoning"]["effort"],
                "reserved_input_tokens": reserved,
                "usage": {
                    "input_tokens": usage.get("input_tokens", 0),
                    "cached_input_tokens": usage.get("input_tokens_details", {}).get(
                        "cached_tokens", 0
                    ),
                    "output_tokens": usage.get("output_tokens", 0),
                    "reasoning_output_tokens": usage.get("output_tokens_details", {}).get(
                        "reasoning_tokens", 0
                    ),
                },
            }
        )
        return result


def preview_host(product: Any, static_root: Path, *, company_writes: bool = False,
                 work_writes: bool = False, on_shutdown: Callable[[], None] | None = None) -> Any:
    files = {
        "/": ("index.html", "text/html; charset=utf-8"),
        "/main.js": ("main.js", "text/javascript; charset=utf-8"),
        "/main.css": ("main.css", "text/css; charset=utf-8"),
    }
    for asset in (static_root / "assets").glob("*"):
        content_type = {
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
        }.get(asset.suffix)
        if asset.is_file() and content_type is not None:
            files["/assets/" + asset.name] = ("assets/" + asset.name, content_type)

    # Capture one release before accepting requests. An evicted cloud-backed file
    # must never block the event loop and prevent unrelated API requests.
    static_files = {
        path: ((static_root / name).read_bytes(), content_type)
        for path, (name, content_type) in files.items()
        if (static_root / name).is_file()
    }
    # Portfolio traversals must not occupy every executor worker and DB connection.
    # A single admitted bulk read leaves room for a Goal, original source and Ask.
    bulk_reads = asyncio.Semaphore(1)
    bulk_paths = {
        "/goals", "/company/home", "/company/projection", "/company/cards",
        "/company/personal-goals", "/company/review-queue", "/company/context",
        "/company/assessment-coverage",
    }

    async def admit_bulk(receive: Any) -> bool:
        if not bulk_reads.locked():
            await bulk_reads.acquire()
            return True

        async def disconnected() -> None:
            while (await receive())["type"] != "http.disconnect":
                await asyncio.sleep(0)

        turn = asyncio.create_task(bulk_reads.acquire())
        gone = asyncio.create_task(disconnected())
        claimed = False
        try:
            done, _ = await asyncio.wait((turn, gone), return_when=asyncio.FIRST_COMPLETED)
            if gone in done:
                return False
            claimed = True
            return True
        finally:
            for task in (turn, gone):
                if not task.done():
                    task.cancel()
            await asyncio.gather(turn, gone, return_exceptions=True)
            if not claimed and not turn.cancelled() and turn.exception() is None:
                bulk_reads.release()

    async def host(scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            async def lifecycle_receive() -> Any:
                message = await receive()
                if message["type"] == "lifespan.shutdown" and on_shutdown is not None:
                    # Reject further borrows before asyncio joins read workers. An
                    # in-use transaction keeps its connection until it returns it.
                    on_shutdown()
                return message
            await product(scope, lifecycle_receive, send)
            return
        path, method = scope["path"], scope["method"]
        if path.startswith("/api/"):
            api_path = path[4:]
            route = api_path.strip("/").split("/")
            admitted_work_write = work_writes and method == "POST" and (
                api_path == "/work" or api_path.startswith("/work/")
                or api_path == "/artifacts" or api_path.startswith("/artifacts/")
                or api_path == "/demonstrations" or api_path.startswith("/demonstrations/")
                or (len(route) == 5 and route[0] == "goals" and route[2] == "next"
                    and route[4] == "work" and bool(route[1]) and bool(route[3]))
                or (len(route) == 3 and route[0] == "capability-requests"
                    and route[2] == "work" and bool(route[1]))
            )
            if (
                not company_writes
                and not admitted_work_write
                and method not in {"GET", "HEAD"}
                and api_path != "/session"
                and not (
                    method == "POST"
                    and (
                        api_path == "/ask"
                        or (api_path.startswith("/ask/") and api_path.endswith("/cancel"))
                    )
                )
            ):
                body = json.dumps({"error": "read_only_preview"}).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
            if not company_writes and api_path == "/session" and method in {"GET", "POST"}:
                messages: list[dict[str, Any]] = []

                async def capture_session(message: dict[str, Any]) -> None:
                    messages.append(message)

                await product({**scope, "path": api_path}, receive, capture_session)
                if messages and 200 <= messages[0].get("status", 0) < 300:
                    body = json.loads(
                        b"".join(message.get("body", b"") for message in messages[1:])
                    )
                    operations = body.get("operations", {})
                    body["operations"] = {
                        key: value if key == "ask" or (work_writes and key == "work") else False
                        for key, value in operations.items()
                    } | {"company_write": False}
                    body["goal_owner_options"] = []
                    encoded = json.dumps(body, separators=(",", ":")).encode()
                    headers = [
                        (key, value)
                        for key, value in messages[0].get("headers", ())
                        if key.lower() != b"content-length"
                    ]
                    await send(
                        {
                            **messages[0],
                            "headers": [*headers, (b"content-length", str(len(encoded)).encode())],
                        }
                    )
                    await send({"type": "http.response.body", "body": encoded})
                else:
                    for message in messages:
                        await send(message)
                return
            if method == "GET" and api_path in bulk_paths:
                if not await admit_bulk(receive):
                    return
                try:
                    await product({**scope, "path": api_path}, receive, send)
                finally:
                    bulk_reads.release()
            else:
                await product({**scope, "path": api_path}, receive, send)
            return
        file = static_files.get(path)
        status = 200 if file and method in {"GET", "HEAD"} else 404
        body = file[0] if file and status == 200 else b"Not found"
        content_type = file[1] if file and status == 200 else "text/plain"
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", content_type.encode()),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})

    return host


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--principal", required=True)
    parser.add_argument("--company", required=True)
    parser.add_argument(
        "--actor-object-id", help="Existing canonical Person for this trusted operator session"
    )
    parser.add_argument("--static-root", type=Path, required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument(
        "--direct-local-access", action="store_true",
        help="Open the loopback preview directly using an automatic local browser session",
    )
    parser.add_argument("--port", type=int, default=5174)
    parser.add_argument(
        "--origin", type=https_origin,
        help="Public HTTPS origin behind a local reverse proxy; enables Secure cookies",
    )
    parser.add_argument("--authorize-ask", action="store_true")
    parser.add_argument("--authorize-work", action="store_true")
    parser.add_argument("--work-config", type=Path)
    parser.add_argument("--work-worker-seconds", type=int,
                        help="Explicitly poll eligible saved work for 1 to 3600 seconds")
    parser.add_argument(
        "--authorize-company",
        action="store_true",
        help="Enable existing native product writes in the explicitly selected owner scope",
    )
    parser.add_argument("--write-owner-object-id", action="append", default=[])
    parser.add_argument("--capability-provider-object-id")
    parser.add_argument(
        "--capability-role",
        action="append",
        default=[],
        choices=("request", "plan", "execute", "accept"),
    )
    parser.add_argument("--capability-resource-object-id", action="append", default=[])
    parser.add_argument("--capability-learning-principal")
    parser.add_argument("--resume-ask", action="store_true")
    parser.add_argument("--question-embeddings", action="store_true")
    parser.add_argument("--embedding-receipts", type=Path)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--reasoning-effort", default="xhigh")
    parser.add_argument("--timeout-seconds", type=float, default=240)
    args = parser.parse_args()
    if args.origin is not None and args.direct_local_access:
        parser.error("--origin requires explicit credential login; remove --direct-local-access")
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    if args.authorize_ask:
        if args.max_calls is None or args.max_calls <= 0 or args.receipts is None:
            parser.error("--authorize-ask requires a positive --max-calls and fresh --receipts")
    elif args.max_calls is not None or args.receipts is not None or args.resume_ask:
        parser.error("Ask allowance requires --authorize-ask")
    work_config = None
    work_config_digest = None
    if args.authorize_work:
        if not args.authorize_ask or not args.actor_object_id or args.work_config is None:
            parser.error(
                "--authorize-work requires authorized Ask, an existing actor and --work-config"
            )
        from scripts.company_work_preview import read_work_config

        work_config, work_config_digest = read_work_config(args.work_config)
        assert args.max_calls is not None
        if work_config.max_model_calls > args.max_calls:
            parser.error(
                "Work per-request model ceiling cannot exceed the existing global allowance"
            )
    elif args.work_config is not None or args.work_worker_seconds is not None:
        parser.error("Work configuration and polling require --authorize-work")
    if args.work_worker_seconds is not None and not 1 <= args.work_worker_seconds <= 3600:
        parser.error("Choose a finite --work-worker-seconds between 1 and 3600")
    if args.authorize_company:
        if not args.authorize_ask or not args.actor_object_id or not args.write_owner_object_id:
            parser.error(
                "--authorize-company requires authorized inference, a canonical actor "
                "and explicit --write-owner-object-id scope"
            )
    elif args.write_owner_object_id:
        parser.error("Company write scope requires --authorize-company")

    if args.capability_provider_object_id:
        if not args.authorize_ask or not args.actor_object_id:
            parser.error(
                "Capability operations require a canonical actor and bounded authorized inference"
            )
    elif (
        args.capability_role
        or args.capability_resource_object_id
        or args.capability_learning_principal
    ):
        parser.error("Capability permissions require --capability-provider-object-id")

    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        min_size=2,
        max_size=8,
        kwargs={
            "dbname": args.database,
            "application_name": "fyralis-company-preview",
            # Question journals/snapshots are operational writes. Company commands need
            # explicit owner admission; Question retains only Search/Answer capabilities.
            "options": (
                "-c statement_timeout=30000"
                if args.authorize_ask
                else "-c default_transaction_read_only=on -c statement_timeout=30000"
            ),
        },
    )
    pool.wait(timeout=10)

    def connect() -> Any:
        return pool.connection()

    with connect() as connection:
        assert_preview_schema(connection)
        if args.actor_object_id is not None:
            actor = connection.execute(
                "SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                (args.tenant, args.actor_object_id),
            ).fetchone()
            if actor is None or actor[0] != "person":
                parser.error("--actor-object-id must identify an existing Person in this tenant")
        owners = frozenset(
            ObjectId(row[0])
            for row in connection.execute(
                "SELECT DISTINCT record->>'owner_object_id' FROM semantic_runs.goal_versions "
                "WHERE tenant_id=%s",
                (args.tenant,),
            )
        )
        write_owners = frozenset(ObjectId(owner) for owner in args.write_owner_object_id)
        if not write_owners <= owners:
            parser.error("Company write owners must be existing Goal owners in this tenant")
    policy = GoalHostPolicy(
        principal=PrincipalContext(
            tenant_id=TenantId(args.tenant),
            principal_id=PrincipalId(args.principal),
            policy_version=1,
        ),
        company_name=args.company,
        actor_object_id=ObjectId(args.actor_object_id) if args.actor_object_id else None,
        capability_provider_object_id=ObjectId(args.capability_provider_object_id)
        if args.capability_provider_object_id
        else None,
        capability_roles=frozenset(args.capability_role),
        capability_resource_object_ids=frozenset(
            ObjectId(x) for x in args.capability_resource_object_id
        ),
        product_goal_owner_object_ids=owners,
        declaration_owner_object_ids=write_owners,
        clarification_owner_object_ids=write_owners,
        refresh_owner_object_ids=write_owners,
        outcome_observation_owner_object_ids=write_owners,
        next_inquiry_owner_object_ids=write_owners,
        graph_owner_object_ids=write_owners,
        authority_binding_owner_object_ids=write_owners,
        decision_owner_object_ids=write_owners,
        delegation_owner_object_ids=write_owners,
        scenario_owner_object_ids=write_owners,
        outcome_owner_object_ids=write_owners if args.authorize_company else owners,
        next_owner_object_ids=write_owners if args.authorize_company else owners,
    )
    signal_type_catalog()  # Qualify packaged runtime resources before accepting questions.
    model: Any = NoModel()
    if args.authorize_ask:
        assert args.receipts is not None and args.max_calls is not None
        config = CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort
            if args.capability_provider_object_id
            else "xhigh",
            timeout_seconds=args.timeout_seconds,
        )
        host_settings = {
            "database": args.database,
            "tenant": args.tenant,
            "principal": args.principal,
            "actor_object_id": args.actor_object_id,
            "model": config.model,
            "reasoning_effort": args.reasoning_effort,
            "transport": f"openai-responses; non-Product=codex-cli:{config.reasoning_effort}",
            "timeout_seconds": config.timeout_seconds,
            **({"browser_origin": origin} if args.origin is not None else {}),
            **({"work_config_sha256": work_config_digest} if args.authorize_work else {}),
            **(
                {
                    "capability_provider_object_id": args.capability_provider_object_id,
                    "capability_roles": sorted(args.capability_role),
                    "capability_resource_object_ids": sorted(args.capability_resource_object_id),
                    "capability_learning_principal": args.capability_learning_principal
                    or args.principal,
                }
                if args.capability_provider_object_id
                else {}
            ),
            **(
                {"company_write_owner_object_ids": sorted(map(str, write_owners))}
                if args.authorize_company
                else {}
            ),
        }
        if (
            args.resume_ask
            and json.loads((args.receipts / "host.json").read_text()) != host_settings
        ):
            parser.error("Ask restart must preserve database, principal and provider settings")
        calls = AskCalls(args.receipts, calls=args.max_calls, resume=args.resume_ask)
        if not args.resume_ask:
            calls.save("host.json", host_settings)
        model = AskResponsesProvider(
            config,
            invoke=calls.invoke_response,
            effort=args.reasoning_effort,
            runner=calls.invoke,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
        )
    question_embeddings = None
    if args.question_embeddings:
        if not args.authorize_ask or args.embedding_receipts is None:
            parser.error(
                "Question embeddings require authorized Ask and fresh --embedding-receipts"
            )
        from fyralis.providers.embedding_receipts import EmbeddingReceipts
        from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport

        question_embeddings = EmbeddingReceipts(
            OpenAIEmbeddingTransport(timeout_seconds=2), args.embedding_receipts,
            resume=args.resume_ask and args.embedding_receipts.exists(),
        )
    reviewed_work = None
    if work_config is not None:
        from fyralis.providers import CodexWorkModel
        from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
        from scripts.company_work_preview import ReviewedCompanyWork

        reviewed_work = ReviewedCompanyWork(
            connect, work_config, policy, CodexWorkModel(config, runner=calls.invoke),
            workflow_authoring_model=CodexWorkflowAuthoringModel(config, runner=calls.invoke)
            if work_config.workflow_authoring else None,
        )
    runtime = compose_runtime(
        connect,
        model,
        question_embedding_transport=question_embeddings,
        scientific_learning_model=model
        if args.authorize_ask and (args.authorize_company or args.capability_provider_object_id)
        else None,
        identity_model=model if args.capability_provider_object_id else None,
        normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE})
        if args.capability_provider_object_id
        else None,
        capability_operation_authorizer=policy.capability_operation_authorizer,
        capability_operation_learning_principal=policy.principal.model_copy(
            update={
                "principal_id": PrincipalId(args.capability_learning_principal or args.principal)
            }
        )
        if args.capability_provider_object_id
        else None,
        semantic_config=SemanticExecutionConfig(
            provider_id="openai-responses" if args.authorize_ask else "disabled",
            model_version=f"{args.model}:{args.reasoning_effort}",
        ),
        goal_gap_config=SemanticExecutionConfig(
            provider_id="codex-cli" if args.authorize_ask else "disabled",
            model_version=f"{args.model}:xhigh",
        ),
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_gap_authorizer=policy.gap_authorizer,
        goal_gap_worker_authorizer=policy.worker_authorizer,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_clarification_authorizer=policy.clarification_authorizer,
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
        person_goal_owner_object_ids=owners,
        person_goal_actor_object_id=policy.actor_object_id,
        company_work_installation=reviewed_work.installation if reviewed_work else None,
        demonstration_authorizer=reviewed_work.demonstration_authorizer if reviewed_work else None,
    )
    if reviewed_work is not None:
        reviewed_work.bind(runtime)
    if runtime.answering._question_index is not None:
        runtime.answering._question_index.warm(policy.principal.tenant_id)
    product = ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(args.token_file.read_text().strip()),
        policy=policy,
        origin=origin,
        secure_cookie=args.origin is not None,
        operation_availability={"ask": args.authorize_ask},
        direct_local_access=args.direct_local_access,
    )
    worker = None
    if args.work_worker_seconds is not None:
        from scripts.company_work_preview import FiniteWorkLoop

        assert reviewed_work is not None
        worker = FiniteWorkLoop(
            reviewed_work.installation, policy.principal, seconds=args.work_worker_seconds,
            join_timeout=args.timeout_seconds + 30,
        )
        worker.start()

    def shutdown() -> None:
        if worker is not None:
            worker.close()
        pool.close(timeout=0)

    try:
        uvicorn.run(
            preview_host(
                product,
                args.static_root,
                company_writes=bool(
                    args.authorize_company or args.capability_provider_object_id
                ),
                work_writes=args.authorize_work,
                on_shutdown=shutdown,
            ),
            host="127.0.0.1", port=args.port,
            timeout_graceful_shutdown=10,
            access_log=False, proxy_headers=False, server_header=False, log_level="warning",
        )
    finally:
        if worker is not None:
            worker.close()
        if question_embeddings is not None:
            question_embeddings.close()
        if args.authorize_ask:
            model.close()
            calls.close()
        pool.close()


if __name__ == "__main__":
    main()
