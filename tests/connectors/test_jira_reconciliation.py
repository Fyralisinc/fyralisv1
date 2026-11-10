from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.jira_authority import JiraAuthorizationProjector
from fyralis.connectors.jira import (
    JiraConfirmedDeletionV1,
    JiraConfirmedProjectRemovalV1,
    JiraInventoryIssueV1,
    JiraReconciliationInventoryV1,
    JiraReconciliationRequestV1,
    JiraResourcePageV1,
    JiraRestrictiveAccessFactV1,
    build_jira_reconciliation_inventory_v1,
    deserialize_jira_reconciliation_request_v1,
    normalize_jira_resource_page_v1,
    plan_jira_reconciliation_v1,
    serialize_jira_reconciliation_request_v1,
)
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
    RawCaptureCommandV2,
    RawCaptureMessageV2,
    RawDeliveryV1,
    RawObjectReceiptV2,
    capture_raw_page_v2,
    deliver_raw_message_v1,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ProducerVersionsV1,
    ProjectLifecycleTransitionEnvelopeV1,
    TrustedJiraProjectAccessV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_jira_normalization_delivery import _authority

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).parents[2]


@dataclass(frozen=True)
class _Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _message(*, generation: int = 7) -> RawCaptureMessageV2:
    receipt = RawObjectReceiptV2(
        object_key="raw/v2/" + "1" * 64,
        content_digest="2" * 64,
        content_length=100,
    )
    return RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="jira:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=generation,
        capture_id="3" * 32,
        ingress_kind="jira_reconciliation",
        resource_kind="jira_reconciliation_inventory",
        resource_id="installation/installation-synthetic",
        stream_name="fyralis.v1.raw.jira",
        object_key=receipt.object_key,
        object_content_digest=receipt.content_digest,
        object_content_length=receipt.content_length,
    )


def _delivery() -> RawDeliveryV1:
    return RawDeliveryV1(
        stream_name="fyralis.v1.raw.jira", partition=2, offset=91, message=b"{}"
    )


def _versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="jira-governed-v1",
        parser_version="jira-reconciliation-v1",
        normalizer_version="jira-reconciliation-v1",
    )


def _issue(
    issue_id: int,
    project_id: str = "10001",
    *,
    revision_order: int | None = None,
) -> JiraInventoryIssueV1:
    order = issue_id if revision_order is None else revision_order
    return JiraInventoryIssueV1(
        issue_id=str(issue_id),
        project_id=project_id,
        revision_order=order,
        authority_version=order + 2,
    )


def _inventory(
    *issues: JiraInventoryIssueV1,
    generation: int = 7,
    complete: bool = True,
    project_ids: frozenset[str] = frozenset({"10001"}),
) -> JiraReconciliationInventoryV1:
    return JiraReconciliationInventoryV1(
        installation_generation=generation,
        inventory_authority_version=2_000_000_000_000_000,
        complete=complete,
        project_ids=project_ids,
        issues=issues,
    )


def _plan(previous, current, **kwargs):
    return plan_jira_reconciliation_v1(
        _message(generation=current.installation_generation),
        _delivery(),
        authority=_authority(generation=current.installation_generation),
        producer_versions=_versions(),
        normalized_at=NOW,
        previous=previous,
        current=current,
        **kwargs,
    )


def test_missing_or_incomplete_inventory_never_infers_deletion() -> None:
    previous = _inventory(_issue(20001), _issue(20002))

    missing = _plan(previous, _inventory(_issue(20001)))
    incomplete = _plan(previous, _inventory(_issue(20001), complete=False))
    incomplete_prior = _plan(
        _inventory(_issue(20001), _issue(20002), complete=False),
        _inventory(_issue(20001)),
    )

    assert len(missing.outputs) == 1
    missing_envelope = deserialize_normalized_envelope(missing.outputs[0].payload)
    assert isinstance(missing_envelope.root, AccessTransitionEnvelopeV1)
    assert missing_envelope.root.payload.access_state is AccessStateV1.UNKNOWN
    assert missing.unconfirmed_missing_issue_ids == ("20002",)
    assert incomplete.outputs == ()
    assert incomplete.inventory_complete is False
    assert incomplete.unconfirmed_missing_issue_ids == ()
    assert incomplete_prior.inventory_complete is False
    assert incomplete_prior.outputs == ()
    assert incomplete_prior.unconfirmed_missing_issue_ids == ()


