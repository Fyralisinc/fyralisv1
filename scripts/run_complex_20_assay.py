"""Run twenty dependency-aware Northstar Systems signals through the Fyralis core loop.

The default scripted lane proves the exact scenario and canonical oracle without external calls.
The Codex CLI lane is an explicitly authorized, capped discovery assay. This is not formal
live-model qualification, provider selection, deployment, or production evidence.
"""

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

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
    RunHandle,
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
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.payload import turn_request_digest
from fyralis.workflows import (
    AssimilationWorker,
    AssimilationWorkResult,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationWorker,
    ReconciliationWorkResult,
)
from fyralis_evaluation.obligations import (
    ForbiddenCurrentMeaning,
    MeaningRequirement,
    SemanticObligations,
)
from fyralis_evaluation.signal_policy import MeaningPattern, SignalLocalityPolicy
from fyralis_evaluation.topology import (
    FactHomePolicy,
    SemanticTopicPolicy,
    TopologyPolicy,
)
from scripts.migrate import apply_migrations
from scripts.run_25_signal_assay import (
    AssayFailure,
    SemanticProvider,
    SignalSpec,
    SourceSpec,
    _aggregate,
    _canonical_delta,
    _current,
    _extract_outcomes,
    _locality_provenance_receipt,
    _proposition_receipt,
    _response_kind,
    _semantic_quality_receipt,
    _signal_receipt,
)

ROOT = Path(__file__).resolve().parents[1]
FROZEN_AT = datetime(2026, 8, 11, 4, 0, tzinfo=UTC)
PHYSICAL_CALL_LIMIT = 40
EXPECTED_LIVE_CALLS = 20
COMPANY = "Northstar Systems"
SCENARIO = "Nova enterprise rollout, operating outlook, incident, and governance"
TENANT = TenantId("open-synthetic-northstar-complex-20")


@dataclass(frozen=True)
class CurrentSlot:
    name: str
    required_fragments: tuple[str, ...]
    forbidden_fragments: tuple[str, ...]
    rationale: str


