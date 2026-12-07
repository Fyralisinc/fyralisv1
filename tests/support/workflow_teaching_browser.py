"""Finite no-API app teaching qualification over the production coordinator.

Run with --receipts ABSOLUTE --port 5203 --lifetime-seconds 3600. Private
controls only read/snapshot, pause, or stop; all teaching and learning commands
use the ordinary authenticated application. No live model transport is installed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution.workflow_authoring import TrustedVerificationProfile
from fyralis.foundation import ObjectId, PrincipalId, TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import preview_host
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import (
    reconciliation_profiles,
    repository_profiles,
)
from tests.retrieval.conftest import register_object
from tests.support.modular_company_workflows import default_seed_abilities
from tests.support.workflow_teaching_scenarios import (
    PRIMARY_ORDERS,
    PRIMARY_RECEIPTS,
    SECONDARY_ORDERS,
    SECONDARY_RECEIPTS,
    FixtureProposer,
    FixtureQualifier,
    GenericWorkModel,
)

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 29, 19, tzinfo=UTC)

DEMO_GOALS = (
    ("supplier", "Overdue supplier order exceptions are reconciled and reviewed."),
    ("release", "F-77 is ready for release review with matching code and test evidence."),
    ("onboarding", "New employees have complete onboarding guidance and a confirmed owner."),
)


def install_demo_goals(runtime, principal, seed, *, read_only=False):
    """Declare synthetic goals through native custody; keep assessment/model rights absent."""
    owner = seed.actor.object_id

    def allowed(actor, goal):
        return (
            actor == principal
            and goal.tenant_id == principal.tenant_id
            and goal.owner_object_id == owner
        )

    runtime.goal_declarations._authorizer = lambda actor, selected: (
        GoalDeclarationGrant(actor_object_id=owner)
        if actor == principal and selected == owner
        else None
    )
    runtime.goal_gaps._reader_authorizer = allowed
    runtime.goal_graphs._reader_authorizer = allowed
    if read_only:
        return ()
    return tuple(
        runtime.goal_declarations.create(
            principal,
            CreateGoalRequest(
                command_id="workflow-demo:goal:" + key,
                owner_object_id=owner,
                desired_state=desired_state,
                grounded_object_ids=(seed.company.object_id,),
            ),
        )
        for key, desired_state in DEMO_GOALS
    )


def provenance(scenario="teaching"):
    paths = [
        path
        for folder in (
            "src/fyralis",
            "plugins/web/client/src",
            "plugins/web/client/dist",
            "migrations",
            "tests/fixtures/workflow_teaching",
        )
        for path in (ROOT / folder).rglob("*")
        if path.is_file()
        and path.suffix in {".py", ".ts", ".tsx", ".css", ".sql", ".json", ".js", ".html"}
    ]
    paths += [
        Path(__file__),
        ROOT / "tests/support/workflow_teaching_scenarios.py",
        ROOT / "tests/execution/test_modular_company_preparation.py",
        ROOT / "tests/execution/test_workflow_authoring_native.py",
        ROOT / "tests/support/modular_company_workflows.py",
        ROOT / "tests/support/modular_company_seed.py",
    ]
    if scenario == "company":
        paths += [
            ROOT / ("tests/support/production_style_" + name + ".py")
            for name in ("ask", "work", "goals", "decisions", "home")
        ]
    return {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(set(paths))
    }


class NoOutbound:
    def __init__(self):
        self.attempts = 0

    def install(self):
        connect, connect_ex, address = (
            socket.socket.connect,
            socket.socket.connect_ex,
            socket.getaddrinfo,
        )

        def check(target):
            if isinstance(target, tuple) and target[0] not in {"127.0.0.1", "::1", "localhost"}:
                self.attempts += 1
                raise PermissionError("External company/model network disabled for qualification")

        def guarded(sock, target):
            check(target)
            return connect(sock, target)

        def guarded_ex(sock, target):
            check(target)
            return connect_ex(sock, target)

        def addresses(host, *args, **kwargs):
            if host not in {None, "127.0.0.1", "::1", "localhost"}:
                self.attempts += 1
                raise PermissionError("External DNS disabled for qualification")
            return address(host, *args, **kwargs)

        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = (
            guarded,
            guarded_ex,
            addresses,
        )
        try:
            socket.create_connection(("qualification.invalid", 443), timeout=0.1)
        except PermissionError:
            self.negative_control = True
        else:
            raise RuntimeError("Outbound negative control failed")
        self.attempts = 0


class AuthoredAsk:
    def __init__(self):
        self.calls, self.requests = [], []

    def deliberate(self, request):
        text = request.question_user_message or ""
        self.calls.append(text)
        allowed = tuple(str(tool) for tool in request.allowed_tools)
        self.requests.append({"question": text, "allowed_tools": allowed})
        if "answer" not in allowed and "search_memory" in allowed:
            return SemanticTurnResponse(calls=(SearchCall(questions=(text[:1000],)),))
        lower = text.casefold()
        values = {}
        if any(word in lower for word in ("again", "reuse", "new case", "fresh case")):
            values = {
                "orders_file": "qualification-orders.csv",
                "receipts_file": "qualification-receipts.csv",
                "output": "reused-supplier-audit.csv",
                "as_of": NOW.isoformat(),
            }
            output = re.search(r"\boutput:\s*([A-Za-z0-9_-]+\.csv)\b", text)
            if output:
                values["output"] = output.group(1)
        outcome = "Prepare the requested local company work."
        if "onboarding" in lower:
            outcome = "Prepare a source-preserving onboarding handoff."
        elif "release" in lower:
            outcome = default_seed_abilities()[2].definition.outcome
        elif any(word in lower for word in ("supplier", "purchase", "reconcil", "accepted")):
            outcome = "Reconcile supplier accepted quantities and due-date exceptions."
        requested = lower.startswith(
            ("run ", "prepare ", "reconcile ", "check ", "compare ", "please ", "can you ")
        ) and any(
            word in lower
            for word in ("supplier", "purchase", "accepted", "reconcil", "onboarding", "release")
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=(
                                "I will review an applicable saved method or propose a short "
                                "approach for your review. Local qualification uses authored "
                                "responses and real tools; company APIs are disconnected."
                            ),
                            factual=False,
                        ),
                    ),
                    coverage_statement="Authored no-API app qualification; no fresh inference.",
                    message_interpretation=MessageInterpretation(
                        work_outcome=outcome,
                        work_passage=text,
                        work_kind="execute",
                        work_values=values,
                    )
                    if requested
                    else None,
                ),
            )
        )


def save_seed(path, seed):
    path.write_text(
        json.dumps(
            {
                "company": seed.company.model_dump(mode="json"),
                "actor": seed.actor.model_dump(mode="json"),
                "records": [r.model_dump(mode="json") for r in seed.records],
                "bindings": [b.model_dump(mode="json") for b in seed.bindings],
                "demonstrations": list(seed.demonstrations),
                "sources": list(seed.sources),
            },
            indent=2,
        )
    )


def load_seed(path):
    from fyralis.app import CapabilityExecutionBinding
    from fyralis.foundation import EvidenceId
    from fyralis.objects import Object
    from fyralis.semantic_loop import CapabilityRecord
    from tests.support.modular_company_seed import SeededCompany

    data = json.loads(path.read_text())

    def decode(model, value):
        return model.model_validate_json(canonical(value))

    return SeededCompany(
        decode(Object, data["company"]),
        decode(Object, data["actor"]),
        tuple(decode(CapabilityRecord, r) for r in data["records"]),
        tuple(decode(CapabilityExecutionBinding, b) for b in data["bindings"]),
        tuple(EvidenceId(v) for v in data["demonstrations"]),
        tuple(EvidenceId(v) for v in data["sources"]),
        None,
    )


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class Pilot:
    def __init__(
        self,
        connect,
        directory,
        origin,
        secret,
        *,
        reopen=None,
        read_only=False,
        scenario="teaching",
    ):
        self.connect, self.directory, self.secret = connect, directory, secret
        self.origin, self.read_only = origin, read_only
        self.scenario = scenario
        self.production_context = {}
        self.stop, self.paused = threading.Event(), threading.Event()
        self.errors = []
        self.lock = threading.RLock()
        self.server = None
        self.servers = []
        self.ask, self.proposer = AuthoredAsk(), FixtureProposer()
        if scenario == "company":
            from tests.support.production_style_ask import ProductionStyleAsk

            self.ask = ProductionStyleAsk(self.ask)
        self.data_directory = reopen or directory
        seeded = load_seed(reopen / "seed.json") if reopen else None
        runtime, host, p, base, seed, upload = installed_company(
            connect,
            self.data_directory / "data",
            TenantId("workflow-teaching-app"),
            NOW,
            ask_model=self.ask,
            abilities=(default_seed_abilities()[2],),
            reopen=seeded,
        )
        self.runtime, self.host, self.p, self.seed = runtime, host, p, seed
        self.recipient = p.model_copy(update={"principal_id": PrincipalId("workflow-recipient")})
        self.denied = p.model_copy(
            update={
                "principal_id": PrincipalId("workflow-denied"),
                "compartments": frozenset({"separate-qualification-scope"}),
            }
        )
        recipient_actor = register_object(
            runtime.objects,
            p.tenant_id,
            "Second employee",
            "workflow-preview-recipient",
            kind=ObjectKind.PERSON,
        )
        denied_actor = register_object(
            runtime.objects,
            p.tenant_id,
            "Separate-scope employee",
            "workflow-preview-denied",
            kind=ObjectKind.PERSON,
        )
        self.operators = {
            "teacher": (p, seed.actor.object_id),
            "recipient": (self.recipient, recipient_actor.object_id),
            "denied": (self.denied, denied_actor.object_id),
        }
        actors = {
            str(principal.principal_id): actor for principal, actor in self.operators.values()
        }
        runtime.demonstrations.authorize = lambda principal, provider: (
            GoalDeclarationGrant(actor_object_id=seed.actor.object_id)
            if principal == p and provider == seed.company.object_id
            else None
        )
        host.execution.capability_reader = lambda principal: p
        host.execution.disclose_capability = (
            runtime.capability_inquiries.authorize_capability_disclosure
        )
        if not reopen:
            host.grant_local_tools(p, (self.recipient,), valid_until=NOW + timedelta(days=1))
        original_authority = host.preparation.host_authority
        host.host_authority = host.preparation.host_authority = lambda principal, command: (
            original_authority(principal, command) if principal in (p, self.recipient) else None
        )
        self.work_model = GenericWorkModel(base)
        host.model = host.work.runner.model = self.work_model
        host.context = lambda principal: {
            "actor_object_id": str(actors[str(principal.principal_id)]),
            "provider_object_id": str(seed.company.object_id),
            "workspace_ids": ["company-files"] if principal in (p, self.recipient) else [],
        }
        if not reopen:
            from fyralis.connectors.operations.local_formats import (
                DOCX,
                DocumentData,
                DocumentSection,
                render_document,
            )

            upload("purchase-orders.csv", PRIMARY_ORDERS, "text/csv", revision=1)
            upload("goods-receipts.csv", PRIMARY_RECEIPTS, "text/csv", revision=1)
            upload("qualification-orders.csv", SECONDARY_ORDERS, "text/csv")
            upload("qualification-receipts.csv", SECONDARY_RECEIPTS, "text/csv")
            upload(
                "onboarding-source.docx",
                render_document(
                    DocumentData(
                        title="Alpen controlled onboarding source",
                        sections=(
                            DocumentSection(
                                heading="Required guidance",
                                paragraphs=(
                                    "1. Confirm workspace access before handling company records.",
                                    "2. Read the release process and its stated exceptions.",
                                    "3. Identify the reviewer before requesting a release handoff.",
                                    "4. Keep original source references with every handoff.",
                                    "5. Preserve explicit unknowns instead of inventing answers.",
                                    "6. Verify the current issue and exact code revision together.",
                                    "7. Match test evidence to that same code revision.",
                                    "8. Obtain an explicit owner for incomplete onboarding items.",
                                    "9. Distinguish a request from an accepted commitment.",
                                    "10. Record human approval before external communication.",
                                    "11. Keep local artifacts inside the authorized workspace.",
                                    "12. Stop when a source changes or access is withdrawn.",
                                    "13. Review Word, PDF and Markdown output before delivery.",
                                    "Owner: unknown.",
                                ),
                            ),
                        ),
                    ),
                    DOCX,
                ),
                DOCX,
                revision=1,
            )
            save_seed(directory / "seed.json", seed)
        else:
            save_seed(directory / "seed.json", seed)
        self.qualifier = FixtureQualifier(host, self.proposer, p, directory / "qualification")
        profiles = (
            *reconciliation_profiles(),
            *repository_profiles(),
            TrustedVerificationProfile(
                profile_id="document-handoff-v1",
                tool={"tool_id": "document.verify_handoff", "version": 1},
                pointer="/valid",
                semantics=(
                    "Full original content, requested saved formats, source linea"
                    "ge/currentness and a native confirmed owner all pass."
                ),
            ),
        )
        host.workflow_authoring_policy = WorkflowAuthoringPolicy(
            policy_id="authored-no-api-teaching-v1",
            version=1,
            provider_object_id=str(seed.company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(seed.actor.object_id),
                    rights=("author", "use", "promote"),
                ),
                WorkflowOperator(
                    principal_id=str(self.recipient.principal_id),
                    actor_object_id=str(recipient_actor.object_id),
                    rights=("use",),
                ),
                WorkflowOperator(
                    principal_id=str(self.denied.principal_id),
                    actor_object_id=str(denied_actor.object_id),
                    rights=("use",),
                ),
            ),
            tools=tuple(b.ref for b in host.bindings if not b.ref.tool_id.startswith("fixture.")),
            resource_ids=frozenset({"company-files"}),
            profiles=profiles,
            max_model_calls=6,
            max_repairs=2,
            expires_at=NOW + timedelta(hours=2),
        )
        host.workflow_authoring_model = self.proposer
        host.workflow_qualify = self.qualifier
        self.runtime = host.bind(runtime)
        self.qualifier.service = self.runtime.workflow_authoring
        self.demo_goals = (
            install_demo_goals(self.runtime, p, seed, read_only=read_only)
            if scenario == "teaching"
            else ()
        )
        (directory / "demo-goals.json").write_text(
            json.dumps([receipt.model_dump(mode="json") for receipt in self.demo_goals], indent=2)
        )
        self.configure_operator_apps()
        principals = {
            (principal.tenant_id, principal.principal_id): principal
            for principal, _actor in self.operators.values()
        }
        self.worker = host.worker(principal=lambda tenant, actor: principals.get((tenant, actor)))
        self.frozen = provenance(self.scenario)
        self.guard = NoOutbound()
        self.guard.install()
        self.thread = threading.Thread(
            target=self.run, name="finite-workflow-teaching-qualification", daemon=True
        )

    def configure_operator_apps(self):
        base_port = int(self.origin.rsplit(":", 1)[1])
        self.operator_apps, self.operator_origins = {}, {}
        for index, (key, (principal, actor)) in enumerate(self.operators.items()):
            operator_origin = f"http://127.0.0.1:{base_port + index}"
            self.operator_origins[key] = operator_origin
            owners = (
                frozenset(ObjectId(value) for value in self.production_context.get("owner_ids", ()))
                if key == "teacher" and self.scenario == "company"
                else frozenset({actor})
            )
            richer = self.scenario == "company" and key == "teacher"
            policy = GoalHostPolicy(
                principal=principal,
                actor_object_id=actor,
                company_name="Alpen · Demo"
                if richer
                else "Alpen · "
                + {
                    "teacher": "workflow teacher",
                    "recipient": "use-only employee",
                    "denied": "separate access scope",
                }[key],
                capability_provider_object_id=self.seed.company.object_id,
                capability_roles=frozenset({"request", "plan", "execute", "accept"}),
                capability_resource_object_ids=frozenset({actor}),
                declaration_owner_object_ids=(owners if key == "teacher" else frozenset()),
                refresh_owner_object_ids=owners,
                next_owner_object_ids=owners,
                graph_owner_object_ids=owners if richer else frozenset(),
                decision_owner_object_ids=owners if richer else frozenset(),
                authority_binding_owner_object_ids=owners if richer else frozenset(),
                product_goal_owner_object_ids=owners,
            )
            self.operator_apps[key] = preview_host(
                ProductGoalBrowserHttpApp(
                    self.runtime,
                    bearer_secret=SecretStr(self.secret + "-" + key),
                    policy=policy,
                    origin=operator_origin,
                    secure_cookie=False,
                    direct_local_access=True,
                ),
                ROOT / "plugins/web/client/dist",
                company_writes=True,
            )
        self.app = self.operator_apps["teacher"]

    def install_company_scene(self):
        """Explicit authored setup, before serving; every effect uses native services."""
        from tests.support.production_style_decisions import install_production_style_decisions
        from tests.support.production_style_goals import (
            SPECS,
            finalize_production_style_goals,
            install_production_style_goals,
        )
        from tests.support.production_style_home import install_production_style_home
        from tests.support.production_style_work import (
            launch_production_goal_work,
            prepare_production_style_work,
            upload_production_briefs,
        )

        data = self.data_directory
        work = prepare_production_style_work(self, data, read_only=self.read_only)
        files = upload_production_briefs(
            self,
            {
                "source_texts": {
                    key: "\n\n".join(
                        (
                            spec["desired_state"],
                            spec["position"],
                            *(summary for _, _, summary in spec["conditions"]),
                            "Next move: " + spec["next"],
                            "Intended effect: " + spec["effect"],
                        )
                    )
                    for key, spec in SPECS.items()
                }
            },
            data,
            read_only=self.read_only,
        )
        context = install_production_style_goals(
            self.runtime,
            self.host,
            self.p,
            self.seed,
            data,
            read_only=self.read_only,
        )
        decisions = install_production_style_decisions(
            self.runtime,
            self.p,
            self.seed,
            context,
            data,
            read_only=self.read_only,
        )
        goal_work = launch_production_goal_work(self, context, data, read_only=self.read_only)
        context = finalize_production_style_goals(
            self.runtime,
            self.host,
            self.p,
            self.seed,
            context,
            data,
            read_only=self.read_only,
        )
        home = install_production_style_home(
            self.runtime,
            self.p,
            self.seed,
            context,
            data,
            read_only=self.read_only,
        )
        self.production_context = context
        self.ask.company_context = context
        self.production_scene = {
            "goal_ids": context["goal_ids"],
            "work": work,
            "goal_work": goal_work,
            "decisions": decisions,
            "home": home,
            "files": files,
        }
        self.configure_operator_apps()
        self.frozen = provenance(self.scenario)
        (self.directory / "production-scene.json").write_text(
            json.dumps(self.production_scene, indent=2, default=str)
        )

    def run(self):
        while not self.stop.wait(0.3):
            if self.paused.is_set():
                continue
            try:
                with self.lock:
                    if self.frozen != provenance(self.scenario):
                        self.paused.set()
                        self.errors.append(
                            "Source changed; restart the matched candidate before qualification."
                        )
                        continue
                    if len(self.proposer.calls) >= 48 or len(self.work_model.calls) >= 384:
                        self.paused.set()
                        self.errors.append("Finite authored decision allowance reached.")
                        continue
                    self.worker.run_once(limit=2)
            except Exception as error:
                self.errors.append(type(error).__name__ + ": " + str(error))
                self.paused.set()

    def status(self):
        with self.connect() as conn:
            works = [
                json.loads(row[0])
                for row in conn.execute(
                    "SELECT frame_json FROM tool_execution.work ORDER BY created_at"
                )
            ]
            authors = [
                row[0] if isinstance(row[0], dict) else json.loads(row[0])
                for row in conn.execute(
                    "SELECT event_json FROM tool_execution.workflow_authoring_eve"
                    "nts ORDER BY created_at"
                )
            ]
        return {
            "works": works,
            "authoring_events": authors,
            "worker_paused": self.paused.is_set(),
            "errors": self.errors,
            "authored_ask_calls": len(self.ask.calls),
            "authored_authoring_calls": len(self.proposer.calls),
            "authored_selection_calls": len(self.proposer.selection_calls),
            "authored_work_calls": len(self.work_model.calls),
            "physical_model_calls": 0,
            "external_attempts": self.guard.attempts,
            "outbound_negative_control_blocked": self.guard.negative_control,
            "source_matches_loaded_candidate": self.frozen == provenance(self.scenario),
            "clock": NOW.isoformat(),
            "read_only": self.read_only,
            "scenario": self.scenario,
        }

    def snapshot(self):
        data = self.status()
        (self.directory / "status.json").write_text(json.dumps(data, indent=2))
        with self.connect() as conn:
            tables = (
                "tool_execution.work",
                "tool_execution.work_events",
                "tool_execution.work_commands",
                "tool_execution.actions",
                "tool_execution.action_events",
                "tool_execution.work_admissions",
                "tool_execution.capability_bindings",
                "tool_execution.workflow_authoring_events",
                "evidence.items",
                "semantic_runs.capability_versions",
                "semantic_runs.product_ask_requests",
            )
            if self.scenario == "company":
                tables += tuple(
                    "semantic_runs." + name
                    for name in (
                        "goal_versions",
                        "goal_gap_assessments",
                        "goal_gap_refreshes",
                        "goal_gap_changes",
                        "goal_next_runs",
                        "goal_relation_versions",
                        "goal_route_versions",
                        "authority_binding_versions",
                        "decision_versions",
                        "decision_commands",
                        "person_goal_views",
                        "runs",
                    )
                )
            for table in tables:
                schema, name = table.split(".")
                rows = conn.execute(
                    sql.SQL("SELECT row_to_json(t) FROM {}.{} t").format(
                        sql.Identifier(schema), sql.Identifier(name)
                    )
                ).fetchall()
                (self.directory / (table + ".json")).write_text(
                    json.dumps([row[0] for row in rows], indent=2, default=str)
                )
        (self.directory / "authored-proposals.json").write_text(
            json.dumps(self.proposer.calls, indent=2)
        )
        (self.directory / "authored-ask-requests.json").write_text(
            json.dumps(self.ask.requests, indent=2)
        )
        return data

    def request_stop(self):
        for server in self.servers:
            server.should_exit = True

    async def __call__(self, scope, receive, send):
        await self.serve_operator("teacher", scope, receive, send)

    async def serve_operator(self, operator, scope, receive, send):
        if operator == "teacher" and scope.get("path") == "/__qualification":
            headers = {
                key.decode().lower(): value.decode() for key, value in scope.get("headers", ())
            }
            if not secrets.compare_digest(headers.get("x-qualification-key", ""), self.secret):
                status, data = 403, {"error": "qualification_control_denied"}
            else:
                message = await receive()
                action = json.loads(message.get("body") or b"{}").get("action", "status")
                with self.lock:
                    if action == "snapshot":
                        data = self.snapshot()
                    elif action == "pause":
                        self.paused.set()
                        data = self.status()
                    elif action == "stop":
                        self.request_stop()
                        data = self.status()
                    elif action == "status":
                        data = self.status()
                    else:
                        status, data = 422, {"error": "unsupported_qualification_control"}
                if action in {"snapshot", "pause", "stop", "status"}:
                    status = 200
            raw = json.dumps(data).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"cache-control", b"no-store"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": raw})
            return
        if (
            scope.get("method") not in {"GET", "HEAD"}
            and scope.get("path") != "/api/session"
            and (self.read_only or self.frozen != provenance(self.scenario))
        ):
            await send(
                {
                    "type": "http.response.start",
                    "status": 409,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": b'{"error":"qualification_read_only_or_candidate_changed"}',
                }
            )
            return
        await self.operator_apps[operator](scope, receive, send)


def serve(args):
    directory = args.receipts.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    original = args.continue_from or args.readback_from
    read_only = args.readback_from is not None
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    owned = original is None
    scenario = args.scenario or "teaching"
    if owned:
        database = "fyralis_teaching_app_" + uuid4().hex[:12]
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            oid = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()[0]
        dsn = make_conninfo(admin_dsn, dbname=database)
    else:
        original = original.resolve()
        desc = json.loads((original / "host.json").read_text())
        saved_scenario = desc.get("scenario", "teaching")
        if args.scenario is not None and args.scenario != saved_scenario:
            raise ValueError(
                "Continue the exact saved scenario; use a new seed for another scenario"
            )
        scenario = saved_scenario
        database, oid, dsn = desc["database"], desc["oid"], desc["dsn"]
        with psycopg.connect(dsn) as conn:
            assert conn.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone() == (oid,)
    secret = secrets.token_urlsafe(36)
    pilot = None
    try:
        if owned:
            with psycopg.connect(dsn) as conn:
                apply_migrations(conn)
            (directory / "data").mkdir()
        (directory / "token").write_text(secret)
        os.chmod(directory / "token", 0o600)
        origin = f"http://127.0.0.1:{args.port}"
        pilot = Pilot(
            lambda: psycopg.connect(dsn),
            directory,
            origin,
            secret,
            reopen=original,
            read_only=read_only,
            scenario=scenario,
        )
        (directory / "loaded-provenance.json").write_text(json.dumps(pilot.frozen, indent=2))
        if scenario == "company":
            print(json.dumps({"preparing": "native synthetic company workspace"}), flush=True)
            pilot.install_company_scene()
        (directory / "host.json").write_text(
            json.dumps(
                {
                    "database": database,
                    "oid": oid,
                    "dsn": dsn,
                    "origin": origin,
                    "scenario": scenario,
                    "operator_origins": pilot.operator_origins,
                    "operators": {
                        key: {
                            "principal_id": str(principal.principal_id),
                            "actor_object_id": str(actor),
                            "rights": ["author", "use", "promote"] if key == "teacher" else ["use"],
                            "native_tool_grant": key != "denied",
                            "same_disclosure_scope": key != "denied",
                        }
                        for key, (principal, actor) in pilot.operators.items()
                    },
                    "pid": os.getpid(),
                    "owns_database": owned,
                    "source_host": str(original) if original else None,
                    "meaning": (
                        "Authored app workflow teaching; actual native local tools; A"
                        "PIs/models disabled."
                    ),
                    "instructions": [
                        "Ask: Reconcile supplier exceptions.",
                        (
                            "Correct: For future cases count accepted_quantity and flag o"
                            "nly past-due outstanding lines; keep unknown due dates visib"
                            "le."
                        ),
                        "Review then Run this plan; after completion Use this method next time.",
                        "Ask: Check the newly accepted purchase lines again.",
                        (
                            "Ask: Prepare an onboarding handoff. Attach onboarding-source"
                            ".docx as an example and answer Owner: Ana."
                        ),
                        "Ask: Run Prepare release evidence.",
                    ],
                },
                indent=2,
            )
        )
        (directory / "loaded-provenance.json").write_text(json.dumps(pilot.frozen, indent=2))
        extra_threads = []
        for index, operator in enumerate(pilot.operators):

            async def app(scope, receive, send, operator=operator):
                await pilot.serve_operator(operator, scope, receive, send)

            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=args.port + index,
                    log_level="warning",
                    access_log=False,
                    lifespan="off",
                )
            )
            pilot.servers.append(server)
            if index:
                extra_threads.append(
                    threading.Thread(
                        target=server.run, daemon=True, name="workflow-preview-" + operator
                    )
                )
        server = pilot.server = pilot.servers[0]
        timer = threading.Timer(args.lifetime_seconds, pilot.request_stop)
        timer.daemon = True
        timer.start()
        if not read_only:
            pilot.thread.start()
        for thread in extra_threads:
            thread.start()
        print(
            json.dumps(
                {"ready": origin, "receipts": str(directory), "database": database, "oid": oid}
            ),
            flush=True,
        )
        try:
            server.run()
        finally:
            timer.cancel()
            pilot.request_stop()
            for thread in extra_threads:
                thread.join(timeout=15)
                if thread.is_alive():
                    raise RuntimeError("Preserve owned database: operator app still running")
    finally:
        retired = []
        if pilot:
            pilot.stop.set()
            if pilot.thread.is_alive():
                pilot.thread.join(timeout=30)
            if pilot.thread.is_alive():
                raise RuntimeError("Preserve owned database: worker still running")
            pilot.snapshot()
            if owned:
                from fyralis.connectors import RepositoryState, retire_repository_checkout
                from fyralis.tools import ToolInvocation, ToolRef

                root = directory / "data/checkouts"
                for path in root.glob("*"):
                    if path.is_dir():
                        result = pilot.host.dispatcher.invoke(
                            pilot.p,
                            ToolInvocation(
                                command_id="cleanup-status:" + path.name,
                                tool=ToolRef(tool_id="repository.status", version=1),
                                arguments_json=canonical(
                                    {"resource_id": "company-files", "checkout_id": path.name}
                                ),
                            ),
                        )
                        assert result.status == "completed"
                        state = RepositoryState.model_validate_json(result.data_json)
                        retire_repository_checkout(root, state, pilot.p)
                        assert not path.exists()
                        retired.append(path.name)
        if owned:
            with psycopg.connect(admin_dsn, autocommit=True) as admin:
                assert admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                ).fetchone() == (oid,)
                clients = admin.execute(
                    "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchall()
                assert not clients, clients
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
                assert (
                    admin.execute(
                        "SELECT oid FROM pg_database WHERE datname=%s", (database,)
                    ).fetchone()
                    is None
                )
            (directory / "retirement.json").write_text(
                json.dumps(
                    {
                        "database": database,
                        "oid": oid,
                        "clients": clients,
                        "retired_checkouts": retired,
                        "absent": True,
                        "free_space_bytes": shutil.disk_usage(directory).free,
                    },
                    indent=2,
                )
            )
        (directory / "token").unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", required=True, type=Path)
    parser.add_argument("--port", type=int, default=5203)
    parser.add_argument("--lifetime-seconds", type=int, default=3600)
    parser.add_argument("--scenario", choices=("teaching", "company"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--continue-from", type=Path)
    mode.add_argument("--readback-from", type=Path)
    serve(parser.parse_args())
