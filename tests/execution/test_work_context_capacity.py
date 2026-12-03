"""Long Work uses bounded original-record inspection and still meets native checks."""

import json
from dataclasses import replace

import pytest

from fyralis.execution import PostgresWorkStore, WorkDecision, WorkRunner, WorkService
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresActionExecutor
from tests.execution.test_runner import frame
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, Output, P, request, setup


def test_repeated_decisions_fit_with_many_issued_originals_and_exact_readback(
    work_database, tmp_path
):
    import subprocess
    from pathlib import Path

    from fyralis.execution import WorkInput, WorkRecordRead
    from fyralis.foundation import AccessLabel
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.conversation_usage import ConversationBudget
    from fyralis.providers.work import CodexWorkModel
    from scripts.serve_company_preview import AskCalls

    history = tuple(
        WorkInput(
            key=f"goal-original:{i}",
            kind="evidence",
            reference=f"incident-evidence-{i}",
            version="r1",
            content_json=json.dumps(
                {
                    "next_run_id": "selected-action",
                    "original": {
                        "candidate": {
                            "source_instance_id": "incident-replay",
                            "content": f"Observation {i}. " + 'Quoted "replay" data.\n' * 440,
                        }
                    },
                }
            ),
            access=AccessLabel(tenant_id=P.tenant_id),
        )
        for i in range(31)
    )
    agreement = history[0].model_copy(
        update={
            "key": "goal-next:follow-up",
            "kind": "goal_next",
            "reference": "admitted-next",
            "content_json": '{"statement":"Read the exact observation and check it"}',
        }
    )
    originals = (agreement, *history)
    _, state, binding = setup()
    binding = replace(binding, invoke=lambda c, a: Output(text="F-1:2"))

    contexts = []
    inspections = 5
    contacts = inspections + 3
    calls = AskCalls(tmp_path / "host", calls=contacts)
    calls.pursuit_gate = lambda: None
    calls.budget = ConversationBudget(calls=contacts, input_bytes=2_000_000, input_tokens=1_600_000)
    initial = calls.reserve_http(b'{"model":"synthetic"}')
    calls.finish_http(initial, b'{"usage":{"input_tokens":1250000,"output_tokens":0}}', 200, None)

    class Model:
        def next(self, context):
            def render(command, prompt, workspace, timeout):
                schema_path = Path(command[command.index("--output-schema") + 1])
                raw = json.dumps(
                    {
                        "model": "synthetic",
                        "instructions": "Local transport envelope. " * 2000,
                        "input": prompt,
                        "schema": json.loads(schema_path.read_bytes()),
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode()
                contact = calls.reserve_http(raw)
                decision = self.decide(context)
                output = Path(command[command.index("--output-last-message") + 1])
                from tests.support.work_decision_wire import work_wire

                output.write_text(json.dumps(work_wire(decision)))
                calls.finish_http(
                    contact, b'{"usage":{"input_tokens":25000,"output_tokens":0}}', 200, None
                )
                return subprocess.CompletedProcess(command, 0, "", "")

            return CodexWorkModel(CodexCliConfig(), runner=render).next(context)

        def decide(self, context):
            f = context.frame
            contexts.append(len(context.model_dump_json().encode()))
            assert f.record_counts["inputs"] == len(originals)
            assert f.inputs[0] == agreement
            if f.results:
                return WorkDecision(kind="complete", evidence_commands=(f.results[-1].command_id,))
            index = (
                0 if f.inspection is None else int(f.inspection.request.key.rsplit(":", 1)[1]) + 1
            )
            if index < inspections:
                original = history[index]
                assert original not in f.inputs
                ref = next(r for r in f.records["inputs"] if r.reference == original.reference)
                assert f"Observation {index}." in ref.label
                return WorkDecision(
                    kind="inspect",
                    inspection=WorkRecordRead(
                        mode="read",
                        collection="inputs",
                        key=ref.key,
                        revision=ref.revision,
                        pointer=ref.read_pointer,
                        limit=40,
                    ),
                )
            selected = (f.inspection, *f.prior_inspections)
            assert {page.request.key: page.text for page in selected} == {
                item.key: json.loads(item.content_json)["original"]["candidate"]["content"][:40]
                for item in history[:inspections]
            }
            return WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="checked"),
            )

    model = Model()
    executor = PostgresActionExecutor(work_database)

    def service():
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(dispatcher(state, binding, executor), model, clock=FrozenClock(NOW)),
            authorize=lambda p, r: True,
            authorize_input=lambda p, item: item in originals,
        )

    req = frame(
        command_id="large-history-checked-completion", max_tool_calls=inspections + 1
    ).request
    try:
        service().submit(P, req, inputs=originals)
        for _ in range(inspections + 2):
            current = service().tick(P, req.command_id)
            assert current.status != "needs_attention", current.messages
            assert contexts[-1] <= 64 * 1024
        assert current.status == "completed" and current.model_calls == inspections + 2
        assert current.tool_calls == inspections + 1
        assert current.inputs == originals
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_turns"] == contacts
        assert usage["reserved_input_tokens"] == 0
    finally:
        calls.close()


