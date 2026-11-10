from __future__ import annotations

from collections.abc import Callable

import pytest

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_credential_bridge import (
    SourceOnboardingCredentialBridgeV1,
)


def lifecycle() -> SourceConnectionLifecycleV1:
    return SourceConnectionLifecycleV1(
        connector_installation_id="source-acme",
        installation_generation=4,
        canary_item_limit=3,
    )


def assert_state(value: SourceConnectionLifecycleV1, expected: SourceConnectionStateV1) -> None:
    assert value.snapshot.state is expected


def bridge(
    value: SourceConnectionLifecycleV1,
    calls: list[object],
    *,
    setup_mode: SourceSetupMode = SourceSetupMode.MACHINE_CREDENTIAL,
    canary: Callable[[SourceSecretReferenceV1, str, tuple[str, ...], int], int] | None = None,
) -> SourceOnboardingCredentialBridgeV1:
    def verify(secret_reference: SourceSecretReferenceV1) -> str:
        calls.append(("verify", secret_reference.secret_id))
        return "provider-account-acme"

    def discover(
        secret_reference: SourceSecretReferenceV1, authority_reference: str
    ) -> tuple[str, ...]:
        calls.append(("discover", secret_reference.secret_id, authority_reference))
        return ("scope-a", "scope-b")

    def select(authority_reference: str, scope_ids: tuple[str, ...]) -> tuple[str, ...]:
        calls.append(("select", authority_reference, scope_ids))
        return scope_ids

    def default_canary(
        secret_reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        calls.append(
            ("canary", secret_reference.secret_id, authority_reference, scope_ids, item_limit)
        )
        return 2

    return SourceOnboardingCredentialBridgeV1(
        lifecycle=value,
        setup_mode=setup_mode,
        verify_authority=verify,
        discover_scope=discover,
        select_scope=select,
        run_bounded_canary=canary or default_canary,
    )


@pytest.mark.parametrize(
    "setup_mode",
    [SourceSetupMode.MACHINE_CREDENTIAL, SourceSetupMode.ENTERPRISE_DELEGATION],
)
def test_source_owned_steps_advance_disabled_lifecycle_without_activation(
    setup_mode: SourceSetupMode,
) -> None:
    value = lifecycle()
    calls: list[object] = []
    adapter = bridge(value, calls, setup_mode=setup_mode)
    secret_reference = SourceSecretReferenceV1(secret_id="vault://acme/source")

    adapter.accept_secret_reference(installation_generation=4, secret_reference=secret_reference)
    assert_state(value, SourceConnectionStateV1.AUTHORIZATION_READY)
    assert adapter.verify_authority(installation_generation=4) == "provider-account-acme"
    assert_state(value, SourceConnectionStateV1.AUTHORITY_VERIFIED)
    assert adapter.discover(installation_generation=4) == ("scope-a", "scope-b")
    assert_state(value, SourceConnectionStateV1.AUTHORITY_VERIFIED)
    assert adapter.select(installation_generation=4, scope_ids=("scope-b",)) == ("scope-b",)
    assert_state(value, SourceConnectionStateV1.SCOPE_SELECTED)
    assert adapter.run_canary(installation_generation=4) == 2

    assert_state(value, SourceConnectionStateV1.CANARY_PASSED)
    assert [receipt.to_state for receipt in value.receipts] == [
        SourceConnectionStateV1.AUTHORIZATION_READY,
        SourceConnectionStateV1.AUTHORITY_VERIFIED,
        SourceConnectionStateV1.SCOPE_SELECTED,
        SourceConnectionStateV1.CANARY_PASSED,
    ]
    assert calls == [
        ("verify", "vault://acme/source"),
        ("discover", "vault://acme/source", "provider-account-acme"),
        ("select", "provider-account-acme", ("scope-b",)),
        ("canary", "vault://acme/source", "provider-account-acme", ("scope-b",), 3),
    ]
    assert not hasattr(adapter, "activate")


def test_raw_secret_and_oauth_setup_are_rejected_before_callbacks() -> None:
    value = lifecycle()
    calls: list[object] = []
    adapter = bridge(value, calls)

    with pytest.raises(TypeError, match="opaque secret reference"):
        adapter.accept_secret_reference(  # type: ignore[arg-type]
            installation_generation=4, secret_reference="raw-secret"
        )
    with pytest.raises(ValueError, match="machine credential or enterprise delegation"):
        bridge(value, calls, setup_mode=SourceSetupMode.OAUTH_OR_APP_INSTALL)

    assert_state(value, SourceConnectionStateV1.SETUP)
    assert value.receipts == ()
    assert calls == []


def test_discovery_does_not_authorize_and_selection_cannot_widen_it() -> None:
    value = lifecycle()
    calls: list[object] = []
    adapter = bridge(value, calls)
    adapter.accept_secret_reference(
        installation_generation=4,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    adapter.verify_authority(installation_generation=4)

    with pytest.raises(ValueError, match="discovered before selection"):
        adapter.select(installation_generation=4, scope_ids=("scope-a",))
    adapter.discover(installation_generation=4)
    with pytest.raises(ValueError, match="was not discovered"):
        adapter.select(installation_generation=4, scope_ids=("scope-c",))

    assert_state(value, SourceConnectionStateV1.AUTHORITY_VERIFIED)
    assert value.snapshot.selected_scope_ids == ()


def test_callback_failure_or_invalid_result_does_not_advance_lifecycle() -> None:
    value = lifecycle()
    secret_reference = SourceSecretReferenceV1(secret_id="vault://acme/source")

    def reject(_secret_reference: SourceSecretReferenceV1) -> str:
        raise PermissionError("provider rejected credential reference")

    adapter = SourceOnboardingCredentialBridgeV1(
        lifecycle=value,
        setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
        verify_authority=reject,
        discover_scope=lambda _secret, _authority: ("scope-a",),
        select_scope=lambda _authority, scope_ids: scope_ids,
        run_bounded_canary=lambda _secret, _authority, _scope, _limit: 0,
    )
    adapter.accept_secret_reference(installation_generation=4, secret_reference=secret_reference)

    with pytest.raises(PermissionError, match="provider rejected"):
        adapter.verify_authority(installation_generation=4)

    assert_state(value, SourceConnectionStateV1.AUTHORIZATION_READY)
    assert len(value.receipts) == 1


def test_canary_result_must_be_valid_and_within_the_lifecycle_bound() -> None:
    value = lifecycle()
    calls: list[object] = []
    adapter = bridge(value, calls, canary=lambda _secret, _authority, _scope, _limit: 4)
    adapter.accept_secret_reference(
        installation_generation=4,
        secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
    )
    adapter.verify_authority(installation_generation=4)
    adapter.discover(installation_generation=4)
    adapter.select(installation_generation=4, scope_ids=("scope-a",))

    with pytest.raises(ValueError, match="exceeded"):
        adapter.run_canary(installation_generation=4)

    assert_state(value, SourceConnectionStateV1.SCOPE_SELECTED)
    assert value.snapshot.canary_item_count is None


def test_stale_generation_is_rejected_before_source_callback() -> None:
    value = lifecycle()
    calls: list[object] = []
    adapter = bridge(value, calls)

    with pytest.raises(PermissionError, match="generation"):
        adapter.accept_secret_reference(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://acme/source"),
        )

    assert value.snapshot.state is SourceConnectionStateV1.SETUP
    assert value.receipts == ()
    assert calls == []
