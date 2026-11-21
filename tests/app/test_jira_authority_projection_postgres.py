from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.jira_authority import JiraAuthorizationProjector
from fyralis.app.jira_installation_authority import jira_authority_digest_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AccessTransitionPayloadV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProjectLifecycleTransitionEnvelopeV1,
    ProjectLifecycleTransitionKindV1,
    ProjectLifecycleTransitionPayloadV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_jira_normalization_delivery import _authority

ROOT = Path(__file__).parents[2]
SNAPSHOT = deserialize_normalized_envelope(
    (
        ROOT
        / "tests"
        / "connectors"
        / "fixtures"
        / "jira"
        / "acquisition_v1"
        / "expected_normalized_page_1.json"
    )
    .read_bytes()
    .rstrip(b"\n")
)


def _access(
    *,
    state: AccessStateV1,
    version: int = 2_000_000_000_000_000,
    scope: AccessScopeKindV1 = AccessScopeKindV1.PROJECT,
) -> NormalizedEnvelopeV1:
    return NormalizedEnvelopeV1(
        AccessTransitionEnvelopeV1(
            **SNAPSHOT.root.model_dump(
                mode="python",
                exclude={"record_kind", "payload", "command_domain", "command_id_assertion"},
            ),
            record_kind=NormalizedRecordKindV1.ACCESS_TRANSITION,
            command_domain="fyralis.evidence.authorization.v1",
            command_id_assertion="evauth_v1_" + "2" * 64,
            payload=AccessTransitionPayloadV1(
                scope_kind=scope,
                scope_reference_namespace=(
                    "source.item.key" if scope is AccessScopeKindV1.ITEM else "jira.project.id"
                ),
                scope_reference_value="20001" if scope is AccessScopeKindV1.ITEM else "10001",
                authority_version=version,
                access_state=state,
                access_digest="b" * 64,
            ),
        )
    )


def _item_lifecycle(kind: ItemLifecycleTransitionKindV1) -> NormalizedEnvelopeV1:
    destination = (
        SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="issue_belongs_to_project",
            object_kind="project",
            reference_namespace="jira.project.id",
            reference_value="10002",
        )
        if kind is ItemLifecycleTransitionKindV1.MOVED
        else None
    )
    return NormalizedEnvelopeV1(
        ItemLifecycleTransitionEnvelopeV1(
            **SNAPSHOT.root.model_dump(
                mode="python",
                exclude={"record_kind", "payload", "command_domain", "command_id_assertion"},
            ),
            record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
            command_domain="fyralis.evidence.lifecycle.v1",
            command_id_assertion="evlifecycle_v1_" + "3" * 64,
            payload=ItemLifecycleTransitionPayloadV1(
                source_item_key="20001",
                transition_kind=kind,
                authority_version=2_000_000_000_000_000,
                destination_primary_object_claim=destination,
            ),
        )
    )


def _project_removed() -> NormalizedEnvelopeV1:
    return NormalizedEnvelopeV1(
        ProjectLifecycleTransitionEnvelopeV1(
            **SNAPSHOT.root.model_dump(
                mode="python",
                exclude={"record_kind", "payload", "command_domain", "command_id_assertion"},
            ),
            record_kind=NormalizedRecordKindV1.PROJECT_LIFECYCLE_TRANSITION,
            command_domain="fyralis.evidence.lifecycle.v1",
            command_id_assertion="evlifecycle_v1_" + "4" * 64,
            payload=ProjectLifecycleTransitionPayloadV1(
                project_reference_namespace="jira.project.id",
                project_reference_value="10001",
                transition_kind=ProjectLifecycleTransitionKindV1.REMOVED,
                authority_version=2_000_000_000_000_001,
            ),
        )
    )


def _move_authority() -> TrustedJiraAuthorityV1:
    authority = _authority()
    return authority.model_copy(
        update={
            "allowed_project_ids": frozenset({"10001", "10002"}),
            "accepted_project_access": (
                *authority.accepted_project_access,
                TrustedJiraProjectAccessV1(
                    project_id="10002",
                    access=AccessLabel(
                        tenant_id=authority.installation.tenant_id,
                        required_compartments=frozenset({"jira.project:10002"}),
                    ),
                ),
            ),
        }
    )


