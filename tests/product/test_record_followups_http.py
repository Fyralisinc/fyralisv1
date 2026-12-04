"""Direct signed handoff and acceptance across isolated operator browser sessions."""

import asyncio
from datetime import UTC, datetime
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records


def _host(connect, tmp_path, examples):
    model = NoModel()
    return mount_staff_workflow_host(
        connect,
        tmp_path,
        clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
        ask_model=model,
        work_model=model,
        author_model=model,
        sources=("company-records",),
        staff=tuple(sorted({role for example in examples.values() for role in example["staff"]})),
        staff_channel="web",
        staff_display_names={
            "operator": "Asha Pande · CEO",
            "sales": "Rina Karki · Sales",
            "finance": "Rina Karki · Finance",
        },
        staff_workflow_presets={
            kind: StaffPresetInputs.model_validate(
                {
                    "sources": {
                        file: {"resource_id": "company-records", "artifact_id": file}
                        for file in example["fresh"]
                    },
                    "staff": {role: role for role in example["business_checks"]["required_roles"]},
                }
            )
            for kind, example in examples.items()
        },
    )


def test_record_followup_signed_lifecycle(postgres_database_url, tmp_path):
    async def journey(connect):
        examples = {kind: _CASES[kind] for kind in ("collections", "daily")}
        host = _host(connect, tmp_path, examples)
        for example in examples.values():
            for name, table in example["fresh"].items():
                host.source("company-records", name, records(table))
        ceo = await host.session(host.owner, shaurya_workspace=True, shaurya_follow_up_issuer=True)
        preview = (await _start(ceo, "collections"))["staff_case_preview"]
        sid = (await ceo("POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}))[0][
            "subscription_id"
        ]
        page = "/api/work/staff-cases/workspace/collections"
        overview, _ = await ceo("GET", page + "?" + urlencode({"subscription_id": sid}))
        row = next(row for row in overview["domain"]["records"] if "Reed" in row["key"])
        route = {"workflow": "collections", "subscription_id": sid, "case_id": row["id"]}
        context_url = "/api/workspace/follow-ups/record?" + urlencode(route)
        context, _ = await ceo("GET", context_url)
        assert context["eligible"] and context["follow_up"] is None
        labels = {owner["id"]: owner["label"] for owner in context["owners"]}
        assert labels["sales"] == "Rina Karki · Sales"
        assert labels["finance"] == "Rina Karki · Finance"
        assert {owner["id"] for owner in context["owners"]} == {
            "sales",
            "finance",
            "production",
            "stores",
        }
        owner = await host.session("sales", shaurya_workspace=True)
        other = await host.session("finance", shaurya_workspace=True)
        presentation_only = await host.session(host.owner, shaurya_workspace=True)
        endpoint = "/api/workspace/follow-ups/record"
        issue = {
            **route,
            "snapshot_id": context["snapshot_id"],
            "owner_id": "sales",
            "due_date": "2026-12-08",
            "instruction": "Obtain a dated payment commitment.",
            "command_id": "Reed-invoice-request",
        }
        for reader in (other, owner, presentation_only):
            await reader("GET", context_url, status=403)
            await reader("POST", endpoint, issue, status=403)
        monitor = "/api/work/staff-cases/workspace/monitor/" + sid
        await ceo(
            "POST",
            monitor,
            {"action": "pause", "command_id": "pause-follow-ups", "expected_revision": 0},
        )
        paused, _ = await ceo("GET", context_url)
        assert not paused["eligible"] and not paused["owners"]
        await ceo("POST", endpoint, issue | {"snapshot_id": paused["snapshot_id"]}, status=409)
        await ceo(
            "POST",
            monitor,
            {"action": "resume", "command_id": "resume-follow-ups", "expected_revision": 1},
        )
        issue["snapshot_id"] = (await ceo("GET", context_url))[0]["snapshot_id"]
        await ceo("POST", endpoint, issue | {"snapshot_id": "superseded"}, status=409)
        await ceo("POST", endpoint, issue | {"owner_id": "unknown-person"}, status=422)
        await ceo("POST", endpoint, issue | {"due_date": "2026-12-06"}, status=422)
        assert (await ceo("GET", context_url))[0]["follow_up"] is None
        item, headers = await ceo("POST", endpoint, issue)
        assert headers[b"cache-control"] == b"no-store" and item["status"] == "requested"
        assert item["subscription_id"] == sid and item["case_id"] == row["id"]
        assert (await ceo("POST", endpoint, issue))[0] == item
        await ceo("POST", endpoint, issue | {"owner_id": "finance"}, status=409)
        detail_path = "/api/workspace/follow-ups/" + item["id"]
        await ceo("POST", detail_path + "/accept", {}, status=403)
        await other("GET", detail_path, status=403)
        await other("POST", detail_path + "/accept", {}, status=403)
        received, _ = await owner("GET", detail_path)
        assert received["can_accept"] and received["accepted_at"] is None
        assert received["owner_label"] == "Rina Karki · Sales"
        assert received["requester_label"] == "Asha Pande · CEO"
        assert received["subscription_id"] is received["case_id"] is None
        assert not {"source_refs", "snapshot_id", "record_key"} & received.keys()
        await owner(
            "GET",
            page + "?" + urlencode({"subscription_id": sid, "case_id": row["id"]}),
            status=403,
        )

        def notices(result, fid):
            return [n for n in result["items"] if n["target"].get("follow_up_id") == fid]

        inbox_url = "/api/workspace/attention"
        pending = notices((await owner("GET", inbox_url))[0], item["id"])
        assert len(pending) == 1 and pending[0]["state"] == "follow_up_requested"
        await owner("POST", inbox_url + "/" + pending[0]["item_id"] + "/read", {})
        assert (await ceo("GET", context_url))[0]["follow_up"]["accepted_at"] is None
        await owner(
            "POST", detail_path + "/updates", {"command_id": "early", "text": "A note"}, status=422
        )
        accepted, _ = await owner("POST", detail_path + "/accept", {})
        assert (
            accepted["status"] == "accepted"
            and accepted["accepted_at"]
            and not accepted["can_accept"]
        )
        assert (await owner("POST", detail_path + "/accept", {}))[0] == accepted
        assert (await ceo("GET", detail_path))[0]["accepted_at"] == accepted["accepted_at"]
        sent = notices((await ceo("GET", inbox_url))[0], item["id"])
        assert len(sent) == 1 and sent[0]["state"] == "follow_up_accepted" and sent[0]["unread"]

        update_url = detail_path + "/updates"
        command = {"command_id": "sales-update", "text": "Dealer plans to pay on December 10."}
        for actor in (ceo, other):
            await actor("POST", update_url, command, status=403)
        await owner("POST", update_url, command | {"text": "  "}, status=422)
        await owner("POST", update_url, command | {"text": "a" * 1001}, status=422)
        await ceo("POST", inbox_url + "/" + sent[0]["item_id"] + "/read", {})
        updated, _ = await owner("POST", update_url, command)
        assert updated["accepted_at"] == accepted["accepted_at"] and updated["status"] == "accepted"
        assert (await owner("POST", update_url, command))[0]["updates"] == updated["updates"]
        assert (await ceo("GET", detail_path))[0]["updates"] == updated["updates"]
        assert updated["updates"][0]["author_label"] == "Rina Karki · Sales"
        assert updated["can_update"] and updated["updates"][0]["text"] == command["text"]
        assert updated["latest_update_id"] == updated["updates"][0]["id"]
        assert updated["updated_at"] == updated["updates"][0]["posted_at"]
        assert not (await ceo("GET", detail_path))[0]["can_update"]
        assert (await ceo("GET", context_url))[0]["follow_up"]["updates"] == updated["updates"]
        unread = notices((await ceo("GET", inbox_url))[0], item["id"])
        assert (
            len(unread) == 1 and unread[0]["unread"] and unread[0]["item_id"] != sent[0]["item_id"]
        )
        assert command["text"] not in str(unread[0])
        await ceo("POST", inbox_url + "/" + unread[0]["item_id"] + "/read", {})
        await owner("POST", update_url, command, status=200)
        assert not notices((await ceo("GET", inbox_url))[0], item["id"])[0]["unread"]
        accepted = updated

        # A native case and a source-only projection share the same business row.
        host.work.staff_cases.poll(host.principals[host.owner])
        native_rows = (await ceo("GET", page + "?" + urlencode({"subscription_id": sid})))[0][
            "domain"
        ]["records"]
        native = next(r for r in native_rows if r["native_case_id"])
        native_route = route | {"case_id": native["native_case_id"]}
        native_context = (await ceo("GET", endpoint + "?" + urlencode(native_route)))[0]
        next_request = issue | native_route | {"snapshot_id": native_context["snapshot_id"]}
        await ceo("POST", endpoint, next_request, status=409)
        tracked, _ = await ceo("POST", endpoint, next_request | {"command_id": "tracked-invoice"})
        alias = endpoint + "?" + urlencode(native_route | {"case_id": native["source_record_id"]})
        assert (await ceo("GET", alias))[0]["follow_up"]["id"] == tracked["id"]

        # Missing D8 is eligible despite the partial workflow. When the reviewed
        # physical survey arrives the stored assignment stays visible on that row.
        daily = (await _start(ceo, "daily", request_id="activate-stock"))["staff_case_preview"]
        daily_sid = (await ceo("POST", "/api/work/staff-cases/confirm", {"token": daily["token"]}))[
            0
        ]["subscription_id"]
        stock = (
            await ceo("GET", "/api/work/staff-cases/workspace/daily?subscription_id=" + daily_sid)
        )[0]
        assert stock["coverage"] == "unknown"
        missing = next(r for r in stock["domain"]["records"] if r["key"] == ["Rewa", "D8"])
        stock_route = {"workflow": "daily", "subscription_id": daily_sid, "case_id": missing["id"]}
        stock_url = endpoint + "?" + urlencode(stock_route)
        stock_context = (await ceo("GET", stock_url))[0]
        assert stock_context["eligible"]
        stock_item, _ = await ceo(
            "POST",
            endpoint,
            issue
            | stock_route
            | {
                "command_id": "ask-stores-for-count",
                "owner_id": "stores",
                "instruction": "Get the signed D8 count.",
                "snapshot_id": stock_context["snapshot_id"],
            },
        )
        assert stock_item["record_label"] == "Rewa / D8"
        survey = records(examples["daily"]["fresh"]["physical-survey.csv"])
        survey.append({"yard": "Rewa", "cutoff": "D8", "survey": "C10", "counted_tonnes": "0"})
        host.source("company-records", "physical-survey.csv", survey, expected_revision=1)
        host.work.staff_cases.poll(host.principals[host.owner])
        resolved, _ = await ceo("GET", stock_url)
        assert not resolved["eligible"] and resolved["follow_up"]["id"] == stock_item["id"]

        # The invoice can move beyond the 100-record overview when new aging
        # rows arrive. Its exact source route and the sent receipt still apply.
        originals = examples["collections"]["fresh"]
        for filename, prototype in [("aged-bills.csv", -1), ("bank-allocations.csv", -1)]:
            lines = records(originals[filename])
            lines += [lines[prototype] | {"account": f"A-dealer-{i:03}"} for i in range(105)]
            host.source("company-records", filename, lines, expected_revision=1)
        host.work.staff_cases.poll(principal := host.principals[host.owner])
        overview = (await ceo("GET", page + "?subscription_id=" + sid))[0]
        assert len(overview["domain"]["records"]) == 100
        assert row["id"] not in {r["id"] for r in overview["domain"]["records"]}
        assert (await ceo("GET", context_url))[0]["follow_up"]["id"] == item["id"]
        assert (await ceo("GET", detail_path))[0]["accepted_at"] == accepted["accepted_at"]
        assert notices((await ceo("GET", inbox_url))[0], item["id"])

        # Existing source grants are checked again for the invoice route, the
        # receipt URL and the CEO inbox. The employee keeps the addressed note.
        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        narrowed = grant.model_copy(update={"resource_ids": frozenset()})
        authority.put_grant(issuer, narrowed, expected=grant)
        await ceo("GET", detail_path, status=403)
        await ceo("GET", context_url, status=403)
        await ceo("POST", endpoint, issue, status=403)
        assert not notices((await ceo("GET", inbox_url))[0], item["id"])
        assert (await owner("GET", detail_path))[0] == accepted
        authority.put_grant(issuer, grant, expected=narrowed)
        assert (await ceo("GET", context_url))[0]["follow_up"]["accepted_at"] == accepted[
            "accepted_at"
        ]

    with ConnectionPool(
        postgres_database_url, min_size=1, max_size=6, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))


