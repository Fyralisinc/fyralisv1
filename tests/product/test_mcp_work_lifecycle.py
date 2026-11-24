"""Exercise newly installed MCP tools through signed Ask, Work and Goal routes."""

import asyncio
import json
import os
from concurrent.futures import Future
from contextlib import AsyncExitStack, contextmanager
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

from mcp.client._memory import InMemoryTransport
from mcp.client.session import ClientSession
from mcp.server.mcpserver import MCPServer

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.app.work_deferred import DeferredJobRoute
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.connectors.operations.mcp import (
    McpOperation,
    McpReadInstallation,
    McpSessionTransport,
    mcp_bindings,
    mcp_installation_ref,
    mcp_read_bindings,
    mcp_resource_id,
)
from fyralis.execution import (
    CompanyReferenceCandidate,
    GroundedReference,
    ParallelRead,
    WorkDecision,
    WorkWait,
)
from fyralis.execution.contracts import InvocationInputReference, WorkPlan, WorkPlanStep
from fyralis.execution.preparation import NativeSlotResolver, PreparationAuthority
from fyralis.execution.runner import operation_id
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import AccessLabel, Contract, FrozenClock, RunId
from fyralis.objects import ObjectKind, ObjectPublicationFence
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    AuthorityBinding,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import (
    ToolConnection,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
    canonical_json,
)
from fyralis.tools.authority import PostgresToolAuthority
from tests.product.test_goal_work_recovery_journey import ASK, BrowserRoutes
from tests.retrieval.conftest import commit_evidence, principal, register_object

ACCOUNTS = ("north-ledger", "south-ledger")
RECORD = "100"
REFERENCE = ToolRef(tool_id="ledger.lookup", version=1)
READS = {account: mcp_installation_ref(account, REFERENCE) for account in ACCOUNTS}
RESOURCES = {account: mcp_resource_id(account, RECORD) for account in ACCOUNTS}
BASELINE = "Read both current ledgers for record 100. North may require a second page."
READ_OUTCOME = "Verify current ledger amounts for record 100 in North and South."
AMOUNTS = {ACCOUNTS[0]: 17, ACCOUNTS[1]: 25}
FULL_OUTCOME = (
    "Publish both verified ledger amounts and independently verify the exported snapshot."
)
APPROVAL = "mcp-ledger-exact-approval"
PRIMARY = ACCOUNTS[0]
SUBMIT, VERIFY, START, POLL = DEFINITIONS = tuple(
    ToolRef(tool_id="ledger." + name, version=1)
    for name in ("publish", "verify", "start_export", "export_status")
)
PUBLISH, VERIFY_SAVED, START_EXPORT, POLL_EXPORT = EFFECTS = tuple(
    mcp_installation_ref(PRIMARY, r) for r in DEFINITIONS
)


class LedgerPage(Contract):
    record_id: str
    complete: bool
    amount: int
    next_cursor: str | None = None


class PublicationInput(Contract):
    resource_id: str
    north: int
    south: int
    expected_revision: int


class SavedLedger(Contract):
    resource_id: str
    north: int
    south: int
    revision: int
    verified: bool


class ExportInput(Contract):
    resource_id: str
    revision: int


class JobHandle(Contract):
    resource_id: str
    job_id: str


class ExportStatus(JobHandle):
    status: str
    verified: bool


def ledger_server(account, calls, lifecycle=None):
    server = MCPServer(account)

    @server.tool()
    async def ledger_lookup(record_id: str, cursor: str | None = None) -> LedgerPage:
        calls.append((account, record_id, cursor))
        assert record_id == RECORD
        if lifecycle is not None and cursor is None and account not in lifecycle["started"]:
            require_parallel = lifecycle.get("require_parallel", True)
            if require_parallel and not lifecycle["started"]:
                lifecycle["barrier"] = asyncio.Event()
            lifecycle["started"].add(account)
            if require_parallel:
                if len(lifecycle["started"]) == 2:
                    lifecycle["concurrent"] = True
                    lifecycle["barrier"].set()
                await asyncio.wait_for(lifecycle["barrier"].wait(), timeout=3)
            if account != PRIMARY:
                raise RuntimeError("Simulated transient read failure")
        if account == ACCOUNTS[0] and cursor is None:
            return LedgerPage(record_id=record_id, complete=False, amount=0, next_cursor="later")
        return LedgerPage(record_id=record_id, complete=True, amount=AMOUNTS[account])

    if lifecycle is None or account != PRIMARY:
        return server

    @server.tool()
    def publish(resource_id: str, north: int, south: int, expected_revision: int) -> SavedLedger:
        calls.append(("publish", resource_id, expected_revision))
        assert (
            resource_id == RESOURCES[PRIMARY]
            and expected_revision == 1
            and lifecycle["saved"] is None
        )
        lifecycle["saved"] = SavedLedger(
            resource_id=resource_id,
            north=north,
            south=south,
            revision=expected_revision + 1,
            verified=False,
        )
        return lifecycle["saved"]

    @server.tool()
    def verify(resource_id: str, north: int, south: int, expected_revision: int) -> SavedLedger:
        calls.append(("verify", resource_id, expected_revision))
        saved = lifecycle["saved"]
        assert (
            saved is not None
            and resource_id == saved.resource_id
            and expected_revision == saved.revision
        )
        return saved.model_copy(update={"verified": (north, south) == (saved.north, saved.south)})

    @server.tool()
    def start_export(resource_id: str, revision: int) -> JobHandle:
        calls.append(("export", resource_id, revision))
        assert lifecycle["saved"].revision == revision and lifecycle["job"] is None
        lifecycle["job"] = JobHandle(resource_id=resource_id, job_id="export-100-revision-2")
        return lifecycle["job"]

    @server.tool()
    def export_status(resource_id: str, job_id: str) -> ExportStatus:
        calls.append(("poll", resource_id, job_id))
        assert lifecycle["job"] == JobHandle(resource_id=resource_id, job_id=job_id)
        return ExportStatus(
            resource_id=resource_id,
            job_id=job_id,
            status="completed" if lifecycle["ready"] else "pending",
            verified=lifecycle["ready"],
        )

    return server


