from fyralis.entity_resolution.api import ExtractionReader
from fyralis.entity_resolution.errors import EvidenceNotAccessible
from fyralis.entity_resolution.types import BindMentionObservationRequest
from fyralis.objects import (
    BindEvidenceRequest,
    BindingExplanationInput,
    BindingMutationResult,
    EvidenceObjectBinder,
)


class ExactBindingService:
    """Binds one trusted persisted observation through the exact Object Registry path."""

    def __init__(
        self,
        extraction_reader: ExtractionReader,
        object_binder: EvidenceObjectBinder,
    ) -> None:
        self._extraction_reader = extraction_reader
        self._object_binder = object_binder

    def bind(
        self,
        request: BindMentionObservationRequest,
        command_id: str,
    ) -> BindingMutationResult:
        observation = self._extraction_reader.get_observation(
            request.tenant_id,
            request.observation_id,
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible(
                "mention observation is absent or its Evidence is not visible"
            )
        receipt = self._extraction_reader.get_extraction(
            request.tenant_id,
            observation.extraction_id,
            request.principal,
        )
        if receipt is None or all(
            item.observation_id != observation.observation_id for item in receipt.observations
        ):
            raise EvidenceNotAccessible("mention observation receipt is absent or not visible")
        return self._object_binder.bind(
            BindEvidenceRequest(
                tenant_id=request.tenant_id,
                evidence_id=observation.evidence_id,
                mention=observation.mention,
                resolver_version=request.resolver_version,
                principal=request.principal,
                source_reference=observation.native_reference,
                expected_current_binding_id=request.expected_current_binding_id,
                explanation=BindingExplanationInput(
                    mention_observation_id=str(observation.observation_id),
                    extraction_id=str(observation.extraction_id),
                    extractor_id=observation.extractor_id,
                    extractor_version=observation.extractor_version,
                    normalizer_version=receipt.source_profile.normalizer_version,
                    source_profile_digest=observation.source_profile_digest,
                    resolver_configuration_digest=request.resolver_configuration_digest,
                ),
                allowed_object_kinds=observation.candidate_kinds,
            ),
            command_id,
        )
