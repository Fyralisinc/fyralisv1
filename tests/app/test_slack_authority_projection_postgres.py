from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.ingestion import (
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
)
from fyralis.objects import (
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.ingestion.test_slack_adapter import (
    NOW,
    _authority,
    _descriptor,
    _envelope,
)


def _ready_for_authorization(connection_factory) -> tuple[str, str]:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    from fyralis.ingestion import (
        IngestionCoordinator,
        NormalizedDeliveryV1,
        serialize_normalized_envelope_v1,
    )

    outcome = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="slack-channel-v1",
        accepted_normalizer_version="slack-event-v1",
    ).coordinate_slack_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.slack",
            partition=1,
            offset=2,
            envelope_bytes=serialize_normalized_envelope_v1(_envelope()),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )
    objects = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(NOW))
    for kind, name, namespace, value in (
        (ObjectKind.OTHER, "Synthetic release", "slack.channel.id", "C-ALLOWED"),
        (ObjectKind.PERSON, "Synthetic actor", "slack.user.id", "U1"),
    ):
        objects.register(
            RegisterObjectRequest(
                tenant_id="tenant-synthetic",
                kind=kind,
                canonical_name=name,
                source_reference=SourceReferenceInput(
                    source_instance_id="slack:synthetic", namespace=namespace, value=value
                ),
            ),
            f"slack-authority-{value}",
        )
    result = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="slack-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.completed_pending_authorization == 1
    return outcome.grounding_work_id, str(outcome.evidence_id)


def _deletion() -> NormalizedEnvelopeV1:
    snapshot = _envelope().root
    return NormalizedEnvelopeV1(
        ItemLifecycleTransitionEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
            authority_assertion=snapshot.authority_assertion,
            raw_lineage=snapshot.raw_lineage,
            producer_versions=snapshot.producer_versions,
            command_domain="fyralis.evidence.lifecycle.v1",
            command_id_assertion="slack_control_v1_" + "c" * 64,
            normalized_at=NOW,
            payload=ItemLifecycleTransitionPayloadV1(
                source_item_key="C-ALLOWED:1790870400.000000",
                transition_kind=ItemLifecycleTransitionKindV1.DELETED,
                authority_version=1790870400200000,
                destination_primary_object_claim=None,
            ),
        )
    )


def test_slack_snapshot_promotes_only_after_authorization_and_delete_fences_it(
    connection_factory,
) -> None:
    work_id, evidence_id = _ready_for_authorization(connection_factory)
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870400000000)
    projector.observe(_envelope(), _authority())
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="semantic-worker",
        compartments=frozenset({"engineering"}),
        policy_version=1,
    )

    ready = authorization.evaluate(
        tenant_id="tenant-synthetic", grounding_work_id=work_id, principal=principal
    )
    assert ready.decision == "READY_FOR_THINK"

    projector.observe(_deletion(), _authority())

    assert not authorization.route_is_currently_authorized(
        tenant_id="tenant-synthetic", route_event_id=ready.route_event_id, principal=principal
    )
    assert (
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)).get(
            "tenant-synthetic", evidence_id, principal
        )
        is None
    )


def test_slack_rejects_malformed_lifecycle_identity(connection_factory) -> None:
    deletion = _deletion()
    root = deletion.root
    malformed = deletion.model_copy(
        update={
            "root": root.model_copy(
                update={"payload": root.payload.model_copy(update={"source_item_key": "C-ALLOWED"})}
            )
        }
    )

    with pytest.raises(PermissionError, match="source-item identity is malformed"):
        SlackAuthorizationProjector(connection_factory).observe(malformed, _authority())


def test_slack_snapshot_requires_exact_authority_reconciliation(connection_factory) -> None:
    with pytest.raises(PermissionError, match="must be reconciled before item projection"):
        SlackAuthorizationProjector(connection_factory).observe(_envelope(), _authority())


def test_installation_generation_change_fences_stored_slack_evidence(
    connection_factory,
) -> None:
    work_id, evidence_id = _ready_for_authorization(connection_factory)
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870400000000)
    projector.observe(_envelope(), _authority())
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="semantic-worker",
        compartments=frozenset({"engineering"}),
        policy_version=1,
    )
    ready = authorization.evaluate(
        tenant_id="tenant-synthetic", grounding_work_id=work_id, principal=principal
    )
    assert ready.decision == "READY_FOR_THINK"
    changed = _authority().model_copy(
        update={
            "installation": _authority().installation.model_copy(
                update={"installation_generation": 4}
            )
        }
    )

    projector.reconcile_authority(changed, authority_version=1790870400300000)

    assert not authorization.route_is_currently_authorized(
        tenant_id="tenant-synthetic", route_event_id=ready.route_event_id, principal=principal
    )
    assert (
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)).get(
            "tenant-synthetic", evidence_id, principal
        )
        is None
    )


