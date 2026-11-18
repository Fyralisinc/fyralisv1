"""Interrupted selected enrichment recovers through the sole native owner; no provider calls."""

from __future__ import annotations

import base64
import copy
import json
from collections import deque
from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2
from fyralis.connectors.telegram.tdlib import TDLibJsonClientV1, TelegramTDLibRuntimeError
from tests.app.test_telegram_native_prethink_postgres import _exercise_telegram_native_boundary
from tests.connectors.test_telegram_tdlib_adapter import _exact, _user
from tests.connectors.test_telegram_update_batch_bounds import acquisition, deletion, payload


@pytest.mark.postgres
def test_selected_enrichment_timeout_preserves_delete_prefix_and_original_reply_to_native_ready(
    tmp_path, monkeypatch
):
    def exercise(
        *,
        capture,
        provider,
        ready,
        clock,
        configuration,
        authority,
        evidence,
        reader,
        publication,
        principal,
        load_chat,
        control_wires,
    ):
        provider["messages"].append(dict(copy.deepcopy(provider["messages"][0]), id=7003))
        clock._instant += timedelta(seconds=10)
        capture()
        ready(2)

        def heads():
            with authority() as c:
                return {
                    int(dict(attrs)["telegram_message_id"]): (identity, route)
                    for identity, attrs, route in c.execute(
                        "SELECT e.evidence_id,e.attributes,g.route_event_id FROM evidence.items e "
                        "JOIN evidence.source_items h ON h.tenant_id=e.tenant_id "
                        "AND h.source_instance_id=e.source_instance_id "
                        "AND h.source_item_key=e.source_item_key "
                        "AND h.current_head_evidence_id=e.evidence_id "
                        "JOIN ingestion.grounding_readiness_work g "
                        "ON g.tenant_id=e.tenant_id AND g.evidence_id=e.evidence_id "
                        "WHERE e.tenant_id=%s AND e.source_instance_id=%s",
                        (configuration.tenant_id, configuration.source_instance_id),
                    ).fetchall()
                }

        original_heads = heads()
        assert set(original_heads) == {7002, 7003}
        exact_message = _exact(
            {
                "@type": "message",
                "chat_id": -100103,
                "id": 7003,
                "date": 1793265600,
                "edit_date": int(clock.now().timestamp()),
                "sender_id": {"@type": "messageSenderUser", "user_id": 501},
                "content": {
                    "@type": "messageText",
                    "text": {
                        "text": "Exact selected correction after transient enrichment",
                        "entities": [],
                    },
                },
            }
        )
        exact_chat = _exact(
            {
                "@type": "chat",
                "id": -100103,
                "title": "Selected synthetic channel",
                "type": {"@type": "chatTypeSupergroup", "supergroup_id": 103},
            }
        )
        original_delete = _exact(dict(deletion(7002).value, **{"@client_id": 17}))
        edit = _exact(
            {
                "@type": "updateMessageEdited",
                "@client_id": 17,
                "chat_id": -100103,
                "message_id": 7003,
            }
        )

        class Binding:
            def __init__(self):
                self.frames = deque([original_delete.raw, edit.raw])
                self.requests = []
                self.replies = {}
                self.receives = 0
                self.timeouts = 0

            def create_client_id(self):
                return 17

            def send(self, client_id, raw):
                assert client_id == 17
                request = json.loads(raw)
                self.requests.append(request)
                kind = request["@type"]
                assert kind in {"getChat", "getMessage", "getUser"}
                value = {
                    "getChat": exact_chat.value,
                    "getMessage": exact_message.value,
                    "getUser": _user(),
                }[kind]
                # Deliberate native whitespace/field order survives all custody/replay.
                reply = json.dumps(
                    dict(value, **{"@client_id": client_id, "@extra": request["@extra"]}),
                    ensure_ascii=False,
                    indent=1,
                ).encode()
                self.replies[kind] = reply
                if kind != "getUser":
                    self.frames.appendleft(reply)
                else:
                    self.frames.appendleft(None)

            def receive(self, timeout_seconds):
                assert 0 <= timeout_seconds <= 10
                self.receives += 1
                frame = self.frames.popleft() if self.frames else None
                if frame is None and timeout_seconds > 0:
                    self.timeouts += 1
                return frame

        binding = Binding()
        native = TDLibJsonClientV1(binding, max_response_bytes=8_388_608, max_buffered_updates=20)
        api = acquisition(native, configuration)
        first = api.fetch_update_batch()
        first_provider = payload(first)
        assert first.next_cursor and not first.complete
        assert first_provider["messages"] == []
        assert [event["resource_id"] for event in first_provider["events"]] == [7002]
        assert (
            base64.b64decode(first_provider["native_responses"][0]["raw_base64"])
            == original_delete.raw
        )
        handler = TelegramManagedLifecycleControlHandlerV2(
            authority, load_chat, journal_connect=evidence
        )
        clock._instant += timedelta(seconds=10)
        capture(page_override=first, control_handler=handler)
        assert reader.get(configuration.tenant_id, original_heads[7002][0], principal) is None
        assert reader.get(configuration.tenant_id, original_heads[7003][0], principal) is not None

        assert binding.timeouts == 1
        assert [r["@type"] for r in binding.requests] == ["getChat", "getMessage", "getUser"]
        before_mismatch = (len(binding.requests), binding.receives)
        with pytest.raises(TelegramTDLibRuntimeError, match="outstanding request"):
            native.request_exact({"@type": "getChat", "chat_id": -100103}, timeout_seconds=1)
        assert (len(binding.requests), binding.receives) == before_mismatch
        # Poll can retain this exact old-token response; it must never become an update.
        binding.frames.append(binding.replies["getUser"])
        assert native.poll_update_exact(timeout_seconds=0) is None
        second = api.fetch_update_batch(cursor=first.next_cursor)
        second_provider = payload(second)
        assert second.complete and second.next_cursor is None
        assert [message["id"] for message in second_provider["messages"]] == [7003]
        original_replies = [
            base64.b64decode(r["raw_base64"]) for r in second_provider["native_responses"]
        ]
        assert original_replies == [
            edit.raw,
            binding.replies["getChat"],
            binding.replies["getMessage"],
            binding.replies["getUser"],
        ]
        assert [r["@type"] for r in binding.requests] == ["getChat", "getMessage", "getUser"]
        clock._instant += timedelta(seconds=10)
        capture(page_override=second, control_handler=handler)
        ready(1)
        updated = heads()
        assert updated[7003][0] != original_heads[7003][0]
        current = reader.get(configuration.tenant_id, updated[7003][0], principal)
        assert current is not None and "Exact selected correction" in current.candidate.content
        assert reader.get(configuration.tenant_id, updated[7002][0], principal) is None
        assert AuthorizationCoordinator(authority, clock=clock).route_is_currently_authorized(
            tenant_id=configuration.tenant_id, route_event_id=updated[7003][1], principal=principal
        )
        assert not AuthorizationCoordinator(authority, clock=clock).route_is_currently_authorized(
            tenant_id=configuration.tenant_id, route_event_id=updated[7002][1], principal=principal
        )

    _exercise_telegram_native_boundary(tmp_path, monkeypatch, update_recovery_hook=exercise)
