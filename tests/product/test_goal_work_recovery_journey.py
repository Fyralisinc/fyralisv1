"""Controlled one-off Goal from authenticated Ask through Slack, Jira and Work readback."""

import asyncio
import json
from collections import Counter
from datetime import timedelta
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution import (
    CompanyReferenceCandidate,
    GoalPursuit,
    GroundedReference,
    WorkDecision,
    WorkWait,
)
from fyralis.execution.preparation import NativeSlotResolver, PreparationAuthority
from fyralis.execution.preparation_contracts import ExactWriteReadback, ReadbackField
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, RunId
from fyralis.objects import ObjectKind, ObjectPublicationFence
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    AuthorityBinding,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    GoalSuccessCriterion,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
from fyralis.semantic_loop.goal_gap import GoalGapCondition
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalOutcomeAnswer,
    GoalOutcomeLayer,
)
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolConnection, ToolGrant, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from scripts.serve_company_preview import preview_host
from tests.execution.test_workflow_authoring_native import ProposalWorkModel
from tests.product.test_work_reply_host import reply_draft
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.slack_jira_simulator import adf, company

ORIGIN = "http://127.0.0.1:5276"
ASK = "Complete this goal."
ISSUE = "100"
RECIPIENT = "UMINAR"
REVIEW = "handover-exact-jira-review"
SOURCE = "Controlled handover original: ask Mina Reyes, then record her answer on OPS-100."
ANSWER = "Use the internal north queue. Rollout remains pending."
COMMENT = "Mina confirmed: " + ANSWER
OPEN_DM, QUESTION, THREAD, POST, READBACK = TOOLS = tuple(
    ToolRef(tool_id=name, version=1)
    for name in (
        "slack.dm.open",
        "slack.dm.post",
        "slack.dm.thread.read",
        "jira.comment.create",
        "jira.comments.read",
    )
)
PROFILES = (
    TrustedVerificationProfile(
        profile_id="native-thread-page",
        tool=THREAD,
        pointer="/complete",
        semantics="Read the exact thread to collect a correlated original reply.",
    ),
    TrustedVerificationProfile(
        profile_id="native-comment-page",
        tool=READBACK,
        pointer="/complete",
        semantics="Read comments on the exact native issue and check the written comment.",
    ),
)
EXACT_COMMENT_PROFILE = TrustedVerificationProfile(
    profile_id="native-exact-jira-comment",
    tool=READBACK,
    pointer="/verified",
    semantics=(
        "Independently fetch the saved Jira comment by ID and require an exact text match. "
        "Bind resource_id, comment_id, and expected_text from the prior completed Jira write's "
        "/resource_id, /native_id, and /text. A page read cannot satisfy this check."
    ),
)
WORK_PROOF_COMMENT_PROFILE = EXACT_COMMENT_PROFILE.model_copy(
    update={
        "exact_write": ExactWriteReadback(
            write_tool=POST,
            fields=(
                ReadbackField(source="arguments", source_pointer="/text", readback_pointer="/text"),
                ReadbackField(
                    source="result", source_pointer="/native_id", readback_pointer="/native_id"
                ),
            ),
        ),
    }
)

JIRA_ISSUE = ToolRef(tool_id="jira.issue.read", version=1)
ALP_644_ISSUE_PROFILE = TrustedVerificationProfile(
    profile_id="alpen-current-issue",
    tool=JIRA_ISSUE,
    pointer="/native_id",
    expected={"kind": "literal", "value": ISSUE},
    semantics="Read the scoped Jira issue ID.",
)


