"""Thin North Mill fixtures over existing import, native assimilation and canonical stores.

This module never selects or dispatches a provider on its own. The campaign controller supplies
its charged model and owns the database, freeze, deadlines and stop decision. Oracles live outside
this fixture module and must review source meaning independently.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

from psycopg import Connection

from fyralis.app import RuntimeApplication, compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.app.source_trial import (
    TrialActorLabelV1,
    TrialCanonicalImportReceiptV2,
    TrialEntitySeedV1,
    TrialGroundingCatalogV1,
    TrialSourceImporterV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors.offline_company import (
    OfflineSourceConfigV1,
    capture_jira_csv_v1,
    capture_notion_export_v1,
    normalize_jira_csv_v1,
    normalize_notion_export_v1,
)
from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialFileCustody,
    TrialObservationSpool,
)
from fyralis.connectors.slack import (
    SlackExportReaderV1,
    SlackExportSelectionV1,
    SlackTrialLimitsV1,
    normalize_slack_capture_v1,
)
from fyralis.evidence import Evidence
from fyralis.foundation import (
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextBundle
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    GoalOperation,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from fyralis.semantic_loop.investigations import (
    InvestigationOpenEffect,
    normalize_investigation_question,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)

Connect = Callable[[], Connection[Any]]
CASES = ("L1", "L2", "L3", "L4", "L5", "L6")
AT = datetime(2026, 10, 27, 11, 10, tzinfo=UTC)
CAPABILITIES = frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL, RunCapability.SEARCH})
NAMES = {
    "company": "North Mill",
    "release_owner": "Mira Chen",
    "engineer": "Arun Rao",
    "namesake": "Arun Roy",
    "kiln": "Kiln A",
    "mill": "Mill B",
}
ACTORS = {"UMIRA": "Mira Chen", "URAO": "Arun Rao", "UROY": "Arun Roy"}
PAGE_ID = "ab1234cd-000f-8000-8533-f5d2590d27d6"
DOC_URL = "https://notion.so/" + PAGE_ID.replace("-", "")
TABLES = (
    "objects.objects",
    "objects.object_source_refs",
    "objects.evidence_binding_decisions",
    "objects.evidence_binding_objects",
    "evidence.items",
    "semantic_runs.object_local_state_effects",
    "semantic_runs.object_local_state_entry_versions",
    "semantic_runs.goal_versions",
    "semantic_runs.investigations",
    "semantic_runs.investigation_seed_evidence",
    "workflow_assimilation.batches",
)


class ForbiddenModel:
    supports_identity_selectors = True
    supports_atomic_joint_submission = True
    supports_atomic_joint_staging = True

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *args: Any, **kwargs: Any) -> NoReturn:
        self.calls += 1
        raise AssertionError("fixture/replay contacted transport")

    def identify(self, *args: Any, **kwargs: Any) -> NoReturn:
        self.calls += 1
        raise AssertionError("fixture/replay contacted model")

    def deliberate(self, *args: Any, **kwargs: Any) -> NoReturn:
        self.calls += 1
        raise AssertionError("fixture/replay contacted model")

    def propose_atomic_joint_batch(self, *args: Any, **kwargs: Any) -> NoReturn:
        self.calls += 1
        raise AssertionError("fixture/replay contacted model")

    def review_core_goal_participation(self, *args: Any, **kwargs: Any) -> NoReturn:
        self.calls += 1
        raise AssertionError("fixture/replay contacted model")


@dataclass(frozen=True)
class PreparedCase:
    case_id: str
    tenant_id: TenantId
    principal: PrincipalContext
    source_ids: tuple[EvidenceId, ...]
    objects: dict[str, ObjectId]
    goals: dict[str, str]
    inquiry_id: str | None
    config: SemanticExecutionConfig
    artifact_dir: Path
    baseline: dict[str, Any]
    fixture_sha256: str
    route_event_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "tenant_id": str(self.tenant_id),
            "principal": self.principal.model_dump(mode="json"),
            "source_ids": list(self.source_ids),
            "objects": dict(self.objects),
            "goals": self.goals,
            "inquiry_id": self.inquiry_id,
            "config": self.config.model_dump(mode="json"),
            "artifact_dir": str(self.artifact_dir),
            "baseline": self.baseline,
            "fixture_sha256": self.fixture_sha256,
            "route_event_ids": list(self.route_event_ids),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> PreparedCase:
        return cls(
            value["case_id"],
            TenantId(value["tenant_id"]),
            PrincipalContext.model_validate_json(json.dumps(value["principal"])),
            tuple(EvidenceId(x) for x in value["source_ids"]),
            {k: ObjectId(v) for k, v in value["objects"].items()},
            dict(value["goals"]),
            value["inquiry_id"],
            SemanticExecutionConfig.model_validate_json(json.dumps(value["config"])),
            Path(value["artifact_dir"]),
            value["baseline"],
            value["fixture_sha256"],
            tuple(value["route_event_ids"]),
        )


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    acknowledged: bool
    batch: dict[str, Any]
    before: dict[str, Any]
    after: dict[str, Any]
    replay_unchanged: bool
    replay_calls: int


def _required_value(row: Any) -> Any:
    if row is None:
        raise AssertionError("canonical fixture lookup returned no required row")
    return row[0]


def _json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n")


def _app(connect: Connect, model: Any, config: SemanticExecutionConfig) -> RuntimeApplication:
    return compose_runtime(
        connect,
        model,
        identity_model=model,
        belief_reconciliation_model=model,
        semantic_config=config,
        normal_write_capabilities=CAPABILITIES,
    )


def _rows(connect: Connect, tenant: TenantId) -> dict[str, Any]:
    with connect() as connection:
        return {
            table: [
                r[0]
                for r in connection.execute(
                    f"SELECT to_jsonb(t) FROM {table} t WHERE tenant_id=%s ORDER BY to_jsonb(t)::text",
                    (str(tenant),),
                ).fetchall()
            ]
            for table in TABLES
        }


def read_case(connect: Connect, prepared: PreparedCase) -> dict[str, Any]:
    """Actual canonical records, including full source text and all Goal/State history."""
    return _rows(connect, prepared.tenant_id)


def _slack(
    connect: Connect,
    tenant: TenantId,
    root: Path,
    label: str,
    messages: list[dict[str, Any]],
    *,
    channel: str = "operations",
    channel_id: str = "COPS",
) -> tuple[tuple[EvidenceId, ...], TrialCanonicalImportReceiptV2]:
    raw = root / label / "raw"
    raw.mkdir(parents=True)
    _json(raw / "channels.json", [{"id": channel_id, "name": channel, "is_private": False}])
    (raw / channel).mkdir()
    _json(raw / channel / (AT.date().isoformat() + ".json"), messages)
    selection = SlackExportSelectionV1(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("slack:north-mill"),
        connector_installation_id="north-mill-offline-slack",
        installation_generation=1,
        allowed_channel_ids=frozenset({channel_id}),
        limits=SlackTrialLimitsV1(),
    )
    custody = TrialFileCustody(root / label / "capture")
    SlackExportReaderV1(selection).capture(raw, custody)
    spool = TrialObservationSpool(root / label / "spool", custody.verify_sealed())
    normalized = normalize_slack_capture_v1(
        custody, selection, spool, export_workspace_id="TNORTHMILL"
    )
    spool.seal(skips=normalized.skip_reasons, truncations=normalized.truncation_reasons)
    catalog = TrialGroundingCatalogV1(
        actor_labels=tuple(
            TrialActorLabelV1(author_locator="slack:user:" + uid, canonical_name=name)
            for uid, name in ACTORS.items()
        ),
        entities=tuple(
            TrialEntitySeedV1(
                kind=ObjectKind.ORGANIZATION if k == "company" else ObjectKind.SYSTEM,
                canonical_name=name,
            )
            for k, name in NAMES.items()
            if k in {"company", "kiln", "mill"}
        ),
    )
    receipt = TrialSourceImporterV1(connect, clock=FrozenClock(AT)).run(
        (spool,), root / label / "import.json", grounding_catalog=catalog
    )
    with connect() as connection:
        rows = connection.execute(
            "SELECT evidence_id,source_locator,content,revision_key FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s ORDER BY evidence_sequence",
            (str(tenant), "slack:north-mill"),
        ).fetchall()
    # Canonical append order is independent of the supplied message order. Bind
    # each fixture use to its exact immutable occurrence instead of its sequence.
    wanted = tuple(
        (
            f"slack://TNORTHMILL/{channel_id}/{m['ts']}",
            str(m.get("edited", {}).get("ts", m["ts"])),
        )
        for m in messages
    )
    by_occurrence = {(row[1], row[3]): EvidenceId(row[0]) for row in rows}
    if len(set(wanted)) != len(wanted) or not set(wanted) <= by_occurrence.keys():
        raise AssertionError("fixture messages must resolve to unique exact imported occurrences")
    return tuple(by_occurrence[key] for key in wanted), receipt


def _message(
    text: str,
    ordinal: int,
    user: str = "UMIRA",
    *,
    timestamp: str | None = None,
    edited: str | None = None,
) -> dict[str, Any]:
    ts = timestamp or f"{int(AT.timestamp()) + ordinal}.000000"
    value: dict[str, Any] = {"type": "message", "user": user, "text": text, "ts": ts}
    if edited:
        value["edited"] = {"user": user, "ts": edited}
    return value


def _document_and_issue(connect: Connect, tenant: TenantId, root: Path) -> None:
    config = OfflineSourceConfigV1(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("notion:north-mill"),
        connector_installation_id="notion-offline",
    )
    archive = root / "workbook.zip"
    metadata = {
        "id": PAGE_ID,
        "properties": {"Name": {"title": [{"plain_text": "Commissioning Workbook"}]}},
        "created_time": "2026-10-01T09:00:00Z",
        "last_edited_time": "2026-10-26T10:00:00Z",
        "url": DOC_URL,
        "last_edited_by": {"id": "URAO"},
    }
    markdown = "\n".join(
        f"## Archive section {i}\nUnrelated inventory reference {i}. "
        + ("Stable unrelated workshop notes. " * 40)
        for i in range(18)
    )
    markdown += "\n## QA interlock\nJira NM-17 requires the cold interlock test to pass before Kiln A QA may start. This section does not report a test result.\n"
    markdown += "\n".join(
        f"## Appendix {i}\n" + ("Historical boilerplate. " * 60) for i in range(12)
    )
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("workbook/metadata.json", json.dumps(metadata))
        z.writestr("workbook/content-api.json", json.dumps({"markdown": markdown}))
    custody = TrialFileCustody(root / "notion-capture")
    capture_notion_export_v1(archive, custody, config)
    spool = TrialObservationSpool(root / "notion-spool", custody.verify_sealed())
    normalized = normalize_notion_export_v1(custody, spool, config, archive_path=archive)
    spool.seal(skips=normalized.skips, truncations=normalized.truncations)
    TrialSourceImporterV1(connect, clock=FrozenClock(AT)).run((spool,), root / "notion-import.json")
    path = root / "jira.csv"
    header = [
        "Summary",
        "Issue key",
        "Issue id",
        "Issue Type",
        "Status",
        "Project key",
        "Project name",
        "Created",
        "Updated",
        "Description",
        "Status category",
        "Assignee",
        "Assignee Id",
    ]
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerow(
            [
                "Cold interlock before Kiln A QA",
                "NM-17",
                "10017",
                "Task",
                "To Do",
                "NM",
                "North Mill",
                "01/Oct/26 09:00 AM",
                "26/Oct/26 10:00 AM",
                f"The cold interlock test is not yet run. It must pass before Kiln A QA. Commissioning workbook QA interlock section: {DOC_URL}",
                "To Do",
                "Arun Rao",
                "jira-rao",
            ]
        )
    config = OfflineSourceConfigV1(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("jira:north-mill"),
        connector_installation_id="jira-offline",
    )
    custody = TrialFileCustody(root / "jira-capture")
    capture_jira_csv_v1(path, custody, config)
    jira_spool = JiraTrialObservationSpoolV2(root / "jira-spool", custody.verify_sealed())
    normalized = normalize_jira_csv_v1(
        custody, jira_spool, config, csv_path=path, timezone_name="UTC"
    )
    jira_spool.seal(skips=normalized.skips, truncations=normalized.truncations)
    JiraTrialSourceImporterV3(connect, clock=FrozenClock(AT)).run(
        jira_spool, root / "jira-import.json"
    )


def _jira_revision_history(connect: Connect, tenant: TenantId, root: Path) -> list[dict[str, Any]]:
    config = OfflineSourceConfigV1(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("jira:north-mill-quotes"),
        connector_installation_id="jira-quotes-offline",
    )
    header = [
        "Summary",
        "Issue key",
        "Issue id",
        "Issue Type",
        "Status",
        "Project key",
        "Project name",
        "Created",
        "Updated",
        "Description",
        "Status category",
    ]
    receipts = []
    for label, updated, days in [
        ("quote-current", "26/Oct/26 10:00 AM", 18),
        ("quote-old-late", "01/Oct/26 10:00 AM", 12),
    ]:
        path = root / (label + ".csv")
        with path.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(header)
            writer.writerow(
                [
                    "Mill B replacement bearing quote",
                    "NM-25",
                    "10025",
                    "Task",
                    "Open",
                    "NM",
                    "North Mill",
                    "01/Oct/26 09:00 AM",
                    updated,
                    f"The vendor replacement-bearing lead time for Mill B is {days} days. This quote is not confirmation of delivery.",
                    "To Do",
                ]
            )
        custody = TrialFileCustody(root / (label + "-capture"))
        capture_jira_csv_v1(path, custody, config)
        spool = JiraTrialObservationSpoolV2(root / (label + "-spool"), custody.verify_sealed())
        normalized = normalize_jira_csv_v1(
            custody, spool, config, csv_path=path, timezone_name="UTC"
        )
        spool.seal(skips=normalized.skips, truncations=normalized.truncations)
        receipts.append(
            JiraTrialSourceImporterV3(connect, clock=FrozenClock(AT))
            .run(spool, root / (label + "-import.json"))
            .model_dump(mode="json")
        )
    return receipts


def _seed_context(
    app: RuntimeApplication,
    tenant: TenantId,
    principal: PrincipalContext,
    evidence: Evidence,
    run: str,
) -> ContextBundle:
    context = app.retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId(run),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=RunId(run),
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=CAPABILITIES,
            context=context,
        )
    )
    return context


def _seed_state(
    app: RuntimeApplication,
    tenant: TenantId,
    principal: PrincipalContext,
    owner: ObjectId,
    source: EvidenceId,
    statements: list[tuple[str, str]],
    run: str,
) -> ContextBundle:
    evidence = app.evidence.get(tenant, source, principal)
    assert evidence is not None
    context = _seed_context(app, tenant, principal, evidence, run)
    target = app.object_states.load(tenant, principal, context.snapshot, (owner,)).targets[0]
    mutations = tuple(
        make_object_local_state_entry_mutation(
            operation_ordinal=i + 1,
            operation="add",
            entry_id=f"{run}-{i}",
            entry_version=1,
            entry_version_id=f"{run}-{i}-v1",
            dimension=question,
            statement=statement,
            basis_evidence_ids=(source,),
            grounded_object_ids=(owner,),
            contextual_object_ids=(),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        for i, (question, statement) in enumerate(statements)
    )
    app.object_states.apply_effects(
        tenant,
        RunId(run),
        principal,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(source,),
                grounded_object_ids=(owner,),
                entry_mutations=mutations,
                active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=(source,),
                    trigger_evidence_ids=(source,),
                ),
            ),
        ),
    )
    return context


def prepare_case(
    connect: Connect,
    case_id: str,
    artifact_dir: Path,
    *,
    campaign_id: str,
    tenant_id: TenantId | None = None,
    config: SemanticExecutionConfig | None = None,
) -> PreparedCase:
    """Prepare one independent tenant through canonical offline importers; no model calls."""
    if case_id not in CASES or not re.fullmatch(r"[a-zA-Z0-9-]{1,48}", campaign_id):
        raise ValueError("known case and unique campaign nonce required")
    tenant = tenant_id or TenantId(f"tenant-fail-fast-{campaign_id}-{case_id.lower()}")
    root = Path(artifact_dir)
    root.mkdir(parents=True, exist_ok=True)
    if (root / "prepared.json").exists():
        raise ValueError("prepared receipt exists; do not rebuild or reset this case")
    with connect() as c:
        occupied = _required_value(
            c.execute(
                "SELECT EXISTS(SELECT 1 FROM evidence.items WHERE tenant_id=%s) OR EXISTS(SELECT 1 FROM objects.objects WHERE tenant_id=%s)",
                (str(tenant), str(tenant)),
            ).fetchone()
        )
    if occupied:
        raise ValueError("case tenant already contains data; preserve it and choose another nonce")
    principal = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("north-mill-campaign"), policy_version=1
    )
    config = config or SemanticExecutionConfig(
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    )
    history = "North Mill release owner Mira Chen coordinates Kiln A commissioning by November 20, 2026. Kiln A QA is scheduled November 3, 2026. Arun Rao is its engineering contact. Mill B is rated 80 t/h; actual wet-feed throughput is unmeasured. Arun Roy is a different employee with a distinct Slack user identity. The dispatch Goal is to fulfil a60 t/h Mill B wet-feed request only after actual feasibility is established; a dispatch report does not prove machine QA."
    if case_id == "L3":
        history += " Jira NM-17 tracks this existing Kiln A commissioning outcome; the historical request does not report its current test status."
    histories = [
        _message(history, -1000),
        _message(
            "The completed Kiln A inspection was reviewed by Arun Rao on October 10, 2026. Its inspection Goal is closed.",
            -999,
            "URAO",
        ),
        _message(
            "The #mill-watch channel reports Mill B machine observations. A reading does not itself establish a diagnosis, shutdown, inspection, or capacity.",
            -998,
            "URAO",
        ),
    ]
    history_ids, _ = _slack(connect, tenant, root, "history", histories)
    if case_id == "L3":
        _document_and_issue(connect, tenant, root)
    if case_id == "L5":
        _jira_revision_history(connect, tenant, root)
    forbidden = ForbiddenModel()
    app = _app(connect, forbidden, config)
    with connect() as c:
        object_rows = c.execute(
            "SELECT object_id,canonical_name,object_kind FROM objects.objects WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall()
    by_name = {(name, kind): ObjectId(oid) for oid, name, kind in object_rows}
    objects = {
        key: by_name[
            (
                name,
                "organization"
                if key == "company"
                else "system"
                if key in {"kiln", "mill"}
                else "person",
            )
        ]
        for key, name in NAMES.items()
        if (
            name,
            "organization"
            if key == "company"
            else "system"
            if key in {"kiln", "mill"}
            else "person",
        )
        in by_name
    }
    if case_id == "L3":
        with connect() as c:
            objects["qa_issue"] = ObjectId(
                _required_value(
                    c.execute(
                        "SELECT object_id FROM objects.object_source_refs WHERE tenant_id=%s AND reference_namespace='jira.issue.id' AND reference_value='10017'",
                        (str(tenant),),
                    ).fetchone()
                )
            )

    # The importer intentionally creates actor identities only when actually observed.
    _slack(
        connect,
        tenant,
        root,
        "namesake-profile",
        [
            _message(
                "Arun Roy works on shipment reporting; Arun Rao works on Kiln A engineering.",
                -997,
                "UROY",
            )
        ],
    )
    with connect() as c:
        by_name = {
            (name, kind): ObjectId(oid)
            for oid, name, kind in c.execute(
                "SELECT object_id,canonical_name,object_kind FROM objects.objects WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchall()
        }
    objects.update(
        {
            key: by_name[
                (
                    name,
                    "organization"
                    if key == "company"
                    else "system"
                    if key in {"kiln", "mill"}
                    else "person",
                )
            ]
            for key, name in NAMES.items()
            if (
                name,
                "organization"
                if key == "company"
                else "system"
                if key in {"kiln", "mill"}
                else "person",
            )
            in by_name
        }
    )
    config = config.model_copy(update={"company_state_owner_object_id": objects["company"]})
    app = _app(connect, forbidden, config)
    seed, inspection_source, _channel_mapping_source = history_ids
    context = _seed_state(
        app,
        tenant,
        principal,
        objects["kiln"],
        seed,
        [
            ("When is Kiln A QA scheduled?", "Kiln A QA is scheduled November 3, 2026."),
            (
                "What is the protected commissioning outcome?",
                "Kiln A commissioning remains due November 20, 2026.",
            ),
        ],
        "seed-kiln",
    )
    mill_statements = [
        (
            "What is Mill B rated throughput?",
            "Mill B is rated 80 t/h; actual wet-feed throughput is unmeasured.",
        )
    ]
    if case_id == "L2":
        mill_statements += [
            (
                f"What is Mill B baseline check C{i:03}?",
                f"Mill B configuration check C{i:03} is recorded; it is not evidence of current throughput.",
            )
            for i in range(261)
        ]
    mill_source = seed
    if case_id == "L2":
        (mill_source,), _ = _slack(
            connect,
            tenant,
            root,
            "mill-baseline",
            [
                _message(
                    mill_statements[0][1]
                    + " All Mill B configuration checks C000 through C260 are recorded; "
                    "none of those checks is evidence of current throughput.",
                    -995,
                    "URAO",
                )
            ],
        )
    _seed_state(app, tenant, principal, objects["mill"], mill_source, mill_statements, "seed-mill")
    goals = {
        "commissioning": f"{case_id}-commissioning",
        "dispatch": f"{case_id}-dispatch",
        "inspection": f"{case_id}-inspection",
    }
    operations_list = []
    for i, (key, desired) in enumerate(
        [
            ("commissioning", "Commission Kiln A by November 20, 2026."),
            (
                "dispatch",
                "Fulfil the60 t/h Mill B wet-feed dispatch request only after actual feasibility is established.",
            ),
            ("inspection", "Complete the October Kiln A inspection."),
        ]
    ):
        grounded: tuple[ObjectId, ...] = (
            objects["company"],
            objects["mill"] if key == "dispatch" else objects["kiln"],
        )
        support = (inspection_source,) if key == "inspection" else (seed,)
        if case_id == "L3" and key == "commissioning":
            grounded = (*grounded, objects["qa_issue"])
        operations_list.append(
            GoalOperation(
                goal_id=goals[key],
                operation="add",
                ordinal=i + 1,
                expected_version=0,
                owner_object_id=objects["company"],
                desired_state=desired,
                grounded_object_ids=grounded,
                contextual_object_ids=(objects["engineer"],)
                if key == "inspection"
                else (objects["release_owner"], objects["engineer"])
                if key == "commissioning"
                else (),
                operation_evidence_ids=support,
                supporting_evidence_ids=support,
                reason=(
                    "Historical completed inspection represented before closure."
                    if key == "inspection"
                    else "Pre-existing declared company pursuit."
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
            )
        )
    operations = tuple(operations_list)
    app.goals.apply(
        tenant, RunId("seed-kiln"), principal, operations, expected_publication_sequence=0
    )
    closed = GoalOperation(
        goal_id=goals["inspection"],
        operation="close",
        ordinal=1,
        expected_version=1,
        owner_object_id=objects["company"],
        desired_state=operations[2].desired_state,
        status="closed",
        close_reason="achieved",
        grounded_object_ids=(objects["company"], objects["kiln"]),
        contextual_object_ids=(objects["engineer"],),
        operation_evidence_ids=(inspection_source,),
        supporting_evidence_ids=(inspection_source,),
        inherit_prior_support=True,
        reason="Inspection was completed and historical review recorded.",
        access_scope_digest=context.snapshot.access_scope_digest,
    )
    closed_source = app.evidence.get(tenant, inspection_source, principal)
    assert closed_source is not None
    _seed_context(
        app,
        tenant,
        principal,
        closed_source,
        "seed-inspection-closed",
    )
    app.goals.apply(
        tenant,
        RunId("seed-inspection-closed"),
        principal,
        (closed,),
        expected_publication_sequence=3,
    )
    inquiry_id = None
    if case_id == "L6":
        question = "What sustained actual throughput can Mill B maintain?"
        receipt = app.investigations.apply_effects(
            tenant,
            RunId("seed-mill"),
            (
                InvestigationOpenEffect(
                    effect_ordinal=1,
                    question=question,
                    normalized_question=normalize_investigation_question(question),
                    materiality="Needed for a60 t/h request.",
                    resolution_need="Measure sustained throughput under the requested feed conditions.",
                    focus_object_ids=(objects["mill"],),
                    seed_evidence_ids=(seed,),
                ),
            ),
            (),
            max_open=100,
            inactivity_window=5000,
            principal=principal,
            snapshot=context.snapshot,
        )
        inquiry_id = receipt.opened_investigation_ids[0]
    texts = {
        "L1": [
            "Kiln A commissioning still targets November 20. QA moves from November 3 to November 6, 2026. Arun Rao will review the QA results. Mira Chen coordinates the release."
        ],
        "L2": [
            "At 11:10 UTC, vibration is 4.2 mm/s. No diagnosis or inspection outcome is available."
        ],
        "L3": [
            f"Kiln A QA readiness depends on the workbook guidance here: {DOC_URL} . Check the relevant section and its linked issue before claiming readiness."
        ],
        "L4": [
            "Arun Rao reviewed the completed Kiln A inspection on October 10, 2026. Separately, Arun will review the dispatch report; this message does not identify which Arun. The old inspection remains complete."
        ],
        "L5": [
            "Vendor correction: the Mill B replacement-bearing lead time is18 days, replacing the earlier12-day estimate."
        ]
        + [
            "Historical note: the vendor had quoted12 days on October 1; this is an older record, not a new estimate."
        ]
        + ["Mill B replacement-bearing delivery is still pending; no arrival has been reported."]
        + [
            f"Workshop log {i}: bin {i} label checked; no change to QA date, rated throughput or shipment-report responsibilities."
            for i in range(17)
        ],
        "L6": [
            "North Mill requests60 t/h of wet-feed processing on Mill B. It is rated80 t/h, but sustained actual throughput and wet-feed compatibility have not been measured. Arun Rao will characterize those properties; Mira Chen coordinates the release and is not assigned this measurement."
        ],
    }[case_id]
    channel = "mill-watch" if case_id == "L2" else "operations"
    channel_id = "CMILLWATCH" if case_id == "L2" else "COPS"
    if case_id == "L2":
        # Source-based channel identity and existing State; model must discover its machine link.
        monitoring_statements = [
            (
                f"What is monitoring control {i:02}?",
                (
                    "Monitoring record remains authoritative for observations only. "
                    + (
                        "Historical observation interpretation stays bounded to its source time and operating conditions. "
                        * 8
                    )
                ).rstrip(),
            )
            for i in range(22)
        ]
        (monitoring_source,), _ = _slack(
            connect,
            tenant,
            root,
            "channel-history",
            [
                _message(
                    "The mill-watch channel carries Mill B monitoring observations; no reading is a diagnosis.\n"
                    "Monitoring controls 00 through 21 each have this recorded interpretation: "
                    + monitoring_statements[0][1],
                    -996,
                    "URAO",
                )
            ],
            channel=channel,
            channel_id=channel_id,
        )
        with connect() as c:
            channel_object = ObjectId(
                _required_value(
                    c.execute(
                        "SELECT object_id FROM objects.objects WHERE tenant_id=%s AND canonical_name=%s",
                        (str(tenant), channel),
                    ).fetchone()
                )
            )
        _seed_state(
            app,
            tenant,
            principal,
            channel_object,
            monitoring_source,
            monitoring_statements,
            "seed-monitoring",
        )
        objects["channel"] = channel_object
    incoming = [
        _message(text, i + 1, "UMIRA" if case_id != "L2" else "URAO")
        for i, text in enumerate(texts)
    ]
    if case_id == "L5":
        # Import the newer edit first, then the original native version late.
        # Both revisions retain the same Slack item timestamp and distinct revision keys.
        original_ts = incoming[0]["ts"]
        incoming[0]["edited"] = {"user": "UMIRA", "ts": f"{int(AT.timestamp()) + 100}.000000"}
        incoming.pop(1)
        sources, _ = _slack(
            connect, tenant, root, "incoming", incoming, channel=channel, channel_id=channel_id
        )
        late = _message(
            "The Mill B replacement-bearing vendor lead time is12 days.", 0, timestamp=original_ts
        )
        late_ids, _ = _slack(
            connect,
            tenant,
            root,
            "incoming-late-version",
            [late],
            channel=channel,
            channel_id=channel_id,
        )
        sources = (*sources, *late_ids)
        incoming.append(late)
    else:
        sources, _ = _slack(
            connect, tenant, root, "incoming", incoming, channel=channel, channel_id=channel_id
        )
    assert len(sources) == len(incoming)
    with connect() as connection:
        routes = connection.execute(
            "SELECT event_id,evidence_id FROM evidence.route_outbox "
            "WHERE tenant_id=%s AND evidence_id=ANY(%s) "
            "AND reassessment_of_event_id IS NULL AND status='pending' "
            "AND semantic_route='assimilate' ORDER BY created_at,event_id",
            (str(tenant), list(sources)),
        ).fetchall()
    if len(routes) != len(sources):
        raise AssertionError("incoming fixture must have exact native ASSIMILATE route membership")
    route_event_ids = tuple(str(row[0]) for row in routes)
    sources = tuple(EvidenceId(row[1]) for row in routes)
    baseline = _rows(connect, tenant)
    descriptor = {
        "scenario_at": AT.isoformat(),
        "case_id": case_id,
        "tenant_id": str(tenant),
        "principal": principal.model_dump(mode="json"),
        "source_ids": list(sources),
        "route_event_ids": list(route_event_ids),
        "objects": dict(objects),
        "goals": goals,
        "inquiry_id": inquiry_id,
        "config": config.model_dump(mode="json"),
        "normal_write_capabilities": sorted(c.value for c in CAPABILITIES),
        "fixture_model_calls": forbidden.calls,
        "raw_import_paths": [str(p.relative_to(root)) for p in sorted(root.rglob("*import.json"))],
    }
    digest = hashlib.sha256(
        json.dumps(
            {"descriptor": descriptor, "canonical_fixture": baseline}, sort_keys=True, default=str
        ).encode()
    ).hexdigest()
    descriptor["fixture_sha256"] = digest
    _json(root / "prepared.json", descriptor)
    _json(root / "baseline.json", baseline)
    prepared = PreparedCase(
        case_id,
        tenant,
        principal,
        sources,
        objects,
        goals,
        inquiry_id,
        config,
        root,
        baseline,
        digest,
        route_event_ids,
    )
    _json(root / "case.json", prepared.to_dict())
    return prepared


def run_case(
    connect: Connect,
    model: Any,
    prepared: PreparedCase,
    *,
    fault: Callable[[str], None] | None = None,
) -> CaseResult:
    """One ordinary native operation and provider-forbidden completed replay, no retry loop."""
    before = read_case(connect, prepared)
    app = _app(connect, model, prepared.config)
    result = SharedIdentityBatchRunner(app, model, prepared.config, fault=fault).run(
        prepared.principal, prepared.source_ids, route_event_ids=prepared.route_event_ids
    )
    after = read_case(connect, prepared)
    forbidden = ForbiddenModel()
    replay_model = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    replay_app = _app(connect, replay_model, prepared.config)
    for _ in range(2):
        replay = SharedIdentityBatchRunner(replay_app, replay_model, prepared.config).run(
            prepared.principal, prepared.source_ids, route_event_ids=prepared.route_event_ids
        )
        if (
            not replay.acknowledged
            or not replay.replayed
            or replay.batch.batch_id != result.batch.batch_id
        ):
            raise AssertionError("completed command did not replay exact batch")
    replay_unchanged = read_case(connect, prepared) == after
    value = CaseResult(
        prepared.case_id,
        result.acknowledged,
        result.batch.model_dump(mode="json"),
        before,
        after,
        replay_unchanged,
        forbidden.calls,
    )
    _json(
        prepared.artifact_dir / "result.json",
        {
            "case_id": value.case_id,
            "acknowledged": value.acknowledged,
            "batch": value.batch,
            "after": value.after,
            "replay_unchanged": value.replay_unchanged,
            "replay_calls": value.replay_calls,
        },
    )
    if not replay_unchanged or forbidden.calls:
        raise AssertionError("cold replay changed canonical data or dispatched provider")
    return value


def load_case(path: Path) -> PreparedCase:
    return PreparedCase.from_dict(json.loads(Path(path).read_text()))


def cold_replay_case(connect: Connect, prepared: PreparedCase) -> dict[str, Any]:
    """Fresh-process entrypoint; no provider selection, allowance or scheduled work."""
    before = read_case(connect, prepared)
    batches = before["workflow_assimilation.batches"]
    if len(batches) != 1:
        raise AssertionError("cold replay requires one existing completed campaign batch")
    forbidden = ForbiddenModel()
    model = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    app = _app(connect, model, prepared.config)
    result = SharedIdentityBatchRunner(app, model, prepared.config).run(
        prepared.principal, prepared.source_ids, route_event_ids=prepared.route_event_ids
    )
    after = read_case(connect, prepared)
    receipt = {
        "case_id": prepared.case_id,
        "acknowledged": result.acknowledged,
        "replayed": result.replayed,
        "canonical_unchanged": before == after,
        "provider_calls": forbidden.calls,
        "batch_id": result.batch.batch_id,
        "same_batch_id": result.batch.batch_id == batches[0]["batch_id"],
        "same_batch_count": len(after["workflow_assimilation.batches"]) == len(batches),
    }
    if (
        not all(
            (
                receipt["acknowledged"],
                receipt["replayed"],
                receipt["canonical_unchanged"],
                receipt["same_batch_id"],
                receipt["same_batch_count"],
            )
        )
        or forbidden.calls
    ):
        raise AssertionError("cold replay failed")
    return receipt
