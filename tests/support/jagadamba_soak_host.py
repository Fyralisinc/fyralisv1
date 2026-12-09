"""Isolated TLS host and backup/restore primitives for the Jagadamba soak."""

from __future__ import annotations

import hashlib
import http.cookiejar
import json
import secrets
import shutil
import socket
import ssl
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener

import psycopg
import uvicorn
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.connectors import jagadamba_invoice
from fyralis.evidence import EvidenceLedger
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import ToolConnection, ToolGrant, ToolRef
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import assert_preview_schema, preview_host
from tests.support.jagadamba_soak import write_status

EXECUTIVES = tuple(f"executive-{number}" for number in range(1, 6))
ROLES = (*EXECUTIVES, "importer")
TENANT = TenantId("jagadamba-soak-qa")
ERP_RESOURCE = jagadamba_invoice.ERP_RESOURCE
NO_MODEL_CONFIG = SemanticExecutionConfig(provider_id="none", model_version="none")
DB_ADMIN = "postgresql:///postgres"


class DisabledModel:
    def __init__(self):
        self.attempts = 0

    def deliberate(self, _request):
        self.attempts += 1
        raise AssertionError("Synthetic soak forbids provider dispatch")

    next = deliberate


@contextmanager
def disposable_database(directory: Path, *, backup: Path | None = None):
    """Use a new local database and retire only its recorded identity."""
    name = "fyralis_jagadamba_soak_" + uuid.uuid4().hex[:12]
    local = make_conninfo(DB_ADMIN, dbname=name)
    with psycopg.connect(DB_ADMIN, autocommit=True) as control:
        control.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = control.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    receipt = directory / "database.json"
    state = {"database": name, "oid": oid, "retired": False, "restore": backup is not None}
    try:
        write_status(receipt, state)
        if backup is None:
            with psycopg.connect(local) as target:
                apply_migrations(target)
        else:
            subprocess.run(
                [
                    "pg_restore",
                    "--no-password",
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "--single-transaction",
                    "--dbname",
                    local,
                    str(backup),
                ],
                check=True,
                timeout=180,
                capture_output=True,
            )
        from functools import partial

        with ConnectionPool(local, min_size=2, max_size=12) as pool:
            pool.wait(timeout=10)
            with pool.connection() as connection:
                assert_preview_schema(connection)
            yield name, partial(pool.connection, timeout=10)
    finally:
        with psycopg.connect(DB_ADMIN, autocommit=True) as control:
            current = control.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone()
            if current != (oid,):
                raise RuntimeError("Disposable database ownership changed")
            active = control.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone()[0]
            if active:
                raise RuntimeError("Disposable database still has active clients")
            control.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            absent = (
                control.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
            if not absent:
                raise RuntimeError("Disposable database was not retired")
            write_status(receipt, {**state, "retired": True, "clients_before_drop": active})


class InvoiceFixture:
    """Minimal invoice-only fixture for testing staging before analytics delivery."""

    def __init__(self, connect, directory: Path, *, seed: bool):
        self.model = DisabledModel()
        self.principals = {
            role: PrincipalContext(
                tenant_id=TENANT,
                principal_id=PrincipalId("jagadamba-soak-" + role),
                policy_version=1,
            )
            for role in ROLES
        }
        self.owner = self.principals["importer"]
        invoices = directory / ERP_RESOURCE
        invoices.mkdir(parents=True, exist_ok=True)
        self.host = CompanyWorkInstallation(
            connect,
            tenant_id=TENANT,
            model=self.model,
            workspaces={ERP_RESOURCE: (invoices, AccessLabel(tenant_id=TENANT))},
            authority=lambda _p, _c: None,
            references=NativeSlotResolver(candidates=lambda _p: (), current=lambda _p, _r: False),
            reference_authorized=lambda _p, _r: False,
            authorize_binding=lambda _p, _b: False,
            can_manage=lambda p, tenant: p == self.owner and tenant == TENANT,
            modules=(jagadamba_invoice.invoice_bindings,),
        )
        runtime = compose_runtime(
            connect,
            self.model,
            company_work_installation=self.host,
            semantic_config=NO_MODEL_CONFIG,
            scientific_learning_model=self.model,
            identity_model=self.model,
        )
        objects = ObjectRegistry(connect, EvidenceLedger(connect))
        self.roles = []
        for role, principal in self.principals.items():
            actor = objects.register(
                RegisterObjectRequest(
                    tenant_id=TENANT,
                    kind=ObjectKind.PERSON,
                    canonical_name="Synthetic staging " + role,
                ),
                "jagadamba-soak-identity:" + role,
            ).object.object_id
            self.roles.append(
                (
                    role,
                    GoalHostPolicy(
                        principal=principal,
                        company_name="Jagadamba synthetic staging",
                        actor_object_id=actor,
                    ),
                    runtime,
                )
            )
        self.access: dict[str, dict] = {}
        self.invoice_access = {role: "import" if role == "importer" else "read" for role in ROLES}
        if seed:
            self.host.authority.put_connection(
                self.owner,
                ToolConnection(
                    connection_id=self.host.connection_id,
                    tenant_id=TENANT,
                    provider="local_workspace",
                    actor_id=str(self.owner.principal_id),
                    generation=1,
                ),
            )
            for role in ROLES:
                self.set_invoice_access(role, granted=True)

    @property
    def model_calls(self) -> int:
        return self.model.attempts

    def set_invoice_access(self, role: str, *, granted: bool) -> None:
        principal = self.principals[role]
        for tool in (
            jagadamba_invoice.INSPECT_INVOICE,
            ToolRef(tool_id="artifact.preview", version=1),
            ToolRef(tool_id="artifact.index", version=1),
        ):
            current = self.host.authority.grant(principal, tool)
            grant = (
                current.model_copy(update={"revoked": not granted})
                if current is not None
                else ToolGrant(
                    grant_id=f"jagadamba-soak:{role}:{tool.tool_id}",
                    issuer_id=self.owner.principal_id,
                    tenant_id=TENANT,
                    principal_id=principal.principal_id,
                    tool=tool,
                    connection_id=self.host.connection_id,
                    connection_generation=1,
                    effect="read",
                    resource_ids=frozenset({ERP_RESOURCE}),
                    valid_until=datetime.now(UTC) + timedelta(days=4),
                    revoked=not granted,
                )
            )
            self.host.authority.put_grant(self.owner, grant, expected=current)


@contextmanager
def tls_application(release_root: Path, release, service, directory: Path):
    """Bind only loopback and trust only this installation's generated certificate."""
    directory.mkdir()
    key, cert = directory / "server.key", directory / "server.crt"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "7",
            "-subj",
            "/CN=Jagadamba synthetic staging",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
        timeout=20,
    )
    key.chmod(0o600)
    context = ssl.create_default_context(cafile=str(cert))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        origin = f"https://127.0.0.1:{port}"
        profiles = []
        credentials = {}
        for role, policy, runtime in service.roles:
            bearer = SecretStr(secrets.token_urlsafe(36))
            credentials[role] = bearer
            extra = {"analytics_access": service.access[role]} if service.access else {}
            if role in EXECUTIVES:
                policy = policy.model_copy(
                    update={
                        "product_goal_owner_object_ids": frozenset({policy.actor_object_id}),
                    }
                )
            profiles.append(
                (
                    bearer,
                    ProductGoalBrowserHttpApp(
                        runtime,
                        bearer_secret=bearer,
                        policy=policy,
                        origin=origin,
                        secure_cookie=True,
                        require_session_context=True,
                        release_id=release.release_id,
                        invoice_access=service.invoice_access.get(role),
                        operation_availability={"ask": role != "importer"},
                        **extra,
                    ),
                )
            )
        package = preview_host(
            ProductOperatorRouter(tuple(profiles)),
            release_root / "plugins/web/client/dist",
            invoice_writes=True,
            release_manifest=release_root / "release.json",
            **({"analytics_writes": True} if service.access else {}),
        )
        server = uvicorn.Server(
            uvicorn.Config(
                package,
                host="127.0.0.1",
                port=port,
                ssl_keyfile=str(key),
                ssl_certfile=str(cert),
                proxy_headers=False,
                log_level="warning",
                access_log=False,
                timeout_graceful_shutdown=10,
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            startup = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= startup:
                    raise RuntimeError("Private staging host did not bind")
                time.sleep(0.02)
            yield {
                role: TlsSession(origin, bearer, context, release.release_id)
                for role, bearer in credentials.items()
            }
        finally:
            server.should_exit = True
            thread.join(15)
            if thread.is_alive():
                raise RuntimeError("Private staging host did not stop")


class TlsSession:
    def __init__(self, origin: str, bearer: SecretStr, tls: ssl.SSLContext, release_id: str):
        self.origin = origin
        self.cookies = http.cookiejar.CookieJar()
        self.client = build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=tls),
            HTTPCookieProcessor(self.cookies),
        )
        self.headers = {"Origin": origin}
        self.headers["Authorization"] = "Bearer " + bearer.get_secret_value()
        try:
            issued = self.request("POST", "/api/session", status=201)
        finally:
            del self.headers["Authorization"]
        assert issued["release_id"] == release_id
        assert all(cookie.secure for cookie in self.cookies) and self.cookies
        self.identity = issued["identity"]
        self.headers.update(
            {
                "X-Fyralis-CSRF": issued["csrf_token"],
                "X-Fyralis-Session-Context": issued["session_context"],
            }
        )

    def request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        *,
        status: int = 200,
        raw: bool = False,
        extra_headers: dict | None = None,
    ) -> Any:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Use a relative path in the private staging app")
        request = Request(
            self.origin + path,
            method=method,
            headers={**self.headers, "Content-Type": "application/json", **(extra_headers or {})},
            data=json.dumps(payload or {}).encode() if method == "POST" else None,
        )
        try:
            response = self.client.open(request, timeout=65)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            if response.status != status:
                detail = ""
                if not raw and urlsplit(path).path != "/api/session":
                    try:
                        decoded = json.loads(body)
                        if isinstance(decoded, dict):
                            detail = str(decoded.get("detail") or decoded.get("error") or "")[:400]
                    except (UnicodeError, ValueError):
                        pass
                raise AssertionError(
                    f"{method} {path} gave {response.status}, expected {status}. {detail}"
                )
        return body if raw else json.loads(body) if body else None


