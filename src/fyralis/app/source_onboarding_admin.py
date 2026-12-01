"""Composition seam between the Sources hub and source-owned onboarding adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from fyralis.app.source_connection_catalog import (
    SOURCE_CONNECTION_CATALOG,
    SourceAuthorizationOwnership,
    SourceConnectionCatalogEntry,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding_admin_http import SourceCardView, SourceDetailView
from fyralis.app.source_sync_progress import SourceSyncProgress


class SourceOnboardingAdapter(Protocol):
    """Source-owned provider work invoked behind the common operator lifecycle."""

    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]: ...

    def apply_action(
        self,
        *,
        action: str,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class SourceOnboardingBinding:
    lifecycle: SourceConnectionLifecycleV1
    adapter: SourceOnboardingAdapter
    components: Mapping[str, SourceConnectionLifecycleV1] | None = None
    lifecycle_provider: Callable[[], SourceConnectionLifecycleV1] | None = None

    def current_lifecycle(self) -> SourceConnectionLifecycleV1:
        return self.lifecycle if self.lifecycle_provider is None else self.lifecycle_provider()


_STATE_COPY: dict[SourceConnectionStateV1, tuple[str, str, str]] = {
    SourceConnectionStateV1.SETUP: (
        "Needs setup",
        "Complete the provider prerequisites.",
        "Authorize the provider without activating ingestion.",
    ),
    SourceConnectionStateV1.AUTHORIZATION_READY: (
        "Authorization ready",
        "Verify the exact provider tenant and principal.",
        "Verify provider authority.",
    ),
    SourceConnectionStateV1.AUTHORITY_VERIFIED: (
        "Authority verified",
        "Discover resources without granting acquisition scope.",
        "Select the resources and subjects Fyralis may read.",
    ),
    SourceConnectionStateV1.SCOPE_SELECTED: (
        "Scope selected",
        "The installation remains disabled.",
        "Run the bounded canary.",
    ),
    SourceConnectionStateV1.CANARY_PASSED: (
        "Canary passed",
        "Review the content-free canary result.",
        "Mark this disabled generation ready for activation.",
    ),
    SourceConnectionStateV1.READY: (
        "Ready to activate",
        "The verified generation is still disabled.",
        "Explicitly activate ingestion.",
    ),
    SourceConnectionStateV1.ACTIVE: (
        "Initial sync",
        "The generation is active and its initial sync is running.",
        "Wait for the source health result.",
    ),
    SourceConnectionStateV1.HEALTHY: (
        "Healthy",
        "Native acquisition is active for the selected scope.",
        "Monitor health or pause the source.",
    ),
    SourceConnectionStateV1.PAUSED: (
        "Paused",
        "Acquisition is paused without discarding the verified generation.",
        "Review the source before returning it to ready.",
    ),
    SourceConnectionStateV1.ACTION_REQUIRED: (
        "Action required",
        "The provider connection needs operator attention.",
        "Correct the provider-specific problem through its setup adapter.",
    ),
    SourceConnectionStateV1.DISCONNECTED: (
        "Disconnected",
        "This installation generation is closed.",
        "Create a new disabled generation to reconnect it.",
    ),
}


class SourceOnboardingAdminService:
    """Read-only catalog plus explicitly bound provider actions.

    Unbound sources stay visible so an operator can see prerequisites, but the service never
    fabricates a provider action or advances their lifecycle.
    """

    def __init__(
        self,
        *,
        bindings: Mapping[str, SourceOnboardingBinding],
        catalog: tuple[SourceConnectionCatalogEntry, ...] = SOURCE_CONNECTION_CATALOG,
        sync_progress: Callable[[SourceConnectionSnapshotV1], SourceSyncProgress | None]
        | None = None,
    ) -> None:
        self._sync_progress = sync_progress
        self._catalog = catalog
        self._entries = {entry.source_key: entry for entry in catalog}
        if len(self._entries) != len(catalog):
            raise ValueError("source onboarding catalog keys must be unique")
        unknown = set(bindings) - set(self._entries)
        if unknown:
            raise ValueError("source onboarding binding is outside the catalog")
        self._bindings = dict(bindings)

    def list_sources(self) -> tuple[SourceCardView, ...]:
        return tuple(self._card(entry) for entry in self._catalog)

    def get_source(self, source_key: str) -> SourceDetailView | None:
        entry = self._entries.get(source_key)
        if entry is None:
            return None
        binding = self._bindings.get(source_key)
        unsupported = (
            entry.authorization_ownership is SourceAuthorizationOwnership.EXTERNALLY_UNSUPPORTED
        )
        if binding is None or unsupported:
            return SourceDetailView(
                key=entry.source_key,
                name=entry.display_name,
                status="Provider unsupported" if unsupported else "Setup adapter unavailable",
                prerequisites=entry.operator_prerequisites,
                current_step=f"Authorization mode: {entry.setup_mode.value.replace('_', ' ')}.",
                next_action=(
                    "This provider is not supported for design-partner connection."
                    if unsupported
                    else "Install this source's onboarding adapter before connecting it."
                ),
                generation=1,
                authorization_ownership=entry.authorization_ownership.value,
                official_documentation_url=entry.official_documentation_url,
            )
        status, current_step, next_action = self._copy(binding)
        return SourceDetailView(
            key=entry.source_key,
            name=entry.display_name,
            status=status,
            prerequisites=entry.operator_prerequisites,
            current_step=current_step,
            next_action=next_action,
            generation=binding.current_lifecycle().snapshot.installation_generation,
            actions=binding.adapter.available_actions(binding.current_lifecycle().snapshot),
            sync_progress=self._progress(binding),
            authorization_ownership=entry.authorization_ownership.value,
            official_documentation_url=entry.official_documentation_url,
        )

    def _progress(
        self, binding: SourceOnboardingBinding
    ) -> tuple[tuple[str, SourceSyncProgress | None], ...]:
        if self._sync_progress is None:
            return ()
        lifecycles = binding.components or {"Selected scope": binding.current_lifecycle()}
        result = []
        for name, lifecycle in lifecycles.items():
            snapshot = lifecycle.snapshot
            if snapshot.state not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.PAUSED,
                SourceConnectionStateV1.ACTION_REQUIRED,
            }:
                continue
            try:
                progress = self._sync_progress(snapshot)
            except Exception:
                # Optional display failure cannot undo an acknowledged provider action.
                progress = None
            result.append((name, progress))
        return tuple(result)

    def apply_action(self, *, source_key: str, generation: int, action: str) -> None:
        entry = self._entries.get(source_key)
        if (
            entry is not None
            and entry.authorization_ownership is SourceAuthorizationOwnership.EXTERNALLY_UNSUPPORTED
        ):
            raise PermissionError("This provider is not supported for connection")
        binding = self._bindings.get(source_key)
        if binding is None:
            raise KeyError("source onboarding adapter is not installed")
        if generation != binding.current_lifecycle().snapshot.installation_generation:
            raise PermissionError("source onboarding generation does not match")
        available = binding.adapter.available_actions(binding.current_lifecycle().snapshot)
        if action not in available:
            raise ValueError("source onboarding action is not available")
        binding.adapter.apply_action(action=action, lifecycle=binding.current_lifecycle())

    def _card(self, entry: SourceConnectionCatalogEntry) -> SourceCardView:
        if entry.authorization_ownership is SourceAuthorizationOwnership.EXTERNALLY_UNSUPPORTED:
            return SourceCardView(
                entry.source_key,
                entry.display_name,
                "Provider unsupported",
                "No supported design-partner connection is available.",
            )
        binding = self._bindings.get(entry.source_key)
        if binding is None:
            return SourceCardView(
                key=entry.source_key,
                name=entry.display_name,
                status="Setup adapter unavailable",
                summary=f"Uses {entry.setup_mode.value.replace('_', ' ')}.",
            )
        status, current_step, _next_action = self._copy(binding)
        return SourceCardView(
            key=entry.source_key,
            name=entry.display_name,
            status=status,
            summary=current_step,
        )

    @staticmethod
    def _copy(binding: SourceOnboardingBinding) -> tuple[str, str, str]:
        components = binding.components
        if not components:
            return _STATE_COPY[binding.current_lifecycle().snapshot.state]
        states = {name: lifecycle.snapshot.state for name, lifecycle in components.items()}
        if all(state is SourceConnectionStateV1.HEALTHY for state in states.values()):
            return _STATE_COPY[SourceConnectionStateV1.HEALTHY]
        if all(
            state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            for state in states.values()
        ):
            return _STATE_COPY[SourceConnectionStateV1.ACTIVE]
        if any(state is SourceConnectionStateV1.ACTION_REQUIRED for state in states.values()):
            return _STATE_COPY[SourceConnectionStateV1.ACTION_REQUIRED]
        active = sum(
            state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            for state in states.values()
        )
        completed = sum(state is not SourceConnectionStateV1.SETUP for state in states.values())
        summary = f"{completed} of {len(states)} services started; {active} active."
        return (
            "Partial setup",
            summary,
            "Continue each service independently; one activation never enables another.",
        )


__all__ = [
    "SourceOnboardingAdapter",
    "SourceOnboardingAdminService",
    "SourceOnboardingBinding",
]
