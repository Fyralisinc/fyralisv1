"""Exercise 20 real connector bindings in one durable native Work assignment."""

import json
import os
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest
from pydantic import SecretStr

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.work_deferred import DeferredJobRoute
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.operations.company import OperationalHttpClient, jira_bindings
from fyralis.execution import (
    CompletionCheck,
    ParallelRead,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkWait,
)
from fyralis.execution.contracts import InvocationInputReference
from fyralis.execution.decisions import DecisionRequirement
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.execution.preparation_contracts import ArgumentHandoff, DraftBoundStep, StepRequirement
from fyralis.execution.runner import operation_id
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
    canonical_json,
)
from tests.execution.test_runner import Script
from tests.execution.test_work_authority import http
from tests.retrieval.conftest import principal
from tests.support.alpen_tool_simulator import RECORDS, CloudWatch, serve
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.slack_jira_simulator import company, plaintext
from tests.tools.test_alpen_reads import installed

GROUPS = {
    "folder": ("drive.file.read",),
    "communications": (
        "calendar.event.read",
        "gmail.message.read",
        "meet.transcript.entry.read",
        "telegram.chat.read",
        "discord.channel.read",
    ),
    "documents": (
        "notion.page.read",
        "docs.document.read",
        "fireflies.transcript.read",
        "docusign.envelope.read",
        "deel.contract.read",
    ),
    "finance": (
        "ramp.transaction.read",
        "sheets.range.read",
        "mercury.transaction.read",
        "brex.expense.read",
        "gusto.payroll.read",
    ),
    "health": ("grafana.dashboard.read", "cloudwatch.alarm.read"),
    "design": ("miro.board.read", "figma.file.read"),
}
START = ToolRef(tool_id="test.launch.export", version=1)
POLL = ToolRef(tool_id="test.launch.export.status", version=1)
POST = ToolRef(tool_id="jira.comment.create", version=1)
VERIFY = ToolRef(tool_id="jira.comments.read", version=1)
JOB_RESOURCE = "test-launch-packet"
WORK_ID = "alpen-partner-launch-stress"
ISSUE_ID = "100"


class ExportInput(Contract):
    resource_id: str
    revision: str


class JobHandle(Contract):
    resource_id: str
    job_id: str


class JobStatus(JobHandle):
    status: str
    packet_revision: str | None = None


