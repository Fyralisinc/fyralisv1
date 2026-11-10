from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveRootCustody,
    RawObjectReader,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Contract

from .google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveLifecycleSuccessorPromotionV1(Contract):
    schema_version: Literal["google-drive-lifecycle-successor-promotion-v1"] = (
        "google-drive-lifecycle-successor-promotion-v1"
    )
    plan_digest: Digest
    prior_root_receipt_digest: Digest
    successor_root_receipt_digest: Digest
    prior_stable_inventory_digest: Digest
    successor_stable_inventory_digest: Digest


class GoogleDriveLifecycleSuccessorPromotionService:
    """Promote one plan-wide successor only after every lifecycle action completes."""

    def __init__(
        self,
        *,
        roots: PostgresGoogleDriveRootCustody,
        journal: GoogleDriveLifecycleJournal,
        objects: RawObjectReader,
        successors: PostgresGoogleDriveLifecycleSuccessorState,
    ) -> None:
        self._roots = roots
        self._journal = journal
        self._objects = objects
        self._successors = successors

    def promote(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        now: datetime,
    ) -> GoogleDriveLifecycleSuccessorPromotionV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        prior = GoogleDriveRootCustodyReceiptV1.model_validate(
            prior_root_receipt.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        plan_digest = _digest(value.model_dump(mode="json"))
        payloads = self._journal.completed_result_payloads(
            tenant_id=trusted.tenant_id,
            plan_digest=plan_digest,
        )
        staged = self._successors.load(trusted.tenant_id, plan_digest)
        prior_digest = _digest(prior.model_dump(mode="json"))
        if staged is None or staged.prior_root_receipt_digest != prior_digest:
            raise ValueError("Google Drive lifecycle successor is not staged for exact prior root")
        successor = staged.successor_root_receipt
        prior_stable = replay_google_drive_root_custody_v1(prior, trusted, objects=self._objects)
        replay_google_drive_root_custody_v1(successor, trusted, objects=self._objects)
        successor_digest = staged.successor_root_receipt_digest
        if (
            value.root_file_id != prior.root_file_id
            or value.root_file_id != successor.root_file_id
            or value.inventory_digest != _digest(prior_stable.inventory.model_dump(mode="json"))
            or prior.stable_inventory_digest == successor.stable_inventory_digest
        ):
            raise ValueError("Google Drive lifecycle successor lineage is invalid")
        observed = _completed_successor_receipt_digests(payloads)
        if observed and observed != {successor_digest}:
            raise ValueError("Google Drive lifecycle successor does not match completed actions")

        current = self._roots.current(trusted, value.root_file_id)
        if current == successor:
            selected = successor
        else:
            if current != prior:
                raise ValueError("Google Drive lifecycle prior is not current")
            selected = self._roots.select_current(
                trusted,
                successor,
                expected_previous_digest=prior.stable_inventory_digest,
                objects=self._objects,
                now=now,
            )
        return GoogleDriveLifecycleSuccessorPromotionV1(
            plan_digest=plan_digest,
            prior_root_receipt_digest=prior_digest,
            successor_root_receipt_digest=successor_digest,
            prior_stable_inventory_digest=prior.stable_inventory_digest,
            successor_stable_inventory_digest=selected.stable_inventory_digest,
        )


def _completed_successor_receipt_digests(
    payloads: tuple[dict[str, object], ...],
) -> set[str]:
    result: set[str] = set()
    for payload in payloads:
        schema = payload.get("schema_version")
        membership: object
        if schema in {
            "google-drive-custodied-membership-result-v1",
            "google-drive-selected-root-refresh-result-v1",
        }:
            membership = payload
        elif schema in {
            "google-drive-visibility-loss-completion-result-v1",
            "google-drive-tracked-continuation-result-v1",
        }:
            membership = payload.get("membership")
        else:
            continue
        if type(membership) is not dict:
            raise ValueError("Google Drive lifecycle membership result is malformed")
        digest = membership.get("successor_root_receipt_digest")
        if type(digest) is not str or len(digest) != 64:
            raise ValueError("Google Drive lifecycle membership result is malformed")
        result.add(digest)
    return result


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
