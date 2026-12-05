"""Signed native Ask authorizes and recovers the exact selected workspace case."""

import asyncio

from fyralis.app.staff_case_activation import ReviewPending
from fyralis.product.workflow_workspace import (
    WorkflowWorkspaceCase,
    WorkflowWorkspaceDetail,
    WorkspaceMeasure,
)
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.product.test_unified_ask import ask, request


def test_signed_workspace_case_follow_up_correction_and_reopen(scene):
    host = scene.app._app._ask
    turns = []
    allowed = True
    snapshot = "snapshot-4"
    selected = {
        "subscription_id": "collections-finance",
        "snapshot_id": snapshot,
        "case_id": "invoice-218",
    }

    def read(principal, subscription_id, snapshot_id, case_id):
        if (
            not allowed
            or principal != scene.viewer
            or (subscription_id, case_id) != (selected["subscription_id"], selected["case_id"])
        ):
            raise PermissionError
        if snapshot_id is not None and snapshot_id != snapshot:
            raise ReviewPending("The projection changed")
        return WorkflowWorkspaceDetail(
            kind="collections",
            label="Collections",
            status="available",
            setup_available=False,
            subscriptions=(),
            reporting_timezone="Asia/Kathmandu",
            coverage="current",
            subscription_id=subscription_id,
            snapshot_id=snapshot,
            selection_id=case_id,
            selected_case=WorkflowWorkspaceCase(
                case_id=case_id,
                key=(case_id,),
                status="open",
                due_at=None,
                work_ids=(),
                work_links=(),
                next_actor="Finance",
                reports=(),
                evidence=(),
                reply_review_available=False,
                measures=(
                    WorkspaceMeasure(label="Invoice balance", value="150000", unit="NPR"),
                    WorkspaceMeasure(
                        label="Remaining promise",
                        value="100000" if snapshot == "snapshot-4" else "50000",
                        unit="NPR",
                    ),
                ),
            ),
        )

    def interpret(*, message, context):
        turns.append((message, context))
        case = context["selected_data"]["facts"]["case"]
        value = next(
            measure["value"]
            for measure in case["measures"]
            if measure["label"] == "Remaining promise"
        )
        return {"route": "data", "reply": f"The remaining promise is NPR {value}."}

    host._workspace_reader = read
    host._interpret_turn = interpret

    async def journey():
        nonlocal snapshot, allowed
        text = "How much is still promised?"
        thread_id = "collections-exact-case"
        thread_url = f"/ask/threads/{thread_id}"
        base = {"thread_id": thread_id, "question": text, "message_text": text}
        draft = {
            "thread_id": thread_id,
            "draft": "What do Finance's postings show?",
            "revision": 0,
            "workspace_scope": selected,
        }
        status, _ = await request(scene.app, scene.headers, "/ask/threads/draft", "POST", draft)
        assert status == 200
        status, saved = await request(scene.app, scene.headers, thread_url)
        assert (
            status == 200
            and saved["draft"] == draft["draft"]
            and saved["workspace_scope"] == selected
        )
        first = await ask(
            scene.app,
            scene.headers,
            base | {"request_id": "scoped-first", "workspace_scope": selected},
        )
        assert first["workspace_scope"] == selected
        follow = "And why is the invoice balance different?"
        second = await ask(
            scene.app,
            scene.headers,
            base
            | {
                "request_id": "scoped-second",
                "parent_request_id": first["conversation_id"],
                "question": follow,
                "message_text": follow,
            },
        )
        assert second["answer"] == first["answer"]
        assert turns[1][1]["selected_data"]["facts"]["case"]["measures"][0]["value"] == "150000"
        assert text in turns[1][1]["conversation"]
        assert first["answer"] in turns[1][1]["conversation"]
        status, reopened = await request(scene.app, scene.headers, thread_url)
        assert status == 200
        assert reopened["workspace_scope"] == selected
        assert [item["query"] for item in reopened["messages"]] == [text, follow]
        assert len(turns) == 2
        store = scene.runtime.answering.product_requests
        stored = store.read(scene.viewer, second["conversation_id"])
        assert stored["question_request"]["workspace_scope"] == selected
        mixed = base | {
            "parent_request_id": second["conversation_id"],
            "workspace_scope": selected | {"case_id": "different"},
        }
        status, error = await request(scene.app, scene.headers, "/ask", "POST", mixed)
        assert (status, error["error"]) == (409, "workspace_scope_changed")
        forged = base | {
            "parent_request_id": second["conversation_id"],
            "workspace_scope": selected | {"facts": {"balance": "0"}},
        }
        assert (await request(scene.app, scene.headers, "/ask", "POST", forged))[0] == 400
        snapshot = "snapshot-5"
        status, reopened = await request(scene.app, scene.headers, thread_url)
        assert (
            status == 200
            and reopened["workspace_scope_expired"]
            and reopened["draft"] == draft["draft"]
        )
        assert all(item["saved_reply_unavailable"] for item in reopened["messages"])
        status, expired = await request(
            scene.app,
            scene.headers,
            "/ask",
            "POST",
            base | {"parent_request_id": second["conversation_id"]},
        )
        assert (status, expired["error"]) == (409, "workspace_scope_expired")
        assert len(turns) == 2
        status, current = await request(scene.app, scene.headers, thread_url + "/scope")
        assert status == 200 and current == (selected | {"snapshot_id": snapshot})
        correction = "Correction, Finance posted another payment. What remains now?"
        third = await ask(
            scene.app,
            scene.headers,
            base
            | {
                "request_id": "scoped-third",
                "parent_request_id": second["conversation_id"],
                "question": correction,
                "message_text": correction,
                "workspace_scope": current,
            },
        )
        assert third["answer"] == "The remaining promise is NPR 50000."
        history = turns[2][1]["conversation"]
        assert text in history and follow in history and first["answer"] not in history
        status, reopened = await request(scene.app, scene.headers, thread_url)
        assert status == 200 and reopened["workspace_scope"] == current
        assert [item["query"] for item in reopened["messages"]] == [text, follow, correction]
        allowed = False
        for path in (
            thread_url,
            thread_url + "/scope",
            "/ask/" + third["conversation_id"],
            "/ask/" + third["conversation_id"] + "/events",
        ):
            assert (await request(scene.app, scene.headers, path))[0] == 403
        status, listing = await request(scene.app, scene.headers, "/ask/threads")
        assert status == 200 and all(item["thread_id"] != thread_id for item in listing["threads"])
        assert len(turns) == 3

    asyncio.run(journey())


