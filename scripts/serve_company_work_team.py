"""Explicitly enabled team profile over the existing roster, native host and shared allowance."""

import argparse
import hashlib
import json
from pathlib import Path

from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)

import uvicorn

from fyralis.app.staff_collections_evidence import STAFF_COLLECTIONS_SOURCE
from fyralis.app.staff_preset_runtime import PresetSource
from fyralis.app.staff_workflow_evidence import STAFF_WORKFLOW_RECORD_SOURCE
from fyralis.foundation import PostgresSessionLocks, PrincipalContext, PrincipalId, SourceInstanceId
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.tools import ToolRef
from scripts.browser_origin import https_origin
from scripts.company_host_config import CompanyOperators, read_operators, validate_operator_records
from scripts.company_release import verify_release
from scripts.company_work_preview import (
    FiniteWorkLoop,
    LocalWorkConfig,
    ReviewedCompanyWork,
    read_work_config,
)
from scripts.serve_company_preview import (
    AskCalls,
    NoModel,
    assert_preview_schema,
    compose_company_profile,
    open_company_pools,
    preview_host,
)
from scripts.work_system_gate import ROOT, config_digest, require_work_proof


def workflow_read_owners(roster, configs):
    """Resolve explicit reader grants to the reviewed installation that owns them."""
    members = {str(op.policy.principal.principal_id): op for op in roster.operators}
    owners = {}
    for operator, config in zip(roster.operators, configs, strict=True):
        if not config:
            continue
        owner = operator.policy.principal
        for reader in config.workflow_workspace_readers:
            if reader == str(owner.principal_id):
                continue
            member = members.get(reader)
            if member is None or member.policy.principal.tenant_id != owner.tenant_id:
                raise ValueError("Workflow readers must be enrolled in the same tenant")
            key = member.policy.principal.principal_id
            if owners.setdefault(key, owner.principal_id) != owner.principal_id:
                raise ValueError("A shared workflow reader needs one reviewed installation")
    return owners


def collections_workers(
    installation,
    runtime,
    policy,
    settings,
    *,
    admit,
    record,
    join_timeout,
):
    """Start the existing scoped Work and Learning consumers for one reviewed Finance owner."""
    principal = policy.principal
    company = policy.capability_provider_object_id
    if company is None or company not in policy.human_report_owner_object_ids:
        raise PermissionError("Collections Learning needs the reviewed company report owner")
    if runtime.human_inquiry_worker is None:
        raise PermissionError("Collections Learning requires the qualified signed reply worker")

    def admit_owner(actor):
        if actor != principal:
            raise PermissionError("Collections workers require the reviewed Finance owner")
        admit()

    def admit_source(actor, source):
        if source != STAFF_COLLECTIONS_SOURCE:
            raise PermissionError(
                "Collections Assimilation is limited to reviewed invoice evidence"
            )
        admit_owner(actor)

    return (
        FiniteWorkLoop(
            installation,
            principal,
            seconds=settings.lifetime_seconds,
            join_timeout=join_timeout,
            document_sources=(STAFF_COLLECTIONS_SOURCE,),
            assimilation_admission=admit_source,
        ),
        PilotAutomationLoop(
            runtime,
            principal,
            settings,
            authorized=True,
            record=record,
            learning_owner_object_id=company,
            learning_admission=admit_owner,
        ),
    )


def workflow_knowledge_principals(
    roster: CompanyOperators, configs: list[LocalWorkConfig | None]
) -> dict[PrincipalId, PrincipalContext]:
    """Resolve a reviewed team's catalog scope from its pinned roster."""
    requested = roster.workflow_knowledge_principal
    if requested is None:
        return {}
    for operator, config in zip(roster.operators, configs, strict=True):
        principal = operator.policy.principal
        if str(principal.principal_id) != requested:
            continue
        authoring = config.workflow_authoring if config else None
        if authoring and any(
            scoped.principal_id == requested
            and "promote" in scoped.rights
            and scoped.actor_object_id == str(operator.policy.actor_object_id)
            for scoped in authoring.operators
        ):
            return {
                member.policy.principal.principal_id: principal
                for member, reviewed in zip(roster.operators, configs, strict=True)
                if reviewed is not None
                and reviewed.workflow_authoring is not None
                and reviewed.workflow_authoring.provider_object_id == authoring.provider_object_id
                and member.policy.principal.tenant_id == principal.tenant_id
                and member.policy.principal.compartments == principal.compartments
            }
        break
    raise ValueError("The team workflow catalog needs an exact reviewed publishing operator")


