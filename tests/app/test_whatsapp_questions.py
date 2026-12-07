from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayReplyV1,
    parse_whatsapp_ask_command_v1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.product import ProductQuestionCoordinator
from fyralis.semantic_loop import SemanticExecutionConfig

NOW = datetime(2026, 11, 19, tzinfo=UTC)
PRINCIPAL = PrincipalContext(
    tenant_id=TenantId("tenant-a"),
    principal_id=PrincipalId("whatsapp-reader"),
    policy_version=1,
)


def message(
    *, event: str = "a", text: str = "@ask-fyralis What blocks F-77?"
) -> WhatsAppGatewayInboundV1:
    return WhatsAppGatewayInboundV1(
        event_id=event * 64,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id=f"provider-{event}",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="d" * 64,
        sender_identity_digest="e" * 64,
        received_at=NOW,
        message_kind="text",
        text=text,
    )


@pytest.mark.parametrize(
    ("text", "disposition", "question"),
    (
        ("@ask-fyralis What blocks F-77?", "question", "What blocks F-77?"),
        ("  @ASK-FYRALIS\nWhat changed?  ", "question", "What changed?"),
        ("@ask-fyralis", "usage", None),
        ("@ask-fyralis   \n", "usage", None),
        ("hello", "non_command", None),
        ("Can someone ask @ask-fyralis later?", "non_command", None),
        ("@ask-fyralis-later question", "non_command", None),
        ("@ask-fyralis " + "x" * 4_001, "oversized", None),
    ),
)
def test_exact_leading_command_parser(text: str, disposition: str, question: str | None) -> None:
    parsed = parse_whatsapp_ask_command_v1(text)
    assert parsed.disposition == disposition
    assert parsed.question == question


class MetadataStore:
    def __init__(self) -> None:
        self.prepared: list[Any] = []

    def prepare(self, inbound: Any, delivery: Any) -> tuple[None, bool]:
        self.prepared.append((inbound, delivery))
        return None, False


class NoPublish:
    def __init__(self) -> None:
        self.outputs: list[Any] = []

    def publish_output_confirmed(self, output: Any, *, partition_key: str | None = None) -> Any:
        self.outputs.append((output, partition_key))
        raise AssertionError("raw intake must not publish before asynchronous answer work")


class Bridge:
    def __init__(self) -> None:
        self.accepted: list[Any] = []

    def accepts(self, inbound: WhatsAppGatewayInboundV1) -> Any:
        assert inbound.text is not None
        return parse_whatsapp_ask_command_v1(inbound.text)

    def accept(self, inbound: Any, delivery: Any, command: Any) -> None:
        self.accepted.append((inbound, delivery, command))


def test_raw_core_commits_durable_question_work_without_metadata_ack() -> None:
    inbound = message()
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=1,
        offset=2,
        message=inbound.model_dump_json().encode(),
    )
    bridge, publisher = Bridge(), NoPublish()
    core = WhatsAppGatewayCoreV1(
        cast(Any, MetadataStore()),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        question_bridge=bridge,
    )

    receipt = core.process(delivery)

    assert receipt.outcome == "WORK_STORED_PENDING_EXECUTION"
    assert len(bridge.accepted) == 1
    assert publisher.outputs == []


class BridgeStore:
    def __init__(self, disposition: str = "question") -> None:
        self.disposition = disposition
        self.submitted: list[str] = []
        self.staged: list[WhatsAppGatewayReplyV1] = []

    def receive(self, inbound: Any, delivery: Any, command: Any, principal: Any) -> dict[str, Any]:
        return {
            "status": "received",
            "product_ask_request_id": f"whatsapp-ask:{inbound.event_id}",
            "body_digest": "f" * 64,
        }

    def mark_submitted(self, inbound: Any, request_id: str) -> None:
        self.submitted.append(request_id)

    def stage_reply(
        self,
        inbound: Any,
        reply: WhatsAppGatewayReplyV1,
        *,
        terminal_failed: bool = False,
    ) -> None:
        assert terminal_failed is False
        self.staged.append(reply)


