#!/usr/bin/env python3
import argparse
import importlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from fyralis.answering import (
    GroundedAnswer,
    QuestionRequest,
    ReleasedAnswerSegment,
    ReleasedCitation,
)
from fyralis.code_index import (
    CocoIndexChunkingPolicyV1,
    CodeBlobAnalysisV1,
    CodeChunkV1,
    CodeEdgeV1,
    CodeFileV1,
    CodeGraphCoverageV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexGenerationV1,
    CodeNodeReferenceV1,
    CodeSymbolV1,
    ExtractedCodeChunkV1,
)
from fyralis.connectors import (
    DocumentCheckpoint,
    DocumentEntitlementUpdate,
    DocumentPollPage,
    DocumentSyncResult,
    GitHubActorReferenceV1,
    GitHubInstallationAuthorityV1,
    GitHubPrimaryRepositoryClaimV1,
    GitHubSecretReferenceV1,
    GitHubWorkRecordV1,
    SyntheticRawEvent,
)
from fyralis.evaluation import (
    BiographySignal,
    BlindedAdjudication,
    CaseEvaluation,
    CompanyBiography,
    EvaluationObservation,
    FairnessBudget,
    LiveQualificationLimits,
    QualificationConfiguration,
    QualificationCorpus,
    QualificationCorpusManifest,
    QualificationReceipt,
    QualificationThresholds,
    SemanticEffectScore,
    SemanticMatcherCalibration,
    SemanticSlot,
    SlotScore,
    UsageAccounting,
)
from fyralis.evaluation.baselines import BaselineAnswer, BaselineCase, BaselineItem
from fyralis.evidence import (
    AppendResult,
    DocumentBlock,
    DocumentCitationMetadata,
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentIngestReceipt,
    DocumentManifest,
    DocumentOccurrence,
    DocumentRouteEvent,
    Evidence,
    EvidenceCandidate,
    EvidenceRouteEvent,
    NormalizedDocumentRevision,
    SourceDescriptor,
    SourceHead,
)
from fyralis.foundation import AccessLabel, PrincipalContext, RunHandle
from fyralis.ingestion import (
    AccessAssertionV1,
    AccessTransitionPayloadV1,
    AuthorityAssertionV1,
    EvidenceSnapshotPayloadV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedObservationV1,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    ProducerVersionsV1,
    ProjectLifecycleTransitionPayloadV1,
    RawLineageV1,
    RawObjectLineageV1,
    SlackMessageObservationPayloadV1,
    SourceContainerClaimV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrialSourceAuthorityAssertionV1,
)
from fyralis.memory import (
    MemoryCommit,
    MemoryEditBatch,
    MemoryOutboxEvent,
    MemoryRunContext,
    Proposition,
    PropositionEvidence,
    PropositionHistory,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    BindingMutationResult,
    EvidenceObjectBinding,
    GroundingResult,
    Object,
    ObjectMutationResult,
    ObjectOutboxEvent,
    RegisterObjectRequest,
    Resolution,
    SourceReferenceInput,
)
from fyralis.retrieval import (
    BootstrapRequest,
    BudgetReport,
    CandidateBackendResult,
    CandidateBackendSnapshot,
    CanonicalExposure,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ExposedEvidence,
    ExposedObject,
    ExposedProposition,
    PropositionCandidateHit,
    ReconciliationCoverage,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalSnapshot,
    SearchRequest,
    SearchResultBundle,
    WhyRetrieved,
)
from fyralis.semantic_loop import (
    Abstain,
    AdmissionContext,
    AnswerOutcome,
    BoundMemoryRequest,
    IssuedEvidence,
    IssuedObject,
    IssuedProposition,
    NoChange,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SearchCall,
    SemanticExecutionConfig,
    SemanticFinalization,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TriggerAccounting,
)
from fyralis.workflows import (
    AssimilationAttempt,
    AssimilationBatch,
    AssimilationBatchMember,
    AssimilationBatchTelemetry,
    AssimilationBatchWorkResult,
    AssimilationJob,
    AssimilationTelemetry,
    AssimilationWorkResult,
    BatchClaim,
    ReconciliationScope,
)

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "architecture" / "public_api_snapshot.json"
EXPLICIT_PUBLIC_MODELS: tuple[type[BaseModel], ...] = (
    QuestionRequest,
    ReleasedCitation,
    ReleasedAnswerSegment,
    GroundedAnswer,
    AccessLabel,
    PrincipalContext,
    RunHandle,
    AuthorityAssertionV1,
    RawLineageV1,
    ProducerVersionsV1,
    AccessAssertionV1,
    SourceGroundedPrimaryObjectClaimV1,
    EvidenceSnapshotPayloadV1,
    AccessTransitionPayloadV1,
    ItemLifecycleTransitionPayloadV1,
    ProjectLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    TrialSourceAuthorityAssertionV1,
    RawObjectLineageV1,
    SourceContainerClaimV1,
    SlackMessageObservationPayloadV1,
    NotionBlockObservationV1,
    NotionDocumentObservationPayloadV1,
    NormalizedObservationV1,
    EvidenceCandidate,
    Evidence,
    AppendResult,
    EvidenceRouteEvent,
    SourceDescriptor,
    SourceHead,
    SyntheticRawEvent,
    GitHubActorReferenceV1,
    GitHubInstallationAuthorityV1,
    GitHubPrimaryRepositoryClaimV1,
    GitHubSecretReferenceV1,
    GitHubWorkRecordV1,
    CocoIndexChunkingPolicyV1,
    CodeBlobAnalysisV1,
    ExtractedCodeChunkV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexGenerationV1,
    CodeNodeReferenceV1,
    CodeFileV1,
    CodeChunkV1,
    CodeSymbolV1,
    CodeEdgeV1,
    CodeGraphCoverageV1,
    DocumentBlock,
    DocumentEntitlement,
    DocumentOccurrence,
    NormalizedDocumentRevision,
    DocumentManifest,
    DocumentCitationMetadata,
    DocumentRouteEvent,
    DocumentIngestReceipt,
    DocumentEntitlementReceipt,
    DocumentEntitlementUpdate,
    DocumentPollPage,
    DocumentCheckpoint,
    DocumentSyncResult,
    Object,
    Resolution,
    GroundingResult,
    SourceReferenceInput,
    RegisterObjectRequest,
    AddAliasRequest,
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    EvidenceObjectBinding,
    ObjectMutationResult,
    BindingMutationResult,
    ObjectOutboxEvent,
    Proposition,
    PropositionEvidence,
    PropositionHistory,
    MemoryCommit,
    MemoryOutboxEvent,
    MemoryRunContext,
    Remember,
    Support,
    Replace,
    Retire,
    MemoryEditBatch,
    RetrievalBudget,
    RetrievalSnapshot,
    CoverageLimitations,
    BudgetReport,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextProposition,
    ContextTrigger,
    ReconciliationCoverage,
    ReconciliationCoverageInput,
    WhyRetrieved,
    BootstrapRequest,
    ContextBundle,
    SearchRequest,
    CandidateBackendResult,
    CandidateBackendSnapshot,
    PropositionCandidateHit,
    SearchResultBundle,
    ExposedEvidence,
    ExposedObject,
    ExposedProposition,
    CanonicalExposure,
    SearchCall,
    RememberCall,
    ReplaceCall,
    SameAsCall,
    RetireCall,
    IssuedEvidence,
    IssuedObject,
    IssuedProposition,
    AdmissionContext,
    BoundMemoryRequest,
    NoChange,
    Abstain,
    AnswerOutcome,
    SemanticFinalization,
    SemanticTurnRequest,
    SemanticTurnResponse,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticRunOutcome,
    TriggerAccounting,
    AssimilationAttempt,
    AssimilationBatchMember,
    AssimilationBatchTelemetry,
    AssimilationBatch,
    AssimilationBatchWorkResult,
    AssimilationJob,
    AssimilationWorkResult,
    AssimilationTelemetry,
    BatchClaim,
    ReconciliationScope,
    BaselineItem,
    BaselineCase,
    BaselineAnswer,
    SemanticSlot,
    BiographySignal,
    CompanyBiography,
    QualificationCorpusManifest,
    QualificationCorpus,
    FairnessBudget,
    LiveQualificationLimits,
    QualificationConfiguration,
    SemanticMatcherCalibration,
    UsageAccounting,
    EvaluationObservation,
    SlotScore,
    SemanticEffectScore,
    BlindedAdjudication,
    CaseEvaluation,
    QualificationThresholds,
    QualificationReceipt,
)

