"""Isolated signed Jagadamba profile. Provision resources and employees, never procedures."""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, RuntimeApplication
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_questions import StaffChannel, StaffQuestions
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.connectors.operations.workflow_records import (
    MEASURE_RECORDS,
    RECORDS_CHECK,
    RECORDS_REPORT,
    REPORTS_RESOURCE,
    VERIFY_RECORDS,
)
from fyralis.evidence import EvidenceLedger
from fyralis.execution.workflow_authoring import TrustedVerificationProfile
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.artifacts import ArtifactUpload
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import ArtifactRef, PostgresToolAuthority, ToolConnection, ToolGrant, ToolRef
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.company_work_preview import (
    LocalWorkConfig,
    LocalWorkspace,
    NativeReferenceMapping,
    ReviewedCompanyWork,
)
from scripts.serve_company_preview import NoModel, compose_company_profile, preview_host
from scripts.serve_company_work_team import validate_jagadamba_roster
from tests.retrieval.conftest import commit_evidence
from tests.support.app_identity_ingestion import NoModel as NoIdentityModel

TENANT = TenantId("synthetic-staff-workflows")
IMPORTER = "source-importer"
ORIGIN = "http://127.0.0.1:5279"
INDEX, PREVIEW, HEAD, TABLE, SEND, READ, UPLOAD = (
    ToolRef(tool_id=name, version=1)
    for name in (
        "artifact.index",
        "artifact.preview",
        "artifact.head",
        "table.inspect",
        "staff.question.send",
        "staff.question.read",
        "artifact.upload",
    )
)
RECORD_PROFILES = (
    TrustedVerificationProfile(
        profile_id="record-report",
        tool=VERIFY_RECORDS,
        pointer="/valid",
        semantics="Read the originals and verify the contents and sources of the saved report.",
    ),
    TrustedVerificationProfile(
        profile_id="record-condition",
        tool=VERIFY_RECORDS,
        pointer="/met",
        semantics="Require a verified report where every selected key meets the rule.",
    ),
)


@dataclass
class StaffWorkflowHost:
    runtime: RuntimeApplication
    work: CompanyWorkInstallation
    mailbox: StaffQuestions
    principals: dict[str, PrincipalContext]
    policies: dict[str, GoalHostPolicy]
    sources: tuple[str, ...]
    web: Path
    owner: str
    reviewed: ReviewedCompanyWork
    case_planner: object | None = None

    def source_payload(self, resource_id, artifact_id, rows, expected_revision=None):
        if resource_id not in self.sources:
            raise ValueError("Choose an admitted synthetic source")
        raw = write_table(rows, CSV)
        command = hashlib.sha256(
            json.dumps(
                [resource_id, artifact_id, expected_revision, hashlib.sha256(raw).hexdigest()]
            ).encode()
        ).hexdigest()
        return ArtifactUpload(
            command_id=command,
            resource_id=resource_id,
            artifact_id=artifact_id,
            media_type=CSV,
            data_base64=base64.b64encode(raw).decode(),
            expected_revision=expected_revision,
        )

    def source(self, resource_id, artifact_id, rows, expected_revision=None) -> ArtifactRef:
        """Import source evidence through the native dispatcher."""
        payload = self.source_payload(resource_id, artifact_id, rows, expected_revision)
        return self.work.upload(
            self.principals[IMPORTER], payload, base64.b64decode(payload.data_base64)
        )

    async def session(
        self,
        role,
        *,
        shaurya_workspace: bool = False,
        analytics_access=None,
        workflow_analytics_scopes=None,
        runtime=None,
        importer_setups=None,
        shaurya_follow_up_issuer: bool = False,
        company_ask_reader: bool = False,
    ):
        secret = SecretStr("synthetic-staff-testing-credential-only-" + role)
        policy = self.policies[role]
        browser = ProductGoalBrowserHttpApp(
            runtime or self.runtime,
            policy=policy,
            bearer_secret=secret,
            origin=ORIGIN,
            secure_cookie=False,
            require_session_context=True,
            shaurya_workspace=shaurya_workspace,
            shaurya_follow_up_issuer=shaurya_follow_up_issuer,
            analytics_access=analytics_access,
            workflow_analytics_scopes=workflow_analytics_scopes,
            importer_setups=importer_setups,
            operation_availability={
                "ask": role == self.owner or company_ask_reader,
                "goal_create": False,
                "goal_revise": False,
            },
            staff_questions=self.mailbox if role in self.mailbox.members else None,
            **({"case_planner": self.case_planner} if self.case_planner is not None else {}),
        )
        app = preview_host(
            browser,
            self.web,
            work_writes=True,
            analytics_writes=analytics_access is not None,
            human_report_writes=bool(policy.human_report_owner_object_ids),
        )
        headers = [
            (b"origin", ORIGIN.encode()),
            (b"authorization", f"Bearer {secret.get_secret_value()}".encode()),
        ]

        async def request(method, path, body=None, *, status=200, raw=False):
            parts = urlsplit(path)
            events = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode()}

            async def send(event):
                events.append(event)

            await app(
                {
                    "type": "http",
                    "method": method,
                    "path": parts.path,
                    "headers": [*headers, (b"content-type", b"application/json")]
                    if body is not None
                    else headers,
                    "query_string": parts.query.encode(),
                },
                receive,
                send,
            )
            expected = (status,) if isinstance(status, int) else status
            assert events[0]["status"] in expected, (
                method,
                path,
                events[0]["status"],
                events[1]["body"],
            )
            content = events[1]["body"]
            return content if raw else json.loads(content), dict(events[0]["headers"])

        data, cookies = await request("POST", "/api/session", status=201)
        headers.pop()
        headers.extend(
            [
                (b"cookie", cookies[b"set-cookie"].split(b";", 1)[0]),
                (b"x-fyralis-csrf", data["csrf_token"].encode()),
                (b"x-fyralis-session-context", data["session_context"].encode()),
            ]
        )
        return request


