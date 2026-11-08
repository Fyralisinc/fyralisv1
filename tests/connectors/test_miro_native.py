from __future__ import annotations

import hashlib
import io
import json
from datetime import UTC, datetime
from email.message import Message
from typing import Any, ClassVar
from urllib.error import HTTPError

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.miro.native import (
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroRawNormalizerV1,
    MiroReadOnlyClientV1,
    MiroRejected,
    MiroStepV1,
    activate,
    authority_digest,
    build_runtime_client,
    capture_next,
    reject_webhook,
    replay_control,
    run_canary,
    trusted_miro_authority_v1,
)
from fyralis.connectors.runtime.custody import RawCustodyError
from fyralis.connectors.runtime.fakes import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
)
from fyralis.connectors.runtime.normalization import deliver_raw_message_v1
from fyralis.connectors.runtime.types import RawDeliveryV1
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import deserialize_normalized_envelope

NOW = datetime(2026, 11, 6, tzinfo=UTC)
CONTEXT = b'{"type":"token","team":{"id":"10"},"user":{"id":"20"},"scopes":["boards:read"]}'
BOARD = {"id": "board=", "name": "Planning", "team": {"id": "10"}}


def raw(value: object) -> bytes:
    return json.dumps(value).encode()


def authority(*, enabled: bool = False, maximum_pages: int = 10) -> MiroInstallationV1:
    return MiroInstallationV1(
        tenant_id=TenantId("tenant-test"),
        source_instance_id=SourceInstanceId("miro:test"),
        connector_installation_id="install-test",
        installation_generation=1,
        team_id="10",
        user_id="20",
        credential_reference="secret-ref:miro/test",
        selected_board_ids=("board=",),
        required_compartments=frozenset({"miro-private"}),
        enabled=enabled,
        maximum_pages=maximum_pages,
        page_size=10,
    )


def test_trusted_miro_authority_preserves_selected_boards_and_access_scope() -> None:
    trusted = trusted_miro_authority_v1(authority(enabled=True))
    assert trusted.installation.active
    assert trusted.allowed_primary_references == ("board=",)
    assert trusted.required_compartments == frozenset({"miro-private"})


class Checkpoints:
    def __init__(self, checkpoint: MiroCheckpointV1) -> None:
        self.current = checkpoint
        self.fail = False

    def advance(self, previous: MiroCheckpointV1, successor: MiroCheckpointV1) -> None:
        if self.fail:
            raise RuntimeError("synthetic checkpoint crash")
        assert previous == self.current
        assert successor.page_number == previous.page_number + 1
        self.current = successor


class Client:
    def __init__(self, config: MiroInstallationV1) -> None:
        self.authority_digest = authority_digest(config)
        self.calls: list[MiroCheckpointV1] = []
        self.responses = [
            CONTEXT,
            raw({"data": [BOARD], "total": 1, "size": 1, "offset": 0, "limit": 10}),
            raw(BOARD),
            raw(
                {
                    "data": [{"id": "item1", "type": "text", "data": {"content": "<p>Exact</p>"}}],
                    "size": 1,
                    "limit": 10,
                }
            ),
        ]

    def read(self, checkpoint: MiroCheckpointV1) -> bytes:
        self.calls.append(checkpoint)
        return self.responses.pop(0)


class Run:
    def __init__(self, config: MiroInstallationV1 | None = None) -> None:
        self.config = config or authority()
        self.client = Client(self.config)
        self.objects = InMemoryRawObjectStore()
        self.broker = InMemoryRawBroker()
        self.initial = MiroCheckpointV1(
            authority_digest=authority_digest(self.config), run_id="canary-1", captured_at=NOW
        )
        self.checkpoints = Checkpoints(self.initial)

    def step(self, *, canary: bool = True) -> MiroStepV1:
        return capture_next(
            self.config,
            self.checkpoints.current,
            client=self.client,
            objects=self.objects,
            reader=self.objects,
            broker=self.broker,
            checkpoints=self.checkpoints,
            current_authority=lambda: self.config,
            canary=canary,
        )


