"""Mount one isolated Jagadamba runtime with only the signed invoice workflow authorities."""

from datetime import timedelta
from pathlib import Path

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.capability_requests import CapabilityOperationGrant
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.connectors.operations.jagadamba_invoice import (
    ERP_RESOURCE,
    INSPECT_INVOICE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    VERIFY_INVOICE,
    invoice_bindings,
)
from fyralis.evidence import EvidenceLedger
from fyralis.execution import CompanyReferenceCandidate, GroundedReference, PreparationAuthority
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.execution.workflow_authoring import TrustedVerificationProfile
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import ToolConnection, ToolGrant, ToolRef
from scripts.serve_company_preview import NoModel
from tests.retrieval.conftest import commit_evidence
from tests.support.jagadamba_fixtures import FIXTURE_CLOCK
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT

TENANT = TenantId("jagadamba-pilot-qa")
COMPANY_NAME = "Jagadamba Steel"
ROLES = ("operator", "reviewer", "importer", "use-only")
INVOICE_TOOLS = (INSPECT_INVOICE, REPORT_INVOICE, VERIFY_INVOICE)
RESOURCES = frozenset({ERP_RESOURCE, REPORTS_RESOURCE})
REPORT_PROFILE = TrustedVerificationProfile(
    profile_id="jagadamba-invoice-report-v1",
    tool=VERIFY_INVOICE,
    pointer="/valid",
    semantics="Independent exact invoice, original ERP quantities, cutoff, and report readback.",
)
SHARED_GOAL = "Confirm that the receiving dock can reconcile the approved winter steel transfers."
ANALYTICS_RESOURCE = "erp-inventory"


def _scope_for(role: str) -> dict[ToolRef, frozenset[str]]:
    resources = frozenset({ERP_RESOURCE}) if role == "importer" else RESOURCES
    scope = {
        INSPECT_INVOICE: frozenset({ERP_RESOURCE}),
        ToolRef(tool_id="artifact.preview", version=1): resources,
        ToolRef(tool_id="artifact.index", version=1): resources,
    }
    if role in {"operator", "use-only"}:
        scope[REPORT_INVOICE] = RESOURCES
        scope[VERIFY_INVOICE] = RESOURCES
    return scope


