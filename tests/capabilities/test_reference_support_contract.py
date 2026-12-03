"""Capability-only selection does not alter scientific or historical contracts."""

import json

import pytest

from fyralis.semantic_loop.capabilities import (
    CapabilityPublication,
    CapabilityPublicationRejected,
    CapabilityRecord,
    CapabilitySupport,
    CapabilityView,
    apply_capability_changes,
    normalize_capability_publication,
    validate_capability_support,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from tests.capabilities.test_core import OWNER, STATEMENTS, apply, create


def _reference_publication():
    raw = CapabilityPublication(command_id="long-state", changes=(create(),)).model_dump(
        mode="json"
    )
    change = raw["changes"][0]
    for observation in (
        *change["assessment"]["observations"],
        *change["definition"]["steps"][0]["support"],
    ):
        observation.pop("quote")
    return CapabilityPublication.model_validate_json(json.dumps(raw))


def test_reference_support_accepts_unbounded_state_without_fabricating_quote():
    publication = _reference_publication()
    statements = {"s1": "A source-qualified long State statement. " * 200}
    validate_capability_support(publication, statements)
    (record,) = apply_capability_changes(
        publication,
        publication_id="long-state",
        current={},
        issued={},
        statements=statements,
        owner_ids=frozenset({OWNER}),
    )
    assert "quote" not in record.assessment.observations[0].model_dump()
    assert "quote" not in record.definition.steps[0].support[0].model_dump()
    assert (
        CapabilityRecord.model_validate_json(record.model_dump_json()).model_dump_json()
        == record.model_dump_json()
    )
    with pytest.raises(ValueError):
        LearningObservation.model_validate_json('{"entry_version_id":"s1"}')


def test_quoted_support_and_legacy_record_roundtrip_do_not_change_saved_bytes():
    old = '{"entry_version_id":"s1","quote":"First deployment completed."}'
    assert CapabilitySupport.model_validate_json(old).model_dump_json() == old
    (record,) = apply((create(),))
    original = record.model_dump_json()
    assert CapabilityRecord.model_validate_json(original).model_dump_json() == original
    unsupported = (
        record.definition.steps[0]
        .support[0]
        .model_copy(update={"quote": "Original but different view"})
    )
    bad = _reference_publication()
    bad = bad.model_copy(
        update={
            "changes": (
                bad.changes[0].model_copy(
                    update={
                        "definition": record.definition.model_copy(
                            update={
                                "steps": (
                                    record.definition.steps[0].model_copy(
                                        update={"support": (unsupported,)}
                                    ),
                                ),
                            }
                        ),
                    }
                ),
            )
        }
    )
    with pytest.raises(CapabilityPublicationRejected) as rejected:
        validate_capability_support(bad, STATEMENTS)
    assert rejected.value.issues[0]["path"] == "/changes/0/definition/steps/0/support/0/quote"
    assert rejected.value.issues[0]["entry_version_id"] == "s1"


def test_target_resolution_binds_the_selected_issued_version_and_rejects_invented_pair():
    (v1,) = apply((create(),))
    v2 = v1.model_copy(update={"version": 2})
    views = (CapabilityView(record=v2), CapabilityView(record=v1))
    raw = {
        "command_id": "retire-exact",
        "changes": [
            {
                "key": "retire",
                "operation": "retire",
                "target": {"capability_id": v1.capability_id, "version": 1},
            }
        ],
    }
    canonical = normalize_capability_publication(raw, views)
    assert canonical.changes[0].expected_version == 1
    assert canonical.changes[0].provider_object_id == v1.provider_object_id
    raw["changes"][0]["target"]["version"] = 3
    with pytest.raises(CapabilityPublicationRejected) as rejected:
        normalize_capability_publication(raw, views)
    assert rejected.value.issues[0]["path"] == "/changes/0/target"
