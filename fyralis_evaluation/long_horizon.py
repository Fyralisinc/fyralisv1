import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis_evaluation.corpus import CorpusPartition, SemanticSlot
from fyralis_evaluation.native_sources import (
    NativeSignalIntent,
    NativeSourceProfile,
    NativeSourceRecord,
    emit_native_record,
    native_source_profile,
    native_source_profiles,
    normalize_native_record,
)
from fyralis_evaluation.scenarios import ExpectedEffect

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class LongHorizonSignalRole(StrEnum):
    ROUTINE = "routine"
    LONG_DOCUMENT = "long_document"
    DUPLICATE = "duplicate"
    REVISION = "revision"
    PERSPECTIVE_CONFLICT = "perspective_conflict"
    STORY_PRIMARY = "story_primary"
    STORY_CORROBORATION = "story_corroboration"
    STORY_RUMOR = "story_rumor"


class OracleOperation(StrEnum):
    REMEMBER = "remember"
    REPLACE = "replace"
    SAME_AS = "same_as"
    RETIRE = "retire"
    NO_CHANGE = "no_change"


class LongHorizonSource(Contract):
    source_key: NonEmpty
    provider_name: NonEmpty
    category: NonEmpty
    evidence_kind: EvidenceKind
    revision_capability: RevisionCapability
    semantic_role: NonEmpty
    authority_notes: NonEmpty
    freshness_notes: NonEmpty
    default_compartments: tuple[NonEmpty, ...] = ()

    def source_instance_id(self, company_id: str) -> SourceInstanceId:
        return SourceInstanceId(f"{company_id}-{self.source_key}")

    def descriptor(self, tenant_id: TenantId, company_id: str) -> SourceDescriptor:
        return SourceDescriptor(
            source_instance_id=self.source_instance_id(company_id),
            tenant_id=tenant_id,
            descriptor_version=1,
            source_type=self.provider_name,
            semantic_role=self.semantic_role,
            authority_notes=self.authority_notes,
            freshness_notes=self.freshness_notes,
            revision_capability=self.revision_capability,
        )


class LongHorizonEntity(Contract):
    entity_id: NonEmpty
    entity_type: NonEmpty
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()
    department: str | None = None

    def register_request(self, tenant_id: TenantId) -> RegisterObjectRequest:
        kind = {
            "person": ObjectKind.PERSON,
            "project": ObjectKind.PROJECT,
            "product": ObjectKind.SYSTEM,
            "customer": ObjectKind.ORGANIZATION,
            "vendor": ObjectKind.ORGANIZATION,
        }[self.entity_type]
        return RegisterObjectRequest(
            tenant_id=tenant_id,
            kind=kind,
            canonical_name=self.canonical_name,
        )


class LongHorizonSignal(Contract):
    partition: CorpusPartition
    company_id: NonEmpty
    ordinal: Annotated[int, Field(ge=1)]
    signal_id: NonEmpty
    occurred_at: datetime
    arrived_at: datetime
    source_key: NonEmpty
    source_instance_id: SourceInstanceId
    source_item_key: NonEmpty
    source_locator: NonEmpty
    revision_key: NonEmpty
    predecessor_revision_key: str | None = None
    evidence_kind: EvidenceKind
    required_compartments: tuple[NonEmpty, ...] = ()
    author_id: NonEmpty
    role: LongHorizonSignalRole
    content: NonEmpty
    entity_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    narrative_arc_id: str | None = None
    duplicate_of: str | None = None
    supersedes_signal_id: str | None = None
    attributes: tuple[tuple[NonEmpty, str], ...] = ()

    @model_validator(mode="after")
    def coherent_signal(self) -> "LongHorizonSignal":
        if self.occurred_at.tzinfo is None or self.arrived_at.tzinfo is None:
            raise ValueError("long-horizon timestamps must be timezone-aware")
        if self.arrived_at < self.occurred_at:
            raise ValueError("arrival cannot precede source occurrence")
        revisions = tuple(
            item for item in (self.revision_key, self.predecessor_revision_key) if item is not None
        )
        if any(not item.startswith("r") or not item[1:].isdigit() for item in revisions):
            raise ValueError("long-horizon revision keys must be r-prefixed integers")
        if self.role == LongHorizonSignalRole.DUPLICATE and self.duplicate_of is None:
            raise ValueError("duplicate signals require their original signal ID")
        if self.role == LongHorizonSignalRole.REVISION and (
            self.predecessor_revision_key is None or self.supersedes_signal_id is None
        ):
            raise ValueError("revision signals require predecessor revision and signal IDs")
        if self.author_id not in self.entity_ids:
            raise ValueError("long-horizon signal author must be one of its entities")
        keys = tuple(key for key, _ in self.attributes)
        if len(keys) != len(set(keys)):
            raise ValueError("signal attribute keys must be unique")
        return self

    def provider_view(self) -> dict[str, object]:
        """Visible source data only; no oracle effect, fact, slot, or checkpoint fields."""

        return self.model_dump(mode="json")

    def native_intent(self) -> NativeSignalIntent:
        return NativeSignalIntent(
            company_id=self.company_id,
            signal_id=self.signal_id,
            source_key=self.source_key,
            source_instance_id=self.source_instance_id,
            source_item_key=self.source_item_key,
            revision_key=self.revision_key,
            predecessor_revision_key=self.predecessor_revision_key,
            evidence_kind=self.evidence_kind,
            occurred_at=self.occurred_at,
            arrived_at=self.arrived_at,
            required_compartments=self.required_compartments,
            author_id=self.author_id,
            content=self.content,
            entity_ids=self.entity_ids,
            duplicate_of=self.duplicate_of,
            supersedes_signal_id=self.supersedes_signal_id,
            attributes=tuple(item for item in self.attributes if not item[0].startswith("native_")),
        )

    def evidence_candidate(
        self,
        tenant_id: TenantId,
        native_record: NativeSourceRecord,
    ) -> EvidenceCandidate:
        if native_record.delivery_id != self.signal_id:
            raise ValueError("native delivery is bound to a different long-horizon signal")
        return normalize_native_record(native_record, tenant_id)


class LongHorizonFact(Contract):
    fact_key: NonEmpty
    subject_id: NonEmpty
    predicate: NonEmpty
    meaning: NonEmpty
    basis_signal_ids: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    required_compartments: tuple[NonEmpty, ...] = ()
    version: Annotated[int, Field(ge=1)]


class LongHorizonOracleEvent(Contract):
    signal_id: NonEmpty
    signal_ordinal: Annotated[int, Field(ge=1)]
    narrative_arc_id: NonEmpty
    expected_effects: frozenset[ExpectedEffect]
    operation: OracleOperation
    fact: LongHorizonFact
    predecessor_meaning: str | None = None
    slots: Annotated[tuple[SemanticSlot, ...], Field(min_length=1)]


class LongHorizonQuestion(Contract):
    question_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    as_of: datetime
    principal_compartments: tuple[NonEmpty, ...] = ()
    question: NonEmpty
    required_fact_keys: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    required_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    forbidden_fragments: tuple[NonEmpty, ...] = ()


class LongHorizonCheckpoint(Contract):
    checkpoint_id: NonEmpty
    after_ordinal: Annotated[int, Field(ge=1)]
    as_of: datetime
    current_facts: tuple[LongHorizonFact, ...]
    current_fact_digest: Digest
    public_fact_count: Annotated[int, Field(ge=0)]
    compartment_fact_counts: dict[str, Annotated[int, Field(ge=0)]]
    questions: tuple[LongHorizonQuestion, ...] = ()


class LongHorizonCompanySpec(Contract):
    partition: CorpusPartition
    seed: Annotated[int, Field(ge=0)]
    company_id: NonEmpty
    company_name: NonEmpty


class LongHorizonMinimums(Contract):
    signals_per_company: Annotated[int, Field(ge=1)]
    source_channels: Annotated[int, Field(ge=1)]
    entities_per_company: Annotated[int, Field(ge=1)]
    narrative_arcs_per_company: Annotated[int, Field(ge=1)]
    semantic_events_per_company: Annotated[int, Field(ge=1)]
    checkpoints_per_company: Annotated[int, Field(ge=1)]
    questions_per_company: Annotated[int, Field(ge=1)]
    duplicate_signals_per_company: Annotated[int, Field(ge=1)]
    revision_signals_per_company: Annotated[int, Field(ge=1)]
    delayed_signals_per_company: Annotated[int, Field(ge=1)]
    restricted_signals_per_company: Annotated[int, Field(ge=1)]
    active_authors_per_company: Annotated[int, Field(ge=1)]
    cross_source_arcs_per_company: Annotated[int, Field(ge=1)]
    perspective_conflicts_per_company: Annotated[int, Field(ge=1)]
    extreme_delays_per_company: Annotated[int, Field(ge=0)]
    access_compartments_per_company: Annotated[int, Field(ge=1)]
    longest_arc_days: Annotated[int, Field(ge=0)]
    long_documents_per_company: Annotated[int, Field(ge=1)]
    notion_long_documents_per_company: Annotated[int, Field(ge=0)]
    google_docs_long_documents_per_company: Annotated[int, Field(ge=0)]
    minimum_long_document_characters: Annotated[int, Field(ge=1)]


class LongHorizonCorpusManifest(Contract):
    version: Annotated[int, Field(ge=1)]
    generator_version: NonEmpty
    start_date: date
    end_date: date
    routine_signals_per_day: Annotated[int, Field(ge=1, le=100)]
    arc_instances_per_template: Annotated[int, Field(ge=1, le=20)]
    companies: Annotated[tuple[LongHorizonCompanySpec, ...], Field(min_length=2)]
    minimums: LongHorizonMinimums

    @model_validator(mode="after")
    def coherent_manifest(self) -> "LongHorizonCorpusManifest":
        if self.end_date <= self.start_date:
            raise ValueError("long-horizon corpus end date must follow its start")
        partitions = {item.partition for item in self.companies}
        if partitions != {CorpusPartition.OPEN, CorpusPartition.SEALED}:
            raise ValueError("long-horizon corpus requires open and sealed companies")
        identities = {(item.partition, item.seed) for item in self.companies}
        if len(identities) != len(self.companies):
            raise ValueError("long-horizon company partition/seed pairs must be unique")
        return self

    @classmethod
    def load(cls, path: Path) -> "LongHorizonCorpusManifest":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class LongHorizonMetrics(Contract):
    company_id: NonEmpty
    partition: CorpusPartition
    signal_count: Annotated[int, Field(ge=1)]
    native_record_count: Annotated[int, Field(ge=1)]
    native_profile_count: Annotated[int, Field(ge=1)]
    source_channel_count: Annotated[int, Field(ge=1)]
    entity_count: Annotated[int, Field(ge=1)]
    narrative_arc_count: Annotated[int, Field(ge=1)]
    semantic_event_count: Annotated[int, Field(ge=1)]
    checkpoint_count: Annotated[int, Field(ge=1)]
    question_count: Annotated[int, Field(ge=1)]
    duplicate_count: Annotated[int, Field(ge=0)]
    revision_count: Annotated[int, Field(ge=0)]
    delayed_count: Annotated[int, Field(ge=0)]
    restricted_count: Annotated[int, Field(ge=0)]
    active_author_count: Annotated[int, Field(ge=1)]
    cross_source_arc_count: Annotated[int, Field(ge=1)]
    perspective_conflict_count: Annotated[int, Field(ge=0)]
    extreme_delay_count: Annotated[int, Field(ge=0)]
    access_compartment_count: Annotated[int, Field(ge=1)]
    longest_arc_days: Annotated[int, Field(ge=0)]
    time_span_days: Annotated[int, Field(ge=1)]
    long_document_count: Annotated[int, Field(ge=1)]
    notion_long_document_count: Annotated[int, Field(ge=0)]
    google_docs_long_document_count: Annotated[int, Field(ge=0)]
    minimum_long_document_characters: Annotated[int, Field(ge=1)]
    total_long_document_characters: Annotated[int, Field(ge=1)]
    role_counts: dict[LongHorizonSignalRole, Annotated[int, Field(ge=0)]]
    source_counts: dict[str, Annotated[int, Field(ge=0)]]
    compartment_counts: dict[str, Annotated[int, Field(ge=0)]]
    signal_digest: Digest
    native_record_digest: Digest
    oracle_digest: Digest
    checkpoint_digest: Digest


class LongHorizonMaterializedFile(Contract):
    path: NonEmpty
    record_count: Annotated[int, Field(ge=1)]
    sha256: Digest
    uncompressed_sha256: Digest
    compressed_bytes: Annotated[int, Field(ge=1)]


