from __future__ import annotations

from typing import Literal

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
)
from fyralis.foundation import Contract

from .google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from .google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from .google_drive_lifecycle_journal import (
    GoogleDriveLifecycleClaimV1,
    GoogleDriveLifecycleCompletionV1,
    GoogleDriveLifecycleJournal,
    GoogleDriveVisibilityLossCompletionResultV1,
)


class GoogleDriveTrackedVisibilityLossCompletionV1(Contract):
    schema_version: Literal["google-drive-tracked-visibility-loss-completion-v1"] = (
        "google-drive-tracked-visibility-loss-completion-v1"
    )
    result: GoogleDriveVisibilityLossCompletionResultV1
    completion: GoogleDriveLifecycleCompletionV1


class GoogleDriveTrackedVisibilityLossService:
    """Restrict one custodied tracked visibility loss before journal completion."""

    def __init__(
        self,
        *,
        membership: GoogleDriveCustodiedMembershipService,
        restrictions: GoogleDriveLifecycleRestrictionService,
        journal: GoogleDriveLifecycleJournal,
    ) -> None:
        self._membership = membership
        self._restrictions = restrictions
        self._journal = journal

    def restrict_and_complete(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        *,
        plan: GoogleDriveChangePlanV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
    ) -> GoogleDriveTrackedVisibilityLossCompletionV1:
        membership = self._membership.resolve(
            claim,
            plan=plan,
            prior_root_receipt=prior_root_receipt,
            successor_root_receipt=successor_root_receipt,
            authority=authority,
        )
        restriction = self._restrictions.execute_visibility_loss(
            plan,
            membership.resolution,
            authority=authority,
            authority_version=authority_version,
        )
        result = GoogleDriveVisibilityLossCompletionResultV1(
            membership=membership,
            restriction=restriction,
        )
        completion = self._journal.complete_visibility_loss(claim, result)
        return GoogleDriveTrackedVisibilityLossCompletionV1(
            result=result,
            completion=completion,
        )
