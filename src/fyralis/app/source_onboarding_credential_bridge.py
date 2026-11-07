"""Narrow lifecycle bridge for credential and enterprise-delegation source setup."""

from __future__ import annotations

from collections.abc import Callable

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)

VerifyAuthority = Callable[[SourceSecretReferenceV1], str]
DiscoverScope = Callable[[SourceSecretReferenceV1, str], tuple[str, ...]]
SelectScope = Callable[[str, tuple[str, ...]], tuple[str, ...]]
RunBoundedCanary = Callable[[SourceSecretReferenceV1, str, tuple[str, ...], int], int]

_SUPPORTED_SETUP_MODES = {
    SourceSetupMode.MACHINE_CREDENTIAL,
    SourceSetupMode.ENTERPRISE_DELEGATION,
}


class SourceOnboardingCredentialBridgeV1:
    """Delegate provider work while advancing only the common disabled lifecycle.

    Callback implementations remain source-owned. The bridge passes them only an opaque secret
    reference and content-free authority/scope identifiers; it never resolves credential bytes,
    persists state, starts background work, or activates an installation.
    """

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        setup_mode: SourceSetupMode,
        verify_authority: VerifyAuthority,
        discover_scope: DiscoverScope,
        select_scope: SelectScope,
        run_bounded_canary: RunBoundedCanary,
    ) -> None:
        if setup_mode not in _SUPPORTED_SETUP_MODES:
            raise ValueError(
                "credential bridge requires machine credential or enterprise delegation"
            )
        self._lifecycle = lifecycle
        self._setup_mode = setup_mode
        self._verify_authority = verify_authority
        self._discover_scope = discover_scope
        self._select_scope = select_scope
        self._run_bounded_canary = run_bounded_canary
        self._discovered_scope_ids: tuple[str, ...] | None = None

    @property
    def setup_mode(self) -> SourceSetupMode:
        return self._setup_mode

    @property
    def discovered_scope_ids(self) -> tuple[str, ...] | None:
        return self._discovered_scope_ids

    def restore_discovered_scope(self, scope_ids: tuple[str, ...]) -> None:
        """Restore already-verified discovery for the exact durable lifecycle generation."""

        self._validate_scope_ids(scope_ids, label="restored discovered source scope")
        self._discovered_scope_ids = scope_ids

    def accept_secret_reference(
        self,
        *,
        installation_generation: int,
        secret_reference: SourceSecretReferenceV1,
    ) -> None:
        """Record an externally stored credential or delegation configuration reference."""

        if not isinstance(secret_reference, SourceSecretReferenceV1):
            raise TypeError("source onboarding accepts only an opaque secret reference")
        self._require_generation(installation_generation)
        self._lifecycle.record_authorization_ready(
            installation_generation=installation_generation,
            secret_reference=secret_reference,
        )

    def verify_authority(self, *, installation_generation: int) -> str:
        """Verify provider identity through the source and then record that exact identity."""

        self._require_generation(installation_generation)
        secret_reference = self._authorization_ready_secret_reference()
        authority_reference = self._verify_authority(secret_reference)
        if not isinstance(authority_reference, str) or not authority_reference.strip():
            raise ValueError("source authority verification returned no authority reference")
        self._lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference=authority_reference,
        )
        return authority_reference

    def discover(self, *, installation_generation: int) -> tuple[str, ...]:
        """Discover selectable IDs without granting acquisition authority."""

        self._require_generation(installation_generation)
        secret_reference, authority_reference = self._verified_context()
        discovered_scope_ids = self._discover_scope(secret_reference, authority_reference)
        self._validate_scope_ids(discovered_scope_ids, label="discovered source scope")
        self._discovered_scope_ids = discovered_scope_ids
        return discovered_scope_ids

    def select(
        self, *, installation_generation: int, scope_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        """Ask the source to bind an explicit discovered subset, then record only that subset."""

        self._require_generation(installation_generation)
        _secret_reference, authority_reference = self._verified_context()
        discovered_scope_ids = self._discovered_scope_ids
        if discovered_scope_ids is None:
            raise ValueError("source scope must be discovered before selection")
        self._validate_scope_ids(scope_ids, label="selected source scope")
        if not set(scope_ids).issubset(discovered_scope_ids):
            raise ValueError("selected source scope was not discovered")
        selected_scope_ids = self._select_scope(authority_reference, scope_ids)
        if selected_scope_ids != scope_ids:
            raise ValueError("source selection did not preserve the explicit requested scope")
        self._lifecycle.record_scope_selected(
            installation_generation=installation_generation,
            scope_ids=selected_scope_ids,
        )
        return selected_scope_ids

    def run_canary(self, *, installation_generation: int) -> int:
        """Run one source-owned bounded canary and record its content-free item count."""

        self._require_generation(installation_generation)
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED:
            raise ValueError("source scope must be selected before the onboarding canary")
        secret_reference = snapshot.secret_reference
        authority_reference = snapshot.authority_reference
        if secret_reference is None or authority_reference is None:
            raise ValueError("source onboarding canary is missing verified authority")
        item_count = self._run_bounded_canary(
            secret_reference,
            authority_reference,
            snapshot.selected_scope_ids,
            snapshot.canary_item_limit,
        )
        if type(item_count) is not int or item_count < 0:
            raise ValueError("source canary returned an invalid item count")
        self._lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation,
            item_count=item_count,
        )
        return item_count

    def _require_generation(self, installation_generation: int) -> None:
        if (
            type(installation_generation) is not int
            or installation_generation != self._lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError(
                "source connection installation generation does not match"
            )

    def _authorization_ready_secret_reference(self) -> SourceSecretReferenceV1:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise ValueError("source authorization must be ready before authority verification")
        if snapshot.secret_reference is None:
            raise ValueError("source authorization is missing its opaque secret reference")
        return snapshot.secret_reference

    def _verified_context(self) -> tuple[SourceSecretReferenceV1, str]:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise ValueError(
                "source authority must be verified before scope discovery or selection"
            )
        if snapshot.secret_reference is None or snapshot.authority_reference is None:
            raise ValueError("verified source authority is incomplete")
        return snapshot.secret_reference, snapshot.authority_reference

    @staticmethod
    def _validate_scope_ids(scope_ids: tuple[str, ...], *, label: str) -> None:
        if not isinstance(scope_ids, tuple) or not scope_ids:
            raise ValueError(f"{label} must contain at least one ID")
        if any(not isinstance(scope_id, str) or not scope_id.strip() for scope_id in scope_ids):
            raise ValueError(f"{label} contains an invalid ID")
        if scope_ids != tuple(sorted(set(scope_ids))):
            raise ValueError(f"{label} must be unique and sorted")


__all__ = [
    "DiscoverScope",
    "RunBoundedCanary",
    "SelectScope",
    "SourceOnboardingCredentialBridgeV1",
    "VerifyAuthority",
]