def test_disabled_canary_explicit_activation_and_new_authority() -> None:
    run = Run()
    assert not run.config.enabled
    calls: list[str] = []

    def resolve(reference: str) -> SecretStr:
        calls.append(reference)
        return SecretStr("test-secret")

    assert build_runtime_client(run.config, resolve) is None
    assert not calls
    with pytest.raises(MiroRejected, match="disabled"):
        run.step(canary=False)
    assert not run.client.calls
    receipt = run_canary(
        run.config,
        run.initial,
        client=run.client,
        objects=run.objects,
        reader=run.objects,
        broker=run.broker,
        checkpoints=run.checkpoints,
        current_authority=lambda: run.config,
    )
    assert receipt.completed_checkpoint.kind == "done"
    assert len(receipt.raw_digests) == 4
    with pytest.raises(MiroRejected, match="approval"):
        activate(run.config, receipt, explicitly_approved=False)
    active = activate(run.config, receipt, explicitly_approved=True)
    assert active.enabled and active.maximum_pages == 1000
    assert authority_digest(active) != receipt.authority_digest
    assert build_runtime_client(active, resolve) is not None
    assert calls == [active.credential_reference]
    changed = run.config.model_copy(update={"installation_generation": 2})
    with pytest.raises(MiroRejected):
        activate(changed, receipt, explicitly_approved=True)
    with pytest.raises(MiroRejected, match="already complete"):
        run.step()


def test_disabled_canary_covers_every_explicit_selected_board() -> None:
    second = {"id": "board2", "name": "Roadmap", "team": {"id": "10"}}
    config = authority().model_copy(
        update={"selected_board_ids": ("board2", "board="), "maximum_pages": 30}
    )
    # Model validation keeps selection canonical when produced by onboarding.
    config = MiroInstallationV1.model_validate(
        {**config.model_dump(), "selected_board_ids": ("board2", "board=")}
    )
    run = Run(config)
    run.client.responses = [
        CONTEXT,
        raw(
            {
                "data": [BOARD, second],
                "total": 2,
                "size": 2,
                "offset": 0,
                "limit": 10,
            }
        ),
        raw(second),
        raw({"data": [], "size": 0, "limit": 10}),
        raw(BOARD),
        raw({"data": [], "size": 0, "limit": 10}),
    ]

    receipt = run_canary(
        config,
        run.initial,
        client=run.client,
        objects=run.objects,
        reader=run.objects,
        broker=run.broker,
        checkpoints=run.checkpoints,
        current_authority=lambda: config,
    )

    assert receipt.completed_checkpoint.kind == "done"
    assert receipt.completed_checkpoint.board_index == 2
    assert len(receipt.raw_digests) == 6


@pytest.mark.parametrize("failure", ["objects", "broker", "checkpoint"])
def test_restart_before_checkpoint_uses_sealed_bytes(failure: str) -> None:
    run = Run()
    run.objects.fail_writes = failure == "objects"
    run.broker.fail_publishes = failure == "broker"
    run.checkpoints.fail = failure == "checkpoint"
    with pytest.raises((RawCustodyError, RuntimeError)):
        run.step()
    assert run.checkpoints.current == run.initial
    run.objects.fail_writes = run.broker.fail_publishes = run.checkpoints.fail = False
    if failure == "objects":
        run.client.responses.insert(0, CONTEXT)
    else:
        run.client.responses.clear()
    result = run.step()
    assert result.control.disposition == "context_verified"
    assert len(run.client.calls) == (2 if failure == "objects" else 1)
    assert run.objects.write_count == run.broker.publish_count == 1


