"""Local browser workspace for the saved Alpen STR-4366 incident."""

import argparse
import hashlib
import json
import re
import secrets
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.execution import WorkDecision
from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductBrowserSessionApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import preview_host
from tests.support.alpen_alerting import GOAL, AlertWorld, NativeController, install

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "artifacts/alpen-alerting-native-20261116"
STEER = "Keep the existing alert thresholds and routing"


class BrowserWorld(AlertWorld):
    def verify(self, ctx, args):
        measured = super().verify(ctx, args)
        if len(self.effects()) == 1:
            measured = measured.model_copy(
                update={
                    "alert_delivered": False,
                    "goal_met": False,
                    "feedback": "The simulated destination missed the first post-change alert.",
                }
            )
            self.save({**self.config(), "measurement": measured.model_dump(mode="json")})
        return measured


class BrowserController(NativeController):
    def deliberate(self, request):
        if request.allow_goal_gap or request.goal_next_context or request.goal_outcome_context:
            return super().deliberate(request)
        message = (request.question_user_message or "").strip()
        action = (
            MessageInterpretation(
                work_outcome=GOAL, work_passage=message, work_kind="execute", complete_goal=True
            )
            if message.casefold().rstrip(".") in {"finish this goal", "complete this goal"}
            else None
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="I'll work on the selected Goal in the isolated Alpen replay."
                            if action
                            else "Open the STR-4366 Goal and say “Finish this goal.”",
                            factual=False,
                        ),
                    ),
                    coverage_statement="Saved incident evidence and scripted simulation choices.",
                    message_interpretation=action,
                ),
            ),
        )

    def next(self, context):
        frame = context.frame
        if frame.plan_needs_revision and frame.plan_history:
            latest = frame.messages[-1].removeprefix("Requester steer: ").strip().rstrip(".")
            if latest.casefold() != STEER.casefold():
                raise ValueError(f"This simulation accepts the direction “{STEER}.”")
            prior = frame.plan_history[-1]
            return WorkDecision(
                kind="plan",
                plan=prior.model_copy(
                    update={
                        "version": prior.version + 1,
                        "reason": f"{STEER}. The independent check keeps the same conditions.",
                    }
                ),
            )
        decision = super().next(context)
        if decision.plan is not None:
            labels = {
                "inspect": "Inspect the source used for this replay",
                "patch": "Apply the exact approved local change",
                "verify": "Check alert delivery and healthy traffic independently",
            }
            decision = decision.model_copy(
                update={
                    "plan": decision.plan.model_copy(
                        update={
                            "steps": tuple(
                                step.model_copy(
                                    update={"action": labels.get(step.key, step.action)}
                                )
                                for step in decision.plan.steps
                            )
                        }
                    )
                }
            )
        return decision


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, default=str) + "\n")
    temporary.replace(path)


def read_reopen(connect, name, ready, *, initial_pursuit=None):
    # This launcher owns a single isolated replay and never copies or re-seeds it.
    with connect() as connection:
        connection.read_only = True
        owners = dict(
            connection.execute(
                "SELECT canonical_name, object_id FROM objects.objects WHERE tenant_id=%s",
                (name,),
            ).fetchall()
        )
        (policy_id,) = connection.execute(
            "SELECT current_head_evidence_id FROM evidence.source_items "
            "WHERE tenant_id=%s AND source_instance_id='alpen-local-policy' "
            "AND source_item_key='scope'",
            (name,),
        ).fetchone()
        (baseline_id,) = connection.execute(
            "SELECT evidence_id FROM evidence.items "
            "WHERE tenant_id=%s AND source_instance_id='alpen-local-observations' "
            "ORDER BY evidence_sequence LIMIT 1",
            (name,),
        ).fetchone()
        (pursuit_id,) = connection.execute(
            "SELECT pursuit_id FROM tool_execution.goal_pursuits "
            "WHERE tenant_id=%s AND goal_id=%s AND goal_version=%s "
            "AND record->>'status'=%s AND record->>'phase'=%s "
            "AND (%s::text IS NULL OR pursuit_id=%s)",
            (
                name,
                ready["goal_id"],
                ready["goal_version"],
                "active" if initial_pursuit else "waiting",
                "assess" if initial_pursuit else "execute",
                initial_pursuit,
                initial_pursuit,
            ),
        ).fetchone()
    seed = SimpleNamespace(
        company=SimpleNamespace(object_id=ObjectId(owners["Alpen local replay"])),
        actor=SimpleNamespace(object_id=ObjectId(owners["Local operator"])),
        sources=(EvidenceId(ready["incident_evidence_id"]), EvidenceId(policy_id)),
    )
    return {
        "goal_id": ready["goal_id"],
        "pursuit_id": pursuit_id,
        "seed": seed,
        "bob": SimpleNamespace(object_id=ObjectId(owners["Synthetic release approver"])),
    }, (*seed.sources, EvidenceId(baseline_id))


