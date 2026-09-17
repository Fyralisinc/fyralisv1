from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.semantic_loop.authority import AuthorityBinding, authority_is_active


def authority(**changes):
    fields = dict(
        binding_id="atlas-approval",
        subject_object_id="maya",
        scope="approval",
        target_goal_ids=("goal-atlas",),
        rationale="Maya owns the recorded production approval.",
        basis_evidence_ids=("ev-approval",),
    )
    return AuthorityBinding(**(fields | changes))


def test_explicit_authority_requires_bounded_unique_targets_and_visible_basis_shape():
    with pytest.raises(ValidationError, match="targets must be unique"):
        authority(target_goal_ids=("goal-atlas", "goal-atlas"))
    with pytest.raises(ValidationError, match="basis Evidence must be unique"):
        authority(basis_evidence_ids=("ev-approval", "ev-approval"))
    with pytest.raises(ValidationError, match="validity must end"):
        authority(
            valid_from=datetime(2026, 9, 17, tzinfo=UTC),
            valid_to=datetime(2026, 9, 17, tzinfo=UTC),
        )


def test_authority_validity_is_deterministic_and_never_title_inferred():
    now = datetime(2026, 9, 17, tzinfo=UTC)
    binding = authority(valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1))
    assert authority_is_active(binding, at=now)
    assert not authority_is_active(binding.model_copy(update={"status": "revoked"}), at=now)
    assert not authority_is_active(binding, at=now + timedelta(days=1))