@contextmanager
def mcp_sessions(servers):
    ready = Future()

    async def run():
        loop, stop = asyncio.get_running_loop(), asyncio.Event()
        async with AsyncExitStack() as stack:
            transports = {}
            for account, server in servers.items():
                streams = await stack.enter_async_context(InMemoryTransport(server))
                session = await stack.enter_async_context(ClientSession(*streams))
                await session.initialize()
                transports[account] = McpSessionTransport(session, loop)
            ready.set_result((transports, lambda: loop.call_soon_threadsafe(stop.set)))
            await stop.wait()

    def start():
        try:
            asyncio.run(run())
        except BaseException as error:
            if not ready.done():
                ready.set_exception(error)
            else:
                raise

    worker = Thread(target=start, daemon=True)
    worker.start()
    transports, stop = ready.result(timeout=10)
    try:
        yield transports
    finally:
        stop()
        worker.join(timeout=10)
        assert not worker.is_alive()


def operations(transports, tenant, lifecycle=None):
    def digest(schema):
        return sha256(canonical_json(schema).encode()).hexdigest()

    server_tools = {tool["name"]: tool for tool in transports[PRIMARY].list_tools()}
    remote = server_tools["ledger_lookup"]
    approved = McpReadInstallation(
        definition=REFERENCE,
        remote_name="ledger_lookup",
        description="Read one approved ledger page",
        input_schema_sha256=digest(remote["inputSchema"]),
        output_schema_sha256=digest(remote["outputSchema"]),
        resource_argument="record_id",
        resource_labels={RECORD: frozenset()},
    )
    reads = tuple(
        binding
        for account in ACCOUNTS
        for binding in mcp_read_bindings(
            connection(tenant, account), transports[account], (approved,)
        )
    )
    if lifecycle is None:
        return reads

    class LosePublishResponse:
        def list_tools(self):
            return transports[PRIMARY].list_tools()

        def call(self, name, arguments):
            response = transports[PRIMARY].call(name, arguments)
            if name == "publish" and not lifecycle["lost"]:
                lifecycle["lost"] = True
                raise TimeoutError("Simulated lost MCP response after commit")
            return response

    def resources(role):
        def resolve(context, arguments):
            return (
                ToolResource(
                    connection_id=context.connection.connection_id,
                    resource_id=arguments.resource_id,
                    role=role,
                    label=AccessLabel(tenant_id=tenant),
                ),
            )

        return resolve

    def recover_saved(transport, context, arguments):
        context.check_dispatch()
        payload = arguments.model_dump(mode="json")
        payload["expected_revision"] += 1
        verified = SavedLedger.model_validate_json(
            canonical_json(transport.call("verify", payload)["structuredContent"])
        )
        return verified if verified.verified else None

    def recover_job(transport, context, arguments):
        context.check_dispatch()
        if context.acknowledgment_json is None:
            return None
        job = JobHandle.model_validate_json(context.acknowledgment_json)
        checked = ExportStatus.model_validate_json(
            canonical_json(
                transport.call("export_status", job.model_dump(mode="json"))["structuredContent"]
            )
        )
        return (
            job
            if checked.job_id == job.job_id and checked.resource_id == arguments.resource_id
            else None
        )

    installed = tuple(
        McpOperation(
            ref=ref,
            remote_name=name,
            description="Read or update the exact approved ledger record with " + name,
            effect="write" if confirm else "read",
            input_type=shape,
            output_type=output,
            input_schema_sha256=digest(server_tools[name]["inputSchema"]),
            resolve=resources("target" if confirm else "input"),
            acknowledgment=canonical_json if confirm else None,
            confirm=confirm,
        )
        for ref, name, shape, output, confirm in (
            (SUBMIT, "publish", PublicationInput, SavedLedger, recover_saved),
            (VERIFY, "verify", PublicationInput, SavedLedger, None),
            (START, "start_export", ExportInput, JobHandle, recover_job),
            (POLL, "export_status", JobHandle, ExportStatus, None),
        )
    )
    return (
        *reads,
        *mcp_bindings(
            PRIMARY, LosePublishResponse(), installed, account=connection(tenant, PRIMARY)
        ),
    )


