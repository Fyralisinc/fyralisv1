"""Synthetic company, real native owners; scripted authors and fabricated SAP/edge IO.

Reuses the retained gateway journey's tools, HTTP and edge custody harnesses. No
preseeded Evidence, model-generated arithmetic, SAP SDK or physical send is claimed.
"""

import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app import whatsapp_questions as wa_questions
from fyralis.connectors.sap_b1.types import sap_b1_canonical_json
from fyralis.foundation import ObjectId
from fyralis.objects import IdentityOutput, IdentityProposal, IdentitySupport, Mention, ObjectKind
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from tests.e2e import test_gateway_core_journey as j

pytestmark = pytest.mark.postgres
FIXTURE = Path(__file__).parents[1] / "connectors/fixtures/sap_b1/synthetic_distributor.json"


def test_synthetic_company_controls():
    """Independent source controls, without deriving expected totals from the author."""
    records = json.loads(FIXTURE.read_text(), parse_float=Decimal)
    for resource, key in (
        ("Items", "ItemCode"),
        ("BusinessPartners", "CardCode"),
        ("Orders", "DocEntry"),
        ("Invoices", "DocEntry"),
    ):
        keys = [row[key] for row in records[resource]]
        assert keys == sorted(set(keys))
    orders = {row["DocEntry"]: row for row in records["Orders"]}
    customers = {row["CardCode"] for row in records["BusinessPartners"]}
    for order in orders.values():
        assert order["DocTotal"] == sum(
            line["LineTotal"] for line in order["DocumentLines"]
        ) + order.get("VatSum", Decimal(0))
    for invoice in records["Invoices"]:
        assert invoice["CardCode"] in customers
        assert (
            invoice["DocTotal"]
            == sum(line["LineTotal"] for line in invoice["DocumentLines"]) + invoice["VatSum"]
        )
        assert Decimal(0) <= invoice["PaidToDate"] <= invoice["DocTotal"]
        for line in invoice["DocumentLines"]:
            if "BaseEntry" in line:
                order = orders[line["BaseEntry"]]
                assert order["CardCode"] == invoice["CardCode"]
                assert order["DocumentLines"][line["BaseLine"]]["ItemCode"] == line["ItemCode"]
                assert line["Quantity"] <= order["DocumentLines"][line["BaseLine"]]["Quantity"]
    assert sum(
        row["DocTotal"] - row["PaidToDate"]
        for row in records["Invoices"]
        if row["DocCurrency"] == "NPR"
    ) == Decimal("10300.25")


class CompanyIdentity:
    """Explicit source-local item/customer identity proposals; native service owns admission."""

    model_version = "synthetic-company-identity-v1"

    def __init__(self):
        self.calls = 0

    def identify(self, context):
        self.calls += 1
        text = context.trigger.text
        row = json.loads(text)
        key = "CardCode" if "CardCode" in row else "ItemCode"
        name = row[key]
        prior = next((c for c in context.candidates if c.name == name), None)
        start = text.index('"' + name + '"') + 1
        return IdentityOutput(
            proposals=(
                IdentityProposal(
                    mention=Mention(text=name, start=start, end=start + len(name)),
                    action="match" if prior else "create",
                    targets=(str(prior.object_id),) if prior else (),
                    local_id=None if prior else "company-entity",
                    name=None if prior else name,
                    kind=None
                    if prior
                    else (ObjectKind.ORGANIZATION if key == "CardCode" else ObjectKind.OTHER),
                    support=(IdentitySupport(evidence_id=context.trigger.evidence_id, quote=text),),
                    reason="Explicit item/customer identifier within this one approved synthetic company.",
                ),
            )
        )