def test_channel_narrowing_removal_and_workspace_disconnect_fence_stored_evidence(
    connection_factory,
) -> None:
    work_id, evidence_id = _ready_for_authorization(connection_factory)
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870400000000)
    projector.observe(_envelope(), _authority())
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="semantic-worker",
        compartments=frozenset({"engineering"}),
        policy_version=1,
    )
    ready = authorization.evaluate(
        tenant_id="tenant-synthetic", grounding_work_id=work_id, principal=principal
    )
    assert ready.decision == "READY_FOR_THINK"
    base = _authority()
    narrowed_access = base.accepted_channel_access[0].model_copy(
        update={
            "access": base.accepted_channel_access[0].access.model_copy(
                update={"required_compartments": frozenset({"engineering", "security"})}
            )
        }
    )

    projector.reconcile_authority(
        base.model_copy(update={"accepted_channel_access": (narrowed_access,)}),
        authority_version=1790870400300000,
    )

    assert not authorization.route_is_currently_authorized(
        tenant_id="tenant-synthetic", route_event_id=ready.route_event_id, principal=principal
    )
    assert (
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)).get(
            "tenant-synthetic", evidence_id, principal
        )
        is None
    )

    other = narrowed_access.model_copy(update={"channel_id": "C-OTHER"})
    removed = base.model_copy(
        update={"allowed_channel_ids": ("C-OTHER",), "accepted_channel_access": (other,)}
    )
    projector.reconcile_authority(removed, authority_version=1790870400400000)
    projector.reconcile_authority(
        removed.model_copy(
            update={"installation": removed.installation.model_copy(update={"active": False})}
        ),
        authority_version=1790870400500000,
    )

    with connection_factory() as connection:
        channel = connection.execute(
            """SELECT lifecycle_state FROM ingestion.primary_lifecycle_heads
               WHERE tenant_id=%s AND source_instance_id=%s
                 AND reference_namespace='slack.channel.id' AND reference_value='C-ALLOWED'""",
            ("tenant-synthetic", "slack:synthetic"),
        ).fetchone()
        installation = connection.execute(
            """SELECT active FROM ingestion.installation_authorization_heads
               WHERE tenant_id=%s AND source_instance_id=%s""",
            ("tenant-synthetic", "slack:synthetic"),
        ).fetchone()
    assert channel == ("removed",)
    assert installation == (False,)


def test_out_of_order_messages_do_not_rewrite_shared_channel_authority(
    connection_factory,
) -> None:
    projector = SlackAuthorizationProjector(connection_factory)
    projector.reconcile_authority(_authority(), authority_version=1790870500000000)
    newer = _envelope()
    root = newer.root
    older = newer.model_copy(
        update={
            "root": root.model_copy(
                update={
                    "payload": root.payload.model_copy(
                        update={
                            "source_item_key": "C-ALLOWED:1790870300.000000",
                            "revision_key": "1790870300.000000",
                            "revision_order": 1790870300000000,
                            "source_created_at": NOW - timedelta(seconds=100),
                            "source_updated_at": NOW - timedelta(seconds=100),
                            "source_locator": ("slack://T-SYNTHETIC/C-ALLOWED/1790870300.000000"),
                            "attributes": (
                                ("slack_channel_id", "C-ALLOWED"),
                                ("slack_thread_timestamp", "1790870300.000000"),
                            ),
                        }
                    )
                }
            )
        }
    )

    projector.observe(newer, _authority())
    projector.observe(older, _authority())

    with connection_factory() as connection:
        channel = connection.execute(
            """SELECT authority_version, lifecycle_state
               FROM ingestion.primary_lifecycle_heads
               WHERE tenant_id=%s AND source_instance_id=%s
                 AND reference_namespace='slack.channel.id' AND reference_value='C-ALLOWED'""",
            ("tenant-synthetic", "slack:synthetic"),
        ).fetchone()
        items = connection.execute(
            """SELECT source_item_key, lifecycle_state
               FROM ingestion.item_lifecycle_heads
               WHERE tenant_id=%s AND source_instance_id=%s ORDER BY source_item_key""",
            ("tenant-synthetic", "slack:synthetic"),
        ).fetchall()
    assert channel == (1790870500000000, "active")
    assert items == [
        ("C-ALLOWED:1790870300.000000", "active"),
        ("C-ALLOWED:1790870400.000000", "active"),
    ]
