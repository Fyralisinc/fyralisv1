"""Run ten adversarial Northstar Systems signals through the governed Fyralis core loop.

The scripted lane proves the frozen scenario and canonical oracle without external calls. The
Codex CLI lane is an explicitly authorized, capped discovery assay. This is not formal live-model
qualification, provider selection, deployment, or production evidence.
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

from fyralis.evaluation.obligations import (
    ForbiddenCurrentMeaning,
    MeaningRequirement,
    SemanticObligations,
)
from fyralis.evaluation.signal_policy import MeaningPattern, SignalLocalityPolicy
from fyralis.evaluation.topology import (
    FactHomePolicy,
    SemanticTopicPolicy,
    TopologyPolicy,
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
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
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
FROZEN_AT = datetime(2026, 8, 11, 2, 0, tzinfo=UTC)
PHYSICAL_CALL_LIMIT = 20
EXPECTED_LIVE_CALLS = 10
COMPANY = "Northstar Systems"
SCENARIO = "Orion enterprise launch and 2027 operating outlook"
TENANT = TenantId("open-synthetic-northstar-complex-10")


@dataclass(frozen=True)
class ComplexSlot:
    name: str
    required_fragments: tuple[str, ...]
    forbidden_fragments: tuple[str, ...]
    rationale: str


SOURCES = (
    SourceSpec(
        "orion-contract",
        "customer_contract",
        "current Apex Health Orion commercial terms and activation schedule",
        "Authoritative for the signed agreement, annual value, activation date, and condition.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
    SourceSpec(
        "orion-privacy",
        "privacy_gate",
        "current Privacy Office clearance and separately imposed controls",
        "Authoritative for HIPAA launch clearance and continuing privacy-control requirements.",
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
        "sales-outlook",
        "sales_forecast",
        "Elena Torres's attributed ARR forecast",
        "Authoritative for the Sales forecast, not for booked revenue.",
        RevisionCapability.IMMUTABLE_EVENT,
    ),
    SourceSpec(
        "orion-incident",
        "incident_review",
        "current causal account of the Orion August 20 outage",
        "Authoritative for the initiating cause, contributing delay, and outage duration.",
        RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    ),
)


SIGNALS = (
    SignalSpec(
        1,
        "orion-contract-and-schedule",
        "qualified_decomposition",
        "orion-contract",
        "apex-enterprise-agreement",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Apex Health signed a three-year Orion Enterprise agreement with Northstar Systems at "
        "$2.4 million in annual subscription value. Orion production go-live for Apex Health is "
        "scheduled for November 1, 2026, conditional on Privacy Office HIPAA clearance.",
        ("Apex Health", "Orion", "Northstar Systems"),
        ("remember", "remember"),
        "Split commercial terms from the independently variable qualified activation schedule.",
    ),
    SignalSpec(
        2,
        "orion-value-and-date-corrected",
        "two_target_qualified_correction",
        "orion-contract",
        "apex-enterprise-agreement",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The corrected Apex Health agreement keeps the three-year Orion Enterprise contract "
        "signed and changes annual subscription value to $2.1 million, not $2.4 million. Orion "
        "production go-live for Apex Health moves to December 15, 2026, replacing November 1, "
        "2026, and remains conditional on Privacy Office HIPAA clearance.",
        ("Apex Health", "Orion"),
        ("replace", "replace"),
        "Replace both exact targets while preserving signature and the HIPAA condition.",
    ),
    SignalSpec(
        3,
        "orion-privacy-cleared",
        "independent_gate_with_non_effects",
        "orion-privacy",
        "apex-hipaa-clearance",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Privacy Office completed the HIPAA review and cleared Orion for the Apex Health "
        "production go-live. The clearance changes neither the $2.1 million contract value nor "
        "the December 15, 2026 schedule.",
        ("Orion", "Apex Health"),
        ("remember",),
        "Form one independent clearance without rewriting commercial terms or schedule.",
    ),
    SignalSpec(
        4,
        "orion-privacy-withdrawn",
        "qualified_retraction",
        "orion-privacy",
        "apex-hipaa-clearance",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "Privacy Office withdraws the Orion HIPAA clearance because the business associate "
        "agreement is missing. Privacy Office makes no finding that Orion itself is noncompliant.",
        ("Orion",),
        ("replace",),
        "Replace clearance with the current blocked gate without inventing noncompliance.",
    ),
    SignalSpec(
        5,
        "orion-privacy-restored-and-control-added",
        "restoration_plus_decomposition",
        "orion-privacy",
        "apex-hipaa-clearance",
        "r3",
        3,
        "r2",
        EvidenceKind.DOCUMENT,
        "Privacy Office accepted the signed business associate agreement and cleared Orion again "
        "for the Apex Health production go-live. Privacy Office separately requires quarterly "
        "audit-log reviews for Orion through June 30, 2027.",
        ("Orion", "Apex Health"),
        ("replace", "remember"),
        "Replace the blocked gate with restored clearance and separately represent the control.",
    ),
    SignalSpec(
        6,
        "finance-base-and-downside-scenarios",
        "coupled_scenario_modality",
        "finance-scenarios",
        "arr-december-2027",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has two scenarios: an $18 "
        "million base case and a $14 million downside case. Both amounts are forecasts, not "
        "booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("remember",),
        "Keep the mutually qualified base/downside portfolio together as one coherent outlook.",
    ),
    SignalSpec(
        7,
        "sales-activation-qualified-forecast",
        "conflicting_qualified_perspective",
        "sales-outlook",
        "arr-december-2027",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "Sales leader Elena Torres forecasts Northstar Systems will reach $21 million ARR by "
        "December 2027, excluding the Apex Health contract until production activation; the "
        "amount is a forecast, not booked revenue.",
        ("Elena Torres", "Northstar Systems", "Apex Health"),
        ("remember",),
        "Preserve a distinct Sales perspective and its activation exclusion.",
    ),
    SignalSpec(
        8,
        "finance-base-raised-downside-unchanged",
        "partial_coupled_scenario_correction",
        "finance-scenarios",
        "arr-december-2027",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "CFO Maya Chen revises the Northstar Systems December 2027 ARR outlook: the base case is "
        "$19 million, while the downside case remains $14 million. Both amounts remain forecasts, "
        "not booked revenue.",
        ("Maya Chen", "Northstar Systems"),
        ("replace",),
        "Replace the coupled CFO scenario portfolio while preserving the unchanged downside case.",
    ),
    SignalSpec(
        9,
        "orion-incident-initial-causal-account",
        "multi_factor_causal_closure",
        "orion-incident",
        "outage-2026-08-20",
        "r1",
        1,
        None,
        EvidenceKind.DOCUMENT,
        "The Orion outage on August 20, 2026 lasted 47 minutes. A certificate trust-store "
        "misconfiguration triggered the outage, while delayed monitoring detection extended the "
        "duration from 18 to 47 minutes but did not trigger the outage.",
        ("Orion",),
        ("remember",),
        "Keep initiating cause, qualified contributing factor, event, and duration coherent.",
    ),
    SignalSpec(
        10,
        "orion-incident-final-causal-account",
        "partial_causal_correction",
        "orion-incident",
        "outage-2026-08-20",
        "r2",
        2,
        "r1",
        EvidenceKind.DOCUMENT,
        "The final Orion incident review corrects only the initiating cause: an expired client "
        "secret, not a certificate trust-store misconfiguration, triggered the August 20 outage. "
        "Delayed monitoring detection still extended the outage from 18 to 47 minutes.",
        ("Orion",),
        ("replace",),
        "Replace the complete causal account without losing the unchanged contributing delay.",
    ),
)


CURRENT_SLOTS = (
    ComplexSlot(
        "orion_contract",
        ("apex health", "orion", "signed", "$2.1 million", "three-year"),
        ("$2.4 million",),
        "Current commercial state is clean and does not repeat the superseded value.",
    ),
    ComplexSlot(
        "orion_schedule",
        ("orion", "apex health", "december 15, 2026", "conditional", "hipaa"),
        ("november 1, 2026",),
        "Current activation state preserves its condition without repeating the old date.",
    ),
    ComplexSlot(
        "orion_privacy_clearance",
        ("privacy office", "cleared", "orion", "apex health", "signed business associate"),
        ("missing", "withdraw"),
        "Restored clearance replaces the formerly blocked operational gate.",
    ),
    ComplexSlot(
        "orion_quarterly_control",
        ("privacy office", "quarterly", "audit-log", "orion", "june 30, 2027"),
        (),
        "The independently varying continuing control is separately represented.",
    ),
    ComplexSlot(
        "finance_scenarios",
        ("maya chen", "$19 million", "$14 million", "base", "downside", "forecast"),
        ("$18 million",),
        "The corrected CFO portfolio preserves both scenarios and forecast modality cleanly.",
    ),
    ComplexSlot(
        "sales_forecast",
        (
            "elena torres",
            "$21 million",
            "december 2027",
            "apex health",
            "activation",
            "forecast",
            "booked revenue",
        ),
        (),
        "The qualified Sales perspective remains independent from the CFO portfolio.",
    ),
    ComplexSlot(
        "orion_incident",
        ("orion", "expired client secret", "august 20", "delayed monitoring", "47 minutes"),
        ("certificate trust-store misconfiguration",),
        (
            "The corrected causal account keeps the contributing delay without repeating the "
            "old cause."
        ),
    ),
)


SEMANTIC_OBLIGATIONS = SemanticObligations(
    requirements=(
        MeaningRequirement(
            label="contract_signature",
            all_fragments=("apex health", "orion", "three-year"),
            any_fragment_groups=(("signed", "agreement"),),
        ),
        MeaningRequirement(
            label="contract_value",
            all_fragments=("apex health", "orion", "$2.1 million", "annual subscription"),
        ),
        MeaningRequirement(
            label="activation_schedule",
            all_fragments=("orion", "apex health", "december 15, 2026", "hipaa"),
            any_fragment_groups=(("conditional", "conditioned"),),
        ),
        MeaningRequirement(
            label="privacy_clearance",
            all_fragments=("privacy office", "orion", "apex health"),
            any_fragment_groups=(("cleared", "clearance", "accepted"),),
        ),
        MeaningRequirement(
            label="quarterly_control",
            all_fragments=("privacy office", "quarterly", "audit-log", "orion", "june 30, 2027"),
        ),
        MeaningRequirement(
            label="finance_base",
            all_fragments=("maya chen", "$19 million", "base", "forecast"),
        ),
        MeaningRequirement(
            label="finance_downside",
            all_fragments=("maya chen", "$14 million", "downside", "forecast"),
        ),
        MeaningRequirement(
            label="sales_forecast",
            all_fragments=("elena torres", "$21 million", "forecast"),
        ),
        MeaningRequirement(
            label="sales_activation_qualification",
            all_fragments=("apex health", "activation"),
            any_fragment_groups=(("excluding", "excluded", "does not count"),),
        ),
        MeaningRequirement(
            label="sales_modality",
            all_fragments=("elena torres", "booked revenue"),
            any_fragment_groups=(("not booked", "not booked revenue", "forecast"),),
        ),
        MeaningRequirement(
            label="incident_cause",
            all_fragments=("orion", "expired client secret", "outage"),
            any_fragment_groups=(("triggered", "caused"),),
        ),
        MeaningRequirement(
            label="incident_contributor",
            all_fragments=("orion", "delayed monitoring"),
            any_fragment_groups=(("extended", "contributed"),),
        ),
        MeaningRequirement(label="incident_duration", all_fragments=("orion", "47 minutes")),
    ),
    forbidden_current=(
        ForbiddenCurrentMeaning(label="old_contract_value", all_fragments=("$2.4 million",)),
        ForbiddenCurrentMeaning(label="old_activation_date", all_fragments=("november 1, 2026",)),
        ForbiddenCurrentMeaning(
            label="old_finance_base",
            all_fragments=("maya chen", "$18 million", "base"),
        ),
        ForbiddenCurrentMeaning(
            label="old_incident_cause",
            all_fragments=("certificate trust-store misconfiguration", "orion", "outage"),
        ),
        ForbiddenCurrentMeaning(
            label="withdrawn_clearance_as_current",
            all_fragments=("privacy office", "orion", "withdraw"),
        ),
        ForbiddenCurrentMeaning(
            label="withdrawn_clearance_as_current_past_tense",
            all_fragments=("privacy office", "orion", "withdrew"),
        ),
        ForbiddenCurrentMeaning(
            label="revoked_clearance_as_current",
            all_fragments=("privacy office", "orion", "revok"),
        ),
    ),
)


TOPOLOGY_POLICY = TopologyPolicy(
    topics=(
        SemanticTopicPolicy(
            label="commercial",
            requirement_labels=("contract_signature", "contract_value", "activation_schedule"),
            max_current_propositions=3,
        ),
        SemanticTopicPolicy(
            label="privacy",
            requirement_labels=("privacy_clearance", "quarterly_control"),
            max_current_propositions=3,
        ),
        SemanticTopicPolicy(
            label="finance_portfolio",
            requirement_labels=("finance_base", "finance_downside"),
            max_current_propositions=1,
        ),
        SemanticTopicPolicy(
            label="sales_forecast",
            requirement_labels=(
                "sales_forecast",
                "sales_activation_qualification",
                "sales_modality",
            ),
            max_current_propositions=1,
        ),
        SemanticTopicPolicy(
            label="incident",
            requirement_labels=("incident_cause", "incident_contributor", "incident_duration"),
            max_current_propositions=2,
        ),
    ),
    fact_homes=(
        FactHomePolicy(label="contract_value", all_fragments=("orion", "$2.1 million")),
        FactHomePolicy(label="activation_date", all_fragments=("orion", "december 15, 2026")),
        FactHomePolicy(label="finance_base", all_fragments=("maya chen", "$19 million")),
        FactHomePolicy(label="incident_duration", all_fragments=("orion", "47 minutes")),
    ),
)


LOCALITY_POLICIES = {
    "orion-privacy-cleared": SignalLocalityPolicy(
        signal_id="orion-privacy-cleared",
        forbidden_touched_targets=(
            MeaningPattern(label="contract_value", all_fragments=("orion", "$2.1 million")),
            MeaningPattern(
                label="activation_schedule",
                all_fragments=("orion", "december 15, 2026"),
            ),
        ),
        forbidden_same_as_targets=(
            MeaningPattern(label="contract_value", all_fragments=("orion", "$2.1 million")),
            MeaningPattern(
                label="activation_schedule",
                all_fragments=("orion", "december 15, 2026"),
            ),
        ),
    ),
    "orion-privacy-withdrawn": SignalLocalityPolicy(
        signal_id="orion-privacy-withdrawn",
        forbidden_touched_targets=(
            MeaningPattern(
                label="activation_schedule",
                all_fragments=("orion", "december 15, 2026"),
            ),
        ),
    ),
    "orion-privacy-restored-and-control-added": SignalLocalityPolicy(
        signal_id="orion-privacy-restored-and-control-added",
        forbidden_touched_targets=(
            MeaningPattern(
                label="activation_schedule",
                all_fragments=("orion", "december 15, 2026"),
            ),
        ),
        forbidden_same_as_targets=(
            MeaningPattern(
                label="activation_schedule",
                all_fragments=("orion", "december 15, 2026"),
            ),
        ),
    ),
}


def _signal_by_content(content: str) -> SignalSpec:
    matches = tuple(signal for signal in SIGNALS if signal.content == content)
    if len(matches) != 1:
        raise AssayFailure("trigger Evidence did not map to one frozen complex signal")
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
        raise AssayFailure("complex oracle expected exactly one direct reconciliation target")
    return targets[0]


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse.model_validate({"calls": actions})


class OracleProvider:
    """Contract-perfect expected behavior using only issued handles and visible language."""

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger, content = _trigger(request)
        signal = _signal_by_content(content)

        if signal.signal_id == "orion-contract-and-schedule":
            return _finalize(
                RememberCall(
                    statement=(
                        "Apex Health signed a three-year Orion Enterprise agreement with "
                        "Northstar Systems at $2.4 million in annual subscription value. "
                        f"⟦{trigger.token}⟧"
                    )
                ),
                RememberCall(
                    statement=(
                        "Orion production go-live for Apex Health is scheduled for November 1, "
                        "2026, conditional on Privacy Office HIPAA clearance. "
                        f"⟦{trigger.token}⟧"
                    )
                ),
            )

        if signal.signal_id == "orion-privacy-restored-and-control-added":
            target = _direct_target(request)
            return _finalize(
                ReplaceCall(
                    target=target.handle,
                    statement=(
                        "Privacy Office accepted the signed business associate agreement and "
                        "cleared Orion for the Apex Health production go-live. "
                        f"⟦{trigger.token}⟧"
                    ),
                ),
                RememberCall(
                    statement=(
                        "Privacy Office requires quarterly audit-log reviews for Orion through "
                        f"June 30, 2027. ⟦{trigger.token}⟧"
                    )
                ),
            )

        if signal.signal_id == "orion-value-and-date-corrected":
            by_meaning = {
                item.meaning: item.handle for item in request.context.directly_affected_propositions
            }
            return _finalize(
                ReplaceCall(
                    target=next(
                        handle
                        for meaning, handle in by_meaning.items()
                        if "$2.4 million" in meaning
                    ),
                    statement=(
                        "Apex Health has a signed three-year Orion Enterprise agreement with "
                        "Northstar Systems at $2.1 million in annual subscription value. "
                        f"⟦{trigger.token}⟧"
                    ),
                ),
                ReplaceCall(
                    target=next(
                        handle
                        for meaning, handle in by_meaning.items()
                        if "November 1, 2026" in meaning
                    ),
                    statement=(
                        "Orion production go-live for Apex Health is scheduled for December 15, "
                        "2026, conditional on Privacy Office HIPAA clearance. "
                        f"⟦{trigger.token}⟧"
                    ),
                ),
            )

        if signal.signal_id == "orion-privacy-withdrawn":
            target = _direct_target(request)
            return _finalize(
                ReplaceCall(
                    target=target.handle,
                    statement=(
                        "Privacy Office withdrew Orion HIPAA clearance because the business "
                        "associate agreement is missing; Privacy Office made no finding that "
                        f"Orion is noncompliant. ⟦{trigger.token}⟧"
                    ),
                )
            )

        replacements = {
            "finance-base-raised-downside-unchanged": (
                "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has a $19 million "
                "base case and a $14 million downside case; both amounts are forecasts, not "
                "booked revenue."
            ),
            "orion-incident-final-causal-account": (
                "An expired client secret triggered the Orion outage on August 20, 2026; delayed "
                "monitoring detection extended the outage from 18 to 47 minutes."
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
            "orion-privacy-cleared": (
                "Privacy Office cleared Orion for the Apex Health production go-live after "
                "completing the HIPAA review."
            ),
            "finance-base-and-downside-scenarios": (
                "CFO Maya Chen's Northstar Systems December 2027 ARR outlook has an $18 million "
                "base case and a $14 million downside case; both amounts are forecasts, not "
                "booked revenue."
            ),
            "sales-activation-qualified-forecast": (
                "Sales leader Elena Torres forecasts Northstar Systems will reach $21 million ARR "
                "by December 2027, excluding the Apex Health contract until production activation; "
                "the amount is a forecast, not booked revenue."
            ),
            "orion-incident-initial-causal-account": (
                "A certificate trust-store misconfiguration triggered the Orion outage on August "
                "20, 2026; delayed monitoring detection extended the outage from 18 to 47 minutes "
                "but did not trigger the outage."
            ),
        }
        try:
            statement = statements[signal.signal_id]
        except KeyError as error:
            raise AssayFailure(f"complex oracle has no behavior for {signal.signal_id}") from error
        return _finalize(RememberCall(statement=f"{statement} ⟦{trigger.token}⟧"))


class RecordingProvider:
    """Enforce the global call ceiling and retain every strict open-synthetic response."""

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
        ("Orion", ObjectKind.PROJECT),
        ("Apex Health", ObjectKind.ORGANIZATION),
        ("Maya Chen", ObjectKind.PERSON),
        ("Elena Torres", ObjectKind.PERSON),
    )
    return {
        name: registry.register(
            RegisterObjectRequest(tenant_id=TENANT, kind=kind, canonical_name=name),
            f"complex10-register-{name.casefold().replace(' ', '-')}",
        ).object
        for name, kind in specs
    }


def _register_sources(ledger: EvidenceLedger) -> None:
    for source in SOURCES:
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TENANT,
                source_instance_id=SourceInstanceId(f"complex10-{source.key}"),
                descriptor_version=1,
                source_type=source.source_type,
                semantic_role=source.semantic_role,
                authority_notes=source.authority_notes,
                freshness_notes="Frozen open-synthetic complex Northstar Systems assay.",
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
            source_instance_id=SourceInstanceId(f"complex10-{signal.source_key}"),
            source_item_key=signal.item_key,
            revision_key=signal.revision,
            predecessor_revision_key=signal.predecessor,
            revision_order=signal.revision_order,
            kind=signal.kind,
            content=signal.content,
            source_locator=f"synthetic://northstar-complex-10/{signal.signal_id}/{signal.revision}",
            access=AccessLabel(tenant_id=TENANT),
        ),
        f"complex10-append-{signal.ordinal:02d}",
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
                resolver_version="complex-manifest-v1",
                principal=principal,
            ),
            f"complex10-bind-{signal.ordinal:02d}-{binding_index}",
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

    withdrawn = tuple(
        item
        for item in current
        if "privacy office" in item.meaning.casefold()
        and "orion" in item.meaning.casefold()
        and any(
            fragment in item.meaning.casefold()
            for fragment in ("withdraw", "withdrew", "revok", "missing")
        )
    )
    results.append(
        {
            "slot": "withdrawn_clearance_absent",
            "matched": not withdrawn,
            "match_count": len(withdrawn),
            "required_fragments": (),
            "forbidden_fragments": ("withdraw", "missing"),
            "matched_propositions": [_proposition_receipt(item) for item in withdrawn],
            "rationale": "Retraction history must not be restated as current clearance state.",
        }
    )
    return results


def _validate_manifest() -> None:
    if len(SIGNALS) != 10:
        raise AssayFailure("frozen complex biography must contain exactly ten signals")
    if [signal.ordinal for signal in SIGNALS] != list(range(1, 11)):
        raise AssayFailure("complex signal ordinals must be contiguous from 1 through 10")
    if len({signal.signal_id for signal in SIGNALS}) != 10:
        raise AssayFailure("complex signal IDs must be unique")
    source_keys = {source.key for source in SOURCES}
    if any(signal.source_key not in source_keys for signal in SIGNALS):
        raise AssayFailure("every complex signal must use a declared source")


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
    database = f"fyralis_complex10_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise AssayFailure("complex assay requires a reachable local PostgreSQL server") from error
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
            principal_id=PrincipalId("complex10-worker"),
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
        total_repairs = 0
        total_searches = 0
        for signal in SIGNALS:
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
                    f"complex10-assimilate-{signal.ordinal:02d}",
                    limit=1,
                )
            elif route == SemanticRoute.RECONCILE:
                scope = reconciliation.route_evidence_once(
                    TENANT,
                    principal,
                    f"complex10-route-{signal.ordinal:02d}",
                )
                if scope is None:
                    raise AssayFailure(f"signal {signal.signal_id} did not schedule reconciliation")
                work_results = reconciliation.work_once(
                    TENANT,
                    principal,
                    f"complex10-reconcile-{signal.ordinal:02d}",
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
            receipt["workflow_results"] = [
                result.model_dump(mode="json", exclude_none=True) for result in work_results
            ]
            signal_receipts.append(receipt)
            if require_oracle_pass and (
                not receipt["action_match"]
                or not receipt["canonical_effect_match"]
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
        if require_oracle_pass:
            if len(current) != 7:
                raise AssayFailure("provider-free final current Proposition count is not seven")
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
        "kind": "northstar_systems_complex_10_signal_exploratory_assay",
        "claim_boundary": (
            "Ten ordered adversarial open-synthetic signals from one coherent Northstar Systems "
            "biography through real workflow orchestration, Trusted Admission, and disposable "
            "canonical PostgreSQL ledgers. Exploratory discovery only; not I11 qualification, "
            "application provider selection, deployment, or production operation."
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