def connection(tenant, account):
    return ToolConnection(
        connection_id=account, tenant_id=tenant, provider="mcp", actor_id=account, generation=1
    )


class LedgerModel:
    full = False
    outcome = READ_OUTCOME

    def __init__(self):
        self.offer_seen = False

    @property
    def tool_accounts(self):
        return {ref: key for key, ref in READS.items()} | (
            {ref: PRIMARY for ref in EFFECTS} if self.full else {}
        )

    @property
    def profiles(self):
        reads = tuple(
            TrustedVerificationProfile(
                profile_id=account,
                tool=ref,
                pointer="/complete",
                semantics="Read the complete account-scoped ledger.",
            )
            for account, ref in READS.items()
        )
        return reads + tuple(
            TrustedVerificationProfile(
                profile_id=key,
                tool=ref,
                pointer="/verified",
                semantics="Verify the exact saved ledger and export revision.",
            )
            for key, ref in (("saved-ledger", VERIFY_SAVED), ("ledger-export", POLL_EXPORT))
            if self.full
        )

    def deliberate(self, turn):
        if turn.question_user_message == ASK and turn.goal_assessment_context is None:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(AnswerSegment(text="I will check both ledgers.", factual=False),),
                        coverage_statement="Controlled product delegation.",
                        message_interpretation=MessageInterpretation(
                            work_outcome=self.outcome,
                            work_passage=ASK,
                            work_kind="execute",
                            complete_goal=True,
                        ),
                    ),
                )
            )
        visible = turn.context.visible_evidence
        baseline = next(item for item in visible if item.content == BASELINE)
        originals, verified = {}, {}
        for item in visible:
            if not any(ref.tool_id in item.content for ref in self.tool_accounts):
                continue
            payload = json.loads(item.content).get("result", {})
            if not payload.get("data_json"):
                continue
            data = json.loads(payload["data_json"])
            if data.get("complete") is True:
                originals[payload["resources"][0]["connection_id"]] = (item.handle, data["amount"])
            if (
                self.full
                and data.get("verified")
                and payload["tool"]
                in (
                    VERIFY_SAVED.model_dump(),
                    POLL_EXPORT.model_dump(),
                )
            ):
                verified[payload["tool"]["tool_id"]] = item.handle
        achieved = {account: value for account, (_, value) in originals.items()} == AMOUNTS
        achieved = achieved and (not self.full or len(verified) == 2)
        basis = (
            (*tuple(handle for handle, _ in originals.values()), *verified.values())
            if achieved
            else (baseline.handle,)
        )
        summary = (
            (
                "Both ledgers, the saved publication, and its deferred export independently verified."
                if self.full
                else "Both current ledger amounts independently verified."
            )
            if achieved
            else BASELINE
        )
        gap, recommendation = None, None
        if turn.goal_next_context is not None:
            offered = turn.goal_next_context.operations.tools
            assert {
                ToolRef(tool_id=t.tool_id, version=t.version): t.connection_id for t in offered
            } == self.tool_accounts
            assert all(t.resource_ids == (RESOURCES[t.connection_id],) for t in offered)
            self.offer_seen = True
            recommendation = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextAction(
                    statement=self.outcome,
                    intended_effect=self.outcome,
                    rationale="The two accounts give independent current ledger amounts.",
                    constraints="Use only the two installed account scopes and exact approval for publication.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=basis,
                    expectation=GoalExpectationDraft(
                        parent_effect=self.outcome, observation_basis=self.outcome
                    ),
                ),
            )
        elif turn.allow_goal_gap:
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Ledger comparison", position=summary, basis_evidence=basis
                ),
                achievement=GoalAchievementAssessment(
                    status="achieved" if achieved else "not_achieved",
                    rationale=summary,
                    basis_evidence=basis,
                ),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(AnswerSegment(text=summary, factual=True, citation_handles=basis),),
                    coverage_statement="Read both scoped operational originals.",
                    goal_gap=gap,
                    goal_next=recommendation,
                ),
            )
        )

    def propose(self, request):
        assert {tool.tool: tool.connection_id for tool in request.tools} == self.tool_accounts
        assert {
            ref.connection_id: ref.native_id for ref in request.resource_references
        } == RESOURCES
        steps, slots, checks, rules, coverage = [], [], [], [], []
        arguments = []
        for account, ref in READS.items():
            key = account.split("-")[0]
            tool = ref.model_dump(mode="json")
            steps.append({"key": key, "action": f"Read complete {key} ledger", "tools": [tool]})
            slots.append({"key": key, "type": "reference", "reference_kind": "ledger_record"})
            arguments.append(
                {
                    "target_step": key,
                    "target_tool": tool,
                    "argument_pointer": "/record_id",
                    "source": {"kind": "slot", "slot": key, "field": "native_id"},
                }
            )
            checks.append(
                {
                    "key": key,
                    "description": f"Complete ledger page in {key}",
                    "tool": tool,
                    "pointer": "/complete",
                    "expected": {"kind": "literal", "value": True},
                    "resources": [{"slot": key}],
                }
            )
            rules.append(
                {
                    "key": key,
                    "description": f"Verify {key} ledger",
                    "enforcement": "check",
                    "target": key,
                    "explanation": "Check completeness on the installed account.",
                }
            )
            coverage.append({"rule_key": key, "check_key": key, "profile_id": account})
        draft = WorkflowDraft.model_validate_json(
            canonical_json(
                {
                    "draft_id": request.draft_id,
                    "name": "Compare account-bound ledgers",
                    "provider_object_id": request.provider_object_id,
                    "outcome": {
                        "description": request.instruction,
                        "outputs": ["Two verified ledger reads"],
                    },
                    "context": {
                        "applicability": ["Current scoped ledgers"],
                        "sources": [
                            {
                                "reference": request.draft_id,
                                "kind": "instruction",
                                "passage": request.instruction,
                            },
                        ],
                    },
                    "method": {"steps": steps, "rules": rules},
                    "checks": {"coverage": coverage},
                    "limits": {
                        "scope": "The two installed ledger records",
                        "effects": ["read"],
                        "stop_conditions": ["Current access is unavailable."],
                    },
                    "preparation": {
                        "slots": slots,
                        "resources": [{"slot": row["key"]} for row in steps],
                        "slot_arguments": arguments,
                        "checks": checks,
                    },
                }
            )
        )
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=draft,
            explanation="Use account-specific installed operations.",
            values={account.split("-")[0]: resource for account, resource in RESOURCES.items()},
        )

    def next(self, context):
        frame = context.frame
        steps = {binding.local_step_key: binding.key for binding in frame.request.step_bindings}
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason=READ_OUTCOME,
                    steps=tuple(
                        WorkPlanStep(key=step, action=f"Check {key}") for key, step in steps.items()
                    ),
                    completion_keys=tuple(check.key for check in frame.request.checks),
                ),
            )
        found = []
        for account, ref in READS.items():
            previous = [r for r in frame.results if r.tool == ref and r.status == "completed"]
            if previous and json.loads(previous[-1].data_json)["complete"]:
                found.append(previous[-1].command_id)
                continue
            cursor = json.loads(previous[-1].data_json)["next_cursor"] if previous else None
            return WorkDecision(
                kind="invoke",
                step_key=steps[account.split("-")[0]],
                invocation=ToolInvocation(
                    tool=ref,
                    command_id=account + (":next" if cursor else ":first"),
                    arguments_json=canonical_json(
                        {"record_id": RESOURCES[account], "cursor": cursor}
                    ),
                ),
            )
        return WorkDecision(kind="complete", evidence_commands=tuple(found))