class Questions:
    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.submissions: list[Any] = []

    def request(self, principal: Any, **values: Any) -> Any:
        self.requests.append((principal, values))
        return values

    def submit(self, request: Any, *, body_digest: str) -> dict[str, Any]:
        self.submissions.append((request, body_digest))
        return {"status": "pending"}


@pytest.mark.parametrize("self_chat", (False, True))
def test_bridge_submits_exact_suffix_once_and_usage_spends_no_ask(self_chat: bool) -> None:
    questions, store = Questions(), BridgeStore()
    bridge = WhatsAppQuestionBridgeV1(
        cast(Any, store), cast(Any, questions), PRINCIPAL, clock=lambda: NOW
    )
    inbound = message(text="  @ASK-FYRALIS\nWhat blocks F-77? ")
    if self_chat:
        inbound = inbound.model_copy(
            update={
                "admission_mode": "self-chat",
                "from_me": True,
                "sender_identity_digest": inbound.paired_account_digest,
            }
        )
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=0,
        message=inbound.model_dump_json().encode(),
    )
    command = bridge.accepts(inbound)

    bridge.accept(inbound, delivery, command)

    assert questions.requests[0][1]["question"] == "What blocks F-77?"
    assert questions.submissions[0][1] == "f" * 64
    assert store.submitted == [f"whatsapp-ask:{inbound.event_id}"]

    usage_questions, usage_store = Questions(), BridgeStore("usage")
    usage_bridge = WhatsAppQuestionBridgeV1(
        cast(Any, usage_store), cast(Any, usage_questions), PRINCIPAL, clock=lambda: NOW
    )
    bare = message(event="b", text="@ask-fyralis")
    usage_bridge.accept(bare, delivery, usage_bridge.accepts(bare))
    assert usage_questions.requests == usage_questions.submissions == []
    assert "self-contained" in usage_store.staged[0].reply_text


def test_shared_coordinator_keeps_the_product_ask_question_contract() -> None:
    answering = SimpleNamespace(
        product_requests=object(),
        product_config=SemanticExecutionConfig(
            provider_id="configured-provider",
            model_version="configured-model",
        ),
    )
    request = ProductQuestionCoordinator(cast(Any, answering)).request(
        PRINCIPAL,
        request_id="whatsapp-ask:" + "a" * 64,
        question="What blocks F-77?",
        context_evidence_ids=(EvidenceId("media-evidence-1"),),
    )

    assert request.question == "What blocks F-77?"
    assert request.config.provider_id == "configured-provider"
    assert request.config.model_version == "configured-model"
    assert request.config.prompt_version == "product-ask-v37-answer-basis"
    assert request.config.bootstrap_max_characters == 36_000
    assert request.config.search_max_results == 24
    assert request.config.search_max_characters == 16_000
    assert request.config.max_search_rounds == 1
    assert request.config.max_questions_per_search == 1
    assert request.config.max_protocol_corrections == 1
    assert request.config.max_semantic_repairs == 1
    assert request.context_evidence_ids == (EvidenceId("media-evidence-1"),)


class ReceivedRecoveryStore:
    def __init__(self, inbound: WhatsAppGatewayInboundV1) -> None:
        self.rows = [
            {
                "status": "received",
                "command_disposition": "question",
                "question": "What blocks F-77?",
                "product_ask_request_id": f"whatsapp-ask:{inbound.event_id}",
                "body_digest": "f" * 64,
                "inbound_payload": inbound.model_dump(mode="json"),
            }
        ]
        self.submitted: list[str] = []

    def claim(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        return [self.rows.pop(0)] if self.rows else []

    def release(self, row: dict[str, Any], *, owner: str) -> None:
        return None

    def mark_submitted(self, inbound: Any, request_id: str) -> None:
        self.submitted.append(request_id)


def test_worker_recovers_a_crash_between_link_and_product_ask_submission() -> None:
    inbound = message()
    store, questions, publisher = ReceivedRecoveryStore(inbound), Questions(), WorkerPublisher()
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, store),
        cast(Any, questions),
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )

    assert worker.run_once(limit=1) == 1
    assert questions.requests[0][1] == {
        "request_id": f"whatsapp-ask:{inbound.event_id}",
        "question": "What blocks F-77?",
    }
    assert questions.submissions[0][1] == "f" * 64
    assert store.submitted == [f"whatsapp-ask:{inbound.event_id}"]
    assert publisher.outputs == []


