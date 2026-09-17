from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import TypeAdapter, ValidationError

from fyralis.entity_resolution.api import ExtractionWriter, GenericMentionExtractor
from fyralis.entity_resolution.errors import EvidenceNotAccessible
from fyralis.entity_resolution.profiles import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    SourceIdentityProfileCatalog,
)
from fyralis.entity_resolution.types import (
    ExtractEvidenceRequest,
    ExtractionDiagnostic,
    ExtractionDiagnosticCode,
    ExtractionMethod,
    ExtractionReceipt,
    GenericMentionProposal,
    MentionExtractionResult,
    MentionObservationInput,
    NativeIdentityRule,
    NativeIdentitySyntax,
    RecordExtractionRequest,
    SourceIdentityAnnotation,
    SourceIdentityProfile,
)
from fyralis.evidence import EvidenceCandidate, EvidenceReader, stable_payload_digest
from fyralis.foundation import SourceInstanceId
from fyralis.objects import Mention, ObjectKind, SourceReferenceInput

_MAX_OBSERVATIONS = 256
_MAX_DIAGNOSTICS = 64
_IDENTITY_ANNOTATIONS: TypeAdapter[tuple[SourceIdentityAnnotation, ...]] = TypeAdapter(
    tuple[SourceIdentityAnnotation, ...]
)
_PROPER_SURFACE = re.compile(
    r"(?<![\w@/])(?:[A-Z]\.\s+[A-Z][a-z]+|[A-Z]{2,4}|"
    r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})(?![\w@/])"
)
_INITIAL_SURNAME = re.compile(r"^[A-Z]\.\s+[A-Z][a-z]+$")
_INITIALS = re.compile(r"^[A-Z]{2,4}$")
_NON_ENTITY_SURFACES = frozenset(
    {
        "april",
        "august",
        "december",
        "deployment",
        "february",
        "friday",
        "january",
        "july",
        "june",
        "march",
        "may",
        "monday",
        "november",
        "october",
        "saturday",
        "september",
        "sunday",
        "thursday",
        "tuesday",
        "wednesday",
    }
)
_LEADING_NON_ENTITY_WORDS = frozenset({"a", "an", "the"})
TENANT_IDENTITY_SOURCE_INSTANCE = SourceInstanceId("__tenant_identity__")
TENANT_SCOPED_IDENTITY_NAMESPACES = frozenset(
    {"verified_email", "verified_person_id", "verified_project_id"}
)


class RuleBasedEnglishMentionExtractor:
    """Deterministic provider-free control behind the generic extraction port."""

    @property
    def extractor_id(self) -> str:
        return "fyralis.rule-based-english"

    @property
    def extractor_version(self) -> str:
        return "1"

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        proposals: list[GenericMentionProposal] = []
        for match in _PROPER_SURFACE.finditer(content):
            surface = match.group(0)
            kinds = _generic_kinds(content, match.start(), match.end(), surface)
            if kinds is None:
                continue
            proposals.append(
                GenericMentionProposal(
                    mention=Mention(text=surface, start=match.start(), end=match.end()),
                    candidate_kinds=kinds,
                )
            )
        if len(proposals) > _MAX_OBSERVATIONS:
            raise ValueError("generic extraction exceeds the observation limit")
        return tuple(proposals)


DEFAULT_GENERIC_MENTION_EXTRACTOR = RuleBasedEnglishMentionExtractor()