def serve(
    args,
    *,
    install_case=install,
    model_label="scripted",
    on_progress=None,
    initial_pursuit=None,
    restore_current=None,
):
    receipts = args.receipts.resolve()
    receipts.mkdir(parents=True, exist_ok=True)
    owner_file = receipts / "owned.json"
    admin = "postgresql:///postgres"
    ready_file = receipts / "ready.json"
    restoring = bool(args.reopen or initial_pursuit or restore_current)
    if restoring:
        owner = json.loads(owner_file.read_text())
        name, oid = owner["name"], owner["oid"]
        if (
            args.retire_on_stop
            or not owner["created_empty"]
            or not re.fullmatch(r"fyralis_alpen_browser_[0-9a-f]{10}", name)
        ):
            raise ValueError("Reopen requires an owned replay database that will be retained")
        with psycopg.connect(admin, autocommit=True) as connection:
            if connection.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() != (oid,):
                raise ValueError("Owned replay database identity has changed")
    else:
        if owner_file.exists():
            raise ValueError("Use an empty receipt directory for this fresh workspace")
        name = "fyralis_alpen_browser_" + secrets.token_hex(5)
        with psycopg.connect(admin, autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            oid = connection.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone()[0]
        write(owner_file, {"name": name, "oid": oid, "created_empty": True})

    def connect():
        return psycopg.connect(make_conninfo(admin, dbname=name), connect_timeout=5)

    stopped = threading.Event()
    worker_thread = None
    sockets = []
    try:
        reopen = None
        if restore_current is not None:
            reopen = restore_current(connect, name, json.loads(ready_file.read_text()))
        elif restoring:
            reopen, baseline = read_reopen(
                connect, name, json.loads(ready_file.read_text()), initial_pursuit=initial_pursuit
            )
        else:
            with connect() as connection:
                apply_migrations(connection)
        tenant = TenantId(name)
        environment = install_case(
            connect,
            receipts / "case",
            tenant,
            ASSETS,
            reopen=reopen,
            admit=False,
            controller_factory=BrowserController,
            world_factory=BrowserWorld,
        )
        runtime, host, requester, goal, service, state, world, reviewer, seed = environment
        if restore_current is not None:
            assert state and state.predecessor_id == reopen["pursuit_id"]
            assert state.status == "active" and state.required_source_ids
        elif initial_pursuit:
            assert state.pursuit_id == initial_pursuit
            assert state.status == "active" and state.phase == "assess" and state.work_id is None
            assert state.allowance.model_calls == state.allowance.tool_calls == 0
            assert not state.allowance.unsettled and not world.effects()
        elif reopen:
            decision = runtime.decision_service.get(requester, args.reopen)
            assert decision.status == "open" and decision.related_goal_ids == (goal.goal_id,)
            waiting_ids = {
                item.item_id
                for item in runtime.decision_service.waiting_on_you(
                    requester, actor_object_id=reviewer.object_id
                ).items
            }
            assert args.reopen in waiting_ids
            assert state.status == "waiting" and state.phase == "execute"
            if args.check_only:
                print(
                    json.dumps({"assignment": state.pursuit_id, "open_version": decision.version})
                )
                return
        else:
            assert state is None
            baseline = (*seed.sources, world.publish(host.clock).evidence_id)
            assert world.measure() == (1, 1) and not world.effects()
            assert service.pursuits.find(requester, goal.goal_id, goal.version_id) is None
        worker = host.worker(
            principal=lambda t, p: requester if (t, p) == (tenant, requester.principal_id) else None
        )

        def drive():
            delivered = {state.pursuit_id} if args.reopen or restore_current else set()
            observed = set()
            try:
                while not stopped.wait(0.25):
                    current = service.pursuits.find(requester, goal.goal_id, goal.version_id)
                    if on_progress is not None and current is not None:
                        on_progress(environment, current)
                    if current is None or current.status not in {"active", "waiting"}:
                        continue
                    if current.pursuit_id not in delivered:
                        service.supply_pursuit_sources(
                            requester,
                            current.pursuit_id,
                            command_id="browser-baseline",
                            evidence_ids=baseline,
                        )
                        delivered.add(current.pursuit_id)
                    if (
                        current.phase == "observe"
                        and current.work_id
                        and current.work_id not in observed
                    ):
                        evidence = world.publish(host.clock)
                        service.supply_pursuit_sources(
                            requester,
                            current.pursuit_id,
                            command_id="browser-observation:" + current.work_id,
                            evidence_ids=(evidence.evidence_id,),
                        )
                        observed.add(current.work_id)
                    worker.run_once(limit=1)
            except Exception as error:
                write(
                    receipts / "worker-error.json",
                    {"type": type(error).__name__, "message": str(error)},
                )
                stopped.set()

        owners = frozenset({seed.company.object_id})
        origins = {
            False: f"http://127.0.0.1:{args.port}",
            True: f"http://127.0.0.1:{args.approval_port}",
        }

        class Scope(ProductGoalBrowserHttpApp):
            def __init__(self, is_reviewer):
                self.is_reviewer = is_reviewer
                enabled = {"decision_commit"} if is_reviewer else {"ask", "work"}
                policy = GoalHostPolicy(
                    principal=requester,
                    company_name="Alpen · STR-4366 simulation",
                    actor_object_id=reviewer.object_id if is_reviewer else seed.actor.object_id,
                    product_goal_owner_object_ids=owners,
                    decision_owner_object_ids=owners,
                )
                runtime.goal_graphs._reader_authorizer = policy.product_goal_authorizer
                super().__init__(
                    runtime,
                    bearer_secret=SecretStr(secrets.token_urlsafe(32)),
                    policy=policy,
                    origin=origins[is_reviewer],
                    secure_cookie=False,
                    direct_local_access=True,
                    require_session_context=True,
                    operation_availability={
                        item: item in enabled
                        for item in (
                            "ask",
                            "work",
                            "decision_commit",
                            "company_write",
                            "goal_create",
                        )
                    },
                )
                self._metadata["operations"][
                    "work_navigation" if is_reviewer else "decisions_navigation"
                ] = True

            async def __call__(self, scope, receive, send):
                method, path = scope.get("method"), scope.get("path", "")
                allowed = method in {"GET", "HEAD"} or (method == "DELETE" and path == "/session")
                if method == "POST" and self.is_reviewer:
                    allowed = bool(
                        re.fullmatch(r"/decisions/work-decision:[0-9a-f]{64}/commit", path)
                    )
                if method == "POST" and not self.is_reviewer:
                    allowed = path == "/ask" or bool(
                        re.fullmatch(r"/(?:work/[^/]+/control|ask/[^/]+/cancel)", path)
                        or re.fullmatch(
                            rf"/goals/{re.escape(goal.goal_id)}/pursuits/[^/]+/commands", path
                        )
                    )
                if not allowed:
                    await ProductBrowserSessionApp._json(
                        send, 403, {"error": "outside_alpen_replay"}
                    )
                    return
                await super().__call__(scope, receive, send)

        scopes = {role: Scope(role) for role in origins}
        focus = scopes[False]._app._product._service.focus(
            requester, goal.goal_id, include_state=False
        )
        assert focus.goal.version_id == goal.version_id and focus.goal.status == "active"
        apps = {
            origin.removeprefix("http://"): preview_host(scopes[role], args.dist, work_writes=True)
            for role, origin in origins.items()
        }

        async def app(scope, receive, send):
            if scope["type"] != "http":
                await next(iter(apps.values()))(scope, receive, send)
                return
            host_name = ProductBrowserSessionApp._headers(scope).get("host")
            if (
                not scope.get("client")
                or scope["client"][0] != "127.0.0.1"
                or host_name not in apps
            ):
                await ProductBrowserSessionApp._json(send, 403, {"error": "local_replay_only"})
                return
            if scope["path"] == "/" and scope["method"] in {"GET", "HEAD"}:
                query = parse_qs(scope["query_string"].decode("latin-1"))
                target = None
                if host_name.endswith(f":{args.port}") and query.get("home") == ["decisions"]:
                    target = origins[True] + "/?" + urlencode(query, doseq=True)
                if host_name.endswith(f":{args.approval_port}") and query.get("view") == ["work"]:
                    target = origins[False] + "/?" + urlencode(query, doseq=True)
                if target:
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 302,
                            "headers": [
                                (b"location", target.encode()),
                                (b"cache-control", b"no-store"),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": b""})
                    return
            await apps[host_name](scope, receive, send)

        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=args.port,
            proxy_headers=False,
            access_log=False,
            log_level="warning",
        )
        sockets.append(config.bind_socket())
        sockets.append(
            uvicorn.Config(
                app, host="127.0.0.1", port=args.approval_port, log_level="warning"
            ).bind_socket()
        )
        if not reopen:
            write(
                ready_file,
                {
                    "goal_url": origins[False]
                    + "/?"
                    + urlencode({"view": "company", "goal": goal.goal_id}),
                    "approval_url": origins[True] + "/?home=decisions",
                    "goal_id": goal.goal_id,
                    "goal_version": goal.version_id,
                    "incident_evidence_id": seed.sources[0],
                    "source_sha256": hashlib.sha256(
                        (ASSETS / "alpen-original.json").read_bytes()
                    ).hexdigest(),
                    "assignment_started": False,
                    "baseline_failed": True,
                    "simulated_first_delivery_miss": model_label == "scripted",
                    "model": model_label,
                },
            )
        worker_thread = threading.Thread(target=drive, daemon=True)
        worker_thread.start()
        uvicorn.Server(config).run(sockets=sockets)
    finally:
        stopped.set()
        for bound_socket in sockets:
            bound_socket.close()
        if worker_thread is not None:
            worker_thread.join(timeout=15)
            if worker_thread.is_alive():
                raise RuntimeError("Replay worker is still active. Preserve its isolated database.")
        if restoring:
            if worker_thread is not None:
                write(receipts / "stopped.json", {"oid": oid, "database_retained": True})
        elif ready_file.exists() and not args.retire_on_stop:
            write(receipts / "stopped.json", {"oid": oid, "database_retained": True})
        else:
            with psycopg.connect(admin, autocommit=True) as connection:
                assert connection.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (name,)
                ).fetchone() == (oid,)
                assert not connection.execute(
                    "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchall()
                connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
                assert not connection.execute(
                    "SELECT 1 FROM pg_database WHERE oid=%s", (oid,)
                ).fetchone()
            write(receipts / "retired.json", {"oid": oid, "absent": True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", required=True, type=Path)
    parser.add_argument("--dist", required=True, type=Path)
    parser.add_argument("--port", default=8796, type=int)
    parser.add_argument("--approval-port", default=8797, type=int)
    parser.add_argument("--retire-on-stop", action="store_true", help="For disposable smoke runs")
    parser.add_argument("--reopen", metavar="PENDING_DECISION_ID", help="Reopen the owned replay")
    parser.add_argument("--check-only", action="store_true", help="Check reopening without serving")
    args = parser.parse_args()
    if args.check_only and not args.reopen:
        parser.error("--check-only requires --reopen")
    serve(args)