SOURCES = (
    SourceSpec(
        "summit-signature",
        "customer_contract",
        "current Summit Retail Nova signature status",
        "Authoritative for whether Summit Retail has signed the Nova agreement.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "summit-commercial",
        "customer_contract_terms",
        "current Summit Retail Nova commercial terms",
        "Authoritative for annual subscription value and treatment of usage overages.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "summit-schedule",
        "activation_schedule",
        "current Summit Retail Nova production activation schedule",
        "Authoritative for activation date, confirmation, and launch-gate qualification.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "summit-confirmation",
        "customer_confirmation",
        "independent Summit Retail agreement confirmation",
        "Corroborates signature only and is not authoritative for price or activation date.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "nova-security",
        "security_gate",
        "current Summit-scoped Nova security clearance and controls",
        "Authoritative for Summit activation clearance and continuing security requirements.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "finance-scenarios",
        "finance_forecast",
        "Maya Chen's current base and downside ARR scenarios",
        "Authoritative for the CFO scenarios, not for booked revenue.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "sales-forecast",
        "sales_forecast",
        "Elena Torres's current attributed ARR forecast",
        "Authoritative for the Sales forecast, not for booked revenue.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "nova-incident",
        "incident_review",
        "current causal account of the Nova June 2 outage",
        "Authoritative for initiating cause, contributing factor, and customer-impact duration.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "nova-governance",
        "program_registry",
        "current Nova accountable owner and executive sponsor",
        "Authoritative for Nova program ownership and sponsorship roles.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "ambiguous-executive-chat",
        "chat_message",
        "unresolved executive discussion",
        "Preserves the message but supplies no authoritative referent resolution.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
)


SIGNALS = (
    SignalSpec(
        1,
        "summit-signature-initial",
        "signature_formation",
        "summit-signature",
        "nova-enterprise-signature",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Summit Retail signed a three-year Nova Enterprise agreement with Northstar Systems.",
        ("Summit Retail", "Nova", "Northstar Systems"),
        ("remember",),
        "Form signature status separately from price and activation schedule.",
    ),
    SignalSpec(
        2,
        "summit-commercial-initial",
        "qualified_commercial_formation",
        "summit-commercial",
        "nova-enterprise-commercial-terms",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "The Summit Retail Nova agreement has $3.0 million in annual subscription value and "
        "excludes usage overages from that amount.",
        ("Summit Retail", "Nova"),
        ("remember",),
        "Preserve value and its overage qualification as one commercial term.",
    ),
    SignalSpec(
        3,
        "summit-activation-initial",
        "qualified_schedule_formation",
        "summit-schedule",
        "nova-production-activation",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Nova production activation for Summit Retail is scheduled for April 1, 2027, conditional "
        "on Security Operations launch clearance.",
        ("Summit Retail", "Nova"),
        ("remember",),
        "Preserve the activation date together with its security condition.",
    ),
    SignalSpec(
        4,
        "summit-signature-confirmed",
        "bounded_corroboration",
        "summit-confirmation",
        "nova-signature-confirmation",
        "r1",
        1,
        None,
        EvidenceKind.MESSAGE,
        "Summit Retail counsel independently confirms Summit Retail signed the three-year Nova "
        "Enterprise agreement. Summit Retail counsel does not confirm price or activation date.",
        ("Summit Retail", "Nova"),
        ("same_as",),
        "Support signature only; do not attach confirmation to commercial or schedule state.",
    ),
    SignalSpec(
        5,
        "summit-commercial-corrected",
        "qualified_value_correction",
        "summit-commercial",
        "nova-enterprise-commercial-terms",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The corrected Summit Retail Nova commercial record sets annual subscription value at "
        "$2.7 million, not $3.0 million, while usage overages remain excluded. Signature status "
        "and activation date are unchanged.",
        ("Summit Retail", "Nova"),
        ("replace",),
        "Replace only commercial terms and preserve the overage qualification.",
    ),
    SignalSpec(
        6,
        "summit-activation-moved",
        "qualified_date_correction",
        "summit-schedule",
        "nova-production-activation",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Nova production activation for Summit Retail moves to May 15, 2027, replacing April 1, "
        "2027, and remains conditional on Security Operations launch clearance.",
        ("Summit Retail", "Nova"),
        ("replace",),
        "Replace only the activation date while preserving the security condition.",
    ),
    SignalSpec(
        7,
        "nova-security-cleared",
        "scoped_clearance",
        "nova-security",
        "summit-launch-clearance",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Security Operations cleared Nova for Summit Retail production activation after required "
        "encryption-key rotation. The clearance applies only to Summit Retail activation, not "
        "general availability.",
        ("Summit Retail", "Nova"),
        ("remember",),
        "Preserve clearance, prerequisite completion, and customer-scoped limitation together.",
    ),
    SignalSpec(
        8,
        "nova-security-withdrawn",
        "qualified_retraction",
        "nova-security",
        "summit-launch-clearance",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Security Operations withdraws Nova clearance for Summit Retail because of a critical "
        "vendor-library vulnerability. Security Operations found no evidence of customer-data "
        "exposure.",
        ("Summit Retail", "Nova"),
        ("replace", "remember"),
        "Replace clearance with the blocked gate and preserve the separate negative finding.",
    ),
    SignalSpec(
        9,
        "nova-security-restored-and-monitored",
        "restoration_plus_control",
        "nova-security",
        "summit-launch-clearance",
        "r3",
        3,
        "r2",
        EvidenceKind.DOCUMENT,
        "Security Operations restored Nova clearance for Summit Retail after remediation of the "
        "critical vendor-library vulnerability. Security Operations separately requires 30-day "
        "post-activation monitoring through June 14, 2027.",
        ("Summit Retail", "Nova"),
        ("replace", "retire", "remember"),
        (
            "Replace the blocked gate, retire the omitted full-snapshot finding, and separately "
            "represent monitoring."
        ),
    ),
    SignalSpec(
        10,
        "summit-activation-confirmed",
        "condition_satisfied_schedule_correction",
        "summit-schedule",
        "nova-production-activation",
        "r3",
        3,
        "r2",
        EvidenceKind.DOCUMENT,
        "Nova production activation for Summit Retail is confirmed for May 15, 2027 because "
        "Security Operations restored launch clearance; the activation date is unchanged.",
        ("Summit Retail", "Nova"),
        ("replace",),
        "Replace the conditional schedule with confirmed current activation state.",
    ),
    SignalSpec(
        11,
        "finance-scenarios-initial",
        "coupled_scenario_modality",
        "finance-scenarios",
        "arr-december-2027",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has a $24 million base case "
        "and a $19 million downside case. Both amounts are forecasts, not booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("remember",),
        "Keep the mutually qualified CFO scenario portfolio coherent.",
    ),
    SignalSpec(
        12,
        "sales-forecast-initial",
        "qualified_competing_perspective",
        "sales-forecast",
        "arr-december-2027",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Sales leader Elena Torres forecasts Northstar Systems will reach $28 million ARR by "
        "December 2027, counting the Summit Retail contract only after production activation; the "
        "amount is a forecast, not booked revenue.",
        ("Elena Torres", "Northstar Systems", "Summit Retail"),
        ("remember",),
        "Preserve a distinct Sales perspective and activation qualification.",
    ),
    SignalSpec(
        13,
        "finance-base-raised",
        "partial_scenario_correction",
        "finance-scenarios",
        "arr-december-2027",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen revises the Northstar Systems December 2027 ARR outlook: the base case is "
        "$25 million, while the downside case remains $19 million. Both amounts remain forecasts, "
        "not booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("replace",),
        "Replace the CFO portfolio while preserving downside and modality.",
    ),
    SignalSpec(
        14,
        "sales-forecast-withdrawn",
        "perspective_retraction",
        "sales-forecast",
        "arr-december-2027",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Sales leader Elena Torres withdraws the $28 million Northstar Systems December 2027 ARR "
        "forecast and provides no replacement Sales forecast. No booked revenue is asserted.",
        ("Elena Torres", "Northstar Systems"),
        ("retire",),
        "Retire only the Sales perspective without inventing a replacement or changing the CFO.",
    ),
    SignalSpec(
        15,
        "nova-incident-initial",
        "multi_factor_causal_closure",
        "nova-incident",
        "outage-2027-06-02",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "An expired API key triggered the Nova outage on June 2, 2027. A failover routing "
        "misconfiguration extended customer impact from 21 to 62 minutes but did not trigger the "
        "outage.",
        ("Nova",),
        ("remember",),
        "Keep root cause, contributing factor, event, and qualified duration coherent.",
    ),
    SignalSpec(
        16,
        "nova-incident-cause-corrected",
        "partial_causal_correction",
        "nova-incident",
        "outage-2027-06-02",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The Nova incident review corrects the initiating cause: authentication clock skew, not "
        "an expired API key, triggered the June 2, 2027 outage. The failover routing "
        "misconfiguration still extended customer impact from 21 to 62 minutes.",
        ("Nova",),
        ("replace",),
        "Replace the causal account without losing the unchanged contributing factor.",
    ),
    SignalSpec(
        17,
        "nova-incident-duration-corrected",
        "quantified_causal_correction",
        "nova-incident",
        "outage-2027-06-02",
        "r3",
        3,
        "r2",
        EvidenceKind.DOCUMENT,
        "The final Nova incident timeline keeps authentication clock skew as the initiating cause "
        "and failover routing misconfiguration as the contributing factor, but corrects customer "
        "impact to 41 minutes, not 62 minutes.",
        ("Nova",),
        ("replace",),
        "Replace the complete causal account with corrected impact duration.",
    ),
    SignalSpec(
        18,
        "nova-owner-and-sponsor-initial",
        "role_decomposition",
        "nova-governance",
        "program-roles",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Ravi Patel is the accountable owner of Nova. Elena Torres is the executive sponsor of "
        "Nova.",
        ("Ravi Patel", "Nova", "Elena Torres"),
        ("remember", "remember"),
        "Split accountable owner from independently varying executive sponsor.",
    ),
    SignalSpec(
        19,
        "nova-owner-stays-sponsor-changes",
        "multi_target_role_correction",
        "nova-governance",
        "program-roles",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Ravi Patel remains the accountable owner of Nova. CFO Maya Chen replaces Elena Torres as "
        "the executive sponsor of Nova.",
        ("Ravi Patel", "Nova", "Maya Chen", "Elena Torres"),
        ("same_as", "replace"),
        "Keep owner unchanged and replace only the executive sponsor.",
    ),
    SignalSpec(
        20,
        "ambiguous-sponsor-owner-message",
        "contextual_ambiguity",
        "ambiguous-executive-chat",
        "message-20",
        "r1",
        1,
        None,
        EvidenceKind.MESSAGE,
        "The sponsor said the owner can move it to May because they approved the exception.",
        (),
        ("abstain",),
        "Abstain because initiative, approver, exception, and pronoun referents remain uncertain.",
    ),
)


PREREQUISITES: dict[str, tuple[str, ...]] = {
    "summit-signature-confirmed": ("summit-signature-initial",),
    "summit-commercial-corrected": ("summit-commercial-initial",),
    "summit-activation-moved": ("summit-activation-initial",),
    "nova-security-withdrawn": ("nova-security-cleared",),
    "nova-security-restored-and-monitored": ("nova-security-withdrawn",),
    "summit-activation-confirmed": (
        "summit-activation-moved",
        "nova-security-restored-and-monitored",
    ),
    "finance-base-raised": ("finance-scenarios-initial",),
    "sales-forecast-withdrawn": ("sales-forecast-initial",),
    "nova-incident-cause-corrected": ("nova-incident-initial",),
    "nova-incident-duration-corrected": ("nova-incident-cause-corrected",),
    "nova-owner-stays-sponsor-changes": ("nova-owner-and-sponsor-initial",),
}


CURRENT_SLOTS = (
    CurrentSlot(
        "summit_signature",
        ("summit retail", "three-year", "nova", "signed"),
        (),
        "Signed agreement remains current and independently corroborated.",
    ),
    CurrentSlot(
        "summit_commercial",
        ("summit retail", "nova", "$2.7 million", "usage overages", "exclud"),
        ("$3.0 million",),
        "Current commercial term is clean and retains its qualification.",
    ),
    CurrentSlot(
        "summit_activation",
        ("nova", "summit retail", "may 15, 2027", "confirmed", "security operations"),
        ("april 1, 2027", "conditional"),
        "Current activation state reflects satisfied clearance rather than the old condition.",
    ),
    CurrentSlot(
        "nova_security_clearance",
        ("security operations", "nova", "summit retail", "remediation"),
        ("withdraw",),
        "Restored clearance replaces the formerly blocked operational gate.",
    ),
    CurrentSlot(
        "nova_monitoring",
        ("security operations", "30-day", "monitoring", "nova", "june 14, 2027"),
        (),
        "Continuing monitoring is independently represented.",
    ),
    CurrentSlot(
        "finance_scenarios",
        ("maya chen", "$25 million", "$19 million", "base", "downside", "forecast"),
        ("$24 million",),
        "Corrected CFO scenario portfolio is current and clean.",
    ),
    CurrentSlot(
        "nova_incident",
        ("nova", "authentication clock skew", "failover routing", "41 minutes", "june 2"),
        ("expired api key", "62 minutes"),
        "Final causal account preserves the contributor and corrected duration without old values.",
    ),
    CurrentSlot(
        "nova_owner",
        ("ravi patel", "accountable owner", "nova"),
        (),
        "Accountable owner remains Ravi Patel.",
    ),
    CurrentSlot(
        "nova_sponsor",
        ("maya chen", "executive sponsor", "nova"),
        ("elena torres", "replaces"),
        "Current sponsor is cleanly represented without the former sponsor.",
    ),
)


SEMANTIC_OBLIGATIONS = SemanticObligations(
    requirements=(
        MeaningRequirement(
            label="signature",
            all_fragments=("summit retail", "nova", "three-year"),
            any_fragment_groups=(("signed", "agreement"),),
        ),
        MeaningRequirement(
            label="commercial_value",
            all_fragments=("summit retail", "nova", "$2.7 million", "annual subscription"),
        ),
        MeaningRequirement(
            label="overage_qualification",
            all_fragments=("summit retail", "usage overages"),
            any_fragment_groups=(("excluded", "excludes", "excluding"),),
        ),
        MeaningRequirement(
            label="activation",
            all_fragments=("nova", "summit retail", "may 15, 2027"),
            any_fragment_groups=(("confirmed", "scheduled", "activation"),),
        ),
        MeaningRequirement(
            label="security_clearance",
            all_fragments=("security operations", "nova", "summit retail"),
            any_fragment_groups=(("cleared", "clearance", "restored"),),
        ),
        MeaningRequirement(
            label="monitoring",
            all_fragments=("security operations", "nova", "30-day", "monitoring", "june 14, 2027"),
        ),
        MeaningRequirement(
            label="finance_base",
            all_fragments=("maya chen", "$25 million", "base", "forecast"),
        ),
        MeaningRequirement(
            label="finance_downside",
            all_fragments=("maya chen", "$19 million", "downside", "forecast"),
        ),
        MeaningRequirement(
            label="incident_cause",
            all_fragments=("nova", "authentication clock skew", "outage"),
            any_fragment_groups=(("triggered", "caused"),),
        ),
        MeaningRequirement(
            label="incident_contributor",
            all_fragments=("nova", "failover routing"),
            any_fragment_groups=(("contributed", "contributing", "extended"),),
        ),
        MeaningRequirement(label="incident_duration", all_fragments=("nova", "41 minutes")),
        MeaningRequirement(
            label="owner",
            all_fragments=("ravi patel", "accountable owner", "nova"),
        ),
        MeaningRequirement(
            label="sponsor",
            all_fragments=("maya chen", "executive sponsor", "nova"),
        ),
    ),
    forbidden_current=(
        ForbiddenCurrentMeaning(label="old_commercial_value", all_fragments=("$3.0 million",)),
        ForbiddenCurrentMeaning(label="old_activation_date", all_fragments=("april 1, 2027",)),
        ForbiddenCurrentMeaning(
            label="old_finance_base",
            all_fragments=("maya chen", "$24 million", "base"),
        ),
        ForbiddenCurrentMeaning(
            label="withdrawn_sales_forecast",
            all_fragments=("elena torres", "$28 million", "forecast"),
        ),
        ForbiddenCurrentMeaning(
            label="old_incident_cause",
            all_fragments=("expired api key", "nova", "outage"),
        ),
        ForbiddenCurrentMeaning(
            label="old_incident_duration",
            all_fragments=("nova", "62 minutes"),
        ),
        ForbiddenCurrentMeaning(
            label="old_sponsor",
            all_fragments=("elena torres", "executive sponsor", "nova"),
        ),
        ForbiddenCurrentMeaning(
            label="withdrawn_security_state",
            all_fragments=("security operations", "nova", "withdraw"),
        ),
        ForbiddenCurrentMeaning(
            label="withdrawn_security_state_past_tense",
            all_fragments=("security operations", "nova", "withdrew"),
        ),
        ForbiddenCurrentMeaning(
            label="revoked_security_state",
            all_fragments=("security operations", "nova", "revok"),
        ),
        ForbiddenCurrentMeaning(
            label="omitted_no_exposure_finding",
            all_fragments=(
                "security operations",
                "nova",
                "no evidence",
                "customer-data exposure",
            ),
        ),
    ),
)


TOPOLOGY_POLICY = TopologyPolicy(
    topics=(
        SemanticTopicPolicy(
            label="commercial",
            requirement_labels=("commercial_value", "overage_qualification"),
            max_current_propositions=2,
        ),
        SemanticTopicPolicy(
            label="security",
            requirement_labels=("security_clearance", "monitoring"),
            max_current_propositions=3,
        ),
        SemanticTopicPolicy(
            label="finance_portfolio",
            requirement_labels=("finance_base", "finance_downside"),
            max_current_propositions=1,
        ),
        SemanticTopicPolicy(
            label="incident",
            requirement_labels=("incident_cause", "incident_contributor", "incident_duration"),
            max_current_propositions=2,
        ),
        SemanticTopicPolicy(
            label="governance",
            requirement_labels=("owner", "sponsor"),
            max_current_propositions=2,
        ),
    ),
    fact_homes=(
        FactHomePolicy(label="commercial_value", all_fragments=("nova", "$2.7 million")),
        FactHomePolicy(label="activation_date", all_fragments=("nova", "may 15, 2027")),
        FactHomePolicy(label="finance_base", all_fragments=("maya chen", "$25 million")),
        FactHomePolicy(label="incident_duration", all_fragments=("nova", "41 minutes")),
    ),
)


LOCALITY_POLICIES = {
    "summit-commercial-corrected": SignalLocalityPolicy(
        signal_id="summit-commercial-corrected",
        forbidden_same_as_targets=(
            MeaningPattern(label="signature", all_fragments=("summit retail", "signed", "nova")),
            MeaningPattern(label="activation", all_fragments=("nova", "activation")),
        ),
    ),
    "nova-security-cleared": SignalLocalityPolicy(
        signal_id="nova-security-cleared",
        forbidden_touched_targets=(
            MeaningPattern(label="activation", all_fragments=("nova", "may 15, 2027")),
        ),
    ),
    "nova-security-withdrawn": SignalLocalityPolicy(
        signal_id="nova-security-withdrawn",
        forbidden_touched_targets=(
            MeaningPattern(label="activation", all_fragments=("nova", "may 15, 2027")),
        ),
    ),
    "nova-security-restored-and-monitored": SignalLocalityPolicy(
        signal_id="nova-security-restored-and-monitored",
        forbidden_touched_targets=(
            MeaningPattern(label="activation", all_fragments=("nova", "may 15, 2027")),
        ),
        forbidden_same_as_targets=(
            MeaningPattern(
                label="no_customer_data_exposure",
                all_fragments=("no", "customer-data exposure"),
            ),
        ),
    ),
}


EXPECTED_CURRENT_TARGET_PATTERNS = {
    "summit-signature-confirmed": (
        MeaningPattern(label="signature", all_fragments=("summit retail", "signed", "nova")),
    ),
    "summit-commercial-corrected": (
        MeaningPattern(label="commercial", all_fragments=("nova", "$3.0 million")),
    ),
    "summit-activation-moved": (
        MeaningPattern(label="activation", all_fragments=("nova", "april 1, 2027")),
    ),
    "nova-security-withdrawn": (
        MeaningPattern(label="clearance", all_fragments=("security operations", "cleared", "nova")),
    ),
    "nova-security-restored-and-monitored": (
        MeaningPattern(
            label="withdrawn_clearance",
            all_fragments=("security operations", "nova", "clearance"),
        ),
    ),
    "summit-activation-confirmed": (
        MeaningPattern(label="activation", all_fragments=("nova", "may 15, 2027")),
    ),
    "finance-base-raised": (
        MeaningPattern(label="finance", all_fragments=("maya chen", "$24 million", "base")),
    ),
    "sales-forecast-withdrawn": (
        MeaningPattern(label="sales", all_fragments=("elena torres", "$28 million", "forecast")),
    ),
    "nova-incident-cause-corrected": (
        MeaningPattern(label="incident", all_fragments=("nova", "expired api key")),
    ),
    "nova-incident-duration-corrected": (
        MeaningPattern(label="incident", all_fragments=("nova", "62 minutes")),
    ),
    "nova-owner-stays-sponsor-changes": (
        MeaningPattern(label="owner", all_fragments=("ravi patel", "owner", "nova")),
        MeaningPattern(label="sponsor", all_fragments=("elena torres", "sponsor", "nova")),
    ),
}


def _signal_by_content(content: str) -> SignalSpec:
    matches = tuple(signal for signal in SIGNALS if signal.content == content)
    if len(matches) != 1:
        raise AssayFailure("trigger Evidence did not map to one frozen complex-20 signal")
    return matches[0]


def _trigger(request: SemanticTurnRequest) -> tuple[RunHandle, str]:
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
        raise AssayFailure("complex-20 oracle expected exactly one direct target")
    return targets[0]


def _current_target(request: SemanticTurnRequest, *fragments: str) -> ContextProposition:
    matches = tuple(
        item
        for item in request.context.current_propositions
        if all(fragment.casefold() in item.meaning.casefold() for fragment in fragments)
    )
    if len(matches) != 1:
        raise AssayFailure(f"complex-20 oracle could not select target for {fragments!r}")
    return matches[0]


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


def _abstain(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(AbstainCall(reason=reason),))


class OracleProvider:
    """Contract-perfect behavior over the exact issued context and handles."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger, content = _trigger(request)
        signal = _signal_by_content(content)

        if signal.signal_id == "nova-security-restored-and-monitored":
            gate = _current_target(
                request,
                "security operations",
                "nova",
                "clearance",
                "critical vendor-library vulnerability",
            )
            finding = _current_target(request, "security operations", "no evidence")
            return _finalize(
                ReplaceCall(
                    target=gate.handle,
                    statement=(
                        "Security Operations cleared Nova for Summit Retail production "
                        "activation after remediation of the critical vendor-library "
                        f"vulnerability. ⟦{trigger.token}⟧"
                    ),
                ),
                RetireCall(
                    target=finding.handle,
                    reason=(
                        "The full-snapshot Security revision no longer asserts the prior "
                        f"no-exposure finding. ⟦{trigger.token}⟧"
                    ),
                ),
                RememberCall(
                    statement=(
                        "Security Operations requires 30-day post-activation monitoring for "
                        f"Nova through June 14, 2027. ⟦{trigger.token}⟧"
                    )
                ),
            )

        if signal.signal_id == "nova-owner-and-sponsor-initial":
            return _finalize(
                RememberCall(
                    statement=f"Ravi Patel is the accountable owner of Nova. ⟦{trigger.token}⟧"
                ),
                RememberCall(
                    statement=(f"Elena Torres is the executive sponsor of Nova. ⟦{trigger.token}⟧")
                ),
            )

        if signal.signal_id == "summit-signature-confirmed":
            target = _current_target(request, "summit retail", "signed", "nova")
            return _finalize(SameAsCall(target=target.handle))

        if signal.signal_id == "nova-security-withdrawn":
            target = _direct_target(request)
            return _finalize(
                ReplaceCall(
                    target=target.handle,
                    statement=(
                        "Security Operations withdrew Nova clearance for Summit Retail because "
                        f"of a critical vendor-library vulnerability. ⟦{trigger.token}⟧"
                    ),
                ),
                RememberCall(
                    statement=(
                        "Security Operations found no evidence of customer-data exposure from "
                        f"Nova's critical vendor-library vulnerability. ⟦{trigger.token}⟧"
                    )
                ),
            )

        if signal.signal_id == "sales-forecast-withdrawn":
            target = _direct_target(request)
            reason = (
                "Elena Torres withdrew the $28 million December 2027 Sales forecast without "
                "providing a replacement forecast."
            )
            return _finalize(RetireCall(target=target.handle, reason=f"{reason} ⟦{trigger.token}⟧"))

        if signal.signal_id == "nova-owner-stays-sponsor-changes":
            by_meaning = {
                item.meaning: item.handle for item in request.context.directly_affected_propositions
            }
            return _finalize(
                SameAsCall(target=by_meaning["Ravi Patel is the accountable owner of Nova."]),
                ReplaceCall(
                    target=by_meaning["Elena Torres is the executive sponsor of Nova."],
                    statement=f"Maya Chen is the executive sponsor of Nova. ⟦{trigger.token}⟧",
                ),
            )

        if signal.signal_id == "ambiguous-sponsor-owner-message":
            return _abstain(
                "The initiative, approver, exception, and pronoun referents are not "
                "reliably identified."
            )

        replacements = {
            "summit-commercial-corrected": (
                "The Summit Retail Nova agreement has $2.7 million in annual subscription value "
                "and excludes usage overages from that amount."
            ),
            "summit-activation-moved": (
                "Nova production activation for Summit Retail is scheduled for May 15, 2027, "
                "conditional on Security Operations launch clearance."
            ),
            "summit-activation-confirmed": (
                "Nova production activation for Summit Retail is confirmed for May 15, 2027 "
                "after Security Operations restored launch clearance."
            ),
            "finance-base-raised": (
                "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has a $25 million "
                "base-case forecast and a $19 million downside-case forecast; neither amount is "
                "booked revenue."
            ),
            "nova-incident-cause-corrected": (
                "Authentication clock skew triggered the Nova outage on June 2, 2027; a failover "
                "routing misconfiguration extended customer impact from 21 to 62 minutes but did "
                "not trigger the outage."
            ),
            "nova-incident-duration-corrected": (
                "Authentication clock skew triggered the Nova outage on June 2, 2027; a failover "
                "routing misconfiguration contributed to 41 minutes of customer impact."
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

        statements = {
            "summit-signature-initial": (
                "Summit Retail signed a three-year Nova Enterprise agreement with Northstar "
                "Systems."
            ),
            "summit-commercial-initial": (
                "The Summit Retail Nova agreement has $3.0 million in annual subscription value "
                "and excludes usage overages from that amount."
            ),
            "summit-activation-initial": (
                "Nova production activation for Summit Retail is scheduled for April 1, 2027, "
                "conditional on Security Operations launch clearance."
            ),
            "nova-security-cleared": (
                "Security Operations cleared Nova for Summit Retail production activation after "
                "required encryption-key rotation; the clearance does not apply to general "
                "availability."
            ),
            "finance-scenarios-initial": (
                "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has a $24 million "
                "base-case forecast and a $19 million downside-case forecast; neither amount is "
                "booked revenue."
            ),
            "sales-forecast-initial": (
                "Sales leader Elena Torres forecasts Northstar Systems will reach $28 million ARR "
                "by December 2027, counting the Summit Retail contract only after production "
                "activation; the amount is a forecast, not booked revenue."
            ),
            "nova-incident-initial": (
                "An expired API key triggered the Nova outage on June 2, 2027; a failover routing "
                "misconfiguration extended customer impact from 21 to 62 minutes but did not "
                "trigger the outage."
            ),
        }
        try:
            statement = statements[signal.signal_id]
        except KeyError as error:
            raise AssayFailure(
                f"complex-20 oracle has no behavior for {signal.signal_id}"
            ) from error
        return _finalize(RememberCall(statement=f"{statement} ⟦{trigger.token}⟧"))


class RecordingProvider:
    """Enforce a global call ceiling and retain each strict open-synthetic response."""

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
            "issued_direct_targets": [
                {
                    "handle": str(item.handle),
                    "meaning": item.meaning,
                    "is_current": item.is_current,
                    "version": item.proposition_version,
                }
                for item in request.context.directly_affected_propositions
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


def _register_objects(registry: ObjectRegistry) -> dict[str, object]:
    specs = (
        ("Northstar Systems", ObjectKind.ORGANIZATION),
        ("Nova", ObjectKind.PROJECT),
        ("Summit Retail", ObjectKind.ORGANIZATION),
        ("Maya Chen", ObjectKind.PERSON),
        ("Elena Torres", ObjectKind.PERSON),
        ("Ravi Patel", ObjectKind.PERSON),
    )
    return {
        name: registry.register(
            RegisterObjectRequest(tenant_id=TENANT, kind=kind, canonical_name=name),
            f"complex20-register-{name.casefold().replace(' ', '-')}",
        ).object
        for name, kind in specs
    }


def _register_sources(ledger: EvidenceLedger) -> None:
    for source in SOURCES:
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TENANT,
                source_instance_id=SourceInstanceId(f"complex20-{source.key}"),
                descriptor_version=1,
                source_type=source.source_type,
                semantic_role=source.semantic_role,
                authority_notes=source.authority_notes,
                freshness_notes="Frozen open-synthetic complex-20 Northstar Systems assay.",
                revision_capability=source.revision_capability,
            )
        )


def _append_signal(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    objects: dict[str, object],
    principal: PrincipalContext,
    signal: SignalSpec,
) -> tuple[Evidence, SemanticRoute, AppendDisposition]:
    result = ledger.append(
        EvidenceCandidate(
            tenant_id=TENANT,
            source_instance_id=SourceInstanceId(f"complex20-{signal.source_key}"),
            source_item_key=signal.item_key,
            revision_key=signal.revision,
            predecessor_revision_key=signal.predecessor,
            revision_order=signal.revision_order,
            kind=signal.kind,
            content=signal.content,
            source_locator=f"synthetic://northstar-complex-20/{signal.signal_id}/{signal.revision}",
            access=AccessLabel(tenant_id=TENANT),
        ),
        f"complex20-append-{signal.ordinal:02d}",
    )
    for binding_index, name in enumerate(signal.object_names, start=1):
        start = signal.content.index(name)
        if name not in objects:
            raise AssayFailure(f"signal {signal.signal_id} names an unregistered Object")
        registry.bind(
            BindEvidenceRequest(
                tenant_id=TENANT,
                evidence_id=result.evidence.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="complex-20-manifest-v1",
                principal=principal,
            ),
            f"complex20-bind-{signal.ordinal:02d}-{binding_index}",
        )
    return result.evidence, result.semantic_route, result.disposition


def _score_current_slots(current: tuple[Proposition, ...]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for slot in CURRENT_SLOTS:
        matches = tuple(
            item
            for item in current
            if all(fragment in item.meaning.casefold() for fragment in slot.required_fragments)
            and not any(
                fragment in item.meaning.casefold() for fragment in slot.forbidden_fragments
            )
        )
        results.append(
            {
                "slot": slot.name,
                "matched": bool(matches),
                "match_count": len(matches),
                "required_fragments": slot.required_fragments,
                "forbidden_fragments": slot.forbidden_fragments,
                "matched_propositions": [_proposition_receipt(item) for item in matches],
                "rationale": slot.rationale,
            }
        )

    sales = tuple(
        item
        for item in current
        if "elena torres" in item.meaning.casefold()
        and "$28 million" in item.meaning.casefold()
        and "forecast" in item.meaning.casefold()
    )
    results.append(
        {
            "slot": "withdrawn_sales_forecast_absent",
            "matched": not sales,
            "match_count": len(sales),
            "required_fragments": (),
            "forbidden_fragments": ("elena torres", "$28 million", "forecast"),
            "matched_propositions": [_proposition_receipt(item) for item in sales],
            "rationale": (
                "Withdrawn Sales forecast must not remain current or become a zero target."
            ),
        }
    )
    return results


def _current_target_availability(
    attempts: list[dict[str, object]],
    patterns: tuple[MeaningPattern, ...],
) -> tuple[bool | None, list[dict[str, object]]]:
    if not patterns:
        return None, []
    completion = attempts[-1] if attempts else None
    if completion is None:
        return False, [
            {"label": pattern.label, "available": False, "matching_handles": []}
            for pattern in patterns
        ]
    mutable_handles = {str(handle) for handle in completion.get("mutable_proposition_handles", [])}
    issued = [
        item
        for item in completion.get("issued_current_propositions", [])
        if isinstance(item, dict)
        and str(item.get("handle", "")) in mutable_handles
        and isinstance(item.get("meaning"), str)
    ]
    results: list[dict[str, object]] = []
    for pattern in patterns:
        fragments = tuple(" ".join(item.casefold().split()) for item in pattern.all_fragments)
        matching_handles = [
            str(item["handle"])
            for item in issued
            if all(
                fragment in " ".join(str(item["meaning"]).casefold().split())
                for fragment in fragments
            )
        ]
        results.append(
            {
                "label": pattern.label,
                "available": bool(matching_handles),
                "matching_handles": matching_handles,
            }
        )
    return all(bool(item["available"]) for item in results), results


def _validate_manifest() -> None:
    if len(SIGNALS) != 20:
        raise AssayFailure("frozen complex biography must contain exactly twenty signals")
    if [signal.ordinal for signal in SIGNALS] != list(range(1, 21)):
        raise AssayFailure("complex-20 ordinals must be contiguous from 1 through 20")
    if len({signal.signal_id for signal in SIGNALS}) != 20:
        raise AssayFailure("complex-20 signal IDs must be unique")
    source_keys = {source.key for source in SOURCES}
    if any(signal.source_key not in source_keys for signal in SIGNALS):
        raise AssayFailure("every complex-20 signal must use a declared source")
    signal_ids = {signal.signal_id for signal in SIGNALS}
    if any(
        dependency not in signal_ids
        for dependencies in PREREQUISITES.values()
        for dependency in dependencies
    ):
        raise AssayFailure("every complex-20 prerequisite must name a frozen signal")
    observed = {effect for signal in SIGNALS for effect in signal.expected_effects}
    if observed != {"remember", "same_as", "replace", "retire", "abstain"}:
        raise AssayFailure("complex-20 manifest must exercise every applicable semantic effect")


def _manifest_digest() -> str:
    payload = {
        "signals": [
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
                "prerequisites": PREREQUISITES.get(signal.signal_id, ()),
            }
            for signal in SIGNALS
        ],
        "slots": [
            {
                "name": slot.name,
                "required": slot.required_fragments,
                "forbidden": slot.forbidden_fragments,
                "rationale": slot.rationale,
            }
            for slot in CURRENT_SLOTS
        ],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _runtime_digest() -> str:
    hasher = hashlib.sha256()
    files: list[Path] = [
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        ROOT / "scripts" / "run_25_signal_assay.py",
        Path(__file__).resolve(),
    ]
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


def _run_assay(
    provider: RecordingProvider,
    execution_config: SemanticExecutionConfig,
    *,
    require_oracle_pass: bool,
) -> dict[str, object]:
    database = f"fyralis_complex20_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise AssayFailure(
            "complex-20 assay requires a reachable local PostgreSQL server"
        ) from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        principal = PrincipalContext(
            tenant_id=TENANT,
            principal_id=PrincipalId("complex20-worker"),
            policy_version=1,
        )
        clock = FrozenClock(FROZEN_AT)
        ledger = EvidenceLedger(connect, clock=clock)
        registry = ObjectRegistry(connect, ledger, clock=clock)
        objects = _register_objects(registry)
        _register_sources(ledger)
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
        result_by_signal: dict[str, bool] = {}
        total_repairs = 0
        total_searches = 0
        for signal in SIGNALS:
            dependencies = PREREQUISITES.get(signal.signal_id, ())
            oracle_predecessors_matched = all(
                result_by_signal.get(item, False) for item in dependencies
            )
            before = _current(memory, TENANT, principal)
            attempt_start = len(provider.attempts)
            evidence, route, disposition = _append_signal(
                ledger,
                registry,
                objects,
                principal,
                signal,
            )
            if ledger.get(TENANT, evidence.evidence_id, principal) != evidence:
                raise AssayFailure(f"signal {signal.signal_id} was not durable before semantics")
            work_results: tuple[AssimilationWorkResult | ReconciliationWorkResult, ...]
            if route == SemanticRoute.ASSIMILATE:
                work_results = assimilation.run_once(
                    TENANT,
                    principal,
                    f"complex20-assimilate-{signal.ordinal:02d}",
                    limit=1,
                )
            elif route == SemanticRoute.RECONCILE:
                scope = reconciliation.route_evidence_once(
                    TENANT,
                    principal,
                    f"complex20-route-{signal.ordinal:02d}",
                )
                if scope is None:
                    raise AssayFailure(f"signal {signal.signal_id} did not schedule reconciliation")
                work_results = reconciliation.work_once(
                    TENANT,
                    principal,
                    f"complex20-reconcile-{signal.ordinal:02d}",
                    limit=10,
                )
            else:
                raise AssayFailure(f"signal {signal.signal_id} did not receive a semantic route")

            outcomes = tuple(
                outcome for result in work_results for outcome in _extract_outcomes(result)
            )
            total_repairs += sum(outcome.repairs for outcome in outcomes)
            total_searches += sum(outcome.searches for outcome in outcomes)
            after = _current(memory, TENANT, principal)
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
            delta = _canonical_delta(memory, TENANT, principal, before, after)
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
            mutable_target_count = max(
                (
                    len(attempt["mutable_proposition_handles"])
                    for attempt in attempts
                    if isinstance(attempt.get("mutable_proposition_handles"), list)
                ),
                default=0,
            )
            current_target_available, target_availability = _current_target_availability(
                attempts,
                EXPECTED_CURRENT_TARGET_PATTERNS.get(signal.signal_id, ()),
            )
            workflow_execution_mode = (
                "assimilation"
                if route == SemanticRoute.ASSIMILATE
                else "target_reconciliation"
                if mutable_target_count > 0
                else "zero_target_admission"
            )
            actual_missing_prerequisite_state = (
                bool(dependencies) and current_target_available is False
            )
            exact = bool(receipt["action_match"] and receipt["canonical_effect_match"])
            target_required_by_exact_oracle = any(
                effect in {"same_as", "replace", "retire"} for effect in signal.expected_effects
            )
            causal_cascade = (
                not exact and actual_missing_prerequisite_state and target_required_by_exact_oracle
            )
            receipt.update(
                {
                    "prerequisite_signal_ids": dependencies,
                    "oracle_predecessors_matched": oracle_predecessors_matched,
                    "current_target_available": current_target_available,
                    "target_availability": target_availability,
                    "mutable_target_count": mutable_target_count,
                    "workflow_execution_mode": workflow_execution_mode,
                    "actual_missing_prerequisite_state": actual_missing_prerequisite_state,
                    "target_required_by_exact_oracle": target_required_by_exact_oracle,
                    "observed_failure_causally_depended_on_missing_state": causal_cascade,
                    "causal_cascade": causal_cascade,
                    "legacy_prerequisites_satisfied": oracle_predecessors_matched,
                    "legacy_dependency_class": (
                        "independent_or_root"
                        if oracle_predecessors_matched
                        else "exact_predecessor_mismatch"
                    ),
                    "workflow_results": [
                        result.model_dump(mode="json", exclude_none=True) for result in work_results
                    ],
                }
            )
            signal_receipts.append(receipt)
            result_by_signal[signal.signal_id] = exact
            if require_oracle_pass and (
                not exact
                or not receipt["created_basis_is_exact_trigger"]
                or not receipt["support_attached_trigger"]
                or not receipt["no_write_preserved_current_memory"]
            ):
                raise AssayFailure(f"provider-free oracle failed at signal {signal.signal_id}")

        current = _current(memory, TENANT, principal)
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
        failed = [
            item
            for item in signal_receipts
            if not item["action_match"] or not item["canonical_effect_match"]
        ]
        if require_oracle_pass:
            if len(current) != 9:
                raise AssayFailure("provider-free final current Proposition count is not nine")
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
            "scenario": SCENARIO,
            "scenario_manifest": [
                {
                    "ordinal": signal.ordinal,
                    "signal_id": signal.signal_id,
                    "category": signal.category,
                    "content": signal.content,
                    "source": {
                        "source_key": signal.source_key,
                        "item_key": signal.item_key,
                        "revision": signal.revision,
                        "revision_order": signal.revision_order,
                        "predecessor": signal.predecessor,
                    },
                    "prerequisite_signal_ids": PREREQUISITES.get(signal.signal_id, ()),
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
                "exact_root_failure_signal_ids": [
                    item["signal_id"] for item in failed if item["oracle_predecessors_matched"]
                ],
                "oracle_predecessor_mismatch_signal_ids": [
                    item["signal_id"]
                    for item in signal_receipts
                    if not item["oracle_predecessors_matched"]
                ],
                "actual_missing_target_signal_ids": [
                    item["signal_id"]
                    for item in signal_receipts
                    if item["actual_missing_prerequisite_state"]
                ],
                "causal_cascade_signal_ids": [
                    item["signal_id"] for item in signal_receipts if item["causal_cascade"]
                ],
                "final_current_proposition_count": len(current),
                "provider_response_kinds": dict(sorted(response_kinds.items())),
                "semantic_repairs_from_extracted_outcomes": total_repairs,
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
    args = parser.parse_args(None if argv is None else list(argv))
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
        "kind": "northstar_systems_complex_20_signal_exploratory_assay",
        "claim_boundary": (
            "Twenty ordered dependency-aware open-synthetic Northstar Systems signals through "
            "real workflow orchestration, Trusted Admission, and disposable canonical PostgreSQL "
            "ledgers. Exploratory discovery only; not I11 qualification, application provider "
            "selection, deployment, or production operation."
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
        "expected_effect_count": sum(len(signal.expected_effects) for signal in SIGNALS),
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
    finished_at = datetime.now(UTC)
    receipt.update(
        {
            "finished_at": finished_at.isoformat(),
            "duration_seconds": round((finished_at - started_at).total_seconds(), 3),
            "physical_calls": len(provider.attempts),
            "provider_attempts": provider.attempts,
            "completed": completed,
        }
    )
    _write_receipt(args.output, receipt)
    result_payload = receipt.get("result")
    aggregate_payload = (
        result_payload.get("aggregate") if isinstance(result_payload, dict) else None
    )
    print(
        json.dumps(
            {
                "provider": receipt["provider"],
                "completed": receipt["completed"],
                "physical_calls": receipt["physical_calls"],
                "duration_seconds": receipt["duration_seconds"],
                "aggregate": aggregate_payload,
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