class MentionExtractionService:
    """Loads visible canonical Evidence, extracts observations, and records one receipt."""

    def __init__(
        self,
        evidence_reader: EvidenceReader,
        extraction_writer: ExtractionWriter,
        *,
        profiles: SourceIdentityProfileCatalog = DEFAULT_SOURCE_IDENTITY_PROFILES,
        generic_extractor: GenericMentionExtractor = DEFAULT_GENERIC_MENTION_EXTRACTOR,
        pipeline_version: str = "entity-extraction-v1",
    ) -> None:
        if not pipeline_version.strip():
            raise ValueError("pipeline_version cannot be blank")
        self._evidence_reader = evidence_reader
        self._extraction_writer = extraction_writer
        self._profiles = profiles
        self._generic_extractor = generic_extractor
        self._pipeline_version = pipeline_version
        self._configuration_digest = _digest(
            {
                "generic_extractor_id": generic_extractor.extractor_id,
                "generic_extractor_version": generic_extractor.extractor_version,
                "pipeline_version": pipeline_version,
                "span_reconciliation_version": "native-first-v1",
            }
        )

    def extract(
        self,
        request: ExtractEvidenceRequest,
        command_id: str,
    ) -> ExtractionReceipt:
        evidence = self._evidence_reader.get(
            request.tenant_id,
            request.evidence_id,
            request.principal,
        )
        if evidence is None:
            raise EvidenceNotAccessible(
                "Evidence is absent or not visible to the extraction Principal"
            )
        profile = self._profiles.get(
            request.source_profile_id,
            request.source_profile_version,
        )
        result = extract_candidate_mentions(
            evidence.candidate,
            profile,
            self._generic_extractor,
            evidence_payload_digest=evidence.stable_payload_digest,
        )
        return self._extraction_writer.record(
            RecordExtractionRequest(
                tenant_id=request.tenant_id,
                evidence_id=request.evidence_id,
                source_profile_id=profile.profile_id,
                source_profile_version=profile.profile_version,
                pipeline_version=self._pipeline_version,
                configuration_digest=self._configuration_digest,
                principal=request.principal,
                observations=result.observations,
                diagnostics=result.diagnostics,
            ),
            command_id,
        )


def extract_candidate_mentions(
    candidate: EvidenceCandidate,
    profile: SourceIdentityProfile,
    generic_extractor: GenericMentionExtractor = DEFAULT_GENERIC_MENTION_EXTRACTOR,
    *,
    evidence_payload_digest: str | None = None,
) -> MentionExtractionResult:
    """Pure extraction control over the exact current EvidenceCandidate contract."""

    payload_digest = evidence_payload_digest or stable_payload_digest(candidate)
    native, diagnostics = _native_observations(candidate, profile, payload_digest)
    generic = tuple(
        MentionObservationInput(
            mention=proposal.mention,
            extraction_method=ExtractionMethod.GENERIC,
            extractor_id=generic_extractor.extractor_id,
            extractor_version=generic_extractor.extractor_version,
            candidate_kinds=proposal.candidate_kinds,
        )
        for proposal in generic_extractor.extract(candidate.content)
    )
    observations, reconciliation_diagnostics = _reconcile(native, generic)
    all_diagnostics: list[ExtractionDiagnostic] = list(diagnostics)
    for diagnostic in reconciliation_diagnostics:
        _append_diagnostic(all_diagnostics, diagnostic)
    if len(observations) > _MAX_OBSERVATIONS:
        raise ValueError("mention extraction exceeds the observation limit")
    return MentionExtractionResult(
        observations=observations,
        diagnostics=tuple(all_diagnostics),
    )


def extract_native_mentions(
    candidate: EvidenceCandidate,
    profile: SourceIdentityProfile,
    *,
    evidence_payload_digest: str | None = None,
) -> MentionExtractionResult:
    """Reconstruct only native observations for a persistence trust check."""

    payload_digest = evidence_payload_digest or stable_payload_digest(candidate)
    native, diagnostics = _native_observations(candidate, profile, payload_digest)
    observations, reconciliation_diagnostics = _reconcile(native, ())
    all_diagnostics: list[ExtractionDiagnostic] = list(diagnostics)
    for diagnostic in reconciliation_diagnostics:
        _append_diagnostic(all_diagnostics, diagnostic)
    return MentionExtractionResult(
        observations=observations,
        diagnostics=tuple(all_diagnostics),
    )


