"""The analytics profile admits its signed product routes and keeps writes scoped."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app import AnalyticsNotFound, GoalHostPolicy
from fyralis.app.jagadamba_analytics import AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.product.analytics import ProductAnalyticsHttpApp
from fyralis.product.analytics_context import AnalyticsAskContext, analytics_answer_text
from fyralis.product.session import ProductBrowserSessionApp
from scripts.company_host_config import AnalyticsWorkspace, CompanyOperator, CompanyOperators
from scripts.serve_company_preview import preview_host
from scripts.serve_company_work_team import validate_jagadamba_roster
from tests.product.test_browser_session import Downstream, invoke
from tests.product.test_local_preview_session import HEADERS, ORIGIN, session_app, with_client
from tests.support.jagadamba_receivables_fixtures import row
from tests.tools.test_dispatch import P


def test_analytics_import_uses_signed_preview_boundary(tmp_path):
    downstream = Downstream()
    app = with_client(preview_host(session_app(downstream), tmp_path, analytics_writes=True))
    _, headers, session = invoke(app, "GET", "/api/session", HEADERS)
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    route = "/api/analytics/inventory/import"
    assert invoke(app, "POST", route, (*HEADERS, cookie))[0] == 403
    authorized = (
        *HEADERS,
        cookie,
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )
    assert invoke(app, "POST", route, authorized)[0] == 200
    assert downstream.calls[-1]["path"] == "/analytics/inventory/import"
    assert invoke(app, "POST", "/api/analytics/inventory/payment", authorized)[0] == 403
    assert invoke(app, "POST", "/api/goals", authorized)[0] == 403


def test_reviewed_analytics_storage_keeps_roles_on_one_domain_source(tmp_path):
    warehouse = tmp_path / "warehouse"
    warehouse.mkdir()
    other_root = tmp_path / "different-warehouse"
    other_root.mkdir()
    warehouse_scope = AnalyticsWorkspace(domain="inventory", root=warehouse, access="read")
    importer = CompanyOperator(
        policy=GoalHostPolicy(
            principal=PrincipalContext(tenant_id="steel", principal_id="intake", policy_version=1)
        ),
        secret_file=tmp_path / "fixture-importer.token",
        analytics_workspaces=(warehouse_scope.model_copy(update={"access": "import"}),),
    )
    executive = CompanyOperator(
        policy=GoalHostPolicy(
            principal=PrincipalContext(
                tenant_id="steel", principal_id="executive", policy_version=1
            ),
        ),
        secret_file=tmp_path / "fixture-executive.token",
        analytics_workspaces=(warehouse_scope,),
    )
    roster = CompanyOperators(operators=(importer, executive))
    validate_jagadamba_roster(roster, [None, None])
    service = executive.analytics_service()
    assert service is not None
    with pytest.raises(AnalyticsNotFound):
        service.query(executive.policy.principal, "inventory")
    with pytest.raises(PermissionError):
        service.query(importer.policy.principal, "inventory")
    with pytest.raises(PermissionError):
        service.query(executive.policy.principal, "procurement")
    changed = executive.model_copy(
        update={"analytics_workspaces": (warehouse_scope.model_copy(update={"root": other_root}),)}
    )
    other_roster = CompanyOperators(operators=(importer, changed))
    with pytest.raises(ValueError, match="same reviewed storage"):
        validate_jagadamba_roster(other_roster, [None, None])


def test_signed_collection_queue_reconciles_balances_and_rejects_a_superseded_export(tmp_path):
    domain = "receivables"
    resource = "erp-receivables"
    allowed = {P}
    source_as_of = "2026-12-01T18:00:00+05:45"
    later_as_of = "2026-12-02T09:00:00+05:45"
    artifacts = WorkArtifactService(
        {resource: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda actor, scope: actor in allowed and scope == resource,
    )
    service = AnalyticsService(
        artifacts,
        can_import=lambda actor, name: actor == P and name == domain,
        clock=lambda: datetime.fromisoformat(later_as_of),
    )

    def session(access):
        secret = SecretStr("synthetic-signed-dealer-fixture")
        bearer = "Bearer " + secret.get_secret_value()

        def authenticate(headers):
            return P if headers.get("authorization") == bearer else None

        app = preview_host(
            ProductBrowserSessionApp(
                ProductAnalyticsHttpApp(service, authenticate, {domain: access}),
                bearer_secret=secret,
                origin=ORIGIN,
                require_session_context=True,
            ),
            tmp_path,
            analytics_writes=True,
        )
        headers = [(b"origin", ORIGIN.encode())]

        def request(method, url, body=None):
            events = []
            path, _, query = url.partition("?")

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode()}

            async def send(event):
                events.append(event)

            asyncio.run(
                app(
                    {
                        "type": "http",
                        "method": method,
                        "path": path,
                        "headers": headers,
                        "query_string": query.encode(),
                    },
                    receive,
                    send,
                )
            )
            return events[0]["status"], dict(events[0]["headers"]), events[1]["body"]

        headers.append((b"authorization", bearer.encode()))
        status, cookies, new_session = request("POST", "/api/session")
        assert status == 201
        session_data = json.loads(new_session)
        headers.pop()
        headers.extend(
            [
                (b"cookie", cookies[b"set-cookie"].split(b";", 1)[0]),
                (b"x-fyralis-csrf", session_data["csrf_token"].encode()),
                (b"x-fyralis-session-context", session_data["session_context"].encode()),
            ]
        )
        return request

    importer, reader = session("import"), session("read")
    root = "/api/analytics/receivables"
    upload = root + "/import"

    def export(command, remaining, prior=None, *, omit_first=False):
        date = "2026-12-01"
        rows = [
            row(
                "balance",
                date,
                "D1",
                "NPR",
                str(remaining),
                invoice="I1",
                issued="2026-11-01",
                due="2026-11-15",
            ),
            row(
                "balance",
                date,
                "D1",
                "NPR",
                "50",
                invoice="I2",
                issued="2026-11-10",
                due="2026-11-20",
            ),
            row("control", date, "D1", "NPR", str(remaining + 50)),
            row(
                "balance",
                date,
                "D2",
                "NPR",
                "125",
                invoice="I3",
                issued="2026-11-01",
                due="2026-11-18",
            ),
            row("control", date, "D2", "NPR", "125"),
            row(
                "balance",
                date,
                "D3",
                "USD",
                "400",
                invoice="I4",
                issued="2026-11-01",
                due="2026-11-18",
            ),
            row("control", date, "D3", "USD", "400"),
        ]
        if omit_first:
            rows.pop(0)
        return {
            "command_id": command,
            "content_base64": b64encode(write_table(rows, CSV)).decode(),
            "expected_rows": len(rows),
            "as_of": source_as_of,
            "media_type": CSV,
            "expected_total": {"NPR": str(remaining + 175), "USD": "400"},
            **({"expected_revision": prior} if prior is not None else {}),
        }

    def read(cutoff=source_as_of, **filters):
        query = urlencode({"view": "collections_queue", "as_of": cutoff, **filters})
        status, _, raw = reader("GET", f"{root}?{query}")
        assert status == 200, raw
        return json.loads(raw)

    first = export("initial", 100)
    assert reader("POST", upload, first)[0] == 403
    assert importer("POST", upload, first)[0] == 201
    initial = read()
    assert [(r["dealer_id"], r["currency"], r["overdue"]) for r in initial["data"]["queue"]] == [
        ("D1", "NPR", "150"),
        ("D2", "NPR", "125"),
        ("D3", "USD", "400"),
    ]
    assert initial["data"]["queue"][0]["source_rows"] == [2, 3, 4]
    assert initial["data"]["queue"][0]["overdue_invoices"] == 2
    overdue = next(f for f in initial["findings"] if "Invoice I1 " in f["description"])
    stale = read(later_as_of)
    assert stale["stale"]
    assert {r["balance_status"] for r in stale["data"]["queue"]} == {"Older balance"}
    _, _, default_queue = reader("GET", root + "?view=collections_queue")
    assert json.loads(default_queue)["stale"]
    status, _, raw = importer(
        "POST", upload, dict(export("partial-payment", 60, 1), expected_rows=6)
    )
    assert status == 422 and b"control row count" in raw
    assert read() == initial

    status, _, raw = importer("POST", upload, export("partial-payment", 60, 1))
    assert status == 201, raw
    changed = read()
    assert [r["dealer_id"] for r in changed["data"]["queue"]] == ["D2", "D1", "D3"]
    assert (
        next(f for f in changed["findings"] if f["finding_id"] == overdue["finding_id"])["amount"]
        == "60"
    )
    status, _, raw = importer("POST", upload, export("omitted-invoice", 0, 2, omit_first=True))
    assert status == 201, raw
    prior_finding = next(f for f in read()["findings"] if f["finding_id"] == overdue["finding_id"])
    assert prior_finding["status"] == "open"
    assert prior_finding["source"] == changed["original"]

    status, _, raw = importer("POST", upload, export("cleared-balance", 0, 3))
    assert status == 201, raw
    cleared = read(dealer_id="D1")
    assert cleared["data"]["queue"][0]["overdue"] == "50"
    finding = next(f for f in cleared["findings"] if f["finding_id"] == overdue["finding_id"])
    assert finding["status"] == "resolved" and finding["source_rows"] == [2, 4]
    status, _, raw = importer(
        "POST", upload, dict(first, command_id="redelivery", expected_revision=4)
    )
    assert status == 422 and b"superseded" in raw
    assert read(dealer_id="D1") == cleared
    assert read(revision=1) == initial
    context = AnalyticsAskContext(domain=domain, filters={"view": "collections_queue"})
    answered, _, disposition = analytics_answer_text(context, cleared["data"])
    assert disposition == "answer" and "overdue 50" in answered
    paid = read(dealer_id="D1", invoice_id="I1")["data"]
    assert paid["queue"] == []
    assert analytics_answer_text(context, paid)[2] == "answer"
    stale_paid = read(later_as_of, dealer_id="D1", invoice_id="I1")["data"]
    assert analytics_answer_text(context, stale_paid)[2] == "abstention"
    allowed.clear()
    assert reader("GET", root)[0] == 403