def test_verified_snapshot_establishes_fail_closed_jira_baseline(connection_factory) -> None:
    projector = JiraAuthorizationProjector(connection_factory)

    projector.observe(SNAPSHOT, authority=_authority())
    projector.observe(SNAPSHOT, authority=_authority())

    with connection_factory() as connection:
        installation = connection.execute(
            "SELECT installation_generation, active FROM ingestion.installation_authorization_heads"
        ).fetchone()
        scopes = connection.execute(
            "SELECT scope_kind, access_state, required_compartments "
            "FROM ingestion.scope_authorization_heads ORDER BY scope_kind"
        ).fetchall()
        item = connection.execute(
            "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchone()
        primary = connection.execute(
            "SELECT lifecycle_state FROM ingestion.primary_lifecycle_heads"
        ).fetchone()

    assert installation == (7, True)
    assert scopes == [
        ("installation", "allowed", []),
        ("item", "allowed", ["jira.project:10001"]),
        ("primary", "allowed", ["jira.project:10001"]),
    ]
    assert item == ("active",)
    assert primary == ("active",)


@pytest.mark.parametrize(
    ("envelope", "table", "expected"),
    (
        (_access(state=AccessStateV1.REVOKED), "scope_authorization_heads", "revoked"),
        (
            _item_lifecycle(ItemLifecycleTransitionKindV1.DELETED),
            "item_lifecycle_heads",
            "deleted",
        ),
        (
            _item_lifecycle(ItemLifecycleTransitionKindV1.MOVED),
            "item_lifecycle_heads",
            "moved",
        ),
        (_project_removed(), "primary_lifecycle_heads", "removed"),
    ),
)
def test_jira_operation_matrix_projects_to_current_authority(
    envelope: NormalizedEnvelopeV1,
    table: str,
    expected: str,
    connection_factory,
) -> None:
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())

    authority = (
        _move_authority()
        if isinstance(envelope.root, ItemLifecycleTransitionEnvelopeV1)
        and envelope.root.payload.transition_kind is ItemLifecycleTransitionKindV1.MOVED
        else _authority()
    )
    projector.observe(envelope, authority=authority)

    field = "access_state" if table == "scope_authorization_heads" else "lifecycle_state"
    with connection_factory() as connection:
        row = connection.execute(
            f"SELECT {field} FROM ingestion.{table} ORDER BY authority_version DESC LIMIT 1"
        ).fetchone()
    assert row == (expected,)


def test_projection_rejects_asserted_or_current_authority_mismatch(connection_factory) -> None:
    projector = JiraAuthorizationProjector(connection_factory)
    stale = _authority(generation=8)

    with pytest.raises(PermissionError, match="authority"):
        projector.observe(SNAPSHOT, authority=stale)

    wrong_source = SNAPSHOT.model_copy(
        update={
            "root": SNAPSHOT.root.model_copy(
                update={
                    "authority_assertion": SNAPSHOT.authority_assertion.model_copy(
                        update={"source_type": "github"}
                    )
                }
            )
        }
    )
    with pytest.raises(PermissionError, match="authority"):
        projector.observe(wrong_source, authority=_authority())


def test_two_issues_in_one_project_accept_reverse_revision_order_and_replay(
    connection_factory,
) -> None:
    projector = JiraAuthorizationProjector(connection_factory)
    newer = SNAPSHOT.model_copy(
        update={
            "root": SNAPSHOT.root.model_copy(
                update={
                    "payload": SNAPSHOT.root.payload.model_copy(
                        update={
                            "source_item_key": "20002",
                            "revision_order": SNAPSHOT.root.payload.revision_order + 100,
                        }
                    )
                }
            )
        }
    )
    for envelope in (newer, SNAPSHOT, newer, SNAPSHOT):
        projector.observe(envelope, authority=_authority())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_item_key,lifecycle_state FROM ingestion.item_lifecycle_heads "
            "ORDER BY source_item_key"
        ).fetchall() == [("20001", "active"), ("20002", "active")]
        assert connection.execute(
            "SELECT reference_value,access_state FROM ingestion.scope_authorization_heads "
            "WHERE scope_kind='item' ORDER BY reference_value"
        ).fetchall() == [("20001", "allowed"), ("20002", "allowed")]