class ControlledModel:
    """Exercise the real product with chosen semantic responses and a known-bad draft."""

    source = SOURCE
    issue_key = "OPS-100"
    answer = ANSWER
    comment = COMMENT
    exact_verification = False
    native_work_proof = False
    needs_partner_confirmation = False
    business_deadline = None
    alp_644 = False

    def __init__(self):
        self.proposals = []

    def deliberate(self, request):
        if request.question_user_message == ASK and request.goal_assessment_context is None:
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(AnswerSegment(text="I will pursue this Goal.", factual=False),),
                        coverage_statement="Controlled instruction interpretation.",
                        message_interpretation=MessageInterpretation(
                            work_outcome="Complete the handover with verified Jira evidence.",
                            work_passage=ASK,
                            work_kind="execute",
                            complete_goal=True,
                        ),
                    ),
                )
            )
        visible = [
            *request.context.visible_evidence,
            *(item for page in request.search_results for item in page.results.visible_evidence),
        ]
        baseline = next(item for item in visible if item.content == self.source)
        observation = None
        for item in visible:
            if '"tool_id":"jira.comments.read"' not in item.content:
                continue
            data = json.loads(item.content)["result"]
            payload = json.loads(json.loads(data["data_json"])["content_json"])
            if any(comment["body"] == adf(self.comment) for comment in payload["comments"]):
                observation = item
                break

        summary = (
            f"Independent Jira readback confirms the exact approved handover on {self.issue_key}."
            if observation
            else f"{self.issue_key} still needs a verified handover based on Mina's reply."
        )
        basis = ((observation or baseline).handle,)
        gap = next_answer = outcome = None
        if request.goal_outcome_context is not None:
            assert observation is not None
            effect = GoalOutcomeLayer(status="supported", summary=summary, basis_evidence=basis)
            outcome = GoalOutcomeAnswer(
                execution_outcome="completed",
                execution_summary=summary,
                execution_basis=basis,
                immediate_effect=effect,
                parent_effect=effect,
                observation_sufficiency="The saved comment is present on the admitted issue.",
                concurrent_changes="One isolated fixture operation.",
                disposition="settle",
                disposition_reason="The exact approved handover was written and read back.",
            )
        elif request.goal_next_context is not None:
            next_answer = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextAction(
                    statement=(
                        f"Ask Mina, then post and verify her approved handover on {self.issue_key}."
                    ),
                    intended_effect=(
                        f"Record confirmed routing and rollout information on {self.issue_key}."
                    ),
                    rationale="The approved handover procedure requires an original reply.",
                    constraints="One named approval before the Jira write. Simulated tools only.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=basis,
                    **(
                        {
                            "target_condition_ids": tuple(
                                c.condition_id for c in request.goal_next_context.gap_conditions
                            )
                        }
                        if self.native_work_proof
                        else {}
                    ),
                    expectation=GoalExpectationDraft(
                        parent_effect=f"The reviewed handover is available on {self.issue_key}.",
                        observation_basis="Read back the exact approved Jira comment.",
                    ),
                ),
            )
        elif request.allow_goal_gap:
            if self.native_work_proof and observation is not None:
                from fyralis.providers.codex_cli import _provider_payload

                assert "invocation" not in json.loads(observation.content)
                lookup = next(
                    item
                    for item in _provider_payload(request).get("verified_work_lookups", ())
                    if item["evidence"] == observation.handle.token
                )
                assert lookup["tool"] == READBACK.model_dump(mode="json")
                assert lookup["arguments"]["resource_id"] == ISSUE
                assert lookup["arguments"]["comment_id"] == "800"
                assert lookup["arguments"]["expected_text"] == self.comment
            criteria = (
                request.goal_assessment_context.success_criteria
                if self.native_work_proof and request.goal_assessment_context
                else ()
            )
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Verified internal handover", position=summary, basis_evidence=basis
                ),
                achievement=GoalAchievementAssessment(
                    status="achieved" if observation else "not_achieved",
                    rationale=summary,
                    basis_evidence=basis,
                ),
                conditions=tuple(
                    GoalGapCondition(
                        label="Jira notice",
                        summary=summary,
                        status="satisfied" if observation else "unsatisfied",
                        completion_key=criterion.key,
                        completion_statement=criterion.statement,
                        basis_evidence=basis,
                    )
                    for criterion in criteria
                ),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(AnswerSegment(text=summary, factual=True, citation_handles=basis),),
                    coverage_statement="Controlled semantic choice grounded in original evidence.",
                    goal_gap=gap,
                    goal_next=next_answer,
                    goal_outcome=outcome,
                ),
            )
        )

    def propose(self, request):
        self.proposals.append(request)
        # Check that the real authoring boundary exposes both native resources, including
        # their types and connection provenance. Company files is another installed scope.
        offered = {
            (item.native_id, item.reference_kind, item.connection_id)
            for item in request.resource_references
        }
        assert {
            (ISSUE, "jira_issue", "journey-jira"),
            (RECIPIENT, "slack_user", "journey-slack"),
        } <= offered
        fault = not self.alp_644 and len(self.proposals) == 1
        if not fault and not self.alp_644:
            feedback = "\n".join(request.compiler_feedback)
            assert (
                "preparation.checks.tracker.resources" in feedback
                and "verifier_resource_mismatch" in feedback
            )
            assert "company-files" in feedback and ISSUE in feedback
        draft = reply_draft(request).model_dump(mode="json")
        draft["digest"] = ""
        draft["outcome"]["description"] = request.instruction
        draft["outcome"]["outputs"] = ["Correlated reply and exact Jira readback"]
        draft["context"]["sources"] = [{"reference": request.draft_id, "kind": "instruction"}]
        draft["method"]["steps"].extend(
            [
                {
                    "key": "comment",
                    "action": "Write exactly what Mina reported after review.",
                    "tools": [POST.model_dump()],
                    "depends_on": ["read"],
                },
                {
                    "key": "readback",
                    "action": "Read the comment back from the same issue.",
                    "tools": [READBACK.model_dump()],
                    "depends_on": ["comment"],
                },
            ]
        )
        draft["method"]["rules"].append(
            {
                "key": "tracker",
                "description": "Verify the saved tracker comment",
                "enforcement": "check",
                "target": "tracker",
                "explanation": "Independently read the exact target.",
            }
        )
        profile = EXACT_COMMENT_PROFILE if self.exact_verification else PROFILES[1]
        if self.native_work_proof:
            profile = WORK_PROOF_COMMENT_PROFILE
        assert profile.model_dump(mode="json") in json.loads(request.verification_profiles_json)
        draft["checks"]["coverage"].append(
            {"rule_key": "tracker", "check_key": "tracker", "profile_id": profile.profile_id}
        )
        preparation = draft["preparation"]
        preparation["slots"].extend(
            [
                {"key": "issue", "type": "reference", "reference_kind": "jira_issue"},
                {"key": "workspace", "type": "reference", "reference_kind": "workspace"},
            ]
        )
        preparation["resources"].extend([{"slot": "issue"}, {"slot": "workspace"}])
        preparation["checks"].append(
            {
                "key": "tracker",
                "description": "Read back this native Jira comment page.",
                "tool": READBACK.model_dump(),
                "pointer": profile.pointer,
                "expected": {"kind": "literal", "value": True},
                "resources": [{"slot": "workspace" if fault else "issue"}],
            }
        )
        preparation["slot_arguments"].append(
            {
                "target_step": "comment",
                "target_tool": POST.model_dump(),
                "argument_pointer": "/resource_id",
                "source": {"kind": "slot", "slot": "issue", "field": "native_id"},
            }
        )
        preparation["handoffs"].append(
            {
                "source_step": "comment",
                "source_tool": POST.model_dump(),
                "output_pointer": "/resource_id",
                "target_step": "readback",
                "target_tool": READBACK.model_dump(),
                "argument_pointer": "/resource_id",
            }
        )
        if self.exact_verification:
            for output, argument in (("/native_id", "/comment_id"), ("/text", "/expected_text")):
                preparation["handoffs"].append(
                    {
                        **preparation["handoffs"][-1],
                        "output_pointer": output,
                        "argument_pointer": argument,
                    }
                )
        if self.alp_644:
            draft["method"]["steps"].insert(
                -2,
                {
                    "key": "jira_issue",
                    "action": "Read the approved Jira scope.",
                    "tools": [JIRA_ISSUE.model_dump()],
                    "depends_on": ["read"],
                    "readiness_checks": ["issue_identity"],
                },
            )
            draft["method"]["steps"][-2]["depends_on"] = ["jira_issue"]
            draft["method"]["rules"].append(
                {
                    "key": "issue_identity_rule",
                    "description": "Confirm selected issue",
                    "enforcement": "check",
                    "target": "issue_identity",
                    "explanation": "The native Jira read confirms the exact selected issue.",
                }
            )
            draft["checks"]["coverage"].append(
                {
                    "rule_key": "issue_identity_rule",
                    "check_key": "issue_identity",
                    "profile_id": ALP_644_ISSUE_PROFILE.profile_id,
                }
            )
            preparation["checks"].append(
                {
                    "key": "issue_identity",
                    "description": "Confirm the issue selected in the case",
                    "tool": JIRA_ISSUE.model_dump(),
                    "pointer": "/native_id",
                    "expected": {"kind": "slot", "slot": "issue", "field": "native_id"},
                    "resources": [{"slot": "issue"}],
                }
            )
            preparation["slot_arguments"].append(
                {
                    "target_step": "jira_issue",
                    "target_tool": JIRA_ISSUE.model_dump(),
                    "argument_pointer": "/resource_id",
                    "source": {"kind": "slot", "slot": "issue", "field": "native_id"},
                }
            )
        self.draft = WorkflowDraft.model_validate_json(canonical_json(draft))
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=self.draft,
            explanation="Controlled handover draft.",
            values={"workspace": "company-files", "issue": ISSUE, "recipient": RECIPIENT},
        )

    def next(self, context):
        frame = context.frame
        if frame.plan_needs_revision:
            planner = ProposalWorkModel(self.draft)
            decision = planner.next(
                context.model_copy(update={"frame": frame.model_copy(update={"plan_history": ()})})
            )
            return decision.model_copy(
                update={
                    "plan": decision.plan.model_copy(
                        update={"version": frame.plan_history[-1].version + 1}
                    )
                }
            )
        outgoing = next(
            (r for r in frame.results if r.tool == QUESTION and r.status == "completed"), None
        )
        reply = next((i for i in frame.inputs if i.key.startswith("provider-reply:")), None)
        if outgoing and reply is None:
            return WorkDecision(
                kind="wait",
                step_key=next(
                    s.key for s in frame.request.step_bindings if s.local_step_key == "read"
                ),
                wait=WorkWait(
                    key="handover-facts",
                    reason="external_event",
                    question="Wait for Mina's exact reply.",
                    expires_at=frame.request.deadline,
                    originating_action_id=outgoing.command_id,
                ),
            )
        bound = frame.model_copy(
            update={
                "results": tuple(r for r in frame.results if r.command_id in frame.invocation_steps)
            }
        )
        decision = ProposalWorkModel(self.draft).next(context.model_copy(update={"frame": bound}))
        if decision.invocation and decision.invocation.tool == POST:
            assert reply is not None
            content = json.loads(reply.content_json)["message"]
            assert content["text"] == self.answer and content["user"] == RECIPIENT
            invocation = decision.invocation
            arguments = json.loads(invocation.arguments_json) | {"text": self.comment}
            decision = decision.model_copy(
                update={
                    "invocation": invocation.model_copy(
                        update={"arguments_json": canonical_json(arguments)}
                    )
                }
            )
        return decision