def test_omitted_tool_schemas_are_discoverable_within_the_same_work():
    from fyralis.execution import WorkRecordRead
    from fyralis.execution.context import build_work_context, inspect_record
    from fyralis.tools import ToolDescription, ToolRef

    tools = tuple(
        ToolDescription(
            tool=ToolRef(tool_id=f"report.operation-{index}", version=1),
            description="Read one company report",
            effect="read",
            connection_id="company",
            input_schema_json=json.dumps({"type": "object", "description": "x" * 6000}),
            output_schema_json="{}",
        )
        for index in range(12)
    )
    check = frame().request.checks[0].model_copy(update={"tool": tools[0].tool})
    saved = frame(tools=tuple(tool.tool for tool in tools), checks=(check,))
    context = build_work_context(saved, tools)
    assert len(context.model_dump_json().encode()) < 40 * 1024
    assert context.frame.record_counts["tools"] == len(tools)
    assert tools[-1] not in context.tools
    ref = next(r for r in context.frame.records["tools"] if tools[-1].tool.tool_id in r.label)
    result = inspect_record(
        saved,
        tools,
        WorkRecordRead(
            mode="read",
            collection="tools",
            key=ref.key,
            revision=ref.revision,
            pointer=ref.read_pointer + "/type",
        ),
    )
    assert result.text == "object" and result.next_offset is None


def test_large_result_native_inspection_restart_and_checked_completion(work_database):
    _, state, binding = setup()
    binding = replace(
        binding, invoke=lambda c, a: Output(text="x" * 270000 if a.count == 1 else "F-1:2")
    )

    class Model:
        def __init__(self):
            self.contexts = []

        def next(self, context):
            self.contexts.append(context)
            assert len(context.model_dump_json().encode()) <= 262144
            if not context.frame.results and not self.contexts[:-1]:
                return WorkDecision(kind="invoke", invocation=request(command="large"))
            if context.frame.results and context.frame.results[-1].data_json == '{"text":"F-1:2"}':
                return WorkDecision(
                    kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
                )
            if context.frame.inspection is None:
                record = context.frame.records["results"][0]
                return WorkDecision.model_validate(
                    {
                        "kind": "inspect",
                        "inspection": {
                            "mode": "read",
                            "collection": "results",
                            "key": record.key,
                            "revision": record.revision,
                            "pointer": "/data/text",
                            "offset": 0,
                            "limit": 4096,
                        },
                    }
                )
            assert context.frame.inspection.text == "x" * 4096
            assert context.frame.inspection.next_offset == 4096
            return WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="checked"),
            )

    model = Model()
    d = dispatcher(state, binding, PostgresActionExecutor(work_database))

    def service():
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(d, model, clock=FrozenClock(NOW)),
            authorize=lambda p, r: True,
        )

    svc = service()
    req = frame(command_id="large-result-completion").request
    svc.submit(P, req)
    for _i in range(4):
        svc = service()
        current = svc.tick(P, req.command_id)
        assert current.status != "needs_attention", current.messages
    assert current.status == "completed"
    assert current.tool_calls == 3 and len(model.contexts) == 4
    assert len(current.results[0].data_json) > 270000


