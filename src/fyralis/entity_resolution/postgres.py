import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from fyralis.entity_resolution.errors import (
    CandidateSetCommandConflict,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    ExtractionCommandConflict,
    ReviewCaseConflict,
    ReviewCommandConflict,
    ReviewSelectionConflict,
    ShadowScoreCommandConflict,
    SourceIdentityProfileMismatch,
)
from fyralis.entity_resolution.extraction import (
    TENANT_IDENTITY_SOURCE_INSTANCE,
    TENANT_SCOPED_IDENTITY_NAMESPACES,
    extract_native_mentions,
)
from fyralis.entity_resolution.payload import (
    candidate_set_content_digest,
    candidate_set_id_for,
    candidate_set_request_digest,
    contextual_shadow_receipt_id_for,
    contextual_shadow_request_digest,
    extraction_id_for,
    extraction_request_digest,
    mention_observation_id_for,
    review_case_id_for,
    review_case_request_digest,
    review_decision_id_for,
    review_decision_request_digest,
    review_effect_id_for,
    review_effect_request_digest,
    source_identity_profile_digest,
)
from fyralis.entity_resolution.profiles import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    SourceIdentityProfileCatalog,
)
from fyralis.entity_resolution.types import (
    CandidateEvidence,
    CandidateHardConflict,
    CandidateSet,
    CandidateSetId,
    ContextualPairScore,
    ContextualShadowReceipt,
    ContextualShadowReceiptId,
    DecideReviewCaseRequest,
    ExtractionDiagnostic,
    ExtractionDisposition,
    ExtractionId,
    ExtractionMethod,
    ExtractionReceipt,
    MentionObservation,
    MentionObservationId,
    MentionObservationInput,
    ProvisionalIdentityId,
    RecordCandidateSetRequest,
    RecordContextualShadowRequest,
    RecordExtractionRequest,
    RecordReviewCaseRequest,
    RecordReviewEffectRequest,
    ReviewCase,
    ReviewCaseId,
    ReviewDecision,
    ReviewDecisionId,
    ReviewDisposition,
    ReviewEffect,
    ReviewEffectId,
    ReviewEffectKind,
    ShadowResolutionDecision,
    SourceIdentityProfile,
)
from fyralis.evidence import Evidence, EvidenceReader, SourceCatalog
from fyralis.foundation import (
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.objects import Mention, ObjectCommandResult, ObjectKind, SourceReferenceInput

ConnectionFactory = Callable[[], Connection[Any]]
_OBJECT_RESULT_ADAPTER: TypeAdapter[ObjectCommandResult] = TypeAdapter(ObjectCommandResult)


class EntityResolutionFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class EntityResolutionStore:
    """Immutable, Evidence-anchored storage for extraction and candidate receipts."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        source_catalog: SourceCatalog,
        *,
        profiles: SourceIdentityProfileCatalog = DEFAULT_SOURCE_IDENTITY_PROFILES,
        clock: Clock | None = None,
        fault_injector: EntityResolutionFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._source_catalog = source_catalog
        self._profiles = profiles
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    def record(self, request: RecordExtractionRequest, command_id: str) -> ExtractionReceipt:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        evidence = self._visible_evidence(
            request.tenant_id,
            request.evidence_id,
            request.principal,
        )
        profile = self._profiles.get(
            request.source_profile_id,
            request.source_profile_version,
        )
        descriptor = self._source_catalog.descriptor(
            request.tenant_id,
            evidence.candidate.source_instance_id,
            evidence.source_descriptor_version,
        )
        if descriptor.source_type != profile.source_type:
            raise SourceIdentityProfileMismatch(
                "source identity profile type does not match the Evidence descriptor"
            )
        _validate_observations(evidence, profile, request.observations)
        profile_digest = source_identity_profile_digest(profile)
        request_digest = extraction_request_digest(request, profile_digest)
        extraction_id = extraction_id_for(str(request.tenant_id), command_id)
        recorded_at = self._clock.now()

        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"entity-resolution:{request.tenant_id}:{command_id}")
            existing = _load_receipt_row_by_command(cursor, request.tenant_id, command_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ExtractionCommandConflict(
                        "command replay changed its extraction request or source profile"
                    )
                return _row_to_receipt(cursor, existing)

            disposition = (
                ExtractionDisposition.MENTIONS_OBSERVED
                if request.observations
                else ExtractionDisposition.NO_MENTIONS
            )
            cursor.execute(
                """
                INSERT INTO entity_resolution.extraction_receipts (
                    tenant_id,
                    extraction_id,
                    command_id,
                    request_digest,
                    evidence_id,
                    source_profile_id,
                    source_profile_version,
                    source_profile_digest,
                    source_profile_json,
                    pipeline_version,
                    configuration_digest,
                    principal_id,
                    principal_compartments,
                    access_policy_version,
                    disposition,
                    observation_count,
                    diagnostics_json,
                    recorded_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(extraction_id),
                    command_id,
                    request_digest,
                    str(request.evidence_id),
                    profile.profile_id,
                    profile.profile_version,
                    profile_digest,
                    Jsonb(profile.model_dump(mode="json")),
                    request.pipeline_version,
                    request.configuration_digest,
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    disposition.value,
                    len(request.observations),
                    Jsonb(tuple(item.model_dump(mode="json") for item in request.diagnostics)),
                    recorded_at,
                ),
            )
            self._hit("after_extraction_receipt_insert")
            for ordinal, observation in enumerate(request.observations):
                _insert_observation(
                    cursor,
                    request=request,
                    profile=profile,
                    profile_digest=profile_digest,
                    extraction_id=extraction_id,
                    ordinal=ordinal,
                    observation=observation,
                    created_at=recorded_at,
                )
            self._hit("after_mention_observations_insert")
            row = _load_receipt_row(cursor, request.tenant_id, extraction_id)
            if row is None:
                raise RuntimeError("extraction receipt disappeared after insert")
            return _row_to_receipt(cursor, row)

    def get_extraction(
        self,
        tenant_id: TenantId,
        extraction_id: ExtractionId,
        principal: PrincipalContext,
    ) -> ExtractionReceipt | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_receipt_row(cursor, tenant_id, extraction_id)
            if row is None:
                return None
            evidence = self._evidence_reader.get(
                tenant_id,
                EvidenceId(row["evidence_id"]),
                principal,
            )
            if evidence is None:
                return None
            return _row_to_receipt(cursor, row)

    def get_observation(
        self,
        tenant_id: TenantId,
        observation_id: str,
        principal: PrincipalContext,
    ) -> MentionObservation | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT observation.*, receipt.source_profile_id,
                       receipt.source_profile_version, receipt.source_profile_digest
                FROM entity_resolution.mention_observations AS observation
                JOIN entity_resolution.extraction_receipts AS receipt
                  ON receipt.tenant_id = observation.tenant_id
                 AND receipt.extraction_id = observation.extraction_id
                WHERE observation.tenant_id = %s AND observation.observation_id = %s
                """,
                (str(tenant_id), observation_id),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if (
                self._evidence_reader.get(
                    tenant_id,
                    EvidenceId(row["evidence_id"]),
                    principal,
                )
                is None
            ):
                return None
            return _row_to_observation(row)

    def record_candidate_set(
        self,
        request: RecordCandidateSetRequest,
        command_id: str,
    ) -> CandidateSet:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        observation = self.get_observation(
            request.tenant_id,
            request.observation_id,
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible(
                "mention observation is absent or its Evidence is not visible"
            )
        if any(
            candidate.object_kind not in observation.candidate_kinds
            for candidate in request.candidates
        ):
            raise ValueError("candidate Object kind is outside its mention observation")
        request_digest = candidate_set_request_digest(request)
        candidate_set_id = candidate_set_id_for(str(request.tenant_id), command_id)
        candidate_digest = candidate_set_content_digest(request)
        recorded_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"entity-candidates:{request.tenant_id}:{command_id}")
            existing = _load_candidate_set_row_by_command(cursor, request.tenant_id, command_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise CandidateSetCommandConflict(
                        "command replay changed its candidate-set request"
                    )
                return _row_to_candidate_set(existing)
            cursor.execute(
                """
                INSERT INTO entity_resolution.candidate_sets (
                    tenant_id, candidate_set_id, command_id, request_digest,
                    evidence_id, extraction_id, observation_id, generator_version,
                    normalizer_version, configuration_digest, identity_snapshot_digest,
                    candidate_set_digest,
                    object_registry_version, binding_cutoff, object_scan_limit,
                    object_scan_truncated, top_k, candidate_count, candidates_json,
                    hard_conflicts_json, principal_id, principal_compartments,
                    access_policy_version, recorded_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(candidate_set_id),
                    command_id,
                    request_digest,
                    str(observation.evidence_id),
                    str(observation.extraction_id),
                    str(observation.observation_id),
                    request.generator_version,
                    request.normalizer_version,
                    request.configuration_digest,
                    request.identity_snapshot_digest,
                    candidate_digest,
                    request.object_registry_version,
                    request.binding_cutoff,
                    request.object_scan_limit,
                    request.object_scan_truncated,
                    request.top_k,
                    len(request.candidates),
                    Jsonb(tuple(item.model_dump(mode="json") for item in request.candidates)),
                    Jsonb(tuple(item.model_dump(mode="json") for item in request.hard_conflicts)),
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    recorded_at,
                ),
            )
            self._hit("after_candidate_set_insert")
            row = _load_candidate_set_row(cursor, request.tenant_id, candidate_set_id)
            if row is None:
                raise RuntimeError("candidate set disappeared after insert")
            return _row_to_candidate_set(row)

    def get_candidate_set(
        self,
        tenant_id: TenantId,
        candidate_set_id: CandidateSetId,
        principal: PrincipalContext,
    ) -> CandidateSet | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_candidate_set_row(cursor, tenant_id, candidate_set_id)
            if row is None:
                return None
            if (
                self._evidence_reader.get(
                    tenant_id,
                    EvidenceId(row["evidence_id"]),
                    principal,
                )
                is None
            ):
                return None
            return _row_to_candidate_set(row)

    def candidate_set_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> CandidateSet | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_candidate_set_row_by_command(cursor, tenant_id, command_id)
            if row is None:
                return None
            if (
                self._evidence_reader.get(
                    tenant_id,
                    EvidenceId(row["evidence_id"]),
                    principal,
                )
                is None
            ):
                return None
            return _row_to_candidate_set(row)

    def record_contextual_shadow(
        self,
        request: RecordContextualShadowRequest,
        command_id: str,
    ) -> ContextualShadowReceipt:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        candidate_set = self.get_candidate_set(
            request.tenant_id,
            request.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise EvidenceNotAccessible("candidate set is absent or its Evidence is not visible")
        expected_pairs = tuple(
            (
                item.object_id,
                item.object_kind,
                item.rank,
                item.hard_conflicts,
            )
            for item in candidate_set.candidates
        )
        actual_pairs = tuple(
            (
                item.object_id,
                item.object_kind,
                item.candidate_rank,
                item.hard_conflicts,
            )
            for item in request.pair_scores
        )
        if actual_pairs != expected_pairs:
            raise ShadowScoreCommandConflict(
                "shadow pair scores do not match the frozen candidate set"
            )
        candidate_ids = {item.object_id for item in candidate_set.candidates}
        for decision in (
            request.exact_decision,
            request.candidate_decision,
            request.contextual_decision,
        ):
            if (
                decision.selected_object_id is not None
                and decision.selected_object_id not in candidate_ids
            ):
                raise ShadowScoreCommandConflict(
                    "shadow decision selected an Object outside the candidate set"
                )
        request_digest = contextual_shadow_request_digest(request)
        receipt_id = contextual_shadow_receipt_id_for(
            str(request.tenant_id),
            command_id,
        )
        recorded_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"entity-shadow:{request.tenant_id}:{command_id}")
            existing = _load_contextual_shadow_row_by_command(
                cursor,
                request.tenant_id,
                command_id,
            )
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ShadowScoreCommandConflict(
                        "shadow command replay changed its persisted request"
                    )
                return _row_to_contextual_shadow(existing)
            cursor.execute(
                """
                INSERT INTO entity_resolution.contextual_shadow_receipts (
                    tenant_id, shadow_receipt_id, command_id, request_digest,
                    evidence_id, extraction_id, observation_id, candidate_set_id,
                    candidate_set_digest, scorer_id, scorer_version,
                    scorer_configuration_digest, calibration_id, calibration_version,
                    calibration_digest, policy_id, policy_version, policy_digest,
                    pair_score_count, pair_scores_json, exact_decision_json,
                    candidate_decision_json, contextual_decision_json, principal_id,
                    principal_compartments, access_policy_version, recorded_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(receipt_id),
                    command_id,
                    request_digest,
                    str(candidate_set.evidence_id),
                    str(candidate_set.extraction_id),
                    str(candidate_set.observation_id),
                    str(candidate_set.candidate_set_id),
                    candidate_set.candidate_set_digest,
                    request.scorer_id,
                    request.scorer_version,
                    request.scorer_configuration_digest,
                    request.calibration_id,
                    request.calibration_version,
                    request.calibration_digest,
                    request.policy_id,
                    request.policy_version,
                    request.policy_digest,
                    len(request.pair_scores),
                    Jsonb(tuple(item.model_dump(mode="json") for item in request.pair_scores)),
                    Jsonb(request.exact_decision.model_dump(mode="json")),
                    Jsonb(request.candidate_decision.model_dump(mode="json")),
                    Jsonb(request.contextual_decision.model_dump(mode="json")),
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    recorded_at,
                ),
            )
            self._hit("after_contextual_shadow_insert")
            row = _load_contextual_shadow_row(
                cursor,
                request.tenant_id,
                receipt_id,
            )
            if row is None:
                raise RuntimeError("contextual shadow receipt disappeared after insert")
            return _row_to_contextual_shadow(row)

    def get_contextual_shadow(
        self,
        tenant_id: TenantId,
        shadow_receipt_id: ContextualShadowReceiptId,
        principal: PrincipalContext,
    ) -> ContextualShadowReceipt | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_contextual_shadow_row(cursor, tenant_id, shadow_receipt_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_contextual_shadow(row)

    def contextual_shadow_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ContextualShadowReceipt | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_contextual_shadow_row_by_command(cursor, tenant_id, command_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_contextual_shadow(row)

    def record_review_case(
        self,
        request: RecordReviewCaseRequest,
        command_id: str,
    ) -> ReviewCase:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        candidate_set = self.get_candidate_set(
            request.tenant_id,
            request.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise EvidenceNotAccessible("candidate set is absent or its Evidence is not visible")
        request_digest = review_case_request_digest(request)
        review_case_id = review_case_id_for(str(request.tenant_id), command_id)
        opened_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"entity-review-case:{request.tenant_id}:{command_id}")
            existing = _load_review_case_row_by_command(cursor, request.tenant_id, command_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ReviewCommandConflict("review-case command replay changed its request")
                return _row_to_review_case(existing)
            cursor.execute(
                """
                SELECT * FROM entity_resolution.review_cases
                WHERE tenant_id = %s AND candidate_set_id = %s
                """,
                (str(request.tenant_id), str(request.candidate_set_id)),
            )
            prior = cursor.fetchone()
            if prior is not None:
                raise ReviewCaseConflict("candidate set already has a review case")
            cursor.execute(
                """
                INSERT INTO entity_resolution.review_cases (
                    tenant_id, review_case_id, candidate_set_id, candidate_set_digest,
                    evidence_id, extraction_id, observation_id, object_registry_version,
                    binding_cutoff, expected_current_binding_id, command_id, request_digest,
                    open_request_digest, opened_by, opened_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(review_case_id),
                    str(candidate_set.candidate_set_id),
                    candidate_set.candidate_set_digest,
                    str(candidate_set.evidence_id),
                    str(candidate_set.extraction_id),
                    str(candidate_set.observation_id),
                    candidate_set.object_registry_version,
                    candidate_set.binding_cutoff,
                    request.expected_current_binding_id,
                    command_id,
                    request_digest,
                    request.open_request_digest,
                    str(request.principal.principal_id),
                    opened_at,
                ),
            )
            self._hit("after_review_case_insert")
            row = _load_review_case_row(cursor, request.tenant_id, review_case_id)
            if row is None:
                raise RuntimeError("review case disappeared after insert")
            return _row_to_review_case(row)

    def get_review_case(
        self,
        tenant_id: TenantId,
        review_case_id: ReviewCaseId,
        principal: PrincipalContext,
    ) -> ReviewCase | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_review_case_row(cursor, tenant_id, review_case_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_review_case(row)

    def review_case_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ReviewCase | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_review_case_row_by_command(cursor, tenant_id, command_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_review_case(row)

    def record_review_decision(
        self,
        request: DecideReviewCaseRequest,
        command_id: str,
    ) -> ReviewDecision:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        review_case = self.get_review_case(
            request.tenant_id,
            request.review_case_id,
            request.principal,
        )
        if review_case is None:
            raise EvidenceNotAccessible("review case is absent or its Evidence is not visible")
        candidate_set = self.get_candidate_set(
            request.tenant_id,
            review_case.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise EvidenceNotAccessible("review candidate set is absent or not visible")
        if request.disposition == ReviewDisposition.SELECT_CANDIDATE:
            candidate = next(
                (
                    item
                    for item in candidate_set.candidates
                    if item.object_id == request.selected_object_id
                ),
                None,
            )
            if candidate is None:
                raise ReviewSelectionConflict("selected Object is not in the candidate set")
            if candidate.hard_conflicts:
                raise ReviewSelectionConflict("selected candidate has an unresolved hard conflict")
        request_digest = review_decision_request_digest(request)
        decision_id = review_decision_id_for(str(request.tenant_id), command_id)
        reviewed_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"entity-review-decision:{request.tenant_id}:{command_id}")
            existing = _load_review_decision_row_by_command(cursor, request.tenant_id, command_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ReviewCommandConflict("review decision replay changed its request")
                return _row_to_review_decision(existing)
            cursor.execute(
                """
                SELECT review_decision_id
                FROM entity_resolution.review_decisions
                WHERE tenant_id = %s AND review_case_id = %s
                """,
                (str(request.tenant_id), str(request.review_case_id)),
            )
            if cursor.fetchone() is not None:
                raise ReviewCaseConflict("review case already has a decision")
            cursor.execute(
                """
                INSERT INTO entity_resolution.review_decisions (
                    tenant_id, review_decision_id, review_case_id, candidate_set_id,
                    candidate_set_digest, disposition, selected_object_id,
                    selected_provisional_identity_id, alias_value, reviewer_note, command_id,
                    request_digest, reviewed_by, reviewed_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(decision_id),
                    str(review_case.review_case_id),
                    str(review_case.candidate_set_id),
                    review_case.candidate_set_digest,
                    request.disposition.value,
                    None if request.selected_object_id is None else str(request.selected_object_id),
                    (
                        None
                        if request.selected_provisional_identity_id is None
                        else str(request.selected_provisional_identity_id)
                    ),
                    request.alias_value,
                    request.reviewer_note,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    reviewed_at,
                ),
            )
            self._hit("after_review_decision_insert")
            row = _load_review_decision_row(cursor, request.tenant_id, decision_id)
            if row is None:
                raise RuntimeError("review decision disappeared after insert")
            return _row_to_review_decision(row)

    def get_review_decision(
        self,
        tenant_id: TenantId,
        review_decision_id: ReviewDecisionId,
        principal: PrincipalContext,
    ) -> ReviewDecision | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_review_decision_row(cursor, tenant_id, review_decision_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_review_decision(row)

    def review_decision_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ReviewDecision | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_review_decision_row_by_command(cursor, tenant_id, command_id)
            if row is None or not self._review_row_visible(row, principal):
                return None
            return _row_to_review_decision(row)

    def record_review_effect(self, request: RecordReviewEffectRequest) -> ReviewEffect:
        decision = self.get_review_decision(
            request.tenant_id,
            request.review_decision_id,
            request.principal,
        )
        if decision is None:
            raise EvidenceNotAccessible("review decision is absent or its Evidence is not visible")
        request_digest = review_effect_request_digest(request)
        effect_id = review_effect_id_for(
            str(request.tenant_id),
            request.review_decision_id,
        )
        recorded_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"entity-review-effect:{request.tenant_id}:{request.review_decision_id}",
            )
            existing = _load_review_effect_row(
                cursor, request.tenant_id, request.review_decision_id
            )
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ReviewCommandConflict("review effect replay changed its result")
                return _row_to_review_effect(existing)
            cursor.execute(
                """
                INSERT INTO entity_resolution.review_effects (
                    tenant_id, review_effect_id, review_decision_id, effect_kind,
                    object_command_id, object_result_json, request_digest, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(effect_id),
                    str(request.review_decision_id),
                    request.effect_kind.value,
                    request.object_command_id,
                    None
                    if request.object_result is None
                    else Jsonb(request.object_result.model_dump(mode="json")),
                    request_digest,
                    recorded_at,
                ),
            )
            self._hit("after_review_effect_insert")
            row = _load_review_effect_row(cursor, request.tenant_id, request.review_decision_id)
            if row is None:
                raise RuntimeError("review effect disappeared after insert")
            return _row_to_review_effect(row)

    def get_review_effect(
        self,
        tenant_id: TenantId,
        review_decision_id: ReviewDecisionId,
        principal: PrincipalContext,
    ) -> ReviewEffect | None:
        if self.get_review_decision(tenant_id, review_decision_id, principal) is None:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _load_review_effect_row(cursor, tenant_id, review_decision_id)
            return None if row is None else _row_to_review_effect(row)

    def pending_review_decisions(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        limit: int,
    ) -> tuple[ReviewDecision, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        if not 1 <= limit <= 100:
            raise ValueError("pending review limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT decision.*, review_case.evidence_id
                FROM entity_resolution.review_decisions AS decision
                JOIN entity_resolution.review_cases AS review_case
                  ON review_case.tenant_id = decision.tenant_id
                 AND review_case.review_case_id = decision.review_case_id
                JOIN evidence.items AS evidence_item
                  ON evidence_item.tenant_id = review_case.tenant_id
                 AND evidence_item.evidence_id = review_case.evidence_id
                LEFT JOIN entity_resolution.review_effects AS effect
                  ON effect.tenant_id = decision.tenant_id
                 AND effect.review_decision_id = decision.review_decision_id
                WHERE decision.tenant_id = %s
                  AND effect.review_decision_id IS NULL
                  AND evidence_item.access_compartments <@ %s::text[]
                ORDER BY decision.reviewed_at, decision.review_decision_id
                LIMIT %s
                """,
                (str(tenant_id), sorted(principal.compartments), limit),
            )
            return tuple(
                _row_to_review_decision(row)
                for row in cursor.fetchall()
            )

    def _review_row_visible(
        self,
        row: dict[str, Any],
        principal: PrincipalContext,
    ) -> bool:
        return (
            self._evidence_reader.get(
                TenantId(row["tenant_id"]),
                EvidenceId(row["evidence_id"]),
                principal,
            )
            is not None
        )

    def observations_for_evidence(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> tuple[MentionObservation, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        if self._evidence_reader.get(tenant_id, evidence_id, principal) is None:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT observation.*, receipt.source_profile_id,
                       receipt.source_profile_version, receipt.source_profile_digest
                FROM entity_resolution.mention_observations AS observation
                JOIN entity_resolution.extraction_receipts AS receipt
                  ON receipt.tenant_id = observation.tenant_id
                 AND receipt.extraction_id = observation.extraction_id
                WHERE observation.tenant_id = %s AND observation.evidence_id = %s
                ORDER BY receipt.recorded_at, receipt.extraction_id, observation.ordinal
                """,
                (str(tenant_id), str(evidence_id)),
            )
            return tuple(_row_to_observation(row) for row in cursor.fetchall())

    def _visible_evidence(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> Evidence:
        evidence = self._evidence_reader.get(tenant_id, evidence_id, principal)
        if evidence is None:
            raise EvidenceNotAccessible("Evidence is absent or not visible to the ER Principal")
        return evidence

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _validate_observations(
    evidence: Evidence,
    profile: SourceIdentityProfile,
    observations: tuple[MentionObservationInput, ...],
) -> None:
    rules = {rule.rule_id: rule for rule in profile.native_rules}
    trusted_native = set(
        extract_native_mentions(
            evidence.candidate,
            profile,
            evidence_payload_digest=evidence.stable_payload_digest,
        ).observations
    )
    for observation in observations:
        mention = observation.mention
        content = evidence.candidate.content
        if mention.end > len(content) or content[mention.start : mention.end] != mention.text:
            raise EvidenceMentionMismatch(
                "mention span does not exactly match canonical Evidence content"
            )
        if observation.extraction_method != ExtractionMethod.SOURCE_NATIVE:
            continue
        if observation.source_rule_id is None or observation.native_reference is None:
            raise SourceIdentityProfileMismatch("source-native observation is incomplete")
        rule = rules.get(observation.source_rule_id)
        if rule is None:
            raise SourceIdentityProfileMismatch(
                "source-native observation uses a rule outside its source profile"
            )
        reference = observation.native_reference
        source_instance_matches = (
            reference.source_instance_id == evidence.candidate.source_instance_id
            or (
                reference.source_instance_id == TENANT_IDENTITY_SOURCE_INSTANCE
                and reference.namespace in TENANT_SCOPED_IDENTITY_NAMESPACES
            )
        )
        if not source_instance_matches:
            raise SourceIdentityProfileMismatch(
                "source-native reference belongs to another source instance"
            )
        if reference.namespace != rule.namespace:
            raise SourceIdentityProfileMismatch(
                "source-native reference namespace differs from its source rule"
            )
        if not set(observation.candidate_kinds) <= set(rule.allowed_kinds):
            raise SourceIdentityProfileMismatch(
                "source-native Object kind is not allowed by its source rule"
            )
        if observation not in trusted_native:
            raise SourceIdentityProfileMismatch(
                "source-native observation was not derived from canonical Evidence"
            )


def _insert_observation(
    cursor: Any,
    *,
    request: RecordExtractionRequest,
    profile: SourceIdentityProfile,
    profile_digest: str,
    extraction_id: ExtractionId,
    ordinal: int,
    observation: MentionObservationInput,
    created_at: datetime,
) -> None:
    observation_id = mention_observation_id_for(extraction_id, ordinal, observation)
    reference = observation.native_reference
    cursor.execute(
        """
        INSERT INTO entity_resolution.mention_observations (
            tenant_id,
            observation_id,
            extraction_id,
            evidence_id,
            ordinal,
            mention_text,
            mention_start,
            mention_end,
            extraction_method,
            extractor_id,
            extractor_version,
            candidate_kinds,
            native_source_instance_id,
            native_reference_namespace,
            native_reference_value,
            source_rule_id,
            source_annotation_digest,
            created_at
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s
        )
        """,
        (
            str(request.tenant_id),
            str(observation_id),
            str(extraction_id),
            str(request.evidence_id),
            ordinal,
            observation.mention.text,
            observation.mention.start,
            observation.mention.end,
            observation.extraction_method.value,
            observation.extractor_id,
            observation.extractor_version,
            [kind.value for kind in observation.candidate_kinds],
            None if reference is None else str(reference.source_instance_id),
            None if reference is None else reference.namespace,
            None if reference is None else reference.value,
            observation.source_rule_id,
            observation.source_annotation_digest,
            created_at,
        ),
    )


def _load_receipt_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.extraction_receipts
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_receipt_row(
    cursor: Any,
    tenant_id: TenantId,
    extraction_id: ExtractionId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.extraction_receipts
        WHERE tenant_id = %s AND extraction_id = %s
        """,
        (str(tenant_id), str(extraction_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_receipt(cursor: Any, row: dict[str, Any]) -> ExtractionReceipt:
    cursor.execute(
        """
        SELECT observation.*, receipt.source_profile_id,
               receipt.source_profile_version, receipt.source_profile_digest
        FROM entity_resolution.mention_observations AS observation
        JOIN entity_resolution.extraction_receipts AS receipt
          ON receipt.tenant_id = observation.tenant_id
         AND receipt.extraction_id = observation.extraction_id
        WHERE observation.tenant_id = %s AND observation.extraction_id = %s
        ORDER BY observation.ordinal
        """,
        (row["tenant_id"], row["extraction_id"]),
    )
    observations = tuple(_row_to_observation(item) for item in cursor.fetchall())
    profile = SourceIdentityProfile.model_validate_json(json.dumps(row["source_profile_json"]))
    if source_identity_profile_digest(profile) != row["source_profile_digest"]:
        raise RuntimeError("stored source identity profile does not match its digest")
    if row["observation_count"] != len(observations):
        raise RuntimeError("stored extraction observation count is inconsistent")
    diagnostics = tuple(
        ExtractionDiagnostic.model_validate_json(json.dumps(item))
        for item in row["diagnostics_json"]
    )
    return ExtractionReceipt(
        extraction_id=ExtractionId(row["extraction_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        source_profile=profile,
        source_profile_digest=row["source_profile_digest"],
        pipeline_version=row["pipeline_version"],
        configuration_digest=row["configuration_digest"],
        principal_id=PrincipalId(row["principal_id"]),
        principal_compartments=frozenset(row["principal_compartments"]),
        access_policy_version=row["access_policy_version"],
        disposition=ExtractionDisposition(row["disposition"]),
        observations=observations,
        diagnostics=diagnostics,
        recorded_at=row["recorded_at"],
    )


def _row_to_observation(row: dict[str, Any]) -> MentionObservation:
    reference = None
    if row["native_source_instance_id"] is not None:
        reference = SourceReferenceInput(
            source_instance_id=SourceInstanceId(row["native_source_instance_id"]),
            namespace=row["native_reference_namespace"],
            value=row["native_reference_value"],
        )
    return MentionObservation(
        observation_id=MentionObservationId(row["observation_id"]),
        extraction_id=ExtractionId(row["extraction_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        ordinal=row["ordinal"],
        mention=Mention(
            text=row["mention_text"],
            start=row["mention_start"],
            end=row["mention_end"],
        ),
        extraction_method=ExtractionMethod(row["extraction_method"]),
        extractor_id=row["extractor_id"],
        extractor_version=row["extractor_version"],
        candidate_kinds=tuple(ObjectKind(value) for value in row["candidate_kinds"]),
        native_reference=reference,
        source_rule_id=row["source_rule_id"],
        source_annotation_digest=row["source_annotation_digest"],
        source_profile_id=row["source_profile_id"],
        source_profile_version=row["source_profile_version"],
        source_profile_digest=row["source_profile_digest"],
        created_at=row["created_at"],
    )


def _load_candidate_set_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.candidate_sets
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_candidate_set_row(
    cursor: Any,
    tenant_id: TenantId,
    candidate_set_id: CandidateSetId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.candidate_sets
        WHERE tenant_id = %s AND candidate_set_id = %s
        """,
        (str(tenant_id), str(candidate_set_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_candidate_set(row: dict[str, Any]) -> CandidateSet:
    candidates = tuple(
        CandidateEvidence.model_validate_json(json.dumps(item)) for item in row["candidates_json"]
    )
    conflicts = tuple(
        CandidateHardConflict.model_validate_json(json.dumps(item))
        for item in row["hard_conflicts_json"]
    )
    if row["candidate_count"] != len(candidates):
        raise RuntimeError("stored candidate count is inconsistent")
    principal = PrincipalContext(
        tenant_id=TenantId(row["tenant_id"]),
        principal_id=PrincipalId(row["principal_id"]),
        compartments=frozenset(row["principal_compartments"]),
        policy_version=row["access_policy_version"],
    )
    request = RecordCandidateSetRequest(
        tenant_id=TenantId(row["tenant_id"]),
        observation_id=row["observation_id"],
        generator_version=row["generator_version"],
        normalizer_version=row["normalizer_version"],
        configuration_digest=row["configuration_digest"],
        identity_snapshot_digest=row["identity_snapshot_digest"],
        object_registry_version=row["object_registry_version"],
        binding_cutoff=row["binding_cutoff"],
        object_scan_limit=row["object_scan_limit"],
        object_scan_truncated=row["object_scan_truncated"],
        top_k=row["top_k"],
        candidates=candidates,
        hard_conflicts=conflicts,
        principal=principal,
    )
    if candidate_set_request_digest(request) != row["request_digest"]:
        raise RuntimeError("stored candidate request does not match its digest")
    if candidate_set_content_digest(request) != row["candidate_set_digest"]:
        raise RuntimeError("stored candidate set does not match its digest")
    return CandidateSet(
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        extraction_id=ExtractionId(row["extraction_id"]),
        observation_id=MentionObservationId(row["observation_id"]),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        generator_version=row["generator_version"],
        normalizer_version=row["normalizer_version"],
        configuration_digest=row["configuration_digest"],
        identity_snapshot_digest=row["identity_snapshot_digest"],
        candidate_set_digest=row["candidate_set_digest"],
        object_registry_version=row["object_registry_version"],
        binding_cutoff=row["binding_cutoff"],
        object_scan_limit=row["object_scan_limit"],
        object_scan_truncated=row["object_scan_truncated"],
        top_k=row["top_k"],
        candidates=candidates,
        hard_conflicts=conflicts,
        principal_id=principal.principal_id,
        principal_compartments=principal.compartments,
        access_policy_version=principal.policy_version,
        recorded_at=row["recorded_at"],
    )


def _load_contextual_shadow_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.contextual_shadow_receipts
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_contextual_shadow_row(
    cursor: Any,
    tenant_id: TenantId,
    shadow_receipt_id: ContextualShadowReceiptId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.contextual_shadow_receipts
        WHERE tenant_id = %s AND shadow_receipt_id = %s
        """,
        (str(tenant_id), str(shadow_receipt_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_contextual_shadow(row: dict[str, Any]) -> ContextualShadowReceipt:
    pair_scores = tuple(
        ContextualPairScore.model_validate_json(json.dumps(item))
        for item in row["pair_scores_json"]
    )
    if row["pair_score_count"] != len(pair_scores):
        raise RuntimeError("stored contextual pair-score count is inconsistent")
    exact = ShadowResolutionDecision.model_validate_json(json.dumps(row["exact_decision_json"]))
    candidate = ShadowResolutionDecision.model_validate_json(
        json.dumps(row["candidate_decision_json"])
    )
    contextual = ShadowResolutionDecision.model_validate_json(
        json.dumps(row["contextual_decision_json"])
    )
    principal = PrincipalContext(
        tenant_id=TenantId(row["tenant_id"]),
        principal_id=PrincipalId(row["principal_id"]),
        compartments=frozenset(row["principal_compartments"]),
        policy_version=row["access_policy_version"],
    )
    request = RecordContextualShadowRequest(
        tenant_id=TenantId(row["tenant_id"]),
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        scorer_id=row["scorer_id"],
        scorer_version=row["scorer_version"],
        scorer_configuration_digest=row["scorer_configuration_digest"],
        calibration_id=row["calibration_id"],
        calibration_version=row["calibration_version"],
        calibration_digest=row["calibration_digest"],
        policy_id=row["policy_id"],
        policy_version=row["policy_version"],
        policy_digest=row["policy_digest"],
        pair_scores=pair_scores,
        exact_decision=exact,
        candidate_decision=candidate,
        contextual_decision=contextual,
        principal=principal,
    )
    if contextual_shadow_request_digest(request) != row["request_digest"]:
        raise RuntimeError("stored contextual shadow request does not match its digest")
    return ContextualShadowReceipt(
        shadow_receipt_id=ContextualShadowReceiptId(row["shadow_receipt_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        extraction_id=ExtractionId(row["extraction_id"]),
        observation_id=MentionObservationId(row["observation_id"]),
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        candidate_set_digest=row["candidate_set_digest"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        scorer_id=row["scorer_id"],
        scorer_version=row["scorer_version"],
        scorer_configuration_digest=row["scorer_configuration_digest"],
        calibration_id=row["calibration_id"],
        calibration_version=row["calibration_version"],
        calibration_digest=row["calibration_digest"],
        policy_id=row["policy_id"],
        policy_version=row["policy_version"],
        policy_digest=row["policy_digest"],
        pair_scores=pair_scores,
        exact_decision=exact,
        candidate_decision=candidate,
        contextual_decision=contextual,
        principal_id=principal.principal_id,
        principal_compartments=principal.compartments,
        access_policy_version=principal.policy_version,
        recorded_at=row["recorded_at"],
    )


def _load_review_case_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.review_cases
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_review_case_row(
    cursor: Any,
    tenant_id: TenantId,
    review_case_id: ReviewCaseId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.review_cases
        WHERE tenant_id = %s AND review_case_id = %s
        """,
        (str(tenant_id), str(review_case_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_review_case(row: dict[str, Any]) -> ReviewCase:
    return ReviewCase(
        review_case_id=ReviewCaseId(row["review_case_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        candidate_set_digest=row["candidate_set_digest"],
        evidence_id=EvidenceId(row["evidence_id"]),
        extraction_id=ExtractionId(row["extraction_id"]),
        observation_id=MentionObservationId(row["observation_id"]),
        object_registry_version=row["object_registry_version"],
        binding_cutoff=row["binding_cutoff"],
        expected_current_binding_id=row["expected_current_binding_id"],
        command_id=row["command_id"],
        open_request_digest=row["open_request_digest"],
        request_digest=row["request_digest"],
        opened_by=PrincipalId(row["opened_by"]),
        opened_at=row["opened_at"],
    )


def _load_review_decision_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT decision.*, review_case.evidence_id
        FROM entity_resolution.review_decisions AS decision
        JOIN entity_resolution.review_cases AS review_case
          ON review_case.tenant_id = decision.tenant_id
         AND review_case.review_case_id = decision.review_case_id
        WHERE decision.tenant_id = %s AND decision.command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_review_decision_row(
    cursor: Any,
    tenant_id: TenantId,
    review_decision_id: ReviewDecisionId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT decision.*, review_case.evidence_id
        FROM entity_resolution.review_decisions AS decision
        JOIN entity_resolution.review_cases AS review_case
          ON review_case.tenant_id = decision.tenant_id
         AND review_case.review_case_id = decision.review_case_id
        WHERE decision.tenant_id = %s AND decision.review_decision_id = %s
        """,
        (str(tenant_id), str(review_decision_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_review_decision(row: dict[str, Any]) -> ReviewDecision:
    return ReviewDecision(
        review_decision_id=ReviewDecisionId(row["review_decision_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        review_case_id=ReviewCaseId(row["review_case_id"]),
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        candidate_set_digest=row["candidate_set_digest"],
        disposition=ReviewDisposition(row["disposition"]),
        selected_object_id=(
            None if row["selected_object_id"] is None else ObjectId(row["selected_object_id"])
        ),
        selected_provisional_identity_id=(
            None
            if row["selected_provisional_identity_id"] is None
            else ProvisionalIdentityId(row["selected_provisional_identity_id"])
        ),
        alias_value=row["alias_value"],
        reviewer_note=row["reviewer_note"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        reviewed_by=PrincipalId(row["reviewed_by"]),
        reviewed_at=row["reviewed_at"],
    )


def _load_review_effect_row(
    cursor: Any,
    tenant_id: TenantId,
    review_decision_id: ReviewDecisionId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.review_effects
        WHERE tenant_id = %s AND review_decision_id = %s
        """,
        (str(tenant_id), str(review_decision_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_review_effect(row: dict[str, Any]) -> ReviewEffect:
    result_json = row["object_result_json"]
    object_result = (
        None
        if result_json is None
        else _OBJECT_RESULT_ADAPTER.validate_json(json.dumps(result_json))
    )
    return ReviewEffect(
        review_effect_id=ReviewEffectId(row["review_effect_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        review_decision_id=ReviewDecisionId(row["review_decision_id"]),
        effect_kind=ReviewEffectKind(row["effect_kind"]),
        object_command_id=row["object_command_id"],
        object_result=object_result,
        request_digest=row["request_digest"],
        recorded_at=row["recorded_at"],
    )


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