def test_complete_inventory_is_built_only_from_verified_project_page_chains() -> None:
    first_raw = json.dumps(
        {
            "isLast": False,
            "issues": [_rich_issue(20001)],
            "nextPageToken": "next-a",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    final_raw = json.dumps(
        {"isLast": True, "issues": [_rich_issue(20002)], "nextPageToken": None},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    pages = (
        JiraResourcePageV1(
            installation_generation=7,
            resource_kind="jira_project_issues",
            resource_id="project/10001",
            request_cursor=None,
            next_cursor="next-a",
            complete=False,
            raw_response=first_raw,
            raw_digest=hashlib.sha256(first_raw).hexdigest(),
        ),
        JiraResourcePageV1(
            installation_generation=7,
            resource_kind="jira_project_issues",
            resource_id="project/10001",
            request_cursor="next-a",
            next_cursor=None,
            complete=True,
            raw_response=final_raw,
            raw_digest=hashlib.sha256(final_raw).hexdigest(),
        ),
    )

    inventory = build_jira_reconciliation_inventory_v1(
        pages,
        installation_generation=7,
        project_ids=frozenset({"10001"}),
        inventory_authority_version=2_000_000_000_000_000,
    )

    assert inventory.complete is True
    assert [item.issue_id for item in inventory.issues] == ["20001", "20002"]
    with pytest.raises(ValueError, match="complete page chain"):
        build_jira_reconciliation_inventory_v1(
            pages[:1],
            installation_generation=7,
            project_ids=frozenset({"10001"}),
            inventory_authority_version=2_000_000_000_000_000,
        )
    with pytest.raises(ValueError, match="cursor chain"):
        build_jira_reconciliation_inventory_v1(
            (pages[0], pages[1].model_copy(update={"request_cursor": "wrong"})),
            installation_generation=7,
            project_ids=frozenset({"10001"}),
            inventory_authority_version=2_000_000_000_000_000,
        )


def test_reconciliation_manifest_is_strict_canonical_and_uses_the_raw_normalizer() -> None:
    request = JiraReconciliationRequestV1(
        previous=_inventory(_issue(20001), _issue(20002)),
        current=_inventory(_issue(20001)),
        confirmed_deletions=(
            JiraConfirmedDeletionV1(
                issue_id="20002",
                authority_version=20_005,
                confirmation_kind="provider_delete_event",
                provider_event_digest="8" * 64,
            ),
        ),
    )
    raw = serialize_jira_reconciliation_request_v1(request)
    reordered = request.model_copy(
        update={
            "previous": request.previous.model_copy(
                update={"issues": tuple(reversed(request.previous.issues))}
            )
        }
    )
    message = _message().model_copy(
        update={
            "object_content_digest": hashlib.sha256(raw).hexdigest(),
            "object_content_length": len(raw),
        }
    )

    outputs = normalize_jira_resource_page_v1(
        message,
        raw,
        _delivery(),
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )

    assert deserialize_jira_reconciliation_request_v1(raw) == request
    assert serialize_jira_reconciliation_request_v1(reordered) == raw
    assert len(outputs) == 1
    assert outputs[0].stream_name == "fyralis.v1.normalized.jira"
    assert isinstance(
        deserialize_normalized_envelope(outputs[0].payload).root,
        ItemLifecycleTransitionEnvelopeV1,
    )
    with pytest.raises(ValueError, match="canonical"):
        deserialize_jira_reconciliation_request_v1(raw + b" ")
    with pytest.raises(ValueError, match="contract"):
        deserialize_jira_reconciliation_request_v1(
            raw[:-1] + b',"unexpected":true}'
        )


def test_reconciliation_manifest_crosses_raw_custody_and_normalized_delivery() -> None:
    request = JiraReconciliationRequestV1(
        previous=_inventory(_issue(20001), _issue(20002)),
        current=_inventory(_issue(20001)),
        confirmed_deletions=(
            JiraConfirmedDeletionV1(
                issue_id="20002",
                authority_version=20_005,
                confirmation_kind="provider_delete_event",
                provider_event_digest="9" * 64,
            ),
        ),
    )
    raw = serialize_jira_reconciliation_request_v1(request)
    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    command = RawCaptureCommandV2(
        tenant_id="tenant-synthetic",
        source_instance_id="jira:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="a" * 32,
        ingress_kind="jira_reconciliation",
        resource_kind="jira_reconciliation_inventory",
        resource_id="installation/installation-synthetic",
        stream_name="fyralis.v1.raw.jira",
    )
    capture_raw_page_v2(
        command,
        _Page(7, raw, hashlib.sha256(raw).hexdigest()),
        objects=objects,
        broker=raw_broker,
    )
    normalized_broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.jira",
        partition=0,
        offset=0,
        message=raw_broker.messages[0],
    )

    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=normalized_broker,
        offsets=offsets,
        normalizer=lambda message, page, delivered: normalize_jira_resource_page_v1(
            message,
            page,
            delivered,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        ),
    )

    assert receipt.outcome == "normalized"
    assert offsets.committed("fyralis.v1.raw.jira", 0) == 0
    assert len(normalized_broker.messages) == 1


def test_only_explicit_provider_deletion_confirmation_emits_delete() -> None:
    previous = _inventory(_issue(20001), _issue(20002))
    fact = JiraConfirmedDeletionV1(
        issue_id="20002",
        authority_version=20_005,
        confirmation_kind="provider_delete_event",
        provider_event_digest=hashlib.sha256(b"delete:20002").hexdigest(),
    )

    plan = _plan(previous, _inventory(_issue(20001)), confirmed_deletions=(fact,))

    assert plan.unconfirmed_missing_issue_ids == ()
    assert len(plan.outputs) == 1
    envelope = deserialize_normalized_envelope(plan.outputs[0].payload)
    assert isinstance(envelope.root, ItemLifecycleTransitionEnvelopeV1)
    assert envelope.root.payload.source_item_key == "20002"
    assert envelope.root.payload.transition_kind is ItemLifecycleTransitionKindV1.DELETED


def test_newer_move_is_emitted_but_same_revision_project_change_conflicts() -> None:
    authority = _authority().model_copy(
        update={
            "allowed_project_ids": frozenset({"10001", "10002"}),
            "accepted_project_access": (
                *_authority().accepted_project_access,
                _authority().accepted_project_access[0].model_copy(
                    update={"project_id": "10002"}
                ),
            ),
        }
    )
    previous = _inventory(
        _issue(20001, revision_order=10),
        project_ids=frozenset({"10001", "10002"}),
    )
    current = _inventory(
        _issue(20001, "10002", revision_order=11),
        project_ids=frozenset({"10001", "10002"}),
    )

    moved = plan_jira_reconciliation_v1(
        _message(),
        _delivery(),
        authority=authority,
        producer_versions=_versions(),
        normalized_at=NOW,
        previous=previous,
        current=current,
    )
    conflict = plan_jira_reconciliation_v1(
        _message(),
        _delivery(),
        authority=authority,
        producer_versions=_versions(),
        normalized_at=NOW,
        previous=previous,
        current=_inventory(
            _issue(20001, "10002", revision_order=10),
            project_ids=frozenset({"10001", "10002"}),
        ),
    )

    envelope = deserialize_normalized_envelope(moved.outputs[0].payload)
    assert isinstance(envelope.root, ItemLifecycleTransitionEnvelopeV1)
    assert envelope.root.payload.transition_kind is ItemLifecycleTransitionKindV1.MOVED
    assert envelope.root.payload.destination_primary_object_claim is not None
    assert envelope.root.payload.destination_primary_object_claim.reference_value == "10002"
    assert conflict.outputs == ()
    assert conflict.conflicting_issue_ids == ("20001",)


def test_planned_move_applies_after_snapshot_without_equal_version_conflict(
    connection_factory,
) -> None:
    snapshot = deserialize_normalized_envelope(
        (
            ROOT
            / "tests/connectors/fixtures/jira/acquisition_v1/expected_normalized_page_1.json"
        )
        .read_bytes()
        .rstrip(b"\n")
    )
    assert snapshot.root.payload.revision_order is not None
    prior_order = snapshot.root.payload.revision_order
    base = _authority()
    authority = base.model_copy(
        update={
            "allowed_project_ids": frozenset({"10001", "10002"}),
            "accepted_project_access": (
                *base.accepted_project_access,
                TrustedJiraProjectAccessV1(
                    project_id="10002",
                    access=AccessLabel(
                        tenant_id=base.installation.tenant_id,
                        required_compartments=frozenset({"jira.project:10002"}),
                    ),
                ),
            ),
        }
    )
    plan = plan_jira_reconciliation_v1(
        _message(),
        _delivery(),
        authority=authority,
        producer_versions=_versions(),
        normalized_at=NOW,
        previous=_inventory(_issue(20001, revision_order=prior_order)),
        current=_inventory(
            _issue(20001, "10002", revision_order=prior_order + 1),
            project_ids=frozenset({"10001", "10002"}),
        ),
    )
    projector = JiraAuthorizationProjector(connection_factory)

    projector.observe(snapshot, authority=base)
    projector.observe(deserialize_normalized_envelope(plan.outputs[0].payload), authority=authority)

    with connection_factory() as connection:
        row = connection.execute(
            "SELECT lifecycle_state, destination_reference_value, authority_version "
            "FROM ingestion.item_lifecycle_heads WHERE source_item_key='20001'"
        ).fetchone()
    assert row == ("moved", "10002", prior_order + 3)


def test_restrictive_access_and_confirmed_project_removal_are_independent_controls() -> None:
    access = JiraRestrictiveAccessFactV1(
        scope_kind=AccessScopeKindV1.PROJECT,
        scope_reference_namespace="jira.project.id",
        scope_reference_value="10001",
        authority_version=30,
        access_state=AccessStateV1.RESTRICTED,
        access_digest="4" * 64,
    )
    removal = JiraConfirmedProjectRemovalV1(
        project_id="10001",
        authority_version=31,
        confirmation_kind="approved_allowlist_removal",
        provider_event_digest="5" * 64,
    )

    plan = _plan(
        _inventory(_issue(20001)),
        _inventory(_issue(20001)),
        restrictive_access=(access,),
        confirmed_project_removals=(removal,),
    )

    envelopes = [deserialize_normalized_envelope(output.payload) for output in plan.outputs]
    assert sum(isinstance(item.root, AccessTransitionEnvelopeV1) for item in envelopes) == 2
    assert (
        sum(isinstance(item.root, ProjectLifecycleTransitionEnvelopeV1) for item in envelopes)
        == 1
    )


def test_generation_drift_fails_and_untrusted_destination_is_fenced() -> None:
    with pytest.raises(ValueError, match="generation"):
        _plan(_inventory(_issue(20001), generation=6), _inventory(_issue(20001)))

    moved_out = _plan(
        _inventory(_issue(20001, revision_order=10)),
        _inventory(
            _issue(20001, "10002", revision_order=11),
            project_ids=frozenset({"10001", "10002"}),
        ),
    )
    envelope = deserialize_normalized_envelope(moved_out.outputs[0].payload)
    assert isinstance(envelope.root, AccessTransitionEnvelopeV1)
    assert envelope.root.payload.scope_kind is AccessScopeKindV1.ITEM
    assert envelope.root.payload.access_state is AccessStateV1.UNKNOWN

    with pytest.raises(PermissionError, match="new issue outside current authority"):
        _plan(
            _inventory(),
            _inventory(
                _issue(20002, "10002", revision_order=11),
                project_ids=frozenset({"10001", "10002"}),
            ),
        )


def test_explicit_facts_cannot_target_unobserved_or_contradictory_items() -> None:
    unknown_delete = JiraConfirmedDeletionV1(
        issue_id="29999",
        authority_version=20,
        confirmation_kind="provider_delete_event",
        provider_event_digest="6" * 64,
    )
    present_delete = unknown_delete.model_copy(update={"issue_id": "20001"})
    unknown_access = JiraRestrictiveAccessFactV1(
        scope_kind=AccessScopeKindV1.ITEM,
        scope_reference_namespace="source.item.key",
        scope_reference_value="29999",
        authority_version=21,
        access_state=AccessStateV1.UNKNOWN,
        access_digest="7" * 64,
    )

    with pytest.raises(ValueError, match="not present in the prior inventory"):
        _plan(
            _inventory(_issue(20001)),
            _inventory(_issue(20001)),
            confirmed_deletions=(unknown_delete,),
        )
    with pytest.raises(ValueError, match="contradicts"):
        _plan(
            _inventory(_issue(20001)),
            _inventory(_issue(20001)),
            confirmed_deletions=(present_delete,),
        )
    with pytest.raises(PermissionError, match="outside observed authority"):
        _plan(
            _inventory(_issue(20001)),
            _inventory(_issue(20001)),
            restrictive_access=(unknown_access,),
        )


def test_reconciliation_is_deterministic_at_representative_11301_item_shape() -> None:
    issues = tuple(_issue(20_000 + index) for index in range(11_301))
    previous = _inventory(*issues)
    current = _inventory(*reversed(issues))

    first = _plan(previous, current)
    second = _plan(previous, current)

    assert first == second
    assert first.outputs == ()
    assert first.observed_issue_count == 11_301


def test_representative_11301_issue_shape_replays_deterministically() -> None:
    def replay() -> tuple[int, str]:
        count = 0
        digest = hashlib.sha256()
        for page_number, start in enumerate(range(0, 11_301, 100)):
            page_issues = [
                _rich_issue(20_000 + issue_number)
                for issue_number in range(start, min(start + 100, 11_301))
            ]
            final = start + 100 >= 11_301
            page = {
                "isLast": final,
                "issues": page_issues,
                "nextPageToken": None if final else f"page-{page_number + 1}",
            }
            raw = json.dumps(page, sort_keys=True, separators=(",", ":")).encode()
            message = _message().model_copy(
                update={
                    "capture_id": f"{page_number:032x}",
                    "resource_kind": "jira_project_issues",
                    "resource_id": "project/10001",
                    "object_content_digest": hashlib.sha256(raw).hexdigest(),
                    "object_content_length": len(raw),
                }
            )
            outputs = normalize_jira_resource_page_v1(
                message,
                raw,
                _delivery().model_copy(update={"offset": page_number}),
                authority=_authority(),
                producer_versions=_versions(),
                normalized_at=NOW,
            )
            count += len(outputs)
            for output in outputs:
                digest.update(output.payload)
        return count, digest.hexdigest()

    first = replay()
    second = replay()

    assert first == second
    assert first[0] == 11_301


def _rich_issue(issue_id: int) -> dict[str, object]:
    return {
        "fields": {
            "assignee": None,
            "comment": {"total": 0},
            "created": "2026-08-30T10:00:00+00:00",
            "description": None,
            "issuetype": {"name": "Task"},
            "labels": [],
            "priority": None,
            "project": {"id": "10001", "key": "ATL", "name": "Atlas"},
            "reporter": None,
            "status": {"name": "Open"},
            "summary": f"Synthetic Jira issue {issue_id}",
            "updated": "2026-08-31T21:30:00+00:00",
        },
        "id": str(issue_id),
        "key": f"ATL-{issue_id}",
    }
