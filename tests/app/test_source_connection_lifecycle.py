from __future__ import annotations

import pytest

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceConnectionTransitionError,
    SourceConnectionTransitionReceiptV1,
    SourceSecretReferenceV1,
)


def lifecycle() -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="installation-acme",
        installation_generation=7,
        canary_item_limit=10,
    )


def advance_to_ready(value: SourceConnectionLifecycleV1) -> None:
    value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://fyralis/acme/source"),
    )
    value.record_authority_verified(
        installation_generation=7,
        authority_reference="provider-account-acme",
    )
    value.record_scope_selected(
        installation_generation=7,
        scope_ids=("scope-a", "scope-b"),
    )
    value.record_bounded_canary_passed(installation_generation=7, item_count=2)
    value.record_ready(installation_generation=7)


def test_required_sequence_reaches_healthy_only_after_explicit_activation() -> None:
    value = lifecycle()

    advance_to_ready(value)
    assert value.snapshot.state is SourceConnectionStateV1.READY

    activation = value.activate(installation_generation=7)
    healthy = value.record_initial_sync_healthy(installation_generation=7)

    assert activation.from_state is SourceConnectionStateV1.READY
    assert activation.to_state is SourceConnectionStateV1.ACTIVE
    assert healthy.to_state is SourceConnectionStateV1.HEALTHY
    assert value.snapshot.state is SourceConnectionStateV1.HEALTHY
    assert [receipt.sequence for receipt in value.receipts] == list(range(1, 8))


def test_skipped_and_replayed_steps_fail_without_mutating_state() -> None:
    value = lifecycle()

    with pytest.raises(SourceConnectionTransitionError, match="setup to active"):
        value.activate(installation_generation=7)

    first = value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="secret-store://acme/token"),
    )
    with pytest.raises(SourceConnectionTransitionError, match="authorization_ready"):
        value.record_authorization_ready(
            installation_generation=7,
            secret_reference=SourceSecretReferenceV1(secret_id="secret-store://acme/token"),
        )

    assert value.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
    assert value.receipts == (first,)


def test_every_transition_requires_the_exact_installation_generation() -> None:
    value = lifecycle()

    with pytest.raises(SourceConnectionGenerationError, match="does not match"):
        value.record_authorization_ready(
            installation_generation=8,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/token"),
        )

    assert value.snapshot.state is SourceConnectionStateV1.SETUP
    assert value.receipts == ()


def test_raw_secret_input_is_rejected_and_receipts_are_content_free() -> None:
    value = lifecycle()
    raw_secret = "ghp_raw-secret-value"

    with pytest.raises(TypeError, match="opaque secret reference"):
        value.record_authorization_ready(  # type: ignore[arg-type]
            installation_generation=7,
            secret_reference=raw_secret,
        )

    receipt = value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source-token"),
    )
    receipt_payload = receipt.model_dump(mode="json")

    assert value.snapshot.secret_reference == SourceSecretReferenceV1(
        secret_id="vault://acme/source-token"
    )
    assert set(receipt_payload) == {
        "schema_version",
        "connector_installation_id",
        "installation_generation",
        "sequence",
        "from_state",
        "to_state",
    }
    assert "secret" not in repr(receipt_payload).casefold()


def test_scope_and_canary_are_bounded_before_readiness() -> None:
    value = lifecycle()
    value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    value.record_authority_verified(
        installation_generation=7,
        authority_reference="provider-account-acme",
    )

    with pytest.raises(ValueError, match="unique and sorted"):
        value.record_scope_selected(
            installation_generation=7,
            scope_ids=("scope-b", "scope-a"),
        )
    value.record_scope_selected(installation_generation=7, scope_ids=("scope-a",))
    with pytest.raises(ValueError, match="exceeded"):
        value.record_bounded_canary_passed(installation_generation=7, item_count=11)

    assert value.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    assert value.snapshot.canary_item_count is None


def test_pause_requires_reactivation_and_terminal_outcomes_fail_replay() -> None:
    value = lifecycle()
    advance_to_ready(value)
    value.activate(installation_generation=7)
    value.record_initial_sync_healthy(installation_generation=7)

    value.pause(installation_generation=7)
    value.resume_to_ready(installation_generation=7)
    with pytest.raises(SourceConnectionTransitionError, match="ready to healthy"):
        value.record_initial_sync_healthy(installation_generation=7)
    value.activate(installation_generation=7)
    value.require_action(installation_generation=7)

    assert value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
    value.disconnect(installation_generation=7)
    with pytest.raises(SourceConnectionTransitionError, match="disconnected"):
        value.disconnect(installation_generation=7)

    assert value.snapshot.state is SourceConnectionStateV1.DISCONNECTED