def _native_observations(
    candidate: EvidenceCandidate,
    profile: SourceIdentityProfile,
    payload_digest: str,
) -> tuple[tuple[MentionObservationInput, ...], tuple[ExtractionDiagnostic, ...]]:
    observations: list[MentionObservationInput] = []
    diagnostics: list[ExtractionDiagnostic] = []
    attributes = dict(candidate.attributes)
    parsed_attributes: dict[str, tuple[SourceIdentityAnnotation, ...] | None] = {}
    for rule in profile.native_rules:
        if rule.syntax == NativeIdentitySyntax.TOKEN_PATTERN:
            observations.extend(_token_observations(candidate, rule, profile, payload_digest))
            continue
        raw_annotations = attributes.get(rule.selector)
        if raw_annotations is None:
            continue
        if rule.selector not in parsed_attributes:
            try:
                validated_annotations = _IDENTITY_ANNOTATIONS.validate_json(raw_annotations)
                if len(validated_annotations) > 128:
                    raise ValueError("too many source identity annotations")
                parsed_attributes[rule.selector] = validated_annotations
            except (ValidationError, ValueError):
                parsed_attributes[rule.selector] = None
                _append_diagnostic(
                    diagnostics,
                    ExtractionDiagnostic(
                        code=ExtractionDiagnosticCode.MALFORMED_NATIVE_ANNOTATIONS,
                        source_rule_id=rule.rule_id,
                    ),
                )
        cached_annotations = parsed_attributes[rule.selector]
        if cached_annotations is None:
            continue
        for annotation in cached_annotations:
            if annotation.namespace != rule.namespace:
                continue
            if (
                annotation.end > len(candidate.content)
                or candidate.content[annotation.start : annotation.end] != annotation.surface
            ):
                _append_diagnostic(
                    diagnostics,
                    ExtractionDiagnostic(
                        code=ExtractionDiagnosticCode.NATIVE_ANNOTATION_SPAN_REJECTED,
                        source_rule_id=rule.rule_id,
                        start=annotation.start,
                        end=annotation.end,
                    ),
                )
                continue
            observations.append(
                _native_observation(
                    candidate,
                    profile,
                    rule,
                    annotation.surface,
                    annotation.start,
                    annotation.end,
                    annotation.value,
                    payload_digest,
                )
            )
    return tuple(observations), tuple(diagnostics)


def _token_observations(
    candidate: EvidenceCandidate,
    rule: NativeIdentityRule,
    profile: SourceIdentityProfile,
    payload_digest: str,
) -> tuple[MentionObservationInput, ...]:
    pattern = re.compile(rule.selector)
    return tuple(
        _native_observation(
            candidate,
            profile,
            rule,
            match.group(0),
            match.start(),
            match.end(),
            match.group("value"),
            payload_digest,
        )
        for match in pattern.finditer(candidate.content)
    )


def _native_observation(
    candidate: EvidenceCandidate,
    profile: SourceIdentityProfile,
    rule: NativeIdentityRule,
    surface: str,
    start: int,
    end: int,
    value: str,
    payload_digest: str,
) -> MentionObservationInput:
    tenant_scoped = rule.namespace in TENANT_SCOPED_IDENTITY_NAMESPACES
    normalized_value = value.strip().casefold() if rule.namespace == "verified_email" else value
    annotation_digest = _digest(
        {
            "end": end,
            "evidence_payload_digest": payload_digest,
            "namespace": rule.namespace,
            "rule_id": rule.rule_id,
            "start": start,
            "surface": surface,
            "value": normalized_value,
        }
    )
    return MentionObservationInput(
        mention=Mention(text=surface, start=start, end=end),
        extraction_method=ExtractionMethod.SOURCE_NATIVE,
        extractor_id=profile.parser_id,
        extractor_version=profile.parser_version,
        candidate_kinds=rule.allowed_kinds,
        native_reference=SourceReferenceInput(
            source_instance_id=(
                TENANT_IDENTITY_SOURCE_INSTANCE
                if tenant_scoped
                else candidate.source_instance_id
            ),
            namespace=rule.namespace,
            value=normalized_value,
        ),
        source_rule_id=rule.rule_id,
        source_annotation_digest=annotation_digest,
    )