def test_offset_and_item_cursor_duplicates_and_credential_free_replay() -> None:
    run = Run()
    run.client.responses[1] = raw(
        {"data": [BOARD], "total": 2, "size": 1, "offset": 0, "limit": 10}
    )
    run.client.responses.insert(
        2, raw({"data": [BOARD], "total": 2, "size": 1, "offset": 1, "limit": 10})
    )
    run.client.responses[-1] = raw(
        {
            "data": [{"id": "b"}, {"id": "a"}, {"id": "a"}],
            "size": 3,
            "cursor": "next+/=",
            "limit": 10,
        }
    )
    run.client.responses.append(raw({"data": [{"id": "b"}], "size": 1, "limit": 10}))
    controls = []
    while run.checkpoints.current.kind != "done":
        before = run.checkpoints.current
        step = run.step()
        body = run.objects.read(step.custody.object_receipt.object_key)
        replay = replay_control(run.config, before, body, expected_digest=step.custody.page_digest)
        assert replay.control == step.control and replay.checkpoint == step.checkpoint
        controls.append(step.control)
    assert [cp.offset for cp in run.client.calls if cp.kind == "discovery"] == [0, 1]
    assert [cp.cursor for cp in run.client.calls if cp.kind == "items"] == [None, "next+/="]
    assert controls[-2].resource_ids == ("a", "b")
    assert all(not c.absence_is_deletion and not c.lifecycle_complete for c in controls)
    assert controls[-1].required_compartments == frozenset({"miro-private"})
    with pytest.raises(MiroRejected, match="digest"):
        replay_control(
            run.config,
            run.initial,
            CONTEXT + b" ",
            expected_digest=hashlib.sha256(CONTEXT).hexdigest(),
        )


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"team":{"id":"99"},"user":{"id":"20"},"scopes":["boards:read"]}',
    ],
)
def test_invalid_raw_custodied_but_never_advances(body: bytes) -> None:
    run = Run()
    run.client.responses[0] = body
    with pytest.raises(MiroRejected):
        run.step()
    assert run.objects.write_count == run.broker.publish_count == 1
    assert run.checkpoints.current == run.initial


def test_wrong_grant_actionable_correction_completes_new_generation() -> None:
    run = Run()
    client = MiroReadOnlyClientV1(run.config, SecretStr("wrong-grant"), sleep=lambda _: None)
    client._http._opener = Opener([CONTEXT.replace(b'"boards:read"', b'"boards:write"')])  # type: ignore[assignment]
    with pytest.raises(MiroRejected, match="correct the grant"):
        capture_next(
            run.config,
            run.initial,
            client=client,
            objects=run.objects,
            reader=run.objects,
            broker=run.broker,
            checkpoints=run.checkpoints,
            current_authority=lambda: run.config,
            canary=True,
        )
    corrected = Run(run.config.model_copy(update={"installation_generation": 2}))
    client = MiroReadOnlyClientV1(
        corrected.config, SecretStr("correct-grant"), sleep=lambda _: None
    )
    client._http._opener = Opener(corrected.client.responses)  # type: ignore[assignment,arg-type]
    run_canary(
        corrected.config,
        corrected.initial,
        client=client,
        objects=corrected.objects,
        reader=corrected.objects,
        broker=corrected.broker,
        checkpoints=corrected.checkpoints,
        current_authority=lambda: corrected.config,
    )
    assert corrected.checkpoints.current.kind == "done"
    assert run.checkpoints.current == run.initial


def test_board_team_denial_cursor_loop_and_bounds() -> None:
    run = Run()
    run.client.responses[2] = raw({**BOARD, "team": {"id": "99"}})
    run.step()
    run.step()
    before = run.checkpoints.current
    with pytest.raises(MiroRejected, match="escaped"):
        run.step()
    assert before == run.checkpoints.current
    run = Run()
    run.client.responses[-1] = raw({"data": [{"id": "i"}], "size": 1, "cursor": "repeat"})
    run.client.responses.append(run.client.responses[-1])
    for _ in range(4):
        run.step()
    before = run.checkpoints.current
    with pytest.raises(MiroRejected, match="repeated"):
        run.step()
    assert before == run.checkpoints.current
    capped = Run(authority(maximum_pages=1))
    capped.step()
    with pytest.raises(MiroRejected, match="budget"):
        capped.step()
    assert len(capped.client.calls) == 1


