"""Source-owned managed Gateway owner, discovery and fair backfill/hydration binding."""

from __future__ import annotations

import logging
import random
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from psycopg import Connection
from pydantic import SecretStr, ValidationError

from fyralis.app.discord_gateway_authority_fence import (
    DiscordGatewayAuthorityChanged,
    DiscordGatewayAuthorityFenceV1,
)
from fyralis.app.discord_gateway_core import (
    DiscordGatewayProtocolError,
)
from fyralis.app.discord_gateway_discovery import DiscordGatewayDiscoveryHttpV1
from fyralis.app.discord_gateway_hydration import DiscordMessageHydrationHttpV1
from fyralis.app.discord_gateway_hydration_runtime import (
    DiscordGatewayAcquisitionRunnerV1,
    DiscordGovernedHydrationWorkerV1,
)
from fyralis.app.discord_gateway_runtime import (
    DiscordGatewayDuplexV1,
    DiscordGatewayManagedLoopV1,
    DiscordGatewayRuntimeV1,
)
from fyralis.app.discord_gateway_transport import (
    DiscordGatewayTransportError,
    dial_discord_gateway_v1,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import DiscordActivationBindingProviderV1
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import SourceConnectionStaleWriterError
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from fyralis.app.source_transport_recovery import retryable_source_transport_failure
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.discord.types import DISCORD_API_BASE
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
)

type Selection = CurrentDiscordSelectionV1
type LifecycleLoader = Callable[[Selection], SourceConnectionLifecycleV1 | None]


class _Runner:
    def __init__(self, owner: DiscordManagedGatewayBindingProviderV1, selection: Selection) -> None:
        self.owner, self.selection = owner, selection

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        def complete() -> None:
            if self.owner._current_active(self.selection):
                on_initial_backfill_complete()

        try:
            self.owner._process(self.selection, complete)
        except Exception:
            # A background fence or explicit human transition may have replaced
            # the supervisor's earlier ACTIVE lifecycle. Never ask that stale
            # lifecycle to transition again or report false initial health.
            if not self.owner._current_active(self.selection):
                return
            raise