def setup(
    connect,
    tmp_path,
    tenant,
    clock,
    operator,
    reviewer,
    url,
    model,
    *,
    goal_statement=None,
    duration=timedelta(hours=1),
    tool_limit=25,
    verification_profiles=PROFILES,
    existing_goal_id=None,
):
    enabled_tools = (*TOOLS, JIRA_ISSUE) if getattr(model, "alp_644", False) else TOOLS
    if getattr(model, "alp_644", False):
        verification_profiles = (*verification_profiles, ALP_644_ISSUE_PROFILE)
    basic = compose_runtime(connect, model, clock=clock)
    p = operator.principal
    source = (
        basic.evidence.head(tenant, "handover-native", "policy")
        if existing_goal_id is not None
        else commit_evidence(
            basic.evidence, tenant, source="handover-native", item="policy", content=model.source
        )
    )
    assert source is not None
    label = AccessLabel(tenant_id=tenant)
    workspace = tmp_path / "workspace"
    workspace.mkdir(exist_ok=True)
    deadline = clock.now() + duration
    manager = PostgresToolAuthority(
        connect,
        can_manage=lambda actor, t: actor == p and t == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    accounts = {}
    for provider, actor, target in (("slack", "UACTOR", RECIPIENT), ("jira", "fixture", ISSUE)):
        connection_id = "journey-" + provider
        if existing_goal_id is None:
            manager.put_connection(
                p,
                ToolConnection(
                    connection_id=connection_id,
                    tenant_id=tenant,
                    provider=provider,
                    actor_id=actor,
                    generation=1,
                ),
            )
        accounts[provider] = OperationalAccount.model_validate(
            {
                "provider": provider,
                "actor_id": actor,
                "connection_id": connection_id,
                "mode": "simulator",
                "generation": 1,
                "base_url": url,
                "credential": {"variable_name": "FYRALIS_JOURNEY_TEST_SIM"},
                "resource_labels": {target: frozenset()},
            },
        )

    def connector_bindings(*_):
        return tuple(
            binding
            for account in accounts.values()
            for binding in operational_bindings(
                account,
                tenant_id=tenant,
                read_connection=lambda key: manager.connection(tenant, key),
            )
            if binding.ref in enabled_tools
        )

    def authorized(who, ref):
        current = basic.evidence.get(tenant, EvidenceId(ref.source_reference), who)
        return current is not None and current.stable_payload_digest == ref.source_version

    def candidates(who):
        if who != p:
            return ()
        return tuple(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key=key,
                    native_kind=kind,
                    native_id=target,
                    connection_id=connection_id,
                    source_reference=str(source.evidence_id),
                    source_version=source.stable_payload_digest,
                    access=label,
                ),
                aliases=(name,),
                is_default=True,
            )
            for key, kind, target, connection_id, name in (
                ("recipient", "slack_user", RECIPIENT, "journey-slack", "Mina Reyes"),
                ("issue", "jira_issue", ISSUE, "journey-jira", model.issue_key),
                ("workspace", "workspace", "company-files", host.connection_id, "Company files"),
            )
        )

    scopes = frozenset({ISSUE, RECIPIENT, "company-files"})
    owner = next(iter(operator.product_goal_owner_object_ids))
    host = CompanyWorkInstallation(
        connect,
        tenant_id=tenant,
        model=model,
        workspaces={"company-files": (workspace, label)},
        authority=lambda who, _: (
            PreparationAuthority("journey", 1, enabled_tools, scopes, 30, tool_limit, deadline)
            if who == p
            else None
        ),
        references=NativeSlotResolver(candidates=candidates, current=authorized),
        reference_authorized=authorized,
        can_manage=lambda who, t: who == p and t == tenant,
        authorize_binding=lambda *_: False,
        modules=(connector_bindings,),
        reply_poll_seconds=30,
        workflow_authoring_model=model,
        workflow_authoring_policy=WorkflowAuthoringPolicy(
            policy_id="journey",
            version=1,
            provider_object_id=str(owner),
            tools=enabled_tools,
            resource_ids=scopes,
            profiles=verification_profiles,
            expires_at=deadline,
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(operator.actor_object_id),
                    rights=("author",),
                ),
            ),
        ),
        goal_completion_scope="company-files",
        goal_completion_approvals={POST.tool_id: REVIEW},
        pursuit_provider_free=True,
        clock=clock,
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
    if existing_goal_id is not None:
        return runtime, host, runtime.goal_gaps.read_goal(p, existing_goal_id), source
    for tool in enabled_tools:
        account = accounts[tool.tool_id.split(".")[0]]
        manager.put_grant(
            p,
            ToolGrant(
                grant_id=tool.tool_id,
                issuer_id=str(p.principal_id),
                tenant_id=tenant,
                principal_id=p.principal_id,
                tool=tool,
                connection_id=account.connection_id,
                connection_generation=1,
                effect="write" if tool in (OPEN_DM, QUESTION, POST) else "read",
                resource_ids=frozenset(account.resource_labels),
                valid_until=deadline,
            ),
            expected=manager.grant(p, tool),
        )
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="declare-tested-goal",
            owner_object_id=owner,
            desired_state=goal_statement
            or f"Record the approved handover on {model.issue_key} and verify the saved comment.",
            success_criteria=(
                GoalSuccessCriterion.model_validate(
                    {
                        "occurred_by": getattr(model, "business_deadline", None),
                        "key": "jira-notice",
                        "statement": "Read back the exact approved notice on the scoped Jira issue.",
                        "work_proof": {
                            "write_tool_id": POST.tool_id,
                            "write_tool_version": POST.version,
                            "connection_id": "journey-jira",
                            "resource_id": ISSUE,
                            "arguments": {"resource_id": ISSUE, "text": model.comment},
                        },
                    }
                ),
                *(
                    (
                        GoalSuccessCriterion(
                            key="received-confirmation",
                            statement="Receive the partner confirmation.",
                            proof_source="partner-reply",
                            proof_item_key="ready",
                            proof_fields={"/confirmed": True},
                        ),
                    )
                    if getattr(model, "needs_partner_confirmation", False)
                    else ()
                ),
            )
            if getattr(model, "native_work_proof", False)
            else (),
        ),
    ).goal
    runtime.authority_bindings.write(
        tenant,
        p,
        runtime.retrieval.freeze_snapshot(tenant, p, RunId("journey-decision-authority")),
        command_id=REVIEW,
        expected_version=0,
        binding=AuthorityBinding(
            binding_id=REVIEW,
            subject_object_id=reviewer.actor_object_id,
            scope="approval",
            target_goal_ids=(goal.goal_id,),
            rationale="Approve one exact simulated Jira handover.",
            basis_evidence_ids=(source.evidence_id,),
        ),
    )
    return runtime, host, goal, source