class WorkerStore:
    def __init__(self, inbound: WhatsAppGatewayInboundV1) -> None:
        self.inbound = inbound
        self.rows: list[dict[str, Any]] = [
            {
                "status": "ask_submitted",
                "product_ask_request_id": f"whatsapp-ask:{inbound.event_id}",
                "inbound_payload": inbound.model_dump(mode="json"),
            }
        ]
        self.staged: list[WhatsAppGatewayReplyV1] = []
        self.published: list[WhatsAppGatewayReplyV1] = []
        self.terminal_flags: list[bool] = []

    def claim(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        return [self.rows.pop(0)] if self.rows else []

    def release(self, row: dict[str, Any], *, owner: str) -> None:
        return None

    def stage_reply(
        self,
        inbound: Any,
        reply: WhatsAppGatewayReplyV1,
        *,
        terminal_failed: bool = False,
    ) -> None:
        self.terminal_flags.append(terminal_failed)
        self.staged.append(reply)
        self.rows.append(
            {
                "status": "terminal_failed" if terminal_failed else "reply_prepared",
                "product_ask_request_id": reply.product_ask_request_id,
                "inbound_payload": inbound.model_dump(mode="json"),
                "reply_payload": reply.model_dump(mode="json"),
            }
        )

    def record_published(self, reply: WhatsAppGatewayReplyV1, receipt: Any) -> None:
        self.published.append(reply)


class WorkerQuestions:
    def run(self, principal: Any, request_id: str) -> None:
        return None

    def read(self, principal: Any, request_id: str) -> dict[str, Any]:
        return {"status": "completed"}

    def answer(self, principal: Any, row: Any) -> Any:
        return SimpleNamespace(
            rendered_text="Grounded answer.\r\n\r\nSources:\r\n- [1] Release status",
            answer_origin="synthesis",
        )


class WorkerPublisher:
    def __init__(self) -> None:
        self.outputs: list[Any] = []

    def publish_output_confirmed(self, output: Any, *, partition_key: str) -> Any:
        self.outputs.append((output, partition_key))
        return NormalizationPublishReceiptV1(
            stream_name=WHATSAPP_ACK_TOPIC_V1,
            partition=3,
            offset=4,
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


def test_worker_reauthorizes_then_publishes_exact_one_message_reply() -> None:
    inbound = message()
    store, publisher = WorkerStore(inbound), WorkerPublisher()
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, store),
        cast(Any, WorkerQuestions()),
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )

    assert worker.run_once(limit=1) == 1
    assert worker.run_once(limit=1) == 1
    assert worker.run_once(limit=1) == 0

    reply = store.published[0]
    assert reply.reply_kind == "answer"
    assert "\r" not in reply.reply_text
    assert reply.reply_text == "Grounded answer.\n\nSources:\n- [1] Release status"
    assert len(publisher.outputs) == 1
    assert store.terminal_flags == [False]


class OversizedWorkerQuestions(WorkerQuestions):
    def answer(self, principal: Any, row: Any) -> Any:
        return SimpleNamespace(rendered_text="x" * 8_193, answer_origin="synthesis")


def test_worker_does_not_truncate_an_oversized_authorized_answer() -> None:
    inbound = message()
    store, publisher = WorkerStore(inbound), WorkerPublisher()
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, store),
        cast(Any, OversizedWorkerQuestions()),
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )

    assert worker.run_once(limit=1) == 1
    assert store.terminal_flags == [True]
    assert store.staged[0].reply_kind == "unavailable"
    assert "narrower question" in store.staged[0].reply_text
    assert "x" * 100 not in store.staged[0].reply_text
    assert worker.run_once(limit=1) == 1
    assert len(publisher.outputs) == 1


