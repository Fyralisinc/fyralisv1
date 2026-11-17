"""Interrupted selected enrichment recovers through the sole native owner; no provider calls."""

from __future__ import annotations

import base64
import copy
from datetime import timedelta

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2
from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1
from fyralis.connectors.telegram.tdlib import TelegramTDLibRuntimeError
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
        original_delete = deletion(7002)
        edit = _exact({"@type": "updateMessageEdited", "chat_id": -100103, "message_id": 7003})

        class Native:
            def __init__(self):
                self.updates = [original_delete, edit, None]
                self.requests = []
                self.user_attempts = 0

            def request_exact(self, request, *, timeout_seconds):
                assert 0 < timeout_seconds <= 10
                self.requests.append(dict(request))
                if request["@type"] == "getChat":
                    return exact_chat
                if request["@type"] == "getMessage":
                    assert sum(r["@type"] == "getMessage" for r in self.requests) == 1
                    return exact_message
                assert request["@type"] == "getUser"
                self.user_attempts += 1
                if self.user_attempts == 1:
                    raise TelegramTDLibRuntimeError(
                        "synthetic bounded timeout", failure_code=TelegramOwnerFailureCodeV1.TIMEOUT
                    )
                return _exact(_user())

            def poll_update_exact(self, *, timeout_seconds):
                assert timeout_seconds == 0
                return self.updates.pop(0) if self.updates else None

        native = Native()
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

        second = api.fetch_update_batch(cursor=first.next_cursor)
        second_provider = payload(second)
        assert second.complete and second.next_cursor is None
        assert [message["id"] for message in second_provider["messages"]] == [7003]
        original_replies = [
            base64.b64decode(r["raw_base64"]) for r in second_provider["native_responses"]
        ]
        assert exact_message.raw in original_replies and exact_chat.raw in original_replies
        assert native.user_attempts == 2
        assert sum(r["@type"] == "getMessage" for r in native.requests) == 1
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