def workflow_importer_setups(
    roster: CompanyOperators, configs: list[LocalWorkConfig | None]
) -> dict[PrincipalId, dict[str, dict[str, PresetSource]]]:
    """Give named importers only the reviewed source locations from their tenant."""
    supported: dict[tuple[str, str], dict[str, PresetSource] | None] = {}
    for operator, config in zip(roster.operators, configs, strict=True):
        if config is None:
            continue
        for kind, preset in config.staff_workflow_presets.items():
            key = (operator.policy.principal.tenant_id, kind)
            if supported.setdefault(key, preset.sources) != preset.sources:
                # The same preset may be installed under distinct departments.
                # This short selector cannot unambiguously pick an import destination.
                supported[key] = None
    result = {}
    for operator, config in zip(roster.operators, configs, strict=True):
        if not operator.workflow_setup_imports:
            if config and config.workflow_import_only:
                raise ValueError(
                    "Every import-only profile needs approved workflow source workspaces"
                )
            continue
        principal = operator.policy.principal
        selected = {}
        mounted = {w.resource_id for w in config.workspaces} if config else set()
        for kind in operator.workflow_setup_imports:
            sources = supported.get((principal.tenant_id, kind))
            if not sources:
                raise ValueError("Select one unambiguous configured workflow for each importer")
            required = {source.resource_id for source in sources.values()}
            if not config or not config.workflow_import_only or not required <= mounted:
                raise ValueError("Mount the exact reviewed source workspaces for each importer")
            selected[kind] = sources
        result[principal.principal_id] = selected
    return result