class TerminalQuestions(WorkerQuestions):
    def __init__(self, *, status: str, access_revoked: bool = False) -> None:
        self.status = status
        self.access_revoked = access_revoked
        self.run_calls = 0
        self.answer_calls = 0
        # Represents the already-recorded attempt that produced the terminal Product Ask row.
        self.model_calls = 1

    def run(self, principal: Any, request_id: str) -> None:
        self.run_calls += 1

    def read(self, principal: Any, request_id: str) -> dict[str, Any]:
        return {"status": self.status}

    def answer(self, principal: Any, row: Any) -> Any:
        self.answer_calls += 1
        if self.access_revoked:
            raise PermissionError("secret source text must never leave Product Ask")
        return super().answer(principal, row)


def test_terminal_product_ask_failure_publishes_one_generic_reply_without_second_call() -> None:
    inbound = message()
    store, publisher = WorkerStore(inbound), WorkerPublisher()
    questions = TerminalQuestions(status="failed")
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, store),
        cast(Any, questions),
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )

    assert worker.run_once(limit=1) == 1
    assert worker.run_once(limit=1) == 1
    assert worker.run_once(limit=1) == 0

    assert questions.run_calls == 1
    assert questions.model_calls == 1
    assert questions.answer_calls == 0
    assert len(store.published) == len(publisher.outputs) == 1
    assert store.published[0].reply_kind == "unavailable"
    assert store.published[0].reply_text == (
        "Fyralis couldn't answer that question safely. Please try a new, self-contained question."
    )


def test_access_revocation_before_outbox_publishes_generic_reply_without_leak() -> None:
    inbound = message()
    store, publisher = WorkerStore(inbound), WorkerPublisher()
    questions = TerminalQuestions(status="completed", access_revoked=True)
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, store),
        cast(Any, questions),
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )

    worker.run_once(limit=1)
    worker.run_once(limit=1)
    worker.run_once(limit=1)

    assert questions.run_calls == questions.answer_calls == 1
    assert questions.model_calls == 1
    assert len(store.published) == 1
    reply = store.published[0]
    assert reply.reply_kind == "unavailable"
    assert "secret source" not in reply.reply_text
    assert reply.reply_text == (
        "Fyralis couldn't answer that question safely. Please try a new, self-contained question."
    )


class ScenarioQuestionStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.published: list[WhatsAppGatewayReplyV1] = []

    def receive(self, inbound: Any, delivery: Any, command: Any, principal: Any) -> dict[str, Any]:
        request_id = f"whatsapp-ask:{inbound.event_id}"
        row = self.rows.setdefault(
            inbound.event_id,
            {
                "status": "received",
                "product_ask_request_id": request_id,
                "body_digest": hashlib.sha256(
                    f"{inbound.text}\0{command.question}\0{principal.principal_id}".encode()
                ).hexdigest(),
                "command_disposition": command.disposition,
                "question": command.question,
                "inbound_payload": inbound.model_dump(mode="json"),
                "leased": False,
            },
        )
        return row

    def mark_submitted(self, inbound: Any, request_id: str) -> None:
        row = self.rows[inbound.event_id]
        assert row["product_ask_request_id"] == request_id
        row["status"] = "ask_submitted"

    def claim(self, *, owner: str, limit: int) -> list[dict[str, Any]]:
        available = [
            row
            for row in self.rows.values()
            if row["status"] in {"ask_submitted", "reply_prepared"} and not row["leased"]
        ][:limit]
        for row in available:
            row["leased"] = True
        return available

    def release(self, row: dict[str, Any], *, owner: str) -> None:
        row["leased"] = False

    def stage_reply(
        self,
        inbound: Any,
        reply: WhatsAppGatewayReplyV1,
        *,
        terminal_failed: bool = False,
    ) -> None:
        row = self.rows[inbound.event_id]
        row.update(
            status="terminal_failed" if terminal_failed else "reply_prepared",
            reply_payload=reply.model_dump(mode="json"),
        )

    def record_published(self, reply: WhatsAppGatewayReplyV1, receipt: Any) -> None:
        self.rows[reply.event_id]["status"] = "reply_published"
        self.published.append(reply)


