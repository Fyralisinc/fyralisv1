"""Run a wide, conditional release review through signed Work and durable dispatch."""

import json
from datetime import timedelta

from pydantic import SecretStr

from fyralis.execution import (
    CompletionCheck,
    DecisionRequirement,
    InvocationInputReference,
    PostgresWorkStore,
    PreparationCommand,
    PreparationFeedback,
    WorkDecision,
    WorkFrame,
    WorkPlan,
    WorkPlanStep,
    WorkRecordList,
    WorkRecordRead,
    WorkRunner,
    WorkService,
    WorkWait,
    WorkWorker,
)
from fyralis.execution.preparation_contracts import (
    ArgumentHandoff,
    AskPreparationContext,
    BoundStep,
    ExactWriteReadback,
    PreparedCommand,
    ReadbackField,
    preparation_digest,
)
from fyralis.execution.runner import operation_id
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.product.session import ProductBrowserSessionApp
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    PostgresActionExecutor,
    ToolBinding,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResource,
)
from tests.app.test_database_transactions import host_pools as host_pools
from tests.execution.test_runner import frame
from tests.product.test_browser_product_e2e import invoke
from tests.tools.test_dispatch import NOW, P

WORK_ID = "wide-release-review"
RESOURCE = "release-review"
SOURCES = {
    "north": (50, 8, 28, 6, 2),
    "south": (30, 5, 26, 4, 1),
    "east": (40, 4, 24, 3, 1),
    "west": (25, 6, 17, 2, 0),
}
SOURCE_FIELDS = ("stock", "reserved", "demand", "buffer", "holds")
SITE_NETS = {"north": 6, "south": -6, "east": 8, "west": 0}


class Target(Contract):
    resource_id: str


class Quantity(Contract):
    quantity: int


class QuantityInput(Target, Quantity):
    pass


class SiteInput(Target):
    stock: int
    reserved: int
    demand: int
    buffer: int
    holds: int


class PortfolioInput(Target):
    north: int
    south: int
    east: int
    west: int
    minimum: int


class Portfolio(Quantity):
    lowest: int
    highest: int


class AllocationInput(Target):
    network: int
    contingency: int
    clearance: int
    quality: int


class PacketInput(Target):
    allocation: int
    reserve: int


class NativeReference(Target):
    native_id: str


class Publication(Quantity):
    native_id: str


ORIGIN = "http://127.0.0.1:5397"
SECRET = "wide-work-test"


def _signed_work(service, actor, work_id):
    app = ProductBrowserSessionApp(
        ProductWorkHttpApp(
            service,
            authenticate=lambda headers: (
                actor if headers.get("authorization") == f"Bearer {SECRET}" else None
            ),
        ),
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        require_session_context=True,
    )
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", f"Bearer {SECRET}".encode())),
    )
    assert status == 201, raw
    session = json.loads(raw)
    signed = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"x-fyralis-session-context", session["session_context"].encode()),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )

    def request(method="GET", *, admit=None, control=None):
        path = "/work/prepare" if admit is not None else f"/work/{work_id}"
        if control is not None:
            path += "/control"
        status, _, raw = invoke(
            app, method=method, path=path, headers=signed, body=admit or control
        )
        assert status == (202 if admit is not None else 200), raw
        return WorkFrame.model_validate_json(json.dumps(json.loads(raw)["work"]))

    return request


def ref(name):
    return ToolRef(tool_id="fixture.release." + name, version=1)


