"""Compose an isolated, provider-free installation for the analytics proofs."""

import contextlib
import threading
import time
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import uvicorn
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, RuntimeApplication, compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.evidence import EvidenceLedger
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import (
    AccessLabel,
    Clock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.objects.payload import object_id_for
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.tools import ToolConnection, ToolGrant, ToolRef
from scripts.serve_company_preview import preview_host
from tests.support.packaged_pilot.pilot_host import Host

DOMAINS = ("procurement", "inventory", "receivables")
ERP_RESOURCES = frozenset({"erp-invoices", *(f"erp-{domain}" for domain in DOMAINS)})
TENANT = TenantId("jagadamba-analytics-qa")
OTHER_TENANT = TenantId("jagadamba-analytics-isolation-qa")
READ_TOOLS = (
    ToolRef(tool_id="artifact.index", version=1),
    ToolRef(tool_id="artifact.preview", version=1),
)


class ForbiddenProvider:
    """Fail the proof if a path reaches a model at all."""

    def __init__(self):
        self.calls = 0

    def _forbid(self, _request):
        self.calls += 1
        raise RuntimeError("The analytics rehearsal reached a model")

    deliberate = _forbid
    next = _forbid


@dataclass
class AnalyticsInstallation:
    work: CompanyWorkInstallation
    roles: list[tuple[str, GoalHostPolicy, RuntimeApplication]]
    access: dict[str, dict[str, str]]
    invoice_access: dict[str, str]
    issuer: PrincipalContext
    model: ForbiddenProvider

    @property
    def model_calls(self) -> int:
        return self.model.calls

    def set_access(self, role: str, domain: str, *, granted: bool) -> None:
        """Change the live native grant without changing the signed role configuration."""
        if domain not in DOMAINS:
            raise ValueError(f"Unknown benchmark domain {domain}")
        policy = next(policy for name, policy, _ in self.roles if name == role)
        resource = f"erp-{domain}"
        for tool in READ_TOOLS:
            current = self.work.authority.grant(policy.principal, tool)
            if current is None:
                raise RuntimeError("The selected principal has no native read grant")
            if granted:
                resources = current.resource_ids | {resource}
            else:
                resources = current.resource_ids - {resource}
            self.work.authority.put_grant(
                self.issuer,
                current.model_copy(update={"resource_ids": resources}),
                expected=current,
            )


def mount(
    connect,
    directory: Path,
    *,
    executive_count: int = 1,
    seed: bool = True,
    clock: Clock | None = None,
) -> AnalyticsInstallation:
    if executive_count < 1:
        raise ValueError("At least one synthetic executive is required")
    clock = clock or SystemClock()
    executives = tuple(f"executive-{index}" for index in range(1, executive_count + 1))
    names = ("importer", *executives, "limited", "foreign")
    principals = {
        name: PrincipalContext(
            tenant_id=OTHER_TENANT if name == "foreign" else TENANT,
            principal_id=PrincipalId(f"jagadamba-analytics-{name}"),
            policy_version=1,
        )
        for name in names
    }
    issuer = principals["importer"]
    registry = ObjectRegistry(connect, EvidenceLedger(connect, clock=clock), clock=clock)
    profiles = {}
    for name, principal in principals.items():
        command = f"jagadamba-analytics-actor-{name}"
        actor = ObjectId(object_id_for(str(principal.tenant_id), command))
        if seed:
            registry.register(
                RegisterObjectRequest(
                    tenant_id=principal.tenant_id,
                    kind=ObjectKind.PERSON,
                    canonical_name=f"Jagadamba QA {name}",
                ),
                command,
            )
        elif registry.get(principal.tenant_id, actor, principal) is None:
            raise ValueError(f"The restored benchmark lacks its original {name} identity")
        profiles[name] = GoalHostPolicy(
            principal=principal,
            actor_object_id=actor,
            company_name="Jagadamba QA",
        )

    workspaces = {}
    for resource in sorted(ERP_RESOURCES):
        path = directory / resource
        if seed:
            path.mkdir(parents=True, exist_ok=True)
        workspaces[resource] = (path, AccessLabel(tenant_id=TENANT))
    model = ForbiddenProvider()
    work = CompanyWorkInstallation(
        connect,
        tenant_id=TENANT,
        model=model,
        workspaces=workspaces,
        authority=lambda principal, command: None,
        references=NativeSlotResolver(
            candidates=lambda principal: (),
            current=lambda principal, reference: False,
        ),
        reference_authorized=lambda principal, reference: False,
        authorize_binding=lambda principal, binding: False,
        can_manage=lambda principal, tenant: principal == issuer and tenant == TENANT,
        clock=clock,
    )
    runtime = compose_runtime(
        connect,
        model,
        clock=clock,
        company_work_installation=work,
        scientific_learning_model=model,
        identity_model=model,
    )
    if seed:
        work.authority.put_connection(
            issuer,
            ToolConnection(
                connection_id=work.connection_id,
                tenant_id=TENANT,
                provider="local_workspace",
                actor_id=str(issuer.principal_id),
                generation=1,
            ),
        )
        for role in ("importer", *executives, "limited"):
            resources = frozenset({"erp-inventory"}) if role == "limited" else ERP_RESOURCES
            for tool in READ_TOOLS:
                work.authority.put_grant(
                    issuer,
                    ToolGrant(
                        grant_id=f"jagadamba-analytics-qa:{role}:{tool.tool_id}",
                        issuer_id=issuer.principal_id,
                        tenant_id=TENANT,
                        principal_id=principals[role].principal_id,
                        tool=tool,
                        connection_id=work.connection_id,
                        connection_generation=1,
                        effect="read",
                        resource_ids=resources,
                        valid_until=clock.now() + timedelta(days=7),
                    ),
                    expected=None,
                )
    access = {name: dict.fromkeys(DOMAINS, "read") for name in names}
    access["importer"] = dict.fromkeys(DOMAINS, "import")
    access["limited"] = {"inventory": "read"}
    return AnalyticsInstallation(
        work,
        [(role, profiles[role], runtime) for role in names],
        access,
        {"importer": "import", **dict.fromkeys(executives, "read")},
        issuer,
        model,
    )


class AnalyticsHost(Host):
    """Use the same browser session and release server as the installed pilot."""

    def start(self, installation: AnalyticsInstallation, *, verify_manifest: bool = True):
        profiles = []
        for role, policy, runtime in installation.roles:
            secret = SecretStr(self.credentials[role].read_text().strip())
            app = ProductGoalBrowserHttpApp(
                runtime,
                bearer_secret=secret,
                policy=policy,
                origin=self.origin,
                operation_availability={"ask": role != "importer"},
                secure_cookie=False,
                require_session_context=True,
                release_id=self.release.release_id,
                invoice_access=installation.invoice_access.get(role),
                analytics_access=installation.access[role],
            )
            profiles.append((secret, app))
        package = preview_host(
            ProductOperatorRouter(tuple(profiles)),
            self.root / "web/dist",
            analytics_writes=True,
            invoice_writes=True,
            release_manifest=self.root / "release.json" if verify_manifest else None,
        )
        self.server = uvicorn.Server(
            uvicorn.Config(
                package,
                host="127.0.0.1",
                port=self.port,
                lifespan="on",
                access_log=False,
                log_level="warning",
                proxy_headers=False,
                server_header=False,
            )
        )
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]})
        self.thread.start()
        deadline = time.monotonic() + 10
        while self.thread.is_alive() and time.monotonic() < deadline:
            if self.server.started:
                return
            time.sleep(0.02)
        with contextlib.suppress(Exception):
            self.stop()
        raise RuntimeError("The installed analytics host did not start")
