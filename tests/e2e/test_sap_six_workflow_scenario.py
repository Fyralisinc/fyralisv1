"""Independent controls on the reviewed six-routine company snapshot."""

import asyncio
import json
from decimal import Decimal
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.connectors.sap_b1.types import RESOURCE_KEYS, sap_b1_canonical_json
from tests.app.test_whatsapp_workspace_context_timing import Chat
from tests.e2e import test_gateway_core_journey as native
from tests.e2e.test_sap_b1_ceo_company import CompanySource
from tests.product import test_staff_workflow_presets as retained
from tests.product.test_record_followups_http import _host
from tests.product.test_workspace_actions import configured
from tests.support.loopback_staff_routes import loopback_staff_routes
from tests.support.sap_six_workflow_scenario import rows, scenario, write_scenario


def test_six_workflow_scenario_matches_reviewed_exports(tmp_path):
    data = scenario()
    sap = data["sap"]
    assert set(data["cases"]) == {
        "collections",
        "orders",
        "lost_sales",
        "dispatch",
        "management",
        "daily",
    }
    assert set(sap) == {"Items", "BusinessPartners", "Orders", "Invoices"}
    partners = {row["CardCode"] for row in sap["BusinessPartners"]}
    items = {row["ItemCode"] for row in sap["Items"]}
    for resource in ("Orders", "Invoices"):
        assert len({d["DocEntry"] for d in sap[resource]}) == len(sap[resource])
        for document in sap[resource]:
            assert document["CardCode"] in partners
            assert all(line["ItemCode"] in items for line in document["DocumentLines"])
            assert sum(Decimal(line["LineTotal"]) for line in document["DocumentLines"]) == Decimal(
                document["DocTotal"]
            )
    assert sum(
        Decimal(d["DocTotal"]) - Decimal(d["PaidToDate"]) for d in sap["Invoices"]
    ) == Decimal("596000")
    assert Decimal(sap["Orders"][0]["DocumentLines"][0]["Quantity"]) == 88
    for link in data["export_links"]:
        document = next(d for d in sap[link["resource"]] if d["DocEntry"] == link["DocEntry"])
        case = next(c for c in data["cases"].values() if link["file"] in c["fresh"])
        row = rows(case["fresh"][link["file"]])[link["row"] - 2]
        if link["file"] == "aged-bills.csv":
            assert document["CardCode"] == row["account"]
            assert Decimal(document["DocTotal"]) - Decimal(document["PaidToDate"]) == Decimal(
                row["overdue_rupees"]
            )
        elif link["file"] == "outlet-months.csv":
            assert document["CardCode"] == row["outlet"]
            assert document["DocumentLines"][0]["Quantity"] == row["tonnes"]
        else:
            assert document["CardCode"] == row["dealer"]
            assert document["DocumentLines"][0]["Quantity"] == row["requested_bags"]
    manifest = write_scenario(tmp_path / "scenario")
    assert len(manifest["exports_sha256"]) == 12
    assert "bank-allocations.csv" in manifest["supplementary_feeds"]


def test_six_workflow_sap_native_capture(connection_factory, monkeypatch):
    company = CompanySource(connection_factory, monkeypatch)
    company.records = scenario()["sap"]

    def paged_fixture(selected, cursor, credential, ssl_context, bounds, *, check_authority):
        credential(selected.credential_ref)
        for phase in ("login", "read", "logout"):
            check_authority()
            company.contacts.append((selected.resource, phase))
        start = int(parse_qs(urlsplit(cursor).query).get("$skip", ["0"])[0])
        records = company.records[selected.resource]
        packet = {"value": records[start : start + bounds.max_records]}
        if start + bounds.max_records < len(records):
            packet["odata.nextLink"] = (
                selected.resource
                + "?"
                + urlencode(
                    {
                        "$orderby": RESOURCE_KEYS[selected.resource],
                        "$skip": start + bounds.max_records,
                    }
                )
            )
        return native.decode_page(
            selected,
            sap_b1_canonical_json(packet).encode(),
            bounds,
            physical_contacts=3,
            login_contacts=1,
            read_contacts=1,
            logout_contacts=1,
        )

    monkeypatch.setattr(native.acquisition, "read_page", paged_fixture)
    company.capture()
    company.capture("Invoices")
    company.capture("Invoices")
    for resource, expected in company.records.items():
        originals = company.originals(resource)
        assert len(originals) == len(expected)
        assert all(item.evidence_id and item.stable_payload_digest for item in originals)
    assert len(company.contacts) == 18  # Six bounded pages, each login/read/logout.
    assert len(company.captures) == 6