class NativeAskRows:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.model_calls = 0

    def submit(self, request: Any, body_digest: str, selected: Any) -> dict[str, Any]:
        request_id = str(request.question_run_id)
        return self.rows.setdefault(
            request_id,
            {
                "request_id": request_id,
                "status": "pending",
                "body_digest": body_digest,
                "question": request.question,
                "answer": None,
            },
        )

    def run(
        self,
        service: Any,
        principal: Any,
        request_id: str,
        *,
        lookup_only: bool = False,
        finalize: Any = None,
    ) -> Any:
        row = self.rows[request_id]
        if row["status"] != "pending":
            return None
        self.model_calls += 1
        row["status"] = "completed"
        row["answer"] = (
            SimpleNamespace(
                rendered_text="Which release and time range should I use?",
                answer_origin="clarification",
            )
            if "which release" in row["question"].casefold()
            else SimpleNamespace(
                rendered_text=(
                    "F-77 is blocked by the supplier test report. [1]\n\n"
                    "Sources:\n- [1] F-77 release readiness\n\n"
                    "Coverage: Based on authorized company sources."
                ),
                answer_origin="synthesis",
            )
        )
        return row["answer"]

    def read(self, principal: Any, request_id: str) -> dict[str, Any]:
        return self.rows[request_id]

    def answer(self, service: Any, principal: Any, row: dict[str, Any]) -> Any:
        return row["answer"]


def test_clarification_then_explicit_corrected_event_completes_with_cited_answer() -> None:
    transport = ScenarioQuestionStore()
    product_rows = NativeAskRows()
    answering = SimpleNamespace(
        product_requests=product_rows,
        product_config=SemanticExecutionConfig(
            provider_id="provider-free-test",
            model_version="scripted-v1",
            product_question=True,
        ),
        freeze_product_request=lambda request: None,
    )
    questions = ProductQuestionCoordinator(cast(Any, answering))
    bridge = WhatsAppQuestionBridgeV1(cast(Any, transport), questions, PRINCIPAL, clock=lambda: NOW)
    publisher = WorkerPublisher()
    worker = WhatsAppQuestionWorkerV1(
        cast(Any, transport),
        questions,
        cast(Any, publisher),
        PRINCIPAL,
        clock=lambda: NOW,
        owner="worker",
    )
    ambiguous = message(event="a", text="@ask-fyralis Which release is blocked?")
    corrected = message(event="b", text="@ask-fyralis What is blocking the F-77 release this week?")

    for offset, inbound in enumerate((ambiguous, corrected), start=1):
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=offset,
            message=inbound.model_dump_json().encode(),
        )
        bridge.accept(inbound, delivery, bridge.accepts(inbound))

    while worker.run_once(limit=1):
        pass

    assert product_rows.model_calls == 2
    assert set(product_rows.rows) == {
        f"whatsapp-ask:{ambiguous.event_id}",
        f"whatsapp-ask:{corrected.event_id}",
    }
    assert [reply.reply_kind for reply in transport.published] == [
        "clarification",
        "answer",
    ]
    assert transport.published[0].reply_text == "Which release and time range should I use?"
    corrected_reply = transport.published[1]
    assert corrected_reply.product_ask_request_id == f"whatsapp-ask:{corrected.event_id}"
    assert "[1]" in corrected_reply.reply_text
    assert "Sources:" in corrected_reply.reply_text
    assert "Coverage:" in corrected_reply.reply_text


def test_python_final_reply_contract_matches_cross_language_fixture() -> None:
    payload = json.loads(
        (Path(__file__).parents[1] / "fixtures" / "whatsapp_gateway_reply_v1.json").read_text()
    )
    reply = WhatsAppGatewayReplyV1.model_validate_json(json.dumps(payload), strict=True)
    assert reply.product_ask_request_id == f"whatsapp-ask:{reply.event_id}"
    with pytest.raises(ValueError, match="reply_id"):
        WhatsAppGatewayReplyV1.model_validate_json(
            json.dumps({**payload, "reply_id": "c" * 64}), strict=True
        )
    with pytest.raises(ValueError, match="product_ask_request_id"):
        WhatsAppGatewayReplyV1.model_validate_json(
            json.dumps({**payload, "product_ask_request_id": f"whatsapp-ask:{'c' * 64}"}),
            strict=True,
        )