class CompanyAuthor:
    """Derives every factual segment from originals actually delivered by native Ask."""

    def __init__(self):
        self.turns = []
        self.assimilation_turns = []

    def deliberate(self, turn):
        if turn.mode.value != "question":
            try:
                return self.assimilate(turn)
            except Exception as error:
                print("COMPANY_STATE_AUTHOR_ERROR", repr(error))
                raise
        self.turns.append(turn)
        delivered = (
            *turn.context.visible_evidence,
            *(item for page in turn.search_results for item in page.results.visible_evidence),
        )
        rows = {}
        for item in delivered:
            try:
                record = json.loads(item.content, parse_float=Decimal)
            except (ValueError, TypeError):
                continue
            if not isinstance(record, dict):
                continue
            key = ("DocEntry", "DocNum") if "DocNum" in record else ("ItemCode", "CardCode")
            identity = next((str(record[k]) for k in key if k in record), None)
            if identity is not None:
                previous = rows.get(identity)
                if previous is None or item.recorded_at > previous[0].recorded_at:
                    rows[identity] = (item, record)
        if not rows and not turn.search_results:
            return j.SemanticTurnResponse(
                calls=(j.SearchCall(questions=(turn.question_user_message,)),)
            )
        assert rows, "Ordinary authorized retrieval must deliver source originals"
        invoices = [(item, row) for item, row in rows.values() if "PaidToDate" in row]
        if invoices:
            totals = {}
            for _, row in invoices:
                if row["Cancelled"] == "tNO" and row["DocumentStatus"] == "bost_Open":
                    currency = row["DocCurrency"]
                    totals[currency] = totals.get(currency, Decimal(0)) + (
                        row["DocTotal"] - row["PaidToDate"]
                    )
            text = "Open receivables in selected invoices: " + "; ".join(
                f"{currency} {amount:.2f}" for currency, amount in sorted(totals.items())
            )
            text += ". PaidToDate is an SAP recorded amount; bank settlement is not verified."
            supports = [item for item, _ in invoices]
        else:
            supports = [item for item, _ in rows.values()]
            text = " | ".join(
                str(row.get("ItemName", row.get("CardName", row.get("DocumentStatus"))))
                for _, row in rows.values()
            )
        return j.SemanticTurnResponse(
            calls=(
                j.AnswerCall(
                    message_interpretation=j.MessageInterpretation(),
                    segments=(
                        j.AnswerSegment(
                            text=text,
                            factual=True,
                            citation_handles=tuple(i.handle for i in supports),
                        ),
                    ),
                    coverage_statement=(
                        "Selected authorized records only; no ledger completeness, bank payment, "
                        "inventory availability or live SAP assertion."
                    ),
                ),
            )
        )

    def assimilate(self, turn):
        """A deterministic authored State proposal, admitted by the native semantic loop."""
        self.assimilation_turns.append(turn)
        grouped = {}
        for evidence in turn.context.visible_evidence:
            if evidence.handle not in turn.context.trigger.evidence_handles:
                continue
            row = json.loads(evidence.content, parse_float=Decimal)
            owner = next(
                (
                    o
                    for o in turn.context.resolved_objects
                    if o.handle in evidence.bound_object_handles
                    and o.handle in turn.object_state_target_handles
                    and o.canonical_name == row.get("CardCode", row.get("ItemCode"))
                ),
                None,
            )
            assert owner is not None, "The ingested trigger must retain its native grounded owner"
            if "PaidToDate" in row:
                dimension = (
                    f"What is the SAP recorded outstanding amount for invoice {row['DocNum']}?"
                )
                statement = (
                    f"Invoice {row['DocNum']} records {row['DocCurrency']} "
                    f"{row['DocTotal'] - row['PaidToDate']:.2f} outstanding; bank settlement "
                    "is not independently verified."
                )
            else:
                key = next(k for k in ("DocNum", "ItemCode", "CardCode") if k in row)
                dimension = f"What does SAP record for {key} {row[key]}?"
                statement = str(row.get("ItemName", row.get("CardName", row.get("DocumentStatus"))))
            grouped.setdefault(owner.handle, []).append((dimension, statement, evidence.handle))
        calls = []
        states = {s.object_handle: s for s in turn.object_local_states}
        for owner, updates in grouped.items():
            state = states.get(owner)
            entries = () if state is None else state.entries
            dimensions = {d for d, _, _ in updates}
            keep = tuple(
                StateEntryKeep(entry=e.entry, reason="Unchanged source record.")
                for e in entries
                if e.dimension not in dimensions and e.presentation == "detailed"
            )
            adds, revisions = [], []
            for dimension, statement, evidence in updates:
                previous = next((e for e in entries if e.dimension == dimension), None)
                common = {
                    "statement": statement,
                    "epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                    "basis_evidence_handles": (evidence,),
                }
                if previous is None:
                    adds.append(StateEntryAdd(dimension=dimension, **common))
                else:
                    revisions.append(
                        StateEntryRevision(
                            entry=previous.entry,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            **common,
                        )
                    )
            calls.append(
                UpdateObjectStateCall(
                    object=owner, add=tuple(adds), revise=tuple(revisions), keep=keep
                )
            )
        # Native review can include affected existing owners in addition to the
        # trigger's explicit customer/item. Account for their exact issued entries.
        for owner, state in states.items():
            if owner in grouped:
                continue
            keep = tuple(
                StateEntryKeep(
                    entry=e.entry, reason="This source revision does not change this answer."
                )
                for e in state.entries
                if e.entry in turn.required_state_review_entry_handles
            )
            if keep:
                calls.append(UpdateObjectStateCall(object=owner, keep=keep))
        return j.SemanticTurnResponse(
            calls=tuple(calls) or (NoChangeCall(reason="No source target."),)
        )


