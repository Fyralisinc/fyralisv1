import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    canonical_evidence_candidate_bytes,
    stable_payload_digest,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    deserialize_normalized_envelope,
    normalized_wire_digest,
    serialize_normalized_envelope_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "normalized_envelope_v1"
POSITIVE_FIXTURES = (
    "evidence_snapshot.json",
    "access_transition.json",
    "item_lifecycle_transition.json",
    "project_lifecycle_transition.json",
)
REJECTION_FIXTURES = (
    "record_kind_mismatch.json",
    "unknown_field.json",
    "unknown_version.json",
)
ALL_LOCKED_FIXTURES = (*POSITIVE_FIXTURES, *REJECTION_FIXTURES)


def _fixture_file_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _fixture_bytes(name: str) -> bytes:
    """Return the JSON record, excluding the repository's one presentation newline."""

    payload = _fixture_file_bytes(name)
    assert payload.endswith(b"\n")
    assert not payload.endswith(b"\n\n")
    return payload[:-1]


def _fixture_value(name: str) -> dict[str, Any]:
    value = json.loads(_fixture_bytes(name))
    assert isinstance(value, dict)
    return value


def _json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _model_from_value(value: object) -> NormalizedEnvelopeV1:
    return NormalizedEnvelopeV1.model_validate_json(_json_bytes(value), strict=True)


@pytest.mark.parametrize("name", POSITIVE_FIXTURES)
def test_v1_golden_fixture_round_trips_to_exact_canonical_bytes(name: str) -> None:
    fixture = _fixture_bytes(name)
    envelope = deserialize_normalized_envelope(fixture)
    assert isinstance(envelope, NormalizedEnvelopeV1)
    assert serialize_normalized_envelope_v1(envelope) == fixture
    assert normalized_wire_digest(fixture) == hashlib.sha256(fixture).hexdigest()


def test_envelope_schema_is_discriminated_by_record_kind() -> None:
    schema = NormalizedEnvelopeV1.model_json_schema(mode="validation")
    assert schema["discriminator"] == {
        "mapping": {
            "access_transition": "#/$defs/AccessTransitionEnvelopeV1",
            "document_projection": "#/$defs/DocumentProjectionEnvelopeV1",
            "evidence_snapshot": "#/$defs/EvidenceSnapshotEnvelopeV1",
            "item_lifecycle_transition": "#/$defs/ItemLifecycleTransitionEnvelopeV1",
            "project_lifecycle_transition": "#/$defs/ProjectLifecycleTransitionEnvelopeV1",
        },
        "propertyName": "record_kind",
    }
    assert len(schema["oneOf"]) == 5
    snapshot_properties = schema["$defs"]["EvidenceSnapshotPayloadV1"]["properties"]
    assert snapshot_properties["kind"]["enum"] == ["message", "document", "ticket", "event"]
    assert snapshot_properties["revision_capability"]["enum"] == [
        "full_snapshot_total_order",
        "patch_predecessor_chain",
        "immutable_event",
    ]


def test_first_release_has_only_an_n_to_n_contract() -> None:
    manifest = _fixture_value("manifest.json")
    compatibility = manifest["compatibility"]
    assert compatibility == {
        "n_minus_1_fixture": None,
        "reader_versions": [1],
        "writer_version": 1,
    }
    assert set(manifest["canonical_wire_digests"]) == set(POSITIVE_FIXTURES)
    assert set(manifest["fixture_file_digests"]) == set(ALL_LOCKED_FIXTURES)
    with pytest.raises(ValueError, match="unsupported normalized envelope schema_version: 2"):
        deserialize_normalized_envelope(_fixture_bytes("unknown_version.json"))


def test_v1_positive_and_rejection_fixtures_are_immutable() -> None:
    manifest = _fixture_value("manifest.json")
    assert {
        name: hashlib.sha256(_fixture_bytes(name)).hexdigest() for name in POSITIVE_FIXTURES
    } == manifest["canonical_wire_digests"]
    assert {
        name: hashlib.sha256(_fixture_file_bytes(name)).hexdigest() for name in ALL_LOCKED_FIXTURES
    } == manifest["fixture_file_digests"]


