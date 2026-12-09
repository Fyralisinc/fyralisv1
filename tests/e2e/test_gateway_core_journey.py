"""SAP native Evidence -> both channel plugins -> reviewed native artifact Work.

Provider/model and transport boundaries are fabricated; PostgreSQL acquisition,
canonical/grounding/Ask/Work/action owners and the actual local artifact tools execute.
"""

import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fyralis_whatsapp.adapter import WhatsAppApplicationBinding

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.sap_b1_runtime import build_sap_b1_evidence_worker_v1, build_sap_b1_raw_worker_v1
from fyralis.app.tool_bindings import evidence_tool
from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker
from fyralis.connectors.operations.workspace import workspace_bindings
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryNormalizationBroker,
    PostgresAcquisitionState,
    RawDeliveryV1,
)
from fyralis.connectors.sap_b1 import acquisition
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.evidence import EvidenceLedger
from fyralis.execution import (
    CompletionCheck,
    DecisionRequirement,
    PostgresWorkStore,
    WorkDecision,
    WorkInput,
    WorkNotFound,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.execution.preparation_contracts import BoundStep, ExactWriteReadback, ReadbackField
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, SystemClock, TenantId
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.ingestion.gateway_application import bind_sap_b1_source_executors
from fyralis.ingestion.sap_b1 import sap_compartments
from fyralis.product.ask import ProductAskApplication, ProductAskRequest
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import (
    PostgresActionExecutor,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    canonical_json,
)
from tests.app.test_whatsapp_conversation_reset import harness
from tests.connectors.test_sap_b1_acquisition_postgres import Native
from tests.deployment.test_sap_b1_demo import demo
from tests.product.test_product_human_feedback import browser
from tests.product.test_unified_ask import ask
from tests.product.test_unified_ask import request as http_request
from tests.support.sap_b1_native import QueueConsumer, config, installation
from tests.support.sap_b1_simulator import fixture_records
from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs

pytestmark = pytest.mark.postgres
RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")


class LiteralAuthor:
    """Copies only the actual authorized original delivered by native Ask context."""

    def __init__(self):
        self.turns = []

    def deliberate(self, turn):
        self.turns.append(turn)
        try:
            return self.answer(turn)
        except Exception as error:
            print(
                "GATEWAY_AUTHOR_FAILURE",
                repr(error),
                turn.context.visible_evidence,
                turn.search_results,
            )
            raise

    def answer(self, turn):
        delivered = (
            *turn.context.visible_evidence,
            *(item for page in turn.search_results for item in page.results.visible_evidence),
        )
        originals = list(
            {item.handle.token: item for item in delivered if '"ItemCode"' in item.content}.values()
        )
        if not originals and not turn.search_results:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=(turn.question_user_message,)),)
            )
        assert originals, "The legal native search must expose a matching SAP original"
        original = max(originals, key=lambda item: item.recorded_at)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    message_interpretation=MessageInterpretation(),
                    segments=(
                        AnswerSegment(
                            text=original.content, factual=True, citation_handles=(original.handle,)
                        ),
                    ),
                    coverage_statement="One authorized literal original; no broader completeness claim.",
                ),
            )
        )


class ArtifactModel:
    """Uses native tool output, not a canned answer, to prepare the existing writer."""

    def __init__(self, source, writer, reader, evidence_id):
        self.source, self.writer, self.reader, self.evidence_id = (
            source,
            writer,
            reader,
            evidence_id,
        )
        self.contexts = []

    def next(self, context):
        self.contexts.append(context)
        frame = context.frame
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Read the selected original, review the exact artifact, then verify it.",
                    steps=(
                        WorkPlanStep(key="prepare", action="Read the selected SAP original"),
                        WorkPlanStep(
                            key="deliver",
                            action="Write the reviewed artifact",
                            depends_on=("prepare",),
                        ),
                        WorkPlanStep(
                            key="verify", action="Read back the artifact", depends_on=("deliver",)
                        ),
                    ),
                    completion_keys=("artifact",),
                ),
            )
        completed = {
            result.tool: result for result in frame.results if result.status == "completed"
        }
        if self.source not in completed:
            return WorkDecision(
                kind="invoke",
                step_key="prepare",
                invocation=ToolInvocation(
                    command_id="journey-source-read",
                    tool=self.source,
                    arguments_json=canonical_json({"resource_id": self.evidence_id}),
                ),
            )
        if self.writer not in completed:
            evidence = json.loads(completed[self.source].data_json)["evidence"]
            assert evidence["evidence_id"] == self.evidence_id
            return WorkDecision(
                kind="invoke",
                step_key="deliver",
                invocation=ToolInvocation(
                    command_id="journey-artifact-write",
                    tool=self.writer,
                    arguments_json=canonical_json(
                        {
                            "resource_id": "journey-files",
                            "path": "selected-sap.json",
                            "text": evidence["candidate"]["content"],
                            "expected_sha256": None,
                        }
                    ),
                ),
            )
        if self.reader not in completed:
            return WorkDecision(
                kind="invoke",
                step_key="verify",
                invocation=ToolInvocation(
                    command_id="journey-artifact-read",
                    tool=self.reader,
                    arguments_json=canonical_json(
                        {"resource_id": "journey-files", "path": "selected-sap.json"}
                    ),
                ),
            )
        return WorkDecision(kind="complete", evidence_commands=("journey-artifact-read",))


