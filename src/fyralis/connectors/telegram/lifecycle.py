from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.connectors.runtime import AcquisitionInstallationV1, PostgresAcquisitionState
from fyralis.foundation import Contract, SourceInstanceId, TenantId

from .errors import TelegramAcquisitionError
from .normalization import (
    _NATIVE_PROVIDER_FIELDS,
    _NATIVE_RESPONSE_FIELDS,
    _array,
    _chat_id,
    _closed_json,
    _decode,
    _exact,
    _integer,
    _replay_telegram_raw_bundle_v1,
    _text,
)
from .types import (
    TelegramInstallationConfigV1,
    TelegramMessagePageDossierV1,
    TelegramNormalizationLimitsV1,
    telegram_authority_digest_v1,
)
from .update_slicing import validate_telegram_delete_slice_v1

ConnectionFactory = Callable[[], Connection[Any]]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TelegramLifecycleResourceV1(StrEnum):
    DIALOG = "dialog"
    MESSAGE = "message"
    TOPIC = "topic"


class TelegramLifecycleDimensionV1(StrEnum):
    EXISTENCE = "existence"
    CONTENT = "content"
    RELATIONSHIP = "relationship"
    INTERACTION = "interaction"
    MEDIA = "media"
    ACCESS = "access"
    MIGRATION = "migration"
    ALIAS = "alias"
    STATE = "state"


LifecycleState = Literal[
    "active",
    "deleted",
    "current",
    "available",
    "unavailable",
    "protected",
    "revoked",
    "migrated",
    "closed",
]


_VALID_PAIRS: dict[
    tuple[TelegramLifecycleResourceV1, TelegramLifecycleDimensionV1], frozenset[str]
] = {
    (TelegramLifecycleResourceV1.MESSAGE, TelegramLifecycleDimensionV1.EXISTENCE): frozenset(
        {"active", "deleted"}
    ),
    (TelegramLifecycleResourceV1.MESSAGE, TelegramLifecycleDimensionV1.CONTENT): frozenset(
        {"current"}
    ),
    (
        TelegramLifecycleResourceV1.MESSAGE,
        TelegramLifecycleDimensionV1.RELATIONSHIP,
    ): frozenset({"current"}),
    (
        TelegramLifecycleResourceV1.MESSAGE,
        TelegramLifecycleDimensionV1.INTERACTION,
    ): frozenset({"current"}),
    (TelegramLifecycleResourceV1.MESSAGE, TelegramLifecycleDimensionV1.MEDIA): frozenset(
        {"available", "unavailable", "protected"}
    ),
    (TelegramLifecycleResourceV1.DIALOG, TelegramLifecycleDimensionV1.ACCESS): frozenset(
        {"active", "revoked"}
    ),
    (TelegramLifecycleResourceV1.DIALOG, TelegramLifecycleDimensionV1.MIGRATION): frozenset(
        {"migrated"}
    ),
    (TelegramLifecycleResourceV1.DIALOG, TelegramLifecycleDimensionV1.ALIAS): frozenset(
        {"current"}
    ),
    (TelegramLifecycleResourceV1.TOPIC, TelegramLifecycleDimensionV1.STATE): frozenset(
        {"active", "closed", "deleted"}
    ),
}

_LIFECYCLE_PROVIDER_FIELDS = frozenset({"events", "schema_version", "transport_sequence"})
_LIFECYCLE_EVENT_FIELDS = frozenset(
    {
        "chat_id",
        "dimension",
        "lifecycle_state",
        "related_chat_id",
        "resource_id",
        "resource_kind",
    }
)


