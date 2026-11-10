from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    SlackAuthorityConflict,
    SlackAuthorityUnavailable,
    slack_authority_digest_v1,
    trusted_slack_authority_v1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.connectors.slack import SlackInstallationAuthorityV1, SlackTrustedChannelV1
from fyralis.foundation import AccessLabel
from fyralis.ingestion import AuthorityAssertionV1

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _authority(
    *,
    tenant_id: str = "tenant-slack-authority",
    generation: int = 4,
    enabled: bool = True,
    public_ids: tuple[str, ...] = ("C-ENG", "C-OPS"),
) -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=tenant_id,
        source_instance_id="slack:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=generation,
        workspace_id="T-SYNTHETIC",
        authorized_user_id="U-OWNER",
        approved_history_start=datetime(2024, 1, 1, tzinfo=UTC),
        public_channels=tuple(
            SlackTrustedChannelV1(
                channel_id=channel_id,
                display_name=f"channel-{channel_id.casefold()}",
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset(
                        {"engineering", f"slack.channel:{channel_id}"}
                    ),
                ),
            )
            for channel_id in public_ids
        ),
        restricted_conversations=(
            SlackTrustedChannelV1(
                channel_id="D-OWNER",
                display_name="Owner direct message",
                conversation_kind="direct_message",
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset({"slack.dm:D-OWNER"}),
                ),
            ),
        ),
    )


def _installation(authority: SlackInstallationAuthorityV1) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
        authority_digest=slack_authority_digest_v1(authority),
        credential_reference="secret://fyralis/slack/token",
        enabled=authority.enabled,
    )


def _assertion(authority: SlackInstallationAuthorityV1) -> AuthorityAssertionV1:
    return AuthorityAssertionV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
    )


def _register(connection_factory, authority: SlackInstallationAuthorityV1) -> None:
    PostgresAcquisitionState(connection_factory).register_installation(
        _installation(authority), now=NOW
    )


def test_slack_authority_digest_normalizes_order_sets_and_timezone() -> None:
    first = _authority(public_ids=("C-OPS", "C-ENG"))
    equivalent = first.model_copy(
        update={
            "approved_history_start": datetime(
                2024, 1, 1, 5, 45, tzinfo=timezone(timedelta(hours=5, minutes=45))
            ),
            "public_channels": tuple(reversed(first.public_channels)),
        }
    )

    assert slack_authority_digest_v1(first) == slack_authority_digest_v1(equivalent)


def test_exact_slack_authority_restarts_and_derives_evidence_authority(
    connection_factory,
) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresSlackInstallationAuthorityStore(connection_factory)

    store.record(authority, recorded_at=NOW)
    store.record(authority, recorded_at=NOW)
    loaded = PostgresSlackInstallationAuthorityStore(connection_factory).load(
        _assertion(authority)
    )

    assert loaded == authority
    trusted = trusted_slack_authority_v1(loaded)
    assert trusted.installation.active is True
    assert trusted.workspace_id == authority.workspace_id
    assert trusted.allowed_channel_ids == ("C-ENG", "C-OPS", "D-OWNER")
    assert tuple(item.conversation_kind for item in trusted.accepted_channel_access) == (
        "public_channel",
        "public_channel",
        "direct_message",
    )
    with connection_factory() as connection:
        payload = connection.execute(
            "SELECT authority_payload::text "
            "FROM connector_runtime.slack_installation_authorities"
        ).fetchone()
    assert payload is not None
    assert "secret://" not in payload[0]
    assert "token" not in payload[0]


def test_same_generation_slack_scope_change_conflicts(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresSlackInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)

    with pytest.raises(SlackAuthorityConflict, match="generation"):
        store.record(_authority(public_ids=("C-ENG",)), recorded_at=NOW)


def test_slack_generation_history_and_current_disable_are_fail_closed(
    connection_factory,
) -> None:
    first = _authority()
    _register(connection_factory, first)
    store = PostgresSlackInstallationAuthorityStore(connection_factory)
    store.record(first, recorded_at=NOW)
    second = _authority(generation=5, public_ids=("C-ENG",))
    _register(connection_factory, second)
    store.record(second, recorded_at=NOW)

    with pytest.raises(SlackAuthorityUnavailable):
        store.load(_assertion(first))
    assert store.load(_assertion(second)) == second

    state = PostgresAcquisitionState(connection_factory)
    state.set_paused(
        _installation(second),
        paused=True,
        operator_id="synthetic-operator",
        reason="synthetic maintenance",
        now=NOW,
    )
    assert store.load(_assertion(second)).enabled is False
    state.set_paused(
        _installation(second),
        paused=False,
        operator_id="synthetic-operator",
        reason="synthetic maintenance complete",
        now=NOW,
    )
    assert store.load(_assertion(second)).enabled is True

    state.register_installation(
        _installation(second).model_copy(update={"enabled": False}), now=NOW
    )
    disabled = store.load(_assertion(second))
    assert disabled.enabled is False
    assert trusted_slack_authority_v1(disabled).installation.active is False
    with connection_factory() as connection:
        generations = connection.execute(
            "SELECT installation_generation "
            "FROM connector_runtime.slack_installation_authorities "
            "ORDER BY installation_generation"
        ).fetchall()
    assert generations == [(4,), (5,)]


@pytest.mark.parametrize(
    "changed",
    (
        {"tenant_id": "tenant-other"},
        {"source_instance_id": "slack:other"},
        {"connector_installation_id": "installation-other"},
        {"installation_generation": 5},
        {"source_type": "jira"},
    ),
)
def test_cross_slack_authority_lookup_fails_closed(
    connection_factory, changed: dict[str, object]
) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresSlackInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)

    with pytest.raises(SlackAuthorityUnavailable):
        store.load(_assertion(authority).model_copy(update=changed))


def test_corrupt_slack_authority_digest_fails_closed(connection_factory) -> None:
    authority = _authority()
    _register(connection_factory, authority)
    store = PostgresSlackInstallationAuthorityStore(connection_factory)
    store.record(authority, recorded_at=NOW)
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE connector_runtime.slack_installation_authorities "
            "SET authority_digest = %s",
            ("f" * 64,),
        )

    with pytest.raises(SlackAuthorityConflict, match="digest"):
        store.load(_assertion(authority))