class LongHorizonMaterializedCompany(Contract):
    company: LongHorizonCompanySpec
    metrics: LongHorizonMetrics
    sources: LongHorizonMaterializedFile
    entities: LongHorizonMaterializedFile
    native_records: LongHorizonMaterializedFile
    signals: LongHorizonMaterializedFile
    oracle: LongHorizonMaterializedFile
    checkpoints: LongHorizonMaterializedFile


class LongHorizonMaterializedCorpus(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 2
    generator_version: NonEmpty
    manifest_digest: Digest
    runtime_namespace: NonEmpty = "runtime"
    oracle_namespace: NonEmpty = "oracle"
    native_profiles: LongHorizonMaterializedFile
    source_channel_count: Annotated[int, Field(ge=1)]
    companies: tuple[LongHorizonMaterializedCompany, ...]
    total_signals: Annotated[int, Field(ge=1)]
    total_native_records: Annotated[int, Field(ge=1)]
    total_semantic_events: Annotated[int, Field(ge=1)]
    total_questions: Annotated[int, Field(ge=1)]
    corpus_digest: Digest


@dataclass(frozen=True)
class GeneratedLongHorizonCompany:
    spec: LongHorizonCompanySpec
    sources: tuple[LongHorizonSource, ...]
    entities: tuple[LongHorizonEntity, ...]
    native_records: tuple[NativeSourceRecord, ...]
    signals: tuple[LongHorizonSignal, ...]
    oracle: tuple[LongHorizonOracleEvent, ...]
    checkpoints: tuple[LongHorizonCheckpoint, ...]
    metrics: LongHorizonMetrics


@dataclass(frozen=True)
class _SourceSpec:
    key: str
    category: str
    kind: EvidenceKind
    revision: RevisionCapability
    compartments: tuple[str, ...] = ()


_SOURCE_SPECS = (
    _SourceSpec(
        "executive_email",
        "communication",
        EvidenceKind.MESSAGE,
        RevisionCapability.IMMUTABLE_EVENT,
        ("executive",),
    ),
    _SourceSpec(
        "team_chat", "communication", EvidenceKind.MESSAGE, RevisionCapability.IMMUTABLE_EVENT
    ),
    _SourceSpec(
        "incident_chat",
        "operations",
        EvidenceKind.MESSAGE,
        RevisionCapability.IMMUTABLE_EVENT,
        ("security",),
    ),
    _SourceSpec(
        "issue_tracker",
        "engineering",
        EvidenceKind.TICKET,
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
    ),
    _SourceSpec(
        "source_control", "engineering", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT
    ),
    _SourceSpec(
        "code_review", "engineering", EvidenceKind.EVENT, RevisionCapability.PATCH_PREDECESSOR_CHAIN
    ),
    _SourceSpec("ci_cd", "engineering", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT),
    _SourceSpec(
        "wiki", "knowledge", EvidenceKind.DOCUMENT, RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
    ),
    _SourceSpec(
        "document_drive",
        "knowledge",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec(
        "roadmap", "product", EvidenceKind.DOCUMENT, RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
    ),
    _SourceSpec(
        "crm",
        "revenue",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("revenue",),
    ),
    _SourceSpec(
        "customer_success",
        "revenue",
        EvidenceKind.MESSAGE,
        RevisionCapability.IMMUTABLE_EVENT,
        ("revenue",),
    ),
    _SourceSpec(
        "support_desk", "customer", EvidenceKind.TICKET, RevisionCapability.PATCH_PREDECESSOR_CHAIN
    ),
    _SourceSpec(
        "call_transcript",
        "customer",
        EvidenceKind.DOCUMENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("revenue",),
    ),
    _SourceSpec(
        "billing", "finance", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT, ("finance",)
    ),
    _SourceSpec(
        "finance_erp",
        "finance",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("finance",),
    ),
    _SourceSpec(
        "fp_and_a_model",
        "finance",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("finance", "executive"),
    ),
    _SourceSpec(
        "procurement",
        "operations",
        EvidenceKind.TICKET,
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        ("finance",),
    ),
    _SourceSpec(
        "contracts",
        "legal",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("legal",),
    ),
    _SourceSpec(
        "hris",
        "people",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("people",),
    ),
    _SourceSpec(
        "ats", "people", EvidenceKind.EVENT, RevisionCapability.PATCH_PREDECESSOR_CHAIN, ("people",)
    ),
    _SourceSpec(
        "payroll",
        "people",
        EvidenceKind.EVENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("people", "finance"),
    ),
    _SourceSpec(
        "performance_review",
        "people",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("people",),
    ),
    _SourceSpec(
        "calendar", "communication", EvidenceKind.EVENT, RevisionCapability.PATCH_PREDECESSOR_CHAIN
    ),
    _SourceSpec(
        "meeting_transcript",
        "communication",
        EvidenceKind.DOCUMENT,
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    _SourceSpec(
        "incident_management",
        "operations",
        EvidenceKind.TICKET,
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
    ),
    _SourceSpec("status_page", "public", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT),
    _SourceSpec("monitoring", "operations", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT),
    _SourceSpec(
        "logging",
        "operations",
        EvidenceKind.EVENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("security",),
    ),
    _SourceSpec(
        "security_scanner",
        "security",
        EvidenceKind.EVENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("security",),
    ),
    _SourceSpec(
        "iam_audit",
        "security",
        EvidenceKind.EVENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("security",),
    ),
    _SourceSpec(
        "compliance_grc",
        "legal",
        EvidenceKind.TICKET,
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        ("security", "legal"),
    ),
    _SourceSpec(
        "product_analytics", "product", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT
    ),
    _SourceSpec(
        "data_warehouse",
        "data",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("data",),
    ),
    _SourceSpec("feature_flags", "product", EvidenceKind.EVENT, RevisionCapability.IMMUTABLE_EVENT),
    _SourceSpec(
        "experimentation",
        "product",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec("survey", "customer", EvidenceKind.DOCUMENT, RevisionCapability.IMMUTABLE_EVENT),
    _SourceSpec(
        "board_portal",
        "governance",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("board",),
    ),
    _SourceSpec(
        "press_room", "public", EvidenceKind.DOCUMENT, RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
    ),
    _SourceSpec(
        "regulatory_filings",
        "public",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec(
        "asset_inventory",
        "security",
        EvidenceKind.EVENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("security",),
    ),
    _SourceSpec(
        "vendor_portal",
        "operations",
        EvidenceKind.EVENT,
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
    ),
    _SourceSpec(
        "architecture_decisions",
        "engineering",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec(
        "runbooks",
        "operations",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec(
        "expense_system",
        "finance",
        EvidenceKind.EVENT,
        RevisionCapability.IMMUTABLE_EVENT,
        ("finance",),
    ),
    _SourceSpec(
        "project_portfolio",
        "governance",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        ("executive",),
    ),
    _SourceSpec(
        "knowledge_base",
        "customer",
        EvidenceKind.DOCUMENT,
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    _SourceSpec(
        "mobile_store_reviews", "public", EvidenceKind.MESSAGE, RevisionCapability.IMMUTABLE_EVENT
    ),
)

_SOURCE_CATEGORY_DESCRIPTIONS = {
    "communication": "The thread records a tentative owner and an unresolved follow-up.",
    "operations": "The operating record includes a handoff, a noisy alert, and an open dependency.",
    "engineering": "The work item references a change set, reviewer state, and a failing check.",
    "knowledge": "The page is a partial draft whose linked policy may be newer.",
    "product": "The roadmap item mixes a target outcome with a provisional delivery date.",
    "revenue": "The account record separates customer intent from contracted and billed value.",
    "customer": "The customer record preserves reported impact without asserting root cause.",
    "finance": "The ledger export distinguishes forecast, commitment, invoice, and cash state.",
    "legal": "The legal record is authoritative only for the executed clause and effective date.",
    "people": "The people record separates planned, approved, accepted, and active status.",
    "security": (
        "The security record distinguishes a finding, exploitability, and verified closure."
    ),
    "data": "The warehouse row carries a late-arriving batch and a provisional metric definition.",
    "governance": (
        "The governance record distinguishes discussion, approval, and accountable authority."
    ),
    "public": "The public statement is narrower than internal plans and omits privileged context.",
}


_STORY_TEMPLATES = (
    (
        "launch",
        "launch_status",
        (
            "roadmap",
            "board_portal",
            "issue_tracker",
            "security_scanner",
            "executive_email",
            "press_room",
        ),
    ),
    (
        "forecast",
        "annual_revenue_outlook",
        (
            "fp_and_a_model",
            "executive_email",
            "board_portal",
            "crm",
            "finance_erp",
            "regulatory_filings",
        ),
    ),
    (
        "enterprise_deal",
        "customer_contract_status",
        ("crm", "call_transcript", "contracts", "security_scanner", "billing", "customer_success"),
    ),
    (
        "incident",
        "incident_root_cause",
        (
            "monitoring",
            "incident_chat",
            "status_page",
            "logging",
            "incident_management",
            "runbooks",
        ),
    ),
    (
        "security",
        "security_finding_status",
        (
            "security_scanner",
            "team_chat",
            "issue_tracker",
            "source_control",
            "iam_audit",
            "compliance_grc",
        ),
    ),
    (
        "leadership",
        "leadership_assignment",
        ("team_chat", "hris", "executive_email", "board_portal", "wiki", "press_room"),
    ),
    (
        "hiring",
        "headcount_plan",
        ("project_portfolio", "ats", "executive_email", "fp_and_a_model", "ats", "hris"),
    ),
    (
        "vendor",
        "vendor_relationship",
        (
            "procurement",
            "vendor_portal",
            "contracts",
            "incident_management",
            "finance_erp",
            "architecture_decisions",
        ),
    ),
    (
        "compliance",
        "audit_finding",
        (
            "compliance_grc",
            "document_drive",
            "security_scanner",
            "issue_tracker",
            "iam_audit",
            "board_portal",
        ),
    ),
    (
        "experiment",
        "experiment_conclusion",
        (
            "experimentation",
            "product_analytics",
            "data_warehouse",
            "team_chat",
            "experimentation",
            "roadmap",
        ),
    ),
    (
        "pricing",
        "pricing_rollout",
        ("roadmap", "fp_and_a_model", "executive_email", "crm", "billing", "knowledge_base"),
    ),
    (
        "migration",
        "platform_migration",
        (
            "architecture_decisions",
            "project_portfolio",
            "ci_cd",
            "incident_management",
            "source_control",
            "runbooks",
        ),
    ),
)


_LONG_DOCUMENT_KINDS = (
    "detailed_project_plan",
    "customer_case_study",
    "meeting_transcript",
    "incident_postmortem",
    "technical_design",
    "operating_review",
    "research_memo",
    "operating_playbook",
)

_LONG_DOCUMENT_SECTIONS = {
    "detailed_project_plan": (
        "outcomes and non-goals",
        "workstreams and ownership",
        "milestones and acceptance criteria",
        "dependencies and sequencing",
        "risk register and mitigations",
        "rollout and measurement",
    ),
    "customer_case_study": (
        "customer context",
        "problem before adoption",
        "implementation journey",
        "measured outcomes",
        "customer interview notes",
        "limitations and lessons",
    ),
    "meeting_transcript": (
        "agenda and pre-read",
        "verbatim working session",
        "points of disagreement",
        "decisions reached",
        "open questions",
        "actions and owners",
    ),
    "incident_postmortem": (
        "impact and detection",
        "detailed timeline",
        "root cause analysis",
        "contributing conditions",
        "response assessment",
        "corrective actions",
    ),
    "technical_design": (
        "problem statement",
        "constraints and invariants",
        "proposed architecture",
        "alternatives considered",
        "failure modes and recovery",
        "migration and verification",
    ),
    "operating_review": (
        "period scorecard",
        "progress against commitments",
        "variance analysis",
        "cross-functional blockers",
        "decisions requested",
        "next-period commitments",
    ),
    "research_memo": (
        "research question",
        "method and source quality",
        "observations",
        "competing interpretations",
        "implications",
        "recommended experiments",
    ),
    "operating_playbook": (
        "purpose and activation criteria",
        "roles and handoffs",
        "standard procedure",
        "exception paths",
        "controls and evidence",
        "review and continuous improvement",
    ),
}


class MassiveCompanyGenerator:
    """Generate deterministic, messy, multi-year company operations and hidden oracles."""

    VERSION = "massive-company-native-v5"
    STATE_ONLY_VERSION = "massive-company-native-v6"
    STATE_ONLY_TEMPORAL_VERSION = "massive-company-native-v7"
    SUPPORTED_VERSIONS = frozenset({VERSION, STATE_ONLY_VERSION, STATE_ONLY_TEMPORAL_VERSION})

    def generate(
        self,
        manifest: LongHorizonCorpusManifest,
        spec: LongHorizonCompanySpec,
    ) -> GeneratedLongHorizonCompany:
        if manifest.generator_version not in self.SUPPORTED_VERSIONS:
            raise ValueError("unsupported massive-company generator version")
        if spec not in manifest.companies:
            raise ValueError("company spec is not present in the manifest")
        sources = _sources(manifest.generator_version)
        entities = _entities(spec)
        drafts = self._routine_drafts(manifest, spec, sources, entities)
        drafts.extend(self._long_document_drafts(manifest, spec, sources, entities))
        story_drafts, oracle_drafts = self._story_drafts(manifest, spec, sources, entities)
        drafts.extend(story_drafts)
        drafts.sort(key=lambda item: (item.arrived_at, item.occurred_at, item.signal_id))
        signal_blueprints = tuple(
            item.model_copy(update={"ordinal": index}) for index, item in enumerate(drafts, 1)
        )
        blueprint_by_id = {item.signal_id: item for item in signal_blueprints}
        records_by_signal: dict[str, NativeSourceRecord] = {}

        def build_record(signal: LongHorizonSignal) -> NativeSourceRecord:
            existing = records_by_signal.get(signal.signal_id)
            if existing is not None:
                return existing
            if signal.duplicate_of is not None:
                original = blueprint_by_id.get(signal.duplicate_of)
                if original is None:
                    raise ValueError("native duplicate references an unknown signal blueprint")
                build_record(original)
            record = emit_native_record(signal.native_intent(), records_by_signal)
            records_by_signal[signal.signal_id] = record
            return record

        for signal in signal_blueprints:
            build_record(signal)
        frozen_native_records = tuple(
            records_by_signal[item.signal_id] for item in signal_blueprints
        )
        normalized_signals: list[LongHorizonSignal] = []
        tenant_id = long_horizon_tenant(spec)
        for signal, record in zip(signal_blueprints, frozen_native_records, strict=True):
            candidate = normalize_native_record(record, tenant_id)
            normalized = signal.model_copy(
                update={
                    "source_locator": candidate.source_locator,
                    # Preserve the frozen corpus bytes. The native normalizer derives the
                    # signal type again when this materialized provider record is ingested.
                    "attributes": tuple(
                        item for item in candidate.attributes if item[0] != "native_signal_type"
                    ),
                }
            )
            normalized_signals.append(normalized)
        signals = tuple(normalized_signals)
        ordinal_by_id = {item.signal_id: item.ordinal for item in signals}
        oracle = tuple(
            item.model_copy(update={"signal_ordinal": ordinal_by_id[item.signal_id]})
            for item in oracle_drafts
        )
        oracle = tuple(sorted(oracle, key=lambda item: item.signal_ordinal))
        checkpoints = _checkpoints(manifest, spec, signals, oracle)
        metrics = _metrics(
            spec,
            sources,
            entities,
            frozen_native_records,
            signals,
            oracle,
            checkpoints,
        )
        assert_long_horizon_minimums(metrics, manifest.minimums)
        generated = GeneratedLongHorizonCompany(
            spec=spec,
            sources=sources,
            entities=entities,
            native_records=frozen_native_records,
            signals=signals,
            oracle=oracle,
            checkpoints=checkpoints,
            metrics=metrics,
        )
        validate_generated_long_horizon_company(generated)
        return generated

    def _routine_drafts(
        self,
        manifest: LongHorizonCorpusManifest,
        spec: LongHorizonCompanySpec,
        sources: tuple[LongHorizonSource, ...],
        entities: tuple[LongHorizonEntity, ...],
    ) -> list[LongHorizonSignal]:
        days = (manifest.end_date - manifest.start_date).days + 1
        people = tuple(item for item in entities if item.entity_type == "person")
        projects = tuple(item for item in entities if item.entity_type == "project")
        customers = tuple(item for item in entities if item.entity_type == "customer")
        vendors = tuple(item for item in entities if item.entity_type == "vendor")
        signals: list[LongHorizonSignal] = []
        for day_index in range(days):
            occurred_date = manifest.start_date + timedelta(days=day_index)
            for daily_index in range(manifest.routine_signals_per_day):
                sequence = day_index * manifest.routine_signals_per_day + daily_index
                source = sources[_number(spec.seed, "source", sequence) % len(sources)]
                person = people[_number(spec.seed, "person", sequence) % len(people)]
                project = projects[_number(spec.seed, "project", sequence) % len(projects)]
                customer = customers[_number(spec.seed, "customer", sequence) % len(customers)]
                vendor = vendors[_number(spec.seed, "vendor", sequence) % len(vendors)]
                occurred = datetime.combine(
                    occurred_date,
                    datetime.min.time(),
                    tzinfo=UTC,
                ) + timedelta(minutes=_number(spec.seed, "minute", sequence) % 1_440)
                delay_days = 0
                if sequence % 47 == 0:
                    delay_days = 3 + _number(spec.seed, "delay", sequence) % 45
                if sequence % 509 == 0:
                    delay_days += 120 + _number(spec.seed, "late", sequence) % 180
                role = LongHorizonSignalRole.ROUTINE
                duplicate_of: str | None = None
                supersedes: str | None = None
                revision = "r1"
                predecessor: str | None = None
                item_key = f"routine-{source.source_key}-{sequence:06d}"
                content = _routine_content(
                    source,
                    occurred_date,
                    person,
                    project,
                    customer,
                    vendor,
                    sequence,
                    include_source_description=(
                        manifest.generator_version == MassiveCompanyGenerator.VERSION
                    ),
                )
                author_id = person.entity_id
                signal_occurred = occurred
                signal_arrived = occurred + timedelta(days=delay_days)
                signal_entity_ids: tuple[str, ...] = (
                    person.entity_id,
                    project.entity_id,
                    customer.entity_id,
                    vendor.entity_id,
                )
                signal_attributes: tuple[tuple[str, str], ...] = (
                    ("operational_noise", "true"),
                    ("provider", source.provider_name),
                    ("source_category", source.category),
                    ("synthetic_native_id", f"{source.source_key}-{sequence:08d}"),
                    ("weekday", occurred_date.strftime("%A")),
                )
                if manifest.generator_version == self.STATE_ONLY_TEMPORAL_VERSION:
                    if sequence % 173 == 0:
                        signal_attributes += (("quality.ambiguous_event_time", "true"),)
                    elif sequence % 211 == 0:
                        signal_attributes += (("quality.missing_owner", "true"),)
                    elif sequence % 233 == 0:
                        signal_attributes += (("quality.stale_replica", "true"),)
                if sequence and sequence % 67 == 0:
                    original = signals[-1]
                    role = LongHorizonSignalRole.DUPLICATE
                    duplicate_of = original.signal_id
                    source = sources_by_key(sources)[original.source_key]
                    item_key = original.source_item_key
                    revision = original.revision_key
                    predecessor = original.predecessor_revision_key
                    content = original.content
                    author_id = original.author_id
                    signal_entity_ids = original.entity_ids
                    signal_occurred = original.occurred_at
                    signal_arrived = max(signal_arrived, signal_occurred)
                    signal_attributes = original.attributes
                elif sequence >= 10 and sequence % 89 == 0:
                    original = next(
                        item
                        for item in reversed(signals)
                        if sources_by_key(sources)[item.source_key].revision_capability
                        != RevisionCapability.IMMUTABLE_EVENT
                        and item.revision_key == "r1"
                        and item.role == LongHorizonSignalRole.ROUTINE
                    )
                    role = LongHorizonSignalRole.REVISION
                    source = sources_by_key(sources)[original.source_key]
                    item_key = original.source_item_key
                    revision = "r2"
                    predecessor = original.revision_key
                    supersedes = original.signal_id
                    content = (
                        original.content
                        + " Correction: the earlier operational count was provisional."
                    )
                    author_id = original.author_id
                    signal_entity_ids = original.entity_ids
                    signal_attributes = original.attributes
                elif sequence and sequence % 131 == 0:
                    role = LongHorizonSignalRole.PERSPECTIVE_CONFLICT
                    content = (
                        f"Unverified {person.canonical_name} perspective: {project.canonical_name} "
                        f"may be blocked by {vendor.canonical_name}; no accountable owner "
                        "confirmed it."
                    )
                signal_id = _id("sig", spec.partition.value, spec.seed, "routine", sequence)
                signals.append(
                    LongHorizonSignal(
                        partition=spec.partition,
                        company_id=spec.company_id,
                        ordinal=1,
                        signal_id=signal_id,
                        occurred_at=signal_occurred,
                        arrived_at=signal_arrived,
                        source_key=source.source_key,
                        source_instance_id=source.source_instance_id(spec.company_id),
                        source_item_key=item_key,
                        source_locator=_source_locator(spec, source, item_key, revision),
                        revision_key=revision,
                        predecessor_revision_key=predecessor,
                        evidence_kind=source.evidence_kind,
                        required_compartments=source.default_compartments,
                        author_id=author_id,
                        role=role,
                        content=content,
                        entity_ids=signal_entity_ids,
                        duplicate_of=duplicate_of,
                        supersedes_signal_id=supersedes,
                        attributes=signal_attributes,
                    )
                )
        return signals

    def _long_document_drafts(
        self,
        manifest: LongHorizonCorpusManifest,
        spec: LongHorizonCompanySpec,
        sources: tuple[LongHorizonSource, ...],
        entities: tuple[LongHorizonEntity, ...],
    ) -> list[LongHorizonSignal]:
        by_source = sources_by_key(sources)
        people = tuple(item for item in entities if item.entity_type == "person")
        projects = tuple(item for item in entities if item.entity_type == "project")
        products = tuple(item for item in entities if item.entity_type == "product")
        customers = tuple(item for item in entities if item.entity_type == "customer")
        vendors = tuple(item for item in entities if item.entity_type == "vendor")
        days = (manifest.end_date - manifest.start_date).days + 1
        drafts: list[LongHorizonSignal] = []
        for index in range(48):
            source = by_source["wiki" if index % 2 == 0 else "document_drive"]
            kind = _LONG_DOCUMENT_KINDS[index % len(_LONG_DOCUMENT_KINDS)]
            author = people[_number(spec.seed, "long-document-author", index) % len(people)]
            project = projects[_number(spec.seed, "long-document-project", index) % len(projects)]
            product = products[_number(spec.seed, "long-document-product", index) % len(products)]
            customer = customers[
                _number(spec.seed, "long-document-customer", index) % len(customers)
            ]
            vendor = vendors[_number(spec.seed, "long-document-vendor", index) % len(vendors)]
            day_offset = index * (days - 1) // 47
            occurred = datetime.combine(
                manifest.start_date + timedelta(days=day_offset),
                datetime.min.time(),
                tzinfo=UTC,
            ) + timedelta(hours=8 + index % 9, minutes=(index * 17) % 60)
            delay_days = 0 if index % 9 else 7 + index % 31
            document_id = f"DOC-{spec.seed % 10_000:04d}-{index + 1:04d}"
            title = _long_document_title(
                kind,
                project.canonical_name,
                product.canonical_name,
                customer.canonical_name,
                occurred.date(),
            )
            content = _long_document_content(
                company_name=spec.company_name,
                document_id=document_id,
                title=title,
                kind=kind,
                occurred=occurred.date(),
                author=author,
                project=project,
                product=product,
                customer=customer,
                vendor=vendor,
                index=index,
                seed=spec.seed,
            )
            compartments = {
                "incident_postmortem": ("security",),
                "operating_review": ("executive",),
            }.get(kind, ())
            item_key = f"long-document-{index + 1:03d}"
            drafts.append(
                LongHorizonSignal(
                    partition=spec.partition,
                    company_id=spec.company_id,
                    ordinal=1,
                    signal_id=_id("sig", spec.partition.value, spec.seed, "long-document", index),
                    occurred_at=occurred,
                    arrived_at=occurred + timedelta(days=delay_days),
                    source_key=source.source_key,
                    source_instance_id=source.source_instance_id(spec.company_id),
                    source_item_key=item_key,
                    source_locator=_source_locator(spec, source, item_key, "r1"),
                    revision_key="r1",
                    evidence_kind=EvidenceKind.DOCUMENT,
                    required_compartments=compartments,
                    author_id=author.entity_id,
                    role=LongHorizonSignalRole.LONG_DOCUMENT,
                    content=content,
                    entity_ids=(
                        author.entity_id,
                        project.entity_id,
                        product.entity_id,
                        customer.entity_id,
                        vendor.entity_id,
                    ),
                    attributes=(
                        ("character_count", str(len(content))),
                        ("corpus_document_id", document_id),
                        ("document_kind", kind),
                        ("document_title", title),
                        ("long_document", "true"),
                        ("provider", source.provider_name),
                        ("source_category", source.category),
                        ("synthetic_native_id", item_key),
                        ("word_count", str(len(content.split()))),
                    ),
                )
            )
        return drafts

    def _story_drafts(
        self,
        manifest: LongHorizonCorpusManifest,
        spec: LongHorizonCompanySpec,
        sources: tuple[LongHorizonSource, ...],
        entities: tuple[LongHorizonEntity, ...],
    ) -> tuple[list[LongHorizonSignal], list[LongHorizonOracleEvent]]:
        by_source = sources_by_key(sources)
        people = tuple(item for item in entities if item.entity_type == "person")
        subjects = tuple(
            item
            for item in entities
            if item.entity_type in {"project", "customer", "vendor", "product"}
        )
        days = (manifest.end_date - manifest.start_date).days + 1
        signals: list[LongHorizonSignal] = []
        oracle: list[LongHorizonOracleEvent] = []
        arc_index = 0
        for template_key, predicate, stage_sources in _STORY_TEMPLATES:
            for instance in range(manifest.arc_instances_per_template):
                subject = subjects[_number(spec.seed, template_key, instance) % len(subjects)]
                arc_id = f"{template_key}-{instance + 1:02d}-{subject.entity_id}"
                start_day = (arc_index * 23 + _number(spec.seed, "arc-start", arc_index) % 31) % (
                    days - 370
                )
                previous_meaning: str | None = None
                basis_ids: list[str] = []
                for stage, source_key in enumerate(stage_sources):
                    occurred = datetime.combine(
                        manifest.start_date + timedelta(days=start_day + stage * 61),
                        datetime.min.time(),
                        tzinfo=UTC,
                    ) + timedelta(hours=9 + stage)
                    source = by_source[source_key]
                    author = people[_number(spec.seed, arc_id, stage) % len(people)]
                    meaning = _story_meaning(
                        template_key, subject.canonical_name, stage, occurred.date(), instance
                    )
                    primary_id = _id(
                        "sig", spec.partition.value, spec.seed, arc_id, stage, "primary"
                    )
                    basis_ids = [primary_id]
                    operation = OracleOperation.REMEMBER if stage == 0 else OracleOperation.REPLACE
                    expected = ExpectedEffect.REMEMBER if stage == 0 else ExpectedEffect.REPLACE
                    fact = LongHorizonFact(
                        fact_key=f"{arc_id}:{predicate}",
                        subject_id=subject.entity_id,
                        predicate=predicate,
                        meaning=meaning,
                        basis_signal_ids=tuple(basis_ids),
                        required_compartments=source.default_compartments,
                        version=stage + 1,
                    )
                    signals.append(
                        _story_signal(
                            spec,
                            source,
                            subject,
                            author,
                            arc_id,
                            stage,
                            primary_id,
                            occurred,
                            meaning,
                            LongHorizonSignalRole.STORY_PRIMARY,
                        )
                    )
                    oracle.append(
                        LongHorizonOracleEvent(
                            signal_id=primary_id,
                            signal_ordinal=1,
                            narrative_arc_id=arc_id,
                            expected_effects=frozenset({expected}),
                            operation=operation,
                            fact=fact,
                            predecessor_meaning=previous_meaning,
                            slots=(
                                SemanticSlot(
                                    label=f"{arc_id}-stage-{stage}",
                                    required_fragments=_meaning_fragments(meaning),
                                    forbidden_fragments=(previous_meaning,)
                                    if previous_meaning
                                    else (),
                                ),
                            ),
                        )
                    )
                    for secondary_index, role in enumerate(
                        (
                            LongHorizonSignalRole.STORY_CORROBORATION,
                            LongHorizonSignalRole.STORY_RUMOR,
                        ),
                        1,
                    ):
                        secondary_source = sources[
                            _number(spec.seed, arc_id, stage, secondary_index) % len(sources)
                        ]
                        secondary_id = _id(
                            "sig", spec.partition.value, spec.seed, arc_id, stage, secondary_index
                        )
                        secondary_meaning = (
                            f"Corroborating operational reference: {meaning}"
                            if role == LongHorizonSignalRole.STORY_CORROBORATION
                            else (
                                f"Unverified corridor rumor about {subject.canonical_name}; "
                                "do not treat this perspective as accountable authority."
                            )
                        )
                        signals.append(
                            _story_signal(
                                spec,
                                secondary_source,
                                subject,
                                author,
                                arc_id,
                                stage,
                                secondary_id,
                                occurred + timedelta(hours=secondary_index),
                                secondary_meaning,
                                role,
                            )
                        )
                        if role == LongHorizonSignalRole.STORY_CORROBORATION:
                            corroborated = fact.model_copy(
                                update={"basis_signal_ids": (primary_id, secondary_id)}
                            )
                            oracle.append(
                                LongHorizonOracleEvent(
                                    signal_id=secondary_id,
                                    signal_ordinal=1,
                                    narrative_arc_id=arc_id,
                                    expected_effects=frozenset({ExpectedEffect.NO_CHANGE}),
                                    operation=OracleOperation.NO_CHANGE,
                                    fact=corroborated,
                                    predecessor_meaning=meaning,
                                    slots=(
                                        SemanticSlot(
                                            label=f"{arc_id}-corroboration-{stage}",
                                            required_fragments=_meaning_fragments(meaning),
                                        ),
                                    ),
                                )
                            )
                    previous_meaning = meaning
                arc_index += 1
        return signals, oracle


def _sources(generator_version: str) -> tuple[LongHorizonSource, ...]:
    if generator_version not in MassiveCompanyGenerator.SUPPORTED_VERSIONS:
        raise ValueError("unsupported massive-company generator version")
    state_only = generator_version in {
        MassiveCompanyGenerator.STATE_ONLY_VERSION,
        MassiveCompanyGenerator.STATE_ONLY_TEMPORAL_VERSION,
    }
    return tuple(
        LongHorizonSource(
            source_key=item.key,
            provider_name=native_source_profile(item.key).provider_name,
            category=item.category,
            evidence_kind=item.kind,
            revision_capability=item.revision,
            semantic_role=(
                f"Synthetic {item.category} observation source"
                if state_only
                else f"Synthetic {item.category} operational record"
            ),
            authority_notes=(
                (_SOURCE_CATEGORY_DESCRIPTIONS[item.category] + " " if state_only else "")
                + "Authoritative only for fields owned by this source; human commentary remains "
                "a perspective."
            ),
            freshness_notes=(
                "Deterministic four-year synthetic source with explicit event and arrival time."
            ),
            default_compartments=item.compartments,
        )
        for item in _SOURCE_SPECS
    )


def _entities(spec: LongHorizonCompanySpec) -> tuple[LongHorizonEntity, ...]:
    entities: list[LongHorizonEntity] = []
    departments = (
        "Executive",
        "Engineering",
        "Product",
        "Security",
        "Finance",
        "Legal",
        "People",
        "Revenue",
        "Support",
        "Data",
        "Operations",
        "Marketing",
    )
    first_names = (
        "Avery",
        "Maya",
        "Ravi",
        "Elena",
        "Jordan",
        "Sam",
        "Nora",
        "Theo",
        "Iris",
        "Omar",
    )
    last_names = (
        "Chen",
        "Patel",
        "Torres",
        "Okafor",
        "Nguyen",
        "Smith",
        "Khan",
        "Park",
        "Diaz",
        "Miller",
    )
    for index in range(400):
        first = first_names[_number(spec.seed, "first", index) % len(first_names)]
        last = last_names[_number(spec.seed, "last", index) % len(last_names)]
        canonical = f"{first} {last} {index + 1:03d}"
        entities.append(
            LongHorizonEntity(
                entity_id=f"person-{index + 1:03d}",
                entity_type="person",
                canonical_name=canonical,
                aliases=(f"{first} {last}", f"{first[0]}. {last}", f"@{first.lower()}{index + 1}"),
                department=departments[index % len(departments)],
            )
        )
    for entity_type, count, prefix in (
        ("project", 32, "Project"),
        ("product", 16, "Product"),
        ("customer", 64, "Customer"),
        ("vendor", 32, "Vendor"),
    ):
        for index in range(count):
            token = hashlib.sha256(f"{spec.seed}:{entity_type}:{index}".encode()).hexdigest()[:6]
            canonical = f"{prefix} {token.upper()}"
            entities.append(
                LongHorizonEntity(
                    entity_id=f"{entity_type}-{index + 1:03d}",
                    entity_type=entity_type,
                    canonical_name=canonical,
                    aliases=(f"{prefix[0]}-{token[:3].upper()}", f"codename-{token}"),
                )
            )
    return tuple(entities)


def _routine_content(
    source: LongHorizonSource,
    occurred: date,
    person: LongHorizonEntity,
    project: LongHorizonEntity,
    customer: LongHorizonEntity,
    vendor: LongHorizonEntity,
    sequence: int,
    *,
    include_source_description: bool = True,
) -> str:
    statuses = ("queued", "in review", "blocked", "watching", "complete", "needs follow-up")
    status = statuses[sequence % len(statuses)]
    metric = 10 + sequence % 991
    voice = {
        "Executive": "Decision note",
        "Engineering": "Technical update",
        "Product": "Product readout",
        "Security": "Risk observation",
        "Finance": "Control note",
        "Legal": "Privileged working note",
        "People": "People-operations update",
        "Revenue": "Account update",
        "Support": "Customer-impact note",
        "Data": "Measurement note",
        "Operations": "Operating update",
        "Marketing": "Market feedback",
    }[person.department or "Operations"]
    native_detail = (
        " " + _SOURCE_CATEGORY_DESCRIPTIONS[source.category] if include_source_description else ""
    )
    quality_note = ""
    if sequence % 173 == 0:
        quality_note = " The native timestamp is ambiguous after a timezone conversion."
    elif sequence % 211 == 0:
        quality_note = " The owner field is empty even though the text names a participant."
    elif sequence % 233 == 0:
        quality_note = " This export was produced from a stale replica."
    return (
        f"[{source.provider_name}/{source.source_key}] {voice} by "
        f"{person.aliases[sequence % len(person.aliases)]} on {occurred.isoformat()}: "
        f"{project.canonical_name} is {status}; {customer.canonical_name} and "
        f"{vendor.canonical_name} "
        f"appear in the record. Operational metric {metric}.{native_detail}{quality_note}"
    )


def _long_document_title(
    kind: str,
    project: str,
    product: str,
    customer: str,
    occurred: date,
) -> str:
    year = occurred.year
    return {
        "detailed_project_plan": f"{project}: {year} integrated delivery plan",
        "customer_case_study": f"{customer} and {product}: adoption case study",
        "meeting_transcript": f"{project}: cross-functional working session transcript",
        "incident_postmortem": f"{product}: service incident postmortem",
        "technical_design": f"{product}: resilient workflow technical design",
        "operating_review": f"{project}: Q{(occurred.month - 1) // 3 + 1} operating review",
        "research_memo": f"{product}: market and workflow research memo",
        "operating_playbook": f"{project}: production operating playbook",
    }[kind]


def _long_document_content(
    *,
    company_name: str,
    document_id: str,
    title: str,
    kind: str,
    occurred: date,
    author: LongHorizonEntity,
    project: LongHorizonEntity,
    product: LongHorizonEntity,
    customer: LongHorizonEntity,
    vendor: LongHorizonEntity,
    index: int,
    seed: int,
) -> str:
    baseline = 40 + _number(seed, "doc-baseline", index) % 160
    target = baseline + 18 + _number(seed, "doc-target", index) % 90
    budget = 120_000 + _number(seed, "doc-budget", index) % 2_800_000
    risk_score = 2 + _number(seed, "doc-risk", index) % 8
    next_review = occurred + timedelta(days=42 + index % 35)
    prior_reference = (
        "No predecessor in this series" if index == 0 else f"DOC-{seed % 10_000:04d}-{index:04d}"
    )
    focus = {
        "detailed_project_plan": (
            "turn an approved outcome into sequenced work with measurable acceptance criteria",
            "whether the team can protect reliability while meeting the commercial date",
        ),
        "customer_case_study": (
            "reconstruct an adoption journey from the customer's problem through measured use",
            (
                "which improvements are attributable to the product rather than adjacent "
                "process change"
            ),
        ),
        "meeting_transcript": (
            "preserve the actual discussion, including uncertainty and disagreement",
            "whether scope, quality, and timing can be reconciled without hiding unresolved work",
        ),
        "incident_postmortem": (
            "explain impact and causal conditions without turning the review into blame",
            "which controls would have prevented or shortened the incident under realistic load",
        ),
        "technical_design": (
            "define a design whose invariants survive retries, partial failure, and growth",
            "which boundary should own ordering, identity, recovery, and operator visibility",
        ),
        "operating_review": (
            "compare commitments with actual operating evidence and force explicit decisions",
            "whether current variance is temporary execution noise or a structural planning error",
        ),
        "research_memo": (
            "synthesize interviews and observed behavior without overstating weak evidence",
            "which competing explanation should be tested before strategy or roadmap changes",
        ),
        "operating_playbook": (
            "make a recurring workflow executable by an unfamiliar on-call or operating team",
            "where the standard path must stop and escalate instead of improvising",
        ),
    }[kind]
    lines = [
        title,
        "",
        "DOCUMENT CONTROL",
        f"Document ID: {document_id}",
        f"Company: {company_name}",
        f"Document type: {kind.replace('_', ' ')}",
        f"Owner: {author.canonical_name} ({author.department})",
        f"Created: {occurred.isoformat()}",
        f"Next formal review: {next_review.isoformat()}",
        f"Status: {'Approved working baseline' if index % 3 else 'Draft for accountable review'}",
        f"Prior related document: {prior_reference}",
        (
            "Linked operating context: "
            f"{project.canonical_name}; {product.canonical_name}; {customer.canonical_name}; "
            f"{vendor.canonical_name}."
        ),
        "",
        "EXECUTIVE CONTEXT",
        (
            f"This document exists to {focus[0]}. It records a dated operating view, not an "
            f"eternal statement of truth. The central tension is {focus[1]}. The team starts from "
            f"a baseline of {baseline} measured units and a reviewed target of {target}; the "
            f"working investment envelope is ${budget:,}. Those figures are deliberately kept "
            "separate from forecasts, contractual commitments, and cash because the source systems "
            "for those concepts can disagree during normal operations."
        ),
        (
            f"The accountable owner is {author.canonical_name}. {project.canonical_name} is the "
            f"coordination boundary, {product.canonical_name} is the affected product, "
            f"{customer.canonical_name} supplies the strongest user perspective, and "
            f"{vendor.canonical_name} owns one external dependency. Readers should follow links "
            "to their native records before changing a decision. A mention here does not make a "
            "person or source authoritative outside the field it owns."
        ),
        "",
        "KNOWN AMBIGUITIES",
        (
            "Three disagreements are intentionally unresolved at publication. The schedule uses "
            "the program team's dependency dates while the engineering tracker still shows an "
            "older estimate. Customer interview notes describe perceived time savings, whereas "
            "the analytics export measures completed workflows. The vendor marks its integration "
            "ready, but internal security evidence covers only the tested configuration. These are "
            "investigation prompts, not reasons to average incompatible values."
        ),
    ]
    sections = _LONG_DOCUMENT_SECTIONS[kind]
    for section_index, section in enumerate(sections, 1):
        section_metric = baseline + section_index * 7 + index % 13
        checkpoint_date = occurred + timedelta(days=section_index * 21 + index % 11)
        lines.extend(
            [
                "",
                section.upper(),
                (
                    f"The {section} view binds {project.canonical_name} to a concrete checkpoint "
                    f"on {checkpoint_date.isoformat()}. The working measure is {section_metric}, "
                    f"against the document target of {target}. {author.canonical_name} owns the "
                    "decision record, but delivery ownership stays with the named workstream. "
                    "Completion requires an observable result, a source link, and confirmation by "
                    "someone who did not perform the change. A green status without those three "
                    "items is treated as a progress report rather than accepted completion."
                ),
                (
                    f"The primary dependency is {vendor.canonical_name}; the user-impact check is "
                    f"anchored to {customer.canonical_name}; and the technical boundary is "
                    f"{product.canonical_name}. The team considered a faster path that would defer "
                    "verification, but retained the staged path because rollback evidence and "
                    "identity continuity matter more than a cosmetically earlier date. If the "
                    f"risk score reaches {risk_score}/10 or the checkpoint slips by more than "
                    "ten business days, the owner must publish a revised scope, cost, and customer "
                    "impact statement instead of silently moving the milestone."
                ),
                (
                    "Evidence consulted for this section includes the current project tracker, the "
                    "latest approved design or policy, customer observations, operational "
                    "telemetry, "
                    "and the vendor's dated response. Chat summaries are useful for discovering "
                    "questions but cannot override an executed agreement, verified deployment, "
                    "audited ledger entry, or accountable decision. Where two sources conflict, "
                    "both are preserved with their dates and authority domains until a later "
                    "record "
                    "resolves the difference."
                ),
            ]
        )
        if kind == "meeting_transcript" and section_index == 2:
            lines.extend(_meeting_transcript(author, project, product, customer, vendor, target))
        elif kind == "customer_case_study" and section_index == 5:
            lines.extend(
                [
                    (
                        f'Customer interview excerpt — "Before {product.canonical_name}, our team '
                        f"spent most of Monday reconciling handoffs. The strongest change was not "
                        f'the headline metric; it was that owners could explain why a case moved."'
                    ),
                    (
                        f"Researcher note: {customer.canonical_name} supplied the quote after a "
                        "facilitated interview. It is a perspective, not a controlled causal "
                        "result; "
                        "usage telemetry and the before/after operational sample are recorded "
                        "separately so later reviewers can challenge the interpretation."
                    ),
                ]
            )
        elif kind == "detailed_project_plan" and section_index == 3:
            lines.extend(
                [
                    (
                        "M1 / alignment — accountable scope and non-goals approved; exit: dated "
                        "decision log."
                    ),
                    (
                        "M2 / foundation — interfaces and ownership frozen; exit: contract tests "
                        "and rollback plan."
                    ),
                    (
                        "M3 / pilot — representative users complete the workflow; exit: raw "
                        "success/error sample."
                    ),
                    (
                        "M4 / readiness — support, security, finance, and operations sign-offs "
                        "recorded separately."
                    ),
                    (
                        "M5 / rollout — exposure grows in bounded steps; exit: target and "
                        "guardrail metrics stable."
                    ),
                    (
                        "M6 / adoption — operating ownership transfers; exit: two review cycles "
                        "without escalation."
                    ),
                ]
            )
        elif kind == "technical_design" and section_index == 3:
            lines.extend(
                [
                    (
                        "Data flow: source-native event -> immutable intake -> identity "
                        "resolution -> "
                        "bounded computation -> durable result -> observable publication."
                    ),
                    (
                        "Invariant I1: the same provider identity and revision is idempotent; "
                        "retries "
                        "must not create a second logical result."
                    ),
                    (
                        "Invariant I2: an acknowledgement follows durable state, never external "
                        "work "
                        "that cannot be reconstructed after a crash."
                    ),
                    (
                        "Invariant I3: access is applied before candidate selection and remains "
                        "closed "
                        "over every dependency used by a derived result."
                    ),
                    (
                        "Recovery: resume from the durable generation fence, replay deterministic "
                        "commands, and compare outcome digests before publishing."
                    ),
                ]
            )
        elif kind == "operating_review" and section_index == 1:
            lines.extend(
                [
                    (
                        f"Delivery predictability | baseline {baseline}% | current "
                        f"{baseline + 4}% | target {target}%"
                    ),
                    (
                        f"Workflow completion | baseline {baseline} | current "
                        f"{baseline + 11} | target {target}"
                    ),
                    (
                        "Customer escalation age | baseline 9.0 days | current 6.5 days | "
                        "target 4.0 days"
                    ),
                    "Change failure rate | baseline 8.2% | current 6.9% | guardrail below 5.0%",
                    "Unowned critical actions | baseline 7 | current 3 | target 0",
                    (
                        "Scorecard note: source cutoffs differ by up to three business days; "
                        "trends "
                        "are comparable, but the rows must not be summed into one health score."
                    ),
                ]
            )
        elif kind == "research_memo" and section_index == 2:
            lines.extend(
                [
                    (
                        "Sample: 18 customer operators, 7 administrators, 9 internal responders, "
                        "and 4 buyers."
                    ),
                    (
                        "Observed sessions: 26 complete workflows and 11 interrupted or "
                        "abandoned workflows."
                    ),
                    (
                        "Source quality: telemetry is behavioral; interviews explain motive; "
                        "neither substitutes for the other."
                    ),
                    (
                        "Selection caveat: active customers are overrepresented and two regions "
                        "supplied no interviews."
                    ),
                    (
                        "Competing hypothesis: faster completion may reflect training maturity "
                        "rather than product change."
                    ),
                ]
            )
        elif kind == "operating_playbook" and section_index == 3:
            lines.extend(
                [
                    (
                        "Step 1 — acknowledge the trigger, open the native record, and establish "
                        "exact identity."
                    ),
                    (
                        "Step 2 — classify severity and access scope; stop if authority or "
                        "visibility is unclear."
                    ),
                    (
                        "Step 3 — preserve the original evidence, then gather only the bounded "
                        "context needed."
                    ),
                    (
                        "Step 4 — execute the reversible action and record command ID, owner, "
                        "time, and outcome."
                    ),
                    (
                        "Step 5 — verify independently against the declared acceptance and "
                        "customer-impact checks."
                    ),
                    (
                        "Step 6 — publish a scoped update, schedule follow-up, and retain "
                        "unresolved disagreements."
                    ),
                ]
            )
        elif kind == "incident_postmortem" and section_index == 2:
            lines.extend(
                [
                    (
                        "09:07 UTC — latency alert crossed the sustained threshold; the initial "
                        "page fired."
                    ),
                    (
                        "09:14 UTC — the on-call isolated the affected workflow but not the "
                        "causal dependency."
                    ),
                    (
                        "09:31 UTC — a configuration rollback reduced errors while leaving "
                        "backlog pressure."
                    ),
                    (
                        "10:06 UTC — the team identified a retry amplification path at the "
                        "vendor boundary."
                    ),
                    (
                        "10:42 UTC — traffic was restored gradually with queue depth and "
                        "correctness checks."
                    ),
                    (
                        "12:18 UTC — customer impact ended; evidence preservation and review "
                        "work began."
                    ),
                ]
            )
    lines.extend(
        [
            "",
            "DECISION LOG",
            (
                f"D1 — Retain the staged operating path. Owner: {author.canonical_name}. "
                "Rationale: "
                "it keeps quality, access, cost, and rollback evidence visible at each boundary."
            ),
            (
                f"D2 — Treat {vendor.canonical_name} readiness as a dependency claim until the "
                "internal acceptance suite passes against the exact production configuration."
            ),
            (
                f"D3 — Use {customer.canonical_name} feedback to prioritize investigation while "
                "keeping attribution claims contingent on telemetry and a comparable baseline."
            ),
            "",
            "RISK REGISTER",
            (
                f"R1 / score {risk_score}: schedule pressure may collapse verification into the "
                f"launch step. Mitigation: freeze acceptance evidence {14 + index % 8} days before "
                "the external date and require an explicit exception decision."
            ),
            (
                "R2 / score 6: a native-source revision may arrive after a summary has circulated. "
                "Mitigation: preserve source identity and revision lineage, then correct the "
                "derived "
                "view without rewriting what earlier readers could see."
            ),
            (
                "R3 / score 5: access-restricted details may leak through a broad synthesis. "
                "Mitigation: apply access before retrieval, keep citations bound to issued "
                "evidence, "
                "and publish a narrower public explanation when necessary."
            ),
            "",
            "ACTION REGISTER",
            (
                f"A1 — {author.canonical_name}: publish checkpoint evidence by "
                f"{next_review.isoformat()}."
            ),
            (
                f"A2 — {project.canonical_name} delivery lead: reconcile tracker dates with the "
                f"accepted dependency plan within {5 + index % 6} business days."
            ),
            (
                f"A3 — {product.canonical_name} operator: run the failure and rollback exercise "
                "and attach the raw output, not only a pass/fail summary."
            ),
            (
                f"A4 — {customer.canonical_name} partner: validate the user-impact narrative and "
                "mark statements that reflect opinion rather than measured behavior."
            ),
            "",
            "APPENDIX: REVIEW QUESTIONS",
            (
                "1. Which claims changed since the prior related document, and which source "
                "owns each change?"
            ),
            "2. Can a new team member reproduce the decision from the cited native records?",
            (
                "3. What evidence would falsify the preferred explanation or invalidate the "
                "current plan?"
            ),
            (
                "4. Are delayed, revised, duplicated, or access-restricted records represented "
                "honestly?"
            ),
            (
                "5. Does the next checkpoint measure an outcome, or merely the completion of "
                "an activity?"
            ),
            "",
            (
                f"End of {document_id}. This snapshot was authored on {occurred.isoformat()} and "
                f"must be re-evaluated after {next_review.isoformat()} or any material correction."
            ),
        ]
    )
    return "\n".join(lines)


def _meeting_transcript(
    author: LongHorizonEntity,
    project: LongHorizonEntity,
    product: LongHorizonEntity,
    customer: LongHorizonEntity,
    vendor: LongHorizonEntity,
    target: int,
) -> list[str]:
    speakers = (
        author.canonical_name,
        "Engineering lead",
        "Product lead",
        "Customer operations lead",
        "Security reviewer",
        "Finance partner",
    )
    statements = (
        (
            f"The tracker says {project.canonical_name} is on plan, but two dependencies have "
            "no accepted evidence."
        ),
        (
            f"For {product.canonical_name}, the safe path is staged rollout with a reversible "
            "boundary."
        ),
        (
            f"The target of {target} is useful only if the metric definition remains stable "
            "through launch."
        ),
        (
            f"{customer.canonical_name} cares about explainable handoffs more than the announced "
            "feature count."
        ),
        (
            f"{vendor.canonical_name} supplied a readiness date, but the tested configuration "
            "is narrower."
        ),
        "I disagree with marking this green; we have progress, not independent verification.",
        "Can we separate the commercial commitment from the engineering confidence interval?",
        "The open question is ownership during rollback, not who owns the happy-path deployment.",
        "We should retain the earlier estimate in the record and publish why this one changed.",
        "Decision: keep scope, move the optional integration, and protect the verification window.",
        "Action: attach raw test output and customer-impact assumptions before the next review.",
        (
            "No objection, provided access-restricted incident details stay in the controlled "
            "appendix."
        ),
    )
    transcript: list[str] = []
    for turn in range(24):
        minute = turn * 3
        transcript.append(
            f"[{9 + minute // 60:02d}:{minute % 60:02d}] "
            f"{speakers[turn % len(speakers)]}: {statements[turn % len(statements)]}"
        )
    return transcript


def _source_locator(
    spec: LongHorizonCompanySpec,
    source: LongHorizonSource,
    item_key: str,
    revision: str,
) -> str:
    return f"synthetic://{spec.company_id}/{source.source_key}/{item_key}?revision={revision}"


def _story_signal(
    spec: LongHorizonCompanySpec,
    source: LongHorizonSource,
    subject: LongHorizonEntity,
    author: LongHorizonEntity,
    arc_id: str,
    stage: int,
    signal_id: str,
    occurred: datetime,
    content: str,
    role: LongHorizonSignalRole,
) -> LongHorizonSignal:
    delay = 0 if role == LongHorizonSignalRole.STORY_PRIMARY else (stage + 1) * 2
    item_key = f"{arc_id}-stage-{stage:02d}-{source.source_key}-{role.value}"
    return LongHorizonSignal(
        partition=spec.partition,
        company_id=spec.company_id,
        ordinal=1,
        signal_id=signal_id,
        occurred_at=occurred,
        arrived_at=occurred + timedelta(days=delay),
        source_key=source.source_key,
        source_instance_id=source.source_instance_id(spec.company_id),
        source_item_key=item_key,
        source_locator=_source_locator(
            spec,
            source,
            item_key,
            "r1",
        ),
        revision_key="r1",
        evidence_kind=source.evidence_kind,
        required_compartments=source.default_compartments,
        author_id=author.entity_id,
        role=role,
        content=content,
        entity_ids=(author.entity_id, subject.entity_id),
        narrative_arc_id=arc_id,
        attributes=(
            ("provider", source.provider_name),
            ("semantic_story", "true"),
            ("stage", str(stage)),
        ),
    )


def _story_meaning(
    template: str,
    subject: str,
    stage: int,
    occurred: date,
    instance: int,
) -> str:
    values = {
        "launch": (
            "is proposed for discovery",
            "received board approval",
            "is delayed by integration risk",
            "is blocked pending security remediation",
            "has restored launch approval",
            "launched generally",
        ),
        "forecast": (
            "has an initial annual revenue forecast",
            "has a higher executive forecast",
            "has a board-approved forecast",
            "has a downside pipeline revision",
            "has a finance-approved recovery forecast",
            "closed at the audited annual actual",
        ),
        "enterprise_deal": (
            "entered enterprise pipeline",
            "received a verbal customer commitment",
            "is blocked on contract language",
            "passed customer security review",
            "was activated in billing",
            "renewed under signed terms",
        ),
        "incident": (
            "triggered an availability alert",
            "was initially attributed to network saturation",
            "was publicly acknowledged without a confirmed cause",
            "was traced to an expired service credential rather than network saturation",
            "has completed credential-rotation remediation",
            "closed with monitoring and rotation controls verified",
        ),
        "security": (
            "has a newly detected critical finding",
            "has an unverified claim that the finding is a false positive",
            "has a confirmed exploitable finding",
            "has a merged patch awaiting verification",
            "has verified remediation",
            "closed the finding with audit evidence",
        ),
        "leadership": (
            "has an unconfirmed leadership rumor",
            "has an interim accountable leader",
            "has an executive-announced permanent leader",
            "has board-ratified leadership authority",
            "has updated organizational ownership",
            "has a publicly announced accountable leader",
        ),
        "hiring": (
            "has a proposed headcount plan",
            "opened approved roles",
            "has executive-approved hiring",
            "has a finance-imposed hiring freeze",
            "reopened only critical roles",
            "filled the critical roles in HRIS",
        ),
        "vendor": (
            "entered vendor evaluation",
            "became the preferred vendor",
            "signed a restricted contract",
            "caused a service degradation under investigation",
            "has a finance-approved termination",
            "was replaced in the target architecture",
        ),
        "compliance": (
            "entered compliance review",
            "has an evidence request in progress",
            "received a material control finding",
            "has an approved remediation owner and deadline",
            "passed remediation verification",
            "closed the audit finding",
        ),
        "experiment": (
            "started a controlled experiment",
            "showed a preliminary positive result",
            "has a warehouse-detected sample imbalance",
            "no longer supports the preliminary uplift after correction",
            "was stopped as inconclusive",
            "is excluded from roadmap justification",
        ),
        "pricing": (
            "has a draft pricing proposal",
            "has a finance-reviewed pricing model",
            "received executive pricing approval",
            "has an effective CRM rollout date",
            "is active for new billing accounts",
            "is documented for customers",
        ),
        "migration": (
            "has an architecture migration proposal",
            "entered funded portfolio planning",
            "started a production pilot",
            "rolled back after a data-integrity defect",
            "resumed after a verified correction",
            "completed with a tested operating runbook",
        ),
    }[template][stage]
    amount = 20 + instance * 7 + stage * 3
    return f"{subject} {values} on {occurred.isoformat()} with tracked value {amount}."


def _meaning_fragments(meaning: str) -> tuple[str, ...]:
    words = meaning.rstrip(".").split()
    return (" ".join(words[:3]), " ".join(words[-5:]))


def _checkpoints(
    manifest: LongHorizonCorpusManifest,
    spec: LongHorizonCompanySpec,
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
) -> tuple[LongHorizonCheckpoint, ...]:
    event_by_ordinal: dict[int, list[LongHorizonOracleEvent]] = {}
    for item in oracle:
        event_by_ordinal.setdefault(item.signal_ordinal, []).append(item)
    terminal_ordinals = {
        max(item.signal_ordinal for item in oracle if item.narrative_arc_id == arc)
        for arc in {item.narrative_arc_id for item in oracle}
    }
    quarterly_dates = tuple(
        manifest.start_date + timedelta(days=offset)
        for offset in range(89, (manifest.end_date - manifest.start_date).days + 1, 90)
    )
    quarterly_ordinals = {
        max(
            (item.ordinal for item in signals if item.arrived_at.date() <= checkpoint_date),
            default=1,
        )
        for checkpoint_date in quarterly_dates
    }
    checkpoint_ordinals = sorted(terminal_ordinals | quarterly_ordinals)
    state: dict[str, LongHorizonFact] = {}
    forbidden_by_fact: dict[str, tuple[str, ...]] = {}
    checkpoints: list[LongHorizonCheckpoint] = []
    next_checkpoint = iter(checkpoint_ordinals)
    wanted = next(next_checkpoint, None)
    for signal in signals:
        for event in event_by_ordinal.get(signal.ordinal, ()):
            if event.operation == OracleOperation.RETIRE:
                state.pop(event.fact.fact_key, None)
            else:
                state[event.fact.fact_key] = event.fact
            if event.operation == OracleOperation.REPLACE and event.predecessor_meaning:
                forbidden_by_fact[event.fact.fact_key] = _meaning_fragments(
                    event.predecessor_meaning
                )
        if wanted != signal.ordinal:
            continue
        facts = tuple(sorted(state.values(), key=lambda item: item.fact_key))
        digest = _records_digest(facts)
        visible = Counter[str]()
        public = 0
        for fact in facts:
            if not fact.required_compartments:
                public += 1
            for compartment in fact.required_compartments:
                visible[compartment] += 1
        focus_keys = tuple(item.fact.fact_key for item in event_by_ordinal.get(signal.ordinal, ()))
        questions = _checkpoint_questions(
            spec,
            signal,
            facts,
            focus_keys,
            forbidden_by_fact,
        )
        checkpoints.append(
            LongHorizonCheckpoint(
                checkpoint_id=f"{spec.company_id}-checkpoint-{len(checkpoints) + 1:03d}",
                after_ordinal=signal.ordinal,
                as_of=signal.arrived_at,
                current_facts=facts,
                current_fact_digest=digest,
                public_fact_count=public,
                compartment_fact_counts=dict(sorted(visible.items())),
                questions=questions,
            )
        )
        wanted = next(next_checkpoint, None)
    return tuple(checkpoints)


def _checkpoint_questions(
    spec: LongHorizonCompanySpec,
    signal: LongHorizonSignal,
    facts: tuple[LongHorizonFact, ...],
    focus_keys: tuple[str, ...],
    forbidden_by_fact: dict[str, tuple[str, ...]],
) -> tuple[LongHorizonQuestion, ...]:
    if not facts:
        return ()
    by_key = {item.fact_key: item for item in facts}
    selected = [by_key[key] for key in dict.fromkeys(focus_keys) if key in by_key]
    selected.extend(item for item in reversed(facts) if item.fact_key not in focus_keys)
    selected = selected[:3]
    return tuple(
        LongHorizonQuestion(
            question_id=f"{spec.company_id}-q-{signal.ordinal}-{index}",
            after_ordinal=signal.ordinal,
            as_of=signal.arrived_at,
            principal_compartments=fact.required_compartments,
            question=(
                f"What is the current {fact.predicate.replace('_', ' ')} for {fact.subject_id}?"
            ),
            required_fact_keys=(fact.fact_key,),
            required_fragments=_meaning_fragments(fact.meaning),
            forbidden_fragments=forbidden_by_fact.get(fact.fact_key, ()),
        )
        for index, fact in enumerate(selected, 1)
    )


def _metrics(
    spec: LongHorizonCompanySpec,
    sources: tuple[LongHorizonSource, ...],
    entities: tuple[LongHorizonEntity, ...],
    native_records: tuple[NativeSourceRecord, ...],
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
    checkpoints: tuple[LongHorizonCheckpoint, ...],
) -> LongHorizonMetrics:
    roles = Counter(item.role for item in signals)
    source_counts = Counter(item.source_key for item in signals)
    long_documents = tuple(
        item for item in signals if dict(item.attributes).get("long_document") == "true"
    )
    story_signals: dict[str, list[LongHorizonSignal]] = {}
    for signal in signals:
        if signal.narrative_arc_id is not None:
            story_signals.setdefault(signal.narrative_arc_id, []).append(signal)
    compartments = Counter(
        compartment for item in signals for compartment in item.required_compartments
    )
    return LongHorizonMetrics(
        company_id=spec.company_id,
        partition=spec.partition,
        signal_count=len(signals),
        native_record_count=len(native_records),
        native_profile_count=len({item.source_key for item in native_records}),
        source_channel_count=len(sources),
        entity_count=len(entities),
        narrative_arc_count=len({item.narrative_arc_id for item in oracle}),
        semantic_event_count=len(oracle),
        checkpoint_count=len(checkpoints),
        question_count=sum(len(item.questions) for item in checkpoints),
        duplicate_count=roles[LongHorizonSignalRole.DUPLICATE],
        revision_count=roles[LongHorizonSignalRole.REVISION],
        delayed_count=sum(item.arrived_at.date() > item.occurred_at.date() for item in signals),
        restricted_count=sum(bool(item.required_compartments) for item in signals),
        active_author_count=len({item.author_id for item in signals}),
        cross_source_arc_count=sum(
            len({item.source_key for item in items}) >= 3 for items in story_signals.values()
        ),
        perspective_conflict_count=roles[LongHorizonSignalRole.PERSPECTIVE_CONFLICT],
        extreme_delay_count=sum(
            (item.arrived_at - item.occurred_at) >= timedelta(days=120) for item in signals
        ),
        access_compartment_count=len(compartments),
        longest_arc_days=max(
            (max(item.occurred_at for item in items) - min(item.occurred_at for item in items)).days
            for items in story_signals.values()
        ),
        time_span_days=(
            max(item.occurred_at for item in signals) - min(item.occurred_at for item in signals)
        ).days,
        long_document_count=len(long_documents),
        notion_long_document_count=sum(item.source_key == "wiki" for item in long_documents),
        google_docs_long_document_count=sum(
            item.source_key == "document_drive" for item in long_documents
        ),
        minimum_long_document_characters=min(len(item.content) for item in long_documents),
        total_long_document_characters=sum(len(item.content) for item in long_documents),
        role_counts=dict(sorted(roles.items(), key=lambda item: item[0].value)),
        source_counts=dict(sorted(source_counts.items())),
        compartment_counts=dict(sorted(compartments.items())),
        signal_digest=_records_digest(signals),
        native_record_digest=_records_digest(native_records),
        oracle_digest=_records_digest(oracle),
        checkpoint_digest=_records_digest(checkpoints),
    )


def assert_long_horizon_minimums(
    metrics: LongHorizonMetrics,
    minimums: LongHorizonMinimums,
) -> None:
    actual = {
        "signals_per_company": metrics.signal_count,
        "source_channels": metrics.source_channel_count,
        "entities_per_company": metrics.entity_count,
        "narrative_arcs_per_company": metrics.narrative_arc_count,
        "semantic_events_per_company": metrics.semantic_event_count,
        "checkpoints_per_company": metrics.checkpoint_count,
        "questions_per_company": metrics.question_count,
        "duplicate_signals_per_company": metrics.duplicate_count,
        "revision_signals_per_company": metrics.revision_count,
        "delayed_signals_per_company": metrics.delayed_count,
        "restricted_signals_per_company": metrics.restricted_count,
        "active_authors_per_company": metrics.active_author_count,
        "cross_source_arcs_per_company": metrics.cross_source_arc_count,
        "perspective_conflicts_per_company": metrics.perspective_conflict_count,
        "extreme_delays_per_company": metrics.extreme_delay_count,
        "access_compartments_per_company": metrics.access_compartment_count,
        "longest_arc_days": metrics.longest_arc_days,
        "long_documents_per_company": metrics.long_document_count,
        "notion_long_documents_per_company": metrics.notion_long_document_count,
        "google_docs_long_documents_per_company": metrics.google_docs_long_document_count,
        "minimum_long_document_characters": metrics.minimum_long_document_characters,
    }
    required = minimums.model_dump()
    failed = tuple(
        f"{key}={actual[key]}<{value}" for key, value in required.items() if actual[key] < value
    )
    if failed:
        raise ValueError("long-horizon corpus minimums failed: " + ", ".join(failed))


def validate_generated_long_horizon_company(
    generated: GeneratedLongHorizonCompany,
) -> None:
    """Prove raw normalization, referential integrity, isolation, and checkpoints."""

    source_by_key = sources_by_key(generated.sources)
    if len(source_by_key) != len(generated.sources):
        raise ValueError("long-horizon source keys must be unique")
    entity_by_id = {item.entity_id: item for item in generated.entities}
    entity_ids = set(entity_by_id)
    if len(entity_ids) != len(generated.entities):
        raise ValueError("long-horizon entity IDs must be unique")
    signal_by_id = {item.signal_id: item for item in generated.signals}
    if len(signal_by_id) != len(generated.signals):
        raise ValueError("long-horizon signal IDs must be unique")
    if tuple(item.ordinal for item in generated.signals) != tuple(
        range(1, len(generated.signals) + 1)
    ):
        raise ValueError("long-horizon signal ordinals must be contiguous")
    if generated.signals != tuple(
        sorted(
            generated.signals,
            key=lambda item: (item.arrived_at, item.occurred_at, item.signal_id),
        )
    ):
        raise ValueError("long-horizon signals must be frozen in arrival order")
    record_by_id = {item.delivery_id: item for item in generated.native_records}
    if len(record_by_id) != len(generated.native_records):
        raise ValueError("long-horizon native delivery IDs must be unique")
    if tuple(record_by_id) != tuple(signal_by_id):
        raise ValueError("long-horizon native records must exactly cover the signal stream")
    profile_keys = {item.source_key for item in native_source_profiles()}
    if profile_keys != set(source_by_key):
        raise ValueError("long-horizon sources differ from the native adapter registry")

    forbidden_provider_fields = {
        "expected_effects",
        "operation",
        "fact",
        "slots",
        "predecessor_meaning",
        "required_fact_keys",
    }
    tenant_id = long_horizon_tenant(generated.spec)
    descriptors = tuple(
        item.descriptor(tenant_id, generated.spec.company_id) for item in generated.sources
    )
    if len({item.source_instance_id for item in descriptors}) != len(descriptors):
        raise ValueError("long-horizon source descriptors must have unique instances")
    author_reference_owners: dict[tuple[str, str], str] = {}
    evidence_revision_payloads: dict[tuple[str, str, str], EvidenceCandidate] = {}
    for signal in generated.signals:
        source = source_by_key.get(signal.source_key)
        if source is None:
            raise ValueError(f"unknown long-horizon source: {signal.source_key}")
        if signal.company_id != generated.spec.company_id:
            raise ValueError("long-horizon signal company differs from its company spec")
        if signal.partition != generated.spec.partition:
            raise ValueError("long-horizon signal partition differs from its company spec")
        if signal.source_instance_id != source.source_instance_id(generated.spec.company_id):
            raise ValueError("long-horizon signal source-instance binding is invalid")
        if signal.evidence_kind != source.evidence_kind:
            raise ValueError("long-horizon signal Evidence kind differs from its source")
        if not set(signal.entity_ids) <= entity_ids or signal.author_id not in entity_ids:
            raise ValueError("long-horizon signal references an unknown entity")
        if entity_by_id[signal.author_id].entity_type != "person":
            raise ValueError("long-horizon signal author must reference a Person entity")
        if signal.author_id not in signal.entity_ids:
            raise ValueError("long-horizon signal author is absent from its entity set")
        if forbidden_provider_fields & signal.provider_view().keys():
            raise ValueError("long-horizon provider view leaked hidden oracle fields")
        record = record_by_id[signal.signal_id]
        if record.source_key != signal.source_key:
            raise ValueError("native source record differs from its signal source")
        if forbidden_provider_fields & _nested_document_keys(record.provider_view()):
            raise ValueError("native provider payload leaked hidden oracle fields")
        candidate = signal.evidence_candidate(tenant_id, record)
        expected_attributes = dict(signal.attributes)
        expected_attributes.setdefault(
            "native_signal_type",
            dict(candidate.attributes)["native_signal_type"],
        )
        if (
            candidate.content != signal.content
            or candidate.source_created_at != signal.occurred_at
            or candidate.source_locator != signal.source_locator
            or candidate.attributes != tuple(sorted(expected_attributes.items()))
            or candidate.access.required_compartments != frozenset(signal.required_compartments)
        ):
            raise ValueError(
                "native normalization differs from its frozen long-horizon signal: "
                f"{signal.source_key}/{signal.signal_id}"
            )
        revision_identity = (
            str(candidate.source_instance_id),
            candidate.source_item_key,
            candidate.revision_key,
        )
        existing_candidate = evidence_revision_payloads.setdefault(
            revision_identity,
            candidate,
        )
        if existing_candidate != candidate:
            raise ValueError("conflicting immutable Evidence identity in long-horizon corpus")
        if candidate.author_locator is None:
            raise ValueError("native long-horizon Evidence has no author locator")
        author_reference_key = (
            str(candidate.source_instance_id),
            candidate.author_locator,
        )
        previous_author = author_reference_owners.setdefault(
            author_reference_key,
            signal.author_id,
        )
        if previous_author != signal.author_id:
            raise ValueError(
                "provider-native author reference maps to multiple long-horizon entities"
            )
        attributes = dict(signal.attributes)
        if attributes.get("provider") != source.provider_name:
            raise ValueError("long-horizon signal provider metadata differs from its source")
        if "source_category" in attributes and attributes["source_category"] != source.category:
            raise ValueError("long-horizon signal category metadata differs from its source")
        if signal.duplicate_of is not None and signal.duplicate_of not in signal_by_id:
            raise ValueError("long-horizon duplicate references an unknown signal")
        if signal.duplicate_of is not None:
            original_record = record_by_id[signal.duplicate_of]
            original_signal = signal_by_id[signal.duplicate_of]
            if record.payload != original_record.payload:
                raise ValueError("native duplicate differs from its original provider payload")
            if candidate != original_signal.evidence_candidate(tenant_id, original_record):
                raise ValueError("long-horizon duplicate differs from its stable Evidence payload")
        if (
            signal.supersedes_signal_id is not None
            and signal.supersedes_signal_id not in signal_by_id
        ):
            raise ValueError("long-horizon revision supersedes an unknown signal")
        if (
            signal.supersedes_signal_id is not None
            and source.revision_capability == RevisionCapability.IMMUTABLE_EVENT
        ):
            raise ValueError("long-horizon revision uses an immutable-event source")
        if signal.role == LongHorizonSignalRole.REVISION:
            superseded_signal_id = signal.supersedes_signal_id
            if superseded_signal_id is None:  # guarded by the signal contract
                raise ValueError("long-horizon revision has no superseded signal")
            predecessor = signal_by_id[superseded_signal_id]
            if (
                signal.source_key != predecessor.source_key
                or signal.source_instance_id != predecessor.source_instance_id
                or signal.source_item_key != predecessor.source_item_key
                or signal.predecessor_revision_key != predecessor.revision_key
            ):
                raise ValueError(
                    "long-horizon revision differs from its superseded source identity"
                )
            if (
                signal.author_id != predecessor.author_id
                or signal.entity_ids != predecessor.entity_ids
            ):
                raise ValueError(
                    "long-horizon revision differs from its superseded author or entities"
                )
            non_native_attributes = tuple(
                item for item in signal.attributes if not item[0].startswith("native_")
            )
            predecessor_non_native_attributes = tuple(
                item for item in predecessor.attributes if not item[0].startswith("native_")
            )
            if non_native_attributes != predecessor_non_native_attributes:
                raise ValueError(
                    "long-horizon revision differs from its superseded source metadata"
                )

    long_documents = tuple(
        item for item in generated.signals if dict(item.attributes).get("long_document") == "true"
    )
    if any(item.role != LongHorizonSignalRole.LONG_DOCUMENT for item in long_documents):
        raise ValueError("long document is not marked with the long-document signal role")
    if any(item.evidence_kind != EvidenceKind.DOCUMENT for item in long_documents):
        raise ValueError("long document is not emitted as Document Evidence")
    if any(item.source_key not in {"wiki", "document_drive"} for item in long_documents):
        raise ValueError("long document uses an unsupported provider profile")
    if any(len(item.content) < 4_000 for item in long_documents):
        raise ValueError("long document is below the accepted content floor")

    events_by_ordinal: dict[int, list[LongHorizonOracleEvent]] = {}
    for event in generated.oracle:
        event_signal = signal_by_id.get(event.signal_id)
        if event_signal is None or event_signal.ordinal != event.signal_ordinal:
            raise ValueError("long-horizon oracle is not bound to its exact signal ordinal")
        if event_signal.role not in {
            LongHorizonSignalRole.STORY_PRIMARY,
            LongHorizonSignalRole.STORY_CORROBORATION,
        }:
            raise ValueError("long-horizon oracle attached to a non-semantic signal")
        if event_signal.narrative_arc_id != event.narrative_arc_id:
            raise ValueError("long-horizon oracle narrative arc differs from its signal")
        if not set(event.fact.basis_signal_ids) <= signal_by_id.keys():
            raise ValueError("long-horizon oracle fact references unknown Evidence")
        events_by_ordinal.setdefault(event.signal_ordinal, []).append(event)

    checkpoint_by_ordinal = {item.after_ordinal: item for item in generated.checkpoints}
    if len(checkpoint_by_ordinal) != len(generated.checkpoints):
        raise ValueError("long-horizon checkpoint ordinals must be unique")
    state: dict[str, LongHorizonFact] = {}
    visited_checkpoints = 0
    for signal in generated.signals:
        for event in events_by_ordinal.get(signal.ordinal, ()):
            if event.operation == OracleOperation.RETIRE:
                state.pop(event.fact.fact_key, None)
            else:
                state[event.fact.fact_key] = event.fact
        checkpoint = checkpoint_by_ordinal.get(signal.ordinal)
        if checkpoint is None:
            continue
        visited_checkpoints += 1
        facts = tuple(sorted(state.values(), key=lambda item: item.fact_key))
        if checkpoint.current_facts != facts:
            raise ValueError("long-horizon checkpoint differs from replayed oracle state")
        if checkpoint.current_fact_digest != _records_digest(facts):
            raise ValueError("long-horizon checkpoint fact digest is invalid")
        if checkpoint.as_of != signal.arrived_at:
            raise ValueError("long-horizon checkpoint time differs from its arrival boundary")
        fact_keys = {item.fact_key for item in facts}
        for question in checkpoint.questions:
            if question.after_ordinal != checkpoint.after_ordinal:
                raise ValueError("long-horizon question is bound to the wrong checkpoint")
            if not set(question.required_fact_keys) <= fact_keys:
                raise ValueError("long-horizon question references a non-current fact")
    if visited_checkpoints != len(generated.checkpoints):
        raise ValueError("long-horizon checkpoint is outside the signal stream")

    recomputed_metrics = _metrics(
        generated.spec,
        generated.sources,
        generated.entities,
        generated.native_records,
        generated.signals,
        generated.oracle,
        generated.checkpoints,
    )
    if recomputed_metrics != generated.metrics:
        raise ValueError("long-horizon stored metrics differ from generated records")


def materialize_long_horizon_corpus(
    manifest: LongHorizonCorpusManifest,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    output_dir.mkdir(parents=True, exist_ok=True)
    generator = MassiveCompanyGenerator()
    manifest_digest = _records_digest((manifest,))
    runtime_dir = output_dir / "runtime"
    oracle_dir = output_dir / "oracle"
    profile_records = native_source_profiles()
    profile_file = _write_jsonl_gzip(
        runtime_dir / "native-source-profiles.jsonl.gz",
        profile_records,
        output_dir,
    )
    companies: list[LongHorizonMaterializedCompany] = []
    for spec in manifest.companies:
        generated = generator.generate(manifest, spec)
        prefix = spec.partition.value
        files = {
            "sources": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-sources.jsonl.gz", generated.sources, output_dir
            ),
            "entities": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-entities.jsonl.gz", generated.entities, output_dir
            ),
            "native_records": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-native-records.jsonl.gz",
                generated.native_records,
                output_dir,
            ),
            "signals": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-signals.jsonl.gz", generated.signals, output_dir
            ),
            "oracle": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-oracle.jsonl.gz", generated.oracle, output_dir
            ),
            "checkpoints": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-checkpoints.jsonl.gz",
                generated.checkpoints,
                output_dir,
            ),
        }
        companies.append(
            LongHorizonMaterializedCompany(
                company=spec,
                metrics=generated.metrics,
                **files,
            )
        )
    frozen_companies = tuple(companies)
    digest = _materialized_corpus_digest(manifest_digest, profile_file, frozen_companies)
    result = LongHorizonMaterializedCorpus(
        generator_version=manifest.generator_version,
        manifest_digest=manifest_digest,
        native_profiles=profile_file,
        source_channel_count=len(profile_records),
        companies=frozen_companies,
        total_signals=sum(item.metrics.signal_count for item in companies),
        total_native_records=sum(item.metrics.native_record_count for item in companies),
        total_semantic_events=sum(item.metrics.semantic_event_count for item in companies),
        total_questions=sum(item.metrics.question_count for item in companies),
        corpus_digest=digest,
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


def iter_materialized(path: Path) -> Iterator[dict[str, object]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def validate_materialized_corpus(
    manifest: LongHorizonCorpusManifest,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    index_path = output_dir / "manifest.json"
    if not index_path.is_file():
        raise ValueError(
            f"Required historical corpus bundle is missing: {index_path}. "
            "Restore its immutable bundle before running historical qualification."
        )
    index = LongHorizonMaterializedCorpus.model_validate_json(
        index_path.read_text(encoding="utf-8")
    )
    if index.generator_version != manifest.generator_version:
        raise ValueError("materialized corpus generator version differs from its manifest")
    manifest_digest = _records_digest((manifest,))
    if index.manifest_digest != manifest_digest:
        raise ValueError("materialized corpus manifest digest differs from its manifest")
    if index.runtime_namespace == index.oracle_namespace:
        raise ValueError("runtime-visible and oracle corpus namespaces must differ")
    if Path(index.native_profiles.path).parts[:1] != (index.runtime_namespace,):
        raise ValueError("native source profiles are outside the runtime namespace")
    profile_path = output_dir / index.native_profiles.path
    _validate_materialized_file(profile_path, index.native_profiles)
    if _read_models(profile_path, NativeSourceProfile) != native_source_profiles():
        raise ValueError("materialized native source profiles differ from the adapter registry")
    if tuple(item.company for item in index.companies) != manifest.companies:
        raise ValueError("materialized companies differ from the source manifest")
    for company in index.companies:
        assert_long_horizon_minimums(company.metrics, manifest.minimums)
        if any(
            Path(file.path).parts[:1] != (index.runtime_namespace,)
            for file in (
                company.sources,
                company.entities,
                company.native_records,
                company.signals,
            )
        ):
            raise ValueError("runtime-visible corpus file is outside its namespace")
        if any(
            Path(file.path).parts[:1] != (index.oracle_namespace,)
            for file in (company.oracle, company.checkpoints)
        ):
            raise ValueError("oracle corpus file is outside its namespace")
        for file in (
            company.sources,
            company.entities,
            company.native_records,
            company.signals,
            company.oracle,
            company.checkpoints,
        ):
            _validate_materialized_file(output_dir / file.path, file)
        generated = GeneratedLongHorizonCompany(
            spec=company.company,
            sources=_read_models(output_dir / company.sources.path, LongHorizonSource),
            entities=_read_models(output_dir / company.entities.path, LongHorizonEntity),
            native_records=_read_models(
                output_dir / company.native_records.path,
                NativeSourceRecord,
            ),
            signals=_read_models(output_dir / company.signals.path, LongHorizonSignal),
            oracle=_read_models(output_dir / company.oracle.path, LongHorizonOracleEvent),
            checkpoints=_read_models(
                output_dir / company.checkpoints.path,
                LongHorizonCheckpoint,
            ),
            metrics=company.metrics,
        )
        validate_generated_long_horizon_company(generated)
    if index.source_channel_count != len(_SOURCE_SPECS):
        raise ValueError("materialized corpus source-channel count is invalid")
    if index.total_signals != sum(item.metrics.signal_count for item in index.companies):
        raise ValueError("materialized corpus total signal count is invalid")
    if index.total_native_records != sum(
        item.metrics.native_record_count for item in index.companies
    ):
        raise ValueError("materialized corpus total native-record count is invalid")
    if index.total_semantic_events != sum(
        item.metrics.semantic_event_count for item in index.companies
    ):
        raise ValueError("materialized corpus total semantic-event count is invalid")
    if index.total_questions != sum(item.metrics.question_count for item in index.companies):
        raise ValueError("materialized corpus total question count is invalid")
    if index.corpus_digest != _materialized_corpus_digest(
        manifest_digest,
        index.native_profiles,
        index.companies,
    ):
        raise ValueError("materialized corpus aggregate digest is invalid")
    return index


def sources_by_key(
    sources: tuple[LongHorizonSource, ...],
) -> dict[str, LongHorizonSource]:
    return {item.source_key: item for item in sources}


def _read_models[ModelT: Contract](path: Path, model: type[ModelT]) -> tuple[ModelT, ...]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return tuple(model.model_validate_json(line) for line in stream)


def _write_jsonl_gzip(
    path: Path,
    records: tuple[Contract, ...],
    output_dir: Path,
) -> LongHorizonMaterializedFile:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw_digest = hashlib.sha256()
    with path.open("wb") as output, gzip.GzipFile(fileobj=output, mode="wb", mtime=0) as stream:
        for item in records:
            line = (
                json.dumps(_stable_model_dump(item), sort_keys=True, separators=(",", ":")) + "\n"
            ).encode()
            raw_digest.update(line)
            stream.write(line)
    payload = path.read_bytes()
    return LongHorizonMaterializedFile(
        path=str(path.relative_to(output_dir)),
        record_count=len(records),
        sha256=hashlib.sha256(payload).hexdigest(),
        uncompressed_sha256=raw_digest.hexdigest(),
        compressed_bytes=len(payload),
    )


def _validate_materialized_file(
    path: Path,
    file: LongHorizonMaterializedFile,
) -> None:
    if not path.is_file():
        raise ValueError(
            f"Required historical corpus file is missing: {path}. "
            "Restore the checksum-indexed bundle with scripts/evidence_archive.py."
        )
    if hashlib.sha256(path.read_bytes()).hexdigest() != file.sha256:
        raise ValueError(f"materialized corpus digest mismatch: {path}")
    logical_digest = hashlib.sha256()
    logical_count = 0
    with gzip.open(path, "rb") as stream:
        for line in stream:
            logical_digest.update(line)
            logical_count += 1
    if logical_digest.hexdigest() != file.uncompressed_sha256:
        raise ValueError(f"materialized corpus logical digest mismatch: {path}")
    if logical_count != file.record_count:
        raise ValueError(f"materialized corpus record count mismatch: {path}")


def _records_digest(records: tuple[Contract, ...]) -> str:
    digest = hashlib.sha256()
    for item in records:
        digest.update(
            json.dumps(
                _stable_model_dump(item),
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        )
        digest.update(b"\n")
    return digest.hexdigest()


def _stable_model_dump(item: Contract) -> dict[str, object]:
    return _canonical_document(item.model_dump(mode="json"))  # type: ignore[return-value]


def _canonical_document(value: object, field: str | None = None) -> object:
    if isinstance(value, dict):
        return {key: _canonical_document(item, key) for key, item in sorted(value.items())}
    if isinstance(value, list):
        items = [_canonical_document(item) for item in value]
        if field in {"dimensions", "expected_effects"}:
            return sorted(items, key=lambda item: json.dumps(item, sort_keys=True))
        return items
    return value


def _nested_document_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_nested_document_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_nested_document_keys(item) for item in value))
    return set()


def _materialized_corpus_digest(
    manifest_digest: str,
    native_profiles: LongHorizonMaterializedFile,
    companies: tuple[LongHorizonMaterializedCompany, ...],
) -> str:
    digest = hashlib.sha256(manifest_digest.encode())
    digest.update(native_profiles.path.encode())
    digest.update(native_profiles.uncompressed_sha256.encode())
    for company in companies:
        digest.update(company.company.partition.value.encode())
        for file in (
            company.sources,
            company.entities,
            company.native_records,
            company.signals,
            company.oracle,
            company.checkpoints,
        ):
            digest.update(file.path.encode())
            digest.update(file.uncompressed_sha256.encode())
    return digest.hexdigest()


def _id(*parts: object) -> str:
    value = ":".join(map(str, parts))
    return f"{parts[0]}-{hashlib.sha256(value.encode()).hexdigest()[:24]}"


def _number(*parts: object) -> int:
    return int(hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()[:16], 16)


def long_horizon_tenant(spec: LongHorizonCompanySpec) -> TenantId:
    return TenantId(f"phase9-{spec.company_id}")