def snapshot_workspaces(directory: Path, backup: Path, database: str) -> dict:
    """Capture only the dedicated synthetic database and local artifact workspaces."""
    started = time.monotonic()
    backup.mkdir()
    archive = backup / "postgres.dump"
    with archive.open("xb") as output:
        subprocess.run(
            [
                "pg_dump",
                "--no-password",
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                "--dbname",
                make_conninfo(DB_ADMIN, dbname=database),
            ],
            stdout=output,
            stderr=subprocess.PIPE,
            check=True,
            timeout=150,
        )
    shutil.copytree(directory, backup / "artifacts", symlinks=True)
    files = {}
    for path in backup.rglob("*"):
        if path.is_symlink():
            raise ValueError("Synthetic backup cannot contain a symlink")
        if path.is_file():
            relative = path.relative_to(backup).as_posix()
            files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"seconds": time.monotonic() - started, "files": files}


def restore_workspaces(backup: Path, directory: Path, expected: dict[str, str]) -> None:
    observed = {
        path.relative_to(backup).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in backup.rglob("*")
        if path.is_file() and not path.is_symlink()
    }
    if observed != expected or any(path.is_symlink() for path in backup.rglob("*")):
        raise ValueError("Synthetic checkpoint inventory does not match the backup receipt")
    shutil.copytree(backup / "artifacts", directory)
