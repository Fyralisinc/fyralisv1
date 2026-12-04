"""Signed shared-tenant rehearsal with one real-model turn per prompt in live mode."""

import asyncio
import json
import os
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.app.staff_question_work import READ
from fyralis.execution import AskTurnIntent
from fyralis.foundation import FrozenClock
from fyralis.product.staff_cases import StaffCasePreview, requested_staff_preset
from fyralis.tools import ArtifactRef, PostgresToolAuthority
from tests.product.test_staff_workflow_presets import NoModel, _run_work, _start
from tests.support.staff_preset_live import CORPUS, LIVE_PROOF_ENV, routing_model, write_json
from tests.support.staff_preset_stress import STRESS
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records

CASE_PATH = "/api/work/staff-cases"
SOURCES = {
    "collections": "finance-exports",
    "orders": "commercial-exports",
    "lost_sales": "commercial-exports",
    "dispatch": "plant-exports",
    "management": "plant-exports",
    "daily": "plant-exports",
}
UNVERIFIED = {
    "collections": "The dealer says the full balance has gone out. Finance has not confirmed it.",
    "orders": "The driver says the rest arrived too. I have not seen the signed acceptance.",
    "lost_sales": "I heard trading has recovered. I do not have the posted numbers.",
    "dispatch": "The transporter says nothing is missing. Receiving has not signed the balance.",
    "management": "This is a possible cause only. No signed measurement confirms it.",
    "daily": "I was told the stock difference is gone. The movements have not been posted.",
}


class NativeRouter:
    def __init__(self):
        self.seen = []

    def interpret_ask_turn(self, *, message, context):
        assert set(context["staff_presets"]) == set(SOURCES)
        (turn,) = [key for key, wording in STRESS.messages.items() if wording == message]
        self.seen.append(turn)
        return AskTurnIntent(route="staff_preset", staff_preset=turn.split("-", 1)[1])


@dataclass
class Case:
    fixture: dict
    tables: dict = field(init=False)
    originals: dict[str, ArtifactRef] = field(default_factory=dict)
    preview: StaffCasePreview | None = None
    path: str = ""
    case_id: str = ""
    work_id: str = ""
    values: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.tables = deepcopy(self.fixture["fresh"])

    def file(self, filename):
        name = self.fixture["id"]
        return SOURCES[name], name + "-" + filename


async def _post_source(host, importer, case, filename, *, replay=False):
    resource, artifact = case.file(filename)
    prior = case.originals.get(filename)
    upload = host.source_payload(
        resource,
        artifact,
        records(case.tables[filename]),
        prior.logical_revision if prior else None,
    ).model_dump(mode="json")
    posted, _ = await importer("POST", "/api/artifacts", upload, status=201)
    ref = ArtifactRef.model_validate(posted["artifact"])
    assert ref.logical_revision == (prior.logical_revision + 1 if prior else 1)
    if replay:
        resent, _ = await importer("POST", "/api/artifacts", upload, status=201)
        assert resent["artifact"] == posted["artifact"]
    case.originals[filename] = ref


async def _ask(owner, turn):
    message = STRESS.messages[turn]
    assert requested_staff_preset(message) is None
    result, _ = await owner(
        "POST",
        "/api/ask",
        {
            "mode": "auto",
            "question": message,
            "message_text": message,
            "request_id": turn,
            "thread_id": turn,
        },
        status=(200, 202),
    )
    path = "/api/ask/" + result["conversation_id"]
    async with asyncio.timeout(150):
        while result["status"] in {"pending", "running"}:
            await asyncio.sleep(0.35)
            result, _ = await owner("GET", path, status=(200, 202))
    preview = result.get("staff_case_preview")
    if preview is None:
        return None
    assert result["semantic_calls"] == 1
    reopened, _ = await owner("GET", path)
    assert reopened["staff_case_preview"] == preview
    return StaffCasePreview.model_validate_json(json.dumps(preview))


