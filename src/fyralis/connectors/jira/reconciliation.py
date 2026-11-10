from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal, cast

from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.foundation import Contract
from fyralis.ingestion import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AccessTransitionPayloadV1,
    AuthorityAssertionV1,
    ItemLifecycleTransitionEnvelopeV1,
    ItemLifecycleTransitionKindV1,
    ItemLifecycleTransitionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    ProjectLifecycleTransitionEnvelopeV1,
    ProjectLifecycleTransitionKindV1,
    ProjectLifecycleTransitionPayloadV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedJiraAuthorityV1,
    serialize_normalized_envelope_v1,
)

from .governed import JiraResourcePageV1

JiraReconciliationCaptureMessage = RawCaptureMessageV2 | RawCaptureMessageV3

JiraId = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class JiraInventoryIssueV1(Contract):
    issue_id: JiraId
    project_id: JiraId
    revision_order: Annotated[int, Field(ge=0)]
    authority_version: PositiveInteger

    @model_validator(mode="after")
    def authority_follows_snapshot(self) -> JiraInventoryIssueV1:
        if self.authority_version <= self.revision_order + 1:
            raise ValueError("Jira issue authority must follow its snapshot authority")
        return self


class JiraReconciliationInventoryV1(Contract):
    schema_version: Literal["jira-reconciliation-inventory-v1"] = (
        "jira-reconciliation-inventory-v1"
    )
    installation_generation: PositiveInteger
    inventory_authority_version: PositiveInteger
    complete: bool
    project_ids: Annotated[frozenset[JiraId], Field(min_length=1, max_length=100)]
    issues: tuple[JiraInventoryIssueV1, ...]

    @field_validator("issues")
    @classmethod
    def issue_ids_are_unique(
        cls, issues: tuple[JiraInventoryIssueV1, ...]
    ) -> tuple[JiraInventoryIssueV1, ...]:
        identifiers = [issue.issue_id for issue in issues]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Jira reconciliation issue IDs must be unique")
        return tuple(sorted(issues, key=lambda issue: issue.issue_id))

    @model_validator(mode="after")
    def issue_projects_are_declared(self) -> JiraReconciliationInventoryV1:
        if any(issue.project_id not in self.project_ids for issue in self.issues):
            raise ValueError("Jira reconciliation issue Project is absent from inventory")
        if any(
            issue.authority_version >= self.inventory_authority_version
            for issue in self.issues
        ):
            raise ValueError("Jira inventory authority must follow all item authority")
        return self


class JiraConfirmedDeletionV1(Contract):
    issue_id: JiraId
    authority_version: PositiveInteger
    confirmation_kind: Literal["provider_delete_event"]
    provider_event_digest: Sha256Hex


class JiraConfirmedProjectRemovalV1(Contract):
    project_id: JiraId
    authority_version: PositiveInteger
    confirmation_kind: Literal["approved_allowlist_removal", "provider_project_removed"]
    provider_event_digest: Sha256Hex


class JiraRestrictiveAccessFactV1(Contract):
    scope_kind: AccessScopeKindV1
    scope_reference_namespace: str
    scope_reference_value: str
    authority_version: PositiveInteger
    access_state: Literal[
        AccessStateV1.RESTRICTED,
        AccessStateV1.PRIVATE,
        AccessStateV1.REVOKED,
        AccessStateV1.UNKNOWN,
    ]
    access_digest: Sha256Hex

    @model_validator(mode="after")
    def reference_matches_scope(self) -> JiraRestrictiveAccessFactV1:
        expected = {
            AccessScopeKindV1.INSTALLATION: "connector.installation.id",
            AccessScopeKindV1.PROJECT: "jira.project.id",
            AccessScopeKindV1.ITEM: "source.item.key",
        }[self.scope_kind]
        if self.scope_reference_namespace != expected:
            raise ValueError("Jira access fact namespace does not match its scope")
        return self


