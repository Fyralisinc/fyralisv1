"""Native Work retains navigation receipts while exact source changes still fence it."""

import json

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import artifact_bindings
from fyralis.connectors.operations.local_formats import local_format_bindings
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import ToolInvocation, ToolRef
from tests.execution.test_runner import frame
from tests.execution.test_work import work_database as work_database
from tests.execution.test_work_authority import http
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P
from tests.tools.test_workbench import dispatcher

INDEX = ToolRef(tool_id="artifact.index", version=1)
PREVIEW = ToolRef(tool_id="artifact.preview", version=1)
WRITE = ToolRef(tool_id="artifact.write_text", version=1)
RENDER = ToolRef(tool_id="document.render", version=1)
REPORT = "# Verified brief\n\n## Findings\n\nBoth rows checked."


def plan(version=1):
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=version,
            reason="Read the current original and produce two outputs",
            steps=(WorkPlanStep(key="deliver", action="Read and verify the workspace results"),),
            completion_keys=("brief",),
        ),
    )


def invoke(tool, identity, **kwargs):
    return WorkDecision(
        kind="invoke",
        step_key="deliver",
        invocation=ToolInvocation(
            tool=tool, command_id=identity, arguments_json=json.dumps(kwargs)
        ),
    )


@pytest.mark.parametrize("external_change", (None, "new_original", "revised_original"))
def test_own_artifact_creation_preserves_discovery_but_external_changes_replan(
    work_database, tmp_path, external_change
):
    store = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P and resource == "local",
    )
    bindings = (
        *artifact_bindings("jira", store, {"local": tmp_path}),
        *local_format_bindings("jira", store),
    )
    tools, _ = dispatcher(store, bindings, work_database)
    original = store.put(P, "upload-original", "local", "source.txt", b"Two rows.", "text/plain")
    decisions = iter(
        (
            plan(),
            invoke(INDEX, "original-index", resource_id="local", limit=1),
            invoke(PREVIEW, "first-original", source=original.model_dump(mode="json")),
            invoke(
                WRITE,
                "create-rows",
                resource_id="local",
                artifact_id="rows.txt",
                text="Two rows.",
                sources=[original.model_dump(mode="json")],
            ),
        )
    )

    class Model:
        def next(self, context):
            return next(decisions)

    runner = WorkRunner(tools, Model(), clock=FrozenClock(NOW))
    service = WorkService(PostgresWorkStore(work_database), runner, authorize=lambda p, r: True)
    app = ProductWorkHttpApp(service, authenticate=lambda _: P)
    submitted = frame(
        command_id="artifact-discovery-" + (external_change or "own-only"),
        planning_required=True,
        resource_ids=frozenset({"local"}),
        tools=(INDEX, PREVIEW, WRITE, RENDER),
        checks=(
            CompletionCheck(
                key="brief",
                description="Read the exact saved brief",
                tool=PREVIEW,
                pointer="/text",
                equals_json=json.dumps(REPORT),
            ),
        ),
        max_model_calls=9,
        max_tool_calls=8,
    ).request

    status, receipt = http(app, "POST", "/work", submitted.model_dump(mode="json"))
    assert status == 202 and receipt["work"]["status"] == "queued"
    for _ in range(4):
        current = service.tick(P, submitted.command_id)
    assert current.model_calls == 4 and current.tool_calls == 3
    index, source, rows = current.results
    assert all(result.status == "completed" for result in (index, source, rows))
    assert json.loads(index.data_json)["complete"]
    assert not current.invalidated_commands
    downstream_source = json.loads(rows.data_json)["artifacts"][0]
    expected_invalid = ()
    continuation = []
    if external_change == "new_original":
        store.put(P, "upload-other", "local", "new-source.txt", b"Another input.", "text/plain")
        expected_invalid = (index.command_id,)
        continuation.append(plan(2))
    elif external_change:
        original = store.put(
            P,
            "revise-original",
            "local",
            "source.txt",
            b"Two rows checked.",
            "text/plain",
            expected_revision=original.logical_revision,
        )
        downstream_source = original.model_dump(mode="json")
        expected_invalid = (index.command_id, source.command_id, rows.command_id)
        continuation.extend(
            (plan(2), invoke(PREVIEW, "current-original", source=downstream_source))
        )
    decisions = iter(
        (
            *continuation,
            invoke(
                RENDER,
                "render-brief",
                resource_id="local",
                output_id="brief.md",
                output_format="markdown",
                data={
                    "title": "Verified brief",
                    "sections": [{"heading": "Findings", "paragraphs": ["Both rows checked."]}],
                },
                sources=[downstream_source],
            ),
        )
    )
    # Resume from the durable Work record through the normal scheduler.
    for _ in range(len(continuation) + 1):
        current = service.tick(P, submitted.command_id)
    assert current.invalidated_commands == expected_invalid
    assert len(current.plan_history) == (2 if external_change else 1)
    brief = json.loads(current.results[-1].data_json)["artifacts"][0]
    decisions = iter(
        (
            invoke(PREVIEW, "read-back-brief", source=brief),
            WorkDecision(kind="complete", evidence_commands=("read-back-brief",)),
        )
    )
    service.tick(P, submitted.command_id)
    current = service.tick(P, submitted.command_id)
    assert current.status == "completed"
    assert current.invalidated_commands == expected_invalid
    assert current.model_calls == 7 + len(continuation)
    assert current.tool_calls == 5 + (external_change == "revised_original")
    assert [r.tool for r in current.results].count(INDEX) == 1
    index_invocation = next(i for i in current.invocations if i.command_id == index.command_id)
    assert not tools.result_is_current(P, index_invocation, index)
    if external_change is None:
        inventory_proof = submitted.model_copy(
            update={
                "checks": (
                    CompletionCheck(
                        key="index-complete",
                        description="Use the current full inventory",
                        tool=INDEX,
                        pointer="/complete",
                        equals_json="true",
                    ),
                ),
            }
        )
        assert not service._context_is_current(
            P, current.model_copy(update={"request": inventory_proof})
        )
    for identifier in ("rows.txt", "brief.md"):
        assert store.head(P, "local", identifier).logical_revision == 1
    status, receipt = http(app, "GET", "/work/" + submitted.command_id)
    assert status == 200 and receipt["work"]["status"] == "completed"
    assert receipt["work"]["completion_commands"] == list(current.completion_commands)