class BrowserRoutes:
    """Exercise the actual browser transport, including role, cookie, CSRF, and Ask polling."""

    def __init__(self, runtime, operator, directory):
        secret = "controlled-goal-journey-" + str(operator.actor_object_id)
        self.app = preview_host(
            ProductGoalBrowserHttpApp(
                runtime,
                bearer_secret=SecretStr(secret),
                policy=operator,
                origin=ORIGIN,
                secure_cookie=False,
                require_session_context=True,
            ),
            directory,
            work_writes=True,
        )
        self.headers = (
            (b"origin", ORIGIN.encode()),
            (b"content-type", b"application/json"),
            (b"authorization", f"Bearer {secret}".encode()),
        )
        code, headers, session = asyncio.run(self.send("POST", "/api/session"))
        assert code == 201, session
        self.headers = (
            *self.headers[:2],
            (b"cookie", headers[b"set-cookie"].split(b";", 1)[0]),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
            (b"x-fyralis-session-context", session["session_context"].encode()),
        )

    async def send(self, method, path, payload=None):
        path, _, query = path.partition("?")
        messages = []

        async def receive():
            return {
                "type": "http.request",
                "body": json.dumps(payload or {}).encode(),
                "more_body": False,
            }

        async def respond(message):
            messages.append(message)

        await self.app(
            {
                "type": "http",
                "method": method,
                "path": path,
                "query_string": query.encode(),
                "headers": self.headers,
            },
            receive,
            respond,
        )
        return messages[0]["status"], dict(messages[0]["headers"]), json.loads(messages[1]["body"])

    def request(self, method, path, payload=None, *, status=200):
        code, _, response = asyncio.run(self.send(method, path, payload))
        assert code == status, (code, response)
        return response

    def ask(
        self,
        goal=None,
        *,
        work_id=None,
        message=ASK,
        request_id="recover-on-original-work-link",
        timeout=30,
    ):
        async def run():
            code, _, body = await self.send(
                "POST",
                "/api/ask",
                {
                    "question": message,
                    "message_text": message,
                    **(
                        {"goal_id": goal.goal_id, "goal_version_id": goal.version_id}
                        if goal
                        else {}
                    ),
                    **({"work_id": work_id} if work_id else {}),
                    "request_id": request_id,
                },
            )
            assert code in (200, 202), body
            deadline = asyncio.get_running_loop().time() + timeout
            while asyncio.get_running_loop().time() < deadline:
                if body.get("status") not in ("pending", "running"):
                    return body
                await asyncio.sleep(min(0.5, timeout / 200))
                code, _, body = await self.send("GET", "/api/ask/" + body["conversation_id"])
                assert code in (200, 202), body
            raise AssertionError(f"Native Ask still {body.get('status')} after {timeout}s: {body}")

        return asyncio.run(run())


