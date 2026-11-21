from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]


class SourceConnectionStateV1(StrEnum):
    SETUP = "setup"
    AUTHORIZATION_READY = "authorization_ready"
    AUTHORITY_VERIFIED = "authority_verified"
    SCOPE_SELECTED = "scope_selected"
    CANARY_PASSED = "canary_passed"
    READY = "ready"
    ACTIVE = "active"
    HEALTHY = "healthy"
    PAUSED = "paused"
    ACTION_REQUIRED = "action_required"
    DISCONNECTED = "disconnected"


_ALLOWED_RESTORED_TRANSITIONS = {
    (SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY),
    (SourceConnectionStateV1.AUTHORIZATION_READY, SourceConnectionStateV1.AUTHORITY_VERIFIED),
    (SourceConnectionStateV1.AUTHORITY_VERIFIED, SourceConnectionStateV1.SCOPE_SELECTED),
    (SourceConnectionStateV1.SCOPE_SELECTED, SourceConnectionStateV1.CANARY_PASSED),
    (SourceConnectionStateV1.CANARY_PASSED, SourceConnectionStateV1.READY),
    (SourceConnectionStateV1.CANARY_PASSED, SourceConnectionStateV1.CANARY_PASSED),
    (SourceConnectionStateV1.READY, SourceConnectionStateV1.CANARY_PASSED),
    (SourceConnectionStateV1.READY, SourceConnectionStateV1.ACTIVE),
    (SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY),
    (SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.PAUSED),
    (SourceConnectionStateV1.HEALTHY, SourceConnectionStateV1.PAUSED),
    (SourceConnectionStateV1.PAUSED, SourceConnectionStateV1.READY),
    (SourceConnectionStateV1.ACTION_REQUIRED, SourceConnectionStateV1.SCOPE_SELECTED),
    *(
        (state, SourceConnectionStateV1.ACTION_REQUIRED)
        for state in SourceConnectionStateV1
        if state
        not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }
    ),
    *(
        (state, SourceConnectionStateV1.DISCONNECTED)
        for state in SourceConnectionStateV1
        if state is not SourceConnectionStateV1.DISCONNECTED
    ),
}


class SourceSecretReferenceV1(Contract):
    """Opaque external-secret locator; resolved secret bytes never enter this lifecycle."""

    secret_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9+.-]*://[^\s]{1,240}$")]


