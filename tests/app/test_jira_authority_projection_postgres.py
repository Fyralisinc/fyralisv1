from __future__ import annotations

from pathlib import Path

import pytest

from fyralis.app.jira_authority import JiraAuthorizationProjector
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
    *, state: AccessStateV1, version: int = 2_000_000_000_000_000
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
                scope_kind=AccessScopeKindV1.PROJECT,
                scope_reference_namespace="jira.project.id",
                scope_reference_value="10001",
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