def test_scope_fence_after_raw_publish_before_checkpoint() -> None:
    run = Run()
    count = 0

    def current() -> MiroInstallationV1:
        nonlocal count
        count += 1
        return run.config if count == 1 else run.config.model_copy(update={"enabled": True})

    with pytest.raises(MiroRejected, match="before checkpoint"):
        capture_next(
            run.config,
            run.initial,
            client=run.client,
            objects=run.objects,
            reader=run.objects,
            broker=run.broker,
            checkpoints=run.checkpoints,
            current_authority=current,
            canary=True,
        )
    assert run.objects.write_count == run.broker.publish_count == 1
    assert run.checkpoints.current == run.initial


def test_reconciliation_empty_visibility_is_never_deletion() -> None:
    run = Run()
    run.client.responses[1] = raw({"data": [], "total": 0, "size": 0, "offset": 0, "limit": 10})
    run.step()
    inventory = run.step()
    assert inventory.control.resource_ids == () and not inventory.control.absence_is_deletion
    # Explicit selection is independent of discovery: missed list entries still get exact reads.
    run.step()
    final = run.step()
    assert final.checkpoint.kind == "done"
    with pytest.raises(MiroRejected, match="retired"):
        reject_webhook()


def test_raw_control_delivery_and_duplicate_offset_are_deterministic() -> None:
    run = Run()
    run.step()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.miro", partition=0, offset=0, message=run.broker.messages[0]
    )
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    normalizer = MiroRawNormalizerV1(run.config, run.initial)
    for _ in range(2):
        deliver_raw_message_v1(
            delivery, objects=run.objects, normalizer=normalizer, broker=broker, offsets=offsets
        )
    assert broker.publish_count == 1
    assert broker.messages[0].kind.value == "control"
    assert b"pending_canonical" not in broker.messages[0].payload


def test_enabled_board_and_item_replay_emit_access_fenced_candidates() -> None:
    run = Run(authority(enabled=True))
    checkpoints: list[MiroCheckpointV1] = []
    steps: list[MiroStepV1] = []
    while run.checkpoints.current.kind != "done":
        checkpoints.append(run.checkpoints.current)
        steps.append(run.step(canary=False))
    assert [checkpoint.kind for checkpoint in checkpoints] == [
        "context",
        "discovery",
        "board",
        "items",
    ]
    envelopes = []
    for offset, (checkpoint, step, message) in enumerate(
        zip(checkpoints, steps, run.broker.messages, strict=True)
    ):
        broker = InMemoryNormalizationBroker()
        receipt = deliver_raw_message_v1(
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.miro",
                partition=2,
                offset=offset,
                message=message,
            ),
            objects=run.objects,
            broker=broker,
            offsets=InMemoryRawOffsetStore(),
            normalizer=MiroRawNormalizerV1(run.config, checkpoint),
        )
        if checkpoint.kind in {"context", "discovery"}:
            assert receipt.outcome == "control"
            continue
        assert receipt.outcome == "normalized"
        normalized = [item for item in broker.messages if item.kind.value == "normalized_envelope"]
        assert len(normalized) == 1
        envelope = deserialize_normalized_envelope(normalized[0].payload)
        assert envelope.payload.access_assertion.required_compartments == frozenset(
            {"miro-private"}
        )
        assert envelope.payload.primary_object_claim.reference_value == "board="
        assert envelope.raw_lineage.raw_object_key == step.control.raw_object_key
        assert envelope.raw_lineage.partition == 2 and envelope.raw_lineage.offset == offset
        assert envelope.normalized_at == NOW
        envelopes.append(envelope)
    assert [envelope.payload.source_item_key for envelope in envelopes] == [
        "miro:board:board=",
        "miro:board:board=:item:item1",
    ]
    assert [envelope.payload.primary_object_claim.relationship for envelope in envelopes] == [
        "board_is_miro_board",
        "item_belongs_to_miro_board",
    ]


def test_disabled_miro_canary_replay_remains_control_only() -> None:
    run = Run()
    for _ in range(3):
        before = run.checkpoints.current
        step = run.step()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.miro", partition=0, offset=0, message=run.broker.messages[-1]
    )
    broker = InMemoryNormalizationBroker()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=MiroRawNormalizerV1(run.config, before),
    )
    assert step.control.disposition == "pending_canonical_mapping"
    assert receipt.outcome == "control"
    assert [message.kind.value for message in broker.messages] == ["control"]