@pytest.mark.parametrize(
    "exact_verification",
    [
        False,
        True,
        "restart",
        "product-resume",
        "product-resume-lost-ack",
        "native-worker-restart",
        "native-extra-outcome",
        "native-read-only-recovery",
        "native-alp-644",
    ],
)
def test_goal_ask_recovers_and_verifies_on_original_assignment(
    connection_factory,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
    exact_verification,
    continue_with=None,
    observe_assignment=None,
    *,
    exercise_permissions=True,
    interrupt_committed_verification=False,
):
    lost_ack = exact_verification == "product-resume-lost-ack"
    product_resume = exact_verification == "product-resume" or lost_ack
    verification_restart = product_resume or exact_verification in {
        "restart",
        "native-read-only-recovery",
    }
    monkeypatch.setenv("FYRALIS_JOURNEY_TEST_SIM", "loopback-only")
    clock = FrozenClock(instant)
    model = ControlledModel()
    model.exact_verification = exact_verification
    model.native_work_proof = str(exact_verification).startswith("native-") or lost_ack
    model.needs_partner_confirmation = exact_verification == "native-extra-outcome"
    if exact_verification == "native-read-only-recovery" or lost_ack:
        model.business_deadline = instant + timedelta(minutes=8)
    model.alp_644 = exact_verification == "native-alp-644"
    if model.alp_644:
        model.issue_key = "ALP-644"
        model.source = SOURCE.replace("OPS-100", model.issue_key)
    profile = WORK_PROOF_COMMENT_PROFILE if model.native_work_proof else EXACT_COMMENT_PROFILE
    if exact_verification and not interrupt_committed_verification:
        next_work = model.next
        invalid_waits = []

        def propose_wait(context):
            decision = next_work(context)
            if decision.wait is None or decision.wait.reason != "external_event":
                return decision
            if invalid_waits:
                assert (
                    "A confirmed request and an authorized reply route"
                    in context.frame.messages[-1]
                )
                return decision
            invalid_waits.append(decision.wait.originating_action_id)
            return decision.model_copy(
                update={
                    "wait": decision.wait.model_copy(
                        update={"originating_action_id": "different-saved-command"},
                    )
                }
            )

        monkeypatch.setattr(model, "next", propose_wait)
    seed = compose_runtime(connection_factory, model, clock=clock)
    p = principal(tenant)
    owner = register_object(
        seed.objects, tenant, "Controlled company", "company", kind=ObjectKind.ORGANIZATION
    )
    operator = register_object(seed.objects, tenant, "Operator", "operator", kind=ObjectKind.PERSON)
    reviewer = register_object(seed.objects, tenant, "Reviewer", "reviewer", kind=ObjectKind.PERSON)
    owners = frozenset({owner.object_id})
    policies = tuple(
        GoalHostPolicy(
            principal=p,
            actor_object_id=actor.object_id,
            company_name="Controlled company",
            product_goal_owner_object_ids=owners,
            declaration_owner_object_ids=owners,
            refresh_owner_object_ids=owners,
            next_owner_object_ids=owners,
            outcome_owner_object_ids=owners,
            decision_owner_object_ids=owners,
        )
        for actor in (operator, reviewer)
    )
    with company(tmp_path, timestamp_seconds=int(instant.timestamp())) as (simulator, url):
        if model.alp_644:
            simulator["issues"][ISSUE]["key"] = model.issue_key
        runtime, host, goal, source = setup(
            connection_factory,
            tmp_path,
            tenant,
            clock,
            *policies,
            url,
            model,
            verification_profiles=(PROFILES[0], profile) if exact_verification else PROFILES,
        )
        employee, approver = (BrowserRoutes(runtime, policy, tmp_path) for policy in policies)
        expanded = employee.request("GET", f"/api/goals/{goal.goal_id}/context")
        assert goal.goal_id in canonical_json(expanded)
        ask = employee.ask(goal)
        first = ask["message_receipt"]["goal_pursuit"]
        identifier = first["pursuit_id"]
        query = urlencode({"view": "work", "work": identifier})
        path = f"/api/work/assignments/{identifier}"
        assert first["goal_id"] == goal.goal_id and first["goal_version"] == goal.version_id
        assert employee.request("GET", path)["assignment"]["status"] == "active"

        def observe(checkpoint):
            if observe_assignment is not None:
                return observe_assignment(
                    checkpoint,
                    runtime,
                    policies,
                    goal,
                    ask["conversation_id"],
                    identifier,
                )

        observe("accepted")

        def assert_assignment_views(kind):
            detail = employee.request("GET", path)
            assignment = detail["assignment"]
            assert assignment["assignment_id"] == identifier
            routes = "/api/work/assignments", f"/api/work/assignments?goal_id={goal.goal_id}"
            for route in routes:
                items = employee.request("GET", route)["items"]
                assert (
                    next(item for item in items if item["assignment_id"] == identifier)
                    == assignment
                )
            assert assignment.get("next_action") == kind
            return detail

        service = host.goal_completion
        service.supply_pursuit_sources(
            p, identifier, command_id="handover-original", evidence_ids=(source.evidence_id,)
        )
        worker = host.worker(
            principal=lambda tenant_id, actor: (
                p if (tenant_id, actor) == (tenant, p.principal_id) else None
            )
        )

        def advance_until(check, *, maximum=30):
            for _ in range(maximum):
                state = service.pursuits.read_lineage(p, identifier)[-1]
                frame = (
                    host.work.store.read(p, state.work_id)
                    if state.work_id and state.phase == "execute"
                    else None
                )
                if check(state, frame):
                    detail = employee.request("GET", path)
                    assert detail["assignment"]["assignment_id"] == identifier
                    return detail
                assert state.status != "needs_attention", (
                    state.phase,
                    state.message,
                    state.allowance,
                    frame.messages if frame else None,
                )
                worker.run_once(limit=1)
            raise AssertionError(
                f"The original Work link /?{query} did not reach the expected state"
            )

        waiting = advance_until(
            lambda state, frame: (
                state.status == "waiting"
                and frame
                and frame.wait
                and frame.wait.reason == "external_event"
            )
        )
        if product_resume:
            assert_assignment_views("external_reply")
            observe("waiting-for-reply")
        assert len(model.proposals) == (1 if model.alp_644 else 2)
        assert [(key, value) for key, value in simulator["writes"] if key.startswith("/rest")] == []
        frame = waiting["jobs"][-1]
        reply_work = frame["request"]["command_id"]
        outgoing = next(
            r for r in frame["results"] if r["command_id"] == frame["wait"]["originating_action_id"]
        )
        if exact_verification and not interrupt_committed_verification:
            assert invalid_waits == [outgoing["command_id"]]
        thread = json.loads(outgoing["data_json"])

        def reply(sender, offset, text):
            timestamp = f"{int(instant.timestamp()) + offset}.000001"
            simulator["messages"][timestamp] = {
                "ts": timestamp,
                "user": sender,
                "channel": thread["conversation_id"],
                "thread_ts": thread["native_id"],
                "text": text,
            }
            clock._instant = instant + timedelta(seconds=40 * offset)

        if not interrupt_committed_verification:
            reply("UMINAS", 1, "Wrong sender; do not record this response.")
            before_wrong = len(simulator["calls"])
            worker.run_once(limit=1)
            assert any(
                method == "GET"
                and route == "/api/conversations.replies"
                and args["ts"] == thread["native_id"]
                for method, route, args in simulator["calls"][before_wrong:]
            )
            still_waiting = employee.request("GET", path)["jobs"][-1]
            assert (
                still_waiting["request"]["command_id"] == reply_work
                and still_waiting["status"] == "waiting"
            )
            assert not any(i["key"].startswith("provider-reply:") for i in still_waiting["inputs"])
            assert not simulator["comments"]

        control = f"/api/goals/{goal.goal_id}/pursuits/{identifier}/commands"
        before_pause = service.read_pursuit(p, identifier)
        pause = {
            "command_id": "pause-before-native-reply",
            "expected_version": before_pause.version,
            "kind": "pause",
        }
        if exercise_permissions:
            assert employee.request(
                "POST", control.replace(goal.goal_id, "different-goal"), pause, status=403
            ) == {"error": "goal_pursuit_denied"}
        paused = employee.request(
            "POST",
            control,
            pause,
        )["goal_pursuit"]
        assert paused["status"] == "paused" and paused["work_id"] == reply_work
        reply(RECIPIENT, 2, ANSWER)
        calls_before = len(simulator["calls"])
        worker.run_once(limit=1)
        assert len(simulator["calls"]) == calls_before
        assert service.read_pursuit(p, identifier).allowance == before_pause.allowance
        assert employee.request("GET", path)["assignment"]["status"] == "paused"
        if product_resume:
            assert_assignment_views(None)
            observe("paused-with-reply")
        resumed = employee.request(
            "POST",
            control,
            {
                "command_id": "resume-for-native-reply",
                "expected_version": paused["version"],
                "kind": "resume",
            },
        )["goal_pursuit"]
        assert resumed["work_id"] == reply_work
        review = advance_until(
            lambda _, frame: frame and frame.wait and frame.wait.native_decision_id
        )
        reviewing = review["jobs"][-1]
        decision_id = reviewing["wait"]["native_decision_id"]
        if product_resume:
            assert assert_assignment_views("approval")["decision_id"] == decision_id
            observe("approval")
        assert reviewing["request"]["command_id"] == reply_work
        assert reviewing["plan_history"][-1]["version"] == 2
        assert not simulator["comments"]
        if model.alp_644:
            fixed = next(
                check
                for check in reviewing["request"]["checks"]
                if check["key"] == "issue_identity"
            )
            assert json.loads(fixed["equals_json"]) == ISSUE
            assert fixed["resource_ids"] == [ISSUE]
        assert json.loads(reviewing["pending"]["arguments_json"]) == {
            "resource_id": ISSUE,
            "text": COMMENT,
        }
        decision_path = f"/api/decisions/{decision_id}"
        decision = approver.request("GET", decision_path)
        payload = {
            "command_id": "approve-exact-handover",
            "expected_version": decision["version"],
            "chosen_option_id": "approve",
        }
        if exercise_permissions:
            employee.request("POST", decision_path + "/commit", payload, status=403)
        approver.request(
            "POST",
            decision_path + "/commit",
            payload | {"expected_version": decision["version"] + 1},
            status=409,
        )
        assert not simulator["comments"]
        if product_resume and observe("commit-approval"):
            committed = approver.request("GET", decision_path)
            assert committed["status"] == "committed" and committed["chosen_option_id"] == "approve"
        else:
            committed = approver.request("POST", decision_path + "/commit", payload)
        assert committed["committed_by"] == str(reviewer.object_id)
        if lost_ack:
            simulator["drop_next_comment_response"] = True
        if model.native_work_proof and not verification_restart:
            advance_until(
                lambda _, frame: (
                    frame
                    and any(
                        result.tool == POST and result.status == "completed"
                        for result in frame.results
                    )
                )
            )
            stopped = service.read_pursuit(p, identifier)
            checkpoint = host.work.read_saved(p, reply_work)
            assert not any(result.tool == READBACK for result in checkpoint.results)
            assert len(simulator["comments"][ISSUE]) == 1
            runtime, host, _, _ = setup(
                connection_factory,
                tmp_path,
                tenant,
                clock,
                *policies,
                url,
                model,
                verification_profiles=(PROFILES[0], profile),
                existing_goal_id=goal.goal_id,
            )
            service = host.goal_completion
            assert service.read_pursuit(p, identifier) == stopped
            assert host.work.read_saved(p, reply_work) == checkpoint
            employee, approver = (BrowserRoutes(runtime, policy, tmp_path) for policy in policies)
            worker = host.worker(
                principal=lambda t, actor: p if (t, actor) == (tenant, p.principal_id) else None
            )
        if product_resume:
            assert assert_assignment_views("apply_approved_change")["decision_id"] is None
            observe("approved")
        if verification_restart:
            from contextlib import nullcontext

            from fyralis.execution.goal_pursuit import (
                GoalPursuitRestartAuthorization,
                PursuitAllowance,
            )

            advance_until(
                lambda _, frame: (
                    frame and any(r.tool == POST and r.status == "completed" for r in frame.results)
                )
            )
            prior = service.read_pursuit(p, identifier)
            frame = host.work.read_saved(p, reply_work)
            assert not any(r.tool == READBACK for r in frame.results)
            if lost_ack:
                assert simulator["drop_next_comment_response"] is False
                assert (
                    len([item for item in simulator["writes"] if item[0].startswith("/rest")]) == 1
                )
            if model.business_deadline is not None:
                (written,) = [item for item in frame.results if item.tool == POST]
                assert written.observed_at < model.business_deadline
                clock._instant = model.business_deadline + timedelta(seconds=1)
            if product_resume:
                from fyralis.foundation import PursuitDispatchDenied

                host.verification_recovery_seconds = 180
                with monkeypatch.context() as injection:
                    capacity = "tool_limit" if lost_ack else "model_limit"

                    def interrupt(*_):
                        raise PursuitDispatchDenied(
                            "Verification window interrupted", reason=capacity
                        )

                    stage = "require_readback_capacity" if lost_ack else "reserve_model"
                    injection.setattr(host.work.runner, stage, interrupt)
                    service.advance_pursuit(p, identifier)
                stopped = service.read_pursuit(p, identifier)
                assert (
                    stopped.status == "needs_attention"
                    and stopped.wait_reason == "pursuit_" + capacity
                )
                admission = {
                    "kind": "resume_verification",
                    "command_id": "resume-exact-read",
                    "expected_version": stopped.version,
                }
                assert assert_assignment_views("resume_verification")["can_resume_verification"]
                observe("interrupted")
                if exercise_permissions:
                    grant = host.authority.grant(p, READBACK)
                    assert grant is not None
                    revoked = grant.model_copy(update={"revoked": True})
                    host.authority.put_grant(p, revoked, expected=grant)
                    try:
                        assert not assert_assignment_views(None).get("can_resume_verification")
                        employee.request("POST", control, admission, status=403)
                        observe("revoked")
                    finally:
                        host.authority.put_grant(p, grant, expected=revoked)
                    assert_assignment_views("resume_verification")
                    observe("restored")
                assert service.read_pursuit(p, identifier) == stopped
                browser_command = observe("resume-verification")
                if browser_command is not None:
                    assert browser_command["kind"] == admission["kind"]
                    assert browser_command["expected_version"] == admission["expected_version"]
                    admission = browser_command  # The next two requests replay the browser command.
                successor = employee.request("POST", control, admission)["goal_pursuit"]
                current_assignment = assert_assignment_views(None)["assignment"]
                assert current_assignment["pursuit_id"] == successor["pursuit_id"]
                observe("resuming")
                replay = employee.request("POST", control, admission)["goal_pursuit"]
                assert replay["pursuit_id"] == successor["pursuit_id"]
                assert replay["allowance"] == successor["allowance"]
                permit_deadline = successor["allowance"]["deadline"]
            else:
                employee.request(
                    "POST",
                    f"/api/work/{reply_work}/control",
                    {
                        "kind": "cancel",
                        "command_id": "retire-exhausted-work",
                        "expected_version": frame.version,
                    },
                )
                employee.request(
                    "POST",
                    control,
                    {
                        "kind": "cancel",
                        "command_id": "retire-exhausted-window",
                        "expected_version": prior.version,
                    },
                )
                retired = service.read_pursuit(p, identifier)
                permit = GoalPursuitRestartAuthorization(
                    authorization_id="readback-only",
                    predecessor_id=identifier,
                    goal_id=goal.goal_id,
                    goal_version=goal.version_id,
                    principal=p,
                    verification_only=True,
                    allowance=PursuitAllowance(
                        model_limit=1,
                        tool_limit=1,
                        deadline=clock.now() + timedelta(minutes=4),
                    ),
                )
                host.pursuit_restart_authorizer = lambda who, earlier, key: (
                    permit if (who, earlier, key) == (p, retired, permit.authorization_id) else None
                )
                successor = employee.request(
                    "POST",
                    control,
                    {
                        "kind": "restart",
                        "command_id": permit.authorization_id,
                        "authorization_id": permit.authorization_id,
                        "expected_version": retired.version,
                    },
                )["goal_pursuit"]
                permit_deadline = permit.allowance.deadline.isoformat()
            assert successor["verification"]["decision_id"] == decision_id
            assert successor["verification"]["invocation"]["tool"] == READBACK.model_dump()
            continuation_id = successor["pursuit_id"]
            before_read = len(simulator["calls"])

            def forbidden(*args):
                raise AssertionError("Saved verification requires no planning")

            model.propose = forbidden
            model.next = forbidden
            verification_phases = set()

            if interrupt_committed_verification:
                verifying = advance_until(lambda state, _: state.phase == "verify")
                assert verifying["assignment"]["pursuit_id"] == continuation_id
                assert verifying["active_work_id"] is None
                assert len(simulator["calls"]) == before_read
                verification_phases.add("verify")
                change = service.pursuits.change

                def lose_result(*args, **kwargs):
                    state = change(*args, **kwargs)
                    if args[4] == "verification_result":
                        raise RuntimeError("Lost reply after committing native verification")
                    return state

                with monkeypatch.context() as cut:
                    cut.setattr(service.pursuits, "change", lose_result)
                    stopped = service.advance_pursuit(p, continuation_id)
                assert (stopped.status, stopped.phase) == ("needs_attention", "verify")
                assert stopped.allowance.tool_calls == stopped.allowance.tool_limit == 1
                read_id = stopped.verification.invocation.command_id
                saved = service.pursuits.receipt(p, continuation_id, read_id, "verification_result")
                assert saved and saved["status"] == "completed"
                assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"

                runtime, host, _, _ = setup(
                    connection_factory,
                    tmp_path,
                    tenant,
                    clock,
                    *policies,
                    url,
                    model,
                    verification_profiles=(PROFILES[0], profile),
                    existing_goal_id=goal.goal_id,
                )
                service = host.goal_completion
                employee, approver = (
                    BrowserRoutes(runtime, policy, tmp_path) for policy in policies
                )
                worker = host.worker(
                    principal=lambda t, actor: p if (t, actor) == (tenant, p.principal_id) else None
                )
                assert service.read_pursuit(p, continuation_id) == stopped
                assert assert_assignment_views("resume_verification")["can_resume_verification"]
                command = {
                    "kind": "resume_verification",
                    "command_id": "replay-native-read",
                    "expected_version": stopped.version,
                }
                path_for_command = f"/api/goals/{goal.goal_id}/pursuits/{continuation_id}/commands"
                calls_after_read = tuple(simulator["calls"])
                resumed = employee.request("POST", path_for_command, command)["goal_pursuit"]
                assert resumed["pursuit_id"] == continuation_id
                assert resumed["phase"] == "verify" and resumed["status"] == "active"
                assert resumed["allowance"] == stopped.allowance.model_dump(mode="json")
                replayed = employee.request("POST", path_for_command, command)["goal_pursuit"]
                assert GoalPursuit.model_validate_json(canonical_json(replayed)) == (
                    GoalPursuit.model_validate_json(canonical_json(resumed))
                )
                assert tuple(simulator["calls"]) == calls_after_read

            def recovered(state, _):
                verification_phases.add(state.phase)
                return state.status == "achieved"

            runner = continue_with(model, host, clock) if continue_with else nullcontext()
            with runner:
                completed = advance_until(recovered)
            assert "verify" in verification_phases
            latest = service.read_pursuit(p, continuation_id)
            assert latest.allowance.model_calls == latest.allowance.tool_calls == 1
            assert service.read_pursuit(p, identifier).allowance == prior.allowance
            assert completed["earlier_runs"][0]["pursuit_id"] == identifier
            assert approver.request("GET", decision_path) == committed
            assert [(method, route) for method, route, _ in simulator["calls"][before_read:]] == [
                ("GET", f"/rest/api/3/issue/{ISSUE}"),
                ("GET", f"/rest/api/3/issue/{ISSUE}/comment/800"),
            ]
            assert simulator["comments"] == {ISSUE: [{"id": "800", "body": adf(COMMENT)}]}
            assert len([item for item in simulator["writes"] if item[0].startswith("/rest")]) == 1
            assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
            verified = [
                j
                for j in completed["jobs"]
                if j["request"]["goal_step"]["pursuit_id"] == continuation_id
            ]
            (job,) = verified
            assert job["model_calls"] == 0 and job["tool_calls"] == 1
            (result,) = job["results"]
            assert result["command_id"] in job["completion_commands"]
            assert json.loads(result["data_json"])["verified"] is True
            if interrupt_committed_verification:
                assert result["command_id"] == read_id
                assert [run.pursuit_id for run in service.pursuits.read_lineage(p, identifier)] == [
                    identifier,
                    continuation_id,
                ]
            if model.business_deadline is not None:
                from datetime import datetime

                assert datetime.fromisoformat(result["observed_at"]) > model.business_deadline
            assert BrowserRoutes(runtime, policies[0], tmp_path).request("GET", path) == completed
            if product_resume:
                assert assert_assignment_views(None) == completed
                originals = runtime.evidence.get_many(
                    p.tenant_id,
                    tuple(
                        EvidenceId(e) for e in completed["observation"]["verification_evidence_ids"]
                    ),
                    p,
                )
                assert any(result["command_id"] in source.candidate.content for source in originals)
            if exact_verification == "product-resume":
                from fyralis.providers import CodexCliConfig
                from fyralis.providers.product_ask_cli import (
                    ProductAskCliProvider,
                    parse_product_response,
                )

                provider = ProductAskCliProvider(CodexCliConfig())
                turns = []

                def answer_readback(turn):
                    turns.append(turn)
                    _, issued = provider._prepare_question(turn)
                    catalog = provider.render_payload(issued)["record_catalog"]
                    source = next(
                        (
                            item
                            for item in catalog["evidence"]
                            if result["command_id"] in item["content"]
                        ),
                        None,
                    )
                    assert source is not None, (
                        "The original Work readback must reach the issued Ask input"
                    )
                    assert COMMENT in source["content"]
                    return parse_product_response(
                        issued,
                        json.dumps(
                            {
                                "calls": [
                                    {
                                        "tool": "answer",
                                        "segments": [
                                            {
                                                "claim": COMMENT,
                                                "factual": True,
                                                "basis": [source["handle"]],
                                                "conditions": [],
                                                "uncertainty": [],
                                            }
                                        ],
                                        "coverage_statement": "Exact saved Jira verification.",
                                    }
                                ]
                            }
                        ),
                    )

                contacts = tuple(simulator["calls"])
                with monkeypatch.context() as scope:
                    from types import SimpleNamespace

                    scope.setattr(
                        runtime.semantic_loop, "_model", SimpleNamespace(deliberate=answer_readback)
                    )
                    reply = employee.ask(
                        work_id=identifier,
                        message="What did the independent Jira readback verify?",
                        request_id="ask-about-verified-jira-readback",
                    )
                    reopened = BrowserRoutes(runtime, policies[0], tmp_path).request(
                        "GET",
                        "/api/ask/" + reply["conversation_id"],
                    )
                assert reply["status"] == "completed" and reply["message_work_id"] == identifier
                assert reply["segments"] == reopened["segments"]
                (segment,) = reply["segments"]
                assert segment["text"] == COMMENT
                (citation,) = segment["citations"]
                assert (
                    citation["evidence_id"] in completed["observation"]["verification_evidence_ids"]
                )
                assert len(turns) == 1 and tuple(simulator["calls"]) == contacts
            (tmp_path / "native-verification-proof.json").write_text(
                json.dumps(
                    {
                        "original_path": path,
                        "url_query": query,
                        "goal": goal.goal_id,
                        "assignment": identifier,
                        "approval": decision_id,
                        "result": result,
                        "assignment_status": completed["assignment"]["status"],
                        "settings": {
                            "deadline": permit_deadline,
                            "started": clock.now().isoformat(),
                        },
                        "owner": str(owner.object_id),
                        "operator": str(operator.object_id),
                    },
                    indent=2,
                )
                + "\n"
            )
            if product_resume:
                observe("achieved")
            return
        if model.needs_partner_confirmation:
            detail = advance_until(lambda state, _: state.status == "needs_attention")
            current = service.read_pursuit(p, identifier)
            assert current.wait_reason == "goal_achievement_evidence_missing", current.message
            assert "Receive the partner confirmation" in current.message
            assert detail["assignment"]["status"] == "needs_attention"
            assert {row["key"]: row["assessment"] for row in detail["criteria"]} == {
                "jira-notice": "satisfied",
                "received-confirmation": "blocked",
            }
            assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
            assert simulator["comments"] == {ISSUE: [{"id": "800", "body": adf(COMMENT)}]}
            return
        completed = advance_until(lambda state, _: state.status == "achieved")
        assert completed["assignment"]["status"] == "achieved"
        assert completed["assignment"]["goal_id"] == goal.goal_id
        assert (
            completed["observation"]["evidence_ids"]
            and "Independent Jira readback" in completed["observation"]["finding"]
        )
        verified = next(
            job for job in completed["jobs"] if job["request"]["command_id"] == reply_work
        )
        readback = next(
            result for result in verified["results"] if result["tool"] == READBACK.model_dump()
        )
        assert readback["command_id"] in verified["completion_commands"]
        with connection_factory() as conn:
            polls = [
                row[0]
                for row in conn.execute(
                    "SELECT command_id FROM tool_execution.work_commands "
                    "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s "
                    "AND intent_json::jsonb->>'kind'='external_poll' ORDER BY command_id",
                    (str(tenant), str(p.principal_id), reply_work),
                )
            ]
            charges = Counter(
                row[0]
                for row in conn.execute(
                    "SELECT command_id FROM tool_execution.goal_pursuit_events "
                    "WHERE tenant_id=%s AND pursuit_id=%s AND kind='reserved' "
                    "AND payload->>'kind'='tool'",
                    (str(tenant), identifier),
                )
            )
        assert polls and all(charges[command_id] == 1 for command_id in polls)
        assert sum(charges.values()) == service.read_pursuit(p, identifier).allowance.tool_calls
        assert approver.request("GET", decision_path) == committed
        assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
        assert simulator["comments"] == {ISSUE: [{"id": "800", "body": adf(COMMENT)}]}
        saved_page = json.loads(json.loads(readback["data_json"])["content_json"])
        assert saved_page["issue"] == {"id": ISSUE, "key": model.issue_key}
        if exact_verification:
            assert json.loads(readback["data_json"])["verified"] is True
            assert saved_page["comments"] == simulator["comments"][ISSUE]
        cited = runtime.evidence.get_many(
            p.tenant_id,
            tuple(
                EvidenceId(identifier) for identifier in completed["observation"]["evidence_ids"]
            ),
            p,
        )
        assert any(readback["command_id"] in source.candidate.content for source in cited)
        actions = [(method, route) for method, route, _ in simulator["calls"]]
        write = ("POST", f"/rest/api/3/issue/{ISSUE}/comment")
        read = (
            "GET",
            f"/rest/api/3/issue/{ISSUE}/comment" + ("/800" if exact_verification else ""),
        )
        assert actions.count(write) == 1 and actions.index(write) < actions.index(read)
        if exact_verification:
            assert actions.count(read) == 2  # Action confirmation and the separate Work check.
        # A fresh browser operator reads the same public projection, not an in-process frame.
        assert BrowserRoutes(runtime, policies[0], tmp_path).request("GET", path) == completed
        (tmp_path / "journey-proof.json").write_text(
            json.dumps(
                {
                    "original_work_link": f"/?{query}",
                    "original_assignment_api": path,
                    "goal_id": goal.goal_id,
                    "work_id": reply_work,
                    "proposal_attempts": len(model.proposals),
                    "rejected_verifier_scope": "company-files",
                    "rejected_slack_sender": "UMINAS",
                    "accepted_slack_sender": RECIPIENT,
                    "paused_without_read_or_charge": True,
                    "metered_external_polls": polls,
                    "decision_id": decision_id,
                    "committed_decision_version": committed["version"],
                    "simulated_jira_resource": ISSUE,
                    "native_comment_id": simulator["comments"][ISSUE][0]["id"],
                    "readback_command": readback["command_id"],
                    "outcome": completed["observation"],
                    "fresh_session_same_assignment": True,
                    "physical_model_contacts": 0,
                    "work_only_preview": True,
                },
                indent=2,
            )
            + "\n"
        )


def test_cold_committed_goal_verification_resumes_without_repeating_read(
    connection_factory,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
):
    test_goal_ask_recovers_and_verifies_on_original_assignment(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        monkeypatch,
        "product-resume-lost-ack",
        exercise_permissions=False,
        interrupt_committed_verification=True,
    )