class LedgerLifecycleModel(LedgerModel):
    full = True
    outcome = FULL_OUTCOME
    attempted_early = False

    def propose(self, request):
        proposal = super().propose(request)
        raw = proposal.draft.model_dump(mode="json")
        raw["digest"] = ""
        steps = raw["method"]["steps"]
        for existing in steps:
            existing["readiness_checks"] = [existing["key"]]
        preparation = raw["preparation"]
        for key, ref, dependencies in (
            ("publish", PUBLISH, ("north", "south")),
            ("verify", VERIFY_SAVED, ("publish",)),
            ("export", START_EXPORT, ("verify",)),
            ("await-export", POLL_EXPORT, ("export",)),
        ):
            steps.append(
                {"key": key, "action": key, "tools": [ref.model_dump()], "depends_on": dependencies}
            )
            preparation["slot_arguments"].append(
                {
                    "target_step": key,
                    "target_tool": ref.model_dump(),
                    "argument_pointer": "/resource_id",
                    "source": {"kind": "slot", "slot": "north", "field": "native_id"},
                }
            )
        raw["limits"]["effects"] = ["read", "write"]
        for key, profile, ref in (
            ("verify", "saved-ledger", VERIFY_SAVED),
            ("await-export", "ledger-export", POLL_EXPORT),
        ):
            raw["method"]["rules"].append(
                {
                    "key": key,
                    "description": key,
                    "enforcement": "check",
                    "target": key,
                    "explanation": "Independent exact provider verification",
                }
            )
            raw["checks"]["coverage"].append(
                {"rule_key": key, "check_key": key, "profile_id": profile}
            )
            preparation["checks"].append(
                {
                    "key": key,
                    "description": key,
                    "tool": ref.model_dump(),
                    "pointer": "/verified",
                    "expected": {"kind": "literal", "value": True},
                    "resources": [{"slot": "north"}],
                }
            )
        preparation["handoffs"] = [
            {
                "source_step": source,
                "source_tool": source_tool.model_dump(),
                "target_step": target,
                "target_tool": target_tool.model_dump(),
                "output_pointer": f"/{from_field}",
                "argument_pointer": f"/{to_field}",
            }
            for source, source_tool, target, target_tool, from_field, to_field in (
                ("north", READS[PRIMARY], "publish", PUBLISH, "amount", "north"),
                ("south", READS[ACCOUNTS[1]], "publish", PUBLISH, "amount", "south"),
                ("publish", PUBLISH, "verify", VERIFY_SAVED, "revision", "expected_revision"),
                ("publish", PUBLISH, "verify", VERIFY_SAVED, "north", "north"),
                ("publish", PUBLISH, "verify", VERIFY_SAVED, "south", "south"),
                ("verify", VERIFY_SAVED, "export", START_EXPORT, "revision", "revision"),
                ("export", START_EXPORT, "await-export", POLL_EXPORT, "job_id", "job_id"),
                ("export", START_EXPORT, "await-export", POLL_EXPORT, "resource_id", "resource_id"),
            )
        ]
        # The poll resource is supplied by its confirmed launch, including the exact account.
        preparation["slot_arguments"] = [
            argument
            for argument in preparation["slot_arguments"]
            if argument["target_step"] != "await-export"
        ]
        return proposal.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
        )

    def next(self, context):
        frame = context.frame
        steps = {binding.local_step_key: binding.key for binding in frame.request.step_bindings}
        if not frame.plan_history:
            return super().next(context)

        def call(key, ref, name, arguments, references=()):
            return WorkDecision(
                kind="invoke",
                step_key=steps[key],
                input_references=references,
                invocation=ToolInvocation(
                    tool=ref, command_id=name, arguments_json=canonical_json(arguments)
                ),
            )

        def transfer(result, source, target):
            return InvocationInputReference(
                source_command_id=result.command_id,
                output_pointer=f"/{source}",
                target_pointer=f"/{target}",
            )

        if not self.attempted_early:
            self.attempted_early = True
            return call(
                "publish",
                PUBLISH,
                "too-early",
                {"resource_id": RESOURCES[PRIMARY], "expected_revision": 1},
            )
        if not frame.results:
            assert not frame.invocations
            return WorkDecision(
                kind="invoke_parallel",
                parallel_reads=tuple(
                    ParallelRead(
                        step_key=steps[account.split("-")[0]],
                        invocation=ToolInvocation(
                            tool=ref,
                            command_id=account + ":parallel",
                            arguments_json=canonical_json({"record_id": RESOURCES[account]}),
                        ),
                    )
                    for account, ref in READS.items()
                ),
            )
        reads = {}
        for account, ref in READS.items():
            current = [r for r in frame.results if r.tool == ref]
            completed = [
                r
                for r in current
                if r.status == "completed" and json.loads(r.data_json)["complete"]
            ]
            if not completed:
                assert current, "A parallel branch should already have a saved result"
                cursor = (
                    json.loads(current[-1].data_json)["next_cursor"]
                    if current[-1].data_json
                    else None
                )
                return call(
                    account.split("-")[0],
                    ref,
                    account + ":continue",
                    {"record_id": RESOURCES[account], "cursor": cursor},
                )
            reads[account] = completed[-1]
        completed = {r.tool: r for r in frame.results if r.status == "completed"}
        resource = {"resource_id": RESOURCES[PRIMARY]}
        if PUBLISH not in completed:
            return call(
                "publish",
                PUBLISH,
                "publish",
                resource | {"expected_revision": 1},
                tuple(
                    transfer(result, "amount", account.split("-")[0])
                    for account, result in reads.items()
                ),
            )
        if VERIFY_SAVED not in completed:
            return call(
                "verify",
                VERIFY_SAVED,
                "verify",
                resource,
                tuple(
                    transfer(completed[PUBLISH], field, target)
                    for field, target in (
                        ("revision", "expected_revision"),
                        ("north", "north"),
                        ("south", "south"),
                    )
                ),
            )
        if START_EXPORT not in completed:
            return call(
                "export",
                START_EXPORT,
                "export",
                resource,
                (transfer(completed[VERIFY_SAVED], "revision", "revision"),),
            )
        if (
            POLL_EXPORT not in completed
            or not json.loads(completed[POLL_EXPORT].data_json)["verified"]
        ):
            return WorkDecision(
                kind="wait",
                step_key=steps["await-export"],
                wait=WorkWait(
                    key="await-ledger-export",
                    reason="external_event",
                    question="Wait for the exact ledger export.",
                    expires_at=frame.request.deadline - timedelta(minutes=1),
                    originating_action_id=completed[START_EXPORT].command_id,
                ),
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(
                r.command_id
                for r in (
                    *reads.values(),
                    completed[VERIFY_SAVED],
                    completed[POLL_EXPORT],
                )
            ),
        )