@pytest.mark.parametrize(
    "body",
    [
        {"data": [], "size": 0, "links": {"next": "https://untrusted.invalid"}},
        {"data": [], "size": 0, "total": 5},
        {"data": [{"id": "i"}], "size": 2},
    ],
)
def test_partial_item_pages_do_not_complete(body: dict[str, object]) -> None:
    run = Run()
    run.client.responses[-1] = raw(body)
    for _ in range(3):
        run.step()
    before = run.checkpoints.current
    with pytest.raises(MiroRejected):
        run.step()
    assert run.checkpoints.current == before
    assert run.objects.write_count == run.broker.publish_count == 4


def test_edit_reconciliation_new_run_keeps_exact_revisions() -> None:
    run = Run()
    for _ in range(3):
        run.step()
    original = run.step()
    successor = Run(run.config)
    successor.initial = successor.initial.model_copy(update={"run_id": "reconcile-2"})
    successor.checkpoints = Checkpoints(successor.initial)
    successor.client.responses[-1] = successor.client.responses[-1].replace(b"Exact", b"Edited")
    for _ in range(3):
        successor.step()
    edited = successor.step()
    assert original.control.resource_ids == edited.control.resource_ids
    assert original.control.raw_digest != edited.control.raw_digest
    assert original.control.raw_object_key != edited.control.raw_object_key
    assert not edited.control.lifecycle_complete


def test_invalid_raw_delivery_is_dlq_and_no_evidence() -> None:
    run = Run()
    run.client.responses[0] = b"not json"
    with pytest.raises(MiroRejected):
        run.step()
    broker = InMemoryNormalizationBroker()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.miro", partition=0, offset=0, message=run.broker.messages[0]
    )
    deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        normalizer=MiroRawNormalizerV1(run.config, run.initial),
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
    )
    assert broker.publish_count == 1
    assert all(message.kind.value == "dlq" for message in broker.messages)


class Response(io.BytesIO):
    headers: ClassVar[dict[str, str]] = {"Content-Type": "application/json"}


class Opener:
    def __init__(self, responses: list[bytes | HTTPError]) -> None:
        self.responses = responses
        self.requests: list[Any] = []

    def open(self, request: Any, *, timeout: int) -> Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, HTTPError):
            raise response
        return Response(response)


def http_error(status: int, retry: str = "0") -> HTTPError:
    headers = Message()
    headers["Retry-After"] = retry
    return HTTPError("https://api.miro.com/v1/oauth-token", status, "secret-body", headers, None)


def test_fixed_native_gets_rate_retry_auth_and_cursor_encoding() -> None:
    config = authority(enabled=True)
    client = MiroReadOnlyClientV1(config, SecretStr("test-secret"), sleep=lambda _: None)
    opener = Opener([http_error(429), http_error(503), CONTEXT, b"{}", b"{}", b"{}"])
    client._http._opener = opener  # type: ignore[assignment]
    cp = MiroCheckpointV1(authority_digest=authority_digest(config), run_id="http", captured_at=NOW)
    assert client.read(cp) == CONTEXT
    client.read(cp.model_copy(update={"kind": "discovery", "page_number": 1}))
    client.read(cp.model_copy(update={"kind": "board", "page_number": 2}))
    client.read(cp.model_copy(update={"kind": "items", "page_number": 3, "cursor": "next+/="}))
    assert all(
        r.method == "GET"
        and r.get_header("Authorization") == "Bearer test-secret"
        and r.get_header("Accept") == "application/json"
        for r in opener.requests
    )
    assert opener.requests[3].full_url == (
        "https://api.miro.com/v2/boards?team_id=10&offset=0&limit=10&sort=alphabetically"
    )
    assert opener.requests[-1].full_url.endswith("/board=/items?limit=10&cursor=next%2B%2F%3D")
    assert "test-secret" not in repr(client) + repr(client._http)