class TelegramLifecycleMutationV1(Contract):
    account_user_id: Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]
    resource_kind: TelegramLifecycleResourceV1
    chat_id: Annotated[int, Field(ge=-9_007_199_254_740_991, le=9_007_199_254_740_991)]
    resource_id: Annotated[int, Field(ge=-9_007_199_254_740_991, le=9_007_199_254_740_991)]
    dimension: TelegramLifecycleDimensionV1
    collection_version: Annotated[int, Field(ge=0)]
    lifecycle_state: LifecycleState
    basis: Literal["custodied_message", "exact_update"]
    fact_digest: Sha256Hex
    related_chat_id: (
        Annotated[int, Field(ge=-9_007_199_254_740_991, le=9_007_199_254_740_991)] | None
    ) = None

    @model_validator(mode="after")
    def fact_matches_resource_and_dimension(self) -> TelegramLifecycleMutationV1:
        if self.chat_id == 0 or self.resource_id == 0 or self.related_chat_id == 0:
            raise ValueError("Telegram lifecycle identities cannot be zero")
        states = _VALID_PAIRS.get((self.resource_kind, self.dimension))
        if states is None or self.lifecycle_state not in states:
            raise ValueError("Telegram lifecycle resource and dimension are inconsistent")
        if self.resource_kind is TelegramLifecycleResourceV1.DIALOG:
            if self.resource_id != self.chat_id:
                raise ValueError("Telegram dialog lifecycle identity must equal chat identity")
        elif self.resource_id < 1:
            raise ValueError("Telegram message/topic lifecycle identity must be positive")
        migration = self.dimension is TelegramLifecycleDimensionV1.MIGRATION
        if migration != (self.related_chat_id is not None):
            raise ValueError("Telegram migration requires exactly one destination dialog")
        if self.related_chat_id == self.chat_id:
            raise ValueError("Telegram migration destination must differ from source")
        if self.basis == "custodied_message" and self.dimension not in {
            TelegramLifecycleDimensionV1.EXISTENCE,
            TelegramLifecycleDimensionV1.CONTENT,
            TelegramLifecycleDimensionV1.RELATIONSHIP,
            TelegramLifecycleDimensionV1.INTERACTION,
            TelegramLifecycleDimensionV1.MEDIA,
            TelegramLifecycleDimensionV1.ACCESS,
        }:
            raise ValueError("Telegram custodied message cannot establish this lifecycle fact")
        return self


class TelegramLifecycleStateV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=4096)]
    installation_generation: Annotated[int, Field(ge=1)]
    account_user_id: Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]
    resource_kind: TelegramLifecycleResourceV1
    chat_id: int
    resource_id: int
    dimension: TelegramLifecycleDimensionV1
    collection_version: Annotated[int, Field(ge=0)]
    lifecycle_state: LifecycleState
    basis: Literal["custodied_message", "exact_update"]
    fact_digest: Sha256Hex
    related_chat_id: int | None
    revision_digest: Sha256Hex
    observed_at: datetime

    @model_validator(mode="after")
    def state_is_exact(self) -> TelegramLifecycleStateV1:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("Telegram lifecycle clock must be timezone-aware")
        mutation = TelegramLifecycleMutationV1.model_validate(
            {
                key: value
                for key, value in self.model_dump(mode="python").items()
                if key
                not in {
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                    "revision_digest",
                    "observed_at",
                }
            },
            strict=True,
        )
        expected = _revision_digest(
            self.tenant_id,
            self.source_instance_id,
            self.connector_installation_id,
            self.installation_generation,
            mutation,
        )
        if self.revision_digest != expected:
            raise ValueError("Telegram lifecycle revision digest does not match")
        return self


class TelegramLifecycleStateReceiptV1(Contract):
    current: TelegramLifecycleStateV1
    changed: bool


class TelegramMessageLifecycleSnapshotV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Annotated[str, Field(min_length=1, max_length=4096)]
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    account_user_id: Annotated[int, Field(ge=1)]
    chat_id: int
    message_id: Annotated[int, Field(ge=1)]
    topic_root_message_id: Annotated[int, Field(ge=1)] | None
    dialog_state: Literal["active", "revoked", "unknown"]
    message_state: Literal["active", "deleted", "unknown"]
    topic_state: Literal["active", "closed", "deleted", "unknown", "not_applicable"]
    media_state: Literal["available", "unavailable", "protected", "unknown"]
    migrated_to_chat_id: int | None
    access_state: Literal["active", "restricted"]

    @model_validator(mode="after")
    def access_is_restrictive(self) -> TelegramMessageLifecycleSnapshotV1:
        active = (
            self.dialog_state == "active"
            and self.message_state == "active"
            and self.topic_state != "deleted"
        )
        if self.access_state != ("active" if active else "restricted"):
            raise ValueError("Telegram lifecycle access snapshot is not restrictive")
        return self