def _reconcile(
    native: tuple[MentionObservationInput, ...],
    generic: tuple[MentionObservationInput, ...],
) -> tuple[tuple[MentionObservationInput, ...], tuple[ExtractionDiagnostic, ...]]:
    selected: list[MentionObservationInput] = []
    diagnostics: list[ExtractionDiagnostic] = []
    tenant_scoped_spans = {
        observation.mention
        for observation in native
        if observation.native_reference is not None
        and observation.native_reference.source_instance_id
        == TENANT_IDENTITY_SOURCE_INSTANCE
    }
    for observation in sorted(native, key=_observation_order):
        if (
            observation.mention in tenant_scoped_spans
            and observation.native_reference is not None
            and observation.native_reference.source_instance_id
            != TENANT_IDENTITY_SOURCE_INSTANCE
        ):
            _append_diagnostic(
                diagnostics,
                _span_diagnostic(
                    ExtractionDiagnosticCode.DUPLICATE_OBSERVATION_DROPPED,
                    observation,
                ),
            )
            continue
        duplicate = next(
            (
                current
                for current in selected
                if current.mention == observation.mention
                and current.native_reference == observation.native_reference
            ),
            None,
        )
        if duplicate is not None:
            _append_diagnostic(
                diagnostics,
                _span_diagnostic(
                    ExtractionDiagnosticCode.DUPLICATE_OBSERVATION_DROPPED,
                    observation,
                ),
            )
            continue
        if any(_overlaps(current.mention, observation.mention) for current in selected):
            _append_diagnostic(
                diagnostics,
                _span_diagnostic(
                    ExtractionDiagnosticCode.OVERLAPPING_NATIVE_PRESERVED,
                    observation,
                ),
            )
        selected.append(observation)

    for observation in sorted(generic, key=_observation_order):
        if any(_overlaps(current.mention, observation.mention) for current in selected):
            _append_diagnostic(
                diagnostics,
                _span_diagnostic(
                    ExtractionDiagnosticCode.OVERLAPPING_GENERIC_DROPPED,
                    observation,
                ),
            )
            continue
        selected.append(observation)
    return tuple(sorted(selected, key=_observation_order)), tuple(diagnostics)


def _observation_order(observation: MentionObservationInput) -> tuple[Any, ...]:
    reference = observation.native_reference
    return (
        observation.mention.start,
        -(observation.mention.end - observation.mention.start),
        0 if observation.extraction_method == ExtractionMethod.SOURCE_NATIVE else 1,
        observation.source_rule_id or "",
        "" if reference is None else reference.namespace,
        "" if reference is None else reference.value,
        observation.extractor_id,
    )


def _overlaps(left: Mention, right: Mention) -> bool:
    return left.start < right.end and right.start < left.end


def _span_diagnostic(
    code: ExtractionDiagnosticCode,
    observation: MentionObservationInput,
) -> ExtractionDiagnostic:
    return ExtractionDiagnostic(
        code=code,
        source_rule_id=observation.source_rule_id,
        start=observation.mention.start,
        end=observation.mention.end,
    )


def _append_diagnostic(
    diagnostics: list[ExtractionDiagnostic],
    diagnostic: ExtractionDiagnostic,
) -> None:
    if len(diagnostics) < _MAX_DIAGNOSTICS:
        diagnostics.append(diagnostic)


def _generic_kinds(
    content: str,
    start: int,
    end: int,
    surface: str,
) -> tuple[ObjectKind, ...] | None:
    words = surface.casefold().split()
    if surface.casefold() in _NON_ENTITY_SURFACES or words[0] in _LEADING_NON_ENTITY_WORDS:
        return None
    before = content[:start].rstrip().casefold()
    after = content[end:].lstrip().casefold()
    if _INITIAL_SURNAME.fullmatch(surface) or _INITIALS.fullmatch(surface):
        return (ObjectKind.PERSON,)
    if after.startswith(("approved", "joined", "signed off")):
        return (ObjectKind.PERSON,)
    if before.endswith(("approved", "approved the", "assigned to")):
        return (ObjectKind.PROJECT,)
    if after.startswith("is unavailable"):
        return (ObjectKind.PROJECT, ObjectKind.SYSTEM)
    if after.startswith(("is active", "is blocked")):
        return (ObjectKind.PROJECT,)
    if after.startswith("is delayed"):
        if words[-1] in {"initiative", "platform", "program", "project"}:
            return (ObjectKind.PROJECT,)
        return (ObjectKind.PROJECT, ObjectKind.SYSTEM)
    return (
        ObjectKind.DOCUMENT,
        ObjectKind.ORGANIZATION,
        ObjectKind.OTHER,
        ObjectKind.PERSON,
        ObjectKind.PROJECT,
        ObjectKind.SYSTEM,
    )


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
