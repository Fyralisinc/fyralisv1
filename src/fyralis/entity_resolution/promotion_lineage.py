from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError, field_validator

from fyralis.evidence import Evidence
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1, max_length=256)]
LineageToken = Annotated[
    str,
    Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$"),
]
MAX_LINEAGE_BYTES = 4_096
CONSERVATIVE_FALLBACK_FAMILY = "unverified-origin"


class SourceEvidenceProfile(Contract):
    profile_id: NonEmpty
    profile_version: Annotated[int, Field(ge=1)]
    source_type: NonEmpty
    source_family_id: LineageToken
    trusted_lineage_selector: NonEmpty | None = None
    reliability_class_id: LineageToken
    maximum_positive_micro_nats: Annotated[int, Field(ge=0, le=1_000_000_000_000)]


class EvidenceLineageV1(Contract):
    schema_version: Literal[1]
    upstream_root_id: LineageToken
    upstream_source_type: LineageToken
    automation_ancestry: Annotated[tuple[LineageToken, ...], Field(max_length=16)] = ()

    @field_validator("automation_ancestry")
    @classmethod
    def unique_ancestry(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("lineage automation ancestry must be unique")
        return value


class PromotionLineage(Contract):
    independence_root_id: NonEmpty
    source_family_id: LineageToken
    trusted: bool
    lineage_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    profile_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class PromotionLineageError(ValueError):
    pass


class SourceEvidenceProfileCatalog:
    def __init__(
        self,
        profiles: tuple[SourceEvidenceProfile, ...],
        *,
        allow_unknown_source_types: bool = True,
    ) -> None:
        by_identity: dict[tuple[str, int], SourceEvidenceProfile] = {}
        by_source_type: dict[str, list[SourceEvidenceProfile]] = defaultdict(list)
        for profile in profiles:
            identity = (profile.profile_id, profile.profile_version)
            previous = by_identity.setdefault(identity, profile)
            if previous != profile:
                raise ValueError("source evidence profile identity has conflicting definitions")
            by_source_type[profile.source_type].append(profile)
        self._profiles = tuple(
            sorted(by_identity.values(), key=lambda item: (item.profile_id, item.profile_version))
        )
        self._by_source_type = {
            source_type: tuple(
                sorted(items, key=lambda item: (item.profile_version, item.profile_id))
            )
            for source_type, items in by_source_type.items()
        }
        self._allow_unknown = allow_unknown_source_types

    @property
    def profiles(self) -> tuple[SourceEvidenceProfile, ...]:
        return self._profiles

    @property
    def digest(self) -> str:
        return _digest([profile.model_dump(mode="json") for profile in self._profiles])

    def select_for_source_type(self, source_type: str) -> SourceEvidenceProfile:
        profiles = self._by_source_type.get(source_type, ())
        if profiles:
            return profiles[-1]
        if not self._allow_unknown:
            raise PromotionLineageError(f"no source evidence profile for {source_type}")
        source_digest = hashlib.sha256(source_type.encode("utf-8")).hexdigest()[:24]
        return SourceEvidenceProfile(
            profile_id=f"conservative-unknown-{source_digest}",
            profile_version=1,
            source_type=source_type,
            source_family_id=CONSERVATIVE_FALLBACK_FAMILY,
            reliability_class_id="unknown",
            maximum_positive_micro_nats=0,
        )


class PromotionLineageResolver:
    def __init__(self, profiles: SourceEvidenceProfileCatalog) -> None:
        self._profiles = profiles

    def resolve(self, evidence: Evidence, source_type: str) -> PromotionLineage:
        profile = self._profiles.select_for_source_type(source_type)
        profile_digest = _digest(profile.model_dump(mode="json"))
        attributes = dict(evidence.candidate.attributes)
        selector = profile.trusted_lineage_selector
        if selector is not None and selector in attributes:
            lineage = _parse_lineage(attributes[selector])
            canonical = lineage.model_dump(mode="json")
            return PromotionLineage(
                independence_root_id=f"trusted:{lineage.upstream_root_id}",
                source_family_id=f"origin:{lineage.upstream_source_type}",
                trusted=True,
                lineage_digest=_digest(canonical),
                profile_digest=profile_digest,
            )

        fallback_payload = {
            "tenant_id": str(evidence.candidate.tenant_id),
            "source_instance_id": str(evidence.candidate.source_instance_id),
            "source_item_key": evidence.candidate.source_item_key,
        }
        fallback_digest = _digest(fallback_payload)
        return PromotionLineage(
            independence_root_id=f"fallback:{fallback_digest}",
            source_family_id=CONSERVATIVE_FALLBACK_FAMILY,
            trusted=False,
            lineage_digest=fallback_digest,
            profile_digest=profile_digest,
        )


def _parse_lineage(raw: str) -> EvidenceLineageV1:
    if len(raw.encode("utf-8")) > MAX_LINEAGE_BYTES:
        raise PromotionLineageError("evidence_lineage.v1 exceeds its byte bound")
    try:
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise PromotionLineageError("evidence_lineage.v1 must be a JSON object")
        ancestry = value.get("automation_ancestry", [])
        if not isinstance(ancestry, list) or not all(isinstance(item, str) for item in ancestry):
            raise PromotionLineageError("lineage automation ancestry must be a string array")
        value["automation_ancestry"] = tuple(ancestry)
        return EvidenceLineageV1.model_validate(value)
    except (json.JSONDecodeError, ValidationError) as error:
        raise PromotionLineageError("malformed evidence_lineage.v1") from error


def _digest(value: Any) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


DEFAULT_SOURCE_EVIDENCE_PROFILES = SourceEvidenceProfileCatalog(
    (
        SourceEvidenceProfile(
            profile_id="document-evidence",
            profile_version=1,
            source_type="document",
            source_family_id="document",
            reliability_class_id="registered-document",
            maximum_positive_micro_nats=250_000,
        ),
        SourceEvidenceProfile(
            profile_id="github-evidence",
            profile_version=1,
            source_type="github",
            source_family_id="collaboration-app",
            trusted_lineage_selector="evidence_lineage.v1",
            reliability_class_id="registered-connector",
            maximum_positive_micro_nats=250_000,
        ),
        SourceEvidenceProfile(
            profile_id="jira-evidence",
            profile_version=1,
            source_type="jira",
            source_family_id="collaboration-app",
            trusted_lineage_selector="evidence_lineage.v1",
            reliability_class_id="registered-connector",
            maximum_positive_micro_nats=250_000,
        ),
        SourceEvidenceProfile(
            profile_id="slack-evidence",
            profile_version=1,
            source_type="slack",
            source_family_id="collaboration-app",
            trusted_lineage_selector="evidence_lineage.v1",
            reliability_class_id="registered-connector",
            maximum_positive_micro_nats=250_000,
        ),
    )
)