class JiraReconciliationPlanV1(Contract):
    schema_version: Literal["jira-reconciliation-plan-v1"] = "jira-reconciliation-plan-v1"
    inventory_complete: bool
    observed_issue_count: Annotated[int, Field(ge=0)]
    outputs: tuple[NormalizationOutputV1, ...]
    unconfirmed_missing_issue_ids: tuple[JiraId, ...]
    conflicting_issue_ids: tuple[JiraId, ...]


class JiraReconciliationRequestV1(Contract):
    schema_version: Literal["jira-reconciliation-request-v1"] = (
        "jira-reconciliation-request-v1"
    )
    previous: JiraReconciliationInventoryV1
    current: JiraReconciliationInventoryV1
    confirmed_deletions: tuple[JiraConfirmedDeletionV1, ...] = ()
    confirmed_project_removals: tuple[JiraConfirmedProjectRemovalV1, ...] = ()
    restrictive_access: tuple[JiraRestrictiveAccessFactV1, ...] = ()


def serialize_jira_reconciliation_request_v1(value: JiraReconciliationRequestV1) -> bytes:
    payload = value.model_dump(mode="json")
    for name in ("previous", "current"):
        inventory = payload[name]
        inventory["project_ids"] = sorted(inventory["project_ids"])
        inventory["issues"] = sorted(inventory["issues"], key=lambda item: item["issue_id"])
    payload["confirmed_deletions"] = sorted(
        payload["confirmed_deletions"],
        key=lambda item: (item["authority_version"], item["issue_id"]),
    )
    payload["confirmed_project_removals"] = sorted(
        payload["confirmed_project_removals"],
        key=lambda item: (item["authority_version"], item["project_id"]),
    )
    payload["restrictive_access"] = sorted(
        payload["restrictive_access"],
        key=lambda item: (
            item["authority_version"],
            item["scope_kind"],
            item["scope_reference_value"],
        ),
    )
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def deserialize_jira_reconciliation_request_v1(payload: bytes) -> JiraReconciliationRequestV1:
    if not isinstance(payload, bytes):
        raise TypeError("Jira reconciliation request must be bytes")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate Jira reconciliation field")
            result[key] = value
        return result

    try:
        json.loads(payload, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("invalid Jira reconciliation request JSON") from error
    try:
        request = JiraReconciliationRequestV1.model_validate_json(payload, strict=True)
    except ValidationError as error:
        raise ValueError("invalid Jira reconciliation request contract") from error
    if serialize_jira_reconciliation_request_v1(request) != payload:
        raise ValueError("invalid Jira reconciliation request canonical bytes")
    return request


def build_jira_reconciliation_inventory_v1(
    pages: tuple[JiraResourcePageV1, ...],
    *,
    installation_generation: int,
    project_ids: frozenset[str],
    inventory_authority_version: int,
) -> JiraReconciliationInventoryV1:
    """Earn a complete inventory from exact governed Project page chains."""

    grouped: dict[str, list[JiraResourcePageV1]] = {
        project_id: [] for project_id in project_ids
    }
    for page in pages:
        if page.installation_generation != installation_generation:
            raise ValueError("Jira inventory page installation generation drift")
        if page.resource_kind != "jira_project_issues":
            raise ValueError("Jira inventory accepts only Project issue pages")
        project_id = _project_id_from_resource(page.resource_id)
        if project_id not in grouped:
            raise PermissionError("Jira inventory page is outside the declared Projects")
        grouped[project_id].append(page)

    issues: list[JiraInventoryIssueV1] = []
    for project_id in sorted(project_ids):
        chain = grouped[project_id]
        if not chain or not chain[-1].complete:
            raise ValueError("Jira inventory Project lacks a complete page chain")
        expected_cursor: str | None = None
        for index, page in enumerate(chain):
            if page.request_cursor != expected_cursor:
                raise ValueError("Jira inventory cursor chain is discontinuous")
            if page.complete != (index == len(chain) - 1):
                raise ValueError("Jira inventory complete page chain has trailing pages")
            if page.complete and page.next_cursor is not None:
                raise ValueError("Jira inventory terminal page retains a cursor")
            if not page.complete and not page.next_cursor:
                raise ValueError("Jira inventory nonterminal page lacks a cursor")
            if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
                raise ValueError("Jira inventory page failed digest verification")
            decoded = _decode_inventory_page(page.raw_response)
            if decoded["isLast"] is not page.complete:
                raise ValueError("Jira inventory page completion disagrees with captured metadata")
            if decoded.get("nextPageToken") != page.next_cursor:
                raise ValueError("Jira inventory cursor disagrees with captured metadata")
            for value in cast(list[object], decoded["issues"]):
                if type(value) is not dict or type(value.get("fields")) is not dict:
                    raise ValueError("Jira inventory contains a malformed issue")
                fields = value["fields"]
                project = fields.get("project")
                if type(project) is not dict or project.get("id") != project_id:
                    raise ValueError("Jira inventory issue escaped its Project")
                issue_id = value.get("id")
                updated = fields.get("updated")
                if type(issue_id) is not str or type(updated) is not str:
                    raise ValueError("Jira inventory issue identity or revision is malformed")
                try:
                    updated_at = datetime.fromisoformat(updated)
                except ValueError as error:
                    raise ValueError("Jira inventory issue revision is malformed") from error
                if updated_at.tzinfo is None or updated_at.utcoffset() is None:
                    raise ValueError("Jira inventory issue revision is timezone-naive")
                revision_order = _unix_microseconds(updated_at)
                issues.append(
                    JiraInventoryIssueV1(
                        issue_id=issue_id,
                        project_id=project_id,
                        revision_order=revision_order,
                        authority_version=inventory_authority_version - 1,
                    )
                )
            expected_cursor = page.next_cursor

    return JiraReconciliationInventoryV1(
        installation_generation=installation_generation,
        inventory_authority_version=inventory_authority_version,
        complete=True,
        project_ids=project_ids,
        issues=tuple(issues),
    )


def _decode_inventory_page(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate Jira inventory field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("malformed Jira inventory page") from error
    if (
        type(value) is not dict
        or set(value) - {"isLast", "issues", "nextPageToken"}
        or type(value.get("isLast")) is not bool
        or type(value.get("issues")) is not list
    ):
        raise ValueError("malformed Jira inventory page")
    token = value.get("nextPageToken")
    if token is not None and type(token) is not str:
        raise ValueError("malformed Jira inventory cursor")
    return value


def _project_id_from_resource(value: str) -> str:
    parts = value.split("/")
    if len(parts) != 2 or parts[0] != "project" or not parts[1]:
        raise ValueError("malformed Jira inventory Project resource")
    return parts[1]


def _unix_microseconds(value: datetime) -> int:
    delta = value.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def plan_jira_reconciliation_v1(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    *,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
    previous: JiraReconciliationInventoryV1,
    current: JiraReconciliationInventoryV1,
    confirmed_deletions: tuple[JiraConfirmedDeletionV1, ...] = (),
    confirmed_project_removals: tuple[JiraConfirmedProjectRemovalV1, ...] = (),
    restrictive_access: tuple[JiraRestrictiveAccessFactV1, ...] = (),
) -> JiraReconciliationPlanV1:
    """Plan only controls justified by complete inventory or explicit restrictive facts."""

    _validate_context(message, delivery, authority, normalized_at, previous, current)
    prior = {issue.issue_id: issue for issue in previous.issues}
    observed = {issue.issue_id: issue for issue in current.issues}
    complete_pair = previous.complete and current.complete
    outputs: list[NormalizationOutputV1] = []
    conflicts: list[str] = []
    _reject_duplicate_facts(
        confirmed_deletions, confirmed_project_removals, restrictive_access
    )

    for access_fact in sorted(
        restrictive_access,
        key=lambda value: (
            value.authority_version,
            value.scope_kind.value,
            value.scope_reference_value,
        ),
    ):
        _validate_access_fact(access_fact, authority, previous, current)
        outputs.append(
            _access_output(
                message,
                delivery,
                authority,
                producer_versions,
                normalized_at,
                access_fact,
            )
        )

    for issue_id in sorted(observed.keys() - prior.keys()):
        if observed[issue_id].project_id not in authority.allowed_project_ids:
            raise PermissionError("Jira reconciliation found a new issue outside current authority")

    if complete_pair:
        for issue_id in sorted(prior.keys() & observed.keys()):
            before = prior[issue_id]
            after = observed[issue_id]
            if before.project_id == after.project_id:
                continue
            if after.revision_order <= before.revision_order:
                conflicts.append(issue_id)
                continue
            if after.project_id not in authority.allowed_project_ids:
                digest = hashlib.sha256(
                    f"moved-out:{issue_id}:{after.project_id}:{after.revision_order}".encode()
                ).hexdigest()
                outputs.append(
                    _access_output(
                        message,
                        delivery,
                        authority,
                        producer_versions,
                        normalized_at,
                        JiraRestrictiveAccessFactV1(
                            scope_kind=AccessScopeKindV1.ITEM,
                            scope_reference_namespace="source.item.key",
                            scope_reference_value=issue_id,
                            authority_version=after.authority_version,
                            access_state=AccessStateV1.UNKNOWN,
                            access_digest=digest,
                        ),
                    )
                )
                continue
            outputs.append(
                _move_output(
                    message,
                    delivery,
                    authority,
                    producer_versions,
                    normalized_at,
                    after,
                )
            )

    confirmed_deleted = {fact.issue_id for fact in confirmed_deletions}
    for deletion_fact in sorted(
        confirmed_deletions, key=lambda value: (value.authority_version, value.issue_id)
    ):
        if deletion_fact.issue_id not in prior:
            raise ValueError("confirmed Jira deletion is not present in the prior inventory")
        if deletion_fact.issue_id in observed:
            raise ValueError("confirmed Jira deletion contradicts the current inventory")
        if deletion_fact.authority_version <= prior[deletion_fact.issue_id].revision_order + 1:
            raise ValueError("confirmed Jira deletion authority does not follow its snapshot")
        outputs.append(
            _deletion_output(
                message,
                delivery,
                authority,
                producer_versions,
                normalized_at,
                deletion_fact,
            )
        )

    for removal_fact in sorted(
        confirmed_project_removals,
        key=lambda value: (value.authority_version, value.project_id),
    ):
        if (
            removal_fact.project_id not in previous.project_ids
            and removal_fact.project_id not in authority.allowed_project_ids
        ):
            raise ValueError("confirmed Jira Project removal is outside observed authority")
        outputs.extend(
            _project_removal_outputs(
                message,
                delivery,
                authority,
                producer_versions,
                normalized_at,
                removal_fact,
            )
        )

    missing = (
        tuple(sorted((prior.keys() - observed.keys()) - confirmed_deleted))
        if complete_pair
        else ()
    )
    for issue_id in missing:
        digest = hashlib.sha256(
            f"jira-missing:{issue_id}:{current.inventory_authority_version}".encode()
        ).hexdigest()
        outputs.append(
            _access_output(
                message,
                delivery,
                authority,
                producer_versions,
                normalized_at,
                JiraRestrictiveAccessFactV1(
                    scope_kind=AccessScopeKindV1.ITEM,
                    scope_reference_namespace="source.item.key",
                    scope_reference_value=issue_id,
                    authority_version=current.inventory_authority_version,
                    access_state=AccessStateV1.UNKNOWN,
                    access_digest=digest,
                ),
            )
        )
    return JiraReconciliationPlanV1(
        inventory_complete=complete_pair,
        observed_issue_count=len(current.issues),
        outputs=tuple(outputs),
        unconfirmed_missing_issue_ids=missing,
        conflicting_issue_ids=tuple(sorted(conflicts)),
    )


def _reject_duplicate_facts(
    deletions: tuple[JiraConfirmedDeletionV1, ...],
    removals: tuple[JiraConfirmedProjectRemovalV1, ...],
    access: tuple[JiraRestrictiveAccessFactV1, ...],
) -> None:
    deletion_ids = [item.issue_id for item in deletions]
    removal_ids = [item.project_id for item in removals]
    access_ids = [
        (item.scope_kind, item.scope_reference_namespace, item.scope_reference_value)
        for item in access
    ]
    if len(deletion_ids) != len(set(deletion_ids)):
        raise ValueError("duplicate Jira deletion confirmation")
    if len(removal_ids) != len(set(removal_ids)):
        raise ValueError("duplicate Jira Project removal confirmation")
    if len(access_ids) != len(set(access_ids)):
        raise ValueError("duplicate Jira restrictive access fact")


def _validate_access_fact(
    fact: JiraRestrictiveAccessFactV1,
    authority: TrustedJiraAuthorityV1,
    previous: JiraReconciliationInventoryV1,
    current: JiraReconciliationInventoryV1,
) -> None:
    if fact.scope_kind is AccessScopeKindV1.INSTALLATION:
        valid = (
            fact.scope_reference_value
            == authority.installation.connector_installation_id
        )
    elif fact.scope_kind is AccessScopeKindV1.PROJECT:
        valid = fact.scope_reference_value in (
            previous.project_ids | current.project_ids | authority.allowed_project_ids
        )
    else:
        valid = fact.scope_reference_value in {
            *(item.issue_id for item in previous.issues),
            *(item.issue_id for item in current.issues),
        }
    if not valid:
        raise PermissionError("Jira restrictive access fact is outside observed authority")


def _validate_context(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    normalized_at: datetime,
    previous: JiraReconciliationInventoryV1,
    current: JiraReconciliationInventoryV1,
) -> None:
    installation = authority.installation
    generations = {
        message.installation_generation,
        installation.installation_generation,
        previous.installation_generation,
        current.installation_generation,
    }
    if len(generations) != 1:
        raise ValueError("Jira reconciliation installation generation drift")
    if (
        not installation.active
        or installation.source_type != "jira"
        or message.tenant_id != installation.tenant_id
        or message.source_instance_id != installation.source_instance_id
        or message.connector_installation_id != installation.connector_installation_id
    ):
        raise PermissionError("Jira reconciliation authority mismatch")
    if message.resource_kind != "jira_reconciliation_inventory":
        raise ValueError("Jira reconciliation requires an inventory capture")
    if message.stream_name != delivery.stream_name:
        raise ValueError("Jira reconciliation delivery stream mismatch")
    if normalized_at.tzinfo is None or normalized_at.utcoffset() is None:
        raise ValueError("normalized_at must be timezone-aware")


@dataclass(frozen=True)
class _EnvelopeHeader:
    authority_assertion: AuthorityAssertionV1
    raw_lineage: RawLineageV1
    producer_versions: ProducerVersionsV1
    normalized_at: datetime


def _header(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> _EnvelopeHeader:
    installation = authority.installation
    return _EnvelopeHeader(
        authority_assertion=AuthorityAssertionV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            source_type="jira",
        ),
        raw_lineage=RawLineageV1(
            raw_object_key=message.object_key,
            raw_content_digest_algorithm="sha256",
            raw_content_digest=message.object_content_digest,
            raw_topic=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            ingress_kind=message.ingress_kind,
            delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
        ),
        producer_versions=producer_versions,
        normalized_at=normalized_at,
    )


def _output(envelope: NormalizedEnvelopeV1) -> NormalizationOutputV1:
    payload = serialize_normalized_envelope_v1(envelope)
    digest = hashlib.sha256(payload).hexdigest()
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.jira",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=digest,
        payload=payload,
    )


def _command_assertion(domain: str, payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"jira_control_v1_{hashlib.sha256(f'{domain}:{encoded}'.encode()).hexdigest()}"


def _access_output(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    fact: JiraRestrictiveAccessFactV1,
) -> NormalizationOutputV1:
    payload = AccessTransitionPayloadV1(
        scope_kind=fact.scope_kind,
        scope_reference_namespace=fact.scope_reference_namespace,
        scope_reference_value=fact.scope_reference_value,
        authority_version=fact.authority_version,
        access_state=AccessStateV1(fact.access_state),
        access_digest=fact.access_digest,
    )
    domain = "fyralis.evidence.authorization.v1"
    header = _header(message, delivery, authority, versions, normalized_at)
    return _output(
        NormalizedEnvelopeV1(
            AccessTransitionEnvelopeV1(
                schema_version=1,
                authority_assertion=header.authority_assertion,
                raw_lineage=header.raw_lineage,
                producer_versions=header.producer_versions,
                normalized_at=header.normalized_at,
                record_kind=NormalizedRecordKindV1.ACCESS_TRANSITION,
                command_domain=domain,
                command_id_assertion=_command_assertion(domain, payload.model_dump(mode="json")),
                payload=payload,
            )
        )
    )


def _move_output(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    issue: JiraInventoryIssueV1,
) -> NormalizationOutputV1:
    payload = ItemLifecycleTransitionPayloadV1(
        source_item_key=issue.issue_id,
        transition_kind=ItemLifecycleTransitionKindV1.MOVED,
        authority_version=issue.authority_version,
        destination_primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="issue_belongs_to_project",
            object_kind="project",
            reference_namespace="jira.project.id",
            reference_value=issue.project_id,
        ),
    )
    return _lifecycle_output(message, delivery, authority, versions, normalized_at, payload)


def _deletion_output(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    fact: JiraConfirmedDeletionV1,
) -> NormalizationOutputV1:
    payload = ItemLifecycleTransitionPayloadV1(
        source_item_key=fact.issue_id,
        transition_kind=ItemLifecycleTransitionKindV1.DELETED,
        authority_version=fact.authority_version,
        destination_primary_object_claim=None,
    )
    return _lifecycle_output(message, delivery, authority, versions, normalized_at, payload)


def _lifecycle_output(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    payload: ItemLifecycleTransitionPayloadV1,
) -> NormalizationOutputV1:
    domain = "fyralis.evidence.lifecycle.v1"
    header = _header(message, delivery, authority, versions, normalized_at)
    return _output(
        NormalizedEnvelopeV1(
            ItemLifecycleTransitionEnvelopeV1(
                schema_version=1,
                authority_assertion=header.authority_assertion,
                raw_lineage=header.raw_lineage,
                producer_versions=header.producer_versions,
                normalized_at=header.normalized_at,
                record_kind=NormalizedRecordKindV1.ITEM_LIFECYCLE_TRANSITION,
                command_domain=domain,
                command_id_assertion=_command_assertion(domain, payload.model_dump(mode="json")),
                payload=payload,
            )
        )
    )


def _project_removal_outputs(
    message: JiraReconciliationCaptureMessage,
    delivery: RawDeliveryV1,
    authority: TrustedJiraAuthorityV1,
    versions: ProducerVersionsV1,
    normalized_at: datetime,
    fact: JiraConfirmedProjectRemovalV1,
) -> tuple[NormalizationOutputV1, NormalizationOutputV1]:
    access = JiraRestrictiveAccessFactV1(
        scope_kind=AccessScopeKindV1.PROJECT,
        scope_reference_namespace="jira.project.id",
        scope_reference_value=fact.project_id,
        authority_version=fact.authority_version,
        access_state=AccessStateV1.REVOKED,
        access_digest=fact.provider_event_digest,
    )
    payload = ProjectLifecycleTransitionPayloadV1(
        project_reference_namespace="jira.project.id",
        project_reference_value=fact.project_id,
        transition_kind=ProjectLifecycleTransitionKindV1.REMOVED,
        authority_version=fact.authority_version,
    )
    domain = "fyralis.evidence.lifecycle.v1"
    header = _header(message, delivery, authority, versions, normalized_at)
    lifecycle = _output(
        NormalizedEnvelopeV1(
            ProjectLifecycleTransitionEnvelopeV1(
                schema_version=1,
                authority_assertion=header.authority_assertion,
                raw_lineage=header.raw_lineage,
                producer_versions=header.producer_versions,
                normalized_at=header.normalized_at,
                record_kind=NormalizedRecordKindV1.PROJECT_LIFECYCLE_TRANSITION,
                command_domain=domain,
                command_id_assertion=_command_assertion(domain, payload.model_dump(mode="json")),
                payload=payload,
            )
        )
    )
    return (
        _access_output(message, delivery, authority, versions, normalized_at, access),
        lifecycle,
    )