@pytest.mark.parametrize(
    "control",
    (
        _item_lifecycle(ItemLifecycleTransitionKindV1.DELETED),
        _project_removed(),
        _access(state=AccessStateV1.REVOKED),
        _access(state=AccessStateV1.REVOKED, scope=AccessScopeKindV1.ITEM),
    ),
)
def test_snapshot_replay_preserves_newer_explicit_jira_denials(connection_factory, control):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    projector.observe(control, authority=_authority())
    with connection_factory() as connection:
        before = tuple(
            connection.execute(f"SELECT * FROM ingestion.{table} ORDER BY 1,2,3").fetchall()
            for table in (
                "primary_lifecycle_heads",
                "item_lifecycle_heads",
                "scope_authorization_heads",
            )
        )
    projector.observe(SNAPSHOT, authority=_authority())
    with connection_factory() as connection:
        after = tuple(
            connection.execute(f"SELECT * FROM ingestion.{table} ORDER BY 1,2,3").fetchall()
            for table in (
                "primary_lifecycle_heads",
                "item_lifecycle_heads",
                "scope_authorization_heads",
            )
        )
    assert after == before


def test_jira_explicit_access_correction_keeps_version_conflict_and_stale_controls(
    connection_factory,
):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    revoked = _access(state=AccessStateV1.REVOKED)
    projector.observe(revoked, authority=_authority())
    with pytest.raises(ValueError, match="conflict"):
        projector.observe(_access(state=AccessStateV1.TENANT_VISIBLE), authority=_authority())
    with pytest.raises(ValueError, match="stale"):
        projector.observe(
            _access(
                state=AccessStateV1.TENANT_VISIBLE,
                version=revoked.root.payload.authority_version - 1,
            ),
            authority=_authority(),
        )
    projector.observe(
        _access(
            state=AccessStateV1.TENANT_VISIBLE, version=revoked.root.payload.authority_version + 1
        ),
        authority=_authority(),
    )
    projector.observe(SNAPSHOT, authority=_authority())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT access_state FROM ingestion.scope_authorization_heads "
            "WHERE scope_kind='primary'"
        ).fetchone() == ("allowed",)


def test_snapshot_preserves_installation_revocation_until_explicit_correction(connection_factory):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    revoked = _access(state=AccessStateV1.REVOKED)
    connector = _authority().installation.connector_installation_id
    revoked = revoked.model_copy(
        update={
            "root": revoked.root.model_copy(
                update={
                    "payload": revoked.root.payload.model_copy(
                        update={
                            "scope_kind": AccessScopeKindV1.INSTALLATION,
                            "scope_reference_namespace": "connector.installation.id",
                            "scope_reference_value": connector,
                        }
                    )
                }
            )
        }
    )
    projector.observe(revoked, authority=_authority())
    projector.observe(SNAPSHOT, authority=_authority())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT active FROM ingestion.installation_authorization_heads"
        ).fetchone() == (False,)
    corrected = revoked.model_copy(
        update={
            "root": revoked.root.model_copy(
                update={
                    "payload": revoked.root.payload.model_copy(
                        update={
                            "access_state": AccessStateV1.TENANT_VISIBLE,
                            "authority_version": revoked.root.payload.authority_version + 1,
                        }
                    )
                }
            )
        }
    )
    projector.observe(corrected, authority=_authority())
    projector.observe(SNAPSHOT, authority=_authority())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT active FROM ingestion.installation_authorization_heads"
        ).fetchone() == (True,)


def test_explicit_project_restoration_survives_old_snapshot_replay(connection_factory):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    removed = _project_removed()
    projector.observe(removed, authority=_authority())
    restored = removed.model_copy(
        update={
            "root": removed.root.model_copy(
                update={
                    "payload": removed.root.payload.model_copy(
                        update={
                            "transition_kind": ProjectLifecycleTransitionKindV1.RESTORED,
                            "authority_version": removed.root.payload.authority_version + 1,
                        }
                    )
                }
            )
        }
    )
    projector.observe(restored, authority=_authority())
    projector.observe(SNAPSHOT, authority=_authority())
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT lifecycle_state FROM ingestion.primary_lifecycle_heads"
        ).fetchone() == ("active",)


def test_snapshot_rejects_durable_installation_identity_mismatch(connection_factory):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    trusted = _authority().installation
    AuthorizationCoordinator(connection_factory).record_installation(
        InstallationAuthorizationV1(
            tenant_id=trusted.tenant_id,
            source_instance_id=trusted.source_instance_id,
            connector_installation_id="different-installation",
            installation_generation=trusted.installation_generation,
            authority_version=trusted.installation_generation + 1,
            active=True,
        )
    )
    with pytest.raises(PermissionError, match="installation"):
        projector.observe(SNAPSHOT, authority=_authority())