def mount(connect, directory: Path, models, mode: str, *, shared_ask: bool = False):
    """Compose installed components over a fresh database and separate scoped principals."""
    if mode not in {"deterministic", "real"}:
        raise ValueError("Choose the deterministic or real Jagadamba model profile")
    clock = FrozenClock(FIXTURE_CLOCK)
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)

    def register(name: str, kind: ObjectKind):
        return objects.register(
            RegisterObjectRequest(tenant_id=TENANT, kind=kind, canonical_name=name),
            "jagadamba-qa-identity:" + name,
        ).object.object_id

    company_id = register(COMPANY_NAME, ObjectKind.ORGANIZATION)
    principals = {
        role: PrincipalContext(
            tenant_id=TENANT,
            principal_id=PrincipalId("jagadamba-qa-" + role),
            policy_version=1,
        )
        for role in ROLES
    }
    actors = {role: register("Jagadamba QA " + role, ObjectKind.PERSON) for role in ROLES}
    owner = principals["operator"]
    workflow_principals = (owner, principals["use-only"])
    workspaces = {
        resource: (directory / resource, AccessLabel(tenant_id=TENANT)) for resource in RESOURCES
    }
    if shared_ask:
        workspaces[ANALYTICS_RESOURCE] = (
            directory / ANALYTICS_RESOURCE,
            AccessLabel(tenant_id=TENANT),
        )
    for path, _ in workspaces.values():
        path.mkdir(parents=True, exist_ok=True)

    directory_source = commit_evidence(
        evidence,
        TENANT,
        source="jagadamba-qa-erp-directory",
        item="workspace",
        content="Approved fixture workspaces are erp-invoices and invoice-reports.",
    )

    def authorized_source(principal, reference):
        source = evidence.get(TENANT, EvidenceId(reference.source_reference), principal)
        return source is not None and source.stable_payload_digest == reference.source_version

    def candidates(principal):
        if principal not in workflow_principals:
            return ()
        return tuple(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key=name,
                    connection_id=CompanyWorkInstallation.connection_id,
                    native_kind="workspace",
                    native_id=resource,
                    canonical_id=str(company_id),
                    source_reference=str(directory_source.evidence_id),
                    source_version=directory_source.stable_payload_digest,
                    access=directory_source.candidate.access,
                ),
                aliases=(name,),
            )
            for name, resource in (
                ("ERP invoices", ERP_RESOURCE),
                ("Invoice reports", REPORTS_RESOURCE),
            )
        )

    def authority(principal, _command):
        if principal not in workflow_principals:
            return None
        return PreparationAuthority(
            "jagadamba-qa-invoice",
            1,
            INVOICE_TOOLS,
            RESOURCES,
            12,
            20,
            FIXTURE_CLOCK + timedelta(hours=2),
        )

    def context(principal):
        return {
            "actor_object_id": str(
                actors[next(role for role, person in principals.items() if person == principal)]
            ),
            "provider_object_id": str(company_id),
            "workspace_ids": sorted(RESOURCES),
        }

    host = CompanyWorkInstallation(
        connect,
        tenant_id=TENANT,
        model=models.work,
        workspaces=workspaces,
        authority=authority,
        references=NativeSlotResolver(candidates=candidates, current=authorized_source),
        reference_authorized=authorized_source,
        authorize_binding=lambda principal, _binding: principal in workflow_principals,
        can_manage=lambda principal, tenant: principal == owner and tenant == TENANT,
        context=context,
        modules=(invoice_bindings,),
        clock=clock,
        workflow_authoring_policy=WorkflowAuthoringPolicy(
            policy_id="jagadamba-qa-authoring",
            version=1,
            provider_object_id=str(company_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(owner.principal_id),
                    actor_object_id=str(actors["operator"]),
                    rights=("author", "use", "promote"),
                ),
                WorkflowOperator(
                    principal_id=str(principals["use-only"].principal_id),
                    actor_object_id=str(actors["use-only"]),
                    rights=("use",),
                ),
            ),
            tools=INVOICE_TOOLS,
            resource_ids=RESOURCES,
            profiles=(REPORT_PROFILE,),
            max_model_calls=12,
            max_repairs=2,
            expires_at=FIXTURE_CLOCK + timedelta(hours=2),
        ),
        workflow_authoring_model=models.author,
    )
    runtime = compose_runtime(
        connect,
        models.ask,
        clock=clock,
        company_work_installation=host,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli" if mode == "real" else "scripted",
            model_version=f"{MODEL}:{REASONING_EFFORT}" if mode == "real" else "jagadamba-qa",
        ),
        scientific_learning_model=NoModel(),
        identity_model=NoModel(),
        goal_declaration_authorizer=(
            lambda principal, actor: (
                GoalDeclarationGrant(actor_object_id=actors["operator"])
                if principal == owner and actor == actors["operator"]
                else None
            )
        )
        if shared_ask
        else None,
        goal_gap_reader_authorizer=(lambda p, _goal: p == owner) if shared_ask else None,
        goal_graph_reader_authorizer=(lambda p, _goal: p == owner) if shared_ask else None,
        capability_operation_authorizer=lambda principal, provider: (
            CapabilityOperationGrant(actor_object_id=actors["operator"])
            if principal == owner and provider == company_id
            else None
        ),
        capability_operation_learning_principal=owner,
        demonstration_authorizer=lambda principal, provider: (
            GoalDeclarationGrant(actor_object_id=actors["operator"])
            if principal == owner and provider == company_id
            else None
        ),
    )
    connection = ToolConnection(
        connection_id=host.connection_id,
        tenant_id=TENANT,
        provider="local_workspace",
        actor_id=str(owner.principal_id),
        generation=1,
    )
    host.authority.put_connection(owner, connection)
    bindings = {binding.ref: binding for binding in host.bindings}
    for role, principal in principals.items():
        for tool, resources in _scope_for(role).items():
            if (
                shared_ask
                and role in {"operator", "importer"}
                and tool.tool_id
                in {
                    "artifact.preview",
                    "artifact.index",
                }
            ):
                resources = resources | {ANALYTICS_RESOURCE}
            host.authority.put_grant(
                owner,
                ToolGrant(
                    grant_id=f"jagadamba-qa:{role}:{tool.tool_id}",
                    issuer_id=owner.principal_id,
                    tenant_id=TENANT,
                    principal_id=principal.principal_id,
                    tool=tool,
                    connection_id=host.connection_id,
                    connection_generation=1,
                    effect=bindings[tool].effect,
                    resource_ids=resources,
                    valid_until=FIXTURE_CLOCK + timedelta(hours=2),
                ),
                expected=None,
            )
    roles = [
        (
            role,
            GoalHostPolicy(
                principal=principals[role],
                company_name=COMPANY_NAME,
                actor_object_id=actors[role],
                capability_provider_object_id=company_id if role == "operator" else None,
                product_goal_owner_object_ids=frozenset({actors["operator"]})
                if shared_ask and role == "operator"
                else frozenset(),
            ),
            runtime,
        )
        for role in ROLES
    ]
    if shared_ask:
        runtime.goal_declarations.create(
            owner,
            CreateGoalRequest(
                command_id="shared-ask-receiving-goal",
                owner_object_id=actors["operator"],
                desired_state=SHARED_GOAL,
            ),
        )
    return runtime, host, roles, company_id