class DiscordManagedGatewayBindingProviderV1:
    """Inert until an ACTIVE/HEALTHY reviewed native selection is polled.

    The existing source supervisor sees one ordinary binding. This provider owns
    its single Gateway thread, metadata discovery, fair second slot, current
    generation fencing and terminal lifecycle notification. No new role or queue.
    """

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        connect: Callable[[], Connection[Any]],
        load_current: Callable[[], Selection | None],
        load_lifecycle: LifecycleLoader,
        resolve_token: Callable[[Selection], SecretStr],
        confirm_projection: Callable[[Selection], None],
        new_client: Callable[[Selection, int], DiscordOnboardingRestClientV1],
        credential_reference: str,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        backfill_start: datetime,
        backfill_end: datetime,
        owner_id: str,
        limits: SourceHttpLimitsV1,
        api_base_url: str = DISCORD_API_BASE,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        dial: Callable[[str], DiscordGatewayDuplexV1] | None = None,
        receive_timeout_seconds: float = 0.25,
        heartbeat_jitter: Callable[[], float] = random.random,
    ) -> None:
        self.state, self.connect, self.load_current, self.load_lifecycle = (
            state,
            connect,
            load_current,
            load_lifecycle,
        )
        self.resolve_token, self.confirm_projection = resolve_token, confirm_projection
        self.reference, self.objects, self.reader, self.broker = (
            credential_reference,
            objects,
            reader,
            broker,
        )
        self.owner_id, self.limits, self.api_base_url, self.now = (
            owner_id,
            limits,
            api_base_url,
            now,
        )
        self.dial, self.receive_timeout_seconds = dial, receive_timeout_seconds
        self.heartbeat_jitter = heartbeat_jitter
        self.rest = DiscordActivationBindingProviderV1(
            state=state,
            load_current=load_current,
            load_lifecycle=load_lifecycle,
            new_client=new_client,
            credential_reference=credential_reference,
            objects=objects,
            reader=reader,
            broker=broker,
            backfill_start=backfill_start,
            backfill_end=backfill_end,
            owner_id=f"{owner_id}:backfill",
            now=now,
            confirm_projection=confirm_projection,
            gateway_managed=True,
        )
        self.selection: Selection | None = None
        self.loop: DiscordGatewayManagedLoopV1 | None = None
        self.runner: _Runner | None = None
        self.composite: DiscordGatewayAcquisitionRunnerV1 | None = None
        self.backfill_complete = False
        self.last_authority_fence: DiscordGatewayAuthorityFenceV1 | None = None
        self.last_failure: Exception | None = None

    @staticmethod
    def _retryable(error: Exception) -> bool:
        return (
            isinstance(error, SourceCredentialProjectionPendingError)
            or (
                isinstance(error, AcquisitionStateConflict)
                and str(error) == "lease is stale, expired, or fenced"
            )
            or retryable_source_transport_failure(error)
        )

    @staticmethod
    def _surface_failure(error: Exception) -> Exception:
        if (
            isinstance(error, AcquisitionStateConflict)
            and str(error) == "lease is stale, expired, or fenced"
        ):
            return SourceHttpUnavailable(
                "Discord managed owner lease changed", retry_after_seconds=1
            )
        return error

    def _current(self, selection: Selection) -> None:
        if self.load_current() != selection:
            raise SourceAuthenticationError("Discord managed owner native selection changed")
        self.confirm_projection(selection)

    def _confirm_binding(self, selection: Selection) -> None:
        try:
            self._current(selection)
        except Exception:
            # The background owner or a human transition may have fenced the
            # supervisor's earlier ACTIVE binding during credential confirmation.
            if not self._current_active(selection):
                return
            raise

    def _current_active(self, selection: Selection) -> bool:
        lifecycle = self.load_lifecycle(selection)
        return (
            lifecycle is not None
            and lifecycle.snapshot.state
            in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            and self.load_current() == selection
        )

    def _notify_failure(self, selection: Selection, error: Exception) -> None:
        self.last_failure = error
        if self._retryable(error) or self.load_current() != selection:
            return
        lifecycle = self.load_lifecycle(selection)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            return
        # Only fixed codes/classes and bounded primitive facts enter the existing
        # process log. Never render exception text, provider keys or frame values.
        failure_class = "OTHER"
        for kind, label in (
            (SourceAuthenticationError, "AUTHENTICATION"),
            (DiscordGatewayProtocolError, "PROTOCOL"),
            (DiscordGatewayTransportError, "TRANSPORT"),
            (SourceMalformedResponse, "MALFORMED"),
            (ValidationError, "VALIDATION"),
            (AcquisitionStateConflict, "ACQUISITION"),
        ):
            if isinstance(error, kind):
                failure_class = label
                break
        message = error.args[0] if len(error.args) == 1 and type(error.args[0]) is str else ""
        code = (
            {
                "Gateway READY differs from reviewed application, bot or guild": "READY_IDENTITY",
                "Gateway READY lacks reviewed privileged intent access": "READY_INTENTS",
                "Gateway READY session identity is malformed": "READY_SESSION",
                "Gateway TLS verification failed": "TRANSPORT_TLS",
                "Gateway transport operation failed": "OPERATION",
            }.get(message, "OTHER")
            if failure_class != "OTHER"
            else "OTHER"
        )
        core = self.loop.runtime.core if self.loop is not None else None
        phase = core.phase if core is not None else None
        phase = (
            phase
            if type(phase) is str
            and phase
            in {
                "new",
                "hello",
                "identifying",
                "resuming",
                "active",
                "reconnect",
                "failed",
                "stopped",
            }
            else "OTHER"
        )
        logging.getLogger(__name__).error(
            "DiscordGatewayFailure code=%s class=%s phase=%s",
            code,
            failure_class,
            phase,
        )
        if isinstance(error, DiscordGatewayAuthorityChanged):
            self.last_authority_fence = error.proof
        # No raw permission metadata is published. The ordinary native transition
        # immediately fences current reads and requires a reviewed successor.
        try:
            lifecycle.require_action(
                installation_generation=selection.authority.installation_generation
            )
        except SourceConnectionStaleWriterError:
            if not self._current_active(selection):
                return
            refreshed = self.load_lifecycle(selection)
            assert refreshed is not None
            refreshed.require_action(
                installation_generation=selection.authority.installation_generation
            )

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        selected = self.load_current()
        if selected != self.selection:
            self.close()
            self.selection, self.runner = selected, None
            self.composite, self.backfill_complete = None, False
        if selected is None:
            return ()
        lifecycle = self.load_lifecycle(selected)
        if lifecycle is None or lifecycle.snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            self.close()
            return ()
        if self.runner is None:
            self.runner = _Runner(self, selected)
        return (
            SourceAcquisitionBindingV1(
                lifecycle,
                self.runner,
                confirm_credential_projection=lambda: self._confirm_binding(selected),
            ),
        )

    def _initialize(self, selection: Selection) -> None:
        if self.composite is None:
            (backfill,) = self.rest()
            hydration = DiscordGovernedHydrationWorkerV1(
                state=self.state,
                connect=self.connect,
                selection=selection,
                load_current=self.load_current,
                confirm_projection=self.confirm_projection,
                new_http=lambda selected: DiscordMessageHydrationHttpV1(
                    selection=selected,
                    load_current=self.load_current,
                    resolve_token=self.resolve_token,
                    limits=self.limits,
                    base_url=self.api_base_url,
                ),
                credential_reference=self.reference,
                objects=self.objects,
                reader=self.reader,
                broker=self.broker,
                owner_id=f"{self.owner_id}:hydration",
                clock=self.now,
            )
            self.composite = DiscordGatewayAcquisitionRunnerV1(
                hydration=hydration,
                backfill=backfill.runner,
                now=self.now,
            )
        if self.loop is not None:
            return
        self._current(selection)
        facts = DiscordGatewayDiscoveryHttpV1(
            selection=selection,
            load_current=self.load_current,
            resolve_token=self.resolve_token,
            limits=self.limits,
            base_url=self.api_base_url,
        ).fetch()
        if facts.shards != 1:
            raise SourceAuthenticationError(
                "Discord managed owner requires a single-shard bot application"
            )
        self._current(selection)
        runtime = DiscordGatewayRuntimeV1(
            state=self.state,
            selection=selection,
            load_current=self.load_current,
            resolve_token=self.resolve_token,
            credential_reference=self.reference,
            objects=self.objects,
            reader=self.reader,
            broker=self.broker,
            owner_id=f"{self.owner_id}:gateway",
            remaining_session_starts=facts.session_start_limit.remaining,
            approved_privileged_intents=frozenset(
                selection.authority.granted_intents & {"MESSAGE_CONTENT", "GUILD_MEMBERS"}
            ),
            clock=self.now,
            maximum_concurrent_leases=2,
            gateway_url=facts.gateway_url,
            session_start_reset_after_seconds=facts.session_start_limit.reset_after / 1000,
            heartbeat_jitter=self.heartbeat_jitter,
        )

        def dial(url: str) -> DiscordGatewayDuplexV1:
            self._current(selection)
            if self.dial is not None:
                return self.dial(url)
            return dial_discord_gateway_v1(
                url,
                timeout_seconds=min(10, self.limits.request_timeout_seconds),
                maximum_frame_bytes=min(
                    self.limits.max_response_bytes,
                    selection.authority.limits.maximum_response_bytes,
                ),
            )

        self.loop = DiscordGatewayManagedLoopV1(
            runtime=runtime,
            dial=dial,
            now=self.now,
            receive_timeout_seconds=self.receive_timeout_seconds,
            on_failure=lambda error: self._notify_failure(selection, error),
        )
        self.last_failure = None
        self.loop.start()

    def _process(self, selection: Selection, complete: Callable[[], None]) -> None:
        self._current(selection)
        if self.loop is not None and not self.loop.running and self.loop.failure is not None:
            failure = self.loop.failure
            self._notify_failure(selection, failure)
            if not self._retryable(failure):
                raise self._surface_failure(failure)
            self.close()
            raise self._surface_failure(failure)
        self._initialize(selection)
        assert self.composite is not None and self.loop is not None

        def backfill_complete() -> None:
            self.backfill_complete = True

        self.composite.process_once(on_initial_backfill_complete=backfill_complete)
        self._current(selection)
        if self.loop.failure is not None:
            failure = self.loop.failure
            self._notify_failure(selection, failure)
            if self._retryable(failure):
                self.close()
            raise self._surface_failure(failure)
        core = self.loop.runtime.core
        if (
            self.backfill_complete
            and self.loop.running
            and core is not None
            and core.phase == "active"
        ):
            complete()

    def close(self) -> None:
        if self.loop is not None:
            self.loop.stop(timeout_seconds=2)
            self.loop = None
