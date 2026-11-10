from __future__ import annotations

import hashlib
import json
from typing import Literal

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveRootCustody,
    RawObjectReader,
    replay_google_drive_root_custody_v1,
    resolve_google_drive_membership_v1,
)
from fyralis.foundation import Contract

from .google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
    GoogleDriveLifecycleClaimV1,
    GoogleDriveLifecycleCompletionV1,
    GoogleDriveLifecycleJournal,
)


class GoogleDriveCustodiedMembershipCompletionV1(Contract):
    schema_version: Literal["google-drive-custodied-membership-completion-v1"] = (
        "google-drive-custodied-membership-completion-v1"
    )
    result: GoogleDriveCustodiedMembershipResultV1
    completion: GoogleDriveLifecycleCompletionV1


class GoogleDriveCustodiedMembershipService:
    """Resolve one leased membership action only from replayed root custody."""

    def __init__(
        self,
        *,
        roots: PostgresGoogleDriveRootCustody,
        journal: GoogleDriveLifecycleJournal,
        objects: RawObjectReader,
    ) -> None:
        self._roots = roots
        self._journal = journal
        self._objects = objects

    def resolve_and_complete(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        *,
        plan: GoogleDriveChangePlanV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
    ) -> GoogleDriveCustodiedMembershipCompletionV1:
        result = self.resolve(
            claim,
            plan=plan,
            prior_root_receipt=prior_root_receipt,
            successor_root_receipt=successor_root_receipt,
            authority=authority,
        )
        completion = self._journal.complete_membership(claim, result)
        return GoogleDriveCustodiedMembershipCompletionV1(
            result=result,
            completion=completion,
        )

    def resolve(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        *,
        plan: GoogleDriveChangePlanV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
    ) -> GoogleDriveCustodiedMembershipResultV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        planned = GoogleDriveChangePlanV1.model_validate(
            plan.model_dump(mode="python"), strict=True
        )
        prior_receipt = GoogleDriveRootCustodyReceiptV1.model_validate(
            prior_root_receipt.model_dump(mode="python"), strict=True
        )
        successor_receipt = GoogleDriveRootCustodyReceiptV1.model_validate(
            successor_root_receipt.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        current = self._roots.current(trusted, planned.root_file_id)
        if current != prior_receipt:
            raise ValueError("Google Drive membership prior is not exact current root custody")
        if (
            leased.action.action not in {"inspect_file_membership", "refresh_tracked_file"}
            or leased.action.change_sequence
            not in {action.change_sequence for action in planned.actions}
            or leased.plan_digest != _digest(planned.model_dump(mode="json"))
        ):
            raise ValueError("Google Drive membership lease does not match lifecycle plan")

        prior = replay_google_drive_root_custody_v1(prior_receipt, trusted, objects=self._objects)
        successor = replay_google_drive_root_custody_v1(
            successor_receipt, trusted, objects=self._objects
        )
        return GoogleDriveCustodiedMembershipResultV1(
            resolution=resolve_google_drive_membership_v1(
                planned,
                action_sequence=leased.action.change_sequence,
                prior=prior,
                successor=successor,
                authority=trusted,
            ),
            prior_root_receipt_digest=_digest(prior_receipt.model_dump(mode="json")),
            successor_root_receipt_digest=_digest(successor_receipt.model_dump(mode="json")),
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
