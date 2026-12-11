"""Evaluate the next action before delivering an ordinary Learning request."""

import asyncio
import json
from dataclasses import replace

import httpx2 as httpx
import pytest
from jsonschema import Draft202012Validator

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel, observed
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_native_learning_effect import native_effect


class ActionLearning(HumanLearning):
    """Script only the semantic choice; exercise real decoding and issuance."""

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        if request.human_need and request.human_need.answer_evidence_id:

            def reply(seed):
                tool = prepare(seed)

                def submit_reply(output):
                    context = tool.current()
                    effect = native_effect(output, context)
                    effect["next_action"] = {
                        "evidence_needed": "A checked register entry after the signed report.",
                        "chosen": "wait",
                        "options": [
                            {
                                "kind": "wait",
                                "status": "ready",
                                "reason": "The signed report is saved and register confirmation is pending.",
                            }
                        ],
                    }
                    result, issues = decode_learning_effect(
                        {"result": effect},
                        context,
                        require_next_action=True,
                    )
                    assert result is not None and not issues, issues
                    return tool.submit(result)

                return replace(tool, submit=submit_reply)

            return super().run_learning_pass_with_tools(request, select, reply, **kwargs)

        def prepare_action(seed):
            tool = prepare(seed)

            def submit(output):
                context = tool.current()
                record = next(
                    entry
                    for trajectory in context.trajectories
                    for entry in trajectory.entries
                    if "Today" in entry.statement
                )
                scope = {
                    "entry_version_id": record.entry_version_id,
                    "quote": record.statement.split("Today: ", 1)[1],
                }
                recorded = "already recorded" in record.statement
                permitted = "permit allows" in record.statement
                finance = "statement" in record.statement
                choice = (
                    "use_record" if recorded else "assign" if permitted else "request_authorization"
                )
                person = output.human_question.recipient_object_id
                readiness = scope
                if finance:
                    earlier_work = output.human_question.routing_observations[0]
                    readiness = earlier_work.model_dump(mode="json")
                    assert readiness != scope
                candidates = [
                    {
                        "kind": "use_record",
                        "status": "ready" if recorded else "unavailable",
                        "reason": "The current record says whether a result exists.",
                        "observations": [scope],
                    },
                    {
                        "kind": "assign",
                        "status": "ready" if permitted else "blocked",
                        "reason": "A bounded check would produce the missing result.",
                        "unmet_prerequisite": None if permitted else "Current work authorization.",
                        "recipient_object_id": person if permitted else None,
                        "observations": [readiness],
                    },
                    {
                        "kind": "ask",
                        "status": "ready",
                        "recipient_object_id": person,
                        "reason": "An employee can explain who signs off.",
                    },
                ]
                if choice == "request_authorization":
                    candidates.append(
                        {
                            "kind": choice,
                            "status": "ready",
                            "reason": "The site lead must authorize the work.",
                        }
                    )
                action = {
                    "evidence_needed": "A current supported result for the case.",
                    "chosen": choice,
                    "options": candidates,
                    "assignment": (
                        {"operation": "finance_review" if finance else "count"}
                        if choice == "assign"
                        else None
                    ),
                }
                effect = native_effect(output, context)
                schema = Draft202012Validator(
                    learning_effect_schema(
                        context=context,
                        require_next_action=True,
                    )
                )
                assert not schema.is_valid(effect)
                rejected, issues = decode_learning_effect(
                    {"result": effect},
                    context,
                    require_next_action=True,
                )
                assert rejected is None and issues[0]["path"] == "/result/next_action"
                effect["next_action"] = action
                question = output.human_question.model_dump(mode="json")
                if choice == "assign":
                    question["question"] = "Sign and approve the final record yourself."
                    question["observation_to_record"] = "Approve the record."
                    effect["human_question"] = question
                    # Before correcting, the same supplied evidence must prevent a
                    # general question about sign-off from displacing the ready task.
                    wrong = {
                        **effect,
                        "human_question": output.human_question.model_dump(mode="json"),
                        "next_action": {**action, "chosen": "ask", "assignment": None},
                    }
                    rejected, issues = decode_learning_effect(
                        {"result": wrong},
                        context,
                        require_next_action=True,
                    )
                    assert rejected is None and "ready assignment" in str(issues)
                    unrelated = {
                        **action,
                        "assignment": {
                            **action["assignment"],
                            "target_object_id": person,
                        },
                    }
                    rejected, issues = decode_learning_effect(
                        {"result": {**effect, "next_action": unrelated}},
                        context,
                        require_next_action=True,
                    )
                    assert rejected is None and "issued case or work subject" in str(issues)
                schema.validate(effect)
                result, issues = decode_learning_effect(
                    {"result": effect},
                    context,
                    require_next_action=True,
                )
                assert result is not None and not issues, issues
                return tool.submit(result)

            return replace(tool, submit=submit)

        return super().run_learning_pass_with_tools(request, select, prepare_action, **kwargs)