def test_real_workspace_reader_recovers_signed_ask_after_posting_revision(
    postgres_database_url, tmp_path
):
    from copy import deepcopy
    from datetime import UTC, datetime
    from urllib.parse import urlencode

    from psycopg_pool import ConnectionPool

    from fyralis.app.database_scope import reset_pool_connection
    from fyralis.app.staff_preset_runtime import StaffPresetInputs
    from fyralis.foundation import FrozenClock
    from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
    from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
    from tests.support.staff_workflow_qualification_journey import records, upload_set

    class ReadOnlyAnswer(NoModel):
        def __init__(self):
            self.turns = []

        def interpret_ask_turn(self, *, message, context):
            self.turns.append((message, context))
            assert context["selected_data"]["domain"] == "collections"
            return {
                "route": "data",
                "reply": "The signed Finance export contains the current case postings.",
            }

    async def journey(connect):
        fixture = _CASES["collections"]
        model = ReadOnlyAnswer()
        no_model = NoModel()
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
            ask_model=model,
            work_model=no_model,
            author_model=no_model,
            sources=("company-records",),
            staff=tuple(fixture["staff"]),
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            filename: {
                                "resource_id": "company-records",
                                "artifact_id": "fresh-" + filename,
                            }
                            for filename in fixture["fresh"]
                        },
                        "staff": {
                            role: role for role in fixture["business_checks"]["required_roles"]
                        },
                    }
                )
            },
        )
        owner = await host.session(host.owner, shaurya_workspace=True)
        employee = await host.session(fixture["staff"][0], shaurya_workspace=True)
        legacy = await host.session(host.owner)
        importer = await host.session(IMPORTER)
        principal = host.principals[host.owner]
        base = "/api/work/staff-cases"
        originals = await upload_set(host, importer, fixture["fresh"], "fresh")
        preview = (await _start(owner, "collections"))["staff_case_preview"]
        subscription, _ = await owner("POST", base + "/confirm", {"token": preview["token"]})
        sid = subscription["subscription_id"]
        host.work.staff_cases.poll(principal)
        (case, *_) = (await owner("GET", base + "/" + sid))[0]["cases"]
        case_id = case["case_id"]
        page = (
            base
            + "/workspace/collections?"
            + urlencode({"subscription_id": sid, "case_id": case_id})
        )
        initial, _ = await owner("GET", page)
        scope = {"subscription_id": sid, "case_id": case_id, "snapshot_id": initial["snapshot_id"]}
        thread_id = "ask-real-finance-case"
        thread = "/api/ask/threads/" + thread_id

        async def send(command, text, *, parent=None, scope_to_send=None, status=(200, 202)):
            body = {
                "request_id": command,
                "thread_id": thread_id,
                "question": text,
                "message_text": text,
            }
            if parent is not None:
                body["parent_request_id"] = parent
            if scope_to_send is not None:
                body["workspace_scope"] = scope_to_send
            answer, _ = await owner("POST", "/api/ask", body, status=status)
            for _ in range(30):
                if answer.get("status") not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.02)
                answer, _ = await owner(
                    "GET", "/api/ask/" + answer["conversation_id"], status=(200, 202)
                )
            return answer

        first = await send(
            "actual-source-first", "What is recorded on this case?", scope_to_send=scope
        )
        assert first["status"] == "completed", first
        linked = {
            (ref["evidence_id"], ref["revision"]): set(ref["rows"])
            for ref in first["workspace_sources"]
        }
        for original in initial["selected_case"]["evidence"]:
            assert set(original["rows"]) <= linked[(original["evidence_id"], original["revision"])]
        assert first["workspace_work_ids"] == case["work_ids"]
        assert model.turns[0][1]["selected_data"]["facts"]["case"] == initial["selected_case"]
        second = await send(
            "actual-source-follow",
            "Who does it say owes a response?",
            parent=first["conversation_id"],
        )
        assert second["workspace_scope"] == scope
        assert "What is recorded on this case?" in model.turns[1][1]["conversation"]
        await employee("GET", thread, status=403)
        await legacy("GET", thread, status=403)

        filename, movement = fixture["revisions"][0]
        dataset = deepcopy(fixture["fresh"])
        dataset[filename].append(movement)
        previous = originals[filename]
        upload = host.source_payload(
            previous.resource_id,
            previous.artifact_id,
            records(dataset[filename]),
            previous.logical_revision,
        )
        replacement, _ = await importer(
            "POST", "/api/artifacts", upload.model_dump(mode="json"), status=201
        )
        rejected = await send(
            "stale-workspace-send",
            "What did the later payment change?",
            parent=second["conversation_id"],
            status=409,
        )
        assert rejected["error"] == "workspace_scope_expired" and len(model.turns) == 2
        host.work.staff_cases.poll(principal)
        fresh, _ = await owner("GET", thread + "/scope")
        assert fresh == scope | {"snapshot_id": (await owner("GET", page))[0]["snapshot_id"]}
        third = await send(
            "actual-source-corrected",
            "Use the new posting. What does the current source say?",
            parent=second["conversation_id"],
            scope_to_send=fresh,
        )
        assert replacement["artifact"]["evidence_id"] in {
            ref["evidence_id"] for ref in third["workspace_sources"]
        }
        reopened, _ = await owner("GET", thread)
        assert reopened["workspace_scope"] == fresh
        assert [item["conversation_id"] for item in reopened["messages"]] == [
            first["conversation_id"],
            second["conversation_id"],
            third["conversation_id"],
        ]
        assert reopened["messages"][0]["saved_reply_unavailable"]
        assert len(model.turns) == 3

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))