def test_miro_native_refreshes_once_after_authentication_failure() -> None:
    config = authority(enabled=True)
    refreshes: list[str] = []
    client = MiroReadOnlyClientV1(
        config,
        SecretStr("prior-access"),
        sleep=lambda _: None,
        credential_refresh=lambda: (
            refreshes.append("refresh")
            or SourceRuntimeCredentialV1(secret=SecretStr("successor-access"))
        ),
    )
    opener = Opener([http_error(401), CONTEXT])
    client._http._opener = opener  # type: ignore[assignment]
    checkpoint = MiroCheckpointV1(
        authority_digest=authority_digest(config), run_id="refresh", captured_at=NOW
    )

    assert client.read(checkpoint) == CONTEXT
    assert refreshes == ["refresh"]
    assert [request.get_header("Authorization") for request in opener.requests] == [
        "Bearer prior-access",
        "Bearer successor-access",
    ]


@pytest.mark.parametrize(
    "status,error",
    [
        (401, SourceAuthenticationError),
        (403, SourceAccessOrExistenceUnknown),
        (404, SourceAccessOrExistenceUnknown),
        (400, SourceHttpError),
        (410, SourceHttpError),
    ],
)
def test_expired_token_cursor_and_access_fail_without_checkpoint(
    status: int,
    error: type[Exception],
) -> None:
    run = Run(authority(enabled=True))
    client = MiroReadOnlyClientV1(run.config, SecretStr("private-token"), sleep=lambda _: None)
    client._http._opener = Opener([http_error(status)])  # type: ignore[assignment]
    with pytest.raises(error) as caught:
        capture_next(
            run.config,
            run.initial,
            client=client,
            objects=run.objects,
            reader=run.objects,
            broker=run.broker,
            checkpoints=run.checkpoints,
            current_authority=lambda: run.config,
        )
    assert "secret-body" not in str(caught.value) and "private-token" not in str(caught.value)
    assert run.checkpoints.current == run.initial and run.broker.publish_count == 0


def test_oversize_retry_exhaustion_configuration_and_canary_bounds() -> None:
    config = authority(enabled=True)
    client = MiroReadOnlyClientV1(config, SecretStr("test-token"), sleep=lambda _: None)
    cp = MiroCheckpointV1(authority_digest=authority_digest(config), run_id="http", captured_at=NOW)
    client._http._opener = Opener([http_error(429)] * 3)  # type: ignore[assignment]
    with pytest.raises(SourceHttpError, match="retry limit"):
        client.read(cp)
    client._http._opener = Opener([b"a" * (config.http_limits.max_response_bytes + 1)])  # type: ignore[assignment]
    with pytest.raises(SourceMalformedResponse, match="byte bound"):
        client.read(cp)
    with pytest.raises(ValidationError):
        MiroInstallationV1.model_validate({**config.model_dump(), "scopes": ("boards:write",)})
    with pytest.raises(MiroRejected, match="canary requires"):
        Run(authority().model_copy(update={"selected_board_ids": ()})).step()


@pytest.mark.parametrize("status", [400, 410])
def test_invalid_or_expired_items_cursor_does_not_restart_silently(status: int) -> None:
    run = Run(authority(enabled=True))
    for _ in range(3):
        run.step(canary=False)
    before = run.checkpoints.current.model_copy(update={"cursor": "expired"})
    run.checkpoints.current = before
    client = MiroReadOnlyClientV1(run.config, SecretStr("test-token"), sleep=lambda _: None)
    opener = Opener([http_error(status)])
    client._http._opener = opener  # type: ignore[assignment]
    with pytest.raises(SourceHttpError):
        capture_next(
            run.config,
            before,
            client=client,
            objects=run.objects,
            reader=run.objects,
            broker=run.broker,
            checkpoints=run.checkpoints,
            current_authority=lambda: run.config,
        )
    assert run.checkpoints.current == before
    assert len(opener.requests) == 1
    assert opener.requests[0].full_url.endswith("/items?limit=10&cursor=expired")