def install(
    connect,
    tmp_path,
    tenant,
    clock,
    model,
    bindings,
    *,
    baseline_content=BASELINE,
    model_limit=28,
    tool_limit=20,
    deadline=None,
):
    p = principal(tenant)
    basic = compose_runtime(connect, model, clock=clock)
    owner = register_object(
        basic.objects, tenant, "MCP ledger company", "mcp-ledgers", kind=ObjectKind.ORGANIZATION
    )
    actor = register_object(
        basic.objects, tenant, "Ledger operator", "ledger-operator", kind=ObjectKind.PERSON
    )
    reviewer_actor = register_object(
        basic.objects, tenant, "Ledger reviewer", "ledger-reviewer", kind=ObjectKind.PERSON
    )
    owners = frozenset({owner.object_id})
    operator = GoalHostPolicy(
        principal=p,
        actor_object_id=actor.object_id,
        company_name="MCP ledger simulation",
        declaration_owner_object_ids=owners,
        refresh_owner_object_ids=owners,
        next_owner_object_ids=owners,
        outcome_owner_object_ids=owners,
        product_goal_owner_object_ids=owners,
        decision_owner_object_ids=owners,
    )
    reviewer = operator.model_copy(update={"actor_object_id": reviewer_actor.object_id})
    baseline = commit_evidence(
        basic.evidence,
        tenant,
        source="mcp-ledger-baseline",
        item="records",
        content=baseline_content,
    )
    label = AccessLabel(tenant_id=tenant)
    workspace = tmp_path / "company-files"
    workspace.mkdir(exist_ok=True)
    deadline = deadline or clock.now() + timedelta(hours=1)
    manager = PostgresToolAuthority(
        connect,
        can_manage=lambda who, target: who == p and target == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    for account in ACCOUNTS:
        manager.put_connection(p, connection(tenant, account))
    scope = frozenset({"company-files", *RESOURCES.values()})
    refs = tuple(binding.ref for binding in bindings)

    def candidates(who):
        if who != p:
            return ()
        return tuple(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key=account.split("-")[0],
                    native_kind="ledger_record",
                    native_id=resource,
                    connection_id=account,
                    source_reference=str(baseline.evidence_id),
                    source_version=baseline.stable_payload_digest,
                    access=label,
                ),
                aliases=(account,),
                is_default=True,
            )
            for account, resource in RESOURCES.items()
        )

    host = CompanyWorkInstallation(
        connect,
        tenant_id=tenant,
        model=model,
        clock=clock,
        workspaces={"company-files": (workspace, label)},
        authority=lambda who, _: (
            PreparationAuthority("mcp-ledgers", 1, refs, scope, model_limit, tool_limit, deadline)
            if who == p
            else None
        ),
        references=NativeSlotResolver(candidates=candidates, current=lambda who, ref: who == p),
        reference_authorized=lambda who, ref: who == p,
        authorize_binding=lambda *_: False,
        can_manage=lambda *_: False,
        modules=(lambda *_: bindings,),
        goal_completion_scope="company-files",
        pursuit_provider_free=True,
        goal_completion_approvals={PUBLISH.tool_id: APPROVAL} if model.full else {},
        deferred_jobs=(
            (DeferredJobRoute(START_EXPORT, POLL_EXPORT),)
            if START_EXPORT in refs and POLL_EXPORT in refs
            else ()
        ),
        workflow_authoring_model=model,
        workflow_authoring_policy=WorkflowAuthoringPolicy(
            policy_id="mcp-ledgers",
            version=1,
            provider_object_id=str(owner.object_id),
            tools=refs,
            resource_ids=scope,
            expires_at=deadline,
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(actor.object_id),
                    rights=("author",),
                ),
            ),
            profiles=model.profiles,
        ),
    )
    runtime = compose_runtime(
        connect,
        model,
        clock=clock,
        company_work_installation=host,
        goal_declaration_authorizer=operator.declaration_authorizer,
        goal_gap_authorizer=operator.gap_authorizer,
        goal_gap_reader_authorizer=operator.product_goal_authorizer,
        goal_graph_reader_authorizer=operator.product_goal_authorizer,
        goal_next_authorizer=operator.next_authorizer,
        goal_outcome_authorizer=operator.outcome_authorizer,
        decision_authorizer=operator.decision_authorizer,
    )
    for binding in bindings:
        ref, account = binding.ref, binding.connection_id
        manager.put_grant(
            p,
            ToolGrant(
                grant_id=ref.tool_id,
                issuer_id=str(p.principal_id),
                tenant_id=tenant,
                principal_id=p.principal_id,
                tool=ref,
                connection_id=account,
                connection_generation=1,
                effect=binding.effect,
                resource_ids=frozenset({RESOURCES[account]}),
                valid_until=deadline,
            ),
            expected=manager.grant(p, ref),
        )
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="declare-two-ledgers",
            owner_object_id=owner.object_id,
            desired_state=model.outcome,
        ),
    ).goal
    if model.full:
        runtime.authority_bindings.write(
            tenant,
            p,
            runtime.retrieval.freeze_snapshot(tenant, p, RunId("mcp-approval-basis")),
            command_id=APPROVAL,
            expected_version=0,
            binding=AuthorityBinding(
                binding_id=APPROVAL,
                subject_object_id=reviewer_actor.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Approve the exact ledger revision and amount fields.",
                basis_evidence_ids=(baseline.evidence_id,),
            ),
        )
    return runtime, host, operator, reviewer, goal, baseline