@pytest.mark.parametrize(
    ("record", "choice", "instruction", "grant"),
    [
        ("Today: the permit allows a count of the staged bags.", "assign", "Count", True),
        (
            "Today: the checked bag count is already recorded as 800. The permit allows another count.",
            "use_record",
            None,
            True,
        ),
        (
            "Today: the loading supervisor has withheld permission for a count.",
            "request_authorization",
            None,
            True,
        ),
        ("Today: the permit allows a count of the staged bags.", "assign", None, False),
        (
            "Today: the permit allows checking the bank statement; the posting is unverified.",
            "assign",
            "Review",
            True,
        ),
    ],
)
def test_inquiry_action_uses_current_evidence_and_only_issues_bounded_work(
    record,
    choice,
    instruction,
    grant,
    connection_factory,
    tenant,
    instant,
):
    ceo = principal(tenant)
    employee = ceo.model_copy(update={"principal_id": PrincipalId("maya-next-action")})
    identity = {}
    model = ActionLearning()

    def authorize(actor, owner):
        if owner == identity["company"]:
            if actor == ceo:
                return GoalDeclarationGrant(
                    actor_object_id=identity["ceo"], may_assign_field_observation=grant
                )
            if actor == employee:
                return GoalDeclarationGrant(actor_object_id=identity["employee"])
        return None

    def compose():
        return compose_runtime(
            connection_factory,
            NoModel(),
            identity_model=NoModel(),
            scientific_learning_model=model,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=authorize,
            clock=FrozenClock(instant),
        )

    app = compose()
    target = "Invoice T-940" if "bank statement" in record else "Shipment W90 line 2"
    company = register_object(
        app.objects, tenant, target, "action-company", kind=ObjectKind.ORGANIZATION
    )
    maya = register_object(app.objects, tenant, "Maya", "action-maya", kind=ObjectKind.PERSON)
    operator = register_object(app.objects, tenant, "CEO", "action-ceo", kind=ObjectKind.PERSON)
    identity.update(company=company.object_id, employee=maya.object_id, ceo=operator.object_id)
    observed(
        app,
        ceo,
        company,
        target + ": Maya counted the prior shipment and checked the previous bank export.",
        "action-history",
        (maya,),
    )
    observed(app, ceo, company, target + ": " + record, "current-action-record")
    result = app.human_inquiries.discover(ceo, "choose-next-action")
    (settled,) = result.outcomes
    (inquiry,) = settled.investigation_ids

    restored = compose()
    with connection_factory() as c:
        (saved,) = c.execute(
            "SELECT response_json FROM semantic_runs.attempts WHERE tenant_id=%s AND semantic_run_id=%s "
            "AND status='completed'",
            (tenant, settled.seed_id),
        ).fetchone()
    assert saved["next_action"]["chosen"] == choice
    if choice == "assign":
        assert saved["next_action"]["assignment"]["target_object_id"] == company.object_id
    scope = restored.investigations.read_current_with_state_evidence(ceo, (inquiry,))
    if choice == "request_authorization":
        assert (
            scope[0][0].next_needed
            == "Obtain authorization to proceed. Current work authorization."
        )
    if choice == "use_record":
        with connection_factory() as c:
            identifiers = tuple(
                EvidenceId(row[0])
                for row in c.execute(
                    "SELECT evidence_id FROM semantic_runs.investigation_seed_evidence "
                    "WHERE tenant_id=%s AND investigation_id=%s",
                    (tenant, inquiry),
                )
            )
        sources = restored.evidence.get_many(tenant, identifiers, ceo)
        assert any("already recorded as 800" in source.candidate.content for source in sources)

    api = ProductHumanInquiryHttpApp(
        restored.human_inquiries,
        authenticate=lambda headers: (
            employee if headers.get("authorization") == "Bearer employee" else None
        ),
    )

    async def signed_exchange():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api),
            base_url="http://test",
            headers={"Authorization": "Bearer employee"},
        ) as client:
            response = await client.get("/human-questions")
            assert response.status_code == 200, response.text
            if instruction is None:
                assert response.json()["items"] == []
                return None
            (card,) = response.json()["items"]
            assert card["question"].startswith(instruction)
            assert target in card["question"]
            assert "permit allows" not in card["question"]
            assert "approve the final record" not in json.dumps(card)
            assert card["investigation_id"] == inquiry
            assert card["question_id"] == settled.seed_id
            assert card["action"]["target_object_id"] == company.object_id
            assert card["action"]["operation"] == (
                "finance_review" if instruction == "Review" else "count"
            )
            assert (
                card["action"]["expected_result"] == card["human_question"]["observation_to_record"]
            )
            answer = await client.post(
                f"/human-questions/{settled.seed_id}/replies",
                json={
                    "command_id": "signed-check",
                    "response_text": "Alpen: Maya completed the check and recorded the result in the signed report.",
                },
            )
            assert answer.status_code == 200, answer.text
            return answer.json()

    answer = asyncio.run(signed_exchange())
    assert restored.human_inquiries.discover(ceo, "choose-next-action").replayed
    if answer is not None:
        assert answer["question_id"] == settled.seed_id
        with connection_factory() as c:
            (stored,) = c.execute(
                "SELECT issued_action FROM semantic_runs.human_requests WHERE tenant_id=%s AND question_id=%s",
                (tenant, answer["question_id"]),
            ).fetchone()
        assert stored["target_object_id"] == company.object_id
        original = restored.evidence.get(tenant, EvidenceId(answer["evidence_id"]), ceo)
        assert original is not None
        attributes = dict(original.candidate.attributes)
        assert attributes["action_target_object_id"] == company.object_id
        assert attributes["question_id"] == settled.seed_id
        reviewed = restored.human_inquiries.process_answer(
            ceo,
            EvidenceId(answer["evidence_id"]),
            runner=SharedIdentityBatchRunner(restored, NoModel(), CONFIG),
        )
        assert reviewed.result.status == "completed"
        assert reviewed.investigation_id == answer["investigation_id"] == inquiry


