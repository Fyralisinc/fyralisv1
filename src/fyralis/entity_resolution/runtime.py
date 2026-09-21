from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from typing import Any, Protocol

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from fyralis.entity_resolution.ambiguity import AmbiguityResolutionService
from fyralis.entity_resolution.ambiguity_effects import AmbiguityEffectRouter
from fyralis.entity_resolution.api import AmbiguityStore
from fyralis.entity_resolution.candidates import CandidateGenerationService
from fyralis.entity_resolution.contextual import ContextualShadowService
from fyralis.entity_resolution.errors import (
    EntityResolutionRuntimeConflict,
    EvidenceNotAccessible,
    ProvisionalFormationRejected,
)
from fyralis.entity_resolution.exact_binding import ExactBindingService
from fyralis.entity_resolution.extraction import (
    TENANT_IDENTITY_SOURCE_INSTANCE,
    TENANT_SCOPED_IDENTITY_NAMESPACES,
    MentionExtractionService,
)
from fyralis.entity_resolution.payload import ambiguity_case_id_for
from fyralis.entity_resolution.profiles import SourceIdentityProfileCatalog
from fyralis.entity_resolution.promotion import ProvisionalPromotionService
from fyralis.entity_resolution.promotion_assessment import PromotionAssessmentRecord
from fyralis.entity_resolution.promotion_math import PromotionDecision
from fyralis.entity_resolution.provisional import ProvisionalIdentityService
from fyralis.entity_resolution.qualified_contextual import QualifiedContextualLinkService
from fyralis.entity_resolution.types import (
    AmbiguityCandidateReference,
    AmbiguityReason,
    BindMentionObservationRequest,
    CandidateSet,
    CommitContextualLinkRequest,
    ContextualShadowReceipt,
    EntityResolutionObservationOutcome,
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    EntityResolutionRuntimeDisposition,
    EntityResolutionRuntimeJobId,
    EntityResolutionRuntimeReceipt,
    EntityResolutionRuntimeResult,
    EntityResolutionRuntimeTelemetry,
    EvaluateProvisionalPromotionRequest,
    ExtractEvidenceRequest,
    ExtractionReceipt,
    FormProvisionalIdentityRequest,
    GenerateCandidatesRequest,
    LLMEntityCandidate,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionRequest,
    MentionObservation,
    MentionObservationId,
    ObserveProvisionalIdentityRequest,
    ProcessEvidenceResolutionRequest,
    PromoteProvisionalIdentityRequest,
    PromotionAssessmentMode,
    PromotionAuthorizationBasis,
    ProvisionalCandidate,
    ProvisionalCandidateBasis,
    ProvisionalIdentity,
    ProvisionalResolutionEffect,
    RecordAmbiguityCaseRequest,
    ResolutionState,
    ScoreCandidateSetRequest,
    SearchProvisionalIdentitiesRequest,
    ShadowResolutionDecision,
    ShadowResolutionDisposition,
)
from fyralis.evidence import EvidenceReader, SourceCatalog
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, SystemClock, TenantId
from fyralis.objects import (
    BindingMutationResult,
    EvidenceObjectBinder,
    EvidenceObjectBinding,
    ResolutionKind,
)

ConnectionFactory = Callable[[], Connection[Any]]
_OUTCOMES = TypeAdapter(tuple[EntityResolutionObservationOutcome, ...])


class EntityResolutionRuntimeFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class PromotionAssessor(Protocol):
    def assess(
        self,
        provisional: ProvisionalIdentity,
        candidate_set: CandidateSet,
        principal: PrincipalContext,
    ) -> PromotionAssessmentRecord | None: ...


def entity_resolution_runtime_configuration_digest(
    config: EntityResolutionRuntimeConfig,
) -> str:
    return _digest(config.model_dump(mode="json"))


def entity_resolution_runtime_job_id_for(
    tenant_id: TenantId,
    evidence_id: EvidenceId,
    activation_id: str,
    activation_version: str,
) -> EntityResolutionRuntimeJobId:
    digest = _digest(
        {
            "activation_id": activation_id,
            "activation_version": activation_version,
            "evidence_id": str(evidence_id),
            "tenant_id": str(tenant_id),
        }
    )
    return EntityResolutionRuntimeJobId(f"erj_{digest[:32]}")