def mount_staff_workflow_host(
    connect,
    directory: Path,
    *,
    clock,
    ask_model,
    work_model,
    author_model,
    sources: tuple[str, ...],
    staff: tuple[str, ...],
    owner="operator",
    company_name="Jagadamba Steel",
    staff_channel: StaffChannel = "simulated_whatsapp",
    staff_display_names: dict[str, str] | None = None,
    case_planner=None,
    staff_workflow_presets: dict[str, StaffPresetInputs] | None = None,
    semantic_config: SemanticExecutionConfig | None = None,
    learning_model=None,
    runtime_settings=None,
    workflow_evidence_readers: tuple[str, ...] = (),
    workflow_workspace_readers: tuple[str, ...] = (),
    human_reporters: tuple[str, ...] = (),
    understanding_readers: tuple[str, ...] = (),
    human_intake_model=None,
    human_processing_gate=None,
    human_processing_authorized: bool = False,
    owner_compartments: frozenset[str] = frozenset(),
    staff_compartments: frozenset[str] = frozenset(),
    field_observations_authorized: bool = False,
) -> StaffWorkflowHost:
    """Compose the same reviewed team host over a fresh or persisted synthetic installation."""
    if not sources or not staff or IMPORTER in (*staff, owner) or REPORTS_RESOURCE in sources:
        raise ValueError(
            "Provide source workspaces and simulated employees distinct from reserved roles"
        )
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    expiry_file = directory / "policy-expires"
    if not expiry_file.exists():
        expiry_file.write_text((clock.now() + timedelta(days=90)).isoformat())
    deadline = datetime.fromisoformat(expiry_file.read_text())
    members = frozenset((owner, *staff))
    learning_team = frozenset((*human_reporters, *understanding_readers))
    if not learning_team <= members:
        raise ValueError("Human learning profiles must belong to the synthetic team")
    mailbox = StaffQuestions(
        connect,
        str(TENANT),
        members,
        channel=staff_channel,
        display_names=staff_display_names,
        clock=clock,
        audience_compartments={name: staff_compartments for name in staff},
    )
    principals = {
        name: PrincipalContext(
            tenant_id=TENANT,
            principal_id=PrincipalId(name),
            policy_version=1,
            compartments=(
                frozenset({"synthetic-human-learning"}) if name in learning_team else frozenset()
            )
            | (owner_compartments if name == owner else frozenset())
            | (staff_compartments if name in staff else frozenset()),
        )
        for name in (*sorted(members), IMPORTER)
    }
    issuer = principals[IMPORTER]
    evidence = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, evidence, clock=clock)

    def register(name, kind):
        return registry.register(
            RegisterObjectRequest(tenant_id=TENANT, kind=kind, canonical_name=name),
            "staff-directory:" + name,
        ).object

    company = register(company_name, ObjectKind.ORGANIZATION)
    actors = {name: register("Employee " + name, ObjectKind.PERSON) for name in principals}
    policies = {
        name: GoalHostPolicy(
            principal=p,
            actor_object_id=actors[name].object_id,
            capability_provider_object_id=company.object_id if name == owner else None,
            company_name=company.canonical_name,
            human_report_owner_object_ids=frozenset({company.object_id})
            if name in human_reporters
            else frozenset(),
            field_observation_owner_object_ids=(
                frozenset({company.object_id})
                if name == owner and field_observations_authorized
                else frozenset()
            ),
            product_goal_owner_object_ids=frozenset({company.object_id})
            if name in understanding_readers
            else frozenset(),
        )
        for name, p in principals.items()
    }
    store_resources = frozenset((*sources, REPORTS_RESOURCE))
    workspaces, mappings = [], []
    recipients = frozenset(mailbox.resource_id(name) for name in staff)
    for kind, identifier in [
        *(("workspace", r) for r in sorted(store_resources)),
        *(("staff", m) for m in staff),
    ]:
        if kind == "workspace":
            # Resource IDs may contain characters that cannot be filesystem names.
            root = directory / ("workspace-" + hashlib.sha256(identifier.encode()).hexdigest()[:20])
            root.mkdir(exist_ok=True)
            workspaces.append(
                LocalWorkspace(
                    resource_id=identifier,
                    root=str(root.resolve()),
                    required_compartments=owner_compartments
                    if identifier == REPORTS_RESOURCE
                    else frozenset(),
                )
            )
            obj = register(identifier + " workspace", ObjectKind.SYSTEM)
        else:
            obj = actors[identifier]
        item = commit_evidence(
            evidence,
            TENANT,
            source="reviewed-staff-directory",
            item=f"{kind}:{identifier}",
            content=obj.canonical_name,
            attributes=(
                (
                    "native_signal_type",
                    (
                        "workspace.directory.entry"
                        if kind == "workspace"
                        else "staff_role_directory.document.responsibilities"
                    ),
                ),
            ),
        )
        mention = Mention(text=obj.canonical_name, start=0, end=len(obj.canonical_name))
        registry.bind(
            BindEvidenceRequest(
                tenant_id=TENANT,
                evidence_id=item.evidence_id,
                mention=mention,
                principal=principals[owner],
                resolver_version="reviewed-local-work-reader-v1",
            ),
            "staff-directory-map:" + str(item.evidence_id),
        )
        mappings.append(
            NativeReferenceMapping(
                key=obj.canonical_name,
                native_kind=kind,
                native_id=identifier,
                canonical_id=obj.object_id,
                evidence_id=item.evidence_id,
                payload_digest=item.stable_payload_digest,
                mention=mention,
            )
        )
        if kind == "staff":
            mappings.append(
                NativeReferenceMapping(
                    key=(
                        f"Web inbox for {identifier}"
                        if staff_channel == "web"
                        else f"Simulated WhatsApp for {identifier}"
                    ),
                    native_kind="staff_channel",
                    native_id=mailbox.resource_id(identifier),
                    canonical_id=obj.object_id,
                    evidence_id=item.evidence_id,
                    payload_digest=item.stable_payload_digest,
                    mention=mention,
                )
            )
    tools = (
        RECORDS_CHECK,
        RECORDS_REPORT,
        VERIFY_RECORDS,
        MEASURE_RECORDS,
        INDEX,
        PREVIEW,
        HEAD,
        TABLE,
        SEND,
        READ,
    )
    config = LocalWorkConfig(
        policy_id="staff-records",
        policy_version=1,
        deadline=deadline,
        max_model_calls=12,
        max_tool_calls=48,
        tools=tools,
        workflow_record_sources=tuple(sources),
        simulated_staff_recipients=staff if staff_channel == "simulated_whatsapp" else (),
        web_staff_recipients=staff if staff_channel == "web" else (),
        references=tuple(mappings),
        workspaces=tuple(workspaces),
        staff_workflow_presets=staff_workflow_presets or {},
        workflow_evidence_readers=frozenset(workflow_evidence_readers),
        workflow_workspace_readers=frozenset(workflow_workspace_readers),
        workflow_authoring=WorkflowAuthoringPolicy(
            policy_id="staff-authoring",
            version=1,
            provider_object_id=str(company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=owner,
                    actor_object_id=str(actors[owner].object_id),
                    rights=("author", "use", "promote"),
                ),
            ),
            tools=tools,
            resource_ids=store_resources | recipients,
            profiles=RECORD_PROFILES,
            expires_at=deadline,
            max_model_calls=12,
        ),
    )
    roster = CompanyOperators(
        operators=tuple(
            CompanyOperator(
                policy=policy,
                secret_file=Path("unused"),
                simulated_staff_questions=name in members and staff_channel == "simulated_whatsapp",
                web_staff_questions=name in members and staff_channel == "web",
            )
            for name, policy in policies.items()
        )
    )
    validate_jagadamba_roster(roster, [config if name == owner else None for name in principals])
    reviewed = ReviewedCompanyWork(
        connect,
        config,
        policies[owner],
        work_model,
        clock=clock,
        workflow_authoring_model=author_model,
        staff_questions=mailbox,
        invoice_tools=True,
    )
    semantic_config = semantic_config or SemanticExecutionConfig(
        provider_id="synthetic-staff", model_version="staff-teaching-v1"
    )

    def team_inquiry_authorizer(p, scope):
        policy = policies.get(str(p.principal_id))
        return policy.human_inquiry_authorizer(p, scope) if policy is not None else None

    runtime = compose_company_profile(
        connect,
        ask_model,
        policies[owner],
        reviewed_work=reviewed,
        semantic_config=semantic_config,
        goal_gap_config=semantic_config,
        learning_principal=principals[owner],
        scientific_learning_model=learning_model if learning_model is not None else NoModel(),
        identity_model=NoIdentityModel(),
        runtime_settings=runtime_settings,
        human_inquiry_authorizer=team_inquiry_authorizer if human_reporters else None,
        human_intake_model=human_intake_model,
        human_processing_gate=human_processing_gate,
        human_processing_authorized=human_processing_authorized,
        human_processing_owner_object_ids=frozenset({company.object_id})
        if human_processing_authorized
        else None,
    )
    work = reviewed.installation
    control = PostgresToolAuthority(
        connect,
        can_manage=lambda p, t: p == issuer and t == TENANT,
        publication_fence=work.authority.publication_fence,
    )
    connection = ToolConnection(
        connection_id=work.connection_id,
        tenant_id=TENANT,
        provider="local_workspace",
        actor_id=IMPORTER,
        generation=1,
    )
    control.put_connection(issuer, connection)
    effects = {binding.ref: binding.effect for binding in work.bindings}
    source_resources = frozenset(sources)
    grants = {
        owner: {
            INDEX: store_resources,
            PREVIEW: store_resources,
            HEAD: store_resources,
            TABLE: store_resources,
            RECORDS_CHECK: source_resources,
            MEASURE_RECORDS: source_resources,
            RECORDS_REPORT: store_resources,
            VERIFY_RECORDS: store_resources,
            SEND: recipients,
            READ: recipients,
        },
        IMPORTER: {INDEX: source_resources, PREVIEW: source_resources, UPLOAD: source_resources},
    }
    for name, scopes in grants.items():
        for tool, resources in scopes.items():
            grant = ToolGrant(
                grant_id=f"staff:{name}:{tool.tool_id}",
                issuer_id=issuer.principal_id,
                principal_id=principals[name].principal_id,
                tenant_id=TENANT,
                tool=tool,
                connection_id=connection.connection_id,
                connection_generation=1,
                effect=effects[tool],
                resource_ids=resources,
                valid_until=deadline,
            )
            if control.grant(principals[name], tool) is None:
                control.put_grant(issuer, grant, expected=None)
    return StaffWorkflowHost(
        runtime,
        work,
        mailbox,
        principals,
        policies,
        tuple(sources),
        directory,
        owner,
        reviewed,
        case_planner,
    )