@pytest.mark.parametrize("mode", ("bot", "self-chat", "company"))
@pytest.mark.parametrize(
    "text, disposition, question",
    (
        ("Where should my focus be?", "question", "Where should my focus be?"),
        ("  hello  ", "question", "hello"),
        ("x" * 4001, "oversized", None),
        ("   ", "usage", None),
    ),
)
def test_plain_text_bridge_routes_only_authorized_modes(mode, text, disposition, question):
    bridge = WhatsAppQuestionBridgeV1(
        cast(Any, BridgeStore()), cast(Any, Questions()), PRINCIPAL, clock=lambda: NOW
    )
    inbound = message(text=text).model_copy(update={"admission_mode": mode})
    result = bridge.accepts(inbound)
    assert result.disposition == ("non_command" if mode == "company" else disposition)
    assert result.question == (None if mode == "company" else question)


@pytest.mark.parametrize(
    "field,value",
    [
        ("tenant_id", "other-company"),
        ("installation_id", "other-installation"),
        ("installation_generation", 2),
        ("chat_jid", "15550000001@s.whatsapp.net"),
        ("paired_account_digest", "c" * 64),
    ],
)
def test_workspace_thread_never_crosses_transport_authority(field, value):
    from fyralis.app.whatsapp_questions import whatsapp_workspace_thread_v1

    first = message()
    assert whatsapp_workspace_thread_v1(first, PRINCIPAL) != whatsapp_workspace_thread_v1(
        first.model_copy(update={field: value}), PRINCIPAL
    )


def test_workspace_thread_never_crosses_principal_authority():
    from fyralis.app.whatsapp_questions import whatsapp_workspace_thread_v1

    assert whatsapp_workspace_thread_v1(message(), PRINCIPAL) != whatsapp_workspace_thread_v1(
        message(), PRINCIPAL.model_copy(update={"principal_id": PrincipalId("other-reader")})
    )


@pytest.mark.parametrize("status", ["completed", "waiting"])
def test_initial_native_work_reply_delivers_results_and_verification_before_version_baseline(
    status,
):
    from datetime import timedelta

    from fyralis.app.whatsapp_questions import OVERSIZED_ANSWER_REPLY, _workspace_reply_text
    from fyralis.execution import WorkFrame, WorkWait
    from fyralis.execution.outcomes import OutcomeAssessment
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolResult
    from tests.execution.test_runner import frame

    issued = frame()
    native_result = ToolResult(
        command_id="native-read-result",
        tool=issued.request.tools[0],
        status="completed",
        observed_at=NOW,
        access=AccessLabel(tenant_id="alpen"),
        data_json='{"text":"The exact original is ready for review."}',
    )
    work = WorkFrame.model_validate(
        {
            **issued.model_dump(),
            "status": status,
            "version": 3,
            "results": (native_result,),
            "verified_checks": {"finding": "native-read-result"},
            "messages": ("The independent check passed.",),
            "outcome": OutcomeAssessment(
                condition="ready",
                observations=(),
                repair_findings=(),
                reasons=("Original and readback agree.",),
            ),
            "wait": WorkWait(
                key="review",
                reason="human_decision",
                question="Approve this exact finding?",
                expires_at=NOW + timedelta(hours=1),
            )
            if status == "waiting"
            else None,
        }
    )
    payload = {
        "answer": "Your Work assignment is saved.",
        "message_receipt": {"work": work.model_dump(mode="json")},
    }
    text = _workspace_reply_text(payload)
    for expected in (
        "Revision: 3",
        "Status: " + status,
        "The exact original is ready for review.",
        "Read the finding",
        "Finding: native-read-result",
        "The independent check passed.",
        "Original and readback agree.",
    ):
        assert expected in text
    if status == "waiting":
        assert "Approve this exact finding?" in text
    # A native result that cannot fit still uses the existing bounded guidance.
    oversized = work.model_dump(mode="json")
    oversized["results"][0]["data_json"] = "x" * 9000
    assert _workspace_reply_text({"work": oversized}) == OVERSIZED_ANSWER_REPLY