class PostgresEntityResolutionRuntimeStore:
    """Durable terminal receipts around replayable ER component commands."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        *,
        clock: Clock | None = None,
        fault_injector: EntityResolutionRuntimeFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    def begin(
        self,
        request: ProcessEvidenceResolutionRequest,
        config: EntityResolutionRuntimeConfig,
        profile_id: str,
        profile_version: int,
        request_digest: str,
    ) -> EntityResolutionRuntimeReceipt | None:
        job_id = entity_resolution_runtime_job_id_for(
            request.tenant_id,
            request.evidence_id,
            config.activation_id,
            config.activation_version,
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-runtime:{request.tenant_id}:{job_id}")
            row = _runtime_row(cursor, request.tenant_id, job_id)
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise EntityResolutionRuntimeConflict(
                        "ER runtime replay changed configuration, profile or Principal"
                    )
                return None if row["status"] == "running" else _row_to_receipt(row)
            cursor.execute(
                """
                INSERT INTO entity_resolution.runtime_jobs (
                    tenant_id, runtime_job_id, evidence_id, activation_id,
                    activation_version, activation, configuration_digest, request_digest,
                    source_profile_id, source_profile_version, principal_id,
                    principal_compartments, access_policy_version, status, started_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'running', %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(job_id),
                    str(request.evidence_id),
                    config.activation_id,
                    config.activation_version,
                    config.activation.value,
                    entity_resolution_runtime_configuration_digest(config),
                    request_digest,
                    profile_id,
                    profile_version,
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    now,
                ),
            )
            self._hit("after_runtime_job_start")
        return None

    def complete(
        self,
        request: ProcessEvidenceResolutionRequest,
        config: EntityResolutionRuntimeConfig,
        extraction: ExtractionReceipt,
        outcomes: tuple[EntityResolutionObservationOutcome, ...],
        request_digest: str,
    ) -> EntityResolutionRuntimeReceipt:
        job_id = entity_resolution_runtime_job_id_for(
            request.tenant_id,
            request.evidence_id,
            config.activation_id,
            config.activation_version,
        )
        counts = Counter(item.disposition for item in outcomes)
        completed_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-runtime:{request.tenant_id}:{job_id}")
            row = _runtime_row(cursor, request.tenant_id, job_id)
            if row is None or row["request_digest"] != request_digest:
                raise EntityResolutionRuntimeConflict("ER runtime job changed before completion")
            if row["status"] == "complete":
                receipt = _row_to_receipt(row)
                if (
                    receipt.outcomes != outcomes
                    or receipt.extraction_id != extraction.extraction_id
                ):
                    raise EntityResolutionRuntimeConflict(
                        "ER runtime replay produced a different terminal receipt"
                    )
                return receipt
            cursor.execute(
                """
                UPDATE entity_resolution.runtime_jobs
                SET status = 'complete', extraction_id = %s, outcomes_json = %s,
                    observation_count = %s, exact_link_count = %s,
                    contextual_link_count = %s, review_count = %s,
                    unresolved_count = %s, rejected_count = %s,
                    provisional_count = %s, promotion_count = %s,
                    llm_resolution_count = %s, completed_at = %s
                WHERE tenant_id = %s AND runtime_job_id = %s AND status = 'running'
                """,
                (
                    str(extraction.extraction_id),
                    Jsonb(tuple(item.model_dump(mode="json") for item in outcomes)),
                    len(outcomes),
                    counts[EntityResolutionRuntimeDisposition.EXACT_LINKED],
                    counts[EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED],
                    counts[EntityResolutionRuntimeDisposition.REVIEW_PENDING],
                    counts[EntityResolutionRuntimeDisposition.UNRESOLVED],
                    counts[EntityResolutionRuntimeDisposition.REJECTED],
                    counts[EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN],
                    counts[EntityResolutionRuntimeDisposition.PROMOTED],
                    counts[EntityResolutionRuntimeDisposition.LLM_RESOLVED],
                    completed_at,
                    str(request.tenant_id),
                    str(job_id),
                ),
            )
            if cursor.rowcount != 1:
                raise EntityResolutionRuntimeConflict("ER runtime completion lost its running job")
            self._hit("after_runtime_job_complete")
            row = _runtime_row(cursor, request.tenant_id, job_id)
            if row is None:
                raise RuntimeError("ER runtime receipt disappeared after completion")
            return _row_to_receipt(row)

    def pin_binding_predecessor(
        self,
        tenant_id: TenantId,
        runtime_job_id: EntityResolutionRuntimeJobId,
        observation_id: MentionObservationId,
        current_binding_id: str | None,
    ) -> str | None:
        """Persist the first observed predecessor so partial replay keeps one Object command."""

        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-runtime-predecessor:{tenant_id}:{runtime_job_id}:{observation_id}",
            )
            cursor.execute(
                """
                SELECT expected_binding_id
                FROM entity_resolution.runtime_binding_predecessors
                WHERE tenant_id = %s AND runtime_job_id = %s AND observation_id = %s
                """,
                (str(tenant_id), str(runtime_job_id), str(observation_id)),
            )
            row = cursor.fetchone()
            if row is not None:
                expected_binding_id = row["expected_binding_id"]
                return (
                    str(expected_binding_id)
                    if expected_binding_id is not None
                    else None
                )
            cursor.execute(
                """
                INSERT INTO entity_resolution.runtime_binding_predecessors (
                    tenant_id, runtime_job_id, observation_id, expected_binding_id, recorded_at
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    str(tenant_id),
                    str(runtime_job_id),
                    str(observation_id),
                    current_binding_id,
                    now,
                ),
            )
            return current_binding_id

    def get_receipt(
        self,
        tenant_id: TenantId,
        runtime_job_id: EntityResolutionRuntimeJobId,
        principal: PrincipalContext,
    ) -> EntityResolutionRuntimeReceipt | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _runtime_row(cursor, tenant_id, runtime_job_id)
            if row is None or row["status"] != "complete":
                return None
            if self._evidence_reader.get(
                tenant_id, EvidenceId(row["evidence_id"]), principal
            ) is None:
                return None
            return _row_to_receipt(row)

    def telemetry(self, tenant_id: TenantId) -> EntityResolutionRuntimeTelemetry:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT count(*) AS total_jobs,
                    count(*) FILTER (WHERE status = 'running') AS running_jobs,
                    count(*) FILTER (WHERE status = 'complete') AS completed_jobs,
                    coalesce(sum(observation_count), 0) AS total_observations,
                    coalesce(sum(exact_link_count), 0) AS exact_links,
                    coalesce(sum(contextual_link_count), 0) AS contextual_links,
                    coalesce(sum(llm_resolution_count), 0) AS llm_resolutions,
                    coalesce(sum(review_count), 0) AS pending_reviews,
                    coalesce(sum(unresolved_count), 0) AS unresolved,
                    coalesce(sum(rejected_count), 0) AS rejected,
                    coalesce(sum(provisional_count), 0) AS open_provisionals,
                    coalesce(sum(promotion_count), 0) AS promotions
                FROM entity_resolution.runtime_jobs
                WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("failed to read ER runtime telemetry")
            return EntityResolutionRuntimeTelemetry(
                tenant_id=tenant_id,
                total_jobs=int(row["total_jobs"]),
                running_jobs=int(row["running_jobs"]),
                completed_jobs=int(row["completed_jobs"]),
                total_observations=int(row["total_observations"]),
                exact_links=int(row["exact_links"]),
                contextual_links=int(row["contextual_links"]),
                llm_resolutions=int(row["llm_resolutions"]),
                pending_reviews=int(row["pending_reviews"]),
                unresolved=int(row["unresolved"]),
                rejected=int(row["rejected"]),
                open_provisionals=int(row["open_provisionals"]),
                promotions=int(row["promotions"]),
            )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


class EntityResolutionRuntimeService:
    """Prepare canonical Evidence for semantics through one explicitly activated ER path."""

    def __init__(
        self,
        evidence_reader: EvidenceReader,
        source_catalog: SourceCatalog,
        profiles: SourceIdentityProfileCatalog,
        extractor: MentionExtractionService,
        exact_binder: ExactBindingService,
        current_bindings: EvidenceObjectBinder,
        candidates: CandidateGenerationService,
        shadows: ContextualShadowService,
        contextual_binder: QualifiedContextualLinkService,
        ambiguity_store: AmbiguityStore,
        ambiguity_dispatcher: AmbiguityResolutionService | None,
        ambiguity_effects: AmbiguityEffectRouter,
        provisionals: ProvisionalIdentityService,
        promoter: ProvisionalPromotionService,
        store: PostgresEntityResolutionRuntimeStore,
        config: EntityResolutionRuntimeConfig,
        *,
        promotion_assessor: PromotionAssessor | None = None,
        fault_injector: EntityResolutionRuntimeFaultInjector | None = None,
    ) -> None:
        self._evidence = evidence_reader
        self._sources = source_catalog
        self._profiles = profiles
        self._extractor = extractor
        self._exact = exact_binder
        self._current_bindings = current_bindings
        self._candidates = candidates
        self._shadows = shadows
        self._contextual = contextual_binder
        self._ambiguity_store = ambiguity_store
        self._ambiguity_dispatcher = ambiguity_dispatcher
        self._ambiguity_effects = ambiguity_effects
        self._provisionals = provisionals
        self._promoter = promoter
        self._store = store
        self._config = config
        self._promotion_assessor = promotion_assessor
        self._configuration_digest = entity_resolution_runtime_configuration_digest(config)
        self._fault_injector = fault_injector

    @property
    def config(self) -> EntityResolutionRuntimeConfig:
        return self._config

    def prepare(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> None:
        self.process(
            ProcessEvidenceResolutionRequest(
                tenant_id=tenant_id,
                evidence_id=evidence_id,
                principal=principal,
            )
        )

    def recover_pending(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> None:
        self._ambiguity_effects.route_pending(tenant_id, principal)

    def process(
        self,
        request: ProcessEvidenceResolutionRequest,
    ) -> EntityResolutionRuntimeResult:
        evidence = self._evidence.get(
            request.tenant_id,
            request.evidence_id,
            request.principal,
        )
        if evidence is None:
            raise EvidenceNotAccessible("runtime Evidence is absent or not visible")
        descriptor = self._sources.descriptor(
            request.tenant_id,
            evidence.candidate.source_instance_id,
            evidence.source_descriptor_version,
        )
        profile = self._profiles.select_for_source_type(descriptor.source_type)
        request_digest = _digest(
            {
                "configuration_digest": self._configuration_digest,
                "evidence_id": str(request.evidence_id),
                "principal": request.principal.model_dump(mode="json"),
                "source_profile_id": profile.profile_id,
                "source_profile_version": profile.profile_version,
                "tenant_id": str(request.tenant_id),
            }
        )
        replay = self._store.begin(
            request,
            self._config,
            profile.profile_id,
            profile.profile_version,
            request_digest,
        )
        if replay is not None:
            return EntityResolutionRuntimeResult(receipt=replay, replayed=True)
        job_id = entity_resolution_runtime_job_id_for(
            request.tenant_id,
            request.evidence_id,
            self._config.activation_id,
            self._config.activation_version,
        )
        prefix = f"er-runtime:{job_id}"
        self.recover_pending(request.tenant_id, request.principal)
        self._hit("after_runtime_ambiguity_recovery")
        extraction = self._extractor.extract(
            ExtractEvidenceRequest(
                tenant_id=request.tenant_id,
                evidence_id=request.evidence_id,
                source_profile_id=profile.profile_id,
                source_profile_version=profile.profile_version,
                principal=request.principal,
            ),
            f"{prefix}:extract",
        )
        self._hit("after_runtime_extraction")
        outcomes = tuple(
            self._resolve_observation(request, observation, job_id, prefix)
            for observation in extraction.observations
        )
        receipt = self._store.complete(
            request,
            self._config,
            extraction,
            outcomes,
            request_digest,
        )
        return EntityResolutionRuntimeResult(receipt=receipt, replayed=False)

    def _resolve_observation(
        self,
        request: ProcessEvidenceResolutionRequest,
        observation: MentionObservation,
        job_id: EntityResolutionRuntimeJobId,
        prefix: str,
    ) -> EntityResolutionObservationOutcome:
        observation_key = str(observation.observation_id)
        current = self._current_bindings.current_binding_for_mention(
            request.tenant_id,
            observation.evidence_id,
            observation.mention,
            request.principal,
        )
        expected_predecessor = self._store.pin_binding_predecessor(
            request.tenant_id,
            job_id,
            observation.observation_id,
            None if current is None else current.binding_id,
        )
        exact = self._exact.bind(
            BindMentionObservationRequest(
                tenant_id=request.tenant_id,
                observation_id=observation_key,
                resolver_version=self._config.exact_resolver_version,
                resolver_configuration_digest=self._configuration_digest,
                expected_current_binding_id=expected_predecessor,
                principal=request.principal,
            ),
            f"{prefix}:exact:{observation_key}",
        )
        self._hit("after_runtime_exact_binding")
        if exact.binding.resolution_kind == ResolutionKind.RESOLVED:
            return _binding_outcome(
                observation,
                EntityResolutionRuntimeDisposition.EXACT_LINKED,
                exact,
            )
        candidate_set = self._candidates.generate(
            GenerateCandidatesRequest(
                tenant_id=request.tenant_id,
                observation_id=observation_key,
                principal=request.principal,
                top_k=self._config.candidate_top_k,
                object_scan_limit=self._config.object_scan_limit,
            ),
            f"{prefix}:candidates:{observation_key}",
        )
        shadow = self._shadows.score(
            ScoreCandidateSetRequest(
                tenant_id=request.tenant_id,
                candidate_set_id=candidate_set.candidate_set_id,
                principal=request.principal,
            ),
            f"{prefix}:shadow:{observation_key}",
        )
        self._hit("after_runtime_shadow")
        decision = self._selected_decision(shadow)
        if (
            self._config.activation != EntityResolutionRuntimeActivation.EXACT_ONLY
            and decision.disposition
            == ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
        ):
            contextual = self._contextual.commit(
                CommitContextualLinkRequest(
                    tenant_id=request.tenant_id,
                    shadow_receipt_id=shadow.shadow_receipt_id,
                    expected_current_binding_id=exact.binding.binding_id,
                    principal=request.principal,
                ),
                f"{prefix}:contextual:{observation_key}",
            )
            return EntityResolutionObservationOutcome(
                observation_id=observation.observation_id,
                resolution_state=ResolutionState.RESOLVED,
                disposition=EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED,
                binding_id=contextual.binding.binding_id,
                object_ids=contextual.binding.object_ids,
                candidate_set_id=candidate_set.candidate_set_id,
                shadow_receipt_id=shadow.shadow_receipt_id,
            )
        if (
            self._config.activation
            == EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED
            and (
                decision.disposition == ShadowResolutionDisposition.UNRESOLVED
                or _has_verified_tenant_identity(observation)
            )
        ):
            provisional = self._resolve_provisional(request, observation, shadow, prefix)
            if provisional is not None:
                summary = self._promoter.evaluate(
                    EvaluateProvisionalPromotionRequest(
                        tenant_id=request.tenant_id,
                        provisional_identity_id=provisional.provisional_identity_id,
                        principal=request.principal,
                    )
                )
                assessment = (
                    None
                    if self._promotion_assessor is None
                    else self._promotion_assessor.assess(
                        provisional,
                        candidate_set,
                        request.principal,
                    )
                )
                native_qualified = (
                    summary.authorization_basis
                    == PromotionAuthorizationBasis.QUALIFIED_NATIVE_IDENTIFIER
                )
                csep_qualified = (
                    self._config.promotion_assessment_mode
                    == PromotionAssessmentMode.CSEP_ACTIVE
                    and assessment is not None
                    and assessment.decision == PromotionDecision.PROMOTE_NEW_OBJECT
                )
                legacy_qualified = (
                    self._config.promotion_assessment_mode
                    != PromotionAssessmentMode.CSEP_ACTIVE
                    and summary.qualified_for_automatic_promotion
                )
                if native_qualified or csep_qualified or legacy_qualified:
                    assessment_id = None if assessment is None else assessment.assessment_id
                    assessment_digest = (
                        None if assessment is None else assessment.assessment_digest
                    )
                    promotion = self._promoter.promote(
                        PromoteProvisionalIdentityRequest(
                            tenant_id=request.tenant_id,
                            provisional_identity_id=provisional.provisional_identity_id,
                            expected_current_decision_id=provisional.current_decision_id,
                            promotion_assessment_id=(
                                None if not csep_qualified else assessment_id
                            ),
                            promotion_assessment_digest=(
                                None if not csep_qualified else assessment_digest
                            ),
                            principal=request.principal,
                        ),
                        f"{prefix}:promote:{provisional.provisional_identity_id}",
                    )
                    promoted = promotion.provisional_identity
                    if promoted.canonical_object_id is None:
                        raise RuntimeError("promoted provisional lost its canonical Object")
                    binding = _promotion_binding(promotion.effects, observation)
                    return EntityResolutionObservationOutcome(
                        observation_id=observation.observation_id,
                        resolution_state=ResolutionState.RESOLVED,
                        disposition=EntityResolutionRuntimeDisposition.PROMOTED,
                        binding_id=(
                            exact.binding.binding_id if binding is None else binding.binding_id
                        ),
                        object_ids=(promoted.canonical_object_id,),
                        candidate_set_id=candidate_set.candidate_set_id,
                        shadow_receipt_id=shadow.shadow_receipt_id,
                        provisional_identity_id=promoted.provisional_identity_id,
                    )
                return EntityResolutionObservationOutcome(
                    observation_id=observation.observation_id,
                    resolution_state=ResolutionState.AMBIGUOUS,
                    disposition=EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN,
                    binding_id=exact.binding.binding_id,
                    candidate_set_id=candidate_set.candidate_set_id,
                    shadow_receipt_id=shadow.shadow_receipt_id,
                    provisional_identity_id=provisional.provisional_identity_id,
                )
        return self._resolve_ambiguity(
            request,
            observation,
            candidate_set,
            shadow,
            exact.binding.binding_id,
            decision,
            prefix,
        )
    def _resolve_ambiguity(
        self,
        request: ProcessEvidenceResolutionRequest,
        observation: MentionObservation,
        candidate_set: CandidateSet,
        shadow: ContextualShadowReceipt,
        expected_current_binding_id: str,
        decision: ShadowResolutionDecision,
        prefix: str,
    ) -> EntityResolutionObservationOutcome:
        evidence = self._evidence.get(
            request.tenant_id,
            observation.evidence_id,
            request.principal,
        )
        if evidence is None:
            raise EvidenceNotAccessible("ambiguity Evidence is no longer visible")
        hard_conflict = bool(
            candidate_set.hard_conflicts
            or any(item.hard_conflicts for item in candidate_set.candidates)
        )
        reasons: set[AmbiguityReason] = set()
        if hard_conflict:
            reasons.add(AmbiguityReason.HARD_CONFLICT)
        if candidate_set.object_scan_truncated:
            reasons.add(AmbiguityReason.INCOMPLETE_CANDIDATE_SEARCH)
        if decision.disposition == ShadowResolutionDisposition.REVIEW:
            reasons.add(
                AmbiguityReason.CANDIDATE_TIE
                if decision.top_probability_ppm == decision.runner_up_probability_ppm
                else AmbiguityReason.BELOW_RESOLUTION_THRESHOLD
            )
        if not candidate_set.candidates:
            reasons.add(AmbiguityReason.NO_QUALIFIED_CANDIDATE)
        if not reasons:
            reasons.add(AmbiguityReason.BELOW_RESOLUTION_THRESHOLD)
        case_id = ambiguity_case_id_for(
            str(request.tenant_id),
            str(observation.observation_id),
            str(candidate_set.candidate_set_id),
            str(shadow.shadow_receipt_id),
        )
        model_candidates = tuple(
            LLMEntityCandidate(
                local_candidate_id=f"candidate-{item.rank:03d}",
                authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
                object_kind=item.object_kind,
                display_name=item.canonical_name,
                evidence_reasons=tuple(
                    sorted(
                        {
                            f"{feature.generator_kind.value}:{feature.raw_score_ppm}"
                            for feature in item.generator_evidence
                        }
                    )
                ),
            )
            for item in candidate_set.candidates
        )
        provisional_search = self._provisionals.search(
            SearchProvisionalIdentitiesRequest(
                tenant_id=request.tenant_id,
                query=observation.mention.text,
                candidate_kinds=observation.candidate_kinds,
                principal=request.principal,
            )
        )
        model_candidates += tuple(
            LLMEntityCandidate(
                local_candidate_id=f"provisional-{rank:03d}",
                authority=LLMEntityCandidateAuthority.PROVISIONAL_IDENTITY,
                object_kind=item.candidate_kind,
                display_name=item.proposed_name,
                evidence_reasons=self._provisional_candidate_reasons(
                    item,
                    request.tenant_id,
                    request.principal,
                ),
            )
            for rank, item in enumerate(provisional_search.candidates, start=1)
        )
        references = tuple(
            AmbiguityCandidateReference(
                local_candidate_id=f"candidate-{item.rank:03d}",
                authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
                object_kind=item.object_kind,
                object_id=item.object_id,
            )
            for item in candidate_set.candidates
        )
        references += tuple(
            AmbiguityCandidateReference(
                local_candidate_id=f"provisional-{rank:03d}",
                authority=LLMEntityCandidateAuthority.PROVISIONAL_IDENTITY,
                object_kind=item.candidate_kind,
                provisional_identity_id=item.provisional_identity_id,
            )
            for rank, item in enumerate(provisional_search.candidates, start=1)
        )
        if provisional_search.truncated:
            reasons.add(AmbiguityReason.INCOMPLETE_CANDIDATE_SEARCH)
        case = self._ambiguity_store.record_ambiguity_case(
            RecordAmbiguityCaseRequest(
                tenant_id=request.tenant_id,
                evidence_id=observation.evidence_id,
                observation_id=observation.observation_id,
                candidate_set_id=candidate_set.candidate_set_id,
                candidate_set_digest=candidate_set.candidate_set_digest,
                shadow_receipt_id=shadow.shadow_receipt_id,
                reasons=tuple(sorted(reasons, key=lambda item: item.value)),
                candidate_search_complete=(
                    not candidate_set.object_scan_truncated and not provisional_search.truncated
                ),
                has_hard_conflict=hard_conflict,
                candidate_references=references,
                model_request=LLMEntityResolutionRequest(
                    ambiguity_case_id=case_id,
                    mention_text=observation.mention.text,
                    local_context=evidence.candidate.content,
                    candidate_kinds=observation.candidate_kinds,
                    candidates=model_candidates,
                ),
                principal=request.principal,
                expected_current_binding_id=expected_current_binding_id,
            ),
            f"{prefix}:ambiguity:{observation.observation_id}",
        )
        if self._ambiguity_dispatcher is not None:
            self._ambiguity_dispatcher.dispatch_due(request.tenant_id, request.principal)
        self._ambiguity_effects.route_pending(request.tenant_id, request.principal)
        effect = self._ambiguity_store.ambiguity_effect_for_case(
            request.tenant_id,
            str(case.ambiguity_case_id),
            request.principal,
        )
        if effect is not None and effect.result.state == ResolutionState.RESOLVED:
            if effect.result.object_ids:
                return EntityResolutionObservationOutcome(
                    observation_id=observation.observation_id,
                    resolution_state=ResolutionState.RESOLVED,
                    disposition=EntityResolutionRuntimeDisposition.LLM_RESOLVED,
                    binding_id=effect.result.binding_id,
                    object_ids=effect.result.object_ids,
                    candidate_set_id=candidate_set.candidate_set_id,
                    shadow_receipt_id=shadow.shadow_receipt_id,
                    provisional_identity_id=effect.result.provisional_identity_id,
                )
            return EntityResolutionObservationOutcome(
                observation_id=observation.observation_id,
                resolution_state=ResolutionState.RESOLVED,
                disposition=EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN,
                binding_id=expected_current_binding_id,
                candidate_set_id=candidate_set.candidate_set_id,
                shadow_receipt_id=shadow.shadow_receipt_id,
                provisional_identity_id=effect.result.provisional_identity_id,
            )
        return EntityResolutionObservationOutcome(
            observation_id=observation.observation_id,
            resolution_state=ResolutionState.AMBIGUOUS,
            disposition=(
                EntityResolutionRuntimeDisposition.REJECTED
                if decision.disposition == ShadowResolutionDisposition.REJECTED
                else EntityResolutionRuntimeDisposition.UNRESOLVED
            ),
            binding_id=expected_current_binding_id,
            candidate_set_id=candidate_set.candidate_set_id,
            shadow_receipt_id=shadow.shadow_receipt_id,
            ambiguity_case_id=case.ambiguity_case_id,
        )

    def _resolve_provisional(
        self,
        request: ProcessEvidenceResolutionRequest,
        observation: MentionObservation,
        shadow: ContextualShadowReceipt,
        prefix: str,
    ) -> ProvisionalIdentity | None:
        if len(observation.candidate_kinds) != 1:
            return None
        search = self._provisionals.search(
            SearchProvisionalIdentitiesRequest(
                tenant_id=request.tenant_id,
                query=observation.mention.text,
                candidate_kinds=observation.candidate_kinds,
                principal=request.principal,
                limit=2,
            )
        )
        try:
            if (
                not search.truncated
                and len(search.candidates) == 1
                and search.candidates[0].basis
                == ProvisionalCandidateBasis.EXACT_PROPOSED_NAME
            ):
                existing = search.candidates[0]
                result = self._provisionals.observe(
                    ObserveProvisionalIdentityRequest(
                        tenant_id=request.tenant_id,
                        provisional_identity_id=existing.provisional_identity_id,
                        observation_id=observation.observation_id,
                        principal=request.principal,
                    ),
                    f"{prefix}:observe:{observation.observation_id}",
                )
                identity = self._provisionals.get(
                    request.tenant_id,
                    result.observation.provisional_identity_id,
                    request.principal,
                )
                if identity is None:
                    raise EvidenceNotAccessible("observed provisional identity is not visible")
                return identity
            if search.candidates:
                return None
            return self._provisionals.form(
                FormProvisionalIdentityRequest(
                    tenant_id=request.tenant_id,
                    shadow_receipt_id=shadow.shadow_receipt_id,
                    principal=request.principal,
                ),
                f"{prefix}:provisional:{observation.observation_id}",
            ).provisional_identity
        except ProvisionalFormationRejected:
            return None

    def _provisional_candidate_reasons(
        self,
        candidate: ProvisionalCandidate,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> tuple[str, ...]:
        reasons = {
            f"basis:{candidate.basis.value}",
            f"similarity_ppm:{candidate.raw_score_ppm}",
        }
        for evidence_id in candidate.supporting_evidence_ids[:6]:
            evidence = self._evidence.get(tenant_id, evidence_id, principal)
            if evidence is None:
                continue
            snippet = " ".join(evidence.candidate.content.split())[:240]
            reasons.add(f"support:{evidence_id}:{snippet}")
        return tuple(sorted(reasons))

    def _selected_decision(
        self, shadow: ContextualShadowReceipt
    ) -> ShadowResolutionDecision:
        if self._config.activation == EntityResolutionRuntimeActivation.EXACT_ONLY:
            return shadow.candidate_decision
        return shadow.contextual_decision

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _has_verified_tenant_identity(observation: MentionObservation) -> bool:
    reference = observation.native_reference
    return bool(
        reference is not None
        and reference.source_instance_id == TENANT_IDENTITY_SOURCE_INSTANCE
        and reference.namespace in TENANT_SCOPED_IDENTITY_NAMESPACES
    )


def _binding_outcome(
    observation: MentionObservation,
    disposition: EntityResolutionRuntimeDisposition,
    result: BindingMutationResult,
) -> EntityResolutionObservationOutcome:
    return EntityResolutionObservationOutcome(
        observation_id=observation.observation_id,
        resolution_state=ResolutionState.RESOLVED,
        disposition=disposition,
        binding_id=result.binding.binding_id,
        object_ids=result.binding.object_ids,
    )


def _promotion_binding(
    effects: tuple[ProvisionalResolutionEffect, ...], observation: MentionObservation
) -> EvidenceObjectBinding | None:
    for effect in effects:
        result = effect.object_result
        if (
            isinstance(result, BindingMutationResult)
            and result.binding.evidence_id == observation.evidence_id
            and result.binding.mention == observation.mention
        ):
            return result.binding
    return None


def _runtime_row(cursor: Any, tenant_id: TenantId, job_id: EntityResolutionRuntimeJobId) -> Any:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.runtime_jobs
        WHERE tenant_id = %s AND runtime_job_id = %s
        """,
        (str(tenant_id), str(job_id)),
    )
    return cursor.fetchone()


def _row_to_receipt(row: Any) -> EntityResolutionRuntimeReceipt:
    return EntityResolutionRuntimeReceipt(
        runtime_job_id=EntityResolutionRuntimeJobId(row["runtime_job_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        activation_id=row["activation_id"],
        activation_version=row["activation_version"],
        activation=EntityResolutionRuntimeActivation(row["activation"]),
        configuration_digest=row["configuration_digest"],
        source_profile_id=row["source_profile_id"],
        source_profile_version=int(row["source_profile_version"]),
        extraction_id=row["extraction_id"],
        outcomes=_OUTCOMES.validate_json(json.dumps(row["outcomes_json"])),
        principal_id=row["principal_id"],
        principal_compartments=frozenset(row["principal_compartments"]),
        access_policy_version=int(row["access_policy_version"]),
        started_at=row["started_at"],
        completed_at=row["completed_at"],
    )


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