def telegram_acquisition_installation_v1(
    configuration: TelegramInstallationConfigV1,
) -> AcquisitionInstallationV1:
    configuration = _exact_contract(configuration, TelegramInstallationConfigV1, "configuration")
    return AcquisitionInstallationV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="telegram",
        authority_digest=telegram_authority_digest_v1(configuration),
        credential_reference=(
            f"secret://environment/{configuration.session_encryption_key_reference.variable_name}"
        ),
        enabled=configuration.enabled,
        max_concurrent_leases=min(64, max(1, len(configuration.selected_dialogs))),
    )


def classify_telegram_message_page_v1(
    dossier: TelegramMessagePageDossierV1,
    configuration: TelegramInstallationConfigV1,
    *,
    collection_version: int,
) -> tuple[TelegramLifecycleMutationV1, ...]:
    dossier = _exact_contract(dossier, TelegramMessagePageDossierV1, "message dossier")
    configuration = _exact_contract(configuration, TelegramInstallationConfigV1, "configuration")
    if collection_version < 0:
        raise ValueError("Telegram lifecycle collection version cannot be negative")
    if (
        not configuration.enabled
        or dossier.installation_generation != configuration.installation_generation
        or dossier.account_user_id != configuration.expected_account_user_id
        or dossier.authority_digest != telegram_authority_digest_v1(configuration)
    ):
        raise TelegramAcquisitionError("Telegram lifecycle authority is not current")
    selected = {item.chat_id for item in configuration.selected_dialogs}
    if not {item.chat_id for item in dossier.messages} <= selected:
        raise TelegramAcquisitionError("Telegram lifecycle message dialog is not selected")

    mutations: list[TelegramLifecycleMutationV1] = []
    for chat_id in sorted({item.chat_id for item in dossier.messages}):
        mutations.append(
            _message_fact(
                configuration,
                chat_id=chat_id,
                message_id=chat_id,
                dimension=TelegramLifecycleDimensionV1.ACCESS,
                state="active",
                collection_version=collection_version,
                fact_digest=_stable_fact_digest("dialog_access", "active"),
                resource_kind=TelegramLifecycleResourceV1.DIALOG,
            )
        )
    for message in dossier.messages:
        values: tuple[tuple[TelegramLifecycleDimensionV1, LifecycleState, str], ...] = (
            (
                TelegramLifecycleDimensionV1.EXISTENCE,
                "active",
                _stable_fact_digest("message_existence", "active"),
            ),
            (
                TelegramLifecycleDimensionV1.CONTENT,
                "current",
                message.content_revision_sha256,
            ),
            (
                TelegramLifecycleDimensionV1.RELATIONSHIP,
                "current",
                message.relationship_revision_sha256,
            ),
            (
                TelegramLifecycleDimensionV1.INTERACTION,
                "current",
                message.interaction_revision_sha256,
            ),
            (
                TelegramLifecycleDimensionV1.MEDIA,
                "protected" if message.has_protected_content else "available",
                _stable_fact_digest(
                    "message_media",
                    "protected" if message.has_protected_content else "available",
                    tuple(item.model_dump(mode="json") for item in message.media),
                ),
            ),
        )
        for dimension, state, digest in values:
            mutations.append(
                _message_fact(
                    configuration,
                    chat_id=message.chat_id,
                    message_id=message.message_id,
                    dimension=dimension,
                    state=state,
                    collection_version=collection_version,
                    fact_digest=digest,
                )
            )
    return tuple(
        sorted(
            mutations,
            key=lambda item: (
                item.chat_id,
                item.resource_kind.value,
                item.resource_id,
                item.dimension.value,
            ),
        )
    )