def run_alpen_partner_launch(connection_factory, tmp_path, tenant, instant, *, drift_at=None):
    actor = principal(tenant)
    label = AccessLabel(tenant_id=tenant)
    clock = FrozenClock(instant)
    deadline = instant + timedelta(minutes=15)
    model = Script([])
    state = {name: deepcopy(case.payload) for name, case in RECORDS.items()}
    review_at = instant + timedelta(hours=1)
    calendar = state["calendar.event.read"]
    calendar["start"]["dateTime"] = review_at.isoformat()
    calendar["end"] = {"dateTime": (review_at + timedelta(minutes=30)).isoformat()}
    cloud = CloudWatch(state)
    state["ramp.transaction.read"] = 429
    parallel_names = {
        "calendar.event.read",
        "notion.page.read",
        "ramp.transaction.read",
        "grafana.dashboard.read",
    }
    overlapped = set()
    barrier = Barrier(len(parallel_names))

    def before_provider(name):
        if name in parallel_names and name not in overlapped:
            overlapped.add(name)
            barrier.wait(timeout=5)

    export = {"status": "pending", "started": [], "polls": []}

    def resources(context, args):
        assert args.resource_id == JOB_RESOURCE
        return (
            ToolResource(
                connection_id=context.connection.connection_id,
                resource_id=JOB_RESOURCE,
                role="input",
                label=label,
            ),
        )

    def start(context, args):
        context.check_dispatch()
        export["started"].append(args.revision)
        return JobHandle(resource_id=args.resource_id, job_id="packet-export-42")

    def poll(context, args):
        context.check_dispatch()
        assert args.job_id == "packet-export-42"
        export["polls"].append(args.job_id)
        return JobStatus(
            resource_id=args.resource_id,
            job_id=args.job_id,
            status=export["status"],
            packet_revision=export["started"][0] if export["status"] == "completed" else None,
        )

    job = ToolConnection(
        connection_id="approved-packet-export",
        tenant_id=tenant,
        provider="test",
        actor_id="packet-builder",
        generation=1,
    )
    jira_account = ToolConnection(
        connection_id="jira-launch",
        tenant_id=tenant,
        provider="jira",
        actor_id="issue-publisher",
        generation=1,
    )
    with serve(state, before_provider) as (url, calls), company(tmp_path) as (jira, jira_url):
        providers = {name: installed(name, url, cloud, tenant=tenant) for name in RECORDS}
        post_verify = {
            binding.ref: binding
            for binding in jira_bindings(
                jira_account.connection_id,
                OperationalHttpClient(
                    base_url=jira_url,
                    credential=SourceRuntimeCredentialV1(secret=SecretStr("jira-sim")),
                ),
                {ISSUE_ID: label},
            )
            if binding.ref in (POST, VERIFY)
        }
        bindings = (
            *(binding for _, binding, _ in providers.values()),
            ToolBinding(
                START,
                "Start an export of the approved revision",
                "read",
                job.connection_id,
                ExportInput,
                JobHandle,
                resources,
                start,
            ),
            ToolBinding(
                POLL,
                "Read the exact scoped export status",
                "read",
                job.connection_id,
                JobHandle,
                JobStatus,
                resources,
                poll,
            ),
            *post_verify.values(),
        )
        scope = {binding.ref: resource_id for _, binding, resource_id in providers.values()}
        scope.update({START: JOB_RESOURCE, POLL: JOB_RESOURCE, POST: ISSUE_ID, VERIFY: ISSUE_ID})
        checks = {
            name: CompletionCheck(
                key=name,
                description=f"Read the scoped {name} result",
                tool=binding.ref,
                resource_ids=frozenset({resource_id}),
                pointer="/complete",
                equals_json="true",
            )
            for name, (_, binding, resource_id) in providers.items()
        }
        result_checks = (
            *checks.values(),
            CompletionCheck(
                key="packet-ready",
                description="The exact job completed",
                tool=POLL,
                pointer="/status",
                equals_json='"completed"',
            ),
            CompletionCheck(
                key="handoff-verified",
                description="Independently read back the exact Jira comment",
                tool=VERIFY,
                pointer="/verified",
                equals_json="true",
            ),
        )
        refs_by_step = {
            key: tuple(providers[name][1].ref for name in names) for key, names in GROUPS.items()
        }
        refs_by_step.update(
            {"launch": (START,), "await": (POLL,), "publish": (POST,), "verify": (VERIFY,)}
        )
        order = (
            "folder",
            "launch",
            "communications",
            "documents",
            "finance",
            "health",
            "design",
            "await",
            "publish",
            "verify",
        )
        edges = {
            "launch": ("folder",),
            "await": ("launch",),
            "publish": (
                "folder",
                "communications",
                "documents",
                "finance",
                "health",
                "design",
                "await",
            ),
            "verify": ("publish",),
        }
        transfers = (
            (
                "folder",
                providers["drive.file.read"][1].ref,
                "launch",
                START,
                "/record/headRevisionId",
                "/revision",
            ),
            ("launch", START, "await", POLL, "/job_id", "/job_id"),
            ("launch", START, "await", POLL, "/resource_id", "/resource_id"),
            ("publish", POST, "verify", VERIFY, "/native_id", "/comment_id"),
            ("publish", POST, "verify", VERIFY, "/text", "/expected_text"),
        )
        req = WorkRequest(
            command_id=WORK_ID,
            outcome="Verify the partner launch inputs and publish one approved launch decision.",
            checks=result_checks,
            tools=tuple(scope),
            resource_ids=frozenset(scope.values()),
            deadline=deadline,
            max_tool_calls=44 if drift_at else 35,
            max_model_calls=38,
            step_bindings=tuple(
                DraftBoundStep(
                    key=key,
                    local_step_key=key,
                    draft_evidence_id="alpen-controlled-scenario",
                    draft_digest="f" * 64,
                    tools=refs_by_step[key],
                )
                for key in order
            ),
            step_requirements=tuple(
                StepRequirement(
                    step_key=key,
                    depends_on=edges.get(key, ()),
                    readiness_checks=GROUPS.get(key, ())
                    + (("packet-ready",) if key == "await" else ()),
                )
                for key in order
            ),
            handoffs=tuple(
                ArgumentHandoff(
                    source_step=a,
                    source_tool=b,
                    target_step=c,
                    target_tool=d,
                    output_pointer=e,
                    argument_pointer=f,
                )
                for a, b, c, d, e, f in transfers
            ),
            decision_requirements=(
                DecisionRequirement(
                    key="approve-hold",
                    question="Approve this exact launch decision for the internal Jira issue?",
                    basis_steps=(
                        "folder",
                        "communications",
                        "documents",
                        "finance",
                        "health",
                        "design",
                        "await",
                    ),
                    guarded_steps=("publish",),
                    expires_at=deadline,
                ),
            ),
        )

        def construct():
            host = CompanyWorkInstallation(
                connection_factory,
                tenant_id=tenant,
                model=model,
                clock=clock,
                workspaces={"local": (tmp_path, label)},
                authority=lambda *_: None,
                references=NativeSlotResolver(candidates=lambda _: (), current=lambda *_: False),
                reference_authorized=lambda *_: False,
                authorize_binding=lambda *_: False,
                can_manage=lambda who, target: who == actor and target == tenant,
                deferred_jobs=(DeferredJobRoute(START, POLL),),
                modules=(lambda *_: bindings,),
            )
            runtime = compose_runtime(
                connection_factory, NoSemanticCalls(), clock=clock, company_work_installation=host
            )
            host.work.authorize = lambda who, submitted: who == actor and submitted == req
            return host, runtime

        host, _ = construct()
        manager = host.authority
        for conn in (*(connection for connection, _, _ in providers.values()), job, jira_account):
            manager.put_connection(actor, conn)
        for binding in bindings:
            manager.put_grant(
                actor,
                ToolGrant(
                    grant_id=binding.ref.tool_id,
                    issuer_id=str(actor.principal_id),
                    principal_id=actor.principal_id,
                    tenant_id=tenant,
                    tool=binding.ref,
                    connection_id=binding.connection_id,
                    connection_generation=1,
                    effect=binding.effect,
                    resource_ids=frozenset({scope[binding.ref]}),
                    valid_until=deadline,
                ),
                expected=None,
            )
        app = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
        link = f"/work/{WORK_ID}"
        # Full native requests are assembled and submitted by the trusted host.
        host.work.submit(actor, req)
        assert http(app, "GET", link)[0] == 200
        worker = host.worker(principal=lambda *_: actor)

        def read():
            code, payload = http(app, "GET", link)
            assert code == 200, payload
            return payload["work"]

        def tick(decision):
            model.decisions = iter([decision])
            worker.run_once(limit=1)
            return read()

        def plan(version, reason, publish):
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=version,
                    reason=reason,
                    steps=tuple(
                        WorkPlanStep(
                            key=key,
                            action=publish if key == "publish" else key.capitalize(),
                            depends_on=edges.get(key, ()),
                        )
                        for key in order
                    ),
                    completion_keys=tuple(check.key for check in result_checks),
                ),
            )

        def input_ref(command, origin, target):
            return InvocationInputReference(
                source_command_id=command, output_pointer=origin, target_pointer=target
            )

        def invocation(tool, command, **args):
            return ToolInvocation(
                tool=tool, command_id=command, arguments_json=canonical_json(args)
            )

        def operation(step, tool, command, *, references=(), **args):
            return WorkDecision(
                kind="invoke",
                step_key=step,
                invocation=invocation(tool, command, **args),
                input_references=references,
            )

        def account_read(group, name, command=None):
            _, binding, target = providers[name]
            return operation(group, binding.ref, command or name, resource_id=target)

        def wait():
            return WorkDecision(
                kind="wait",
                step_key="await",
                wait=WorkWait(
                    key="wait-for-packet",
                    reason="external_event",
                    question="Wait for packet export",
                    expires_at=deadline,
                    originating_action_id=operation_id(WORK_ID, "export"),
                ),
            )

        tick(
            plan(
                1, "Gather independent gate evidence while the packet builds.", "Publish readiness"
            )
        )
        rejected = tick(
            operation("publish", POST, "too-early", resource_id=ISSUE_ID, text="Premature publish")
        )
        assert not jira["writes"] and "folder" in rejected["messages"][-1]
        tick(account_read("folder", "drive.file.read"))
        tick(
            operation(
                "launch",
                START,
                "export",
                resource_id=JOB_RESOURCE,
                references=(input_ref("drive.file.read", "/record/headRevisionId", "/revision"),),
            )
        )
        assert export["started"] == ["rev-7"]
        if not drift_at:
            early_wait = tick(wait())
            assert early_wait["status"] == "running"
            assert early_wait["deferred_waits"]["await"]["originating_action_id"] == operation_id(
                WORK_ID, "export"
            )
            host, _ = construct()
            app = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
            worker = host.worker(principal=lambda *_: actor)
            blocked = tick(
                operation(
                    "publish",
                    POST,
                    "while-export-pending",
                    resource_id=ISSUE_ID,
                    text="Premature publish",
                )
            )
            assert "only independent steps" in blocked["messages"][-1]
            assert "await" in blocked["messages"][-1]
            assert not jira["writes"]
        rapid = (
            ("communications", "calendar.event.read"),
            ("documents", "notion.page.read"),
            ("finance", "ramp.transaction.read"),
            ("health", "grafana.dashboard.read"),
        )
        branches = tuple(
            ParallelRead(step_key=group, invocation=account_read(group, name).invocation)
            for group, name in rapid
        )
        partial = tick(WorkDecision(kind="invoke_parallel", parallel_reads=branches))
        assert overlapped == parallel_names
        assert any(result["status"] == "rejected" for result in partial["results"])
        assert export["status"] == "pending"
        assert export["polls"] == ([] if drift_at else ["packet-export-42"])

        state["ramp.transaction.read"] = deepcopy(RECORDS["ramp.transaction.read"].payload)
        tick(account_read("finance", "ramp.transaction.read", command="retry-rate-limited-ramp"))
        for key, names in GROUPS.items():
            for name in names:
                if key != "folder" and name not in parallel_names:
                    tick(account_read(key, name))
        assert len({name for name, *_ in calls}) == 19 and cloud.calls
        assert all(
            sum(row[0] == name for row in calls) == (2 if name == "ramp.transaction.read" else 1)
            for name in parallel_names
        )
        if drift_at:
            assert tick(wait())["status"] == "waiting"
            worker.run_once(limit=1)
        else:
            assert read()["status"] == "waiting"
            contacts = len(model.contexts)
            assert not worker.run_once(limit=1)
            assert len(model.contexts) == contacts
        assert export["polls"] == ["packet-export-42"] and read()["status"] == "waiting"

        state["cloudwatch.alarm.read"]["StateValue"] = "ALARM"
        steer = {
            "command_id": "requester-updates-prod-gate",
            "kind": "steer",
            "expected_version": read()["version"],
            "message": "The production alarm changed. Refresh it and publish a hold with the export revision.",
        }
        code, steered = http(app, "POST", link + "/control", steer)
        assert code == 200, steered
        assert read()["plan_needs_revision"] and not jira["writes"]
        host, _ = construct()
        app = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
        worker = host.worker(principal=lambda *_: actor)
        tick(
            plan(
                2,
                "Requester redirected the handoff after the production alarm changed.",
                "Publish an internal hold",
            )
        )
        revised = tick(account_read("health", "cloudwatch.alarm.read", "refresh-prod-alarm"))
        assert len(revised["plan_history"]) == 2
        alarm_now = json.loads(revised["results"][-1]["data_json"])["record"]["StateValue"]
        assert alarm_now == "ALARM"
        tick(
            plan(
                3,
                f"CloudWatch returned {alarm_now}. Change the launch decision to hold.",
                "Publish an internal hold",
            )
        )
        tick(wait())
        worker.run_once(limit=1)
        assert len(export["polls"]) == 1 and read()["status"] == "waiting"
        export["status"] = "completed"
        clock._instant += timedelta(seconds=31)

        def publish_when_ready():
            complete_packet = host.work.read(actor, WORK_ID)
            values = {
                result.tool.tool_id: json.loads(result.data_json)
                for result in complete_packet.results
                if result.status == "completed"
            }
            alarm = values[providers["cloudwatch.alarm.read"][1].ref.tool_id]["record"][
                "StateValue"
            ]
            envelope = values[providers["docusign.envelope.read"][1].ref.tool_id]["record"][
                "status"
            ]
            reserve = values[providers["sheets.range.read"][1].ref.tool_id]["record"]["values"][0][
                1
            ]
            packet = values[POLL.tool_id]["packet_revision"]
            yield operation(
                "publish",
                POST,
                "publish-hold",
                resource_id=ISSUE_ID,
                text=f"Hold partner launch. Production alarm {alarm}. Packet {packet}. Envelope {envelope}. Reserve {reserve}.",
            )

        model.decisions = publish_when_ready()
        worker.run_once(limit=1)
        requested = read()
        text = "Hold partner launch. Production alarm ALARM. Packet rev-7. Envelope completed. Reserve 1200."
        assert export["polls"] == ["packet-export-42", "packet-export-42"]
        assert requested["status"] == "waiting" and not jira["writes"]
        decision = requested["wait"]["decision"]
        assert json.loads(decision["action"]["arguments_json"]) == {
            "resource_id": ISSUE_ID,
            "text": text,
        }
        assert operation_id(WORK_ID, "refresh-prod-alarm") in decision["result_commands"]
        assert operation_id(WORK_ID, "cloudwatch.alarm.read") not in decision["result_commands"]
        old_basis = decision["basis_digest"]
        calendar_check = next(
            json.loads(row["data_json"])["record"]["start"]["dateTime"]
            for row in requested["results"]
            if row["tool"] == providers["calendar.event.read"][1].ref.model_dump()
        )
        revised_review = {
            "command_id": "requester-reviews-draft",
            "kind": "reply",
            "expected_version": requested["version"],
            "wait_key": requested["wait"]["key"],
            "message": "Include the saved calendar time in the exact hold update.",
            "decision": {"choice": "revise", "basis_digest": old_basis},
        }
        assert http(app, "POST", link + "/control", revised_review)[0] == 200
        assert read()["plan_needs_revision"] and not jira["writes"]
        tick(
            plan(
                4,
                "Reviewer wants the confirmed calendar time in the handoff.",
                "Publish the hold and review time",
            )
        )
        text += f" Review {calendar_check}."
        requested = tick(
            operation("publish", POST, "publish-reviewed-hold", resource_id=ISSUE_ID, text=text)
        )
        decision = requested["wait"]["decision"]
        assert decision["basis_digest"] != old_basis and not jira["writes"]
        assert json.loads(decision["action"]["arguments_json"])["text"] == text
        control = {
            "kind": "reply",
            "expected_version": requested["version"],
            "wait_key": requested["wait"]["key"],
        }
        code, _ = http(
            app,
            "POST",
            link + "/control",
            dict(
                control,
                command_id="refuse-stale",
                decision={"choice": "approve", "basis_digest": old_basis},
            ),
        )
        assert code == 409 and not jira["writes"]
        if drift_at == "before_approval":
            state["cloudwatch.alarm.read"]["StateValue"] = "OK"
        code, _ = http(
            app,
            "POST",
            link + "/control",
            dict(
                control,
                command_id="approve-exact",
                decision={"choice": "approve", "basis_digest": decision["basis_digest"]},
            ),
        )
        assert code == 200
        assert datetime.fromisoformat(calendar_check) > clock.now()
        if drift_at == "before_dispatch":
            state["cloudwatch.alarm.read"]["StateValue"] = "OK"
        worker.run_once(limit=1)
        published_command = "publish-reviewed-hold"
        current_alarm_command = "refresh-prod-alarm"
        if drift_at:
            stopped = read()
            assert not jira["writes"], "The approved alarm claim is no longer current"
            assert stopped["pending"] is None
            assert operation_id(WORK_ID, current_alarm_command) in stopped["invalidated_commands"]
            assert stopped["plan_needs_revision"] and stopped["tool_calls"] <= req.max_tool_calls
            assert stopped["tool_calls"] > requested["tool_calls"]
            tick(plan(5, "The alarm changed after the first draft.", "Update the Jira decision"))
            current_alarm_command = "read-alarm-after-drift"
            observed = tick(account_read("health", "cloudwatch.alarm.read", current_alarm_command))
            alarm = json.loads(observed["results"][-1]["data_json"])["record"]["StateValue"]
            assert alarm == "OK"
            published_command = "publish-current-decision"
            text = f"Production alarm {alarm}. Launch remains pending review at {calendar_check}."
            current = tick(
                operation("publish", POST, published_command, resource_id=ISSUE_ID, text=text)
            )
            current_decision = current["wait"]["decision"]
            assert current_decision["basis_digest"] != decision["basis_digest"]
            current_commands = current_decision["result_commands"]
            assert operation_id(WORK_ID, current_alarm_command) in current_commands
            assert operation_id(WORK_ID, "refresh-prod-alarm") not in current_commands
            code, _ = http(
                app,
                "POST",
                link + "/control",
                {
                    "kind": "reply",
                    "expected_version": current["version"],
                    "wait_key": current["wait"]["key"],
                    "command_id": "approve-current-decision",
                    "decision": {
                        "choice": "approve",
                        "basis_digest": current_decision["basis_digest"],
                    },
                },
            )
            assert code == 200 and not jira["writes"]
            worker.run_once(limit=1)
        asserted = tick(
            operation(
                "verify",
                VERIFY,
                "read-saved-hold",
                resource_id=ISSUE_ID,
                references=(
                    input_ref(published_command, "/native_id", "/comment_id"),
                    input_ref(published_command, "/text", "/expected_text"),
                ),
            )
        )
        commands = tuple(
            "retry-rate-limited-ramp"
            if name == "ramp.transaction.read"
            else current_alarm_command
            if name == "cloudwatch.alarm.read"
            else name
            for name in RECORDS
        )
        job_result = next(
            row["command_id"]
            for row in reversed(asserted["results"])
            if row["tool"] == POLL.model_dump()
            and json.loads(row["data_json"])["status"] == "completed"
        )
        # Work model decisions name the local commands. The native automatic poll ID is already scoped.
        final = host.work.read(actor, WORK_ID)
        tick(
            WorkDecision(
                kind="complete",
                evidence_commands=(
                    *commands,
                    job_result,
                    "read-saved-hold",
                ),
            )
        )
        cold_host, runtime = construct()
        cold = ProductWorkHttpApp(cold_host.work, authenticate=lambda _: actor)
        code, body = http(cold, "GET", link)
        assert code == 200 and body["work"]["status"] == "completed", body
        assert len(body["work"]["plan_history"]) == (5 if drift_at else 4)
        assert final.request.command_id == body["work"]["request"]["command_id"]
        assert len(jira["writes"]) == 1 and plaintext(jira["comments"][ISSUE_ID][0]["body"]) == text
        assert len(cloud.calls) == (5 if drift_at else 3)
        choices = [receipt["choice"] for receipt in body["work"]["decision_receipts"]]
        assert choices == (["revise", "approve", "approve"] if drift_at else ["revise", "approve"])
        assert (
            len(
                {
                    row["tool"]["tool_id"]
                    for row in body["work"]["results"]
                    if row["status"] == "completed"
                }
            )
            >= 23
        )
        if output := os.environ.get("FYRALIS_ALPEN_STRESS_PROOF"):
            Path(output).write_text(
                json.dumps(
                    {
                        "original_work_path": link,
                        "catalog_operations": sorted(RECORDS),
                        "parallel_reads": sorted(overlapped),
                        "export_polls": export["polls"],
                        "jira_publication": text,
                        "jira_writes": len(jira["writes"]),
                        "projection": body["work"],
                        "physical_model_contacts": 0,
                    },
                    indent=2,
                )
                + "\n"
            )

        return runtime, cold_host, actor


def test_alpen_partner_launch_composes_twenty_operations_through_work(
    connection_factory, tmp_path, tenant, instant
):
    run_alpen_partner_launch(connection_factory, tmp_path, tenant, instant)


@pytest.mark.parametrize("drift_at", ["before_approval", "before_dispatch"])
def test_alpen_partner_launch_replaces_stale_approved_claim(
    connection_factory, tmp_path, tenant, instant, drift_at
):
    run_alpen_partner_launch(connection_factory, tmp_path, tenant, instant, drift_at=drift_at)
