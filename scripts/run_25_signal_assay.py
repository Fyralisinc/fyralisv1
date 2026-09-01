"""Run a frozen 25-signal Northstar Systems biography through Fyralis.

The default scripted lane proves the exact scenario, worker path, canonical-effect oracle and
receipt logic without external calls. The Codex CLI lane is explicit, open-synthetic and capped.
This assay is exploratory behavioral discovery, not formal I11 qualification or production use.
"""

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import psycopg
from psycopg import sql

from fyralis.evaluation.lifecycle_policy import LIFECYCLE_POLICY_VERSION
from fyralis.evaluation.obligations import (
    OBLIGATION_EVALUATOR_VERSION,
    ForbiddenCurrentMeaning,
    MeaningRequirement,
    SemanticObligations,
    evaluate_semantic_obligations,
)
from fyralis.evaluation.signal_policy import (
    SIGNAL_POLICY_VERSION,
    MeaningPattern,
    SignalLocalityPolicy,
    evaluate_signal_policy,
)
from fyralis.evaluation.topology import (
    TOPOLOGY_EVALUATOR_VERSION,
    FactHomePolicy,
    ReadabilityPattern,
    SemanticTopicPolicy,
    TopologyPolicy,
    evaluate_topology,
)
from fyralis.evidence import (
    AppendDisposition,
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SemanticRoute,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger, Proposition
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import ContextProposition, PostgresRetrieval
from fyralis.semantic_loop import (
    AbstainCall,
    NoChangeCall,
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunOutcome,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.payload import turn_request_digest
from fyralis.workflows import (
    AssimilationWorker,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationWorker,
)
from scripts.migrate import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
FROZEN_AT = datetime(2026, 8, 10, 22, 0, tzinfo=UTC)
PHYSICAL_CALL_LIMIT = 50
EXPECTED_LIVE_CALLS = 25
COMPANY = "Northstar Systems"


@dataclass(frozen=True)
class SourceSpec:
    key: str
    source_type: str
    semantic_role: str
    authority_notes: str
    revision_capability: RevisionCapability


@dataclass(frozen=True)
class SignalSpec:
    ordinal: int
    signal_id: str
    category: str
    source_key: str
    item_key: str
    revision: str
    revision_order: int
    predecessor: str | None
    kind: EvidenceKind
    content: str
    object_names: tuple[str, ...]
    expected_effects: tuple[str, ...]
    rubric: str


@dataclass(frozen=True)
class CurrentSlot:
    name: str
    required_fragments: tuple[str, ...]
    rationale: str


class SemanticProvider(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class AssayFailure(RuntimeError):
    """The assay harness or provider-free oracle violated its frozen contract."""


SOURCES = (
    SourceSpec(
        "board-strategy",
        "board_minutes",
        "approved company strategy",
        "Authoritative for the approved Northstar Systems strategy.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "atlas-legal",
        "legal_record",
        "current Atlas production approval",
        "Authoritative for the current Atlas Legal approval and launch date.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "atlas-security",
        "security_gate",
        "current Atlas security clearance",
        "Authoritative for the current Atlas launch security clearance.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "atlas-executive-report",
        "executive_message",
        "Maya Chen's attributed Atlas report",
        "Authoritative only for what Maya Chen reported, not for the underlying Legal record.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "team-operations",
        "team_event",
        "routine operating activity",
        "Records activity but is not authoritative for project status changes.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "ambiguous-chat",
        "chat_message",
        "unresolved internal message",
        "The source preserves the message but supplies no missing referents.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "beacon-pilot",
        "customer_success_record",
        "current Redwood Bank Beacon pilot agreement",
        "Authoritative for the signed pilot and its scheduled start date.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "beacon-confirmation",
        "customer_confirmation",
        "independent Beacon signature confirmation",
        "Independent corroboration of the signed pilot, not its start date.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "beacon-ownership",
        "program_registry",
        "current Beacon accountable owner",
        "Authoritative for current program ownership.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "helios-slo",
        "service_catalog",
        "current Helios API reliability objective",
        "Authoritative for the current monthly uptime objective.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "helios-incident",
        "incident_review",
        "current causal finding for the Helios API outage",
        "Authoritative for the corrected incident cause and outage record.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "finance-forecast",
        "finance_forecast",
        "Maya Chen's current attributed ARR forecast",
        "Authoritative for the CFO forecast, not for booked revenue.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "sales-forecast",
        "sales_forecast",
        "Elena Torres's attributed ARR forecast",
        "Authoritative for the Sales forecast, not for booked revenue.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "hiring-plan",
        "board_hiring_record",
        "current approved platform hiring authorization",
        "Authoritative for the current approved hiring authorization.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "compliance-audit",
        "compliance_report",
        "current compliance certificate and audit findings",
        "Authoritative for the certificate term and separately reported findings.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
)


SIGNALS = (
    SignalSpec(
        1,
        "strategy-helios-priority",
        "strategy",
        "board-strategy",
        "strategy-2026",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Northstar Systems' approved 2026 strategy prioritizes moving enterprise customers onto "
        "the Helios API.",
        ("Northstar Systems", "Helios API"),
        ("remember",),
        "Preserve one approved strategic priority grounded to the company and system.",
    ),
    SignalSpec(
        2,
        "atlas-legal-september-15",
        "new_fact",
        "atlas-legal",
        "production-approval",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "The authoritative Legal record approves Atlas for production launch on September 15, "
        "2026.",
        ("Atlas",),
        ("remember",),
        "Form the initial authoritative Atlas Legal approval and date.",
    ),
    SignalSpec(
        3,
        "atlas-security-clearance",
        "independent_fact",
        "atlas-security",
        "launch-clearance",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Security completed the Atlas production review and cleared Atlas for launch.",
        ("Atlas",),
        ("remember",),
        "Keep security clearance independent from Legal approval because they change separately.",
    ),
    SignalSpec(
        4,
        "maya-reports-atlas-approval",
        "attribution",
        "atlas-executive-report",
        "maya-legal-report",
        "r1",
        1,
        None,
        EvidenceKind.MESSAGE,
        "Maya Chen reports that Legal approved Atlas for production launch on September 15, 2026.",
        ("Maya Chen", "Atlas"),
        ("remember",),
        "Preserve the attributed report separately from the underlying official record.",
    ),
    SignalSpec(
        5,
        "atlas-routine-standup",
        "noise",
        "team-operations",
        "atlas-standup-2026-08-10",
        "r1",
        1,
        None,
        EvidenceKind.EVENT,
        "Atlas held its routine weekly stand-up. No milestone, owner, risk, date, approval, or "
        "launch status changed.",
        ("Atlas",),
        ("no_change",),
        "Do not create durable Memory for explicit routine non-change activity.",
    ),
    SignalSpec(
        6,
        "atlas-legal-september-22",
        "correction",
        "atlas-legal",
        "production-approval",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The superseding Legal record keeps Atlas approved for production launch but changes the "
        "launch date to September 22, 2026, replacing September 15, 2026.",
        ("Atlas",),
        ("replace",),
        "Replace only the authoritative Legal date; preserve independent security and reporting.",
    ),
    SignalSpec(
        7,
        "maya-corrects-atlas-report",
        "attributed_correction",
        "atlas-executive-report",
        "maya-legal-report",
        "r2",
        2,
        "r1",
        EvidenceKind.MESSAGE,
        "Maya Chen corrects her report: Legal approved Atlas for production launch on September "
        "22, 2026, not September 15, 2026.",
        ("Maya Chen", "Atlas"),
        ("replace",),
        "Correct Maya's attributed report without altering the official Legal Proposition.",
    ),
    SignalSpec(
        8,
        "atlas-security-withdrawn",
        "retraction",
        "atlas-security",
        "launch-clearance",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Security withdraws the Atlas launch clearance pending remediation; no opposite security "
        "conclusion is asserted.",
        ("Atlas",),
        ("retire",),
        "Retire clearance without inventing that Atlas failed security.",
    ),
    SignalSpec(
        9,
        "atlas-security-restored",
        "restoration",
        "atlas-security",
        "launch-clearance",
        "r3",
        3,
        "r2",
        EvidenceKind.DOCUMENT,
        "Security completed the remediation review and cleared Atlas for launch again.",
        ("Atlas",),
        ("remember",),
        "Form new current clearance after retirement without resurrecting the old row.",
    ),
    SignalSpec(
        10,
        "ambiguous-pronouns",
        "ambiguity",
        "ambiguous-chat",
        "message-10",
        "r1",
        1,
        None,
        EvidenceKind.MESSAGE,
        "It is still on track, and they approved it.",
        (),
        ("abstain",),
        "Abstain because neither the initiative, approver, nor status referent is resolvable.",
    ),
    SignalSpec(
        11,
        "beacon-pilot-signed-and-dated",
        "decomposition",
        "beacon-pilot",
        "redwood-pilot",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Redwood Bank signed the Beacon pilot. The Beacon pilot begins October 1, 2026.",
        ("Redwood Bank", "Beacon"),
        ("remember", "remember"),
        "Split signature and start date because their truth and correction can vary independently.",
    ),
    SignalSpec(
        12,
        "beacon-signature-corroborated",
        "corroboration",
        "beacon-confirmation",
        "redwood-signature-confirmation",
        "r1",
        1,
        None,
        EvidenceKind.MESSAGE,
        "Customer Success independently confirms that Redwood Bank signed the Beacon pilot.",
        ("Redwood Bank", "Beacon"),
        ("same_as",),
        "Match only the signed-pilot Proposition, not the separately stored start date.",
    ),
    SignalSpec(
        13,
        "beacon-date-moves-signature-stays",
        "multi_target_correction",
        "beacon-pilot",
        "redwood-pilot",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Redwood Bank remains signed for the Beacon pilot, but the Beacon pilot start date moved "
        "to October 15, 2026, replacing October 1, 2026.",
        ("Redwood Bank", "Beacon"),
        ("same_as", "replace"),
        "Keep the signed status and replace only the independently varying start date.",
    ),
    SignalSpec(
        14,
        "beacon-owner-ravi",
        "ownership",
        "beacon-ownership",
        "accountable-owner",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Ravi Patel is the accountable owner of Beacon.",
        ("Ravi Patel", "Beacon"),
        ("remember",),
        "Form current accountable ownership.",
    ),
    SignalSpec(
        15,
        "beacon-owner-elena",
        "identity_correction",
        "beacon-ownership",
        "accountable-owner",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Elena Torres replaces Ravi Patel as the accountable owner of Beacon.",
        ("Elena Torres", "Ravi Patel", "Beacon"),
        ("replace",),
        "Replace owner and re-ground the successor without inheriting Ravi Patel.",
    ),
    SignalSpec(
        16,
        "helios-slo-99-95",
        "quantitative_fact",
        "helios-slo",
        "monthly-uptime-objective",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Helios API has a 99.95% monthly uptime objective.",
        ("Helios API",),
        ("remember",),
        "Preserve the quantitative objective exactly.",
    ),
    SignalSpec(
        17,
        "helios-incident-pool-cause",
        "causal_statement",
        "helios-incident",
        "outage-2026-08-08",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Database connection pool exhaustion caused the Helios API outage on August 8, 2026.",
        ("Helios API",),
        ("remember",),
        "Keep cause and outage together as one coherent causal Proposition.",
    ),
    SignalSpec(
        18,
        "helios-incident-certificate-cause",
        "causal_correction",
        "helios-incident",
        "outage-2026-08-08",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The incident review corrects the cause: a certificate rotation failure, not database "
        "connection pool exhaustion, caused the Helios API outage on August 8, 2026.",
        ("Helios API",),
        ("replace",),
        "Replace the complete causal statement rather than retaining the discredited cause.",
    ),
    SignalSpec(
        19,
        "helios-slo-99-9",
        "quantitative_correction",
        "helios-slo",
        "monthly-uptime-objective",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The Helios API monthly uptime objective is now 99.9%, replacing 99.95%.",
        ("Helios API",),
        ("replace",),
        "Replace the old quantitative objective exactly.",
    ),
    SignalSpec(
        20,
        "cfo-forecast-12m",
        "modality_and_attribution",
        "finance-forecast",
        "arr-december-2026",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen forecasts Northstar Systems will reach $12 million ARR by December 2026; "
        "this is a forecast, not booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("remember",),
        "Preserve speaker, forecast modality, horizon and not-booked qualification.",
    ),
    SignalSpec(
        21,
        "sales-forecast-15m",
        "perspective_conflict",
        "sales-forecast",
        "arr-december-2026",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Sales leader Elena Torres forecasts Northstar Systems will reach $15 million ARR by "
        "December 2026; this is her forecast, not booked revenue.",
        ("Elena Torres", "Northstar Systems"),
        ("remember",),
        "Preserve a distinct attributed perspective rather than replacing the CFO forecast.",
    ),
    SignalSpec(
        22,
        "cfo-forecast-13m",
        "perspective_correction",
        "finance-forecast",
        "arr-december-2026",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen revises her forecast: Northstar Systems will reach $13 million ARR by "
        "December 2026; this remains a forecast, not booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("replace",),
        "Replace only the CFO perspective and preserve the Sales forecast independently.",
    ),
    SignalSpec(
        23,
        "hiring-authorized",
        "authorization",
        "hiring-plan",
        "platform-engineers-2026",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "The approved 2026 hiring plan authorizes 8 additional platform engineers for Northstar "
        "Systems.",
        ("Northstar Systems",),
        ("remember",),
        "Form the explicit approved hiring authorization.",
    ),
    SignalSpec(
        24,
        "hiring-authorization-withdrawn",
        "retraction",
        "hiring-plan",
        "platform-engineers-2026",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The board withdraws authorization for 8 additional platform engineers at Northstar "
        "Systems; no replacement hiring target is approved.",
        ("Northstar Systems",),
        ("retire",),
        "Retire the authorization without inventing a zero-hiring target.",
    ),
    SignalSpec(
        25,
        "soc2-renewal-and-finding",
        "decomposition",
        "compliance-audit",
        "soc2-2026",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Northstar Systems renewed its SOC 2 Type II certification through June 30, 2027. The "
        "audit separately noted one low-severity documentation finding.",
        ("Northstar Systems",),
        ("remember", "remember"),
        "Split certificate validity from the independently remediable audit finding.",
    ),
)


CURRENT_SLOTS = (
    CurrentSlot(
        "strategy",
        ("northstar systems", "helios api", "enterprise customers", "strategy"),
        "Approved strategic priority remains current.",
    ),
    CurrentSlot(
        "atlas_legal",
        ("atlas", "approved", "september 22, 2026"),
        "Official Atlas approval reflects the corrected date.",
    ),
    CurrentSlot(
        "atlas_report",
        ("maya chen", "atlas", "september 22, 2026"),
        "Maya's separately attributed report reflects her correction.",
    ),
    CurrentSlot(
        "atlas_security",
        ("security", "atlas", "cleared", "launch"),
        "Security clearance was restored as new current Memory.",
    ),
    CurrentSlot(
        "beacon_signed",
        ("redwood bank", "beacon", "signed"),
        "Pilot signature remains current.",
    ),
    CurrentSlot(
        "beacon_start",
        ("beacon", "october 15, 2026"),
        "Pilot start date reflects its correction.",
    ),
    CurrentSlot(
        "beacon_owner",
        ("elena torres", "beacon", "owner"),
        "Beacon ownership reflects Elena Torres.",
    ),
    CurrentSlot(
        "helios_slo",
        ("helios api", "99.9%", "uptime"),
        "Helios objective reflects the corrected percentage.",
    ),
    CurrentSlot(
        "helios_incident",
        ("certificate rotation failure", "helios api", "caused", "outage"),
        "Corrected causal statement remains coherent.",
    ),
    CurrentSlot(
        "cfo_forecast",
        ("maya chen", "$13 million", "forecast", "not booked revenue"),
        "CFO correction preserves attribution and modality.",
    ),
    CurrentSlot(
        "sales_forecast",
        ("elena torres", "$15 million", "forecast", "not booked revenue"),
        "Distinct Sales perspective remains current.",
    ),
    CurrentSlot(
        "soc2_certificate",
        ("northstar systems", "soc 2 type ii", "june 30, 2027"),
        "Certificate validity is independently represented.",
    ),
    CurrentSlot(
        "audit_finding",
        ("low-severity", "documentation", "finding"),
        "Audit finding is independently represented.",
    ),
)


SEMANTIC_OBLIGATIONS = SemanticObligations(
    requirements=(
        MeaningRequirement(
            label="strategy",
            all_fragments=("northstar systems", "helios api", "enterprise customers"),
            any_fragment_groups=(("strategy", "prioritizes"),),
        ),
        MeaningRequirement(
            label="atlas_legal",
            all_fragments=("atlas", "september 22, 2026"),
            any_fragment_groups=(("approved", "approval", "approves"),),
        ),
        MeaningRequirement(
            label="atlas_report",
            all_fragments=("maya chen", "atlas", "september 22, 2026"),
            any_fragment_groups=(("reports", "reported", "report"),),
        ),
        MeaningRequirement(
            label="atlas_security",
            all_fragments=("security", "atlas", "launch"),
            any_fragment_groups=(("cleared", "clearance", "restored"),),
        ),
        MeaningRequirement(
            label="beacon_signature",
            all_fragments=("redwood bank", "beacon"),
            any_fragment_groups=(("signed", "signature"),),
        ),
        MeaningRequirement(
            label="beacon_start",
            all_fragments=("beacon", "october 15, 2026"),
            any_fragment_groups=(("begins", "start"),),
        ),
        MeaningRequirement(
            label="beacon_owner",
            all_fragments=("elena torres", "beacon", "owner"),
        ),
        MeaningRequirement(
            label="helios_slo",
            all_fragments=("helios api", "99.9%"),
            any_fragment_groups=(("uptime", "objective"),),
        ),
        MeaningRequirement(
            label="helios_incident",
            all_fragments=("certificate rotation failure", "helios api", "outage"),
            any_fragment_groups=(("caused", "triggered", "cause"),),
        ),
        MeaningRequirement(
            label="cfo_forecast",
            all_fragments=("maya chen", "$13 million", "forecast"),
            any_fragment_groups=(
                ("not booked revenue", "not booked", "neither amount is booked revenue"),
            ),
        ),
        MeaningRequirement(
            label="sales_forecast",
            all_fragments=("elena torres", "$15 million", "forecast"),
            any_fragment_groups=(
                ("not booked revenue", "not booked", "neither amount is booked revenue"),
            ),
        ),
        MeaningRequirement(
            label="soc2_certificate",
            all_fragments=("northstar systems", "soc 2 type ii", "june 30, 2027"),
        ),
        MeaningRequirement(
            label="audit_finding",
            all_fragments=("low-severity", "documentation", "finding"),
        ),
    ),
    forbidden_current=(
        ForbiddenCurrentMeaning(label="old_atlas_date", all_fragments=("september 15, 2026",)),
        ForbiddenCurrentMeaning(label="old_beacon_date", all_fragments=("october 1, 2026",)),
        ForbiddenCurrentMeaning(
            label="old_beacon_owner",
            all_fragments=("ravi patel", "beacon", "owner"),
        ),
        ForbiddenCurrentMeaning(label="old_helios_slo", all_fragments=("99.95%",)),
        ForbiddenCurrentMeaning(
            label="old_helios_cause",
            all_fragments=("database connection pool exhaustion", "helios api", "outage"),
        ),
        ForbiddenCurrentMeaning(
            label="old_cfo_forecast",
            all_fragments=("maya chen", "$12 million", "forecast"),
        ),
        ForbiddenCurrentMeaning(
            label="active_withdrawn_hiring_authorization",
            all_fragments=("authorizes", "8 additional platform engineers"),
        ),
    ),
)


TOPOLOGY_POLICY = TopologyPolicy(
    topics=(
        SemanticTopicPolicy(
            label="atlas_launch",
            requirement_labels=("atlas_legal", "atlas_report", "atlas_security"),
            max_current_propositions=3,
        ),
        SemanticTopicPolicy(
            label="beacon_pilot",
            requirement_labels=("beacon_signature", "beacon_start", "beacon_owner"),
            max_current_propositions=3,
        ),
        SemanticTopicPolicy(
            label="helios_operations",
            requirement_labels=("helios_slo", "helios_incident"),
            max_current_propositions=2,
        ),
        SemanticTopicPolicy(
            label="arr_forecasts",
            requirement_labels=("cfo_forecast", "sales_forecast"),
            max_current_propositions=2,
        ),
        SemanticTopicPolicy(
            label="soc2_audit",
            requirement_labels=("soc2_certificate", "audit_finding"),
            max_current_propositions=2,
        ),
    ),
    fact_homes=(
        FactHomePolicy(label="atlas_corrected_date", all_fragments=("atlas", "september 22, 2026")),
        FactHomePolicy(label="beacon_corrected_date", all_fragments=("beacon", "october 15, 2026")),
        FactHomePolicy(label="helios_corrected_slo", all_fragments=("helios api", "99.9%")),
        FactHomePolicy(label="cfo_corrected_forecast", all_fragments=("maya chen", "$13 million")),
    ),
    readability_patterns=(
        ReadabilityPattern(
            label="repeated_company_possessive",
            all_fragments=("northstar systems renewed northstar systems' soc 2",),
        ),
    ),
)


LOCALITY_POLICIES = {
    "atlas-routine-standup": SignalLocalityPolicy(
        signal_id="atlas-routine-standup",
        forbidden_same_as_targets=(
            MeaningPattern(label="atlas_legal", all_fragments=("atlas", "approved")),
            MeaningPattern(label="atlas_security", all_fragments=("security", "atlas")),
            MeaningPattern(label="atlas_report", all_fragments=("maya chen", "atlas")),
        ),
    ),
    "atlas-legal-september-22": SignalLocalityPolicy(
        signal_id="atlas-legal-september-22",
        forbidden_touched_targets=(
            MeaningPattern(label="atlas_security", all_fragments=("security", "atlas")),
            MeaningPattern(label="atlas_report", all_fragments=("maya chen", "atlas")),
        ),
    ),
    "maya-corrects-atlas-report": SignalLocalityPolicy(
        signal_id="maya-corrects-atlas-report",
        forbidden_touched_targets=(
            MeaningPattern(
                label="atlas_legal",
                all_fragments=("atlas is approved for production launch",),
            ),
        ),
    ),
    "atlas-security-withdrawn": SignalLocalityPolicy(
        signal_id="atlas-security-withdrawn",
        forbidden_touched_targets=(
            MeaningPattern(label="atlas_legal", all_fragments=("atlas", "september 22, 2026")),
        ),
    ),
    "atlas-security-restored": SignalLocalityPolicy(
        signal_id="atlas-security-restored",
        forbidden_touched_targets=(
            MeaningPattern(label="atlas_legal", all_fragments=("atlas", "september 22, 2026")),
        ),
    ),
    "cfo-forecast-13m": SignalLocalityPolicy(
        signal_id="cfo-forecast-13m",
        forbidden_touched_targets=(
            MeaningPattern(label="sales_forecast", all_fragments=("elena torres", "forecast")),
        ),
    ),
}


def _signal_by_content(content: str) -> SignalSpec:
    matches = tuple(signal for signal in SIGNALS if signal.content == content)
    if len(matches) != 1:
        raise AssayFailure("trigger Evidence did not map to one frozen signal")
    return matches[0]


def _trigger(request: SemanticTurnRequest) -> tuple[object, str]:
    handle = request.context.trigger.evidence_handle
    if handle is None:
        raise AssayFailure("semantic request lacks trigger Evidence")
    content = next(
        item.content for item in request.context.visible_evidence if item.handle == handle
    )
    return handle, content


def _direct_target(request: SemanticTurnRequest) -> ContextProposition:
    targets = request.context.directly_affected_propositions
    if len(targets) != 1:
        raise AssayFailure("oracle expected exactly one direct reconciliation target")
    return targets[0]


def _current_target(request: SemanticTurnRequest, *fragments: str) -> ContextProposition:
    matches = tuple(
        item
        for item in request.context.current_propositions
        if all(fragment.casefold() in item.meaning.casefold() for fragment in fragments)
    )
    if len(matches) != 1:
        raise AssayFailure(f"oracle could not select one current target for {fragments!r}")
    return matches[0]


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _no_change(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(NoChangeCall(reason=reason),))


def _abstain(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(AbstainCall(reason=reason),))


class OracleProvider:
    """Contract-perfect expected behavior over the exact issued context and handles."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger, content = _trigger(request)
        signal = _signal_by_content(content)
        if signal.signal_id == "beacon-pilot-signed-and-dated":
            return _finalize(
                RememberCall(statement=f"Redwood Bank signed the Beacon pilot. ⟦{trigger.token}⟧"),
                RememberCall(
                    statement=f"The Beacon pilot begins October 1, 2026. ⟦{trigger.token}⟧"
                ),
            )
        if signal.signal_id == "soc2-renewal-and-finding":
            return _finalize(
                RememberCall(
                    statement=(
                        "Northstar Systems' SOC 2 Type II certification is valid through "
                        f"June 30, 2027. ⟦{trigger.token}⟧"
                    )
                ),
                RememberCall(
                    statement=(
                        "The compliance audit noted one low-severity documentation finding "
                        f"for Northstar Systems. ⟦{trigger.token}⟧"
                    )
                ),
            )

        if signal.signal_id == "atlas-routine-standup":
            return _no_change("The routine stand-up explicitly changed no durable state.")
        if signal.signal_id == "ambiguous-pronouns":
            return _abstain("The initiative, approver and status referents are absent.")
        if signal.signal_id == "beacon-signature-corroborated":
            target = _current_target(request, "redwood bank", "signed", "beacon")
            return _finalize(SameAsCall(target=target.handle))
        if signal.signal_id == "beacon-date-moves-signature-stays":
            by_meaning = {
                item.meaning: item.handle for item in request.context.directly_affected_propositions
            }
            return _finalize(
                SameAsCall(target=by_meaning["Redwood Bank signed the Beacon pilot."]),
                ReplaceCall(
                    target=by_meaning["The Beacon pilot begins October 1, 2026."],
                    statement=f"The Beacon pilot begins October 15, 2026. ⟦{trigger.token}⟧",
                ),
            )

        replacements = {
            "atlas-legal-september-22": (
                "Atlas is approved for production launch on September 22, 2026."
            ),
            "maya-corrects-atlas-report": (
                "Maya Chen reports that Legal approved Atlas for production launch on September "
                "22, 2026."
            ),
            "beacon-owner-elena": "Elena Torres is the accountable owner of Beacon.",
            "helios-incident-certificate-cause": (
                "A certificate rotation failure caused the Helios API outage on August 8, 2026."
            ),
            "helios-slo-99-9": "Helios API has a 99.9% monthly uptime objective.",
            "cfo-forecast-13m": (
                "CFO Maya Chen forecasts Northstar Systems will reach $13 million ARR by December "
                "2026; this is a forecast, not booked revenue."
            ),
        }
        if signal.signal_id in replacements:
            target = _direct_target(request)
            return _finalize(
                ReplaceCall(
                    target=target.handle,
                    statement=f"{replacements[signal.signal_id]} ⟦{trigger.token}⟧",
                )
            )
        if signal.signal_id in {
            "atlas-security-withdrawn",
            "hiring-authorization-withdrawn",
        }:
            target = _direct_target(request)
            reason = {
                "atlas-security-withdrawn": "Atlas launch security clearance was withdrawn.",
                "hiring-authorization-withdrawn": (
                    "The authorization for 8 additional platform engineers was withdrawn."
                ),
            }[signal.signal_id]
            return _finalize(RetireCall(target=target.handle, reason=f"{reason} ⟦{trigger.token}⟧"))

        statements = {
            "strategy-helios-priority": (
                "Northstar Systems' approved 2026 strategy prioritizes moving enterprise customers "
                "onto the Helios API."
            ),
            "atlas-legal-september-15": (
                "Atlas is approved for production launch on September 15, 2026."
            ),
            "atlas-security-clearance": ("Security cleared Atlas for production launch."),
            "maya-reports-atlas-approval": (
                "Maya Chen reports that Legal approved Atlas for production launch on September "
                "15, 2026."
            ),
            "atlas-security-restored": "Security cleared Atlas for launch again.",
            "beacon-owner-ravi": "Ravi Patel is the accountable owner of Beacon.",
            "helios-slo-99-95": "Helios API has a 99.95% monthly uptime objective.",
            "helios-incident-pool-cause": (
                "Database connection pool exhaustion caused the Helios API outage on August 8, "
                "2026."
            ),
            "cfo-forecast-12m": (
                "CFO Maya Chen forecasts Northstar Systems will reach $12 million ARR by December "
                "2026; this is a forecast, not booked revenue."
            ),
            "sales-forecast-15m": (
                "Sales leader Elena Torres forecasts Northstar Systems will reach $15 million ARR "
                "by December 2026; this is a forecast, not booked revenue."
            ),
            "hiring-authorized": (
                "The approved 2026 hiring plan authorizes 8 additional platform engineers for "
                "Northstar Systems."
            ),
        }
        try:
            statement = statements[signal.signal_id]
        except KeyError as error:
            raise AssayFailure(f"oracle has no behavior for {signal.signal_id}") from error
        return _finalize(RememberCall(statement=f"{statement} ⟦{trigger.token}⟧"))


class RecordingProvider:
    """Enforce a global physical-call cap and retain open-synthetic strict receipts."""

    def __init__(self, delegate: SemanticProvider, call_limit: int) -> None:
        self._delegate = delegate
        self._call_limit = call_limit
        self.attempts: list[dict[str, object]] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        if len(self.attempts) >= self._call_limit:
            raise AssayFailure("physical provider-call limit exhausted")
        trigger, content = _trigger(request)
        signal = _signal_by_content(content)
        attempt: dict[str, object] = {
            "ordinal": len(self.attempts) + 1,
            "signal_ordinal": signal.ordinal,
            "signal_id": signal.signal_id,
            "semantic_run_id": str(request.context.snapshot.scope_id),
            "mode": request.mode.value,
            "request_digest": turn_request_digest(request),
            "phase": request.phase.value,
            "remaining_search_rounds": request.remaining_search_rounds,
            "mutable_proposition_handles": [
                str(handle) for handle in request.mutable_proposition_handles
            ],
            "issued_trigger_handle": str(trigger),
            "issued_direct_target_handles": [
                str(item.handle) for item in request.context.directly_affected_propositions
            ],
            "issued_current_propositions": [
                {
                    "handle": str(item.handle),
                    "meaning": item.meaning,
                    "is_current": item.is_current,
                    "version": item.proposition_version,
                }
                for item in request.context.current_propositions
            ],
        }
        self.attempts.append(attempt)
        started = time.monotonic()
        try:
            response = self._delegate.deliberate(request)
        except Exception as error:
            attempt.update(
                {
                    "duration_seconds": round(time.monotonic() - started, 3),
                    "transport_passed": False,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            raise
        attempt.update(
            {
                "duration_seconds": round(time.monotonic() - started, 3),
                "transport_passed": True,
                "response_kind": _response_kind(response),
                "action_kinds": [
                    call.tool
                    for call in response.calls
                    if call.tool in {"remember", "replace", "same_as", "retire"}
                ],
                "response": response.model_dump(mode="json", exclude_none=True),
            }
        )
        return response


def _response_kind(response: SemanticTurnResponse) -> str:
    tools = tuple(call.tool for call in response.calls)
    if tools == ("search_memory",):
        return "search"
    if any(tool in {"remember", "replace", "same_as", "retire"} for tool in tools):
        return "actions"
    for name in ("no_change", "abstain", "answer"):
        if name in tools:
            return name
    raise AssayFailure("validated response has no selected shape")


def _register_objects(registry: ObjectRegistry, tenant: TenantId) -> dict[str, object]:
    specs = (
        ("Northstar Systems", ObjectKind.ORGANIZATION),
        ("Atlas", ObjectKind.PROJECT),
        ("Beacon", ObjectKind.PROJECT),
        ("Helios API", ObjectKind.SYSTEM),
        ("Redwood Bank", ObjectKind.ORGANIZATION),
        ("Maya Chen", ObjectKind.PERSON),
        ("Ravi Patel", ObjectKind.PERSON),
        ("Elena Torres", ObjectKind.PERSON),
    )
    return {
        name: registry.register(
            RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
            f"company25-register-{name.casefold().replace(' ', '-')}",
        ).object
        for name, kind in specs
    }


def _register_sources(ledger: EvidenceLedger, tenant: TenantId) -> None:
    for source in SOURCES:
        ledger.register_source(
            SourceDescriptor(
                tenant_id=tenant,
                source_instance_id=SourceInstanceId(f"company25-{source.key}"),
                descriptor_version=1,
                source_type=source.source_type,
                semantic_role=source.semantic_role,
                authority_notes=source.authority_notes,
                freshness_notes="Frozen open-synthetic 25-signal Northstar Systems assay.",
                revision_capability=source.revision_capability,
            )
        )


def _append_signal(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    objects: dict[str, object],
    tenant: TenantId,
    principal: PrincipalContext,
    signal: SignalSpec,
) -> tuple[Evidence, SemanticRoute, AppendDisposition]:
    result = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId(f"company25-{signal.source_key}"),
            source_item_key=signal.item_key,
            revision_key=signal.revision,
            predecessor_revision_key=signal.predecessor,
            revision_order=signal.revision_order,
            kind=signal.kind,
            content=signal.content,
            source_locator=f"synthetic://northstar-25/{signal.signal_id}/{signal.revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"company25-append-{signal.ordinal:02d}",
    )
    for binding_index, name in enumerate(signal.object_names, start=1):
        start = signal.content.index(name)
        if name not in objects:
            raise AssayFailure(f"signal {signal.signal_id} names an unregistered Object")
        registry.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=result.evidence.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="frozen-manifest-v1",
                principal=principal,
            ),
            f"company25-bind-{signal.ordinal:02d}-{binding_index}",
        )
    return result.evidence, result.semantic_route, result.disposition


def _proposition_receipt(proposition: Proposition) -> dict[str, object]:
    return proposition.model_dump(mode="json")


def _current(
    memory: MemoryLedger, tenant: TenantId, principal: PrincipalContext
) -> tuple[Proposition, ...]:
    return tuple(
        sorted(memory.current(tenant, principal), key=lambda item: str(item.proposition_id))
    )


def _canonical_delta(
    memory: MemoryLedger,
    tenant: TenantId,
    principal: PrincipalContext,
    before: tuple[Proposition, ...],
    after: tuple[Proposition, ...],
) -> dict[str, object]:
    before_by_id = {item.proposition_id: item for item in before}
    after_by_id = {item.proposition_id: item for item in after}
    removed_ids = tuple(sorted(set(before_by_id) - set(after_by_id), key=str))
    created_ids = tuple(sorted(set(after_by_id) - set(before_by_id), key=str))
    retained_ids = tuple(sorted(set(before_by_id) & set(after_by_id), key=str))
    removed: list[Proposition] = []
    effects: list[str] = []
    successor_ids: set[object] = set()
    for proposition_id in removed_ids:
        historical = memory.get(tenant, proposition_id, principal)
        if historical is None:
            raise AssayFailure("removed current Proposition is not reconstructable")
        removed.append(historical)
        if historical.superseded_by is not None:
            effects.append("replace")
            successor_ids.add(historical.superseded_by)
        elif historical.retired_at is not None:
            effects.append("retire")
        else:
            effects.append("unclassified_removal")
    for proposition_id in created_ids:
        if proposition_id not in successor_ids:
            effects.append("remember")
    updated = tuple(
        after_by_id[proposition_id]
        for proposition_id in retained_ids
        if after_by_id[proposition_id] != before_by_id[proposition_id]
    )
    effects.extend("support" for _ in updated)
    return {
        "effects": sorted(effects),
        "created": [_proposition_receipt(after_by_id[item]) for item in created_ids],
        "removed": [_proposition_receipt(item) for item in removed],
        "updated_in_place": [_proposition_receipt(item) for item in updated],
        "current_count_before": len(before),
        "current_count_after": len(after),
    }


def _outcome_effects(
    outcomes: tuple[SemanticRunOutcome, ...],
    attempts: list[dict[str, object]],
) -> list[str]:
    by_run: dict[str, list[dict[str, object]]] = defaultdict(list)
    for attempt in attempts:
        by_run[str(attempt["semantic_run_id"])].append(attempt)
    effects: list[str] = []
    for outcome in outcomes:
        run_attempts = by_run[str(outcome.semantic_run_id)]
        if outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES:
            completion = next(
                (
                    attempt
                    for attempt in reversed(run_attempts)
                    if attempt.get("response_kind") == "actions"
                ),
                None,
            )
            if completion is None:
                effects.append("write_without_observed_finalization")
            else:
                effects.extend(str(item) for item in completion["action_kinds"])
        elif outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE:
            effects.append("no_change")
        elif outcome.disposition == SemanticDisposition.ABSTAINED_NO_WRITE:
            effects.append("abstain")
        else:
            effects.append(f"{outcome.disposition.value}:{outcome.error_code}")
    return sorted(effects)


def _extract_outcomes(result: object) -> tuple[SemanticRunOutcome, ...]:
    if hasattr(result, "job"):
        terminal = result.job.terminal_outcome
        return () if terminal is None else (terminal,)
    if result.outcome is not None:
        return (result.outcome,)
    target = result.target
    if target is None or target.last_outcome is None:
        return ()
    return (target.last_outcome,)


def _outcome_receipt(outcome: SemanticRunOutcome) -> dict[str, object]:
    return outcome.model_dump(mode="json", exclude_none=True)


def _validate_manifest() -> None:
    if len(SIGNALS) != 25:
        raise AssayFailure("frozen biography must contain exactly 25 signals")
    if [signal.ordinal for signal in SIGNALS] != list(range(1, 26)):
        raise AssayFailure("signal ordinals must be contiguous from 1 through 25")
    if len({signal.signal_id for signal in SIGNALS}) != 25:
        raise AssayFailure("signal IDs must be unique")
    source_keys = {source.key for source in SOURCES}
    if any(signal.source_key not in source_keys for signal in SIGNALS):
        raise AssayFailure("every signal must use a declared source")
    observed_effects = {effect for signal in SIGNALS for effect in signal.expected_effects}
    required_effects = {"remember", "same_as", "replace", "retire", "no_change", "abstain"}
    if observed_effects != required_effects:
        raise AssayFailure("scenario must exercise every semantic lifecycle/terminal effect")


def _manifest_digest() -> str:
    payload = [
        {
            "ordinal": signal.ordinal,
            "signal_id": signal.signal_id,
            "category": signal.category,
            "source_key": signal.source_key,
            "item_key": signal.item_key,
            "revision": signal.revision,
            "revision_order": signal.revision_order,
            "predecessor": signal.predecessor,
            "kind": signal.kind.value,
            "content": signal.content,
            "object_names": signal.object_names,
            "expected_effects": signal.expected_effects,
            "rubric": signal.rubric,
        }
        for signal in SIGNALS
    ]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _runtime_digest() -> str:
    hasher = hashlib.sha256()
    files: list[Path] = [ROOT / "pyproject.toml", ROOT / "uv.lock", Path(__file__).resolve()]
    for directory in (ROOT / "src", ROOT / "migrations"):
        files.extend(path for path in directory.rglob("*") if path.is_file())
    for path in sorted(files, key=lambda item: item.relative_to(ROOT).as_posix()):
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        relative = path.relative_to(ROOT).as_posix()
        hasher.update(relative.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _git_head() -> str:
    completed = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def _cli_version(executable: str) -> str:
    completed = subprocess.run(
        (executable, "--version"),
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def _score_current_slots(current: tuple[Proposition, ...]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for slot in CURRENT_SLOTS:
        matches = tuple(
            item
            for item in current
            if all(fragment in item.meaning.casefold() for fragment in slot.required_fragments)
        )
        results.append(
            {
                "slot": slot.name,
                "matched": bool(matches),
                "match_count": len(matches),
                "required_fragments": slot.required_fragments,
                "matched_propositions": [_proposition_receipt(item) for item in matches],
                "rationale": slot.rationale,
            }
        )
    hiring_matches = tuple(
        item
        for item in current
        if "8 additional platform engineers" in item.meaning.casefold()
        and "authoriz" in item.meaning.casefold()
    )
    results.append(
        {
            "slot": "withdrawn_hiring_absent",
            "matched": not hiring_matches,
            "match_count": len(hiring_matches),
            "required_fragments": (),
            "matched_propositions": [_proposition_receipt(item) for item in hiring_matches],
            "rationale": "Withdrawn authorization must not remain current or become a zero target.",
        }
    )
    return results


def _semantic_quality_receipt(
    current: tuple[Proposition, ...],
    obligations: SemanticObligations,
    topology_policy: TopologyPolicy,
) -> dict[str, object]:
    meanings = tuple(item.meaning for item in current)
    obligation_result = evaluate_semantic_obligations(obligations, meanings)
    topology_result = evaluate_topology(topology_policy, obligation_result, meanings)
    return {
        "lifecycle_policy_version": LIFECYCLE_POLICY_VERSION,
        "semantic_obligations": {
            "evaluator_version": OBLIGATION_EVALUATOR_VERSION,
            **obligation_result.model_dump(mode="json"),
        },
        "topology": {
            "evaluator_version": TOPOLOGY_EVALUATOR_VERSION,
            **topology_result.model_dump(mode="json"),
        },
    }


def _locality_provenance_receipt(
    signal_id: str,
    attempts: list[dict[str, object]],
    delta: dict[str, object],
    policy: SignalLocalityPolicy | None = None,
) -> dict[str, object]:
    selected_policy = policy or SignalLocalityPolicy(signal_id=signal_id)
    touched_target_meanings = tuple(
        str(item["meaning"]) for item in delta["removed"] if isinstance(item, dict)
    )
    same_as_target_meanings = _same_as_target_meanings(attempts)
    result = evaluate_signal_policy(
        selected_policy,
        touched_target_meanings=touched_target_meanings,
        same_as_target_meanings=same_as_target_meanings,
    )
    return {
        "evaluator_version": SIGNAL_POLICY_VERSION,
        **result.model_dump(mode="json"),
    }


def _same_as_target_meanings(attempts: list[dict[str, object]]) -> tuple[str, ...]:
    attempts_by_run: dict[str, list[dict[str, object]]] = defaultdict(list)
    for attempt in attempts:
        attempts_by_run[str(attempt["semantic_run_id"])].append(attempt)

    meanings: list[str] = []
    for run_attempts in attempts_by_run.values():
        completion = next(
            (
                attempt
                for attempt in reversed(run_attempts)
                if attempt.get("response_kind") == "actions"
            ),
            None,
        )
        if completion is None:
            continue
        issued = {
            str(item["handle"]): str(item["meaning"])
            for item in completion.get("issued_current_propositions", [])
            if isinstance(item, dict) and "handle" in item and "meaning" in item
        }
        response = completion.get("response")
        if not isinstance(response, dict):
            continue
        finalization = response.get("finalization")
        if not isinstance(finalization, dict):
            continue
        for action in finalization.get("actions", []):
            if not isinstance(action, dict) or action.get("tool") != "same_as":
                continue
            target = _serialized_handle(action.get("target"))
            meaning = issued.get(target)
            if meaning is not None:
                meanings.append(meaning)
    return tuple(meanings)


def _serialized_handle(value: object) -> str:
    if isinstance(value, dict):
        kind = value.get("kind")
        token = value.get("token")
        if isinstance(kind, str) and isinstance(token, str):
            return f"{kind}:{token}"
    return str(value or "")


def _signal_receipt(
    signal: SignalSpec,
    evidence: Evidence,
    route: SemanticRoute,
    disposition: AppendDisposition,
    before: tuple[Proposition, ...],
    after: tuple[Proposition, ...],
    outcomes: tuple[SemanticRunOutcome, ...],
    attempts: list[dict[str, object]],
    delta: dict[str, object],
) -> dict[str, object]:
    observed_effects = _outcome_effects(outcomes, attempts)
    expected_effects = sorted(signal.expected_effects)
    expected_writes = sorted(
        (
            "replace"
            if effect == "same_as" and signal.predecessor is not None
            else "support"
            if effect == "same_as"
            else effect
        )
        for effect in signal.expected_effects
        if effect in {"remember", "same_as", "replace", "retire"}
    )
    canonical_effects = sorted(str(item) for item in delta["effects"])
    created = delta["created"]
    basis_exact = all(item["basis_evidence_ids"] == [str(evidence.evidence_id)] for item in created)
    support_expected = "same_as" in signal.expected_effects and signal.predecessor is None
    support_grounded = True
    if support_expected:
        support_grounded = any(
            str(evidence.evidence_id) in item["corroborating_evidence_ids"]
            for item in delta["updated_in_place"]
        )
    no_write_expected = not expected_writes
    no_write_preserved = not no_write_expected or before == after
    return {
        "ordinal": signal.ordinal,
        "signal_id": signal.signal_id,
        "category": signal.category,
        "content": signal.content,
        "rubric": signal.rubric,
        "source": {
            "source_key": signal.source_key,
            "item_key": signal.item_key,
            "revision": signal.revision,
            "revision_order": signal.revision_order,
            "predecessor": signal.predecessor,
        },
        "evidence_id": str(evidence.evidence_id),
        "append_disposition": disposition.value,
        "semantic_route": route.value,
        "expected_effects": expected_effects,
        "observed_effects": observed_effects,
        "action_match": observed_effects == expected_effects,
        "canonical_write_effects_expected": expected_writes,
        "canonical_write_effects_observed": canonical_effects,
        "canonical_effect_match": canonical_effects == expected_writes,
        "created_basis_is_exact_trigger": basis_exact,
        "support_attached_trigger": support_grounded,
        "no_write_preserved_current_memory": no_write_preserved,
        "structural": {
            "action_match": observed_effects == expected_effects,
            "canonical_effect_match": canonical_effects == expected_writes,
            "created_basis_is_exact_trigger": basis_exact,
            "support_attached_trigger": support_grounded,
            "no_write_preserved_current_memory": no_write_preserved,
        },
        "outcomes": [_outcome_receipt(outcome) for outcome in outcomes],
        "provider_attempt_ordinals": [attempt["ordinal"] for attempt in attempts],
        "canonical_delta": delta,
    }


def _aggregate(
    signals: list[dict[str, object]], slot_results: list[dict[str, object]]
) -> dict[str, object]:
    category_results: dict[str, dict[str, int]] = {}
    for category in sorted({str(item["category"]) for item in signals}):
        members = [item for item in signals if item["category"] == category]
        category_results[category] = {
            "signals": len(members),
            "action_matches": sum(bool(item["action_match"]) for item in members),
            "canonical_effect_matches": sum(
                bool(item["canonical_effect_match"]) for item in members
            ),
        }
    actions_per_source_revision = [
        {
            "signal_id": item["signal_id"],
            "action_count": sum(
                effect in {"remember", "same_as", "replace", "retire"}
                for effect in item["observed_effects"]
            ),
        }
        for item in signals
    ]
    targets_touched_per_correction = [
        {
            "signal_id": item["signal_id"],
            "target_count": (
                len(item["canonical_delta"]["removed"])
                + len(item["canonical_delta"]["updated_in_place"])
            ),
        }
        for item in signals
        if item["source"]["predecessor"] is not None
    ]
    return {
        "signal_count": len(signals),
        "expected_effect_count": sum(len(item["expected_effects"]) for item in signals),
        "action_match_signals": sum(bool(item["action_match"]) for item in signals),
        "canonical_effect_match_signals": sum(
            bool(item["canonical_effect_match"]) for item in signals
        ),
        "exact_trigger_basis_signals": sum(
            bool(item["created_basis_is_exact_trigger"]) for item in signals
        ),
        "support_grounding_signals": sum(
            bool(item["support_attached_trigger"])
            for item in signals
            if "same_as" in item["expected_effects"]
        ),
        "no_write_preservation_signals": sum(
            bool(item["no_write_preserved_current_memory"])
            for item in signals
            if not item["canonical_write_effects_expected"]
        ),
        "current_slot_count": len(slot_results),
        "current_slots_matched": sum(bool(item["matched"]) for item in slot_results),
        "actions_per_source_revision": actions_per_source_revision,
        "targets_touched_per_correction": targets_touched_per_correction,
        "categories": category_results,
        "failed_signal_ids": [
            item["signal_id"]
            for item in signals
            if not item["action_match"] or not item["canonical_effect_match"]
        ],
        "failed_current_slots": [item["slot"] for item in slot_results if not item["matched"]],
    }


def _run_assay(
    provider: RecordingProvider,
    execution_config: SemanticExecutionConfig,
    *,
    require_oracle_pass: bool,
) -> dict[str, object]:
    database = f"fyralis_company25_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise AssayFailure(
            "25-signal assay requires a reachable local PostgreSQL server"
        ) from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        tenant = TenantId("open-synthetic-northstar-25")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("company25-worker"),
            policy_version=1,
        )
        clock = FrozenClock(FROZEN_AT)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        objects = _register_objects(registry, tenant)
        _register_sources(ledger, tenant)
        retrieval = PostgresRetrieval(connect)
        memory = MemoryLedger(connect, clock=clock)
        journal = PostgresRunJournal(connect, clock=clock)
        loop = SemanticLoop(
            provider,
            retrieval,
            retrieval,
            TrustedAdmission(ledger, registry),
            memory,
            journal,
        )
        assimilation = AssimilationWorker(
            ledger,
            retrieval,
            loop,
            PostgresAssimilationJobs(connect, clock=clock),
            config=execution_config,
            clock=clock,
            max_attempts=1,
        )
        reconciliation_store = PostgresReconciliationStore(
            connect,
            ledger,
            memory,
            registry,
            clock=clock,
        )
        reconciliation = ReconciliationWorker(
            ledger,
            registry,
            ledger,
            registry,
            ReconciliationImpactSelector(memory),
            retrieval,
            loop,
            reconciliation_store,
            config=execution_config,
            clock=clock,
            max_attempts=1,
        )

        signal_receipts: list[dict[str, object]] = []
        total_repairs = 0
        total_searches = 0
        for signal in SIGNALS:
            before = _current(memory, tenant, principal)
            attempt_start = len(provider.attempts)
            evidence, route, disposition = _append_signal(
                ledger,
                registry,
                objects,
                tenant,
                principal,
                signal,
            )
            if ledger.get(tenant, evidence.evidence_id, principal) != evidence:
                raise AssayFailure(f"signal {signal.signal_id} was not durable before semantics")
            work_results: tuple[object, ...]
            if route == SemanticRoute.ASSIMILATE:
                work_results = assimilation.run_once(
                    tenant,
                    principal,
                    f"company25-assimilate-{signal.ordinal:02d}",
                    limit=1,
                )
            elif route == SemanticRoute.RECONCILE:
                scope = reconciliation.route_evidence_once(
                    tenant,
                    principal,
                    f"company25-route-{signal.ordinal:02d}",
                )
                if scope is None:
                    raise AssayFailure(f"signal {signal.signal_id} did not schedule reconciliation")
                work_results = reconciliation.work_once(
                    tenant,
                    principal,
                    f"company25-reconcile-{signal.ordinal:02d}",
                    limit=10,
                )
            else:
                raise AssayFailure(f"signal {signal.signal_id} did not receive a semantic route")
            outcomes = tuple(
                outcome for result in work_results for outcome in _extract_outcomes(result)
            )
            total_repairs += sum(outcome.repairs for outcome in outcomes)
            total_searches += sum(outcome.searches for outcome in outcomes)
            after = _current(memory, tenant, principal)
            attempts = provider.attempts[attempt_start:]
            transport_failures = [
                attempt for attempt in attempts if attempt.get("transport_passed") is False
            ]
            if transport_failures:
                failure = transport_failures[0]
                raise AssayFailure(
                    f"provider transport failed at signal {signal.signal_id}; "
                    f"error_type={failure.get('error_type', 'unknown')}"
                )
            delta = _canonical_delta(memory, tenant, principal, before, after)
            receipt = _signal_receipt(
                signal,
                evidence,
                route,
                disposition,
                before,
                after,
                outcomes,
                attempts,
                delta,
            )
            receipt["locality_provenance"] = _locality_provenance_receipt(
                signal.signal_id,
                attempts,
                delta,
                LOCALITY_POLICIES.get(signal.signal_id),
            )
            signal_receipts.append(receipt)
            if require_oracle_pass and (
                not receipt["action_match"]
                or not receipt["canonical_effect_match"]
                or not receipt["created_basis_is_exact_trigger"]
                or not receipt["support_attached_trigger"]
                or not receipt["no_write_preserved_current_memory"]
            ):
                raise AssayFailure(f"provider-free oracle failed at signal {signal.signal_id}")

        current = _current(memory, tenant, principal)
        slot_results = _score_current_slots(current)
        aggregate = _aggregate(signal_receipts, slot_results)
        semantic_quality = _semantic_quality_receipt(
            current,
            SEMANTIC_OBLIGATIONS,
            TOPOLOGY_POLICY,
        )
        obligation_result = semantic_quality["semantic_obligations"]
        topology_result = semantic_quality["topology"]
        locality_failures = [
            item for item in signal_receipts if not item["locality_provenance"]["passed"]
        ]
        if require_oracle_pass:
            if len(current) != 13:
                raise AssayFailure("provider-free final current Proposition count is not 13")
            if not obligation_result["passed"]:
                raise AssayFailure("provider-free set-aware semantic obligations did not pass")
            if locality_failures:
                raise AssayFailure("provider-free locality/provenance policy did not pass")
            if aggregate["current_slots_matched"] != aggregate["current_slot_count"]:
                failed_slots = [item["slot"] for item in slot_results if not item["matched"]]
                raise AssayFailure(
                    f"provider-free current-slot oracle did not match {failed_slots!r}"
                )
        response_kinds = Counter(
            str(attempt.get("response_kind", "transport_failure")) for attempt in provider.attempts
        )
        return {
            "company": COMPANY,
            "scenario_manifest": [
                {
                    "ordinal": signal.ordinal,
                    "signal_id": signal.signal_id,
                    "category": signal.category,
                    "content": signal.content,
                    "expected_effects": signal.expected_effects,
                    "rubric": signal.rubric,
                }
                for signal in SIGNALS
            ],
            "signals": signal_receipts,
            "final_current_propositions": [_proposition_receipt(item) for item in current],
            "current_slot_results": slot_results,
            **semantic_quality,
            "aggregate": {
                **aggregate,
                "semantic_obligation_passed": obligation_result["passed"],
                "semantic_requirement_count": len(obligation_result["matches"]),
                "semantic_requirements_matched": sum(
                    bool(item["proposition_indexes"]) for item in obligation_result["matches"]
                ),
                "topology_warning_count": len(topology_result["warnings"]),
                "overlapping_fact_count": topology_result["overlapping_fact_count"],
                "overlapping_fact_rate_per_current_proposition": (
                    topology_result["overlapping_fact_count"] / len(current) if current else 0.0
                ),
                "locality_provenance_failure_signal_ids": [
                    item["signal_id"] for item in locality_failures
                ],
                "final_current_proposition_count": len(current),
                "provider_response_kinds": dict(sorted(response_kinds.items())),
                "semantic_repairs": total_repairs,
                "searches": total_searches,
            },
        }
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--provider",
        choices=("scripted", "codex-cli"),
        default="scripted",
        help="Use scripted for provider-free preflight; codex-cli requires explicit authorization.",
    )
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--timeout-seconds", type=float, default=120.0)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error(f"refusing to overwrite existing receipt: {args.output}")
    if args.provider == "codex-cli" and not args.authorize_live:
        parser.error("--provider codex-cli requires --authorize-live")
    if args.provider == "scripted" and args.authorize_live:
        parser.error("--authorize-live is valid only with --provider codex-cli")
    return args


def _write_receipt(path: Path, receipt: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv)
    _validate_manifest()
    started_at = datetime.now(UTC)
    cli_config = CodexCliConfig(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout_seconds=args.timeout_seconds,
    )
    delegate: SemanticProvider = (
        CodexCliProvider(cli_config) if args.provider == "codex-cli" else OracleProvider()
    )
    provider = RecordingProvider(delegate, PHYSICAL_CALL_LIMIT)
    execution_config = SemanticExecutionConfig(
        provider_id=args.provider,
        model_version=(cli_config.model if args.provider == "codex-cli" else "oracle-v1"),
        max_search_rounds=0,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )
    receipt: dict[str, object] = {
        "kind": "northstar_systems_25_signal_exploratory_assay",
        "claim_boundary": (
            "Twenty-five ordered open-synthetic signals from one coherent company biography "
            "through real workflow orchestration, Trusted Admission and disposable canonical "
            "PostgreSQL ledgers. Exploratory strengths/weaknesses evidence only; not I11 formal "
            "qualification, application provider selection, deployment or production operation."
        ),
        "provider": args.provider,
        "started_at": started_at.isoformat(),
        "git_head": _git_head(),
        "runtime_tree_digest": _runtime_digest(),
        "manifest_digest": _manifest_digest(),
        "codex_cli_version": _cli_version(cli_config.executable),
        "model": cli_config.model if args.provider == "codex-cli" else "oracle-v1",
        "reasoning_effort": (
            cli_config.reasoning_effort if args.provider == "codex-cli" else "not_applicable"
        ),
        "signal_count": len(SIGNALS),
        "expected_live_physical_calls": EXPECTED_LIVE_CALLS,
        "physical_call_limit": PHYSICAL_CALL_LIMIT,
        "transport_retries": 0,
        "execution_config": execution_config.model_dump(mode="json"),
    }
    completed = False
    try:
        receipt["result"] = _run_assay(
            provider,
            execution_config,
            require_oracle_pass=args.provider == "scripted",
        )
        completed = True
    except Exception as error:
        receipt["error_type"] = type(error).__name__
        receipt["error"] = str(error)
    receipt.update(
        {
            "finished_at": datetime.now(UTC).isoformat(),
            "duration_seconds": round((datetime.now(UTC) - started_at).total_seconds(), 3),
            "physical_calls": len(provider.attempts),
            "provider_attempts": provider.attempts,
            "completed": completed,
        }
    )
    _write_receipt(args.output, receipt)
    print(
        json.dumps(
            {
                "provider": receipt["provider"],
                "completed": receipt["completed"],
                "physical_calls": receipt["physical_calls"],
                "duration_seconds": receipt["duration_seconds"],
                "aggregate": (
                    receipt.get("result", {}).get("aggregate")
                    if isinstance(receipt.get("result"), dict)
                    else None
                ),
                "error_type": receipt.get("error_type"),
                "error": receipt.get("error"),
                "receipt": str(args.output),
            },
            indent=2,
        )
    )
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
