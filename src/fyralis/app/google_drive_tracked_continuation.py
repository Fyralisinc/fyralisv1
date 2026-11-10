from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from psycopg import Connection

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveDocumentState,
)
from fyralis.foundation import Clock, Contract

from .authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from .google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from .google_drive_lifecycle_journal import (
    GoogleDriveLifecycleClaimV1,
    GoogleDriveLifecycleCompletionV1,
    GoogleDriveLifecycleJournal,
    GoogleDriveTrackedContinuationResultV1,
)
from .google_drive_tracked_refresh import GoogleDriveRefreshRestrictionReceiptV1

ConnectionFactory = Callable[[], Connection[Any]]


class GoogleDriveTrackedContinuationCompletionV1(Contract):
    schema_version: Literal["google-drive-tracked-continuation-completion-v1"] = (
        "google-drive-tracked-continuation-completion-v1"
    )
    result: GoogleDriveTrackedContinuationResultV1
    completion: GoogleDriveLifecycleCompletionV1


class GoogleDriveTrackedContinuationService:
    """Fence and complete one still-visible tracked action before successor promotion."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        membership: GoogleDriveCustodiedMembershipService,
        documents: PostgresGoogleDriveDocumentState,
        journal: GoogleDriveLifecycleJournal,
        clock: Clock | None = None,
    ) -> None:
        self._membership = membership
        self._documents = documents
        self._journal = journal
        self._authorization = AuthorizationCoordinator(connect, clock=clock)

    def restrict_and_complete(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        *,
        plan: GoogleDriveChangePlanV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
        objects: object,
    ) -> GoogleDriveTrackedContinuationCompletionV1:
        membership = self._membership.resolve(
            claim,
            plan=plan,
            prior_root_receipt=prior_root_receipt,
            successor_root_receipt=successor_root_receipt,
            authority=authority,
        )
        resolution = membership.resolution
        if (
            resolution.disposition != "remains_visible_in_selected_root"
            or not resolution.prior_tracked
            or resolution.requires_restriction
        ):
            raise ValueError("Google Drive tracked action is not a visible continuation")
        current = self._documents.current_selection(
            authority, resolution.file_id, objects=objects
        )
        if current is None:
            raise ValueError("Google Drive tracked continuation has no current file selection")
        restriction = GoogleDriveRefreshRestrictionReceiptV1(
            plan_digest=claim.plan_digest,
            action_sequence=claim.action.change_sequence,
            file_id=resolution.file_id,
            authority_version=authority_version,
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                scope_kind="primary",
                reference_namespace="google_drive.file.id",
                reference_value=resolution.file_id,
                authority_version=authority_version,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )
        result = GoogleDriveTrackedContinuationResultV1(
            membership=membership,
            restriction=restriction,
            prior_document_selection_digest=current.selection_digest,
        )
        completion = self._journal.complete_tracked_continuation(claim, result)
        return GoogleDriveTrackedContinuationCompletionV1(
            result=result,
            completion=completion,
        )
