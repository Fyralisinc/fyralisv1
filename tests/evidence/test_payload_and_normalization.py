import hashlib
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    canonical_evidence_candidate_bytes,
    stable_payload_digest,
)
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


def test_canonical_candidate_bytes_are_the_existing_digest_preimage() -> None:
    expected = (
        b'{"access":{"required_compartments":["atlas","legal"],"tenant_id":"tenant"},'
        b'"attributes":[["priority","high"],["status","pending"]],'
        b'"author_locator":"user:1","content":"Atlas approval is pending.","kind":"ticket",'
        b'"predecessor_revision_key":null,"revision_key":"r1","revision_order":1,'
        b'"source_created_at":"2026-08-09T00:00:00.000000+00:00",'
        b'"source_instance_id":"source","source_item_key":"item",'
        b'"source_locator":"synthetic://item","source_updated_at":null,"tenant_id":"tenant"}'
    )
    candidate = _candidate()
    assert canonical_evidence_candidate_bytes(candidate) == expected
    assert hashlib.sha256(expected).hexdigest() == (
        "1d3d7388111ed72361a38bc3925bd6dc76576ea91a601718646b05eb51c205ca"
    )
    assert stable_payload_digest(candidate) == hashlib.sha256(expected).hexdigest()


def test_candidate_bytes_preserve_unicode_time_and_attribute_canonicalization() -> None:
    first = _candidate(
        content="Cafe\u0301 approval is pending.",
        source_created_at=datetime(
            2026, 8, 9, 5, 45, tzinfo=timezone(timedelta(hours=5, minutes=45))
        ),
        attributes=(("sta\u0301tus", "pendi\u0301ng"), ("priority", "high")),
    )
    second = _candidate(
        content="Café approval is pending.",
        source_created_at=datetime(2026, 8, 9, tzinfo=UTC),
        attributes=(("priority", "high"), ("státus", "pendíng")),
    )
    assert canonical_evidence_candidate_bytes(first) == canonical_evidence_candidate_bytes(second)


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