def test_commit_failure_leaves_process_local_state_unchanged() -> None:
    def reject_commit(*_args: object) -> None:
        raise RuntimeError("durable commit failed")

    value = SourceConnectionLifecycleV1(
        connector_installation_id="installation-acme",
        installation_generation=7,
        canary_item_limit=10,
        commit_transition=reject_commit,
    )

    with pytest.raises(RuntimeError, match="durable commit failed"):
        value.record_authorization_ready(
            installation_generation=7,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
        )

    assert value.snapshot.state is SourceConnectionStateV1.SETUP
    assert value.receipts == ()


def test_restore_rejects_receipts_that_do_not_reach_the_snapshot() -> None:
    value = lifecycle()
    value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    snapshot = value.snapshot

    with pytest.raises(ValueError, match="does not match its receipts"):
        SourceConnectionLifecycleV1.restore(snapshot=snapshot, receipts=())


def test_restore_rejects_a_contiguous_but_forbidden_transition() -> None:
    value = lifecycle()
    advance_to_ready(value)
    value.activate(installation_generation=7)
    value.record_initial_sync_healthy(installation_generation=7)
    fabricated = SourceConnectionTransitionReceiptV1(
        connector_installation_id="installation-acme",
        installation_generation=7,
        sequence=1,
        from_state=SourceConnectionStateV1.SETUP,
        to_state=SourceConnectionStateV1.HEALTHY,
    )

    with pytest.raises(ValueError, match="transition is invalid"):
        SourceConnectionLifecycleV1.restore(snapshot=value.snapshot, receipts=(fabricated,))


def test_verified_recovery_cannot_bypass_pause_canary_approval_or_generation():
    value = lifecycle()
    advance_to_ready(value)
    value.activate(installation_generation=7)
    value.pause(installation_generation=7)
    value.require_action(installation_generation=7)
    with pytest.raises(SourceConnectionTransitionError, match="previously active"):
        value.record_reverified_scope(
            installation_generation=7, authority_reference="provider-account-acme"
        )
    assert value.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED


def test_verified_recovery_rejects_wrong_authority_and_stale_generation():
    value = lifecycle()
    advance_to_ready(value)
    value.activate(installation_generation=7)
    value.require_action(installation_generation=7)
    with pytest.raises(SourceConnectionTransitionError, match="previously active"):
        value.record_reverified_scope(installation_generation=7, authority_reference="other")
    with pytest.raises(SourceConnectionGenerationError):
        value.record_reverified_scope(
            installation_generation=6, authority_reference="provider-account-acme"
        )
    value.record_reverified_scope(
        installation_generation=7, authority_reference="provider-account-acme"
    )
    assert value.snapshot.canary_item_count is None
    with pytest.raises(SourceConnectionTransitionError):
        value.activate(installation_generation=7)


@pytest.mark.parametrize("stage", ("authorization", "authority", "scope", "ready"))
def test_require_action_preserves_truthful_partial_progress_and_old_full_state(stage):
    value = lifecycle()
    value.record_authorization_ready(
        installation_generation=7,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://native/grant"),
    )
    if stage != "authorization":
        value.record_authority_verified(
            installation_generation=7, authority_reference="reviewed-team"
        )
    if stage in {"scope", "ready"}:
        value.record_scope_selected(installation_generation=7, scope_ids=("scope-a",))
    if stage == "ready":
        value.record_bounded_canary_passed(installation_generation=7, item_count=1)
        value.record_ready(installation_generation=7)
    prior = value.snapshot
    value.require_action(installation_generation=7)
    assert value.snapshot.model_dump(exclude={"state"}) == prior.model_dump(exclude={"state"})
    restored = SourceConnectionLifecycleV1.restore(snapshot=value.snapshot, receipts=value.receipts)
    assert restored.snapshot == value.snapshot
    with pytest.raises(SourceConnectionTransitionError):
        restored.activate(installation_generation=7)


@pytest.mark.parametrize(
    "update",
    (
        {"secret_reference": None},
        {"authority_reference": None, "selected_scope_ids": ("scope-a",)},
        {"selected_scope_ids": (), "canary_item_count": 1},
    ),
)
def test_action_required_rejects_missing_credential_and_false_partial_hierarchy(update):
    value = lifecycle()
    advance_to_ready(value)
    value.require_action(installation_generation=7)
    payload = value.snapshot.model_dump(mode="python")
    payload.update(update)
    with pytest.raises(ValueError):
        type(value.snapshot).model_validate(payload, strict=True)
