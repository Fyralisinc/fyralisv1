"""Identity submissions can cover the maximum frozen company batch."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers.identity_batch import IdentityBatchDecisions, IdentityBatchLookup


def test_identity_apply_accepts_the_frozen_batch_maximum() -> None:
    values = tuple(
        {"source": f"S{index}", "decisions": {"proposals": ()}} for index in range(1, 101)
    )
    assert len(IdentityBatchDecisions.model_validate({"sources": values}).sources) == 100
    assert IdentityBatchDecisions.model_json_schema()["properties"]["sources"]["maxItems"] == 100
    with pytest.raises(ValidationError):
        IdentityBatchDecisions.model_validate({"sources": (*values, values[0])})


def test_lookup_redistributes_the_existing_64_pair_budget() -> None:
    one_source = {"sources": [{"source": "S1", "names": [f"name-{i}" for i in range(11)]}]}
    ten_sources = {"sources": [{"source": f"S{i}", "names": [f"name-{i}"]} for i in range(1, 11)]}
    assert (
        len(IdentityBatchLookup.model_validate_json(json.dumps(one_source)).sources[0].names) == 11
    )
    assert len(IdentityBatchLookup.model_validate_json(json.dumps(ten_sources)).sources) == 10
    assert IdentityBatchLookup.model_json_schema()["properties"]["sources"]["maxItems"] == 12
    with pytest.raises(ValidationError, match="64 source/name pairs"):
        IdentityBatchLookup.model_validate_json(
            json.dumps(
                {
                    "sources": [
                        {"source": f"S{i}", "names": [f"n{n}" for n in range(6)]}
                        for i in range(1, 12)
                    ]
                }
            )
        )