def test_strict_decoder_rejects_unknown_fields_types_naive_time_and_kind_mismatch() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        deserialize_normalized_envelope(_fixture_bytes("unknown_field.json"))
    with pytest.raises(ValidationError):
        deserialize_normalized_envelope(_fixture_bytes("record_kind_mismatch.json"))

    nested_extra = _fixture_value("evidence_snapshot.json")
    nested_extra["authority_assertion"]["unexpected"] = "forbidden"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        deserialize_normalized_envelope(_json_bytes(nested_extra))

    wrong_type = _fixture_value("evidence_snapshot.json")
    wrong_type["authority_assertion"]["installation_generation"] = "3"
    with pytest.raises(ValidationError):
        deserialize_normalized_envelope(_json_bytes(wrong_type))

    naive_time = _fixture_value("evidence_snapshot.json")
    naive_time["normalized_at"] = "2026-09-02T06:15:00"
    with pytest.raises(ValidationError, match="timezone"):
        deserialize_normalized_envelope(_json_bytes(naive_time))

    invalid_enum = _fixture_value("access_transition.json")
    invalid_enum["payload"]["access_state"] = "maybe"
    with pytest.raises(ValidationError):
        deserialize_normalized_envelope(_json_bytes(invalid_enum))

    with pytest.raises(ValueError, match="duplicate normalized envelope field: schema_version"):
        deserialize_normalized_envelope(b'{"schema_version":1,"schema_version":1}')
    with pytest.raises(ValueError, match="invalid normalized envelope UTF-8 JSON"):
        deserialize_normalized_envelope(b"\xff")
    with pytest.raises(ValueError, match="invalid normalized envelope UTF-8 JSON"):
        deserialize_normalized_envelope(b"{")


@pytest.mark.parametrize("name", POSITIVE_FIXTURES)
def test_every_payload_branch_rejects_nested_unknown_fields(name: str) -> None:
    value = _fixture_value(name)
    value["payload"]["unexpected"] = "forbidden"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        deserialize_normalized_envelope(_json_bytes(value))


@pytest.mark.parametrize(
    ("fixture_name", "field_path"),
    [
        ("project_lifecycle_transition.json", ("raw_lineage", "delivery_id")),
        ("evidence_snapshot.json", ("payload", "predecessor_revision_key")),
        ("evidence_snapshot.json", ("payload", "revision_order")),
        ("evidence_snapshot.json", ("payload", "source_created_at")),
        ("evidence_snapshot.json", ("payload", "source_updated_at")),
        ("evidence_snapshot.json", ("payload", "author_locator")),
    ],
)
def test_nullable_wire_fields_are_explicit_not_omittable(
    fixture_name: str, field_path: tuple[str, str]
) -> None:
    value = _fixture_value(fixture_name)
    del value[field_path[0]][field_path[1]]
    with pytest.raises(ValidationError, match="Field required"):
        deserialize_normalized_envelope(_json_bytes(value))


def test_equivalent_deliveries_converge_on_canonical_wire_but_keep_exact_digests() -> None:
    canonical = _fixture_bytes("evidence_snapshot.json")
    value = _fixture_value("evidence_snapshot.json")
    reordered = json.dumps(
        dict(reversed(tuple(value.items()))),
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    pretty = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True).encode()
    ascii_escaped = json.dumps(
        value, ensure_ascii=True, separators=(",", ":"), sort_keys=True
    ).encode()
    decomposed = canonical.replace("Café".encode(), "Cafe\u0301".encode())
    timezone_spelling = canonical.replace(
        b'"normalized_at":"2026-09-02T06:15:00.000000+00:00"',
        b'"normalized_at":"2026-09-02T12:00:00.000000+05:45"',
    )

    for noncanonical in (reordered, pretty, ascii_escaped, decomposed, timezone_spelling):
        assert noncanonical != canonical
        parsed = deserialize_normalized_envelope(noncanonical)
        assert serialize_normalized_envelope_v1(parsed) == canonical
        assert isinstance(parsed.root, EvidenceSnapshotEnvelopeV1)
        assert parsed.root.payload.content == "Café rollout is ready."
        assert parsed.normalized_at == datetime(2026, 9, 2, 6, 15, tzinfo=UTC)
        assert parsed.normalized_at.tzinfo == UTC
        assert normalized_wire_digest(noncanonical) != normalized_wire_digest(canonical)


def test_decoder_normalizes_assertions_before_structural_tenant_comparison() -> None:
    value = _fixture_value("evidence_snapshot.json")
    value["authority_assertion"]["tenant_id"] = "ténant-acme"
    value["payload"]["access_assertion"]["tenant_id"] = "te\u0301nant-acme"

    parsed = deserialize_normalized_envelope(_json_bytes(value))
    assert isinstance(parsed.root, EvidenceSnapshotEnvelopeV1)
    assert parsed.authority_assertion.tenant_id == TenantId("ténant-acme")
    assert parsed.root.payload.access_assertion.tenant_id == TenantId("ténant-acme")