def normalize_telegram_lifecycle_updates_v1(
    raw_bundle: bytes,
    configuration: TelegramInstallationConfigV1,
    *,
    collection_version: int,
    limits: TelegramNormalizationLimitsV1 | None = None,
) -> tuple[TelegramLifecycleMutationV1, ...]:
    if collection_version < 0:
        raise ValueError("Telegram lifecycle collection version cannot be negative")
    selected_limits, process, provider_raw, _, account_user_id, custody_kind, _ = (
        _replay_telegram_raw_bundle_v1(raw_bundle, configuration, limits=limits)
    )
    if custody_kind != "updates":
        raise TelegramAcquisitionError("Telegram lifecycle controls require an exact update batch")
    provider_value = _closed_json(provider_raw, label="lifecycle provider payload")
    schema_version = provider_value.get("schema_version")
    native = schema_version == "telegram-selected-native-page-v2"
    provider = _exact(
        provider_value,
        _NATIVE_PROVIDER_FIELDS if native else _LIFECYCLE_PROVIDER_FIELDS,
        label="lifecycle provider payload",
    )
    if schema_version not in {
        "telegram-selected-lifecycle-page-v1",
        "telegram-selected-native-page-v2",
    }:
        raise TelegramAcquisitionError("unsupported Telegram lifecycle payload version")
    _text(provider["transport_sequence"], label="transport sequence", maximum=4096)
    raw_messages: list[object] = []
    if native:
        raw_messages = _array(
            provider["messages"],
            label="message",
            maximum=selected_limits.max_messages_per_page,
        )
        native_responses = _array(
            provider["native_responses"], label="native response", maximum=100_000
        )
        for raw_response in native_responses:
            response = _exact(
                raw_response,
                _NATIVE_RESPONSE_FIELDS,
                label="native response",
            )
            _text(response["operation"], label="native operation", maximum=128)
            exact_raw = _decode(
                response["raw_base64"],
                label="native response base64",
                maximum=selected_limits.max_provider_payload_bytes,
            )
            if hashlib.sha256(exact_raw).hexdigest() != response["raw_sha256"]:
                raise TelegramAcquisitionError("native response digest mismatch")
    validate_telegram_delete_slice_v1(
        provider, process, maximum_ids=configuration.limits.max_updates_per_batch
    )
    raw_events = _array(
        provider["events"],
        label="lifecycle event",
        maximum=selected_limits.max_messages_per_page,
    )
    if len(raw_events) + len(raw_messages) != process.item_count:
        raise TelegramAcquisitionError(
            "Telegram lifecycle item count does not match process response"
        )
    selected_chats = {item.chat_id for item in configuration.selected_dialogs}
    mutations: list[TelegramLifecycleMutationV1] = []
    for raw_event in raw_events:
        event = _exact(raw_event, _LIFECYCLE_EVENT_FIELDS, label="lifecycle event")
        chat_id = _chat_id(event["chat_id"], label="lifecycle chat ID")
        if chat_id not in selected_chats:
            raise TelegramAcquisitionError("Telegram lifecycle event dialog is not selected")
        resource_kind_raw = _text(
            event["resource_kind"], label="lifecycle resource kind", maximum=32
        )
        dimension_raw = _text(event["dimension"], label="lifecycle dimension", maximum=32)
        state_raw = _text(event["lifecycle_state"], label="lifecycle state", maximum=32)
        try:
            resource_kind = TelegramLifecycleResourceV1(resource_kind_raw)
            dimension = TelegramLifecycleDimensionV1(dimension_raw)
        except ValueError as error:
            raise TelegramAcquisitionError("unsupported Telegram lifecycle event kind") from error
        resource_id = (
            _chat_id(event["resource_id"], label="lifecycle resource ID")
            if resource_kind is TelegramLifecycleResourceV1.DIALOG
            else _integer(event["resource_id"], label="lifecycle resource ID")
        )
        related_chat_id = (
            None
            if event["related_chat_id"] is None
            else _chat_id(event["related_chat_id"], label="lifecycle related chat ID")
        )
        try:
            mutation = TelegramLifecycleMutationV1(
                account_user_id=account_user_id,
                resource_kind=resource_kind,
                chat_id=chat_id,
                resource_id=resource_id,
                dimension=dimension,
                collection_version=collection_version,
                lifecycle_state=cast(LifecycleState, state_raw),
                basis="exact_update",
                fact_digest=_stable_fact_digest("exact_update", event),
                related_chat_id=related_chat_id,
            )
        except ValueError as error:
            raise TelegramAcquisitionError("invalid Telegram lifecycle event semantics") from error
        mutations.append(mutation)
    touched_chats = {item.chat_id for item in mutations}
    for raw_message in raw_messages:
        if type(raw_message) is not dict:
            raise TelegramAcquisitionError("invalid native update message")
        touched_chats.add(_chat_id(raw_message.get("chat_id"), label="message chat ID"))
    if touched_chats != set(process.chat_ids):
        raise TelegramAcquisitionError(
            "Telegram lifecycle update dialog coordinates do not match events"
        )
    keys = tuple(
        (item.resource_kind, item.chat_id, item.resource_id, item.dimension) for item in mutations
    )
    if len(keys) != len(set(keys)):
        raise TelegramAcquisitionError("duplicate Telegram lifecycle dimension in update batch")
    return tuple(
        sorted(
            mutations,
            key=lambda item: (
                item.chat_id,
                item.resource_kind.value,
                item.resource_id,
                item.dimension.value,
            ),
        )
    )


