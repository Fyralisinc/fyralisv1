"""Issued identity navigation reaches review without adding evidence or role authority."""

import copy
import json

from fyralis.providers import goal_participation_review as review
from fyralis.semantic_loop import goal_digest
from tests.support.providers_belief_reconciliation import _request


def test_participation_packet_retains_issued_aliases_without_expanding_source_scope():
    request = _request()
    original = review.packet(request, {"response": {"goal_updates": []}})
    candidate = request.object_catalog[1]
    aliases = ("slack:user:known-native-id", "source-qualified@alpenlabs.io")
    request = request.model_copy(
        update={
            "object_catalog": (
                request.object_catalog[0],
                candidate.model_copy(update={"aliases": aliases}),
            )
        }
    )
    delivered = review.packet(request, original["proposal"])
    assert delivered["objects"][1] == {
        "handle": candidate.object.token,
        "name": candidate.canonical_name,
        "kind": candidate.kind,
        "aliases": list(aliases),
    }
    assert "aliases" not in delivered["objects"][0]
    without_aliases = copy.deepcopy(delivered)
    without_aliases["objects"][1].pop("aliases")
    assert without_aliases == original
    assert delivered["evidence"] == original["evidence"]
    assert delivered["trigger_evidence"] == original["trigger_evidence"]
    assert delivered["sources"] == original["sources"]
    assert goal_digest(delivered) != goal_digest(original)
    # Identity data is carried as JSON data, never converted into a new binding or role.
    assert request.evidence == _request().evidence
    assert "identity-navigation candidates, not independent proof of a role" in review.GUIDANCE
    assert "Similar spelling alone does not identify a source-named person" in review.GUIDANCE
    assert "raw contact" not in delivered["objects"][1]
    assert json.loads(json.dumps(delivered))["objects"] == delivered["objects"]


def test_identity_uncertainty_does_not_demote_material_historical_participation():
    assert "including\na valid achieved/abandoned historical Goal" in review.GUIDANCE
    assert "Do not demote that genuine omission to an observation" in review.GUIDANCE
    assert "unresolved identity in State or a\nsource-backed observation" in review.GUIDANCE
    assert "well-supported historical designer/reviewer role" in review.GUIDANCE