def test_serializer_revalidates_instances_and_rejects_subclasses() -> None:
    envelope = deserialize_normalized_envelope(_fixture_bytes("evidence_snapshot.json"))
    wrong_kind_root = envelope.root.model_copy(
        update={"record_kind": NormalizedRecordKindV1.ACCESS_TRANSITION}
    )
    wrong_kind = envelope.model_copy(update={"root": wrong_kind_root})
    naive_time_root = envelope.root.model_copy(
        update={"normalized_at": datetime(2026, 9, 2, 6, 15)}
    )
    naive_time = envelope.model_copy(update={"root": naive_time_root})
    invalid_version_root = envelope.root.model_construct(
        **(envelope.root.model_dump(mode="python") | {"schema_version": 2})
    )
    invalid_version = NormalizedEnvelopeV1.model_construct(root=invalid_version_root)

    with pytest.raises(ValidationError):
        serialize_normalized_envelope_v1(wrong_kind)
    with pytest.raises(ValidationError, match="timezone"):
        serialize_normalized_envelope_v1(naive_time)
    with pytest.raises(ValidationError):
        serialize_normalized_envelope_v1(invalid_version)

    class EnvelopeSubclass(NormalizedEnvelopeV1):
        pass

    subclass = EnvelopeSubclass.model_validate(envelope.model_dump(mode="python"), strict=True)
    with pytest.raises(TypeError, match="exact NormalizedEnvelopeV1"):
        serialize_normalized_envelope_v1(subclass)


def test_serializer_and_wire_digest_require_their_exact_domain_types() -> None:
    with pytest.raises(TypeError, match="NormalizedEnvelopeV1"):
        serialize_normalized_envelope_v1(_trusted_candidate())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="must be bytes"):
        normalized_wire_digest("not-bytes")  # type: ignore[arg-type]


def test_unicode_timezone_and_map_order_have_one_wire_representation() -> None:
    canonical = _fixture_value("evidence_snapshot.json")
    equivalent = _fixture_value("evidence_snapshot.json")
    equivalent["normalized_at"] = "2026-09-02T12:00:00+05:45"
    payload = equivalent["payload"]
    payload["content"] = "Cafe\u0301 rollout is ready."
    payload["source_created_at"] = "2026-08-31T07:45:00+05:45"
    payload["source_updated_at"] = "2026-09-02T11:45:00+05:45"
    payload["attributes"] = list(reversed(payload["attributes"]))
    access = payload["access_assertion"]
    access["required_compartments"] = list(reversed(access["required_compartments"]))
    equivalent["payload"] = dict(reversed(tuple(payload.items())))
    equivalent = dict(reversed(tuple(equivalent.items())))

    first = _model_from_value(canonical)
    second = _model_from_value(equivalent)
    assert serialize_normalized_envelope_v1(first) == serialize_normalized_envelope_v1(second)


@pytest.mark.parametrize(
    "compartments",
    [["Café", "Cafe\u0301"], ["engineering", "engineering"]],
)
def test_duplicate_compartments_cannot_collapse_during_round_trip(
    compartments: list[str],
) -> None:
    value = _fixture_value("evidence_snapshot.json")
    value["payload"]["access_assertion"]["required_compartments"] = compartments
    with pytest.raises(ValidationError, match="collide after NFC normalization"):
        _model_from_value(value)


def test_access_assertions_are_explicit_and_structurally_nonblank() -> None:
    missing_access = _fixture_value("evidence_snapshot.json")
    del missing_access["payload"]["access_assertion"]["required_compartments"]
    with pytest.raises(ValidationError, match="Field required"):
        _model_from_value(missing_access)

    unknown = _fixture_value("access_transition.json")
    unknown["payload"]["access_state"] = AccessStateV1.UNKNOWN
    parsed = _model_from_value(unknown)
    assert isinstance(parsed.root, AccessTransitionEnvelopeV1)
    assert parsed.root.payload.access_state == AccessStateV1.UNKNOWN

    for path in (
        ("authority_assertion", "tenant_id"),
        ("authority_assertion", "source_instance_id"),
    ):
        blank = _fixture_value("evidence_snapshot.json")
        blank[path[0]][path[1]] = "   "
        with pytest.raises(ValidationError):
            _model_from_value(blank)

    blank_compartment = _fixture_value("evidence_snapshot.json")
    blank_compartment["payload"]["access_assertion"]["required_compartments"] = [""]
    with pytest.raises(ValidationError):
        _model_from_value(blank_compartment)

    mismatched = _fixture_value("evidence_snapshot.json")
    mismatched["payload"]["access_assertion"]["tenant_id"] = "another-tenant"
    with pytest.raises(ValidationError, match="must name one tenant"):
        _model_from_value(mismatched)


def test_move_controls_require_a_destination_and_never_become_snapshots() -> None:
    envelope = deserialize_normalized_envelope(_fixture_bytes("item_lifecycle_transition.json"))
    assert isinstance(envelope.root, ItemLifecycleTransitionEnvelopeV1)
    assert envelope.root.payload.transition_kind == ItemLifecycleTransitionKindV1.MOVED
    assert envelope.record_kind == NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION

    unsupported_move = _fixture_value("item_lifecycle_transition.json")
    unsupported_move["payload"]["transition_kind"] = "moved_out_of_scope"
    with pytest.raises(ValidationError):
        _model_from_value(unsupported_move)

    missing_destination = _fixture_value("item_lifecycle_transition.json")
    missing_destination["payload"]["destination_primary_object_claim"] = None
    with pytest.raises(ValidationError, match="requires a destination"):
        _model_from_value(missing_destination)

    deleted_with_destination = _fixture_value("item_lifecycle_transition.json")
    deleted_with_destination["payload"]["transition_kind"] = "deleted"
    with pytest.raises(ValidationError, match="only a moved item"):
        _model_from_value(deleted_with_destination)


