"""A confirmation preserves the exact proposed method across reconnects."""

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.staff_case_activation import ActivationReviews, ReviewPending
from fyralis.execution.preparation_contracts import CapabilityBindingRef
from fyralis.foundation import PrincipalContext


def test_confirmation_retains_exact_plan_owner_and_method(connection_factory):
    owner = PrincipalContext(tenant_id="plant", principal_id="finance", policy_version=1)
    now = datetime(2026, 12, 3, tzinfo=UTC)
    method = CapabilityBindingRef(capability_id="collect", capability_version=2, binding_version=1)
    plan = {"opening": {"value": "amount"}, "follow_up_seconds": 300}
    contacts = []

    def propose():
        contacts.append("proposed")
        return method, plan

    activation = ActivationReviews(connection_factory, lambda: now)
    token, review = activation.preview(owner, "preview-1", "ask-method", "Follow up", propose)
    reopened = ActivationReviews(connection_factory, lambda: now)
    assert reopened.read(owner, token) == review
    assert review.method == method and review.plan == plan
    assert reopened.preview(owner, "preview-1", "ask-method", "Follow up", propose) == (
        token,
        review,
    )
    assert contacts == ["proposed"]
    with pytest.raises(ReviewPending):
        reopened.preview(owner, "preview-1", "ask-method", "Changed", propose)
    with pytest.raises(PermissionError):
        reopened.read(owner.model_copy(update={"principal_id": "sales"}), token)
    with pytest.raises(PermissionError):
        reopened.read(owner.model_copy(update={"policy_version": 2}), token)

    def interrupted():
        raise RuntimeError("Model timeout")

    with pytest.raises(RuntimeError):
        activation.preview(owner, "preview-2", "ask-method", "Follow up", interrupted)
    with pytest.raises(ReviewPending):
        reopened.preview(owner, "preview-2", "ask-method", "Follow up", propose)
    assert contacts == ["proposed"]
    now += timedelta(minutes=21)
    with pytest.raises(PermissionError):
        reopened.read(owner, token)