def validate_jagadamba_roster(
    roster: CompanyOperators, configs: list[LocalWorkConfig | None]
) -> None:
    from fyralis.connectors.operations.jagadamba_invoice import (
        ERP_RESOURCE,
        INSPECT_INVOICE,
        REPORT_INVOICE,
        REPORTS_RESOURCE,
        VERIFY_INVOICE,
    )
    from fyralis.connectors.operations.jagadamba_review import REVIEW_INVOICE_MEDIA

    importer_setups = workflow_importer_setups(roster, configs)
    invoice_tools = {INSPECT_INVOICE, REPORT_INVOICE, VERIFY_INVOICE, REVIEW_INVOICE_MEDIA}
    invoice_resources = {ERP_RESOURCE, REPORTS_RESOURCE}
    staff = {
        (
            str(op.policy.principal.tenant_id),
            str(op.policy.principal.principal_id),
            op.staff_channel,
        )
        for op in roster.operators
        if op.staff_channel
    }
    principals = {
        (op.policy.principal.tenant_id, str(op.policy.principal.principal_id))
        for op in roster.operators
    }
    for operator, config in zip(roster.operators, configs, strict=True):
        if config and any(
            (operator.policy.principal.tenant_id, reader) not in principals
            for reader in config.workflow_evidence_readers
        ):
            raise ValueError("Workflow evidence readers must be named in the same tenant roster")
    # Pin each reviewed identity to one root and access label across operators.
    roots_by_resource: dict[str, tuple[Path, frozenset[str]]] = {}
    record_sources = {r for config in configs if config for r in config.workflow_record_sources}
    if record_sources & invoice_resources or any(
        r.startswith(("staff-sim:", "staff-web:")) for r in record_sources
    ):
        raise ValueError("Record source identities must be separate from invoice and staff IDs")
    analytics_roots = {}
    work_roots = {
        Path(workspace.root).resolve()
        for config in configs
        if config is not None
        for workspace in config.workspaces
    }
    for operator, config in zip(roster.operators, configs, strict=True):
        domains = set()
        for workspace in operator.analytics_workspaces:
            root = workspace.root
            if workspace.domain in domains or not root.is_absolute() or root.is_symlink():
                raise ValueError("Use one absolute analytics workspace per reviewed domain")
            domains.add(workspace.domain)
            root = root.resolve(strict=True)
            if not root.is_dir() or any(
                root == other or root in other.parents or other in root.parents
                for other in work_roots
            ):
                raise ValueError("Analytics workspaces must be separate from Work storage")
            pin = (root, workspace.required_compartments)
            if analytics_roots.setdefault(workspace.domain, pin) != pin:
                raise ValueError("A domain must use the same reviewed storage across operators")
        if operator.invoice_review and operator.invoice_access is None:
            raise ValueError("Media review requires a signed invoice role")
        if operator.invoice_access is not None and config is None:
            raise ValueError("The invoice role requires a reviewed native workspace configuration")
        if operator.whatsapp_text_report_profile is not None and config is None:
            raise ValueError("WhatsApp text reporting requires a reviewed intake configuration")
        if operator.policy.declaration_owner_object_ids:
            raise ValueError("Jagadamba does not authorize Goal declarations")
        if config is None:
            continue
        admitted_tools = set(invoice_tools)
        admitted_resources = set(invoice_resources)
        assigned_imports = importer_setups.get(operator.policy.principal.principal_id, {})
        if assigned_imports:
            admitted_resources.update(
                source.resource_id
                for sources in assigned_imports.values()
                for source in sources.values()
            )
            admitted_tools.update(
                ToolRef(tool_id=name, version=1)
                for name in (
                    "artifact.upload",
                    "artifact.head",
                    "artifact.preview",
                    "artifact.index",
                )
            )
        if config.workflow_record_sources:
            admitted_tools.update(
                ToolRef(tool_id=name, version=1)
                for name in (
                    "records.check",
                    "records.measure",
                    "records.report",
                    "records.verify",
                    "table.inspect",
                    "artifact.index",
                    "artifact.preview",
                    "artifact.head",
                )
            )
            admitted_resources.update((*config.workflow_record_sources, "workflow-reports"))
        if config.staff_recipients:
            if operator.staff_channel != config.staff_channel or any(
                (str(operator.policy.principal.tenant_id), recipient, config.staff_channel)
                not in staff
                for recipient in config.staff_recipients
            ):
                raise ValueError(
                    "Each sender and recipient must opt into the same staff channel on this roster"
                )
            admitted_tools.update(
                ToolRef(tool_id=name, version=1)
                for name in ("staff.question.send", "staff.question.read")
            )
        if record_sources:
            for workspace in config.workspaces:
                root = Path(workspace.root)
                if not root.is_absolute() or root.is_symlink() or not root.is_dir():
                    raise ValueError("Reviewed Work resources require absolute existing roots")
                pin = (root.resolve(strict=True), workspace.required_compartments)
                if roots_by_resource.setdefault(workspace.resource_id, pin) != pin:
                    raise ValueError("A Work resource must use the same storage across operators")
        if (
            config.goal_completion_scope
            or config.gap_binding
            or config.operational_accounts
            or config.reply_poll_seconds
            or config.checkout_root
            or (config.workflow_qualifications and not config.workflow_record_sources)
            or config.maintained_reconciliations
            or not set(config.tools) <= admitted_tools
            or any(
                workspace.resource_id not in admitted_resources or workspace.repository_root
                for workspace in config.workspaces
            )
        ):
            raise ValueError("Jagadamba Work is limited to the reviewed ERP and report tools")
        if operator.invoice_review and not {
            REVIEW_INVOICE_MEDIA,
            REPORT_INVOICE,
            VERIFY_INVOICE,
        } <= set(config.tools):
            raise ValueError("Finance reconciliation requires all three reviewed Work tools")
    roots = [path for path, _ in roots_by_resource.values()]
    if len(set(roots)) != len(roots) or any(
        path in other.parents for path in roots for other in roots if path != other
    ):
        raise ValueError("Work resources must have separate, non-overlapping storage")
    roots = [path for path, _ in analytics_roots.values()]
    if len(set(roots)) != len(roots) or any(
        path in other.parents for path in roots for other in roots if path != other
    ):
        raise ValueError("Analytics domains require separate workspace roots")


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
    parser.add_argument("--collections-learning-operator")
    parser.add_argument("--collections-human-proof", type=Path)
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
    if args.static_root.resolve() != ROOT / "plugins/web/client/dist":
        parser.error("Enabled Work must use the exact source-qualified frontend build")
    release = None
    if args.release_manifest is not None:
        release = verify_release(args.release_manifest, static_root=args.static_root)
        if release.work_qualification is None:
            parser.error("Enabled Work requires a release prepared with --work")
    elif (ROOT / "release.json").exists():
        parser.error("Installed Work requires its --release-manifest")
    jagadamba = release is not None and release.profile == "jagadamba"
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
    if jagadamba:
        validate_jagadamba_roster(roster, configurations)
    elif any(
        operator.invoice_access is not None
        or operator.invoice_review
        or operator.whatsapp_text_report_profile is not None
        or operator.analytics_workspaces
        or operator.staff_channel
        or operator.workflow_setup_imports
        or (config and (config.workflow_record_sources or config.staff_recipients))
        for operator, config in zip(roster.operators, configurations, strict=True)
    ):
        parser.error("Jagadamba staff and invoice roles require the installed Jagadamba profile")
    commitment_profiles = tuple(
        (operator, config)
        for operator, config in zip(roster.operators, configurations, strict=True)
        if operator.commitment_name is not None or operator.commitment_lead
    )
    if commitment_profiles and (
        not jagadamba
        or not any(operator.commitment_lead for operator, _ in commitment_profiles)
        or any(
            not operator.commitment_name or (operator.commitment_lead and config is None)
            for operator, config in commitment_profiles
        )
    ):
        parser.error(
            "Meeting tracking requires a Jagadamba roster, named members and a reviewed lead"
        )
    importer_setups = workflow_importer_setups(roster, configurations)
    knowledge_principals = workflow_knowledge_principals(roster, configurations)
    read_owners = workflow_read_owners(roster, configurations) if roster.shaurya_workspace else {}
    collection_operator = args.collections_learning_operator
    collection_gate = None
    automation = None
    if collection_operator is not None or args.collections_human_proof is not None:
        if (
            not jagadamba
            or not roster.shaurya_workspace
            or args.worker_seconds is None
            or not collection_operator
            or args.collections_human_proof is None
        ):
            parser.error(
                "Enable Collections with a named Finance operator, finite window and reply proof"
            )
        selected = [
            (operator.policy, config)
            for operator, config in zip(roster.operators, configurations, strict=True)
            if str(operator.policy.principal.principal_id) == collection_operator
        ]
        if len(selected) != 1:
            parser.error("Collections Learning requires one reviewed Finance operator")
        policy, config = selected[0]
        if (
            config is None
            or config.workflow_import_only
            or set(config.staff_workflow_presets) != {"collections"}
            or policy.capability_provider_object_id not in policy.human_report_owner_object_ids
        ):
            parser.error(
                "Use an enabled Collections-only Work profile with a reviewed report owner"
            )
        collection_gate = HumanInquiryDispatchGate(
            args.collections_human_proof.resolve(strict=True),
            ROOT,
            installed=release is not None,
        )
        automation = AutomationSettings(
            enabled=True,
            learning_every_batches=1,
            run_work=False,
            poll_seconds=15,
            lifetime_seconds=args.worker_seconds,
        )

    def guard() -> None:
        if collection_gate is not None:
            collection_gate()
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
    if automation is not None:
        settings["collections"] = {
            "principal": collection_operator,
            "human_proof_sha256": config_digest(collection_gate.proof),
            "automation": automation.model_dump(mode="json"),
        }
    if release is not None:
        settings["release_id"] = release.release_id
        settings["release_manifest_sha256"] = config_digest(args.release_manifest)
    if args.resume and json.loads((args.receipts / "host.json").read_bytes()) != settings:
        parser.error(
            "Restart must preserve the exact host, identities, model and original allowance"
        )
    pool, lock_pool = open_company_pools(args.database, "fyralis-enabled-work-team")
    session_locks = PostgresSessionLocks(lock_pool.connection)
    calls = model = None
    workers = []
    try:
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
        commitments = None
        if commitment_profiles:
            from fyralis.app.commitment_tracking import CommitmentMember, CommitmentTracking
            from fyralis.app.whatsapp_gateway_runtime import (
                compose_environment_whatsapp_intake_review_v1,
            )

            tenant = commitment_profiles[0][0].policy.principal.tenant_id
            intake = compose_environment_whatsapp_intake_review_v1(
                str(tenant), lambda _p, _key: False
            )
            members = tuple(
                CommitmentMember(
                    principal_id=str(operator.policy.principal.principal_id),
                    name=operator.commitment_name,
                    lead=operator.commitment_lead,
                )
                for operator, _ in commitment_profiles
            )
            commitments = CommitmentTracking(
                pool.connection,
                tenant,
                intake,
                members,
                model.draft_meeting_commitments,
                locks=session_locks,
            )
        from fyralis.app.staff_questions import StaffQuestions

        mailboxes = {}
        for channel in ("web", "simulated_whatsapp"):
            members = frozenset(
                str(op.policy.principal.principal_id)
                for op in roster.operators
                if op.staff_channel == channel
            )
            if members:
                mailboxes[channel] = StaffQuestions(
                    pool.connection,
                    args.tenant,
                    members,
                    channel=channel,
                    display_names=roster.staff_display_names() if channel == "web" else None,
                )
        profiles = []
        shared_cases = {}
        # Every reader has its own session and runtime. Mount only the owner's case
        # read service under that reader's normal source and original-row gates.
        ordered = sorted(
            zip(operators, configurations, strict=True),
            key=lambda item: item[0][0].policy.principal.principal_id in read_owners,
        )
        for (operator, secret), reviewed_config in ordered:
            policy = operator.policy
            staff_questions = mailboxes.get(operator.staff_channel)
            review_requested = False
            if jagadamba and reviewed_config is not None:
                from fyralis.connectors.operations.jagadamba_review import REVIEW_INVOICE_MEDIA

                review_requested = (
                    operator.invoice_review or REVIEW_INVOICE_MEDIA in reviewed_config.tools
                )
            source_map = importer_setups.get(policy.principal.principal_id, {})
            allowed_uploads = frozenset(
                (source.resource_id, source.artifact_id)
                for originals in source_map.values()
                for source in originals.values()
            )
            run_enabled = reviewed_config is not None and not reviewed_config.workflow_import_only
            reviewed = (
                ReviewedCompanyWork(
                    pool.connection,
                    reviewed_config,
                    policy,
                    CodexWorkModel(model_config, runner=calls.invoke) if run_enabled else NoModel(),
                    import_targets=allowed_uploads or None,
                    pursuit_gate=calls.pursuit_gate,
                    workflow_authoring_model=CodexWorkflowAuthoringModel(
                        model_config, runner=calls.invoke
                    )
                    if reviewed_config.workflow_authoring
                    else None,
                    invoice_tools=jagadamba,
                    invoice_review=review_requested,
                    whatsapp_text_report_profile=operator.whatsapp_text_report_profile,
                    staff_questions=staff_questions,
                )
                if reviewed_config is not None
                else None
            )
            identifier = policy.principal.principal_id
            owner_id = read_owners.get(identifier)
            read_cases = shared_cases.get(owner_id)
            if owner_id is not None and read_cases is None:
                raise PermissionError(
                    "The reviewed shared workflow owner has no installed case reader"
                )
            run_collections = collection_operator == str(identifier) and automation is not None
            collections_options = {}
            if run_collections:
                collections_options = {
                    "scientific_learning_model": model,
                    "identity_model": model,
                    "human_intake_model": model,
                    "human_processing_gate": collection_gate,
                    "human_processing_authorized": True,
                    "human_processing_owner_object_ids": frozenset(
                        {policy.capability_provider_object_id}
                    ),
                    "runtime_settings": RuntimeSettingsService(
                        args.receipts / "collections-settings.json",
                        policy.principal.tenant_id,
                        lambda _actor: False,
                        defaults=RuntimeSettings(
                            automation=automation,
                            assimilation=AssimilationSettings(batch_size=1),
                        ),
                    ),
                }
            ask_enabled = run_enabled or read_cases is not None
            provider = "codex-cli" if ask_enabled else "disabled"
            version = f"{args.model}:{args.reasoning_effort}" if run_enabled else "disabled"
            runtime = compose_company_profile(
                pool.connection,
                model if ask_enabled else NoModel(),
                policy,
                semantic_config=SemanticExecutionConfig(
                    provider_id=provider, model_version=version
                ),
                goal_gap_config=SemanticExecutionConfig(
                    provider_id=provider, model_version=version
                ),
                reviewed_work=reviewed,
                session_locks=session_locks,
                learning_principal=knowledge_principals.get(policy.principal.principal_id),
                **collections_options,
            )
            if reviewed is not None and reviewed.installation.staff_cases is not None:
                shared_cases[identifier] = reviewed.installation.staff_cases
            reconciliation = None
            if operator.invoice_review:
                from fyralis.app.jagadamba_reconciliation import InvoiceReconciliation

                assert reviewed is not None and reviewed.invoice_review is not None
                assert reviewed_config is not None and runtime.work is not None
                review = reviewed.invoice_review
                if str(policy.principal.principal_id) not in review.reviewers:
                    raise PermissionError("The Finance operator is absent from the reviewer roster")
                reconciliation = InvoiceReconciliation(
                    runtime.work,
                    reviewed.installation.artifacts,
                    can_request=lambda p, assigned=policy.principal: p == assigned,
                    document_only=operator.invoice_review_evidence == "reviewed_document",
                    deadline=reviewed_config.deadline,
                    max_decisions=reviewed_config.max_model_calls,
                    max_tool_calls=reviewed_config.max_tool_calls,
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
                        operation_availability={
                            "ask": ask_enabled,
                            **({"goal_create": False, "goal_revise": False} if jagadamba else {}),
                        },
                        require_session_context=True,
                        shaurya_workspace=roster.shaurya_workspace,
                        shaurya_morning_brief=operator.shaurya_morning_brief,
                        shaurya_follow_up_issuer=operator.shaurya_follow_up_issuer,
                        reporting_timezone=roster.reporting_timezone,
                        workflow_analytics_scopes=operator.workflow_analytics_scopes,
                        importer_setups=importer_setups.get(policy.principal.principal_id),
                        workflow_read_cases=read_cases,
                        release_id=release.release_id if release else None,
                        invoice_access=operator.invoice_access if jagadamba else None,
                        invoice_review=reviewed.invoice_review
                        if reviewed is not None
                        and (
                            operator.invoice_review
                            or operator.whatsapp_text_report_profile is not None
                        )
                        else None,
                        invoice_reconciliation=reconciliation,
                        analytics_access={
                            workspace.domain: workspace.access
                            for workspace in operator.analytics_workspaces
                        }
                        if jagadamba
                        else None,
                        analytics_service=operator.analytics_service() if jagadamba else None,
                        commitment_tracking=commitments if operator.commitment_name else None,
                        staff_questions=staff_questions,
                    ),
                )
            )
            if run_collections:
                workers.extend(
                    collections_workers(
                        reviewed.installation,
                        runtime,
                        policy,
                        automation,
                        admit=calls.check_host_contact,
                        record=lambda state: calls.save("collections-automation.json", state),
                        join_timeout=args.timeout_seconds + 30,
                    )
                )
            elif reviewed is not None and run_enabled and args.worker_seconds is not None:
                document_sources: tuple[SourceInstanceId, ...] = ()
                if roster.shaurya_workspace:
                    presets = reviewed.config.staff_workflow_presets
                    if "collections" in presets:
                        document_sources += (STAFF_COLLECTIONS_SOURCE,)
                    if presets.keys() - {"collections"}:
                        document_sources += (STAFF_WORKFLOW_RECORD_SOURCE,)
                workers.append(
                    FiniteWorkLoop(
                        reviewed.installation,
                        policy.principal,
                        seconds=args.worker_seconds,
                        join_timeout=args.timeout_seconds + 30,
                        document_sources=document_sources,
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
                release_manifest=args.release_manifest,
                work_writes=True,
                invoice_writes=jagadamba,
                analytics_writes=jagadamba,
                human_report_writes=collection_gate is not None,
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
        lock_pool.close(timeout=0)
        pool.close(timeout=0)


if __name__ == "__main__":
    main()