def test_many_native_results_fit_without_discarding_history(work_database):
    _, state, binding = setup()
    binding = replace(
        binding, invoke=lambda c, a: Output(text="y" * 10000 if a.count == 1 else "F-1:2")
    )

    class Model:
        def __init__(self):
            self.calls = 0

        def next(self, context):
            self.calls += 1
            assert len(context.model_dump_json().encode()) <= 262144
            count = context.frame.record_counts["results"]
            if count == 30:
                return WorkDecision(
                    kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
                )
            return WorkDecision(
                kind="invoke",
                invocation=request(
                    '{"resource_id":"F-1","count":%s}' % (2 if count == 29 else 1),
                    command="read-" + str(count),
                ),
            )

    model = Model()
    d = dispatcher(state, binding, PostgresActionExecutor(work_database))
    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(d, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    req = frame(command_id="many-result-completion", max_model_calls=40, max_tool_calls=40).request
    svc.submit(P, req)
    for _ in range(31):
        current = svc.tick(P, req.command_id)
        assert current.status != "needs_attention", current.messages
    assert current.status == "completed" and len(current.results) == 30 and model.calls == 31
    assert sum(len(r.data_json) for r in current.results) > 280000


def test_unrepresentable_agreement_stops_before_new_reservation(work_database):
    from fyralis.execution import CompletionCheck
    from tests.tools.test_dispatch import REF

    _, state, binding = setup()
    model = ModelNoContact()
    d = dispatcher(state, binding, PostgresActionExecutor(work_database))
    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(d, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    checks = tuple(
        CompletionCheck(
            key=f"check-{i}",
            description="d" * 4000,
            tool=REF,
            pointer="/text",
            equals_json='"' + "e" * 3900 + '"',
        )
        for i in range(24)
    )
    req = frame(
        command_id="oversized-agreement",
        checks=checks,
        resource_ids=frozenset({"F-1", *(str(i) + "r" * 190 for i in range(400))}),
    ).request
    svc.submit(P, req)
    current = svc.tick(P, req.command_id)
    assert current.status == "needs_attention" and current.model_calls == 0
    assert "Mandatory Work agreement" in current.messages[-1]
    assert not model.contexts and not state["calls"]


class ModelNoContact:
    def __init__(self):
        self.contexts = []

    def next(self, context):
        self.contexts.append(context)
        raise AssertionError("No model contact was permitted")


def test_inspection_correction_revision_pinning_and_unicode_pages():
    import json

    from fyralis.execution import WorkInput, WorkRecordList, WorkRecordRead
    from fyralis.execution.context import build_work_context, inspect_record
    from fyralis.foundation import AccessLabel

    source = WorkInput(
        key="source",
        kind="evidence",
        reference="issued",
        version="1",
        content_json=json.dumps({"text": "A🦊BC"}),
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    saved = frame().model_copy(update={"inputs": (source,)})
    listing = inspect_record(saved, (), WorkRecordList(mode="list", collection="inputs", limit=1))
    ref = listing.entries[0]
    read = WorkRecordRead(
        mode="read",
        collection="inputs",
        key=ref.key,
        revision=ref.revision,
        pointer="/data/text",
        limit=2,
    )
    first = inspect_record(saved, (), read)
    assert first.text == "A🦊" and first.next_offset == 2
    assert inspect_record(saved, (), read.model_copy(update={"offset": 2})).text == "BC"
    wrong = read.model_copy(update={"key": "another-work-source"})
    assert inspect_record(saved, (), wrong).feedback.code == "record_unavailable"
    changed = saved.model_copy(update={"inputs": (source.model_copy(update={"version": "2"}),)})
    assert inspect_record(changed, (), read).feedback.code == "record_changed"
    prior = saved.model_copy(update={"inspection_reads": (read,)})
    assert build_work_context(prior, ()).frame.prior_inspections == (first,)
    revised = changed.model_copy(update={"inspection_reads": (read,), "inspection": first})
    revised_view = build_work_context(revised, ()).frame
    assert not revised_view.prior_inspections
    assert revised_view.inspection.feedback.code == "record_changed"
    current = inspect_record(changed, (), WorkRecordList(mode="list", collection="inputs")).entries[
        0
    ]
    assert (
        inspect_record(changed, (), read.model_copy(update={"revision": current.revision})).text
        == "A🦊"
    )


def test_source_revocation_prevents_inspection_then_restored_flow_completes(work_database):

    from fyralis.execution import WorkInput
    from fyralis.foundation import AccessLabel

    authority = {"visible": True}
    source = WorkInput(
        key="private",
        kind="evidence",
        reference="issued-source",
        version="1",
        content_json='{"text":"private-only"}',
        access=AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"})),
    )
    _, state, binding = setup()
    binding = replace(binding, invoke=lambda c, a: Output(text="F-1:2"))

    class Model:
        def __init__(self):
            self.calls = 0

        def next(self, context):
            self.calls += 1
            if self.calls <= 2:
                if self.calls == 1:
                    authority["visible"] = False
                ref = context.frame.records["inputs"][0]
                return WorkDecision.model_validate(
                    {
                        "kind": "inspect",
                        "inspection": {
                            "mode": "read",
                            "collection": "inputs",
                            "key": ref.key,
                            "revision": ref.revision,
                            "pointer": "/data/text",
                        },
                    }
                )
            if self.calls == 3:
                assert context.frame.inspection.text == "private-only"
                return WorkDecision(
                    kind="invoke",
                    invocation=request('{"resource_id":"F-1","count":2}', command="checked"),
                )
            return WorkDecision(
                kind="complete", evidence_commands=(context.frame.results[-1].command_id,)
            )

    model = Model()
    d = dispatcher(state, binding, PostgresActionExecutor(work_database))
    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(d, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
        authorize_input=lambda p, i: authority["visible"],
    )
    req = frame(command_id="inspection-revocation").request
    svc.submit(P, req, inputs=(source,))
    with pytest.raises(PermissionError):
        svc.tick(P, req.command_id)
    authority["visible"] = True
    current = svc.read(P, req.command_id)
    assert current.inspection is None and current.tool_calls == 0 and current.model_calls == 1
    for _ in range(3):
        current = svc.tick(P, req.command_id)
    assert current.status == "completed" and current.tool_calls == 2 and model.calls == 4


@pytest.mark.parametrize("wrong_first", [False, True])
def test_omitted_original_can_be_inspected_before_plan_with_bounded_correction(
    work_database, wrong_first
):
    import json

    from fyralis.execution import WorkInput, WorkPlan, WorkPlanStep
    from fyralis.foundation import AccessLabel

    source = WorkInput(
        key="large-original",
        kind="evidence",
        reference="issued-original",
        version="1",
        content_json=json.dumps({"text": "🦊" * 20000}, ensure_ascii=False),
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    _, state, binding = setup()
    binding = replace(binding, invoke=lambda c, a: Output(text="F-1:2"))

    class Model:
        def next(self, context):
            f = context.frame
            if f.inspection is None or f.inspection.feedback is not None:
                ref = f.records["inputs"][0]
                return WorkDecision.model_validate(
                    {
                        "kind": "inspect",
                        "inspection": {
                            "mode": "read",
                            "collection": "inputs",
                            "key": "foreign-original"
                            if wrong_first and f.inspection is None
                            else ref.key,
                            "revision": ref.revision,
                            "pointer": "/data/text",
                            "limit": 4096,
                        },
                    }
                )
            assert f.inspection.text == "🦊" * 4096
            if not f.plan_history:
                return WorkDecision(
                    kind="plan",
                    plan=WorkPlan(
                        version=1,
                        reason="Use the admitted original",
                        steps=(WorkPlanStep(key="read", action="Read and check"),),
                        completion_keys=("finding",),
                    ),
                )
            if not f.results:
                return WorkDecision(
                    kind="invoke",
                    step_key="read",
                    invocation=request('{"resource_id":"F-1","count":2}', command="read"),
                )
            return WorkDecision(kind="complete", evidence_commands=(f.results[-1].command_id,))

    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(
            dispatcher(state, binding, PostgresActionExecutor(work_database)),
            Model(),
            clock=FrozenClock(NOW),
        ),
        authorize=lambda p, r: True,
        authorize_input=lambda p, i: True,
    )
    req = frame(command_id=f"preplan-inspection-{wrong_first}", planning_required=True).request
    svc.submit(P, req, inputs=(source,))
    current = svc.tick(P, req.command_id)
    assert current.inspection is not None, current.messages
    for _ in range(4 if wrong_first else 3):
        current = svc.tick(P, req.command_id)
    assert current.status == "completed"
    assert current.tool_calls == (3 if wrong_first else 2)
    assert current.model_calls == (5 if wrong_first else 4)


@pytest.mark.parametrize("inline", ["results", "invocations", "both"])
def test_small_originals_remain_inline_when_whole_history_fits(inline):
    from fyralis.execution.context import build_work_context
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolInvocation, ToolResult
    from tests.tools.test_dispatch import REF

    results = tuple(
        ToolResult(
            command_id=f"step-{i}",
            tool=REF,
            status="completed",
            observed_at=NOW,
            access=AccessLabel(tenant_id=P.tenant_id),
            data_json='{"text":"checked native result"}',
        )
        for i in range(24)
    )
    invocations = tuple(
        ToolInvocation(command_id=result.command_id, tool=REF, arguments_json="{}")
        for result in results
    )
    steps = {result.command_id: f"planned-step-{i}" for i, result in enumerate(results)}
    invalidated = (results[0].command_id,)
    saved = frame().model_copy(
        update={
            "results": results if inline != "invocations" else (),
            "invocations": invocations if inline != "results" else (),
            "invocation_steps": steps,
            "invalidated_commands": invalidated,
        }
    )
    context = build_work_context(saved, ())
    assert context.frame.results == saved.results
    assert context.frame.invocations == saved.invocations
    collection = "invocations" if inline == "invocations" else "results"
    assert context.frame.record_counts[collection] == 24
    assert len(context.frame.records[collection]) == 8
    assert context.frame.invocation_steps == steps
    assert context.frame.invalidated_commands == invalidated
    assert len(context.model_dump_json().encode()) <= 262144


def test_final_issued_context_fits_with_actual_pursuit_allowance():
    from types import SimpleNamespace

    from fyralis.execution.context import CONTEXT_BYTES, build_work_context
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from tests.execution.test_runner import Script

    d, _, _ = setup()
    model = Script([WorkDecision(kind="invoke", invocation=request())])
    runner = WorkRunner(d, model, clock=FrozenClock(NOW))
    current = frame().model_copy(
        update={"status": "running", "phase": "model_reserved", "model_calls": 1}
    )
    with_message = current.model_copy(update={"messages": ("x",)})
    base = build_work_context(with_message, runner._catalog(P, with_message))
    cost = len(base.model_copy(update={"tools": ()}).model_dump_json().encode())
    # Exactly fill the old projection, before its unaccounted allowance was appended.
    current = current.model_copy(update={"messages": ("x" * (CONTEXT_BYTES - 128 - cost + 1),)})
    calls = []
    pool = SimpleNamespace(
        model_limit=1000,
        model_calls=1,
        tool_limit=10000,
        tool_calls=0,
        deadline=current.request.deadline,
        unsettled=(),
    )
    scope = PursuitDispatch(
        pursuit_id="bounded",
        reserve=lambda *a: calls.append(a),
        settle=lambda *a, **kw: None,
        allowance=lambda: pool,
        provider_free=True,
    )
    with pursuit_dispatch(scope):
        stopped = runner.decide(P, current)
    assert not model.contexts or all(
        len(c.model_dump_json().encode()) <= CONTEXT_BYTES for c in model.contexts
    )
    assert stopped.status == "needs_attention" and not model.contexts
    assert stopped.pending is None
    # Explicitly corrected input still passes the same native decision boundary.
    model.decisions = iter([WorkDecision(kind="invoke", invocation=request())])
    with pursuit_dispatch(scope):
        corrected = runner.decide(P, current.model_copy(update={"messages": ("Scope clarified",)}))
    assert corrected.pending is not None
    assert (
        len(model.contexts) == 1
        and len(model.contexts[0].model_dump_json().encode()) <= CONTEXT_BYTES
    )


def test_selected_pages_stop_at_bytes_without_silent_eviction(monkeypatch):
    from fyralis.execution import WorkInput, WorkRecordRead
    from fyralis.execution.context import build_work_context
    from fyralis.foundation import AccessLabel

    originals = tuple(
        WorkInput(
            key=f"original-{i}",
            kind="evidence",
            reference=f"source-{i}",
            version="r1",
            content_json=json.dumps({"text": "x" * 4096}),
            access=AccessLabel(tenant_id=P.tenant_id),
        )
        for i in range(4)
    )
    base = frame().model_copy(update={"inputs": originals})
    initial = build_work_context(base, ())
    pages = tuple(
        WorkRecordRead(
            mode="read",
            collection="inputs",
            key=ref.key,
            revision=ref.revision,
            pointer="/data/text",
        )
        for ref in initial.frame.records["inputs"]
    )

    class Model:
        decisions = iter((*pages[:3], pages[0], pages[3]))

        def next(self, _context):
            return WorkDecision(kind="inspect", inspection=next(self.decisions))

    model = Model()
    tools, _, _ = setup()
    runner = WorkRunner(tools, model, clock=FrozenClock(NOW))
    from fyralis.execution.context import inspect_record

    # Force the fourth independent page to cross the byte limit. Whole inline records
    # are optional and can yield to the selected pages.
    selected = base.model_copy(
        update={
            "inspection_reads": pages[:3],
            "inspection": inspect_record(base, (), pages[2]),
        }
    )
    full = base.model_copy(
        update={
            "inspection_reads": pages,
            "inspection": inspect_record(base, (), pages[3]),
        }
    )
    import fyralis.execution.context as context_module

    monkeypatch.setattr(
        context_module,
        "INLINE_COLLECTION_BYTES",
        {**context_module.INLINE_COLLECTION_BYTES, "inputs": 0},
    )
    cap = (
        len(build_work_context(selected, tools.discover(P)).model_dump_json().encode())
        + len(build_work_context(full, tools.discover(P)).model_dump_json().encode())
    ) // 2
    monkeypatch.setattr(context_module, "CONTEXT_BYTES", cap)
    current = base
    for _ in range(5):
        current = runner.decide(P, runner.reserve_model(P, current))
    assert current.status == "needs_attention"
    assert "Together the selected records exceed" in current.messages[-1]
    assert current.inspection_reads == pages[:3]
    assert current.tool_calls == 3
    assert "already visible" in current.messages[-2]