class CompanySource:
    def __init__(self, connect, monkeypatch):
        self.connect, self.clock = connect, j.SystemClock()
        self.current = j.installation(tenant="synthetic-distributor", installation_id="company-sap")
        self.state = j.PostgresAcquisitionState(connect)
        self.state.register_installation(self.current, now=self.clock.now())
        self.resources = tuple(
            j.AcquisitionResourceV1(
                tenant_id=self.current.tenant_id,
                source_instance_id=self.current.source_instance_id,
                connector_installation_id=self.current.connector_installation_id,
                installation_generation=1,
                resource_id=name + ":live",
                lane=j.AcquisitionLaneV1.LIVE,
            )
            for name in j.RESOURCES
        )
        for resource in self.resources:
            self.state.register_resource(resource, now=self.clock.now())
        self.native = j.Native(connect, j.config(), self.current, self.resources[0], self.state)
        self.records = json.loads(FIXTURE.read_text(), parse_float=Decimal)
        self.captures, self.contacts, self.credentials = [], [], []
        self.raw_offset = self.normalized_offset = 0

        def resolve(reference):
            self.credentials.append(reference)
            return j.acquisition.SapB1CredentialsV1("FIXTURE_ALPHA", "reader", "fabricated")

        def provider(selected, cursor, credential, ssl_context, bounds, *, check_authority):
            assert cursor == ""
            credential(selected.credential_ref)
            for phase in ("login", "read", "logout"):
                check_authority()
                self.contacts.append((selected.resource, phase))
            return j.decode_page(
                selected,
                sap_b1_canonical_json({"value": self.records[selected.resource]}).encode(),
                bounds,
                physical_contacts=3,
                login_contacts=1,
                read_contacts=1,
                logout_contacts=1,
            )

        monkeypatch.setattr(j.acquisition, "read_page", provider)
        configs = tuple(j.config(name) for name in j.RESOURCES)
        self.bindings = {
            (str(self.current.tenant_id), str(self.current.source_instance_id)): configs
        }
        self.executors = j.bind_sap_b1_source_executors(
            tuple(
                replace(
                    self.native.executor(),
                    config=c,
                    resolve_credential=resolve,
                    clock=self.clock.now,
                )
                for c in configs
            )
        )
        self.principal = j.PrincipalContext(
            tenant_id=self.current.tenant_id,
            principal_id=j.PrincipalId("synthetic-ceo"),
            policy_version=1,
            compartments=j.sap_compartments(str(self.current.source_instance_id)),
        )
        self.ledger = j.EvidenceLedger(connect, clock=self.clock)

    def capture(self, resource=None):
        for executor, selected in zip(self.executors, self.resources, strict=True):
            if resource is None or selected.resource_id == resource + ":live":
                self.captures.append(
                    executor.process_one(
                        resource_id=selected.resource_id, start_new_cycle=resource is not None
                    )
                )
        normalized = j.InMemoryNormalizationBroker()
        wires = self.native.broker.messages[self.raw_offset :]
        consumer = j.QueueConsumer(
            [
                j.RawDeliveryV1(
                    stream_name="fyralis.v1.raw.sap_b1",
                    partition=0,
                    offset=self.raw_offset + i,
                    message=wire,
                )
                for i, wire in enumerate(wires)
            ]
        )
        raw = j.build_sap_b1_raw_worker_v1(
            bindings=self.bindings,
            consumer=consumer,
            objects=self.native.objects,
            broker=normalized,
            broker_for_delivery=lambda _: normalized,
        )
        assert len(raw.run_bounded(max_messages=len(wires))) == len(wires)
        self.raw_offset += len(wires)
        consumer = j.QueueConsumer(
            [
                j.RawDeliveryV1(
                    stream_name=m.stream_name,
                    partition=0,
                    offset=self.normalized_offset + i,
                    message=m.payload,
                )
                for i, m in enumerate(normalized.messages)
            ]
        )
        canonical = j.build_sap_b1_evidence_worker_v1(
            connect=self.connect,
            authority_connect=self.connect,
            installations=(self.current,),
            consumer=consumer,
            cluster_id="synthetic-company",
            clock=self.clock.now,
            bindings=self.bindings,
        )
        results = canonical.run_bounded(max_messages=len(normalized.messages))
        assert len(results) == len(normalized.messages)
        assert all(r.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" for r in results), results
        self.normalized_offset += len(normalized.messages)
        j.demo.ground_pending(self.connect, self.current, clock=self.clock)

    def originals(self, resource):
        originals = j.demo.read_existing_app(self.connect, self.current, clock=self.clock)[
            "originals"
        ]
        candidates = [
            self.ledger.get(self.principal.tenant_id, x["evidence_id"], self.principal)
            for x in originals
            if "/" + resource + "/" in x["candidate"]["source_locator"]
        ]
        return [
            x
            for x in candidates
            if x is not None
            and self.ledger.head(
                self.principal.tenant_id,
                x.candidate.source_instance_id,
                x.candidate.source_item_key,
            ).evidence_id
            == x.evidence_id
        ]


def configure_work(company, workspace):
    """Use the existing native read/write/readback plan and exact decision binding."""
    original = next(
        x
        for x in company.originals("Invoices")
        if json.loads(x.candidate.content)["DocEntry"] == 101
    )
    principal, ledger, clock = company.principal, company.ledger, company.clock
    source = j.evidence_tool(
        ledger, connection_id="company-tools", issued_ids=frozenset({original.evidence_id})
    )
    reader, writer, *_ = j.workspace_bindings(
        "company-tools",
        {
            "journey-files": (
                workspace,
                j.AccessLabel(
                    tenant_id=principal.tenant_id, required_compartments=principal.compartments
                ),
            )
        },
    )
    writes, invoke = [], writer.invoke

    def counted(context, arguments):
        writes.append(context.command_id)
        return invoke(context, arguments)

    writer = replace(writer, invoke=counted)
    tools = source, reader, writer
    connection = j.ToolConnection(
        connection_id="company-tools",
        tenant_id=principal.tenant_id,
        provider="native",
        actor_id=str(principal.principal_id),
        generation=1,
    )
    grants = {
        t.ref: j.ToolGrant(
            grant_id="company-" + t.ref.tool_id,
            issuer_id="offline-operator",
            tenant_id=principal.tenant_id,
            principal_id=principal.principal_id,
            tool=t.ref,
            connection_id=connection.connection_id,
            connection_generation=1,
            effect=t.effect,
            resource_ids=frozenset({str(original.evidence_id), "journey-files"}),
            valid_until=clock.now() + timedelta(hours=1),
        )
        for t in tools
    }
    dispatcher = j.ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda actor, ref: grants.get(ref) if actor == principal else None,
        effects=j.PostgresActionExecutor(company.connect),
        clock=clock,
    )
    for tool in tools:
        dispatcher.register(tool)
    model = j.ArtifactModel(source.ref, writer.ref, reader.ref, original.evidence_id)
    work_input = j.WorkInput(
        key="selected-invoice",
        kind="evidence",
        reference=str(original.evidence_id),
        version=original.stable_payload_digest,
        content_json=original.candidate.content,
        access=original.candidate.access,
    )
    request = j.WorkRequest(
        command_id="reviewed-company-invoice",
        outcome="Save the reviewed invoice, then verify it.",
        tools=tuple(t.ref for t in tools),
        resource_ids=frozenset({str(original.evidence_id), "journey-files"}),
        checks=(
            j.CompletionCheck(
                key="artifact",
                description="Exact reviewed invoice readback",
                tool=reader.ref,
                resource_ids=frozenset({"journey-files"}),
                pointer="/text",
                equals_json=json.dumps(original.candidate.content),
                exact_write=j.ExactWriteReadback(
                    write_tool=writer.ref,
                    fields=tuple(
                        j.ReadbackField(
                            source=kind,
                            source_pointer="/" + key,
                            readback_pointer="/" + key,
                        )
                        for kind, key in (
                            ("arguments", "text"),
                            ("arguments", "path"),
                            ("result", "sha256"),
                        )
                    ),
                ),
            ),
        ),
        step_bindings=tuple(
            j.BoundStep(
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
            j.DecisionRequirement(
                key="review-invoice",
                question="Save this exact SAP invoice to the local artifact?",
                basis_steps=("prepare",),
                guarded_steps=("deliver",),
                expires_at=clock.now() + timedelta(minutes=30),
            ),
        ),
        max_model_calls=8,
        max_tool_calls=4,
        deadline=clock.now() + timedelta(hours=1),
    )

    def input_allowed(actor, item):
        fresh = ledger.get(actor.tenant_id, item.reference, actor)
        return (
            fresh is not None and item == work_input and fresh.stable_payload_digest == item.version
        )

    def reopen():
        return j.WorkService(
            j.PostgresWorkStore(company.connect),
            j.WorkRunner(dispatcher, model, clock=clock),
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
                == original.evidence_id
            ),
        )

    return SimpleNamespace(
        reopen=reopen,
        request=request,
        original=original,
        writes=writes,
        model=model,
        input=work_input,
    )


