"""Signed collections journey; labels are independent of the provider and records checker."""

import asyncio
from datetime import timedelta

from fyralis.connectors.operations.workflow_records import RecordCheck
from fyralis.execution import AskTurnIntent
from fyralis.tools import ArtifactRef, canonical_json
from tests.support.jagadamba_soak import SimulatedSoakClock
from tests.support.staff_teaching_journey import (
    RecordTeachingModel,
    ReplyThenReadModel,
    ask,
    command,
    qualification_artifact,
    refresh,
)
from tests.support.staff_workflow_host import mount_staff_workflow_host

TEACH = (
    "Teach a reusable dealer collections workflow. Use Finance's significant overdue accounts "
    "and its posted-cash allocations by dealer and invoice. Ask the responsible salesperson in "
    "WhatsApp for the amount promised, due date and what is holding up payment. Keep corrections "
    "with the invoice and follow up when due. Confirm payment only from posted cash in NPR. "
    "Reopen if Finance reverses an allocation."
)
QUESTION = "What amount and date has the dealer committed to, and what is holding up payment?"
ACTIVATE = (
    "Run this method for significant overdue accounts in the current Finance exports. "
    "Send to Sales. Stop reminders when paid and reopen on reversed payments."
)
QUESTION_TEMPLATE = "For {key_0}, invoice {key_1}, the open amount is NPR {value}. " + QUESTION


class AskModel:
    def interpret_ask_turn(self, *, message, context):
        assert message == TEACH and "teach_workflow" in context["workflows"]
        return AskTurnIntent(route="teach_workflow")


def rule(refs, comparison="le"):
    return RecordCheck.model_validate_json(
        canonical_json(
            {
                "sources": [
                    {
                        "source": refs[0].model_dump(mode="json"),
                        "keys": ["dealer", "invoice"],
                        "value": "amount",
                        "where": {"scope": "overdue"},
                        "unit": "currency",
                    },
                    {
                        "source": refs[1].model_dump(mode="json"),
                        "keys": ["dealer", "invoice"],
                        "value": "amount",
                        "where": {"state": "posted"},
                        "unit": "currency",
                        "row_id": "allocation",
                        "aggregate": "sum",
                    },
                ],
                "operation": "difference",
                "comparison": comparison,
                "threshold": "0",
            }
        )
    )


def receivable(dealer, invoice, amount):
    return {
        "dealer": dealer,
        "invoice": invoice,
        "amount": amount,
        "currency": "NPR",
        "scope": "overdue",
    }


def cash(dealer, invoice, amount, allocation, *, state="posted", currency="NPR"):
    return {
        "dealer": dealer,
        "invoice": invoice,
        "amount": amount,
        "allocation": allocation,
        "currency": currency,
        "state": state,
    }


async def upload(host, request, name, rows, revision=None):
    payload = host.source_payload("finance", name, rows, revision)
    response, _ = await request(
        "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
    )
    return ArtifactRef.model_validate_json(canonical_json(response["artifact"]))


async def run_to_wait(host, work_id):
    work = host.work.work
    principal = host.principals["operator"]
    for _ in range(12):
        state = work.tick(principal, work_id)
        if state.status in {"waiting", "failed", "needs_attention", "completed", "cancelled"}:
            break
    assert state.status == "waiting", (
        state.status,
        state.messages,
        [(r.tool.tool_id, r.feedback) for r in state.results],
    )
    return work, principal


async def finish_conversation(host, staff, work_id, expected_case, *, text):
    work, principal = await run_to_wait(host, work_id)
    inbox, _ = await staff("GET", "/api/work/staff-questions")
    candidates = [q for q in inbox["questions"] if q["case_id"] == expected_case]
    assert len(candidates) == 1, inbox
    q = candidates[0]
    assert q["recipient"] == "sales" and QUESTION in q["question"]
    path = "/api/work/staff-questions/" + q["question_id"]
    message = {"message_id": work_id, "text": text}
    response, _ = await staff("POST", path, message)
    assert response["reply"]["text"] == text
    assert (await staff("POST", path, message))[0] == response
    assert host.work.staff_question_intake.poll(principal, work_id)
    for _ in range(12):
        state = work.tick(principal, work_id)
        if state.status in {"completed", "failed", "waiting", "needs_attention", "cancelled"}:
            break
    assert state.status == "completed", (
        state.status,
        state.messages,
        [(r.tool.tool_id, r.feedback) for r in state.results],
    )
    assert any(i.key.startswith("staff-reply:") and text in i.content_json for i in state.inputs)
    assert any(
        r.tool.tool_id == "records.verify" and '"valid":true' in r.data_json for r in state.results
    )
    return q["question_id"]


