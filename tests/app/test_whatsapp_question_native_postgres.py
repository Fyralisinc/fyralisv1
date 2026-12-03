"""Native authored-company WhatsApp Ask qualification with no preparatory model work."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

import pytest

from fyralis.app import compose_runtime
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayReplyV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import NormalizationPublishReceiptV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.product import ProductQuestionCoordinator
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


class _OneTurnStateProvider:
    def __init__(self) -> None:
        self.calls = 0

    def deliberate(self, turn: Any) -> SemanticTurnResponse:
        self.calls += 1
        entries = tuple(entry for state in turn.object_local_states for entry in state.entries)
        assert len(entries) == 1
        entry = entries[0]
        assert entry.dimension == "release readiness"
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=entry.statement,
                            factual=True,
                            state_entry_version_ids=(entry.entry_version_id,),
                            citation_handles=entry.supporting_evidence_handles,
                        ),
                    ),
                    coverage_statement="The current authorized F-77 release record.",
                ),
            )
        )


class _Publisher:
    def __init__(self) -> None:
        self.outputs: list[Any] = []

    def publish_output_confirmed(self, output: Any, *, partition_key: str | None = None) -> Any:
        self.outputs.append((output, partition_key))
        return NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=0,
            offset=len(self.outputs),
            kind=output.kind,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


def _canonical_counts(connection_factory: Any, tenant: str) -> tuple[int, int, int, int]:
    with connection_factory() as connection:
        return tuple(
            int(value)
            for value in connection.execute(
                """
                SELECT
                  (SELECT count(*) FROM evidence.items WHERE tenant_id=%s),
                  (SELECT count(*) FROM objects.objects WHERE tenant_id=%s),
                  (SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
                    WHERE tenant_id=%s),
                  (SELECT count(*) FROM memory.propositions WHERE tenant_id=%s)
                """,
                (tenant, tenant, tenant, tenant),
            ).fetchone()
        )


@pytest.mark.parametrize("prefix", ("", "@ask-fyralis "))
def test_authored_company_whatsapp_question_is_one_run_one_call_and_replay_safe(
    connection_factory: Any,
    tenant: Any,
    prefix: str,
) -> None:
    instant = datetime(2026, 11, 19, 12, tzinfo=UTC)
    clock = FrozenClock(instant)
    viewer = principal(tenant)
    evidence = EvidenceLedger(connection_factory, clock=clock)
    objects = ObjectRegistry(connection_factory, evidence, clock=clock)
    release = register_object(objects, tenant, "F-77", "whatsapp-fixture-f77")
    support = commit_evidence(
        evidence,
        tenant,
        source="whatsapp-fixture-release",
        item="f77-readiness",
        content="F-77 is blocked by missing security sign-off; Kai owns rollback readiness.",
    )
    bind_objects(objects, support, (release,), viewer)
    retrieval = PostgresRetrieval(connection_factory, clock=clock)
    seed_run_id = RunId("whatsapp-fixture-assimilate")
    seed_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=seed_run_id,
            trigger_evidence_id=support.evidence_id,
        ),
    )
    PostgresRunJournal(connection_factory, clock=clock).begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=seed_run_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=seed_context,
        )
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="release readiness",
        entry_id="whatsapp-fixture-f77-readiness",
        entry_version=1,
        entry_version_id="whatsapp-fixture-f77-readiness-v1",
        statement="F-77 is blocked by missing security sign-off; Kai owns rollback readiness.",
        basis_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(release.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    PostgresObjectLocalStateStore(connection_factory, clock=clock).apply_effects(
        tenant,
        seed_run_id,
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=release.object_id,
                expected_object_version=release.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=(support.evidence_id,),
                grounded_object_ids=(release.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=seed_context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="f" * 64,
                    model_evidence_ids=(support.evidence_id,),
                    trigger_evidence_ids=(support.evidence_id,),
                ),
            ),
        ),
    )

    provider = _OneTurnStateProvider()
    assert provider.calls == 0
    runtime = compose_runtime(
        connection_factory,
        provider,
        clock=clock,
        semantic_config=SemanticExecutionConfig(
            provider_id="provider-free-whatsapp-fixture",
            model_version="one-turn-v1",
        ),
    )
    questions = ProductQuestionCoordinator(runtime.answering)
    publisher = _Publisher()
    tenant_id = str(tenant)
    question_store = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=tenant_id,
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    bridge = WhatsAppQuestionBridgeV1(
        question_store,
        questions,
        viewer,
        clock=clock.now,
    )
    core = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connection_factory, tenant_id=tenant_id),
        publisher,  # type: ignore[arg-type]
        tenant_id=tenant_id,
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=clock.now,
        question_bridge=bridge,
    )
    worker = WhatsAppQuestionWorkerV1(
        question_store,
        questions,
        publisher,  # type: ignore[arg-type]
        viewer,
        clock=clock.now,
        owner="provider-free-whatsapp-worker",
    )
    inbound = WhatsAppGatewayInboundV1(
        event_id="9" * 64,
        tenant_id=tenant_id,
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-fixture-1",
        chat_jid="15550000003@s.whatsapp.net",
        sender_jid="15550000003@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="a" * 64,
        sender_identity_digest="b" * 64,
        received_at=instant,
        message_kind="text",
        text=prefix + "What is blocking the F-77 release?",
    )
    wire = inbound.model_dump_json().encode()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.whatsapp",
        partition=0,
        offset=1,
        message=wire,
    )
    canonical_before = _canonical_counts(connection_factory, tenant_id)
    with connection_factory() as connection:
        question_runs_before = connection.execute(
            "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id=%s AND mode='question'",
            (tenant_id,),
        ).fetchone()[0]

    receipt = core.process(delivery)
    assert receipt.outcome == "WORK_STORED_PENDING_EXECUTION"
    assert provider.calls == 0
    assert worker.run_once(limit=1) == 1
    assert provider.calls == 1
    assert worker.run_once(limit=1) == 1
    assert worker.run_once(limit=1) == 0

    assert len(publisher.outputs) == 1
    output = publisher.outputs[0][0]
    assert output.stream_name == WHATSAPP_ACK_TOPIC_V1
    reply = WhatsAppGatewayReplyV1.model_validate_json(output.payload, strict=True)
    assert reply.reply_kind == "answer"
    assert "missing security sign-off" in reply.reply_text
    assert f"[Evidence {support.evidence_id}]" in reply.reply_text
    with connection_factory() as connection:
        ask = connection.execute(
            "SELECT status,answer FROM semantic_runs.product_ask_requests "
            "WHERE tenant_id=%s AND request_id=%s",
            (tenant_id, reply.product_ask_request_id),
        ).fetchone()
        question_runs_after = connection.execute(
            "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id=%s AND mode='question'",
            (tenant_id,),
        ).fetchone()[0]
    assert ask is not None and ask[0] == "completed"
    assert ask[1]["semantic_calls"] == 1 and ask[1]["searches"] == 0
    assert question_runs_after == question_runs_before + 1
    assert _canonical_counts(connection_factory, tenant_id) == canonical_before

    replay = core.process(delivery.model_copy(update={"offset": 99}))
    assert replay.outcome == "WORK_STORED_PENDING_EXECUTION"
    assert worker.run_once(limit=1) == 0
    assert provider.calls == 1 and len(publisher.outputs) == 1
