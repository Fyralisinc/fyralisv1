"""Finite normal-app qualification; authored decisions, real native tools, no company APIs.

Serve an owned empty database. Source replacements happen through ordinary artifact upload.
The private control surface only exports receipts, pauses the finite worker, or stops the host.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import threading
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import preview_host
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_building import (
    builder_seed_ability,
    building_profiles,
    wrap_model,
)
from tests.support.modular_company_conditions import (
    install_supplier_condition,
    wrap_maintained_model,
)
from tests.support.modular_company_measurements import (
    freeze_supplier_evaluation,
    install_supplier_measurements,
)
from tests.support.modular_company_origins import install_browser_origins
from tests.support.modular_company_seed import SeededCompany
from tests.support.modular_company_sessions import session_person
from tests.support.modular_company_teaching import learn_supplier_correction, supplier_rule_ability
from tests.support.modular_company_workflows import default_seed_abilities

NOW = datetime(2026, 10, 29, 19, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[2]


def abilities(corrected=False):
    return (supplier_rule_ability(corrected), *default_seed_abilities()[1:], builder_seed_ability())


def save_seed(directory, seed):
    (directory / "seed.json").write_text(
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


def load_seed(directory):
    from fyralis.app import CapabilityExecutionBinding
    from fyralis.foundation import EvidenceId
    from fyralis.objects import Object
    from fyralis.semantic_loop import CapabilityRecord

    data = json.loads((directory / "seed.json").read_text())

    def decode(model, value):
        return model.model_validate_json(json.dumps(value))

    return SeededCompany(
        decode(Object, data["company"]),
        decode(Object, data["actor"]),
        tuple(decode(CapabilityRecord, value) for value in data["records"]),
        tuple(decode(CapabilityExecutionBinding, value) for value in data["bindings"]),
        tuple(EvidenceId(value) for value in data["demonstrations"]),
        tuple(EvidenceId(value) for value in data["sources"]),
        None,
    )


class AuthoredAsk:
    def __init__(self):
        self.calls = 0

    def deliberate(self, request):
        self.calls += 1
        text = request.question_user_message or ""
        ability = next(
            (item for item in abilities() if item.definition.name.casefold() in text.casefold()),
            None,
        )
        kind = "execute"
        values = {}
        if ability is not None and ability.key == "build_comparison":
            kind = "build_tool"
        if ability is not None and text.casefold().startswith("maintain "):
            kind = "maintain_outcome"
            end = re.search(r"\buntil\s+(\S+)", text, re.IGNORECASE)
            if end:
                values["ends_at"] = end.group(1)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=(
                                "I will save a small plan, use the current local files, "
                                "and verify the result. "
                                "Open the work receipt for progress or a question "
                                "that needs your answer."
                            )
                            if ability
                            else (
                                "This controlled qualification supports the three "
                                "installed company abilities. "
                                "Use their names from the Work view."
                            ),
                            factual=False,
                        ),
                    ),
                    coverage_statement=(
                        "Authored no-API app qualification; no fresh language-model inference."
                    ),
                    message_interpretation=MessageInterpretation(
                        work_outcome=ability.definition.outcome,
                        work_passage=text,
                        work_kind=kind,
                        work_values=values,
                    )
                    if ability
                    else None,
                ),
            )
        )


class NoOutbound:
    def __init__(self):
        self.attempts = 0
        self.blocked_negative_control = 0
        self.original_connect = socket.socket.connect
        self.original_connect_ex = socket.socket.connect_ex
        self.original_address = socket.getaddrinfo

    def check(self, address):
        if isinstance(address, tuple) and address[0] not in {"127.0.0.1", "::1", "localhost"}:
            self.attempts += 1
            raise PermissionError("External network disabled for this app qualification")

    def install(self):
        owner = self

        def connect(sock, address):
            owner.check(address)
            return owner.original_connect(sock, address)

        def connect_ex(sock, address):
            owner.check(address)
            return owner.original_connect_ex(sock, address)

        def addresses(host, *args, **kwargs):
            if host not in {None, "127.0.0.1", "::1", "localhost"}:
                owner.attempts += 1
                raise PermissionError("External DNS disabled for this qualification")
            return owner.original_address(host, *args, **kwargs)

        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = (
            connect,
            connect_ex,
            addresses,
        )
        try:
            socket.create_connection(("qualification.invalid", 443), timeout=0.1)
        except PermissionError:
            self.blocked_negative_control = self.attempts
        else:
            raise RuntimeError("Outbound guard negative control failed")
        self.attempts = 0


def provenance():
    paths = [
        p
        for base in (ROOT / "src/fyralis", ROOT / "plugins/web/client/src", ROOT / "migrations")
        for p in base.rglob("*")
        if p.is_file()
        and ".test." not in p.name
        and p.suffix in {".py", ".ts", ".tsx", ".css", ".sql", ".json"}
    ]
    paths += list((ROOT / "plugins/web/client/dist").rglob("*"))
    paths += [
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        Path(__file__),
        *list((ROOT / "tests/support").glob("modular_company_*.py")),
        ROOT / "tests/execution/test_modular_company_preparation.py",
    ]
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(set(paths))
        if p.is_file()
    }


class Pilot:
    def __init__(
        self, connect, directory, origin, secret, *, reopen_directory=None, read_only=False
    ):
        self.connect, self.directory, self.secret = connect, directory, secret
        self.stop, self.paused, self.errors = threading.Event(), threading.Event(), []
        self.lock = threading.RLock()
        self.ask = AuthoredAsk()
        self.read_only = read_only
        self.unavailable = {}
        self.ack_loss_armed = False
        self.ack_loss_effects = 0
        self.revoked_grants = {}
        data_directory = reopen_directory or directory
        self.data_directory = data_directory
        existing_seed = load_seed(data_directory) if reopen_directory else None
        from fyralis.foundation import TenantId

        self.runtime, self.host, self.p, self.model, self.seed, _ = installed_company(
            connect,
            data_directory / "data",
            TenantId("modular-company-app"),
            NOW,
            ask_model=self.ask,
            abilities=abilities(
                existing_seed is not None and existing_seed.records[0].version == 2
            ),
            reopen=existing_seed,
            profiles=building_profiles(),
            wrap_model=lambda base: wrap_maintained_model(wrap_model(base)),
        )
        install_supplier_condition(self.host, self.p)
        self.install_fault_probe()
        self.observer_person = session_person(
            connect, self.runtime, self.p, reopen=reopen_directory is not None
        )
        from fyralis.app.improvement import EvaluationManifest

        if reopen_directory:
            self.evaluation_manifest = EvaluationManifest.model_validate_json(
                (data_directory / "evaluation-manifest.json").read_bytes()
            )
            if (data_directory / "measurement-pairs.json").exists():
                install_supplier_measurements(
                    self.host,
                    self.p,
                    manifest=self.evaluation_manifest,
                    pairs=json.loads((data_directory / "measurement-pairs.json").read_text()),
                    reopen=True,
                )
        else:
            save_seed(directory, self.seed)
            self.evaluation_manifest, _ = freeze_supplier_evaluation(
                self.host, self.p, seeded=self.seed
            )
            (directory / "evaluation-manifest.json").write_text(
                self.evaluation_manifest.model_dump_json(indent=2)
            )
        self.origins = install_browser_origins(
            self.runtime,
            self.host,
            self.p,
            seeded=self.seed,
            reopen=json.loads((data_directory / "origins.json").read_text())
            if reopen_directory
            else None,
        )
        if not reopen_directory:
            (directory / "origins.json").write_text(json.dumps(self.origins, indent=2))
        self.prior_work_calls = 0
        if reopen_directory:
            with connect() as connection:
                self.prior_work_calls = sum(
                    json.loads(row[0])["model_calls"]
                    for row in connection.execute("SELECT frame_json FROM tool_execution.work")
                )
            status_file = data_directory / "qualification-clock.json"
            if not status_file.exists():
                status_file = data_directory / "status.json"
            if status_file.exists():
                self.host.clock._instant = datetime.fromisoformat(
                    json.loads(status_file.read_text())["clock"]
                )
            if not read_only:
                save_seed(directory, self.seed)
        self.host.context = lambda p: {
            "actor_object_id": str(
                self.seed.actor.object_id if p == self.p else self.observer_person.actor_object_id
            ),
            "provider_object_id": str(self.seed.company.object_id),
            "workspace_ids": [
                key
                for key in self.host.artifacts.workspaces
                if self.host._can_read_workspace(p, key)
            ],
        }
        self.origin = origin
        self.mount_actor(self.p, self.seed.actor.object_id)
        self.worker = self.host.worker(
            principal=lambda t, a: (
                self.p if t == self.p.tenant_id and a == self.p.principal_id else None
            )
        )
        self.server = None
        self.frozen = provenance()
        self.guard = NoOutbound()
        self.guard.install()
        self.thread = threading.Thread(
            target=self.run, name="finite-modular-qualification", daemon=True
        )

    def mount_actor(self, principal, actor):
        primary = principal == self.p
        owners = frozenset({self.seed.actor.object_id}) if primary else frozenset()
        policy = GoalHostPolicy(
            principal=principal,
            actor_object_id=actor,
            company_name="Alpen · local company harness",
            capability_provider_object_id=self.seed.company.object_id if primary else None,
            capability_roles=frozenset({"request", "plan", "execute", "accept"})
            if primary
            else frozenset(),
            capability_resource_object_ids=owners,
            declaration_owner_object_ids=owners,
            refresh_owner_object_ids=owners,
            next_owner_object_ids=owners,
            product_goal_owner_object_ids=owners,
        )
        if primary:
            self.runtime.capability_requests._authorizer = policy.capability_operation_authorizer
        self.app = preview_host(
            ProductGoalBrowserHttpApp(
                self.runtime,
                bearer_secret=SecretStr(self.secret),
                policy=policy,
                origin=self.origin,
                secure_cookie=False,
                direct_local_access=True,
            ),
            ROOT / "plugins/web/client/dist",
            company_writes=True,
        )

    def install_fault_probe(self):
        """Inject one post-write transport failure; retain the native journal/readback."""
        from fyralis.tools import ToolRef

        ref = ToolRef(tool_id="artifact.write_text", version=1)
        binding = self.host.dispatcher._bindings[ref]

        def invoke(context, arguments):
            output = binding.invoke(context, arguments)
            if self.ack_loss_armed:
                self.ack_loss_armed = False
                self.ack_loss_effects += 1
                raise ConnectionError("Qualification fault after actual local write acknowledgment")
            return output

        self.host.dispatcher._bindings[ref] = replace(binding, invoke=invoke)

    def status(self):
        with self.connect() as conn:
            frames = [
                json.loads(row[0])
                for row in conn.execute(
                    "SELECT frame_json FROM tool_execution.work ORDER BY created_at"
                ).fetchall()
            ]
        return {
            "works": frames,
            "worker_paused": self.paused.is_set(),
            "errors": self.errors,
            "authored_ask_calls": self.ask.calls,
            "authored_work_calls": len(self.model.calls),
            "prior_authored_work_calls": self.prior_work_calls,
            "physical_model_calls": 0,
            "external_attempts": self.guard.attempts,
            "outbound_negative_control_blocked": self.guard.blocked_negative_control,
            "source_matches_loaded_candidate": self.frozen == provenance(),
            "clock": self.host.clock.now().isoformat(),
            "read_only": self.read_only,
            "post_write_faults": self.ack_loss_effects,
        }

    def run(self):
        while not self.stop.wait(0.3):
            if self.paused.is_set():
                continue
            try:
                with self.lock:
                    if self.frozen != provenance():
                        self.paused.set()
                        self.errors.append(
                            "Source changed after launch; restart the matched candidate "
                            "before qualification."
                        )
                        continue
                    if self.prior_work_calls + len(self.model.calls) >= 640:
                        self.paused.set()
                        self.errors.append("Finite authored decision ceiling reached.")
                        continue
                    self.worker.run_once(limit=4)
            except Exception as error:
                self.errors.append(type(error).__name__ + ": " + str(error))
                self.paused.set()

    def snapshot(self):
        data = self.status()
        (self.directory / "status.json").write_text(json.dumps(data, indent=2))
        tables = (
            "tool_execution.work",
            "tool_execution.work_events",
            "tool_execution.work_commands",
            "tool_execution.actions",
            "tool_execution.action_events",
            "tool_execution.work_admissions",
            "tool_execution.capability_bindings",
            "tool_execution.artifact_qualifications",
            "evidence.items",
            "semantic_runs.capability_versions",
            "semantic_runs.product_ask_requests",
        )
        with self.connect() as conn:
            for table in tables:
                schema, name = table.split(".")
                rows = conn.execute(
                    sql.SQL("SELECT row_to_json(t) FROM {}.{} t").format(
                        sql.Identifier(schema), sql.Identifier(name)
                    )
                ).fetchall()
                (self.directory / (table + ".json")).write_text(
                    json.dumps([r[0] for r in rows], indent=2, default=str)
                )
        return data

    async def __call__(self, scope, receive, send):
        if scope.get("path") == "/__qualification":
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", ())}
            if not secrets.compare_digest(headers.get("x-qualification-key", ""), self.secret):
                status, data = 403, {"error": "qualification_control_denied"}
            else:
                body = (await receive()).get("body", b"{}")
                action = json.loads(body).get("action", "status")
                if self.read_only and action not in {"status", "snapshot", "stop"}:
                    raise PermissionError("Saved readback cannot change company state")
                with self.lock:
                    if action == "snapshot":
                        data = self.snapshot()
                    elif action == "pause":
                        self.paused.set()
                        data = self.status()
                    elif action == "resume":
                        self.paused.clear()
                        data = self.status()
                    elif action == "arm_ack_loss":
                        self.ack_loss_armed = True
                        data = self.status()
                    elif action == "switch_actor":
                        observer = json.loads(body).get("observer", False)
                        self.mount_actor(
                            self.observer_person.principal if observer else self.p,
                            self.observer_person.actor_object_id
                            if observer
                            else self.seed.actor.object_id,
                        )
                        data = self.status()
                    elif action in {"revoke_grants", "restore_grants"}:
                        for binding in self.host.bindings:
                            old = self.host.authority.grant(self.p, binding.ref)
                            if action == "revoke_grants":
                                self.revoked_grants[binding.ref] = old
                                new = old.model_copy(update={"revoked": True})
                            else:
                                new = self.revoked_grants[binding.ref]
                            self.host.authority.put_grant(self.p, new, expected=old)
                        data = self.status()
                    elif action == "learn":
                        from fyralis.foundation import EvidenceId

                        payload = json.loads(body)
                        revision = learn_supplier_correction(
                            self.connect,
                            self.p,
                            runtime=self.runtime,
                            host=self.host,
                            seeded=self.seed,
                            correction_evidence_id=EvidenceId(payload["correction_evidence_id"]),
                            clock=self.host.clock,
                            key="app-split-policy",
                        )
                        self.seed = replace(
                            self.seed,
                            records=(revision.record, *self.seed.records[1:]),
                            bindings=(revision.binding, *self.seed.bindings[1:]),
                        )
                        save_seed(self.directory, self.seed)
                        if self.data_directory != self.directory:
                            save_seed(self.data_directory, self.seed)
                        (self.directory / "teaching-revision.json").write_text(
                            json.dumps(
                                {
                                    "capability_id": revision.record.capability_id,
                                    "version": revision.record.version,
                                    "binding_version": revision.binding.version,
                                    "correction_evidence_id": str(revision.correction_evidence_id),
                                    "authored_learning_calls": revision.authored_learning_calls,
                                },
                                indent=2,
                            )
                        )
                        data = self.status()
                    elif action == "evaluate":
                        pairs = json.loads(body)["pairs"]
                        result = install_supplier_measurements(
                            self.host, self.p, manifest=self.evaluation_manifest, pairs=pairs
                        )
                        (self.directory / "measurement-pairs.json").write_text(
                            json.dumps(pairs, indent=2)
                        )
                        if self.data_directory != self.directory:
                            (self.data_directory / "measurement-pairs.json").write_text(
                                json.dumps(pairs, indent=2)
                            )
                        data = {"improvement": result.model_dump(mode="json")}
                    elif action == "clock":
                        self.host.clock._instant = datetime.fromisoformat(
                            json.loads(body)["instant"]
                        )
                        # The explicit qualification clock survives a continued/read-only host;
                        # saved business work and its deadlines remain unchanged.
                        clock_file = self.data_directory / "qualification-clock.json"
                        temporary = clock_file.with_suffix(".next")
                        temporary.write_text(
                            json.dumps({"clock": self.host.clock.now().isoformat()})
                        )
                        temporary.replace(clock_file)
                        data = self.status()
                    elif action in {"withdraw_source", "restore_source"}:
                        identity = json.loads(body)["artifact_id"]
                        if action == "withdraw_source":
                            ref = self.host.artifacts.head(self.p, "company-files", identity)
                            path = (
                                self.host.artifacts.workspaces["company-files"][0]
                                / ".fyralis-managed"
                                / "blobs"
                                / ref.sha256
                            )
                            self.unavailable[identity] = (path, path.read_bytes())
                            path.unlink()
                        else:
                            # Restore the exact withdrawn bytes; reading its missing head first
                            # would make the intended recovery control impossible to use.
                            saved_path, raw = self.unavailable[identity]
                            saved_path.write_bytes(raw)
                            del self.unavailable[identity]
                        data = self.status()
                    elif action == "stop":
                        self.server.should_exit = True
                        data = self.status()
                    else:
                        data = self.status()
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
            self.read_only
            and scope.get("method") not in {"GET", "HEAD"}
            and scope.get("path") != "/api/session"
        ):
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": b'{"error":"saved_readback_only"}'})
            return
        await self.app(scope, receive, send)


def serve_reopen(args):
    original = (args.readback_from or args.continue_from).resolve()
    read_only = args.continue_from is None
    descriptor = json.loads((original / "host.json").read_text())
    directory = args.receipts.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    dsn = descriptor["dsn"]
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone() == (descriptor["oid"],)
    origin = f"http://127.0.0.1:{args.port}"
    secret = secrets.token_urlsafe(36)
    pilot = Pilot(
        lambda: psycopg.connect(dsn),
        directory,
        origin,
        secret,
        reopen_directory=original,
        read_only=read_only,
    )
    (directory / "loaded-provenance.json").write_text(json.dumps(pilot.frozen, indent=2))
    (directory / "host.json").write_text(
        json.dumps(
            {
                **descriptor,
                "origin": origin,
                "pid": os.getpid(),
                "owns_database": False,
                "source_host": str(original),
            },
            indent=2,
        )
    )
    (directory / "token").write_text(secret)
    os.chmod(directory / "token", 0o600)
    server = uvicorn.Server(
        uvicorn.Config(
            pilot,
            host="127.0.0.1",
            port=args.port,
            log_level="warning",
            access_log=False,
            lifespan="off",
        )
    )
    pilot.server = server
    timer = threading.Timer(args.lifetime_seconds, lambda: setattr(server, "should_exit", True))
    timer.daemon = True
    timer.start()
    if not read_only:
        pilot.thread.start()
    print(
        json.dumps({"ready": origin, "read_only": read_only, "receipts": str(directory)}),
        flush=True,
    )
    try:
        server.run()
    finally:
        timer.cancel()
        pilot.stop.set()
        if pilot.thread.is_alive():
            pilot.thread.join(timeout=30)
            if pilot.thread.is_alive():
                raise RuntimeError("The continued qualification worker is still active")
        pilot.snapshot()
        (directory / "token").unlink(missing_ok=True)


def retire_checkouts(pilot, directory):
    from fyralis.connectors import RepositoryState, retire_repository_checkout
    from fyralis.tools import ToolInvocation, ToolRef, canonical_json

    root = directory / "data" / "checkouts"
    retired = []
    for path in sorted(root.glob("*")):
        if not path.is_dir():
            continue
        result = pilot.host.dispatcher.invoke(
            pilot.p,
            ToolInvocation(
                command_id="cleanup-read:" + path.name,
                tool=ToolRef(tool_id="repository.status", version=1),
                arguments_json=canonical_json(
                    {"resource_id": "company-files", "checkout_id": path.name}
                ),
            ),
        )
        if result.status != "completed":
            raise RuntimeError("Preserve owned checkout: native readback unavailable")
        state = RepositoryState.model_validate_json(result.data_json)
        retire_repository_checkout(root, state, pilot.p)
        assert not path.exists()
        retired.append(path.name)
    return retired


def serve(args):
    if args.readback_from or args.continue_from:
        return serve_reopen(args)
    directory = args.receipts.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "data").mkdir()
    secret = secrets.token_urlsafe(36)
    (directory / "token").write_text(secret)
    os.chmod(directory / "token", 0o600)
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    database = "fyralis_modular_app_" + uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    dsn = make_conninfo(admin_dsn, dbname=database)
    pilot = None
    try:
        with psycopg.connect(dsn) as conn:
            apply_migrations(conn)
        origin = f"http://127.0.0.1:{args.port}"
        pilot = Pilot(lambda: psycopg.connect(dsn), directory, origin, secret)
        (directory / "host.json").write_text(
            json.dumps(
                {
                    "database": database,
                    "oid": oid,
                    "dsn": dsn,
                    "origin": origin,
                    "pid": os.getpid(),
                    "instructions": ["Run " + a.definition.name for a in abilities()],
                    "qualification_clock": NOW.isoformat(),
                    "meaning": (
                        "Authored decisions and real native tools, "
                        "empty company fixture, no live APIs"
                    ),
                },
                indent=2,
            )
        )
        (directory / "loaded-provenance.json").write_text(json.dumps(pilot.frozen, indent=2))
        server = uvicorn.Server(
            uvicorn.Config(
                pilot,
                host="127.0.0.1",
                port=args.port,
                log_level="warning",
                access_log=False,
                lifespan="off",
            )
        )
        pilot.server = server
        timer = threading.Timer(args.lifetime_seconds, lambda: setattr(server, "should_exit", True))
        timer.daemon = True
        timer.start()
        pilot.thread.start()
        print(json.dumps({"ready": origin, "receipts": str(directory)}), flush=True)
        try:
            server.run()
        finally:
            timer.cancel()
    finally:
        if pilot is not None:
            pilot.stop.set()
            pilot.thread.join(timeout=15)
            if pilot.thread.is_alive():
                raise RuntimeError("Preserve owned database: qualification worker still active")
            pilot.snapshot()
            retired_checkouts = retire_checkouts(pilot, directory)
        else:
            retired_checkouts = []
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
                    "retired_checkouts": retired_checkouts,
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
    parser.add_argument("--readback-from", type=Path)
    parser.add_argument("--continue-from", type=Path)
    parser.add_argument("--port", type=int, default=5201)
    parser.add_argument("--lifetime-seconds", type=int, default=3600)
    serve(parser.parse_args())
