import re

from fyralis.entity_resolution.api import (
    CandidateSetReader,
    ContextualShadowStore,
    ExtractionReader,
    ProvisionalIdentityStore,
)
from fyralis.entity_resolution.contextual import (
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    contextual_calibration_digest,
    contextual_policy_digest,
    contextual_scorer_configuration_digest,
)
from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    ProvisionalFormationRejected,
    ProvisionalTransitionConflict,
)
from fyralis.entity_resolution.extraction import (
    TENANT_IDENTITY_SOURCE_INSTANCE,
    TENANT_SCOPED_IDENTITY_NAMESPACES,
)
from fyralis.entity_resolution.payload import provisional_formation_policy_digest
from fyralis.entity_resolution.qualified_contextual import QUALIFIED_CONTEXTUAL_ACTIVATION
from fyralis.entity_resolution.types import (
    ContextualShadowReceipt,
    ExtractionMethod,
    FormProvisionalIdentityRequest,
    MentionObservation,
    ObserveProvisionalIdentityRequest,
    ProvisionalCandidateSearchResult,
    ProvisionalFormationPolicy,
    ProvisionalFormationRule,
    ProvisionalIdentity,
    ProvisionalIdentityId,
    ProvisionalIdentityStatus,
    ProvisionalMutationResult,
    ProvisionalObservationResult,
    RecordProvisionalIdentityRequest,
    RecordProvisionalObservationRequest,
    RecordProvisionalTransitionRequest,
    SearchProvisionalIdentitiesRequest,
    ShadowResolutionDisposition,
    TransitionProvisionalIdentityRequest,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.objects import ObjectKind, normalize_alias

_PERSON_NAME_TOKEN = re.compile(r"(?:[^\W\d_](?:[^\W\d_'-]*['-]?)*|[^\W\d_]\.)", re.UNICODE)
_QUALIFICATION_DIGEST = QUALIFIED_CONTEXTUAL_ACTIVATION.rules[0].qualification_digest

QUALIFIED_PROVISIONAL_FORMATION_POLICY = ProvisionalFormationPolicy(
    policy_id="provider-free-provisional-formation",
    policy_version="1",
    qualification_digest=_QUALIFICATION_DIGEST,
    scorer_id="fyralis-interpretable-pair",
    scorer_version="2",
    scorer_configuration_digest=contextual_scorer_configuration_digest("2"),
    calibration_id=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_id,
    calibration_version=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_version,
    calibration_digest=contextual_calibration_digest(QUALIFIED_CONTEXTUAL_CALIBRATION),
    contextual_policy_id=QUALIFIED_CONTEXTUAL_POLICY.policy_id,
    contextual_policy_version=QUALIFIED_CONTEXTUAL_POLICY.policy_version,
    contextual_policy_digest=contextual_policy_digest(QUALIFIED_CONTEXTUAL_POLICY),
    rules=(
        ProvisionalFormationRule(
            source_profile_id="generic-document",
            object_kind=ObjectKind.PERSON,
            allowed_extraction_methods=(ExtractionMethod.GENERIC,),
            name_validator_id="english-person-name-v1",
            minimum_name_characters=5,
            maximum_name_characters=80,
            maximum_candidate_probability_ppm=199_999,
        ),
    ),
)

QUALIFIED_ZERO_SEED_PROVISIONAL_FORMATION_POLICY = ProvisionalFormationPolicy(
    policy_id="provider-free-provisional-formation",
    policy_version="3",
    qualification_digest=_QUALIFICATION_DIGEST,
    scorer_id="fyralis-interpretable-pair",
    scorer_version="2",
    scorer_configuration_digest=contextual_scorer_configuration_digest("2"),
    calibration_id=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_id,
    calibration_version=QUALIFIED_CONTEXTUAL_CALIBRATION.calibration_version,
    calibration_digest=contextual_calibration_digest(QUALIFIED_CONTEXTUAL_CALIBRATION),
    contextual_policy_id=QUALIFIED_CONTEXTUAL_POLICY.policy_id,
    contextual_policy_version=QUALIFIED_CONTEXTUAL_POLICY.policy_version,
    contextual_policy_digest=contextual_policy_digest(QUALIFIED_CONTEXTUAL_POLICY),
    rules=tuple(
        sorted(
            (
                *QUALIFIED_PROVISIONAL_FORMATION_POLICY.rules,
                ProvisionalFormationRule(
                    source_profile_id="generic-document",
                    object_kind=ObjectKind.PROJECT,
                    allowed_extraction_methods=(ExtractionMethod.GENERIC,),
                    name_validator_id="generic-entity-name-v1",
                    minimum_name_characters=2,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
                ProvisionalFormationRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PERSON,
                    allowed_extraction_methods=(ExtractionMethod.SOURCE_NATIVE,),
                    name_validator_id="native-identity-v1",
                    minimum_name_characters=1,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
                ProvisionalFormationRule(
                    source_profile_id="github-identity",
                    object_kind=ObjectKind.PROJECT,
                    allowed_extraction_methods=(ExtractionMethod.SOURCE_NATIVE,),
                    name_validator_id="native-identity-v1",
                    minimum_name_characters=1,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
                ProvisionalFormationRule(
                    source_profile_id="jira-project",
                    object_kind=ObjectKind.PROJECT,
                    allowed_extraction_methods=(ExtractionMethod.SOURCE_NATIVE,),
                    name_validator_id="native-identity-v1",
                    minimum_name_characters=1,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
                ProvisionalFormationRule(
                    source_profile_id="slack-user",
                    object_kind=ObjectKind.PERSON,
                    allowed_extraction_methods=(ExtractionMethod.SOURCE_NATIVE,),
                    name_validator_id="native-identity-v1",
                    minimum_name_characters=1,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
                ProvisionalFormationRule(
                    source_profile_id="slack-user",
                    object_kind=ObjectKind.PROJECT,
                    allowed_extraction_methods=(ExtractionMethod.GENERIC,),
                    name_validator_id="generic-entity-name-v1",
                    minimum_name_characters=2,
                    maximum_name_characters=120,
                    maximum_candidate_probability_ppm=199_999,
                ),
            ),
            key=lambda item: (item.source_profile_id, item.object_kind.value),
        )
    ),
)


class ProvisionalIdentityService:
    """Forms and maintains noncanonical identity records after the ER1-ER5 gates."""

    def __init__(
        self,
        shadow_reader: ContextualShadowStore,
        candidate_reader: CandidateSetReader,
        extraction_reader: ExtractionReader,
        evidence_reader: EvidenceReader,
        store: ProvisionalIdentityStore,
        *,
        policy: ProvisionalFormationPolicy = QUALIFIED_PROVISIONAL_FORMATION_POLICY,
    ) -> None:
        self._shadow_reader = shadow_reader
        self._candidate_reader = candidate_reader
        self._extraction_reader = extraction_reader
        self._evidence_reader = evidence_reader
        self._store = store
        self._policy = policy
        self._policy_digest = provisional_formation_policy_digest(policy)

    def form(
        self,
        request: FormProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult:
        shadow = self._shadow_reader.get_contextual_shadow(
            request.tenant_id,
            request.shadow_receipt_id,
            request.principal,
        )
        if shadow is None:
            raise ProvisionalFormationRejected(
                "shadow receipt is absent or its Evidence is not visible"
            )
        candidate_set = self._candidate_reader.get_candidate_set(
            request.tenant_id,
            shadow.candidate_set_id,
            request.principal,
        )
        observation = self._extraction_reader.get_observation(
            request.tenant_id,
            str(shadow.observation_id),
            request.principal,
        )
        extraction = self._extraction_reader.get_extraction(
            request.tenant_id,
            shadow.extraction_id,
            request.principal,
        )
        if candidate_set is None or observation is None or extraction is None:
            raise ProvisionalFormationRejected("provisional formation lineage is not visible")
        if observation not in extraction.observations:
            raise ProvisionalFormationRejected("observation is not in its extraction receipt")
        evidence = self._evidence_reader.get(
            request.tenant_id,
            observation.evidence_id,
            request.principal,
        )
        if evidence is None:
            raise ProvisionalFormationRejected("originating Evidence is not visible")
        if (
            observation.mention.end > len(evidence.candidate.content)
            or evidence.candidate.content[
                observation.mention.start : observation.mention.end
            ]
            != observation.mention.text
        ):
            raise ProvisionalFormationRejected(
                "provisional mention does not match canonical Evidence"
            )
        if (
            shadow.candidate_set_digest != candidate_set.candidate_set_digest
            or shadow.evidence_id != candidate_set.evidence_id
            or shadow.extraction_id != candidate_set.extraction_id
            or shadow.observation_id != candidate_set.observation_id
            or observation.observation_id != candidate_set.observation_id
        ):
            raise ProvisionalFormationRejected("provisional receipts do not form one frozen chain")
        if len(observation.candidate_kinds) != 1:
            raise ProvisionalFormationRejected(
                "provisional formation requires one constrained Object kind"
            )
        candidate_kind = observation.candidate_kinds[0]
        rule = self._rule(observation.source_profile_id, candidate_kind)
        self._validate_artifacts(shadow)
        if observation.extraction_method not in rule.allowed_extraction_methods:
            raise ProvisionalFormationRejected(
                "mention extraction method is not eligible for provisional formation"
            )
        if shadow.exact_decision.disposition != ShadowResolutionDisposition.UNRESOLVED:
            raise ProvisionalFormationRejected("an exact candidate prevents provisional formation")
        if (
            shadow.contextual_decision.disposition
            != ShadowResolutionDisposition.UNRESOLVED
            and not _has_verified_tenant_identity(observation)
        ):
            raise ProvisionalFormationRejected(
                "review, rejection or contextual-link outcomes cannot form a provisional"
            )
        if candidate_set.object_scan_truncated:
            raise ProvisionalFormationRejected(
                "a truncated Object snapshot cannot prove an unknown identity"
            )
        if candidate_set.hard_conflicts or any(
            item.hard_conflicts for item in candidate_set.candidates
        ):
            raise ProvisionalFormationRejected(
                "hard-conflicted identity evidence cannot form a provisional"
            )
        if any(
            item.match_probability_ppm > rule.maximum_candidate_probability_ppm
            for item in shadow.pair_scores
        ):
            raise ProvisionalFormationRejected(
                "a candidate above the provisional threshold requires review"
            )
        proposed_name = _proposed_name(observation, rule)
        self._validate_name(proposed_name, rule)
        return self._store.record_provisional_identity(
            RecordProvisionalIdentityRequest(
                tenant_id=request.tenant_id,
                shadow_receipt_id=shadow.shadow_receipt_id,
                candidate_set_id=candidate_set.candidate_set_id,
                candidate_set_digest=candidate_set.candidate_set_digest,
                evidence_id=observation.evidence_id,
                extraction_id=observation.extraction_id,
                observation_id=observation.observation_id,
                candidate_kind=candidate_kind,
                proposed_name=proposed_name,
                normalized_name=normalize_alias(proposed_name),
                source_profile_id=observation.source_profile_id,
                source_profile_version=observation.source_profile_version,
                source_profile_digest=observation.source_profile_digest,
                formation_policy_id=self._policy.policy_id,
                formation_policy_version=self._policy.policy_version,
                formation_policy_digest=self._policy_digest,
                qualification_digest=self._policy.qualification_digest,
                origin_independence_key=(
                    f"{evidence.candidate.source_instance_id}:"
                    f"{evidence.candidate.source_item_key}"
                ),
                principal=request.principal,
            ),
            command_id,
        )

    def observe(
        self,
        request: ObserveProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalObservationResult:
        provisional = self._store.get_provisional_identity(
            request.tenant_id,
            request.provisional_identity_id,
            request.principal,
        )
        if provisional is None:
            raise EvidenceNotAccessible(
                "provisional identity is absent or its origin Evidence is not visible"
            )
        observation = self._extraction_reader.get_observation(
            request.tenant_id,
            str(request.observation_id),
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible(
                "supporting observation is absent or its Evidence is not visible"
            )
        extraction = self._extraction_reader.get_extraction(
            request.tenant_id,
            observation.extraction_id,
            request.principal,
        )
        evidence = self._evidence_reader.get(
            request.tenant_id,
            observation.evidence_id,
            request.principal,
        )
        if extraction is None or observation not in extraction.observations or evidence is None:
            raise EvidenceNotAccessible("supporting observation lineage is not visible")
        if observation.candidate_kinds != (provisional.candidate_kind,):
            raise ProvisionalFormationRejected("supporting observation kind differs")
        rule = self._rule(observation.source_profile_id, provisional.candidate_kind)
        if observation.extraction_method not in rule.allowed_extraction_methods:
            raise ProvisionalFormationRejected(
                "supporting observation method is not provisionally qualified"
            )
        proposed_name = _proposed_name(observation, rule)
        adjudicated_alias = request.ambiguity_case_id is not None
        if normalize_alias(proposed_name) != provisional.normalized_name and not adjudicated_alias:
            raise ProvisionalFormationRejected("supporting observation name differs")
        record_request = RecordProvisionalObservationRequest(
            tenant_id=request.tenant_id,
            provisional_identity_id=request.provisional_identity_id,
            observation_id=observation.observation_id,
            evidence_id=observation.evidence_id,
            extraction_id=observation.extraction_id,
            independence_key=(
                f"{evidence.candidate.source_instance_id}:"
                f"{evidence.candidate.source_item_key}"
            ),
            ambiguity_case_id=request.ambiguity_case_id,
            ambiguity_attempt_id=request.ambiguity_attempt_id,
            principal=request.principal,
        )
        replay = self._store.provisional_observation_result_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            return self._store.record_provisional_observation(record_request, command_id)
        if provisional.status != ProvisionalIdentityStatus.OPEN:
            raise ProvisionalTransitionConflict("provisional identity is not open")
        matches = self.search(
            SearchProvisionalIdentitiesRequest(
                tenant_id=request.tenant_id,
                query=proposed_name,
                candidate_kinds=(provisional.candidate_kind,),
                principal=request.principal,
                limit=2,
            )
        )
        if not adjudicated_alias and (
            matches.truncated
            or len(matches.candidates) != 1
            or matches.candidates[0].provisional_identity_id
            != request.provisional_identity_id
        ):
            raise ProvisionalFormationRejected(
                "provisional support requires one unambiguous local identity"
            )
        return self._store.record_provisional_observation(record_request, command_id)

    def transition(
        self,
        request: TransitionProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult:
        return self._store.transition_provisional_identity(
            RecordProvisionalTransitionRequest(
                tenant_id=request.tenant_id,
                provisional_identity_id=request.provisional_identity_id,
                target_status=request.target_status,
                expected_current_decision_id=request.expected_current_decision_id,
                reason=request.reason,
                principal=request.principal,
            ),
            command_id,
        )

    def search(
        self,
        request: SearchProvisionalIdentitiesRequest,
    ) -> ProvisionalCandidateSearchResult:
        return self._store.search_provisional_identities(request)

    def get(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> ProvisionalIdentity | None:
        return self._store.get_provisional_identity(
            tenant_id,
            provisional_identity_id,
            principal,
        )

    def _open_provisional(
        self,
        request: ObserveProvisionalIdentityRequest | TransitionProvisionalIdentityRequest,
    ) -> ProvisionalIdentity:
        provisional = self._store.get_provisional_identity(
            request.tenant_id,
            request.provisional_identity_id,
            request.principal,
        )
        if provisional is None:
            raise EvidenceNotAccessible(
                "provisional identity is absent or its origin Evidence is not visible"
            )
        if provisional.status != ProvisionalIdentityStatus.OPEN:
            raise ProvisionalTransitionConflict("provisional identity is not open")
        return provisional

    def _rule(self, source_profile_id: str, object_kind: ObjectKind) -> ProvisionalFormationRule:
        matches = tuple(
            item
            for item in self._policy.rules
            if item.source_profile_id == source_profile_id and item.object_kind == object_kind
        )
        if len(matches) != 1:
            raise ProvisionalFormationRejected(
                "provisional formation is not enabled for this source profile and Object kind"
            )
        return matches[0]

    def _validate_artifacts(self, shadow: ContextualShadowReceipt) -> None:
        expected = (
            self._policy.scorer_id,
            self._policy.scorer_version,
            self._policy.scorer_configuration_digest,
            self._policy.calibration_id,
            self._policy.calibration_version,
            self._policy.calibration_digest,
            self._policy.contextual_policy_id,
            self._policy.contextual_policy_version,
            self._policy.contextual_policy_digest,
        )
        actual = (
            shadow.scorer_id,
            shadow.scorer_version,
            shadow.scorer_configuration_digest,
            shadow.calibration_id,
            shadow.calibration_version,
            shadow.calibration_digest,
            shadow.policy_id,
            shadow.policy_version,
            shadow.policy_digest,
        )
        if actual != expected:
            raise ProvisionalFormationRejected(
                "shadow scorer, calibration or policy is not formation-qualified"
            )

    @staticmethod
    def _validate_name(name: str, rule: ProvisionalFormationRule) -> None:
        if not rule.minimum_name_characters <= len(name) <= rule.maximum_name_characters:
            raise ProvisionalFormationRejected("proposed name is outside the qualified length")
        if rule.name_validator_id == "native-identity-v1":
            return
        if rule.name_validator_id == "generic-entity-name-v1":
            if any(character.isalpha() for character in name):
                return
            raise ProvisionalFormationRejected(
                "unknown free-form entity name must contain a letter"
            )
        tokens = name.split()
        if (
            rule.name_validator_id != "english-person-name-v1"
            or not 2 <= len(tokens) <= 4
            or any(_PERSON_NAME_TOKEN.fullmatch(token) is None for token in tokens)
        ):
            raise ProvisionalFormationRejected(
                "unknown free-form phrase is not a qualified provisional person name"
            )


def _has_verified_tenant_identity(observation: MentionObservation) -> bool:
    reference = observation.native_reference
    return bool(
        reference is not None
        and reference.source_instance_id == TENANT_IDENTITY_SOURCE_INSTANCE
        and reference.namespace in TENANT_SCOPED_IDENTITY_NAMESPACES
    )


def _proposed_name(
    observation: MentionObservation,
    rule: ProvisionalFormationRule,
) -> str:
    if rule.name_validator_id != "native-identity-v1":
        return observation.mention.text.strip()
    if observation.native_reference is None or observation.source_rule_id is None:
        raise ProvisionalFormationRejected(
            "native provisional formation requires its verified source identity"
        )
    return (
        f"{observation.source_profile_id}:"
        f"{observation.native_reference.namespace}:"
        f"{observation.native_reference.value}"
    )