PUBLIC_PACKAGES = (
    "answering",
    "code_index",
    "connectors",
    "evaluation",
    "evidence",
    "foundation",
    "ingestion",
    "memory",
    "objects",
    "retrieval",
    "semantic_loop",
    "workflows",
)


def exported_contract_models() -> tuple[type[BaseModel], ...]:
    """Discover every Pydantic contract exported by a public component package."""

    models: dict[str, type[BaseModel]] = {}
    for package_name in PUBLIC_PACKAGES:
        package = importlib.import_module(f"fyralis.{package_name}")
        for export_name in package.__all__:
            value = getattr(package, export_name)
            if isinstance(value, type) and issubclass(value, BaseModel):
                models[f"{value.__module__}.{value.__name__}"] = value
    return tuple(models[name] for name in sorted(models))


PUBLIC_MODELS: tuple[type[BaseModel], ...] = tuple(
    {
        f"{model.__module__}.{model.__name__}": model
        for model in (*EXPLICIT_PUBLIC_MODELS, *exported_contract_models())
    }.values()
)


def surface(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema(mode="validation")
    result = {
        "additionalProperties": schema.get("additionalProperties"),
        "properties": schema.get("properties", {}),
        "required": schema.get("required", []),
    }
    for keyword in ("oneOf", "anyOf", "discriminator"):
        if keyword in schema:
            result[keyword] = schema[keyword]
    if "$defs" in schema:
        result["$defs"] = schema["$defs"]
    return result


def current_snapshot() -> dict[str, Any]:
    return {f"{model.__module__}.{model.__name__}": surface(model) for model in PUBLIC_MODELS}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    current = current_snapshot()
    rendered = json.dumps(current, indent=2, sort_keys=True) + "\n"
    if args.write:
        SNAPSHOT.write_text(rendered)
        print(f"contracts: wrote {SNAPSHOT}")
        return 0
    if not SNAPSHOT.exists() or SNAPSHOT.read_text() != rendered:
        print("contracts: FAILED (public API drift; review then run with --write)")
        return 1
    print("contracts: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