def test_sap_changed_literal_both_channels_reviewed_native_work_and_cold_recovery(
    connection_factory, tmp_path, monkeypatch
):
    connect = connection_factory
    clock = SystemClock()
    instant = clock.now()
    current = installation(tenant="gateway-native-journey", installation_id="gateway-sap-native")
    state = PostgresAcquisitionState(connect)
    state.register_installation(current, now=clock.now())
    resources = tuple(
        AcquisitionResourceV1(
            tenant_id=current.tenant_id,
            source_instance_id=current.source_instance_id,
            connector_installation_id=current.connector_installation_id,
            installation_generation=1,
            resource_id=name + ":live",
            lane=AcquisitionLaneV1.LIVE,
        )
        for name in RESOURCES
    )
    for resource in resources:
        state.register_resource(resource, now=clock.now())
    native = Native(connect, config(), current, resources[0], state)
    records = {name: fixture_records("FIXTURE_ALPHA", name)[0] for name in RESOURCES}
    records["Items"] = {
        "ItemCode": records["Items"]["ItemCode"],
        "ItemName": "Gateway initial literal",
    }
    contacts, credentials, captures = [], [], []

    def resolve(reference):
        credentials.append(reference)
        return acquisition.SapB1CredentialsV1("FIXTURE_ALPHA", "fixture-reader", "fabricated")

    def provider(selected, cursor, resolve_credential, ssl_context, bounds, *, check_authority):
        assert cursor == ""
        resolve_credential(selected.credential_ref)
        for phase in ("login", "read", "logout"):
            check_authority()
            contacts.append((selected.resource, phase))
        raw = json.dumps({"value": [records[selected.resource]]}, ensure_ascii=False).encode()
        return decode_page(
            selected,
            raw,
            bounds,
            physical_contacts=3,
            login_contacts=1,
            read_contacts=1,
            logout_contacts=1,
        )

    monkeypatch.setattr(acquisition, "read_page", provider)
    configs = tuple(config(name) for name in RESOURCES)
    executors = bind_sap_b1_source_executors(
        tuple(
            replace(native.executor(), config=selected, resolve_credential=resolve, clock=clock.now)
            for selected in configs
        )
    )
    bindings = {(str(current.tenant_id), str(current.source_instance_id)): configs}
    raw_offset = normalized_offset = 0

    def deliver_and_ground():
        nonlocal raw_offset, normalized_offset
        normalized = InMemoryNormalizationBroker()
        wires = native.broker.messages[raw_offset:]
        raw_consumer = QueueConsumer(
            [
                RawDeliveryV1(
                    stream_name="fyralis.v1.raw.sap_b1",
                    partition=0,
                    offset=raw_offset + i,
                    message=wire,
                )
                for i, wire in enumerate(wires)
            ]
        )
        worker = build_sap_b1_raw_worker_v1(
            bindings=bindings,
            consumer=raw_consumer,
            objects=native.objects,
            broker=normalized,
            broker_for_delivery=lambda _: normalized,
        )
        assert len(worker.run_bounded(max_messages=len(wires))) == len(wires)
        raw_offset += len(wires)
        consumer = QueueConsumer(
            [
                RawDeliveryV1(
                    stream_name=message.stream_name,
                    partition=0,
                    offset=normalized_offset + i,
                    message=message.payload,
                )
                for i, message in enumerate(normalized.messages)
            ]
        )
        canonical = build_sap_b1_evidence_worker_v1(
            connect=connect,
            authority_connect=connect,
            installations=(current,),
            consumer=consumer,
            cluster_id="gateway-native-journey",
            clock=clock.now,
            bindings=bindings,
        )
        results = canonical.run_bounded(max_messages=len(normalized.messages))
        assert all(result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" for result in results), (
            results
        )
        assert len(results) == len(wires)
        normalized_offset += len(normalized.messages)
        demo.ground_pending(connect, current, clock=clock)

    for executor, resource in zip(executors, resources, strict=True):
        captures.append(executor.process_one(resource_id=resource.resource_id))
    deliver_and_ground()
    records["Items"]["ItemName"] = "Gateway approved literal सामग्री 2.000001"
    captures.append(executors[0].process_one(resource_id="Items:live", start_new_cycle=True))
    deliver_and_ground()
    assert len({capture.attempt.capture_id for capture in captures}) == 5
    assert native.objects.write_count == native.broker.publish_count == 5
    assert len(credentials) == 5 and len(contacts) == 15

    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("gateway-ceo"),
        policy_version=1,
        compartments=sap_compartments(str(current.source_instance_id)),
    )
    ledger = EvidenceLedger(connect, clock=clock)
    originals = demo.read_existing_app(connect, current, clock=clock)["originals"]
    selected = next(
        item for item in originals if "Gateway approved literal" in item["candidate"]["content"]
    )
    evidence_id = selected["evidence_id"]
    original = ledger.get(principal.tenant_id, evidence_id, principal)
    assert original is not None
    assert original.candidate.source_instance_id == current.source_instance_id
    workspace = tmp_path / "native-artifacts"
    workspace.mkdir()
    connection_id = "gateway-native-tools"
    source = evidence_tool(ledger, connection_id=connection_id, issued_ids=frozenset({evidence_id}))
    reader, writer, *_ = workspace_bindings(
        connection_id,
        {
            "journey-files": (
                workspace,
                AccessLabel(
                    tenant_id=principal.tenant_id, required_compartments=principal.compartments
                ),
            )
        },
    )
    writes = []
    native_write = writer.invoke

    def count_write(context, arguments):
        writes.append(context.command_id)
        return native_write(context, arguments)

    writer = replace(writer, invoke=count_write)
    tools = (source, reader, writer)
    native_connection = ToolConnection(
        connection_id=connection_id,
        tenant_id=principal.tenant_id,
        provider="native",
        actor_id=str(principal.principal_id),
        generation=1,
    )
    grants = {
        tool.ref: ToolGrant(
            grant_id="journey-" + tool.ref.tool_id,
            issuer_id="offline-operator",
            tenant_id=principal.tenant_id,
            principal_id=principal.principal_id,
            tool=tool.ref,
            connection_id=connection_id,
            connection_generation=1,
            effect=tool.effect,
            resource_ids=frozenset({str(evidence_id), "journey-files"}),
            valid_until=instant + timedelta(hours=1),
        )
        for tool in tools
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: native_connection,
        grants=lambda actor, ref: grants.get(ref) if actor == principal else None,
        effects=PostgresActionExecutor(connect),
        clock=clock,
    )
    for tool in tools:
        dispatcher.register(tool)
    model = ArtifactModel(source.ref, writer.ref, reader.ref, evidence_id)
    work_input = WorkInput(
        key="selected-sap-original",
        kind="evidence",
        reference=str(evidence_id),
        version=original.stable_payload_digest,
        content_json=original.candidate.content,
        access=original.candidate.access,
    )

    def input_allowed(actor, item):
        fresh = ledger.get(actor.tenant_id, item.reference, actor)
        return (
            fresh is not None and item == work_input and fresh.stable_payload_digest == item.version
        )

    request = WorkRequest(
        command_id="gateway-reviewed-sap-artifact",
        outcome="Save the reviewed selected SAP original.",
        tools=tuple(tool.ref for tool in tools),
        resource_ids=frozenset({str(evidence_id), "journey-files"}),
        checks=(
            CompletionCheck(
                key="artifact",
                description="The exact reviewed source and native write survive independent readback.",
                tool=reader.ref,
                resource_ids=frozenset({"journey-files"}),
                pointer="/text",
                equals_json=json.dumps(original.candidate.content),
                exact_write=ExactWriteReadback(
                    write_tool=writer.ref,
                    fields=(
                        ReadbackField(
                            source="arguments", source_pointer="/text", readback_pointer="/text"
                        ),
                        ReadbackField(
                            source="arguments", source_pointer="/path", readback_pointer="/path"
                        ),
                        ReadbackField(
                            source="result", source_pointer="/sha256", readback_pointer="/sha256"
                        ),
                    ),
                ),
            ),
        ),
        step_bindings=tuple(
            BoundStep(
                key=step,
                local_step_key=step,
                capability_id="native-artifact",
                capability_version=1,
                tools=(ref,),
            )
            for step, ref in (
                ("prepare", source.ref),
                ("deliver", writer.ref),
                ("verify", reader.ref),
            )
        ),
        decision_requirements=(
            DecisionRequirement(
                key="selected-source-artifact",
                question="Write this exact reviewed SAP original to the local artifact?",
                basis_steps=("prepare",),
                guarded_steps=("deliver",),
                expires_at=instant + timedelta(minutes=30),
            ),
        ),
        max_model_calls=8,
        max_tool_calls=4,
        deadline=instant + timedelta(hours=1),
    )

    def reopen_work():
        return WorkService(
            PostgresWorkStore(connect),
            WorkRunner(dispatcher, model, clock=clock),
            authorize=lambda actor, value: actor == principal and value == request,
            inputs=lambda actor, value: (work_input,),
            authorize_input=input_allowed,
            input_is_current=lambda actor, item: (
                input_allowed(actor, item)
                and ledger.head(
                    actor.tenant_id,
                    original.candidate.source_instance_id,
                    original.candidate.source_item_key,
                ).evidence_id
                == evidence_id
            ),
        )

    work = reopen_work()
    author = LiteralAuthor()
    runtime = compose_runtime(connect, author, clock=clock, work=work)
    web, _, headers = browser(runtime, GoalHostPolicy(principal=principal))
    application = web._app._ask

    def whatsapp(app=application):
        return WhatsAppApplicationBinding(
            app,
            principal,
            InstallationIdentity(str(principal.tenant_id), "reset-whatsapp", 1),
            workspace_actions=web._app.workspace_actions,
            sender_reference="e" * 64,
        )

    body = ProductAskRequest(
        request_id="journey-web-literal",
        question="Read " + original.candidate.source_locator,
        message_text="Read " + original.candidate.source_locator,
        thread_id="journey-web-thread",
    )
    try:
        web_answer = asyncio.run(ask(web, headers, body.model_dump(mode="json")))
    except AssertionError:
        with connect() as diagnostic:
            outcomes = diagnostic.execute(
                "SELECT terminal_outcome FROM semantic_runs.runs"
            ).fetchall()
        print("GATEWAY_ASK_FAILURE", len(author.turns), outcomes)
        raise
    wa = whatsapp()
    env = harness(
        SimpleNamespace(app=SimpleNamespace(_app=SimpleNamespace(_ask=wa)), viewer=principal),
        connect,
    )
    native_worker = env.worker

    def worker():
        current_worker = native_worker()
        cold = ProductAskApplication(
            runtime.answering, conversation=application._conversation, work=work
        )
        binding = whatsapp(cold)
        binding.bind_delivery(current_worker.store, env.publisher)
        current_worker.application = binding
        current_worker.workspace_actions = binding.workspace_actions
        current_worker.delivery = binding
        return current_worker

    def drain(*, edge_state="sent"):
        for _ in range(12):
            processed = worker().run_once(limit=10)
            confirm_recorded_outputs(connect, env.publisher, state=edge_state)
            if not processed:
                return
        raise AssertionError("Native WhatsApp journey must settle inside its bound")

    question = "Read " + original.candidate.source_locator
    origin = env.admit("journey-source-question", question)
    assert worker().run_once(limit=1) == 1
    staged = env.row(origin)
    assert staged["status"] == "reply_prepared", staged
    retained = staged["reply_payload"]
    publish = env.publisher.publish_output_confirmed
    lost = []

    def ack_lost(output, **kwargs):
        if json.loads(output.payload).get("schema_version") == "whatsapp-gateway-reply-v1":
            lost.append(output.payload)
            publish(output, **kwargs)
            raise RuntimeError("injected broker ACK loss")
        return publish(output, **kwargs)

    env.publisher.publish_output_confirmed = ack_lost
    with pytest.raises(RuntimeError, match="broker ACK loss"):
        worker().run_once(limit=1)
    assert env.row(origin)["status"] == "reply_prepared"
    env.publisher.publish_output_confirmed = publish
    drain()
    assert env.row(origin)["reply_payload"] == retained
    assert lost and any(output.payload == lost[0] for output, _ in env.publisher.outputs)
    env.admit("journey-source-question", question, at=origin.received_at)
    drain()
    assert env.row(origin)["reply_payload"] == retained
    request_id = "product-ask:" + env.row(origin)["product_ask_request_id"]
    wa_answer = wa.read(principal, request_id)
    assert wa_answer.status == 200, wa_answer
    for answer in (web_answer, wa_answer.payload):
        assert "Gateway approved literal सामग्री 2.000001" in answer["answer"]
        assert {
            citation["evidence_id"]
            for segment in answer["segments"]
            for citation in segment["citations"]
        } == {str(evidence_id)}
    assert (
        len(author.turns) == 2
    )  # Both legal source reads expose native originals before authoring.
    assert len(contacts) == 15 and len(credentials) == 5
    saved = application.questions.read(principal, "product-ask:journey-web-literal")
    assert saved["question_request"].get("context_evidence_ids", []) == []
    saved = application.questions.read(principal, request_id)
    assert saved["question_request"].get("context_evidence_ids", []) == []

    def text_command(key, operation, arguments, *, edge_state="sent"):
        message = env.admit(key, "/workspace " + operation + " " + json.dumps(arguments))
        drain(edge_state=edge_state)
        return message, env.row(message)

    submitted_message, prepared = text_command(
        "journey-submit", "work.submit", request.model_dump(mode="json")
    )
    assert prepared["workspace_outcome"]["work_id"] == request.command_id, prepared
    assert work.read(principal, request.command_id).inputs == (work_input,)
    for _ in range(3):
        waiting = work.tick(principal, request.command_id)
    assert waiting.status == "waiting" and waiting.wait.decision is not None, waiting
    assert writes == [] and not (workspace / "selected-sap.json").exists()
    _review_message, review_row = text_command(
        "journey-review", "work.read", {"work_id": request.command_id}, edge_state="pending"
    )
    assert waiting.wait.decision.basis_digest in review_row["reply_payload"]["reply_text"], (
        review_row["reply_payload"]
    )
    assert "Gateway approved literal" in review_row["reply_payload"]["reply_text"]
    early = env.admit("pending-review-yes", "Confirm")
    drain()
    assert "no delivered pending review" in env.row(early)["reply_payload"]["reply_text"]
    assert writes == []
    # The edge fixture never upgrades pending custody implicitly. Correct that exact
    # prepared physical receipt through the native table as the retained P4 witness does.
    with connect() as db:
        db.execute(
            "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET state='sent',provider_message_id='provider-free-reviewed',sent_at=clock_timestamp() WHERE tenant_id=%s AND acknowledgement_id=%s AND state='pending'",
            (str(principal.tenant_id), review_row["reply_payload"]["reply_id"]),
        )
    work = reopen_work()
    web._app.workspace_actions.work = work
    args = {
        "work_id": request.command_id,
        "expected_version": waiting.version,
        "kind": "reply",
        "wait_key": waiting.wait.key,
        "decision": {"choice": "approve", "basis_digest": waiting.wait.decision.basis_digest},
    }
    other = principal.model_copy(update={"principal_id": PrincipalId("other-person")})
    other_company = principal.model_copy(update={"tenant_id": TenantId("another-company")})
    with pytest.raises(PermissionError):
        wa.workspace_actions.execute(other, "work.control", args, request_id="other-confirm")
    with pytest.raises(PermissionError):
        wa.workspace_actions.execute(
            other_company, "work.control", args, request_id="foreign-confirm"
        )
    assert ledger.get(other_company.tenant_id, evidence_id, other_company) is None
    _stale_message, stale_row = text_command(
        "stale-confirm",
        "work.control",
        {**args, "decision": {"choice": "approve", "basis_digest": "0" * 64}},
    )
    assert stale_row["reply_payload"]["reply_kind"] == "unavailable"
    assert stale_row["reply_payload"]["reply_text"] and writes == []
    state.set_paused(
        current, paused=True, operator_id="offline", reason="withdraw source", now=clock.now()
    )
    assert ledger.get(principal.tenant_id, evidence_id, principal) is None
    assert wa.read(principal, request_id).status in {403, 422}
    _withdrawn_message, withdrawn_row = text_command("withdrawn-confirm", "work.control", args)
    assert withdrawn_row["reply_payload"]["reply_kind"] == "unavailable"
    assert writes == []
    state.set_paused(
        current,
        paused=False,
        operator_id="offline",
        reason="explicit corrected authority",
        now=clock.now(),
    )
    assert wa.read(principal, request_id) == wa_answer
    _fresh_message, fresh_review = text_command(
        "corrected-review", "work.read", {"work_id": request.command_id}
    )
    assert waiting.wait.decision.basis_digest in fresh_review["reply_payload"]["reply_text"]
    confirm_message, approved_row = text_command("exact-confirm", "work.control", args)
    assert approved_row["workspace_outcome"]["action_receipt"]["operation"] == "work.control", (
        approved_row
    )
    env.admit("exact-confirm", confirm_message.text, at=confirm_message.received_at)
    drain()
    assert env.row(confirm_message)["workspace_outcome"] == approved_row["workspace_outcome"]
    for _ in range(3):
        settled = work.tick(principal, request.command_id)
    assert settled.status == "completed", settled
    assert settled.tool_calls == 3 and settled.model_calls == 5
    assert writes == [waiting.wait.decision.action.command_id]
    assert (workspace / "selected-sap.json").read_text() == original.candidate.content
    assert settled.inputs == (work_input,)
    assert work.tick(principal, request.command_id) == settled
    assert len(author.turns) == 2 and len(contacts) == 15
    outcome_worker = WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker())
    assert outcome_worker is not None
    assert outcome_worker.run_once(limit=20) >= 1
    confirm_recorded_outputs(connect, env.publisher)
    outcomes = [
        json.loads(output.payload)
        for output, _ in env.publisher.outputs
        if json.loads(output.payload).get("schema_version") == "whatsapp-gateway-work-outcome-v1"
    ]
    selected_outcome = next(
        item for item in outcomes if item["event_id"] == submitted_message.event_id
    )
    assert selected_outcome["chat_jid"] == submitted_message.chat_jid
    assert (
        selected_outcome["work_id"] == request.command_id
        and selected_outcome["work_status"] == "completed"
    )
    assert outcome_worker.run_once(limit=20) == 0
    # The originating channel and the ordinary authenticated web route share the same Work.
    outcome = wa.workspace_actions.execute(
        principal, "work.read", {"work_id": request.command_id}, request_id="settled-outcome"
    )
    status, web_work = asyncio.run(http_request(web, headers, "/work/" + request.command_id))
    assert status == 200 and outcome["result"] == web_work
    with pytest.raises((PermissionError, WorkNotFound, KeyError)):
        work.read(other, request.command_id)
    with pytest.raises((PermissionError, WorkNotFound, KeyError)):
        work.read(other_company, request.command_id)
    status, _ = asyncio.run(http_request(web, (), "/work/" + request.command_id))
    assert status in {401, 403}
    with connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
        ).fetchone() == (5,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (5,)
        assert connection.execute(
            "SELECT count(*) FROM tool_execution.actions WHERE status='confirmed'"
        ).fetchone() == (1,)
        # Native acknowledgment is a second submitted version of the SAME effect,
        # followed by confirmation; it is not another provider dispatch.
        assert connection.execute(
            "SELECT command_id,array_agg(status ORDER BY version) FROM tool_execution.action_events GROUP BY command_id"
        ).fetchall() == [
            (
                waiting.wait.decision.action.command_id,
                ["prepared", "submitted", "submitted", "confirmed"],
            )
        ]
    print(
        "GATEWAY_JOURNEY "
        + json.dumps(
            {
                "capture_ids": [item.attempt.capture_id for item in captures],
                "selected_evidence_id": str(evidence_id),
                "source_instance_id": str(current.source_instance_id),
                "provider_contacts": len(contacts),
                "credential_resolutions": len(credentials),
                "ask_model_calls": len(author.turns),
                "work_model_calls": settled.model_calls,
                "work_tool_calls": settled.tool_calls,
                "native_write_effects": len(writes),
                "work_id": settled.request.command_id,
                "work_version": settled.version,
                "reviewed_command_id": waiting.wait.decision.action.command_id,
                "effect_command_ids": writes,
                "outcome_reply_id": selected_outcome["reply_id"],
                "outcome_origin_event_id": selected_outcome["event_id"],
                "outcome_origin_chat": selected_outcome["chat_jid"],
                "artifact_sha256": hashlib.sha256(
                    (workspace / "selected-sap.json").read_bytes()
                ).hexdigest(),
            },
            sort_keys=True,
        )
    )