def classify_telegram_inert_result_v1(
    result: Literal["collection_absence", "ambiguous_provider_error"],
) -> tuple[TelegramLifecycleMutationV1, ...]:
    if result not in {"collection_absence", "ambiguous_provider_error"}:
        raise ValueError("unsupported Telegram inert lifecycle result")
    return ()


class PostgresTelegramLifecycleState:
    """Immutable Telegram lifecycle facts with one head per independent dimension."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def register_configuration(
        self, configuration: TelegramInstallationConfigV1, *, now: datetime
    ) -> None:
        configuration = _exact_contract(
            configuration, TelegramInstallationConfigV1, "configuration"
        )
        PostgresAcquisitionState(self._connect).register_installation(
            telegram_acquisition_installation_v1(configuration), now=now
        )

    def apply(
        self,
        configuration: TelegramInstallationConfigV1,
        mutation: TelegramLifecycleMutationV1,
        *,
        observed_at: datetime,
    ) -> TelegramLifecycleStateReceiptV1:
        configuration = _exact_contract(
            configuration, TelegramInstallationConfigV1, "configuration"
        )
        mutation = _exact_contract(mutation, TelegramLifecycleMutationV1, "mutation")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Telegram lifecycle clock must be timezone-aware")
        selected = {item.chat_id for item in configuration.selected_dialogs}
        if (
            not configuration.enabled
            or mutation.account_user_id != configuration.expected_account_user_id
            or mutation.chat_id not in selected
        ):
            raise TelegramAcquisitionError("Telegram lifecycle authority is not current")
        authority = telegram_acquisition_installation_v1(configuration)
        key = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            mutation.account_user_id,
            mutation.resource_kind.value,
            mutation.chat_id,
            mutation.resource_id,
            mutation.dimension.value,
        )
        digest = _revision_digest(*key[:4], mutation)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._assert_current_installation(cursor, configuration, authority)
            current = self._current_row(cursor, key, for_update=True)
            if current is not None:
                state = _state_from_row(current)
                if mutation.collection_version < state.collection_version:
                    return TelegramLifecycleStateReceiptV1(current=state, changed=False)
                if mutation.collection_version == state.collection_version:
                    if state.revision_digest != digest:
                        raise TelegramAcquisitionError(
                            "Telegram same collection version has different lifecycle content"
                        )
                    return TelegramLifecycleStateReceiptV1(current=state, changed=False)
            cursor.execute(
                """
                INSERT INTO connector_runtime.telegram_lifecycle_revisions (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, account_user_id, resource_kind, chat_id,
                    resource_id, dimension, collection_version, lifecycle_state, basis,
                    fact_digest, related_chat_id, revision_digest, observed_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    *key,
                    mutation.collection_version,
                    mutation.lifecycle_state,
                    mutation.basis,
                    mutation.fact_digest,
                    mutation.related_chat_id,
                    digest,
                    observed_at,
                ),
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_telegram_lifecycle (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, account_user_id, resource_kind, chat_id,
                    resource_id, dimension, collection_version, revision_digest, updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, account_user_id, resource_kind, chat_id,
                    resource_id, dimension
                ) DO UPDATE SET collection_version=EXCLUDED.collection_version,
                    revision_digest=EXCLUDED.revision_digest, updated_at=EXCLUDED.updated_at
                """,
                (*key, mutation.collection_version, digest, observed_at),
            )
        return TelegramLifecycleStateReceiptV1(
            current=TelegramLifecycleStateV1(
                tenant_id=configuration.tenant_id,
                source_instance_id=configuration.source_instance_id,
                connector_installation_id=configuration.connector_installation_id,
                installation_generation=configuration.installation_generation,
                **mutation.model_dump(mode="python"),
                revision_digest=digest,
                observed_at=observed_at,
            ),
            changed=True,
        )

    def current(
        self,
        configuration: TelegramInstallationConfigV1,
        *,
        resource_kind: TelegramLifecycleResourceV1,
        chat_id: int,
        resource_id: int,
        dimension: TelegramLifecycleDimensionV1,
    ) -> TelegramLifecycleStateV1 | None:
        configuration = _exact_contract(
            configuration, TelegramInstallationConfigV1, "configuration"
        )
        key = (
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.connector_installation_id,
            configuration.installation_generation,
            configuration.expected_account_user_id,
            resource_kind.value,
            chat_id,
            resource_id,
            dimension.value,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._assert_current_installation(
                cursor, configuration, telegram_acquisition_installation_v1(configuration)
            )
            row = self._current_row(cursor, key, for_update=False)
        return None if row is None else _state_from_row(row)

    def message_access_snapshot(
        self,
        configuration: TelegramInstallationConfigV1,
        *,
        chat_id: int,
        message_id: int,
        topic_root_message_id: int | None,
    ) -> TelegramMessageLifecycleSnapshotV1:
        configuration = _exact_contract(
            configuration, TelegramInstallationConfigV1, "configuration"
        )
        requested: tuple[
            tuple[TelegramLifecycleResourceV1, int, TelegramLifecycleDimensionV1], ...
        ] = (
            (TelegramLifecycleResourceV1.DIALOG, chat_id, TelegramLifecycleDimensionV1.ACCESS),
            (
                TelegramLifecycleResourceV1.DIALOG,
                chat_id,
                TelegramLifecycleDimensionV1.MIGRATION,
            ),
            (
                TelegramLifecycleResourceV1.MESSAGE,
                message_id,
                TelegramLifecycleDimensionV1.EXISTENCE,
            ),
            (TelegramLifecycleResourceV1.MESSAGE, message_id, TelegramLifecycleDimensionV1.MEDIA),
        )
        if topic_root_message_id is not None:
            requested += (
                (
                    TelegramLifecycleResourceV1.TOPIC,
                    topic_root_message_id,
                    TelegramLifecycleDimensionV1.STATE,
                ),
            )
        states = {
            (resource, dimension): self.current(
                configuration,
                resource_kind=resource,
                chat_id=chat_id,
                resource_id=resource_id,
                dimension=dimension,
            )
            for resource, resource_id, dimension in requested
        }
        dialog = states.get(
            (TelegramLifecycleResourceV1.DIALOG, TelegramLifecycleDimensionV1.ACCESS)
        )
        message = states.get(
            (TelegramLifecycleResourceV1.MESSAGE, TelegramLifecycleDimensionV1.EXISTENCE)
        )
        topic = states.get((TelegramLifecycleResourceV1.TOPIC, TelegramLifecycleDimensionV1.STATE))
        media = states.get(
            (TelegramLifecycleResourceV1.MESSAGE, TelegramLifecycleDimensionV1.MEDIA)
        )
        migration = states.get(
            (TelegramLifecycleResourceV1.DIALOG, TelegramLifecycleDimensionV1.MIGRATION)
        )
        dialog_state = "unknown" if dialog is None else dialog.lifecycle_state
        message_state = "unknown" if message is None else message.lifecycle_state
        topic_state = (
            "not_applicable"
            if topic_root_message_id is None
            else "unknown"
            if topic is None
            else topic.lifecycle_state
        )
        media_state = "unknown" if media is None else media.lifecycle_state
        active = dialog_state == "active" and message_state == "active" and topic_state != "deleted"
        return TelegramMessageLifecycleSnapshotV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            authority_digest=telegram_authority_digest_v1(configuration),
            account_user_id=configuration.expected_account_user_id,
            chat_id=chat_id,
            message_id=message_id,
            topic_root_message_id=topic_root_message_id,
            dialog_state=cast(Literal["active", "revoked", "unknown"], dialog_state),
            message_state=cast(Literal["active", "deleted", "unknown"], message_state),
            topic_state=cast(
                Literal["active", "closed", "deleted", "unknown", "not_applicable"],
                topic_state,
            ),
            media_state=cast(
                Literal["available", "unavailable", "protected", "unknown"], media_state
            ),
            migrated_to_chat_id=None if migration is None else migration.related_chat_id,
            access_state="active" if active else "restricted",
        )

    @staticmethod
    def _assert_current_installation(
        cursor: Any,
        configuration: TelegramInstallationConfigV1,
        authority: AcquisitionInstallationV1,
    ) -> None:
        cursor.execute(
            """
            SELECT installation_generation, source_type, authority_digest, enabled
            FROM connector_runtime.ingestion_installations
            WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
            FOR UPDATE
            """,
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
            ),
        )
        installation = cursor.fetchone()
        if installation is None or (
            int(installation["installation_generation"]) != configuration.installation_generation
            or installation["source_type"] != "telegram"
            or installation["authority_digest"] != authority.authority_digest
            or installation["enabled"] is not True
        ):
            raise TelegramAcquisitionError("Telegram lifecycle authority is not current")

    @staticmethod
    def _current_row(
        cursor: Any, key: tuple[object, ...], *, for_update: bool
    ) -> dict[str, object] | None:
        cursor.execute(
            f"""
            SELECT revision.*
            FROM connector_runtime.current_telegram_lifecycle AS current
            JOIN connector_runtime.telegram_lifecycle_revisions AS revision USING (
                tenant_id, source_instance_id, connector_installation_id,
                installation_generation, account_user_id, resource_kind, chat_id,
                resource_id, dimension, collection_version, revision_digest
            )
            WHERE current.tenant_id=%s AND current.source_instance_id=%s
              AND current.connector_installation_id=%s
              AND current.installation_generation=%s AND current.account_user_id=%s
              AND current.resource_kind=%s AND current.chat_id=%s
              AND current.resource_id=%s AND current.dimension=%s
            {"FOR UPDATE OF current" if for_update else ""}
            """,
            key,
        )
        return cast(dict[str, object] | None, cursor.fetchone())


def _message_fact(
    configuration: TelegramInstallationConfigV1,
    *,
    chat_id: int,
    message_id: int,
    dimension: TelegramLifecycleDimensionV1,
    state: LifecycleState,
    collection_version: int,
    fact_digest: str,
    resource_kind: TelegramLifecycleResourceV1 = TelegramLifecycleResourceV1.MESSAGE,
) -> TelegramLifecycleMutationV1:
    return TelegramLifecycleMutationV1(
        account_user_id=configuration.expected_account_user_id,
        resource_kind=resource_kind,
        chat_id=chat_id,
        resource_id=message_id,
        dimension=dimension,
        collection_version=collection_version,
        lifecycle_state=state,
        basis="custodied_message",
        fact_digest=fact_digest,
    )


def _stable_fact_digest(*values: object) -> str:
    return hashlib.sha256(_canonical_bytes(values)).hexdigest()


def _revision_digest(
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    mutation: TelegramLifecycleMutationV1,
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "connector_installation_id": connector_installation_id,
                "installation_generation": installation_generation,
                "mutation": mutation.model_dump(mode="json"),
                "source_instance_id": source_instance_id,
                "tenant_id": tenant_id,
            }
        )
    ).hexdigest()


def _state_from_row(row: dict[str, object]) -> TelegramLifecycleStateV1:
    return TelegramLifecycleStateV1(
        tenant_id=TenantId(str(row["tenant_id"])),
        source_instance_id=SourceInstanceId(str(row["source_instance_id"])),
        connector_installation_id=str(row["connector_installation_id"]),
        installation_generation=int(str(row["installation_generation"])),
        account_user_id=int(str(row["account_user_id"])),
        resource_kind=TelegramLifecycleResourceV1(str(row["resource_kind"])),
        chat_id=int(str(row["chat_id"])),
        resource_id=int(str(row["resource_id"])),
        dimension=TelegramLifecycleDimensionV1(str(row["dimension"])),
        collection_version=int(str(row["collection_version"])),
        lifecycle_state=cast(LifecycleState, str(row["lifecycle_state"])),
        basis=cast(Literal["custodied_message", "exact_update"], str(row["basis"])),
        fact_digest=str(row["fact_digest"]),
        related_chat_id=(
            None if row["related_chat_id"] is None else int(str(row["related_chat_id"]))
        ),
        revision_digest=str(row["revision_digest"]),
        observed_at=cast(datetime, row["observed_at"]),
    )


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _exact_contract[ContractT: Contract](
    value: object, expected: type[ContractT], label: str
) -> ContractT:
    if type(value) is not expected:
        raise TypeError(f"Telegram lifecycle requires an exact {label} contract")
    contract = cast(Contract, value)
    return expected.model_validate(contract.model_dump(mode="python"), strict=True)