def test_wide_work_recovers_site_evidence_revises_and_publishes_once(
    host_pools, tmp_path, record_property
):
    pool, _ = host_pools
    connection_factory = pool.connection
    # The provider-side ledger is outside the Work/action stores and survives host reconstruction.
    contacts, decisions, timeline = [], [], []
    publication = tmp_path / "confirmed-publication.json"
    tool_steps, bindings, handoffs = {}, [], []
    account_names = (*SOURCES, "coordination", "primary-quality", "backup-quality", "publication")
    accounts = {
        name: ToolConnection(
            connection_id=name,
            tenant_id=P.tenant_id,
            provider=name,
            actor_id="synthetic-" + name,
            generation=1,
        )
        for name in account_names
    }

    def install(name, step, account, handler, *, inputs=Target, output=Quantity, write=False):
        tool = ref(name)
        tool_steps[name] = step

        def resolve(context, arguments):
            return (
                ToolResource(
                    connection_id=context.connection.connection_id,
                    resource_id=arguments.resource_id,
                    role="target" if write else "input",
                    label=AccessLabel(tenant_id=P.tenant_id),
                ),
            )

        def invoke(context, arguments):
            contacts.append((name, context.connection.connection_id, context.command_id))
            assert context.principal == P and arguments.resource_id == RESOURCE
            return handler(context, arguments)

        bindings.append(
            ToolBinding(
                tool,
                "Perform the " + name + " release operation.",
                "write" if write else "read",
                account,
                inputs,
                output,
                resolve,
                invoke,
            )
        )

    def transfer(source, target, field, *, output="quantity"):
        handoffs.append(
            ArgumentHandoff(
                source_step=tool_steps[source],
                target_step=tool_steps[target],
                source_tool=ref(source),
                target_tool=ref(target),
                output_pointer="/" + output,
                argument_pointer="/" + field,
            )
        )

    def scalar(value):
        return lambda _context, _args: Quantity(quantity=value)

    install("window", "preflight", "coordination", scalar(20))
    install("policy", "preflight", "coordination", scalar(5))
    for site, values in SOURCES.items():
        for field, value in zip(SOURCE_FIELDS, values, strict=True):
            install(f"{site}.{field}", site, site, scalar(value))
        summary = f"{site}.summary"
        install(
            summary,
            site,
            site,
            lambda _, a: Quantity(quantity=a.stock - a.reserved - a.demand - a.buffer - a.holds),
            inputs=SiteInput,
        )
        for field in SOURCE_FIELDS:
            transfer(f"{site}.{field}", summary, field)

    def assess(_context, args):
        values = (args.north, args.south, args.east, args.west)
        net = sum(values)
        assert net >= args.minimum
        return Portfolio(quantity=net, lowest=min(values), highest=max(values))

    install("assessment", "assess", "coordination", assess, inputs=PortfolioInput, output=Portfolio)
    for site in SOURCES:
        transfer(f"{site}.summary", "assessment", site)
    transfer("policy", "assessment", "minimum")
    install(
        "cold-chain",
        "assess",
        "coordination",
        lambda _, a: Quantity(quantity=1 - a.quantity),
        inputs=QuantityInput,
    )
    transfer("assessment", "cold-chain", "quantity", output="lowest")
    install(
        "clearance",
        "assess",
        "coordination",
        lambda _, a: Quantity(quantity=a.quantity - 2),
        inputs=QuantityInput,
    )
    transfer("assessment", "clearance", "quantity", output="highest")

    def unavailable(_context, _args):
        raise ToolRejected(
            "quality_unavailable", "Primary quality feed is unavailable.", retry_after_seconds=120
        )

    install("quality-primary", "primary", "primary-quality", unavailable)
    install(
        "quality-backup",
        "backup",
        "backup-quality",
        lambda _, a: Quantity(quantity=a.quantity * 2),
        inputs=QuantityInput,
    )
    transfer("assessment", "quality-backup", "quantity")
    install(
        "allocation",
        "packet",
        "coordination",
        lambda _, a: Quantity(quantity=a.network + a.contingency + a.clearance + a.quality),
        inputs=AllocationInput,
    )
    for source, target in (
        ("assessment", "network"),
        ("cold-chain", "contingency"),
        ("clearance", "clearance"),
        ("quality-backup", "quality"),
    ):
        transfer(source, "allocation", target)
    install(
        "draft",
        "packet",
        "coordination",
        lambda _, a: Quantity(quantity=a.allocation - a.reserve),
        inputs=PacketInput,
    )
    transfer("allocation", "draft", "allocation")
    transfer("policy", "draft", "reserve")

    def publish(context, args):
        assert context.effect_token and not publication.exists()
        confirmation = Publication(native_id="release-record-1", quantity=args.quantity)
        with publication.open("x") as provider_record:
            provider_record.write(confirmation.model_dump_json())
        context.acknowledge(json.dumps({"native_id": confirmation.native_id}))
        return confirmation

    def readback(_context, args):
        confirmed = Publication.model_validate_json(publication.read_text())
        assert confirmed.native_id == args.native_id
        return confirmed

    install(
        "publish",
        "publish",
        "publication",
        publish,
        inputs=QuantityInput,
        output=Publication,
        write=True,
    )
    transfer("draft", "publish", "quantity")
    install("verify", "verify", "publication", readback, inputs=NativeReference, output=Publication)
    transfer("publish", "verify", "native_id", output="native_id")

    def unexpected(_context, _args):
        raise AssertionError("An unused route reached a synthetic provider")

    for name in ("legacy-dashboard", "draft-preview", "unverified-export"):
        install(name, "packet", "coordination", unexpected)
    admitted = tuple(binding.ref for binding in bindings)
    grants = {
        binding.ref: ToolGrant(
            grant_id=binding.ref.tool_id,
            issuer_id=str(P.principal_id),
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id=binding.connection_id,
            connection_generation=1,
            effect=binding.effect,
            resource_ids=frozenset({RESOURCE}),
            valid_until=NOW + timedelta(hours=1),
        )
        for binding in bindings
    }
    step_names = (
        "preflight",
        *SOURCES,
        "assess",
        "primary",
        "backup",
        "packet",
        "publish",
        "verify",
    )
    command = PreparationCommand(
        command_id=WORK_ID,
        instruction="Review four sites and publish the approved allocation with exact readback.",
        outcome="Publish and independently verify one approved release allocation.",
        context=AskPreparationContext(question_run_id="wide-test-request"),
    )
    request = frame(
        command_id=WORK_ID,
        planning_required=True,
        preparation_version=1,
        instruction_digest=preparation_digest(command),
        outcome=command.outcome,
        resource_ids=frozenset({RESOURCE}),
        tools=admitted,
        max_model_calls=55,
        max_tool_calls=45,
        step_bindings=tuple(
            BoundStep(
                key=step,
                local_step_key=step,
                capability_id="release-review",
                capability_version=1,
                tools=tuple(ref(name) for name, bound in tool_steps.items() if bound == step),
            )
            for step in step_names
        ),
        handoffs=tuple(handoffs),
        decision_requirements=(
            DecisionRequirement(
                key="approve-packet",
                question="Publish the exact release allocation?",
                basis_steps=("packet",),
                guarded_steps=("publish",),
                expires_at=NOW + timedelta(minutes=50),
            ),
        ),
        checks=(
            CompletionCheck(
                key="verified-publication",
                description="Independently confirm the published allocation and its native ID.",
                tool=ref("verify"),
                resource_ids=frozenset({RESOURCE}),
                pointer="/quantity",
                equals_json="32",
                exact_write=ExactWriteReadback(
                    write_tool=ref("publish"),
                    fields=(
                        ReadbackField(
                            source="arguments",
                            source_pointer="/quantity",
                            readback_pointer="/quantity",
                        ),
                        ReadbackField(
                            source="result",
                            source_pointer="/native_id",
                            readback_pointer="/native_id",
                        ),
                    ),
                ),
            ),
        ),
    ).request

    class ScriptedModel:
        def __init__(self):
            self.next_step = None
            self.contexts = []

        def next(self, context):
            self.contexts.append(context)
            assert self.next_step is not None, "Work contacted the model outside the schedule"
            step, self.next_step = self.next_step, None
            decisions.append(step.kind)
            if step.kind == "invoke" and step.invocation is not None:
                refs = []
                for rule in context.frame.request.handoffs:
                    if rule.target_tool != step.invocation.tool:
                        continue
                    (source,) = [
                        command
                        for tool, owner, command in context.qualified_handoffs
                        if (tool, owner) == (rule.source_tool, rule.source_step)
                    ]
                    refs.append(
                        InvocationInputReference(
                            target_pointer=rule.argument_pointer,
                            source_command_id=source,
                            output_pointer=rule.output_pointer,
                        )
                    )
                if step.invocation.command_id == "missing-handoff":
                    refs.pop()
                return step.model_copy(update={"input_references": tuple(refs)})
            return step

    def reopen(at):
        clock = FrozenClock(at)
        dispatcher = ToolDispatcher(
            connections=accounts.get,
            grants=lambda actor, tool: grants.get(tool) if actor == P else None,
            effects=PostgresActionExecutor(connection_factory),
            clock=clock,
        )
        for binding in bindings:
            dispatcher.register(binding)

        def prepare(actor, offered):
            if actor == P and offered == command:
                return PreparedCommand(request)
            return PreparationFeedback(status="denied", message="Scope is outside the Work test.")

        work = WorkService(
            PostgresWorkStore(connection_factory),
            WorkRunner(dispatcher, ScriptedModel(), clock=clock),
            authorize=lambda actor, accepted: actor == P and accepted == request,
            prepare_command_request=prepare,
        )
        return (
            work,
            WorkWorker(
                work,
                principal=lambda tenant, actor: (
                    P if (tenant, actor) == (P.tenant_id, P.principal_id) else None
                ),
            ),
            _signed_work(work, P, WORK_ID),
        )

    work, worker, signed = reopen(NOW)
    issued = signed("POST", admit=command.model_dump(mode="json"))
    assert signed("POST", admit=command.model_dump(mode="json")) == issued
    assert signed().request == request

    def tick(decision):
        work.runner.model.next_step = decision
        (current,) = worker.run_once(limit=1)
        assert work.runner.model.next_step is None
        timeline.append([work.runner.clock.now().isoformat(), decision.kind, current.status])
        return current

    def inspect(inspection):
        result = tick(WorkDecision(kind="inspect", inspection=inspection)).inspection
        assert result is not None and result.feedback is None
        return result

    def invoke(name, *, command=None, resource=RESOURCE):
        decision = WorkDecision(
            kind="invoke",
            step_key=tool_steps[name],
            invocation=ToolInvocation(
                command_id=command or name,
                tool=ref(name),
                arguments_json=json.dumps({"resource_id": resource}),
            ),
        )
        return tick(decision)

    def plan(version, quality, reason):
        dependencies = (
            ("preflight", ()),
            *((site, ("preflight",)) for site in SOURCES),
            ("assess", tuple(SOURCES)),
            (quality, ("assess",)),
            ("packet", ("assess", quality)),
            ("publish", ("packet",)),
            ("verify", ("publish",)),
        )
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason=reason,
                completion_keys=("verified-publication",),
                steps=tuple(
                    WorkPlanStep(key=key, action="Complete " + key, depends_on=depends)
                    for key, depends in dependencies
                ),
            ),
        )

    first = inspect(WorkRecordList(mode="list", collection="tools", limit=32))
    assert first.next_offset == 32
    last = inspect(WorkRecordList(mode="list", collection="tools", offset=32, limit=32))
    offered = (*first.entries, *last.entries)
    assert last.next_offset is None and len(offered) == 38
    assert work.runner.model.contexts[0].frame.record_counts["tools"] == len(offered)
    verifier = next(entry for entry in offered if "release.verify " in entry.label)
    schema = inspect(
        WorkRecordRead(
            mode="read",
            collection="tools",
            key=verifier.key,
            revision=verifier.revision,
            pointer="/input_schema",
        )
    )
    assert json.loads(schema.text)["required"] == ["resource_id", "native_id"]

    tick(plan(1, "primary", "Validate site records before checking the primary quality feed."))
    for name in ("window", "policy"):
        assert invoke(name).results[-1].status == "completed"
    for site, expected in SITE_NETS.items():
        for field in SOURCE_FIELDS:
            assert invoke(f"{site}.{field}").results[-1].status == "completed"
        if site == "north":
            prior = signed()
            missing = invoke("north.summary", command="missing-handoff")
            assert missing.tool_calls == prior.tool_calls and missing.results == prior.results
            assert missing.messages and missing.messages != prior.messages
        assert json.loads(invoke(f"{site}.summary").results[-1].data_json) == {"quantity": expected}

    assessment = Portfolio.model_validate_json(invoke("assessment").results[-1].data_json)
    if assessment.lowest < 0:
        assert invoke("cold-chain").results[-1].status == "completed"
    if assessment.highest >= 8:
        assert invoke("clearance").results[-1].status == "completed"
    failed = invoke("quality-primary")
    outage = failed.results[-1]
    assert outage.feedback.code == "quality_unavailable"
    assert outage.feedback.retry_not_before == NOW + timedelta(minutes=2)
    premature = invoke("quality-primary", command="retry-before-provider-window")
    assert premature.tool_calls == failed.tool_calls and premature.results == failed.results
    assert "retry this read" in premature.messages[-1]
    wait = tick(
        WorkDecision(
            kind="wait",
            step_key="primary",
            wait=WorkWait(
                key="backup-route-confirmation",
                reason="human_decision",
                question="Primary quality is unavailable. Use the reviewed backup?",
                expires_at=NOW + timedelta(minutes=30),
            ),
        )
    )
    assert wait.status == "waiting" and not publication.exists()
    at = NOW + timedelta(minutes=20)
    work, worker, signed = reopen(at)
    assert signed() == wait and not worker.run_once(limit=1)
    reply = signed(
        "POST",
        control={
            "kind": "reply",
            "command_id": "backup-confirmed",
            "expected_version": wait.version,
            "wait_key": wait.wait.key,
            "message": "Use the already authorized independent backup feed.",
        },
    )
    revision = signed(
        "POST",
        control={
            "kind": "steer",
            "command_id": "switch-quality-feed",
            "expected_version": reply.version,
            "message": "Replace the failed primary-quality step with the backup.",
        },
    )
    assert revision.plan_needs_revision and revision.results == wait.results
    blocked = invoke("quality-backup", command="before-revision")
    assert blocked.tool_calls == revision.tool_calls and blocked.results == revision.results
    revised = tick(
        plan(2, "backup", "Retain assessed site evidence and use the confirmed backup feed.")
    )

    assert tuple(saved.version for saved in revised.plan_history) == (1, 2)
    assert revised.results == wait.results and not publication.exists()
    for name in ("quality-backup", "allocation", "draft"):
        assert invoke(name).results[-1].status == "completed"
    approval = invoke("publish")
    assert approval.status == "waiting" and approval.wait is not None and not publication.exists()
    assert approval.wait.decision is not None
    assert approval.results[:-3] == wait.results
    assert not worker.run_once(limit=1)
    approved = signed(
        "POST",
        control={
            "kind": "reply",
            "command_id": "approve-publication",
            "expected_version": approval.version,
            "wait_key": approval.wait.key,
            "decision": {"choice": "approve", "basis_digest": approval.wait.decision.basis_digest},
        },
    )
    assert approved.status == "queued" and not publication.exists()
    (published,) = worker.run_once(limit=1)
    assert published.results[-1].tool == ref("publish") and publication.exists()
    assert invoke("verify").results[-1].status == "completed"
    finished = tick(WorkDecision(kind="complete", evidence_commands=("verify",)))
    assert finished.status == "completed" and finished.request == request
    assert tuple(plan.version for plan in finished.plan_history) == (1, 2)
    assert (
        finished.results[-1].data_json
        == Publication(native_id="release-record-1", quantity=32).model_dump_json()
    )
    assert finished.completion_commands == (operation_id(WORK_ID, "verify"),)
    assert len({name for name, _, _ in contacts}) == len(contacts) == 35
    assert len({result.tool for result in finished.results if result.status == "completed"}) == 34
    received = tuple(command for _, _, command in contacts)
    assert tuple(result.command_id for result in finished.results) == received
    completed = {
        result.tool: result.command_id
        for result in finished.results
        if result.status == "completed"
    }
    for tool in {rule.target_tool for rule in handoffs}:
        stored = finished.invocation_sources[completed[tool]]
        assert sorted(
            (r.target_pointer, r.source_command_id, r.output_pointer) for r in stored
        ) == sorted(
            (rule.argument_pointer, completed[rule.source_tool], rule.output_pointer)
            for rule in handoffs
            if rule.target_tool == tool
        )

    assert {call[0] for call in contacts if call[1] == "publication"} == {"publish", "verify"}
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT command_id,status FROM tool_execution.actions ORDER BY command_id"
        ).fetchall()
    assert rows == [(operation_id(WORK_ID, "publish"), "confirmed")]
    _, cold_worker, cold_signed = reopen(at)
    assert cold_signed() == finished and not cold_worker.run_once(limit=1)
    assert len(contacts) == 35 and publication.exists()
    record_property(
        "work_composition",
        json.dumps(
            {
                "work_id": WORK_ID,
                "plan_versions": [1, 2],
                "typed_transfers": len(handoffs),
                "offered_tools": len(offered),
                "contacts": contacts,
                "tool_charge": finished.tool_calls,
                "confirmed_actions": rows,
                "model_decisions": decisions,
                "timeline": timeline,
                "logical_wait_minutes": 20,
                "publication": json.loads(publication.read_text()),
            }
        ),
    )
    assert not pool.get_stats().get("requests_errors", 0)