def test_primary_object_claim_is_typed_source_metadata_not_a_literal_binding() -> None:
    value = _fixture_value("evidence_snapshot.json")
    claim = value["payload"]["primary_object_claim"]
    assert claim == {
        "claim_kind": "source_grounded_primary_object",
        "object_kind": "project",
        "reference_namespace": "jira.project.id",
        "reference_value": "10001",
        "relationship": "issue_belongs_to_project",
    }
    claim["literal_span"] = {"end": 4, "start": 0}
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _model_from_value(value)


def test_asserted_authority_changes_only_the_wire_domain() -> None:
    envelope = deserialize_normalized_envelope(_fixture_bytes("evidence_snapshot.json"))
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    forged_access = envelope.root.payload.access_assertion.model_copy(
        update={"tenant_id": TenantId("forged-tenant")}
    )
    forged_payload = envelope.root.payload.model_copy(update={"access_assertion": forged_access})
    forged_root = envelope.root.model_copy(
        update={
            "authority_assertion": AuthorityAssertionV1(
                tenant_id=TenantId("forged-tenant"),
                source_instance_id=SourceInstanceId("forged-source"),
                connector_installation_id="forged-installation",
                installation_generation=99,
                source_type="forged-provider",
            ),
            "command_id_assertion": f"evappend_v1_{'f' * 64}",
            "payload": forged_payload,
        }
    )
    forged = envelope.model_copy(update={"root": forged_root})
    candidate = _trusted_candidate()
    evidence_bytes = canonical_evidence_candidate_bytes(candidate)

    assert serialize_normalized_envelope_v1(envelope) != serialize_normalized_envelope_v1(forged)
    assert evidence_bytes == canonical_evidence_candidate_bytes(_trusted_candidate())
    assert candidate.tenant_id == TenantId("trusted-tenant")
    assert candidate.source_instance_id == SourceInstanceId("trusted-source")


def test_raw_and_processing_volatility_is_confined_to_the_wire_domain() -> None:
    first = deserialize_normalized_envelope(_fixture_bytes("evidence_snapshot.json"))
    changed_lineage = first.raw_lineage.model_copy(
        update={
            "raw_object_key": "retry/raw-2.json",
            "raw_content_digest": "f" * 64,
            "offset": 999,
            "delivery_id": "retry-2",
        }
    )
    changed_versions = first.producer_versions.model_copy(
        update={"normalizer_version": "normalizer-1.0.1"}
    )
    changed_root = first.root.model_copy(
        update={
            "raw_lineage": changed_lineage,
            "producer_versions": changed_versions,
            "normalized_at": datetime(
                2026, 9, 2, 12, 1, tzinfo=timezone(timedelta(hours=5, minutes=45))
            ),
        }
    )
    second = first.model_copy(update={"root": changed_root})
    candidate = _trusted_candidate()
    evidence_bytes = canonical_evidence_candidate_bytes(candidate)

    first_wire = serialize_normalized_envelope_v1(first)
    second_wire = serialize_normalized_envelope_v1(second)
    assert first_wire != second_wire
    assert normalized_wire_digest(first_wire) != normalized_wire_digest(second_wire)
    assert b"raw_object_key" in first_wire
    assert b"raw_object_key" not in evidence_bytes
    assert stable_payload_digest(candidate) == hashlib.sha256(evidence_bytes).hexdigest()
    assert normalized_wire_digest(first_wire) != stable_payload_digest(candidate)


def _trusted_candidate() -> EvidenceCandidate:
    return EvidenceCandidate(
        tenant_id=TenantId("trusted-tenant"),
        source_instance_id=SourceInstanceId("trusted-source"),
        source_item_key="10042",
        revision_key="42",
        revision_order=42,
        kind=EvidenceKind.TICKET,
        content="Café rollout is ready.",
        source_created_at=datetime(2026, 8, 31, 2, tzinfo=UTC),
        source_updated_at=datetime(2026, 9, 2, 6, tzinfo=UTC),
        author_locator="jira:user:42",
        source_locator="jira://acme/issues/10042",
        access=AccessLabel(
            tenant_id=TenantId("trusted-tenant"),
            required_compartments=frozenset({"engineering", "project:10001"}),
        ),
        attributes=(("issue_type", "Task"), ("status", "In Progress")),
    )