class SourceConnectionSnapshotV1(Contract):
    schema_version: Literal["source-connection-snapshot-v1"] = "source-connection-snapshot-v1"
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    state: SourceConnectionStateV1
    secret_reference: SourceSecretReferenceV1 | None = None
    authority_reference: NonBlank | None = None
    selected_scope_ids: tuple[NonBlank, ...] = ()
    canary_item_limit: PositiveInteger
    canary_item_count: int | None = Field(default=None, ge=0)

    @field_validator("selected_scope_ids")
    @classmethod
    def scope_is_canonical(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if value != tuple(sorted(set(value))):
            raise ValueError("selected source scope must be unique and sorted")
        return value

    @model_validator(mode="after")
    def state_has_required_evidence(self) -> SourceConnectionSnapshotV1:
        authorization_states = {
            SourceConnectionStateV1.AUTHORIZATION_READY,
            SourceConnectionStateV1.AUTHORITY_VERIFIED,
            SourceConnectionStateV1.SCOPE_SELECTED,
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }
        authority_states = authorization_states - {
            SourceConnectionStateV1.AUTHORIZATION_READY,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }
        scope_states = authority_states - {SourceConnectionStateV1.AUTHORITY_VERIFIED}
        canary_states = scope_states - {SourceConnectionStateV1.SCOPE_SELECTED}
        if self.state in authorization_states and self.secret_reference is None:
            raise ValueError("authorization readiness requires an opaque secret reference")
        if self.state is SourceConnectionStateV1.ACTION_REQUIRED:
            # A failed early verification cannot manufacture later progress. Preserve the
            # exact evidence accumulated before require_action, including a credential-only grant.
            if self.selected_scope_ids and self.authority_reference is None:
                raise ValueError("selected source scope requires verified authority")
            if self.canary_item_count is not None and not self.selected_scope_ids:
                raise ValueError("a bounded canary requires selected source scope")
        if self.state in authority_states and self.authority_reference is None:
            raise ValueError("verified source authority is required")
        if self.state in scope_states and not self.selected_scope_ids:
            raise ValueError("selected source scope is required")
        if self.state in canary_states and self.canary_item_count is None:
            raise ValueError("a bounded canary result is required")
        return self


class SourceConnectionTransitionReceiptV1(Contract):
    """Content-free lifecycle evidence; it carries no secret, authority, scope, or source data."""

    schema_version: Literal["source-connection-transition-receipt-v1"] = (
        "source-connection-transition-receipt-v1"
    )
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    sequence: PositiveInteger
    from_state: SourceConnectionStateV1
    to_state: SourceConnectionStateV1


class SourceConnectionTransitionError(ValueError):
    """The requested lifecycle step is not the one currently allowed."""


class SourceConnectionGenerationError(PermissionError):
    """A transition targeted a stale or otherwise different installation generation."""


SourceConnectionCommitV1 = Callable[
    [
        SourceConnectionSnapshotV1,
        SourceConnectionSnapshotV1,
        SourceConnectionTransitionReceiptV1,
    ],
    None,
]


class SourceConnectionLifecycleV1:
    """Provider-neutral onboarding and initial-health lifecycle.

    The default remains process-local. A caller may supply one synchronous commit boundary; it
    must return successfully before the process-local snapshot and receipt list advance.
    """

    def __init__(
        self,
        *,
        connector_installation_id: str,
        installation_generation: int,
        canary_item_limit: int,
        commit_transition: SourceConnectionCommitV1 | None = None,
    ) -> None:
        self._snapshot = SourceConnectionSnapshotV1(
            connector_installation_id=connector_installation_id,
            installation_generation=installation_generation,
            state=SourceConnectionStateV1.SETUP,
            canary_item_limit=canary_item_limit,
        )
        self._receipts: list[SourceConnectionTransitionReceiptV1] = []
        self._commit_transition = commit_transition

    @classmethod
    def restore(
        cls,
        *,
        snapshot: SourceConnectionSnapshotV1,
        receipts: tuple[SourceConnectionTransitionReceiptV1, ...],
        commit_transition: SourceConnectionCommitV1 | None = None,
    ) -> SourceConnectionLifecycleV1:
        """Restore one validated generation without replaying its provider-side effects."""

        value = cls(
            connector_installation_id=snapshot.connector_installation_id,
            installation_generation=snapshot.installation_generation,
            canary_item_limit=snapshot.canary_item_limit,
            commit_transition=commit_transition,
        )
        expected_state = SourceConnectionStateV1.SETUP
        for expected_sequence, receipt in enumerate(receipts, start=1):
            if (
                receipt.connector_installation_id != snapshot.connector_installation_id
                or receipt.installation_generation != snapshot.installation_generation
            ):
                raise ValueError("restored source connection receipt authority does not match")
            if receipt.sequence != expected_sequence:
                raise ValueError("restored source connection receipt sequence is not contiguous")
            if receipt.from_state is not expected_state:
                raise ValueError("restored source connection receipt state chain is invalid")
            if (receipt.from_state, receipt.to_state) not in _ALLOWED_RESTORED_TRANSITIONS:
                raise ValueError("restored source connection receipt transition is invalid")
            expected_state = receipt.to_state
        if snapshot.state is not expected_state:
            raise ValueError("restored source connection snapshot does not match its receipts")
        value._snapshot = snapshot
        value._receipts = list(receipts)
        return value

    @property
    def snapshot(self) -> SourceConnectionSnapshotV1:
        return self._snapshot

    @property
    def receipts(self) -> tuple[SourceConnectionTransitionReceiptV1, ...]:
        return tuple(self._receipts)

    def record_authorization_ready(
        self,
        *,
        installation_generation: int,
        secret_reference: SourceSecretReferenceV1,
    ) -> SourceConnectionTransitionReceiptV1:
        if not isinstance(secret_reference, SourceSecretReferenceV1):
            raise TypeError("source authorization accepts only an opaque secret reference")
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.SETUP,
            target=SourceConnectionStateV1.AUTHORIZATION_READY,
            secret_reference=secret_reference,
        )

    def record_authority_verified(
        self,
        *,
        installation_generation: int,
        authority_reference: str,
    ) -> SourceConnectionTransitionReceiptV1:
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.AUTHORIZATION_READY,
            target=SourceConnectionStateV1.AUTHORITY_VERIFIED,
            authority_reference=authority_reference,
        )

    def record_scope_selected(
        self,
        *,
        installation_generation: int,
        scope_ids: tuple[str, ...],
    ) -> SourceConnectionTransitionReceiptV1:
        if not scope_ids:
            raise ValueError("source onboarding requires at least one selected scope")
        if scope_ids != tuple(sorted(set(scope_ids))):
            raise ValueError("selected source scope must be unique and sorted")
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.AUTHORITY_VERIFIED,
            target=SourceConnectionStateV1.SCOPE_SELECTED,
            selected_scope_ids=scope_ids,
        )

    def record_bounded_canary_passed(
        self,
        *,
        installation_generation: int,
        item_count: int,
    ) -> SourceConnectionTransitionReceiptV1:
        if type(item_count) is not int or item_count < 0:
            raise ValueError("bounded canary item count must be a non-negative integer")
        if item_count > self._snapshot.canary_item_limit:
            raise ValueError("source onboarding canary exceeded its configured bound")
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.SCOPE_SELECTED,
            target=SourceConnectionStateV1.CANARY_PASSED,
            canary_item_count=item_count,
        )

    def record_repeated_canary_passed(
        self, *, installation_generation: int, item_count: int
    ) -> SourceConnectionTransitionReceiptV1:
        """Replace a preactivation sample and require explicit review again."""
        if type(item_count) is not int or not 0 <= item_count <= self._snapshot.canary_item_limit:
            raise ValueError("repeated canary item count must preserve the configured bound")
        return self._transition_from(
            installation_generation=installation_generation,
            allowed={SourceConnectionStateV1.CANARY_PASSED, SourceConnectionStateV1.READY},
            target=SourceConnectionStateV1.CANARY_PASSED,
            canary_item_count=item_count,
        )

    def record_ready(self, *, installation_generation: int) -> SourceConnectionTransitionReceiptV1:
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.CANARY_PASSED,
            target=SourceConnectionStateV1.READY,
        )

    def activate(self, *, installation_generation: int) -> SourceConnectionTransitionReceiptV1:
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.READY,
            target=SourceConnectionStateV1.ACTIVE,
        )

    def record_initial_sync_healthy(
        self, *, installation_generation: int
    ) -> SourceConnectionTransitionReceiptV1:
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.ACTIVE,
            target=SourceConnectionStateV1.HEALTHY,
        )

    def pause(self, *, installation_generation: int) -> SourceConnectionTransitionReceiptV1:
        return self._transition_from(
            installation_generation=installation_generation,
            allowed={SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY},
            target=SourceConnectionStateV1.PAUSED,
        )

    def resume_to_ready(
        self, *, installation_generation: int
    ) -> SourceConnectionTransitionReceiptV1:
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.PAUSED,
            target=SourceConnectionStateV1.READY,
        )

    def record_reverified_scope(
        self, *, installation_generation: int, authority_reference: str
    ) -> SourceConnectionTransitionReceiptV1:
        """Return verified existing scope to a fresh canary, never directly to active."""
        if (
            authority_reference != self._snapshot.authority_reference
            or not self._snapshot.selected_scope_ids
            or not self._receipts
            or self._receipts[-1].from_state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise SourceConnectionTransitionError("recovery requires previously active exact scope")
        return self._transition(
            installation_generation=installation_generation,
            expected=SourceConnectionStateV1.ACTION_REQUIRED,
            target=SourceConnectionStateV1.SCOPE_SELECTED,
            canary_item_count=None,
        )

    def require_action(
        self, *, installation_generation: int
    ) -> SourceConnectionTransitionReceiptV1:
        return self._transition_from(
            installation_generation=installation_generation,
            allowed={
                SourceConnectionStateV1.AUTHORIZATION_READY,
                SourceConnectionStateV1.AUTHORITY_VERIFIED,
                SourceConnectionStateV1.SCOPE_SELECTED,
                SourceConnectionStateV1.CANARY_PASSED,
                SourceConnectionStateV1.READY,
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.PAUSED,
            },
            target=SourceConnectionStateV1.ACTION_REQUIRED,
        )

    def disconnect(self, *, installation_generation: int) -> SourceConnectionTransitionReceiptV1:
        return self._transition_from(
            installation_generation=installation_generation,
            allowed=set(SourceConnectionStateV1) - {SourceConnectionStateV1.DISCONNECTED},
            target=SourceConnectionStateV1.DISCONNECTED,
        )

    def _transition(
        self,
        *,
        installation_generation: int,
        expected: SourceConnectionStateV1,
        target: SourceConnectionStateV1,
        **changes: object,
    ) -> SourceConnectionTransitionReceiptV1:
        return self._transition_from(
            installation_generation=installation_generation,
            allowed={expected},
            target=target,
            **changes,
        )

    def _transition_from(
        self,
        *,
        installation_generation: int,
        allowed: set[SourceConnectionStateV1],
        target: SourceConnectionStateV1,
        **changes: object,
    ) -> SourceConnectionTransitionReceiptV1:
        self._require_generation(installation_generation)
        current = self._snapshot.state
        if current not in allowed:
            raise SourceConnectionTransitionError(
                f"cannot transition source connection from {current.value} to {target.value}"
            )
        replacement = self._snapshot.model_copy(update={"state": target, **changes})
        replacement = SourceConnectionSnapshotV1.model_validate(
            replacement.model_dump(mode="python"), strict=True
        )
        receipt = SourceConnectionTransitionReceiptV1(
            connector_installation_id=self._snapshot.connector_installation_id,
            installation_generation=self._snapshot.installation_generation,
            sequence=len(self._receipts) + 1,
            from_state=current,
            to_state=target,
        )
        if self._commit_transition is not None:
            self._commit_transition(self._snapshot, replacement, receipt)
        self._snapshot = replacement
        self._receipts.append(receipt)
        return receipt

    def _require_generation(self, installation_generation: int) -> None:
        if (
            type(installation_generation) is not int
            or installation_generation != self._snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError(
                "source connection installation generation does not match"
            )


__all__ = [
    "SourceConnectionCommitV1",
    "SourceConnectionGenerationError",
    "SourceConnectionLifecycleV1",
    "SourceConnectionSnapshotV1",
    "SourceConnectionStateV1",
    "SourceConnectionTransitionError",
    "SourceConnectionTransitionReceiptV1",
    "SourceSecretReferenceV1",
]
