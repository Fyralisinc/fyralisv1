from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import EvidenceCandidate, EvidenceKind, stable_payload_digest
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId


def _candidate(**changes: object) -> EvidenceCandidate:
    values: dict[str, object] = {
        "tenant_id": TenantId("tenant"),
        "source_instance_id": SourceInstanceId("source"),
        "source_item_key": "item",
        "revision_key": "r1",
        "revision_order": 1,
        "kind": EvidenceKind.TICKET,
        "content": "Atlas approval is pending.",
        "source_created_at": datetime(2026, 8, 9, tzinfo=UTC),
        "author_locator": "user:1",
        "source_locator": "synthetic://item",
        "access": AccessLabel(
            tenant_id=TenantId("tenant"),
            required_compartments=frozenset({"atlas", "legal"}),
        ),
        "attributes": (("priority", "high"), ("status", "pending")),
    }
    values.update(changes)
    return EvidenceCandidate.model_validate(values)


def test_synthetic_normalization_is_canonical() -> None:
    event = SyntheticRawEvent(
        tenant_id=TenantId("tenant"),
        source_instance_id=SourceInstanceId("synthetic"),
        item_key="item",
        revision_key="r1",
        revision_order=1,
        kind=EvidenceKind.EVENT,
        text="Atlas changed.",
        locator="synthetic://item",
        required_compartments=("legal", "atlas", "legal"),
        attributes=(("z", "last"), ("a", "first")),
    )
    candidate = normalize_synthetic(event)
    assert candidate.access.required_compartments == frozenset({"atlas", "legal"})
    assert candidate.attributes == (("a", "first"), ("z", "last"))


def test_payload_digest_is_independent_of_attribute_order() -> None:
    first = _candidate()
    second = _candidate(attributes=tuple(reversed(first.attributes)))
    assert stable_payload_digest(first) == stable_payload_digest(second)


@pytest.mark.parametrize(
    "change",
    [
        {"content": "Atlas approval is complete."},
        {"author_locator": "user:2"},
        {"source_locator": "synthetic://moved"},
        {
            "access": AccessLabel(
                tenant_id=TenantId("tenant"), required_compartments=frozenset({"executive"})
            )
        },
        {"source_created_at": datetime(2026, 8, 10, tzinfo=UTC)},
    ],
)
def test_security_and_source_stable_field_changes_change_digest(change: dict[str, object]) -> None:
    assert stable_payload_digest(_candidate()) != stable_payload_digest(_candidate(**change))


def test_candidate_rejects_blank_content_naive_timestamps_and_duplicate_attributes() -> None:
    with pytest.raises(ValidationError, match="cannot be blank"):
        _candidate(content="   ")
    with pytest.raises(ValidationError, match="timezone-aware"):
        _candidate(source_created_at=datetime(2026, 8, 9))
    with pytest.raises(ValidationError, match="must be unique"):
        _candidate(attributes=(("same", "1"), ("same", "2")))