def test_native_mcp_requires_a_decision_then_accepts_the_scoped_correction():
    from tests.providers.test_human_question_value import VALUE, context_and_effect
    from tests.providers.test_learning_phase_deadlines import _native, _question

    context, effect = context_and_effect()
    context = context.model_copy(update={"seed_id": "seed"})
    accepted = []

    def submit(output):
        accepted.append(output)
        return {"status": "accepted", "outcome": {"disposition": "investigation"}}

    question = replace(
        _question(),
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: accepted[-1] if accepted else None,
    )
    effect["human_question"]["value"] = VALUE
    effect["human_question"]["question"] = "Please sign off the receiving note for us."

    async def actor(sdk):
        selected = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        assert not selected.is_error, selected.structured_content
        seed = selected.structured_content["seed_ids"][0]
        prepared = selected.structured_content["prepared_question"]
        (recipient,) = prepared["question_recipients"]
        (reference,) = recipient["state_entry_version_ids"]
        observed_record = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": seed,
                "entry_version_ids": [reference],
            },
        )
        assert not observed_record.is_error
        effect["observations"][0]["entry_version_id"] = reference
        effect["human_question"]["routing_observations"][0]["entry_version_id"] = reference
        effect["human_question"]["recipient_object_id"] = recipient["object_id"]
        draft = {"seed_id": seed, "result": effect}
        refused = await sdk.call_tool("submit_learning_result", draft)
        assert "/result/next_action" in json.dumps(refused.structured_content)
        assert accepted == []
        effect["next_action"] = {
            "evidence_needed": "Find where the existing receiving note can be accessed.",
            "chosen": "ask",
            "options": [
                {
                    "kind": "ask",
                    "status": "ready",
                    "reason": "Maya can share the location.",
                    "recipient_object_id": recipient["object_id"],
                },
                {"kind": "assign", "status": "unavailable", "reason": "The note already exists."},
                {
                    "kind": "use_record",
                    "status": "unavailable",
                    "reason": "The note is unavailable to this inquiry.",
                },
            ],
        }
        accepted_result = await sdk.call_tool("submit_learning_result", draft)
        assert accepted_result.structured_content["status"] == "accepted", accepted_result

    _native([0.0], question, actor)
    (settled,) = accepted
    assert settled.next_action.chosen == "ask"
    assert settled.human_question.recipient_object_id == "maya"
    assert settled.human_question.question.startswith("Can you share existing records")
    assert "sign off" not in settled.human_question.question
