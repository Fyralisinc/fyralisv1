"""Bind approved Miro board scope to restart-safe REST reconciliation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from psycopg import Connection

from fyralis.app.miro_runtime_checkpoint import (
    MiroCheckpointConflict,
    PostgresMiroCheckpointStore,
)
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroReadOnlyClientV1,
    MiroRejected,
    authority_digest,
    capture_next,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    PostgresAcquisitionState,
    RawBroker,
    RawObjectStore,
)
from fyralis.connectors.runtime.normalization import RawObjectReader

LoadMiroConfigurationV1 = Callable[[], MiroInstallationV1 | None]
LoadMiroLifecycleV1 = Callable[[MiroInstallationV1], SourceConnectionLifecycleV1 | None]
ResolveMiroCredentialV1 = Callable[[], SourceRuntimeCredentialV1]


@dataclass
class MiroNativeAcquisitionRunnerV1:
    authority: MiroInstallationV1
    store: PostgresMiroCheckpointStore
    client: MiroReadOnlyClientV1
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    current_authority: Callable[[], MiroInstallationV1]
    run_id: str
    now: Callable[[], datetime]
    new_cycle_client: Callable[[], MiroReadOnlyClientV1] | None = None
    _client_cycle: datetime | None = field(default=None, init=False)

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        observed_at = self.now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Miro activation clock must be timezone-aware")
        if self.current_authority() != self.authority:
            raise MiroRejected("Miro current authority changed before cycle reconciliation")
        checkpoint = self.store.restart_if_due(self.run_id, now=observed_at)
        if checkpoint.kind == "done":
            on_initial_backfill_complete()
            return
        if self._client_cycle != checkpoint.captured_at:
            if self._client_cycle is not None and self.new_cycle_client is not None:
                # Renew only for an accepted durable cycle, never for a page, retry or poll tick.
                self.client = self.new_cycle_client()
            self._client_cycle = checkpoint.captured_at
        result = capture_next(
            self.authority,
            checkpoint,
            client=self.client,
            objects=self.objects,
            reader=self.reader,
            broker=self.broker,
            checkpoints=self.store,
            current_authority=self.current_authority,
        )
        if result.checkpoint.kind == "done":
            on_initial_backfill_complete()


class MiroActivationBindingProviderV1:
    def __init__(
        self,
        *,
        connect: Callable[[], Connection[Any]],
        load_enabled: LoadMiroConfigurationV1,
        load_lifecycle: LoadMiroLifecycleV1,
        resolve_credential: ResolveMiroCredentialV1,
        refresh_credential: ResolveMiroCredentialV1 | None,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        run_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not run_id or len(run_id) > 80:
            raise ValueError("Miro activation run ID is invalid")
        self._connect = connect
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._refresh_credential = refresh_credential or resolve_credential
        self._objects = objects
        self._reader = reader
        self._broker = broker
        self._run_id = run_id
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: MiroNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        artifact = self._load_enabled()
        if artifact is None:
            return ()
        if not artifact.enabled or artifact.maximum_pages <= 10:
            raise MiroRejected("Miro activation artifact is not production-enabled")
        lifecycle = self._load_lifecycle(artifact)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        expected_authority = f"team:{artifact.team_id}:user:{artifact.user_id}"
        expected_scopes = frozenset(f"board:{board_id}" for board_id in artifact.selected_board_ids)
        if (
            snapshot.connector_installation_id != artifact.connector_installation_id
            or snapshot.installation_generation != artifact.installation_generation
            or snapshot.secret_reference is None
            or snapshot.authority_reference != expected_authority
            or frozenset(snapshot.selected_scope_ids) != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise MiroRejected(
                "Miro activation artifact does not match reviewed lifecycle authority"
            )
        key = (artifact.connector_installation_id, artifact.installation_generation)
        if self._generation_key != key:
            assert snapshot.secret_reference is not None
            self._runner = self._build_runner(artifact, snapshot.secret_reference.secret_id)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, artifact: MiroInstallationV1, credential_reference: str
    ) -> MiroNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Miro activation clock must be timezone-aware")
        # Register the same native current-use authority consumed downstream before any provider
        # credential, checkpoint or raw-body work. This is metadata, not a second capture queue.
        PostgresAcquisitionState(self._connect).register_installation(
            AcquisitionInstallationV1(
                tenant_id=artifact.tenant_id,
                source_instance_id=artifact.source_instance_id,
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=artifact.installation_generation,
                source_type="miro",
                authority_digest=authority_digest(artifact),
                credential_reference=credential_reference,
                enabled=True,
            ),
            now=observed_at,
        )
        store = PostgresMiroCheckpointStore(
            self._connect,
            artifact,
            now=self._now,
        )
        try:
            initial_checkpoint = store.current(self._run_id)
        except MiroCheckpointConflict as error:
            if str(error) != "Miro runtime checkpoint is unavailable":
                raise
            initial_checkpoint = store.initialize(
                MiroCheckpointV1(
                    authority_digest=authority_digest(artifact),
                    run_id=self._run_id,
                    captured_at=observed_at,
                )
            )

        def current_authority() -> MiroInstallationV1:
            if self._load_enabled() != artifact:
                raise MiroRejected("Miro activation generation changed during acquisition")
            return artifact

        def new_client() -> MiroReadOnlyClientV1:
            current_authority()
            credential = self._resolve_credential()
            current_authority()
            return MiroReadOnlyClientV1(
                artifact,
                credential.secret,
                credential_refresh=self._refresh_credential,
            )

        client = new_client()
        runner = MiroNativeAcquisitionRunnerV1(
            authority=artifact,
            store=store,
            client=client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            current_authority=current_authority,
            run_id=self._run_id,
            now=self._now,
            new_cycle_client=new_client,
        )
        # Even a cold runner built while DONE binds its unused client to that durable cycle.
        runner._client_cycle = initial_checkpoint.captured_at
        return runner


__all__ = ["MiroActivationBindingProviderV1", "MiroNativeAcquisitionRunnerV1"]