@pytest.mark.parametrize("origin", ("web", "whatsapp"))
def test_company_ingestion_answers_and_reviewed_execution(
    connection_factory, tmp_path, monkeypatch, origin
):
    company = CompanySource(connection_factory, monkeypatch)
    company.capture()
    assert {r: len(company.originals(r)) for r in j.RESOURCES} == {
        "Items": 3,
        "BusinessPartners": 2,
        "Orders": 2,
        "Invoices": 3,
    }
    workspace = tmp_path / "artifacts"
    workspace.mkdir()
    author = CompanyAuthor()
    identity = CompanyIdentity()
    intelligence = j.compose_runtime(
        connection_factory, author, clock=company.clock, identity_model=identity
    )

    def process_intelligence(expected, *, correction=False):
        for resource in j.RESOURCES:
            for original in company.originals(resource):
                intelligence.identities.resolve(
                    company.principal.tenant_id,
                    company.principal,
                    original.evidence_id,
                    "company-identity:" + str(original.evidence_id),
                )
        results = intelligence.assimilation.run_once(
            company.principal.tenant_id,
            company.principal,
            "synthetic-ceo-intelligence",
            limit=20,
            drain=True,
        )
        if correction:
            assert results == ()
            scopes = []
            for _ in range(expected):
                scopes.append(
                    intelligence.reconciliation.route_evidence_once(
                        company.principal.tenant_id, company.principal, "company-revision-route"
                    )
                )
            assert all(scopes)
            repaired = intelligence.reconciliation.work_once(
                company.principal.tenant_id, company.principal, "company-reconcile", limit=20
            )
            assert len(repaired) == expected and all(
                r.scope.status.value == "complete" for r in repaired
            ), json.dumps(
                {
                    "results": [(r.scope.status.value, r.scope.last_error_code) for r in repaired],
                    "repairs": [
                        t.repair_scope.model_dump(mode="json")
                        for t in author.assimilation_turns
                        if t.repair_scope is not None
                    ],
                    "states": [
                        [s.model_dump(mode="json") for s in t.object_local_states]
                        for t in author.assimilation_turns
                        if t.repair_scope is not None
                    ],
                }
            )
            assert not intelligence.reconciliation.work_once(
                company.principal.tenant_id, company.principal, "company-reconcile-replay"
            )
            return
        assert len(results) == expected and all(r.acknowledged for r in results), [
            r.model_dump(mode="json") for r in results
        ]
        assert all(
            r.job.terminal_outcome.disposition.value == "completed_with_writes" for r in results
        ), results
        assert not intelligence.assimilation.run_once(
            company.principal.tenant_id, company.principal, "synthetic-ceo-replay", drain=True
        )

    process_intelligence(10)
    assert (
        intelligence.reconciliation_store.coverage(company.principal.tenant_id, company.principal)
        == ()
    )

    def invoice_state():
        customer = ObjectId(
            intelligence.objects.resolve(company.principal.tenant_id, "C-LAB-01", company.principal)
            .object_handles[0]
            .token
        )
        with connection_factory() as db:
            version = db.execute(
                "SELECT max(state_version) FROM semantic_runs.object_local_state_effects "
                "WHERE tenant_id=%s AND object_id=%s",
                (str(company.principal.tenant_id), str(customer)),
            ).fetchone()[0]
        current = intelligence.object_states.load_version(
            company.principal.tenant_id, company.principal, customer, version
        )
        if current is None:
            return None
        return next((e for e in current.active_entries if "invoice 7101" in e.dimension), None)

    initial_state = invoice_state()
    assert "NPR 8300.25" in initial_state.statement
    # Correct the recorded invoice before selecting the exact Work input.
    before = company.originals("Invoices")
    company.records["Invoices"][0]["PaidToDate"] = Decimal("5000.12")
    company.capture("Invoices")
    process_intelligence(3, correction=True)
    assert (
        intelligence.reconciliation_store.coverage(company.principal.tenant_id, company.principal)
        == ()
    )
    assert (
        intelligence.reconciliation_store.coverage_through(
            company.principal.tenant_id, company.principal, 10
        )
        == ()
    )
    unentitled = company.principal.model_copy(update={"compartments": frozenset()})
    assert intelligence.reconciliation_store.coverage(unentitled.tenant_id, unentitled) == ()
    spec = configure_work(company, workspace)
    corrected_state = invoice_state()
    assert corrected_state is not None
    assert corrected_state.entry_id == initial_state.entry_id
    assert corrected_state.entry_version > initial_state.entry_version
    assert "NPR 6300.25" in corrected_state.statement and "8300.25" not in corrected_state.statement
    assert corrected_state.basis_evidence_ids == (spec.original.evidence_id,)
    assert all(
        company.ledger.get(company.principal.tenant_id, e.evidence_id, company.principal) is None
        for e in before
    )
    assert identity.calls == 13
    work = spec.reopen()
    runtime = j.compose_runtime(connection_factory, author, clock=company.clock, work=work)
    web, _, headers = j.browser(runtime, j.GoalHostPolicy(principal=company.principal))
    app = web._app._ask

    def binding(application=app):
        return j.WhatsAppApplicationBinding(
            application,
            company.principal,
            j.InstallationIdentity(str(company.principal.tenant_id), "reset-whatsapp", 1),
            workspace_actions=web._app.workspace_actions,
            sender_reference="e" * 64,
        )

    wa = binding()
    env = j.harness(
        SimpleNamespace(
            app=SimpleNamespace(_app=SimpleNamespace(_ask=wa)), viewer=company.principal
        ),
        connection_factory,
    )
    native_worker = env.worker

    def worker():
        current = native_worker()
        cold = j.ProductAskApplication(runtime.answering, conversation=app._conversation, work=work)
        channel = binding(cold)
        channel.bind_delivery(current.store, env.publisher)
        current.application, current.workspace_actions, current.delivery = (
            channel,
            channel.workspace_actions,
            channel,
        )
        return current

    def drain(edge_state="sent"):
        for _ in range(12):
            count = worker().run_once(limit=10)
            j.confirm_recorded_outputs(connection_factory, env.publisher, state=edge_state)
            if not count:
                return
        pytest.fail("Company journey exceeded its bounded drain")

    def command(key, operation, args, edge_state="sent"):
        message = env.admit(key, "/workspace " + operation + " " + json.dumps(args))
        drain(edge_state)
        return message, env.row(message)

    qa_receipts = []
    for resource, expected in (
        ("Items", "सौर्य water pump"),
        ("BusinessPartners", "Synthetic हिमाल Retail"),
        ("Orders", "bost_Open"),
        ("Invoices", "NPR 8300.25; USD 100.01"),
    ):
        originals = company.originals(resource)
        question = "What do these records show? " + " ".join(
            x.candidate.source_locator for x in originals
        )
        body = j.ProductAskRequest(
            request_id="company-web-" + resource,
            question=question,
            message_text=question,
            thread_id="company-web-" + resource,
        )
        web_answer = asyncio.run(j.ask(web, headers, body.model_dump(mode="json")))
        message = env.admit("company-wa-" + resource, question)
        drain()
        row = env.row(message)
        request_id = "product-ask:" + row["product_ask_request_id"]
        answer = wa.read(company.principal, request_id)
        assert answer.status == 200, row
        expected_ids = {str(x.evidence_id) for x in originals}
        for result in (web_answer, answer.payload):
            assert expected in result["answer"], result
            assert {
                c["evidence_id"] for s in result["segments"] for c in s["citations"]
            } == expected_ids
            if resource == "Invoices":
                assert "bank settlement is not verified" in result["answer"]
                assert "10300.25" not in result["answer"]
                assert "semantic processing is incomplete" not in result["answer"]
        assert (
            app.questions.read(company.principal, request_id)["question_request"].get(
                "context_evidence_ids", []
            )
            == []
        )
        qa_receipts.append(
            {
                "resource": resource,
                "evidence_ids": sorted(expected_ids),
                "answer": answer.payload["answer"],
            }
        )
    assert len(author.turns) == 8
    assert len(company.credentials) == 5 and len(company.contacts) == 15
    assert len({c.attempt.capture_id for c in company.captures}) == 5
    assert spec.original.evidence_id not in {x.evidence_id for x in before}
    assert json.loads(spec.original.candidate.content, parse_float=Decimal)[
        "PaidToDate"
    ] == Decimal("5000.12")

    if origin == "web":
        status, submitted = asyncio.run(
            j.http_request(web, headers, "/work", "POST", spec.request.model_dump(mode="json"))
        )
        assert status in {200, 202}, submitted
    else:
        submitted_message, submitted = command(
            "company-submit", "work.submit", spec.request.model_dump(mode="json")
        )
        assert submitted["workspace_outcome"]["work_id"] == spec.request.command_id, submitted
        env.admit("company-submit", submitted_message.text, at=submitted_message.received_at)
        drain()
    for _ in range(3):
        waiting = work.tick(company.principal, spec.request.command_id)
    assert waiting.status == "waiting" and waiting.wait.decision is not None, waiting
    assert spec.writes == [] and not (workspace / "selected-sap.json").exists()
    args = {
        "work_id": spec.request.command_id,
        "expected_version": waiting.version,
        "kind": "reply",
        "wait_key": waiting.wait.key,
        "decision": {"choice": "approve", "basis_digest": waiting.wait.decision.basis_digest},
    }
    # Cross-channel inspection always returns the same native review, including exact invoice.
    status, detail = asyncio.run(j.http_request(web, headers, "/work/" + spec.request.command_id))
    assert status == 200 and "5000.12" in json.dumps(detail)
    _review_message, review = command(
        "company-review", "work.read", {"work_id": spec.request.command_id}, "pending"
    )
    assert waiting.wait.decision.basis_digest in review["reply_payload"]["reply_text"], review
    assert "5000.12" in review["reply_payload"]["reply_text"]
    early = env.admit("company-early-confirm", "Confirm")
    drain()
    assert "no delivered pending review" in env.row(early)["reply_payload"]["reply_text"]
    assert spec.writes == []
    # Correct only the exact edge receipt that was previously pending.
    with connection_factory() as db:
        db.execute(
            "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries "
            "SET state='sent',provider_message_id='synthetic-reviewed',sent_at=clock_timestamp() "
            "WHERE tenant_id=%s AND acknowledgement_id=%s AND state='pending'",
            (str(company.principal.tenant_id), review["reply_payload"]["reply_id"]),
        )
    work = spec.reopen()
    web._app.workspace_actions.work = work
    other = company.principal.model_copy(update={"principal_id": j.PrincipalId("other-ceo")})
    foreign = company.principal.model_copy(update={"tenant_id": j.TenantId("foreign-company")})
    for actor in (other, foreign):
        with pytest.raises(PermissionError):
            wa.workspace_actions.execute(actor, "work.control", args, request_id="forbidden")
    assert company.ledger.get(foreign.tenant_id, spec.original.evidence_id, foreign) is None
    status, _ = asyncio.run(j.http_request(web, (), "/work/" + spec.request.command_id))
    assert status in {401, 403}
    _, stale = command(
        "company-stale",
        "work.control",
        {**args, "decision": {"choice": "approve", "basis_digest": "0" * 64}},
    )
    assert stale["reply_payload"]["reply_kind"] == "unavailable" and not spec.writes
    company.state.set_paused(
        company.current,
        paused=True,
        operator_id="offline",
        reason="test source withdrawal",
        now=company.clock.now(),
    )
    assert (
        runtime.reconciliation_store.coverage(company.principal.tenant_id, company.principal) == ()
    )
    assert (
        company.ledger.get(
            company.principal.tenant_id, spec.original.evidence_id, company.principal
        )
        is None
    )
    assert wa.read(company.principal, request_id).status in {403, 422}
    if origin == "whatsapp":
        withdrawn = env.admit("company-withdrawn", "Confirm")
        drain()
        denied = env.row(withdrawn)
    else:
        _, denied = command("company-withdrawn", "work.control", args)
    assert denied["reply_payload"]["reply_kind"] == "unavailable" and not spec.writes
    company.state.set_paused(
        company.current,
        paused=False,
        operator_id="offline",
        reason="explicit corrected authority",
        now=company.clock.now(),
    )
    assert (
        runtime.reconciliation_store.coverage(company.principal.tenant_id, company.principal) == ()
    )
    # Exercise the worker's real suppression of approval authority for a bounded
    # renderer refusal; the retained renderer tests independently produce overflow.
    with monkeypatch.context() as rendering:
        rendering.setattr(
            wa_questions, "_workspace_reply_text", lambda _: wa_questions.OVERSIZED_ANSWER_REPLY
        )
        _, oversized = command(
            "company-oversized-review", "work.read", {"work_id": spec.request.command_id}
        )
    assert "pending_action" not in oversized["workspace_outcome"]
    unseen = env.admit("company-oversized-confirm", "Confirm")
    drain()
    assert "no delivered pending review" in env.row(unseen)["reply_payload"]["reply_text"]
    assert not spec.writes
    _, corrected = command(
        "company-corrected-review", "work.read", {"work_id": spec.request.command_id}
    )
    assert waiting.wait.decision.basis_digest in corrected["reply_payload"]["reply_text"]
    assert corrected["workspace_outcome"]["pending_action"] == {
        "owner": "native-work-review",
        "operation": "work.control",
        "arguments": args,
    }
    foreign_chat = env.admit("company-wrong-chat", "Confirm", chat="15551110000@s.whatsapp.net")
    drain()
    assert "no delivered pending review" in env.row(foreign_chat)["reply_payload"]["reply_text"]
    assert not spec.writes
    if origin == "web":
        control = {k: v for k, v in args.items() if k != "work_id"}
        control["command_id"] = "company-web-approve"
        status, approved = asyncio.run(
            j.http_request(
                web, headers, "/work/" + spec.request.command_id + "/control", "POST", control
            )
        )
        assert status in {200, 202}, approved
        assert asyncio.run(
            j.http_request(
                web, headers, "/work/" + spec.request.command_id + "/control", "POST", control
            )
        ) == (status, approved)
    else:
        confirm = env.admit("company-approve", "Confirm")
        drain()
        approved = env.row(confirm)
        assert approved["workspace_outcome"] is not None, approved
        assert approved["workspace_outcome"]["action_receipt"]["operation"] == "work.control", (
            approved
        )
        env.admit("company-approve", confirm.text, at=confirm.received_at)
        drain()
        assert env.row(confirm)["workspace_outcome"] == approved["workspace_outcome"]
    for _ in range(3):
        settled = work.tick(company.principal, spec.request.command_id)
    assert settled.status == "completed", settled
    assert settled.tool_calls == 3 and settled.model_calls == 5
    assert spec.writes == [waiting.wait.decision.action.command_id]
    path = workspace / "selected-sap.json"
    assert path.read_text() == spec.original.candidate.content
    assert work.tick(company.principal, spec.request.command_id) == settled
    status, detail = asyncio.run(j.http_request(web, headers, "/work/" + spec.request.command_id))
    read = wa.workspace_actions.execute(
        company.principal,
        "work.read",
        {"work_id": spec.request.command_id},
        request_id="company-completed",
    )
    assert status == 200 and detail == read["result"]
    if origin == "whatsapp":
        outcome = j.WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker())
        assert outcome.run_once(limit=20) >= 1
        j.confirm_recorded_outputs(connection_factory, env.publisher)
        messages = [json.loads(o.payload) for o, _ in env.publisher.outputs]
        final = next(
            m
            for m in messages
            if m.get("schema_version") == "whatsapp-gateway-work-outcome-v1"
            and m["event_id"] == submitted_message.event_id
        )
        assert (
            final["chat_jid"] == submitted_message.chat_jid and final["work_status"] == "completed"
        )
        assert outcome.run_once(limit=20) == 0
    with connection_factory() as db:
        actions = db.execute(
            "SELECT command_id,array_agg(status ORDER BY version) "
            "FROM tool_execution.action_events GROUP BY command_id"
        ).fetchall()
        assert actions == [
            (
                waiting.wait.decision.action.command_id,
                ["prepared", "submitted", "submitted", "confirmed"],
            )
        ]
    print(
        "SAP_CEO_COMPANY "
        + json.dumps(
            {
                "origin": origin,
                "captures": len(company.captures),
                "normalized_records": company.normalized_offset,
                "qa": qa_receipts,
                "ask_calls": len(author.turns),
                "work_model_calls": settled.model_calls,
                "work_tool_calls": settled.tool_calls,
                "identity_calls": identity.calls,
                "state_model_calls": len(author.assimilation_turns),
                "initial_state": initial_state.statement,
                "state_refresh": "completed through native Reconciliation",
                "physical_artifact_writes": len(spec.writes),
                "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            },
            sort_keys=True,
        )
    )
