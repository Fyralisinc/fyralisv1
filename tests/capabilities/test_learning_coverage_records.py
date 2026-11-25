"""Coverage survives operation normalization, record versions and historical decoding."""

import json

import pytest

from fyralis.providers.capability_wire import capability_publication_schema
from fyralis.semantic_loop.capabilities import (
    CapabilityPublication,
    CapabilityRecord,
    CapabilityView,
    normalize_capability_publication,
    normalize_native_capability_publication,
)
from fyralis.semantic_loop.learning_assessment import LearningReadCoverage
from tests.capabilities.test_core import apply, create


def test_existing_operations_preserve_bounds_and_meaningful_basis_renewal():
    from jsonschema import Draft202012Validator

    coverage = LearningReadCoverage(
        mode="bounded", limits=("Only the first reported episode was assessed.",)
    )
    (original,) = apply((create(),))
    original = original.model_copy(update={"read_coverage": coverage})
    raw = {
        "command_id": "renewed-basis",
        "read_coverage": coverage.model_dump(mode="json"),
        "changes": [
            {
                "operation": "revise",
                "key": "renew",
                "target": {"capability_id": original.capability_id, "version": 1},
                "assessment": original.assessment.model_dump(mode="json"),
            }
        ],
    }
    Draft202012Validator(capability_publication_schema(legacy=True)).validate(raw)
    native = {key: value for key, value in raw.items() if key != "command_id"}
    from fyralis.providers.learning_handles import LearningHandles

    handles = LearningHandles()
    handles.issue({"record": original.model_dump(mode="json")})
    issued_native = handles.display(native)
    Draft202012Validator(capability_publication_schema()).validate(issued_native)
    assert (
        normalize_native_capability_publication(
            handles.decode(issued_native), (CapabilityView(record=original),)
        ).read_coverage
        == coverage
    )
    canonical = normalize_capability_publication(raw, (CapabilityView(record=original),))
    assert canonical.read_coverage == coverage
    # A new accepted basis can renew a record without fabricating a definition change.
    from fyralis.semantic_loop.capabilities import apply_capability_changes
    from tests.capabilities.test_core import OWNER, STATEMENTS

    (renewed,) = apply_capability_changes(
        canonical,
        publication_id="renewal",
        current={original.capability_id: original},
        issued={original.capability_id: original},
        statements=STATEMENTS,
        owner_ids=frozenset({OWNER}),
    )
    assert renewed.version == 2 and renewed.definition_version == original.definition_version
    assert renewed.definition == original.definition and renewed.assessment == original.assessment
    assert renewed.read_coverage == coverage
    assert CapabilityRecord.model_validate_json(renewed.model_dump_json()) == renewed
    raw["changes"][0]["target"]["version"] = 2
    # An unissued version is never inferred from the newest DB head.
    with pytest.raises(ValueError):
        normalize_capability_publication(raw, (CapabilityView(record=original),))


def test_coverage_omission_keeps_historical_record_and_command_bytes():
    (record,) = apply((create(),))
    value = record.model_dump_json()
    assert "read_coverage" not in value
    assert CapabilityRecord.model_validate_json(value).model_dump_json() == value
    publication = CapabilityPublication(command_id="legacy", changes=(create(),))
    old = publication.model_dump_json()
    assert "read_coverage" not in old
    assert CapabilityPublication.model_validate_json(old).model_dump_json() == old
    raw = json.loads(old)
    raw["read_coverage"] = {"mode": "bounded", "limits": []}
    with pytest.raises(ValueError):
        CapabilityPublication.model_validate_json(json.dumps(raw))