def test_signed_evidence_requests_follow_row_status_across_workflows(
    postgres_database_url, tmp_path
):
    async def journey(connect):
        examples = {
            kind: _CASES[kind] for kind in ("orders", "dispatch", "lost_sales", "management")
        }
        host = _host(connect, tmp_path, examples)
        ceo = await host.session(host.owner, shaurya_workspace=True, shaurya_follow_up_issuer=True)
        for kind, example in examples.items():
            for name, table in example["fresh"].items():
                rows = records(table)
                if name == "plant-output.csv":
                    rows = [row for row in rows if row["period"] == "prior"]
                if name == "later-trading.csv":
                    rows = [row for row in rows if row["outlet"] != "Oriel"]
                host.source("company-records", name, rows)
            preview = (await _start(ceo, kind, request_id="activate-" + kind))["staff_case_preview"]
            activated, _ = await ceo(
                "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
            )
            sid = activated["subscription_id"]
            page, _ = await ceo(
                "GET", f"/api/work/staff-cases/workspace/{kind}?subscription_id={sid}"
            )
            row = next(
                row for row in page["domain"]["records"] if row["key"] == example["expected"]["key"]
            )
            route = {"workflow": kind, "subscription_id": sid, "case_id": row["id"]}
            api = "/api/workspace/follow-ups/record"
            context, _ = await ceo("GET", api + "?" + urlencode(route))
            assert context["eligible"], (kind, row["status"], row["cells"])
            receipt, _ = await ceo(
                "POST",
                api,
                {
                    **route,
                    "snapshot_id": context["snapshot_id"],
                    "owner_id": example["staff"][0],
                    "due_date": "2026-12-08",
                    "command_id": "investigate-" + kind,
                },
            )
            assert receipt["status"] == "requested" and receipt["record_label"] == row["label"]

    with ConnectionPool(
        postgres_database_url, min_size=1, max_size=6, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