@pytest.mark.parametrize("name", retained._COMMANDS)
def test_six_workflows_whatsapp_fixture_and_real_web_staff(
    name, postgres_database_url, tmp_path, monkeypatch
):
    """Provider-free WhatsApp transport custody, actual HTTP staff replies; no handset claim."""
    cases = scenario()["cases"]
    case = cases[name]
    with (
        ConnectionPool(
            postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
        ) as pool,
        loopback_staff_routes(monkeypatch) as calls,
    ):
        pool.wait()
        connection_factory = pool.connection
        host = _host(connection_factory, tmp_path, cases)
        all_inputs = {file: table for c in cases.values() for file, table in c["fresh"].items()}
        all_refs = {
            file: host.source("company-records", file, rows(table))
            for file, table in all_inputs.items()
        }
        originals = {file: all_refs[file] for file in case["fresh"]}
        principal = host.principals[host.owner]
        api = configured(host)

        class SyntheticSelfChat(Chat):
            def capture(self, text, *, received_at=None):
                message = super().capture(text, received_at=received_at)
                return type(message).model_validate(
                    {
                        **message.model_dump(),
                        "admission_mode": "self-chat",
                        "from_me": True,
                        "sender_identity_digest": message.paired_account_digest,
                        "chat_jid": message.sender_jid,
                    }
                )

        chat = SyntheticSelfChat(
            connection_factory, principal, api.ask_application, api.workspace_actions
        )
        initial = chat.send(retained._COMMANDS[name])
        chat.drain()
        preview = chat.row(initial)
        assert preview.status == "reply_published"
        pending = preview.outcome["pending_action"]
        assert pending["operation"] == "preset.confirm"
        sid = pending["arguments"]["token"]
        assert host.work.staff_cases.subscriptions(principal) == ()
        confirmation = chat.send("Confirm")
        chat.drain()
        accepted = chat.row(confirmation)
        assert accepted.outcome["action_receipt"]["result"]["subscription_id"] == sid
        assert host.work.staff_cases.subscriptions(principal) == (sid,)
        published = accepted.published_at
        chat.admit(confirmation)
        chat.drain()
        assert chat.row(confirmation).published_at == published
        assert host.work.staff_cases.subscriptions(principal) == (sid,)

        async def staff_journey():
            owner = await host.session(host.owner)
            staff = {role: await host.session(role) for role in case["staff"]}
            path = "/api/work/staff-cases/" + sid
            current = await retained._case_snapshot(host, owner, path, case, originals)
            assert current["status"] == "open" and current["work_ids"]
            work_id = current["work_ids"][-1]
            method = accepted.outcome["action_receipt"]["result"]["method"]
            await retained._run_work(
                host,
                owner,
                staff,
                work_id,
                path + "/" + current["case_id"],
                case,
                originals,
                method,
            )
            return work_id

        work_id = asyncio.run(staff_journey())
        outcome = chat.send("/workspace work.read " + json.dumps({"work_id": work_id}))
        chat.drain()
        result = chat.row(outcome)
        assert result.status == "reply_published"
        assert result.outcome["action_receipt"]["result"]["work"]["status"] == "completed"
        assert any(
            call["path"].startswith("/api/work/web-staff-questions/")
            and call["method"] == "POST"
            and call["status"] == 200
            for call in calls
        )


@pytest.mark.parametrize("name", retained._COMMANDS)
def test_six_workflows_through_real_http(
    name, postgres_database_url, tmp_path, caplog, monkeypatch
):
    # Call the entire existing witness, including its denials, reviews, revisions,
    # independent totals and cold recovery assertions. Do not copy or weaken it.
    with loopback_staff_routes(monkeypatch) as calls:
        retained.test_installed_staff_workflow_uses_signed_review_and_current_evidence(
            name, postgres_database_url, tmp_path, caplog, monkeypatch
        )
    assert any(c["path"] == "/api/session" and c["status"] == 201 for c in calls)
    assert any(c["path"] == "/api/ask" and c["status"] in {200, 202} for c in calls)
    assert any(c["path"] == "/api/work/staff-cases/confirm" and c["status"] == 200 for c in calls)
    assert any(c["path"].startswith("/api/work/") and c["status"] == 403 for c in calls)