def _native_successor(connect, authority, *, fault=None):
    install = authority.installation
    store = PostgresSourceConnectionStoreV1(connect, tenant_id=install.tenant_id)
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=install.connector_installation_id,
        installation_generation=install.installation_generation,
        canary_item_limit=2,
        commit_transition=store.commit_transition,
    )
    generation = install.installation_generation
    lifecycle.record_authorization_ready(
        installation_generation=generation,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/jira-successor"),
    )
    if fault != "unapproved":
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="synthetic-approved"
        )
        lifecycle.record_scope_selected(installation_generation=generation, scope_ids=("10001",))
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
    if fault == "lifecycle_paused":
        lifecycle.pause(installation_generation=generation)
    if fault == "newer_lifecycle":
        lifecycle.disconnect(installation_generation=generation)
        store.start_successor(
            connector_installation_id=install.connector_installation_id,
            predecessor_generation=generation,
        )
    configuration = AcquisitionInstallationV1(
        tenant_id=install.tenant_id,
        source_instance_id=install.source_instance_id,
        connector_installation_id=install.connector_installation_id,
        installation_generation=generation,
        source_type="jira",
        authority_digest="0" * 64 if fault == "digest" else jira_authority_digest_v1(authority),
        credential_reference="secret://synthetic/jira-successor",
        enabled=fault != "disabled",
    )
    state = PostgresAcquisitionState(connect)
    state.register_installation(configuration, now=datetime.now(UTC))
    if fault == "runtime_paused":
        state.set_paused(
            configuration,
            paused=True,
            operator_id="test",
            reason="pause-proof",
            now=datetime.now(UTC),
        )


def _successor_snapshot():
    authority = _authority(generation=8)
    envelope = SNAPSHOT.model_copy(
        update={
            "root": SNAPSHOT.root.model_copy(
                update={
                    "authority_assertion": SNAPSHOT.authority_assertion.model_copy(
                        update={"installation_generation": 8}
                    )
                }
            )
        }
    )
    return authority, envelope


@pytest.mark.parametrize("denied", [False, True])
def test_verified_native_successor_advances_only_installation_head_on_its_own_clock(
    connection_factory, denied
):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    if denied:
        for control in (
            _access(state=AccessStateV1.REVOKED),
            _item_lifecycle(ItemLifecycleTransitionKindV1.DELETED),
            _project_removed(),
        ):
            projector.observe(control, authority=_authority())
        install = _authority().installation
        AuthorizationCoordinator(connection_factory).record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=install.tenant_id,
                source_instance_id=install.source_instance_id,
                scope_kind="installation",
                reference_namespace="connector.installation.id",
                reference_value=install.connector_installation_id,
                authority_version=2_000_000_000_000_000,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )
    install = _authority().installation
    AuthorizationCoordinator(connection_factory).record_installation(
        InstallationAuthorizationV1(
            tenant_id=install.tenant_id,
            source_instance_id=install.source_instance_id,
            connector_installation_id=install.connector_installation_id,
            installation_generation=7,
            authority_version=9000,
            active=True,
        )
    )
    with connection_factory() as connection:
        before = [
            connection.execute(f"SELECT * FROM ingestion.{table} ORDER BY 1,2,3").fetchall()
            for table in (
                "scope_authorization_heads",
                "primary_lifecycle_heads",
                "item_lifecycle_heads",
            )
        ]
    successor, envelope = _successor_snapshot()
    _native_successor(connection_factory, successor)
    projector.observe(envelope, authority=successor)
    projector.observe(envelope, authority=successor)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT installation_generation,authority_version,active "
            "FROM ingestion.installation_authorization_heads"
        ).fetchone() == (8, 9001, True)
        after = [
            connection.execute(f"SELECT * FROM ingestion.{table} ORDER BY 1,2,3").fetchall()
            for table in (
                "scope_authorization_heads",
                "primary_lifecycle_heads",
                "item_lifecycle_heads",
            )
        ]
    assert before == after
    with pytest.raises(PermissionError, match="installation"):
        projector.observe(SNAPSHOT, authority=_authority())


@pytest.mark.parametrize(
    "fault",
    [
        "absent",
        "unapproved",
        "lifecycle_paused",
        "runtime_paused",
        "disabled",
        "digest",
        "newer_lifecycle",
    ],
)
def test_unverified_successor_cannot_advance_installation_head(connection_factory, fault):
    projector = JiraAuthorizationProjector(connection_factory)
    projector.observe(SNAPSHOT, authority=_authority())
    successor, envelope = _successor_snapshot()
    if fault != "absent":
        _native_successor(connection_factory, successor, fault=fault)
    with pytest.raises(PermissionError, match="successor"):
        projector.observe(envelope, authority=successor)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT installation_generation FROM ingestion.installation_authorization_heads"
        ).fetchone() == (7,)