def save_receipt(name, payload):
    if directory := os.environ.get("FYRALIS_MCP_WORK_PROOF_DIR"):
        Path(directory, name).write_text(json.dumps(payload, indent=2) + "\n")


def test_goal_reads_same_new_mcp_tool_on_two_accounts(
    connection_factory, tenant, instant, tmp_path
):
    model, calls = LedgerModel(), []
    with mcp_sessions(
        {account: ledger_server(account, calls) for account in ACCOUNTS}
    ) as transports:
        runtime, host, operator, _, goal, baseline = install(
            connection_factory,
            tmp_path,
            tenant,
            FrozenClock(instant),
            model,
            operations(transports, tenant),
        )
        requester = BrowserRoutes(runtime, operator, tmp_path)
        assert goal.goal_id in canonical_json(
            requester.request("GET", f"/api/goals/{goal.goal_id}/context")
        )
        asked = requester.ask(goal, request_id="two-ledger-accounts")
        assignment = asked["message_receipt"]["goal_pursuit"]["pursuit_id"]
        path = "/api/work/assignments/" + assignment
        assert requester.request("GET", path)["assignment"]["assignment_id"] == assignment
        host.goal_completion.supply_pursuit_sources(
            operator.principal,
            assignment,
            command_id="fixture-ledger-policy",
            evidence_ids=(baseline.evidence_id,),
        )
        for _ in range(19):
            result = host.goal_completion.advance_pursuit(operator.principal, assignment)
            if result.status != "active":
                break
        assert result.status == "achieved", result.message
        assert model.offer_seen and calls == [
            (ACCOUNTS[0], RECORD, None),
            (ACCOUNTS[0], RECORD, "later"),
            (ACCOUNTS[1], RECORD, None),
        ]
        completed = BrowserRoutes(runtime, operator, tmp_path).request("GET", path)
        assert (
            completed["assignment"]["status"] == "achieved"
            and completed["observation"]["evidence_ids"]
        )
        assert (
            runtime.goal_gaps.read_goal(operator.principal, goal.goal_id).close_reason == "achieved"
        )
        save_receipt(
            "two-accounts.json",
            {
                "link": "/?" + urlencode({"view": "work", "work": assignment}),
                "route": path,
                "projection": completed,
                "provider_calls": calls,
            },
        )


