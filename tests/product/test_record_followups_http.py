"""Direct signed handoff and acceptance across isolated operator browser sessions."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations import workflow_records
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.shaurya_dispatch_rehearsal import activate_dispatch
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records


def _host(connect, tmp_path, examples, *, clock=None, ask_model=None):
    model = NoModel()
    staff = tuple(sorted({role for example in examples.values() for role in example["staff"]}))
    labels = {
        "sales": "Rina Karki · Sales",
        "finance": "Rina Karki · Finance",
        "receiving": "Puja Lama",
        "operator": "Asha Pande · CEO",
    }
    return mount_staff_workflow_host(
        connect,
        tmp_path,
        clock=clock or FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
        ask_model=ask_model if ask_model is not None else model,
        work_model=model,
        author_model=model,
        sources=("company-records",),
        staff=staff,
        staff_channel="web",
        staff_display_names={role: labels[role] for role in (*staff, "operator") if role in labels},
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
        business_time = datetime(2026, 12, 7, 10, tzinfo=UTC)
        host = _host(connect, tmp_path, examples, clock=SimpleNamespace(now=lambda: business_time))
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
            "due_date": "2026-12-09",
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
        command = {"command_id": "sales-update", "text": "The clerk promised a Tuesday callback."}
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
        assert unread[0]["follow_up"]["latest_update"] == updated["updates"][0]
        assert unread[0]["follow_up"]["local_date"] == "2026-12-07"
        assert unread[0]["follow_up"]["owner_label"] == "Rina Karki · Sales"
        assert unread[0]["follow_up"]["finance"]["overdue_balance"] == "275000"
        assert unread[0]["follow_up"]["finance"]["net_posted_since_request"] == "0"
        assert "follow_up" not in notices((await owner("GET", inbox_url))[0], item["id"])[0]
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
                "due_date": "2026-12-07",
                "instruction": "Get the signed D8 count.",
                "snapshot_id": stock_context["snapshot_id"],
            },
        )
        assert stock_item["record_label"] == "Rewa / D8"

        # It is still Monday in UTC when Tuesday begins in the company calendar.
        business_time = datetime(2026, 12, 7, 19, 15, tzinfo=UTC)
        originals = examples["collections"]["fresh"]
        aged = records(originals["aged-bills.csv"])
        for invoice in aged:
            invoice["days_late"] = str(int(invoice["days_late"]) + 1)
        bank = records(originals["bank-allocations.csv"])
        posting = bank[-1] | {"posting": "BANK-R71-0801", "allocated_rupees": "75000"}
        usd = posting | {"posting": "FOREIGN-CURRENCY", "currency": "USD"}
        host.source("company-records", "aged-bills.csv", aged, expected_revision=1)
        host.source(
            "company-records", "bank-allocations.csv", [*bank, posting, usd], expected_revision=1
        )
        acting = await host.session(
            host.owner, shaurya_workspace=True, shaurya_follow_up_issuer=True
        )
        assert not notices((await acting("GET", inbox_url))[0], item["id"])
        host.work.staff_cases.poll(principal := host.principals[host.owner])
        early = (await acting("GET", inbox_url))[0]
        waiting, reed = (notices(early, fid)[0] for fid in (stock_item["id"], item["id"]))
        assert early["items"].index(waiting) < early["items"].index(reed)
        assert waiting["state"] == "follow_up_requested"
        assert waiting["target"]["due_date"] == "2026-12-07"
        assert waiting["follow_up"]["days_overdue"] == 1
        assert waiting["follow_up"]["local_date"] == "2026-12-08"
        assert waiting["follow_up"]["finance"] is None
        assert reed["follow_up"]["latest_update"] == updated["updates"][0]
        money = reed["follow_up"]["finance"]
        assert money["currency"] == "NPR"
        assert money["net_posted_since_request"] == "75000"
        assert money["overdue_balance"] == "200000"
        assert money["balance_source"]["artifact_id"] == "aged-bills.csv"
        source = money["bank_source"]
        assert source["logical_revision"] == 2 and source["row_numbers"] == [6, 7]
        evidence = (
            f"{page}/cases/{source['case_id']}/evidence/{source['evidence_id']}?"
            + urlencode(
                {"subscription_id": source["subscription_id"], "snapshot_id": source["snapshot_id"]}
            )
        )
        cited, _ = await acting("GET", evidence)
        assert "BANK-R71-0801" in cited["content"] and "75000" in cited["content"]
        assert "FOREIGN-CURRENCY" not in cited["content"] and "Cobalt" not in cited["content"]
        await owner("GET", evidence, status=403)

        stores = await host.session("stores", shaurya_workspace=True)
        stock_detail = "/api/workspace/follow-ups/" + stock_item["id"]
        pending_stock, _ = await stores("GET", stock_detail)
        assert (
            pending_stock["local_date"] == "2026-12-08"
            and pending_stock["accepted_local_date"] is None
        )
        late_stock, _ = await stores("POST", stock_detail + "/accept", {})
        assert (
            late_stock["due_date"] == "2026-12-07"
            and late_stock["accepted_local_date"] == "2026-12-08"
        )
        assert datetime.fromisoformat(late_stock["accepted_at"]) == business_time
        assert (await stores("POST", stock_detail + "/accept", {}))[0] == late_stock
        assert (await acting("GET", stock_detail))[0]["accepted_at"] == late_stock["accepted_at"]

        # An existing request keeps its immutable Monday snapshot through a net reversal.
        with connect() as db:
            db.execute(
                "UPDATE tool_execution.record_follow_up_commands "
                "SET basis = basis - 'finance_opening' "
                "WHERE follow_up_id=%s AND basis IS NOT NULL",
                (item["id"],),
            )
        legacy, _ = await acting("GET", inbox_url)
        assert notices(legacy, item["id"])[0]["follow_up"]["finance"] == money
        reversal = posting | {"posting": "REVERSE-R71", "allocated_rupees": "-100000"}
        host.source(
            "company-records",
            "bank-allocations.csv",
            [*bank, posting, usd, reversal],
            expected_revision=2,
        )
        await acting("GET", evidence, status=409)
        host.work.staff_cases.poll(principal)
        corrected, _ = await acting("GET", inbox_url)
        negative = notices(corrected, item["id"])[0]["follow_up"]["finance"]
        assert negative["net_posted_since_request"] == "-25000"
        assert negative["overdue_balance"] == "300000"

        # A source without an exact eligible allocation cannot prove even zero.
        host.source(
            "company-records", "bank-allocations.csv", [*bank[:-1], usd], expected_revision=3
        )
        host.work.staff_cases.poll(principal)
        unverified, _ = await acting("GET", inbox_url)
        unverified_reed = notices(unverified, item["id"])[0]["follow_up"]
        assert unverified_reed["finance"] is None
        assert unverified_reed["latest_update"] == updated["updates"][0]

        survey = records(examples["daily"]["fresh"]["physical-survey.csv"])
        survey.append({"yard": "Rewa", "cutoff": "D8", "survey": "C10", "counted_tonnes": "0"})
        host.source("company-records", "physical-survey.csv", survey, expected_revision=1)
        host.work.staff_cases.poll(host.principals[host.owner])
        missing_opening, _ = await ceo("GET", stock_url)
        assert missing_opening["eligible"]
        assert missing_opening["follow_up"]["id"] == stock_item["id"]

        ledger = records(examples["daily"]["fresh"]["yard-movements.csv"])
        ledger.append(
            {
                "yard": "Rewa",
                "cutoff": "D8",
                "event": "G6",
                "movement": "opening",
                "tonnes": "10",
            }
        )
        host.source("company-records", "yard-movements.csv", ledger, expected_revision=1)
        host.work.staff_cases.poll(host.principals[host.owner])
        resolved, _ = await ceo("GET", stock_url)
        assert not resolved["eligible"] and resolved["follow_up"]["id"] == stock_item["id"]

        # The invoice can move beyond the 100-record overview when new aging
        # rows arrive. Its exact source route and the sent receipt still apply.
        for filename, prototype, revision in [
            ("aged-bills.csv", -1, 2),
            ("bank-allocations.csv", -1, 4),
        ]:
            lines = records(originals[filename])
            additions = []
            for i in range(105):
                line = lines[prototype] | {"account": f"A-dealer-{i:03}"}
                if "posting" in line:
                    line["posting"] = f"A-dealer-posting-{i:03}"
                additions.append(line)
            lines += additions
            host.source("company-records", filename, lines, expected_revision=revision)
        host.work.staff_cases.poll(principal := host.principals[host.owner])
        overview = (await ceo("GET", page + "?subscription_id=" + sid))[0]
        assert len(overview["domain"]["records"]) == 100
        assert row["id"] not in {r["id"] for r in overview["domain"]["records"]}
        assert (await ceo("GET", context_url))[0]["follow_up"]["id"] == item["id"]
        assert (await ceo("GET", detail_path))[0]["accepted_at"] == accepted["accepted_at"]
        recovered = notices((await ceo("GET", inbox_url))[0], item["id"])[0]["follow_up"]
        assert recovered["finance"]["net_posted_since_request"] == "0"
        assert recovered["finance"]["overdue_balance"] == "275000"
        final_source = recovered["finance"]["bank_source"]
        final_evidence = (
            f"{page}/cases/{final_source['case_id']}/evidence/{final_source['evidence_id']}?"
            + urlencode({"subscription_id": sid, "snapshot_id": final_source["snapshot_id"]})
        )
        final_original, _ = await ceo("GET", final_evidence)
        assert "Z7" in final_original["content"] and "A-dealer" not in final_original["content"]

        # Simulate an earlier request which had no matched bank row at issuance.
        with connect() as db:
            db.execute(
                """UPDATE tool_execution.record_follow_up_commands
                   SET basis = jsonb_set(basis, '{source_refs}', jsonb_build_array(
                       basis -> 'source_refs' -> 0))
                   WHERE follow_up_id=%s AND basis IS NOT NULL""",
                (item["id"],),
            )
        no_opening = notices((await ceo("GET", inbox_url))[0], item["id"])[0]["follow_up"]
        assert no_opening["finance"]["net_posted_since_request"] is None
        assert no_opening["finance"]["overdue_balance"] == "275000"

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
        await ceo("GET", final_evidence, status=403)
        await ceo("GET", context_url, status=403)
        await ceo("POST", endpoint, issue, status=403)
        assert not notices((await ceo("GET", inbox_url))[0], item["id"])
        assert (await owner("GET", detail_path))[0] == accepted | {"local_date": "2026-12-08"}
        authority.put_grant(issuer, grant, expected=narrowed)
        assert (await ceo("GET", context_url))[0]["follow_up"]["accepted_at"] == accepted[
            "accepted_at"
        ]
        assert (await ceo("GET", final_evidence))[0] == final_original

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


async def dispatch_overage_journey(connect, tmp_path, *, ask_model=None, comparison_count=None):
    host = _host(connect, tmp_path, {"dispatch": _CASES["dispatch"]}, ask_model=ask_model)
    ceo = await host.session(host.owner, shaurya_workspace=True, shaurya_follow_up_issuer=True)
    puja = await host.session("receiving", shaurya_workspace=True)
    importer = await host.session(IMPORTER, shaurya_workspace=True)
    gate, notes = "gate-loads.csv", "receiver-notes.csv"
    resource = "company-records"
    lines = ("WT-1207", "WT-1208")
    payloads = {
        gate: [
            dict(shipment=line, product_line="3", carrier="Himal Fleet", shipped="480", unit="bags")
            for line in lines
        ],
        notes: [
            dict(
                shipment=line,
                product_line="3",
                note=f"BRG-{line}",
                unloaded="484",
                accepted="484",
                unit="bags",
            )
            for line in lines
        ],
    }
    for file, payload in payloads.items():
        upload = host.source_payload(resource, file, payload)
        await importer("POST", "/api/artifacts", upload.model_dump(mode="json"), status=201)
    sid = await activate_dispatch(ceo)
    path = f"/api/work/staff-cases/workspace/dispatch?subscription_id={sid}"
    request_path = "/api/workspace/follow-ups/record"
    attention_path = "/api/workspace/attention"
    listing, _ = await ceo("GET", path)
    by_line = {row["key"][0]: row for row in listing["domain"]["records"]}
    receipts = {}
    for line in lines:
        row = by_line[line]
        assert row["status"] == "mismatch" and row["reason"] is None
        cells = {cell["id"]: cell["value"] for cell in row["cells"]}
        assert cells["signed_variance"] == "4"
        scope = {"workflow": "dispatch", "subscription_id": sid, "case_id": row["id"]}
        context, _ = await ceo("GET", request_path + "?" + urlencode(scope))
        assert context["eligible"]
        receipt, _ = await ceo(
            "POST",
            request_path,
            {
                **scope,
                "snapshot_id": context["snapshot_id"],
                "owner_id": "receiving",
                "due_date": "2026-12-09",
                "command_id": f"review-{line}",
                "instruction": "Compare the signed receipt against the gate log.",
            },
        )
        followup = f"/api/workspace/follow-ups/{receipt['id']}"
        assert receipt["status"] == "requested"
        await ceo("POST", followup + "/accept", {}, status=403)
        accepted, _ = await puja("POST", followup + "/accept", {})
        assert accepted["owner_id"] == "receiving" and accepted["accepted_at"]
        note = (
            f"{line}: I checked the physical count and confirmed a duplicated four-bag entry. "
            "I submitted the correction for review."
            if line == lines[0]
            else f"{line}: I counted 484 against 480 at the gate. Four extra bags remain unexplained. "
            "I will compare the loading sheet and receiving log next."
        )
        await puja("POST", followup + "/updates", {"command_id": f"reply-{line}", "text": note})
        receipts[line] = (receipt["id"], scope, note)

    def statuses(response):
        return {
            item["target"]["follow_up_id"]: item["follow_up"]
            for item in response["items"]
            if item["target"].get("follow_up_id")
        }

    before = statuses((await ceo("GET", attention_path))[0])
    for followup_id, _, note in receipts.values():
        assert before[followup_id]["latest_update"]["text"] == note
        assert not before[followup_id].get("dispatch_reconciled")
    if comparison_count is not None:
        already_compared = comparison_count()
        detail, _ = await ceo("GET", path)
        assert detail["selected_record"] is None and detail["domain"] is not None
        reread = statuses((await ceo("GET", attention_path))[0])
        assert reread == before
        assert comparison_count() == already_compared, (
            "Repeated signed reads rebuilt an unchanged comparison"
        )
    corrected = [
        payloads[notes][0] | {"unloaded": "480", "accepted": "480"},
        payloads[notes][1],
    ]
    revision = host.source_payload(resource, notes, corrected, expected_revision=1)
    await importer("POST", "/api/artifacts", revision.model_dump(mode="json"), status=201)
    after = statuses((await ceo("GET", attention_path))[0])
    resolved_id, resolved_scope, _ = receipts[lines[0]]
    open_id, open_scope, note = receipts[lines[1]]
    assert after[resolved_id]["dispatch_reconciled"]
    assert not after[open_id].get("dispatch_reconciled")
    assert after[open_id]["latest_update"]["text"] == note
    for case_scope, expected in ((resolved_scope, "reconciled"), (open_scope, "mismatch")):
        detail, _ = await ceo("GET", path + "&" + urlencode({"case_id": case_scope["case_id"]}))
        assert detail["selected_record"]["status"] == expected
    resolved, _ = await ceo("GET", request_path + "?" + urlencode(resolved_scope))
    assert resolved["follow_up"]["id"] == resolved_id
    assert resolved["follow_up"]["dispatch_reconciled"]
    assert not resolved["eligible"]
    return host, ceo, receipts, after


def test_dispatch_overage_followups_track_signed_reconciliation(
    postgres_database_url,
    tmp_path,
    monkeypatch,
):
    comparisons = 0
    index = workflow_records._index

    def count_index(*args, **kwargs):
        nonlocal comparisons
        comparisons += 1
        return index(*args, **kwargs)

    monkeypatch.setattr(workflow_records, "_index", count_index)
    with ConnectionPool(
        postgres_database_url,
        min_size=1,
        max_size=6,
        reset=reset_pool_connection,
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(
            dispatch_overage_journey(
                pool.connection,
                tmp_path,
                comparison_count=lambda: comparisons,
            )
        )
