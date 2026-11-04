"""Preserve main's >8 issued Object lookup fix in the newer wire implementation."""

import jsonschema
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.goal_wire import lookup_schema, parse_lookup
from tests.support.providers_belief_reconciliation import _request


def test_more_than_eight_issued_objects_decode_without_relaxing_issuance_or_uniqueness():
    base = _request()
    template = base.object_catalog[0]
    objects = tuple(
        template.model_copy(
            update={"object": RunHandle(kind=HandleKind.OBJECT, token=f"issued-object-{i}")}
        )
        for i in range(12)
    )
    request = base.model_copy(update={"object_catalog": objects})
    wire = {
        "owner": None,
        "objects": [x.object.token for x in objects],
        "goal": None,
        "cursor": None,
        "limit": 16,
    }
    jsonschema.validate(wire, lookup_schema(request))
    parsed = parse_lookup(request, wire)
    assert parsed.objects == tuple(x.object for x in objects)
    with pytest.raises(ValueError, match=r"/objects/0: use a currently issued Object handle"):
        parse_lookup(request, {**wire, "objects": ["not-issued"]})
    with pytest.raises(ValueError):
        parse_lookup(request, {**wire, "objects": [objects[0].object.token] * 2})