def run_mcp_lifecycle(connection_factory, tenant, instant, tmp_path):
    model, calls, clock = LedgerLifecycleModel(), [], FrozenClock(instant)
    lifecycle = {
        "started": set(),
        "concurrent": False,
        "lost": False,
        "saved": None,
        "job": None,
        "ready": False,
    }
    with mcp_sessions(
        {account: ledger_server(account, calls, lifecycle) for account in ACCOUNTS}
    ) as transports:
        bindings = operations(transports, tenant, lifecycle)
        runtime, host, operator, reviewer, goal, baseline = install(
            connection_factory, tmp_path, tenant, clock, model, bindings
        )
        requester, approver = (
            BrowserRoutes(runtime, policy, tmp_path) for policy in (operator, reviewer)
        )
        assert goal.goal_id in canonical_json(
            requester.request("GET", f"/api/goals/{goal.goal_id}/context")
        )
        p, service = operator.principal, host.goal_completion
        asked = requester.ask(goal, request_id="new-mcp-ledger-lifecycle")
        assignment = asked["message_receipt"]["goal_pursuit"]["pursuit_id"]
        path = "/api/work/assignments/" + assignment
        assert requester.request("GET", path)["assignment"]["assignment_id"] == assignment
        service.supply_pursuit_sources(
            p, assignment, command_id="fixture-ledger-policy", evidence_ids=(baseline.evidence_id,)
        )

        def run_to(pred):
            worker = host.worker(principal=lambda *_: p)
            state = service.read_pursuit(p, assignment)
            for _ in range(32):
                if pred(state):
                    return state
                assert state.status in {"active", "waiting"}, state
                worker.run_once(limit=2)
                state = service.read_pursuit(p, assignment)
            raise AssertionError(state)

        def job(state):
            return host.work.read(p, state.work_id) if state.work_id else None

        approval = run_to(
            lambda state: (
                state.status == "waiting" and job(state).wait.native_decision_id is not None
            )
        )
        frame = job(approval)
        assert model.attempted_early and lifecycle["concurrent"] and lifecycle["saved"] is None
        assert operation_id(frame.request.command_id, "too-early") not in {
            i.command_id for i in frame.invocations
        }
        assert [(label, record, cursor) for label, record, cursor in calls if label == PRIMARY] == [
            (PRIMARY, RECORD, None),
            (PRIMARY, RECORD, "later"),
        ]
        assert calls.count((ACCOUNTS[1], RECORD, None)) == 2
        assert any(r.tool == READS[ACCOUNTS[1]] and r.status == "rejected" for r in frame.results)
        exact = PublicationInput(
            resource_id=RESOURCES[PRIMARY], north=17, south=25, expected_revision=1
        )
        assert PublicationInput.model_validate_json(frame.pending.arguments_json) == exact
        decision_path = "/api/decisions/" + frame.wait.native_decision_id
        decision = approver.request("GET", decision_path)
        commit = {
            "command_id": "approve-exact-ledger",
            "expected_version": decision["version"],
            "chosen_option_id": "approve",
        }
        requester.request("POST", decision_path + "/commit", commit, status=403)
        approver.request(
            "POST",
            decision_path + "/commit",
            commit | {"expected_version": decision["version"] + 1},
            status=409,
        )
        approved = approver.request("POST", decision_path + "/commit", commit)
        assert approved["committed_by"] == str(reviewer.actor_object_id)

        stopped = run_to(lambda state: state.status == "needs_attention")
        pending = job(stopped)
        assert (
            lifecycle["lost"]
            and lifecycle["saved"].revision == 2
            and pending.pending == frame.pending
        )
        assert pending.results[-1].status == "uncertain"
        assert requester.request("GET", path)["assignment"]["assignment_id"] == assignment
        # Recompose the host from durable Work and action journals over the same simulated account.
        runtime, host, operator, _, reopened, _ = install(
            connection_factory, tmp_path, tenant, clock, model, bindings
        )
        assert reopened.goal_id == goal.goal_id
        service = host.goal_completion
        requester = BrowserRoutes(runtime, operator, tmp_path)
        original = requester.request("GET", path)
        assert original["assignment"]["status"] == "needs_attention"
        work_path = f"/api/work/{stopped.work_id}/control"
        requester.request(
            "POST",
            work_path,
            {
                "kind": "reconcile",
                "command_id": "recover-exact-ledger",
                "expected_version": pending.version,
            },
        )
        settled = job(stopped)
        assert settled.pending is None and settled.results[-1].status == "completed"
        requester.request(
            "POST",
            work_path,
            {
                "kind": "resume",
                "command_id": "continue-saved-work",
                "expected_version": settled.version,
            },
        )
        requester.request(
            "POST",
            f"/api/goals/{goal.goal_id}/pursuits/{assignment}/commands",
            {
                "kind": "resume",
                "command_id": "continue-saved-assignment",
                "expected_version": stopped.version,
            },
        )

        waiting = run_to(
            lambda state: state.status == "waiting" and job(state).wait.reason == "external_event"
        )
        worker = host.worker(principal=lambda *_: p)
        worker.run_once(limit=2)
        assert any(
            r.tool == POLL_EXPORT and json.loads(r.data_json)["status"] == "pending"
            for r in job(waiting).results
            if r.data_json
        )
        after_pending = len(calls)
        worker.run_once(limit=2)
        assert len(calls) == after_pending
        lifecycle["ready"] = True
        clock._instant = instant + timedelta(seconds=31)
        closed = run_to(lambda state: state.status == "achieved")
        assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
        completed = BrowserRoutes(runtime, operator, tmp_path).request("GET", path)
        assert completed["assignment"]["assignment_id"] == assignment
        assert completed["assignment"]["status"] == "achieved"
        assert completed["observation"]["evidence_ids"] and len(completed["jobs"]) == 1
        verified = next(r for r in job(closed).results if r.tool == VERIFY_SAVED)
        assert verified.command_id in job(closed).completion_commands
        assert sum(label == "publish" for label, _, _ in calls) == 1
        assert sum(label == "verify" for label, _, _ in calls) == 2
        assert sum(label == "export" for label, _, _ in calls) == 1
        receipt = {
            "link": "/?" + urlencode({"view": "work", "work": assignment}),
            "route": path,
            "projection": completed,
            "provider_calls": calls,
            "exact_approval": approved,
            "approved_arguments": exact.model_dump(mode="json"),
            "concurrent_reads": lifecycle["concurrent"],
            "preserved_unknown_effect_then_readback": True,
        }
        return runtime, operator, goal, receipt


def test_original_work_shows_exact_mcp_publication_recovery_export_and_parallel_reads(
    connection_factory, tenant, instant, tmp_path
):
    *_, receipt = run_mcp_lifecycle(connection_factory, tenant, instant, tmp_path)
    save_receipt("lifecycle.json", receipt)