async def _snapshot(owner, case):
    result, _ = await owner("GET", case.path)
    (row,) = [item for item in result["cases"] if item["key"] == case.fixture["expected"]["key"]]
    assert {ArtifactRef.model_validate(ref) for ref in row["sources"]} == set(
        case.originals.values()
    )
    assert all(row["settlement"]["source_rows"])
    assert not set(case.fixture["expected"].get("unmatched", ())) & {
        value for item in result["cases"] if item["status"] == "open" for value in item["key"]
    }
    if case.case_id:
        assert row["case_id"] == case.case_id
    return row


def _worker(host):
    return host.work.worker(
        principal=lambda t, a: next(
            (p for p in host.principals.values() if (p.tenant_id, p.principal_id) == (t, a)), None
        )
    )


def _replay_device(session):
    async def request(method, path, body=None, *, status=200):
        result = await session(method, path, body, status=status)
        if method == "POST" and path.startswith("/api/work/staff-questions/") and status == 200:
            replay, _ = await session(method, path, body)
            assert replay == result[0]
            conflict, _ = await session(
                method, path, {**body, "text": body["text"] + " changed"}, status=422
            )
            assert conflict["error"] == "invalid_staff_reply"
        return result

    return request


def _stress_trial(postgres_database_url, tmp_path, record_property, *, exercise_work):
    cases = {x["id"]: Case(x) for x in json.loads(CORPUS.read_text())}
    staff = tuple(sorted({role for c in cases.values() for role in c.fixture["staff"]}))
    config = {
        name: StaffPresetInputs.model_validate(
            {
                "sources": {
                    f: dict(zip(("resource_id", "artifact_id"), c.file(f), strict=True))
                    for f in c.tables
                },
                "staff": {role: role for role in c.fixture["business_checks"]["required_roles"]},
            }
        )
        for name, c in cases.items()
    }
    clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
    results = {}

    async def journey(connect, model, observed):
        def mount():
            return mount_staff_workflow_host(
                connect,
                tmp_path,
                clock=clock,
                ask_model=model,
                work_model=NoModel(),
                author_model=NoModel(),
                sources=tuple(dict.fromkeys(SOURCES.values())),
                staff=staff,
                staff_workflow_presets=config,
            )

        host = mount()
        owner, importer = await host.session(host.owner), await host.session(IMPORTER)
        for case in cases.values():
            for f in case.tables:
                await _post_source(host, importer, case, f)
        for name, case in cases.items():
            turn = f"preview-{name}"
            case.preview = await _ask(owner, turn)
            selected = case.preview.method.capability_id if case.preview else None
            results[turn] = {"selected": selected, "correct": selected == f"jagadamba-staff:{name}"}
            observed(turn, selected or "no preview")
        no_subscriptions, _ = await owner("GET", CASE_PATH)
        no_work, _ = await owner("GET", "/api/work")
        assert no_subscriptions["subscription_ids"] == [] and no_work["items"] == []

        for name, case in cases.items():
            revised_later = {f for f, _ in case.fixture["revisions"]}
            filename = next(f for f in case.tables if f not in revised_later)
            case.tables[filename][0].append("export_note")
            for row in case.tables[filename][1:]:
                row.append("audited after workflow preview")
            await _post_source(host, importer, case, filename, replay=True)
            if case.preview is not None and results[f"preview-{name}"]["correct"]:
                rejected, _ = await owner(
                    "POST", CASE_PATH + "/confirm", {"token": case.preview.token}, status=422
                )
                assert "source revision changed" in rejected["detail"].lower()
                results[f"preview-{name}"]["stale_confirmation_denied"] = True

        approvals = {}
        for name, case in cases.items():
            turn = f"refresh-{name}"
            preview = await _ask(owner, turn)
            selected = preview.method.capability_id if preview else None
            wanted = f"jagadamba-staff:{name}"
            results[turn] = {"selected": selected, "correct": selected == wanted}
            observed(turn, selected or "no preview")
            if selected != wanted:
                direct = await _start(owner, name, request_id=f"fallback-{name}")
                preview = StaffCasePreview.model_validate_json(
                    json.dumps(direct["staff_case_preview"])
                )
            assert preview is not None and preview.method.capability_id == wanted and preview.title
            case.preview = preview
            approvals[name] = {"token": preview.token}
        employee = await host.session("sales")
        await employee("POST", CASE_PATH + "/confirm", approvals["collections"], status=403)

        async def confirm(name):
            payload = approvals[name]
            first, replay = await asyncio.gather(
                *[owner("POST", CASE_PATH + "/confirm", payload) for _ in range(2)]
            )
            assert first[0] == replay[0] and first[0]["subscription_id"] == payload["token"]
            cases[name].path = CASE_PATH + "/" + payload["token"]

        for name in cases:
            await confirm(name)
        subscriptions, _ = await owner("GET", CASE_PATH)
        assert set(subscriptions["subscription_ids"]) == {a["token"] for a in approvals.values()}
        print("All six subscriptions have current signed approvals", flush=True)
        if not exercise_work:
            return {}

        await asyncio.to_thread(_worker(host).run_once, limit=12)
        for name, case in cases.items():
            row = await _snapshot(owner, case)
            assert row["status"] == "open" and len(row["work_ids"]) == 1
            mechanics = case.fixture["mechanics"]
            first_value = mechanics.get("monitored_values", [mechanics["fresh_value"]])[0]
            assert Decimal(row["value"]) == Decimal(first_value), (name, row)
            case.case_id, case.work_id = row["case_id"], row["work_ids"][0]
            case.values.append(row["value"])

        async def park(case):
            for _ in range(12):
                frame = await asyncio.to_thread(
                    host.work.work.tick, host.principals[host.owner], case.work_id
                )
                if frame.status == "waiting":
                    sent = [
                        json.loads(r.data_json)
                        for r in frame.results
                        if r.tool.tool_id == "staff.question.send"
                    ]
                    assert len(sent) == 1 and sent[0]["case_id"] == case.case_id
                    return sent[0]
            raise AssertionError(f"Work never reached its first signed wait: {case.work_id}")

        first_questions = {}
        names = list(cases)
        for offset in range(0, len(names), 3):
            batch = names[offset : offset + 3]
            first_questions.update(
                zip(batch, await asyncio.gather(*(park(cases[n]) for n in batch)), strict=True)
            )
        assert len({q["native_id"] for q in first_questions.values()}) == 6
        sales = [first_questions[n]["native_id"] for n in ("collections", "orders", "lost_sales")]
        assert len(set(sales)) == 3

        host = mount()
        owner, importer = await host.session(host.owner), await host.session(IMPORTER)
        devices = {role: _replay_device(await host.session(role)) for role in staff}
        for name, case in cases.items():
            saved, _ = await owner("GET", "/api/work/" + case.work_id)
            assert saved["work"]["status"] == "waiting"
            issued, _ = await owner("GET", f"{case.path}/{case.case_id}/questions")
            assert [q["question_id"] for q in issued["questions"]] == [
                first_questions[name]["native_id"]
            ]

        principal, issuer = host.principals[host.owner], host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda actor, tenant: actor == issuer and tenant == principal.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        original = authority.grant(principal, READ)
        assert original is not None
        withheld = original.model_copy(update={"revoked": True})
        daily_question = first_questions["daily"]["native_id"]
        await devices["stores"](
            "POST",
            "/api/work/staff-questions/" + daily_question,
            {
                "message_id": daily_question[:16] + "-0",
                "text": cases["daily"].fixture["replies"][0][1],
            },
        )
        authority.put_grant(issuer, withheld, expected=original)
        try:
            with pytest.raises(PermissionError):
                host.work.staff_question_intake.poll(principal, cases["daily"].work_id)
            assert host.work.work.store.read(principal, cases["daily"].work_id).status == "waiting"
        finally:
            authority.put_grant(issuer, original, expected=withheld)

        async def finish(name):
            case = cases[name]
            fixture = deepcopy(case.fixture)
            role = fixture["business_checks"]["required_roles"][-1]
            fixture["replies"].append([role, UNVERIFIED[name]])
            assert case.preview is not None
            await asyncio.to_thread(
                lambda: asyncio.run(
                    _run_work(
                        host,
                        owner,
                        devices,
                        case.work_id,
                        f"{case.path}/{case.case_id}",
                        fixture,
                        case.originals,
                        case.preview.method.model_dump(mode="json"),
                        first_reply_already_saved=name == "daily",
                    )
                )
            )
            current = await _snapshot(owner, case)
            assert current["status"] == "open" and current["value"] == case.values[0]
            if name == "collections":
                assert sorted(item["posted"] for item in current["commitments"]) == ["0", "0"]

        for offset in range(0, len(names), 3):
            await asyncio.gather(*(finish(n) for n in names[offset : offset + 3]))
        print(
            "Six overlapping Work assignments resumed after restart and verified their reports",
            flush=True,
        )

        async def revise(case, index):
            filename, movement = case.fixture["revisions"][index]
            previous = case.originals[filename]
            case.tables[filename].append(movement)
            await _post_source(host, importer, case, filename, replay=True)
            current_rows = records(case.tables[filename])
            stale_rows = [*current_rows, current_rows[-1]]
            stale = host.source_payload(
                previous.resource_id, previous.artifact_id, stale_rows, previous.logical_revision
            )
            await importer("POST", "/api/artifacts", stale.model_dump(mode="json"), status=409)

        for index in range(2):
            changing = {n: c for n, c in cases.items() if len(c.fixture["revisions"]) > index}
            await asyncio.gather(*(revise(c, index) for c in changing.values()))
            await asyncio.to_thread(host.work.staff_cases.poll, principal)
            for name, case in changing.items():
                row = await _snapshot(owner, case)
                expected = (
                    case.fixture["mechanics"]["monitored_values"][index + 1]
                    if name == "lost_sales"
                    else case.fixture["expected"]["after_first" if index == 0 else "after_second"]
                )
                assert Decimal(row["value"]) == Decimal(expected), (name, row)
                want = (
                    "verified"
                    if index == 1 and name in {"dispatch", "daily", "lost_sales"}
                    else "open"
                )
                assert row["status"] == want
                if name == "lost_sales" and index == 1:
                    assert any(
                        Decimal(m["row"]["value"])
                        == Decimal(case.fixture["expected"]["contribution"])
                        for m in row["measurements"]
                        if m["row"]["value"] is not None
                    )
                assert row["work_ids"] == [case.work_id]
                case.values.append(row["value"])
        clock._instant = datetime(2026, 12, 9, 10, tzinfo=UTC)
        await asyncio.to_thread(host.work.staff_cases.poll, principal)
        final = {name: await _snapshot(owner, case) for name, case in cases.items()}
        assert sorted((t["posted"], t["status"]) for t in final["collections"]["commitments"]) == [
            ("0", "pending"),
            ("25000", "missed"),
        ]
        for name in ("daily", "dispatch", "lost_sales"):
            assert final[name]["work_ids"] == [cases[name].work_id]
        assert final["management"]["status"] == "open"
        return {
            name: {"status": row["status"], "verified_values": cases[name].values}
            for name, row in final.items()
        }

    with (
        ConnectionPool(
            postgres_database_url, min_size=2, max_size=18, reset=reset_pool_connection
        ) as pool,
        routing_model(NativeRouter(), STRESS) as (model, observed),
    ):
        pool.wait(timeout=15)
        workflow_results = asyncio.run(journey(pool.connection, model, observed))
    report = {"routing": results, "workflows": workflow_results}
    if os.getenv(LIVE_PROOF_ENV):
        write_json(STRESS.output / "stress-result.json", report)
    record_property(STRESS.property_name, ",".join(results))
    assert all(row["correct"] for row in results.values()), report


def test_shared_tenant_signed_model_path(postgres_database_url, tmp_path, record_property):
    """The native gate reaches signed activation. Live continues through reconciliation."""
    _stress_trial(
        postgres_database_url,
        tmp_path,
        record_property,
        exercise_work=bool(os.getenv(LIVE_PROOF_ENV)),
    )


def test_six_workflows_share_sources_roster_and_recover(
    postgres_database_url, tmp_path, record_property
):
    assert not os.getenv(LIVE_PROOF_ENV), "Use the guarded model-path entry for live trials"
    _stress_trial(postgres_database_url, tmp_path, record_property, exercise_work=True)