def test_collections_from_signed_ask_with_two_way_staff_replies(
    postgres_database_url, tmp_path, instant, record_property
):
    _signed_collections_journey(
        postgres_database_url, tmp_path, instant, record_property, installments=False
    )


def test_collections_reviews_each_installment_through_posting_and_reversal(
    postgres_database_url, tmp_path, instant, record_property
):
    _signed_collections_journey(
        postgres_database_url, tmp_path, instant, record_property, installments=True
    )


def _signed_collections_journey(
    postgres_database_url, tmp_path, instant, record_property, *, installments
):
    from psycopg_pool import ConnectionPool

    from fyralis.app.database_scope import reset_pool_connection
    from fyralis.app.staff_cases import StaffCaseSubscription

    async def journey(connection_factory):
        clock = SimulatedSoakClock(instant)
        model = RecordTeachingModel("Dealer collection follow-up", QUESTION, "sales", None)
        active = None

        def planner(p, authoring_id, instruction):
            assert instruction == ACTIVATE and str(p.principal_id) == "operator"
            values = model.values(active, "current")
            values.pop("case")
            values.pop("question")
            slots = {}
            for i in range(len(active.sources)):
                for name, field in (
                    (f"artifact{i}", "artifact_id"),
                    (f"revision{i}", "logical_revision"),
                ):
                    del values[name]
                    slots[name] = {"check": "settlement", "index": i, "field": field}
            return StaffCaseSubscription.model_validate_json(
                canonical_json(
                    {
                        "authoring_id": authoring_id,
                        "opening": active.model_copy(update={"comparison": "gt"}).model_dump(
                            mode="json"
                        ),
                        "settlement": active.model_dump(mode="json"),
                        "values": values,
                        "source_slots": slots,
                        "case_slot": "case",
                        "progress_source": 1,
                        "text_slots": {"question": QUESTION_TEMPLATE},
                        "follow_up_seconds": 86400,
                        "ends_at": (clock.now() + timedelta(days=10)).isoformat(),
                    }
                )
            )

        def mount():
            return mount_staff_workflow_host(
                connection_factory,
                tmp_path,
                clock=clock,
                ask_model=AskModel(),
                work_model=ReplyThenReadModel(),
                author_model=model,
                sources=("finance",),
                staff=("sales", "controller"),
                case_planner=planner,
            )

        host = mount()
        owner, sales, importer = [
            await host.session(r) for r in ("operator", "sales", "source-importer")
        ]

        async def exports(prefix, dealer, invoice, due, paid):
            ar = await upload(
                host, importer, prefix + "-aging.csv", [receivable(dealer, invoice, due)]
            )
            movements = await upload(
                host, importer, prefix + "-posted.csv", [cash(dealer, invoice, paid, "receipt-1")]
            )
            return rule((ar, movements))

        model.rule = await exports("trial", "Sita Steel", "ST-17", "120", "20")
        other = await exports("blind", "Gandaki", "GK-09", "250", "65")
        active = await exports("daily", "Janaki", "JT-301", "100", "0")
        start = await ask(owner, TEACH, request_id="collections-teaching", thread_id="collections")
        assert start["instruction"] == TEACH
        assert (await sales("GET", "/api/work/staff-questions"))[0]["questions"] == []
        assert (
            await ask(owner, TEACH, request_id="collections-teaching", thread_id="collections")
        ) == start
        plan = await command(owner, start, "advance", command_id="propose")
        assert plan["phase"] == "review", (plan["phase"], plan["message"], plan["feedback"])
        trial = await command(
            owner, plan, "approve_trial", command_id="approve", values=plan["values"]
        )
        assert trial["phase"] == "trial", (
            trial["phase"],
            trial["message"],
            trial["preparation_feedback"],
        )
        await finish_conversation(
            host, sales, trial["trial_work_id"], model.case_id, text="Expect NPR 100 tomorrow."
        )
        saved = await refresh(owner, trial)
        assert saved["phase"] == "save_review"
        qid = "independent"
        expected = qualification_artifact(
            saved, qid, "key_1,key_2,value,status\nGandaki,GK-09,185,unmet\n"
        )
        test = await command(
            owner,
            saved,
            "qualify_case",
            command_id=qid,
            values=model.values(other, "second-trial"),
            expected_artifacts=[expected],
        )
        await finish_conversation(
            host, sales, test["qualification_trial_id"], "second-trial", text="NPR 185 next week."
        )
        test = await refresh(owner, test)
        assert test["qualification_status"] == "completed"
        record_property("independent_qualification", test["qualification_trial_id"])
        saved = await command(
            owner, test, "save_method", command_id="publish", scope=plan["draft"]["limits"]["scope"]
        )
        assert saved["phase"] == "reusable", (saved["phase"], saved["message"])
        reviewed, _ = await owner(
            "POST",
            "/api/work/staff-cases/preview",
            {
                "instruction": ACTIVATE,
                "authoring_id": saved["authoring_id"],
                "request_id": "daily-supervision",
            },
        )
        assert reviewed["method"] == saved["method"]
        record_property("published_method", canonical_json(saved["method"]))
        assert (await owner("GET", "/api/work/staff-cases"))[0]["subscription_ids"] == []
        confirmed, _ = await owner(
            "POST", "/api/work/staff-cases/confirm", {"token": reviewed["token"]}
        )
        path = "/api/work/staff-cases/" + confirmed["subscription_id"]

        def poll():
            host.work.staff_cases.poll(host.principals["operator"])

        async def case():
            response, _ = await owner("GET", path)
            assert len(response["cases"]) == 1, response
            return response["cases"][0]

        poll()
        row = await case()
        assert (row["key"], row["status"], row["value"]) == (["Janaki", "JT-301"], "open", "100")
        case_id, work_id = row["case_id"], row["work_ids"][0]
        first = (
            "The contractor is late. They promise NPR 60 tomorrow and NPR 30 in three days."
            if installments
            else "The contractor is late. They promise NPR 80 tomorrow. Handle sensitively."
        )
        question = await finish_conversation(host, sales, work_id, case_id, text=first)
        route = path + "/" + case_id + "/reply-review"
        terms = {
            "question_id": question,
            "message_id": work_id,
            "due_at": (instant + timedelta(days=1)).isoformat(),
            "amount": "80",
            "reason": "Contractor is late; sensitive relationship.",
        }
        if installments:
            terms.pop("due_at")
            terms.pop("amount")
            terms["installments"] = [
                {
                    "commitment_id": name,
                    "amount": amount,
                    "due_at": (instant + timedelta(days=days)).isoformat(),
                }
                for name, amount, days in (("first", "60", 1), ("second", "30", 3))
            ]
        originally_reviewed = (await owner("POST", route, terms))[0]["case"]
        assert originally_reviewed["status"] == "open"
        assert (await owner("POST", route, terms))[0]["case"] == originally_reviewed
        channel = "/api/work/staff-questions/" + question
        wrong = await host.session("controller")
        await wrong("POST", channel, {"message_id": "wrong", "text": "Paid in full."}, status=403)
        correction = (
            "Correction: the first installment is NPR 50 in two days."
            if installments
            else "Correction: NPR 60 in two days, when the contractor pays us."
        )
        await sales("POST", channel, {"message_id": "correction-1", "text": correction})
        corrected_date = (instant + timedelta(days=2)).isoformat()
        if installments:
            change = {"commitment_id": "first", "amount": "50", "due_at": corrected_date}
            terms = {**terms, "message_id": "correction-1", "installments": [change]}
            await owner("POST", route, {**terms, "installments": [change, change]}, status=422)
        else:
            terms.update(amount="60", message_id="correction-1", due_at=corrected_date)
        corrected = (await owner("POST", route, terms))[0]["case"]
        if installments:
            earlier, later = corrected["commitments"]
            assert earlier["message_id"] == "correction-1" and earlier["promised"] == "50"
            assert later == originally_reviewed["commitments"][1]
        assert [r["text"] for r in corrected["reports"]] == [first, correction]

        # Restart on the same files and DB after accepting the corrected promise.
        host = mount()
        owner, sales, importer = [
            await host.session(r) for r in ("operator", "sales", "source-importer")
        ]
        restored = await case()
        assert restored["reports"] == corrected["reports"]
        if installments:
            assert restored["commitments"] == corrected["commitments"]

        def progress(entry):
            return [
                (item["commitment_id"], item["status"], item["posted"])
                for item in entry["commitments"]
            ]

        clock.elapsed_seconds = 86400
        poll()
        assert (await case())["work_ids"] == [work_id]
        clock.elapsed_seconds = 2 * 86400 + 1
        movements = [
            cash("Janaki", "JT-301", "40", "R1"),
            cash("Other", "JT-301", "60", "R2"),
            cash("Janaki", "JT-301", "60", "R3", state="pending"),
        ]
        source = await upload(host, importer, "daily-posted.csv", movements, 1)
        poll()
        partial = await case()
        assert partial["status"] == "open" and partial["value"] == "60"
        assert len(partial["work_ids"]) == 2 and source.logical_revision == 2
        followup = partial["work_ids"][-1]
        await run_to_wait(host, followup)
        inbox, _ = await sales("GET", "/api/work/staff-questions")
        actual = [q for q in inbox["questions"] if q["case_id"] == case_id]
        assert len(actual) == 2
        assert {q["question"] for q in actual} == {
            f"For Janaki, invoice JT-301, the open amount is NPR {n}. " + QUESTION
            for n in ("100", "60")
        }
        if installments:
            assert progress(partial) == [("first", "missed", "40"), ("second", "pending", "0")]
        else:
            assert (
                partial["progress"]["status"] == "missed" and partial["progress"]["posted"] == "40"
            )
        tranche = cash("Janaki", "JT-301", "20", "R4")
        await upload(host, importer, "daily-posted.csv", [*movements, tranche], 2)
        poll()
        kept = await case()
        assert (kept["value"], kept["status"]) == ("40", "open")
        if installments:
            assert progress(kept) == [("first", "kept", "50"), ("second", "partial", "10")]
        else:
            assert (kept["progress"]["status"], kept["progress"]["posted"]) == ("kept", "60")
        movement2 = cash("Janaki", "JT-301", "40", "R5")
        await upload(host, importer, "daily-posted.csv", [*movements, tranche, movement2], 3)
        poll()
        closed = await case()
        assert (closed["value"], closed["status"]) == ("0", "verified")
        assert closed["sources"][-1]["logical_revision"] == 4
        if installments:
            assert progress(closed) == [("first", "kept", "50"), ("second", "kept", "30")]
        clock.elapsed_seconds += 86400
        poll()
        assert (await case())["work_ids"] == partial["work_ids"]
        await upload(
            host,
            importer,
            "daily-posted.csv",
            [*movements, tranche, movement2, cash("Janaki", "JT-301", "-60", "REV4")],
            4,
        )
        poll()
        reopened = await case()
        assert (reopened["status"], reopened["value"]) == ("open", "60")
        assert reopened["case_id"] == case_id and reopened["reports"] == corrected["reports"]
        if installments:
            assert progress(reopened) == [("first", "missed", "40"), ("second", "missed", "0")]
        assert len(reopened["work_ids"]) == 3
        await run_to_wait(host, reopened["work_ids"][-1])
        reopened_inbox, _ = await sales("GET", "/api/work/staff-questions")
        outreach = [q for q in reopened_inbox["questions"] if q["case_id"] == case_id]
        history, _ = await owner("GET", f"{path}/{case_id}/questions")
        questions = history["questions"]
        assert len(questions) == 3
        assert sum("NPR 60." in q["question"] for q in questions) == 2
        (retired,) = [q for q in questions if q.get("closed")]
        assert retired["question_id"] == next(
            q["question_id"] for q in actual if "NPR 60." in q["question"]
        )
        assert {q["question_id"] for q in outreach} == {
            q["question_id"] for q in questions if not q.get("closed")
        }
        record_property("case_id", case_id)
        record_property(
            "source_revisions",
            canonical_json(
                [1, source.logical_revision, 3, 4, reopened["sources"][-1]["logical_revision"]]
            ),
        )
        record_property(
            "reconciliation", canonical_json([partial["value"], closed["value"], reopened["value"]])
        )
        record_property(
            "signed_corrections", canonical_json([r["text"] for r in reopened["reports"]])
        )

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=16, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=10)
        asyncio.run(journey(pool.connection))