def test_source_only_ask_uses_exact_row_and_issues_no_work(scene):
    from fyralis.product.workflow_workspace_domains import DomainCell, DomainRecord, DomainSource

    thread_id = "source-row-ask"
    row_id = "source-row:invoice-without-work"
    issued = {
        "subscription_id": "collections-finance",
        "snapshot_id": "row-snapshot",
        "case_id": row_id,
    }
    record = DomainRecord(
        id=row_id,
        key=("invoice-7",),
        label="Finance invoice 7",
        status="outstanding",
        case_ids=(row_id,),
        source_record_id=row_id,
        native_case_id=None,
        in_current_cohort=True,
        cells=(DomainCell(id="balance", label="Invoice balance", value="1300", unit="NPR"),),
        source_refs=(
            DomainSource(
                resource_id="erp-finance",
                artifact_id="receipts",
                evidence_id="finance-7",
                logical_revision=4,
                row_numbers=(7,),
            ),
        ),
        work_ids=(),
        reports=(),
    )
    app = scene.app._app._ask
    app._work = object()

    def read(principal, subscription_id, snapshot_id, selector):
        assert principal == scene.viewer
        assert (subscription_id, snapshot_id, selector) == tuple(issued.values())
        return WorkflowWorkspaceDetail(
            kind="collections",
            label="Collections",
            status="available",
            setup_available=False,
            subscriptions=(),
            reporting_timezone="Asia/Kathmandu",
            coverage="current",
            subscription_id=subscription_id,
            snapshot_id=snapshot_id,
            selection_id=selector,
            selected_record=record,
        )

    def interpret(*, message, context):
        assert context["selected_workspace"] == {"work_preparation_available": False}
        facts = context["selected_data"]["facts"]
        assert "case" not in facts and "cases" not in facts
        assert facts["records"][0]["cells"][0]["value"] == "1300"
        if "Start" in message:
            return {"route": "action"}
        return {"route": "data", "reply": "NPR 1300 remains on the selected invoice."}

    app._workspace_reader = read
    app._interpret_turn = interpret

    async def journey():
        initial = "Start Work on this invoice."
        body = {
            "thread_id": thread_id,
            "question": initial,
            "message_text": initial,
            "workspace_scope": issued,
        }
        first = await ask(scene.app, scene.headers, body)
        assert first["status"] == "completed" and not first.get("message_receipt")
        follow = "What amount does the row show?"
        answer = await ask(
            scene.app,
            scene.headers,
            body
            | {
                "question": follow,
                "message_text": follow,
                "parent_request_id": first["conversation_id"],
            },
        )
        assert answer["answer"] == "NPR 1300 remains on the selected invoice."
        assert answer["workspace_sources"] == [
            {"evidence_id": "finance-7", "revision": 4, "rows": [7]}
        ]
        assert answer["workspace_work_ids"] == []

    asyncio.run(journey())
