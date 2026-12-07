"""Signed Shaurya three-person pilot on a one-invoice disposable database."""

import argparse
import asyncio
import json
import secrets
import socket
from contextlib import ExitStack
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from types import SimpleNamespace
from urllib.parse import urlencode

import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.tools import PostgresToolAuthority
from scripts.company_release import verify_release
from scripts.serve_company_preview import NoModel, preview_host
from scripts.serve_shaurya_demo import MORNING, isolated_database
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host

ROOT = Path.cwd()
FINANCE = "finance-operator"
SALES = "sales"
CEO = "ceo-reader"
OUTSIDER = "unrelated-reader"
INVOICE_SOURCE = "three-role-aged-reed-f71"
BANK_SOURCE = "three-role-matched-bank-reed-f71"
PARTICIPANTS = {
    FINANCE: "Kiran Joshi (Finance)",
    SALES: "Rita Shah (Sales)",
    CEO: "Anil Karki (CEO)",
    OUTSIDER: "Nisha Paudel (Commercial)",
}
COLLECTIONS = "/api/work/staff-cases/workspace/collections"
FOLLOWUPS = "/api/workspace/follow-ups"
ATTENTION = "/api/workspace/attention"
BANK = "bank-allocations.csv"
AGED = "aged-bills.csv"
POSTING = "BANK-R71-0801"
DUE = "2026-12-09"
INSTRUCTION = "Confirm when Reed expects to remit the remaining amount. Use the signed inbox only."
STAFF_UPDATE = "Reed's office has yet to confirm another payment."
SOURCE_SCOPES = (
    "src/fyralis",
    "plugins/web/client/src",
    "migrations",
    "scripts/serve_company_preview.py",
    "scripts/serve_shaurya_demo.py",
    "tests/support/staff_workflow_host.py",
    "tests/support/shaurya_three_role_pilot.py",
    "tests/product/test_shaurya_three_role_followup.py",
)


def source_identity():
    head = check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    files = check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            *SOURCE_SCOPES,
        ],
        cwd=ROOT,
    )
    digest = sha256()
    for entry in sorted(set(files.split(b"\0")) - {b""}):
        path = ROOT / entry.decode()
        digest.update(entry + b"\0")
        digest.update(sha256(path.read_bytes()).digest() if path.is_file() else b"absent")
    return {"head": head, "sha256": digest.hexdigest()}


async def seed(connect, directory):
    clock = FrozenClock(MORNING + timedelta(days=1))
    no_model = NoModel()
    host = mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=no_model,
        work_model=no_model,
        author_model=no_model,
        sources=(INVOICE_SOURCE, BANK_SOURCE),
        owner=FINANCE,
        staff=(SALES, CEO, OUTSIDER),
        staff_display_names=PARTICIPANTS,
        company_name="Shaurya Cement (synthetic role trial)",
        staff_channel="web",
        staff_workflow_presets={
            "collections": StaffPresetInputs.model_validate(
                {
                    "sources": {
                        AGED: {"resource_id": INVOICE_SOURCE, "artifact_id": AGED},
                        BANK: {"resource_id": BANK_SOURCE, "artifact_id": BANK},
                    },
                    "staff": {"sales": SALES},
                }
            )
        },
    )
    host.source(
        INVOICE_SOURCE,
        AGED,
        [
            {
                "account": "Reed",
                "bill": "F-71",
                "overdue_rupees": "275000",
                "days_late": "20",
                "rep": SALES,
            }
        ],
    )
    host.source(
        BANK_SOURCE,
        BANK,
        [
            {
                "account": "Reed",
                "bill": "F-71",
                "posting": POSTING,
                "allocated_rupees": "75000",
                "currency": "NPR",
            },
            {
                "account": "Unmatched",
                "bill": "U-22",
                "posting": "BANK-UNRELATED",
                "allocated_rupees": "9000",
                "currency": "NPR",
            },
        ],
    )
    finance = await host.session(FINANCE, shaurya_workspace=True, shaurya_follow_up_issuer=True)
    review, _ = await finance(
        "POST",
        "/api/ask",
        {
            "mode": "auto",
            "question": "Start collections",
            "message_text": "Start collections",
            "request_id": "three-role-reviewed-setup",
        },
    )
    activated, _ = await finance(
        "POST",
        "/api/work/staff-cases/confirm",
        {
            "token": review["staff_case_preview"]["token"],
        },
    )
    return host, finance, activated["subscription_id"]


def set_ceo_source_access(host, connect, resources):
    manager = host.principals[IMPORTER]
    ceo = host.principals[CEO]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda actor, tenant: actor == manager and tenant == manager.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    reviewed_finance = authority.grant(host.principals[FINANCE], PREVIEW)
    assert reviewed_finance is not None
    previous = authority.grant(ceo, PREVIEW)
    grant = reviewed_finance.model_copy(
        update={
            "grant_id": "synthetic-ceo-original-preview",
            "principal_id": ceo.principal_id,
            "resource_ids": frozenset(resources),
        }
    )
    authority.put_grant(manager, grant, expected=previous)


def evidence_path(detail):
    record = detail["selected_record"]
    evidence = next(ref for ref in record["source_refs"] if ref["artifact_id"] == BANK)
    return f"{COLLECTIONS}/cases/{record['id']}/evidence/{evidence['evidence_id']}?" + urlencode(
        {
            "subscription_id": detail["subscription_id"],
            "snapshot_id": detail["snapshot_id"],
        }
    )


async def issue_request(host, finance, subscription):
    sales = await host.session(SALES, shaurya_workspace=True)
    ceo = await host.session(CEO, shaurya_workspace=True)
    outsider = await host.session(OUTSIDER, shaurya_workspace=True)
    assert len({host.principals[role].principal_id for role in PARTICIPANTS}) == 4
    page, _ = await finance("GET", COLLECTIONS)
    (record,) = page["domain"]["records"]
    assert record["key"] == ["Reed", "F-71"]
    assert page["subscription_id"] == subscription
    selection = {
        "workflow": "collections",
        "subscription_id": subscription,
        "case_id": record["id"],
    }
    case_path = (
        COLLECTIONS
        + "?"
        + urlencode({name: selection[name] for name in ("subscription_id", "case_id")})
    )
    detail, _ = await finance("GET", case_path)
    amounts = {cell["id"]: cell["value"] for cell in detail["selected_record"]["cells"]}
    assert amounts["net_posted"] == "75000" and amounts["overdue_balance"] == "200000", amounts
    bank = evidence_path(detail)
    original, _ = await finance("GET", bank)
    assert POSTING in original["content"] and "75000" in original["content"]
    assert "BANK-UNRELATED" not in original["content"]
    target = FOLLOWUPS + "/record"
    read_context = target + "?" + urlencode(selection)
    context, _ = await finance("GET", read_context)
    assert context["eligible"] and not context["follow_up"]
    command = {
        **selection,
        "snapshot_id": context["snapshot_id"],
        "owner_id": SALES,
        "instruction": INSTRUCTION,
        "command_id": "three-role-issue",
        "due_date": DUE,
    }
    correction, _ = await finance("POST", target, {**command, "due_date": "2026-12-07"}, status=422)
    assert "today or a later due date" in correction["detail"]
    context, _ = await finance("GET", read_context)
    assert context["follow_up"] is None
    issued, _ = await finance("POST", target, command)
    assert (issued["requester_id"], issued["owner_id"], issued["status"]) == (
        FINANCE,
        SALES,
        "requested",
    )
    replay, _ = await finance("POST", target, command)
    assert issued["id"] == replay["id"] and replay["accepted_at"] is None
    followup_id = issued["id"]
    request_path = FOLLOWUPS + "/" + followup_id
    received, _ = await sales("GET", ATTENTION)
    (sales_notice,) = [
        item for item in received["items"] if item["target"].get("follow_up_id") == followup_id
    ]
    assert sales_notice["target"]["direction"] == "received"
    role_view, _ = await sales("GET", request_path)
    assert role_view["status"] == "requested" and role_view["can_accept"]
    assert role_view["subscription_id"] is None and role_view["case_id"] is None
    await finance("POST", request_path + "/accept", {}, status=403)
    await sales("GET", bank, status=403)
    for reader in (ceo, outsider):
        denied, _ = await reader("GET", request_path, status=403)
        await reader("GET", case_path, status=403)
        await reader("GET", bank, status=403)
        items, _ = await reader("GET", ATTENTION)
        assert all(item["target"].get("follow_up_id") != followup_id for item in items["items"])
        assert all(
            value not in json.dumps(denied) for value in (INSTRUCTION, STAFF_UPDATE, POSTING)
        )
    receipt = {
        "identity": source_identity(),
        "actors": PARTICIPANTS,
        "invoice": record["key"],
        "posting": POSTING,
        "finance_record": case_path,
        "finance_source": bank,
        "overdue_npr": amounts["overdue_balance"],
        "posted_npr": amounts["net_posted"],
        "follow_up_id": followup_id,
        "correction": correction["detail"],
        "legacy_reader_denial": {"ceo": 403, "outsider": 403},
    }
    return receipt, SimpleNamespace(
        finance=finance,
        sales=sales,
        ceo=ceo,
        outsider=outsider,
        request_path=request_path,
        followup_id=followup_id,
        case_path=case_path,
        finance_source=bank,
        read_context=read_context,
    )


async def accept_and_report(flow):
    path, sales, finance = flow.request_path, flow.sales, flow.finance
    accepted, _ = await sales("POST", path + "/accept", {})
    assert accepted["accepted_at"] and accepted["status"] == "accepted"
    replay, _ = await sales("POST", path + "/accept", {})
    assert replay["accepted_at"] == accepted["accepted_at"]
    after, _ = await finance("GET", flow.read_context)
    assert after["follow_up"]["accepted_at"] == accepted["accepted_at"]
    await sales("POST", path + "/updates", {"command_id": "pilot-update", "text": STAFF_UPDATE})
    private, _ = await finance("GET", path)
    assert private["instruction"] == INSTRUCTION and private["updates"][0]["text"] == STAFF_UPDATE
    return accepted["accepted_at"]


async def native_gate(connect, directory):
    host, finance, subscription = await seed(connect, directory)
    receipt, flow = await issue_request(host, finance, subscription)
    shared_list = FOLLOWUPS + "/shared"
    shared_path = shared_list + "/" + flow.followup_id
    share_path = flow.request_path + "/share"
    assert (await flow.ceo("GET", shared_list))[0]["items"] == []
    await flow.ceo("GET", shared_path, status=404)
    await flow.sales("POST", share_path, {"reviewer_id": CEO}, status=(403, 404))
    await finance("POST", share_path, {"reviewer_id": "outside-the-roster"}, status=(403, 422))
    assert (await flow.ceo("GET", shared_list))[0]["items"] == []
    shared, _ = await finance("POST", share_path, {"reviewer_id": CEO})
    assert shared["shared_with"]["id"] == CEO
    replay, _ = await finance("POST", share_path, {"reviewer_id": CEO})
    assert replay["id"] == shared["id"]
    (pending,) = (await flow.ceo("GET", shared_list))[0]["items"]
    assert pending["id"] == flow.followup_id
    assert pending["status"] == "requested" and pending["accepted_at"] is None
    accepted_at = await accept_and_report(flow)
    (listed,) = (await flow.ceo("GET", shared_list))[0]["items"]
    current, _ = await flow.ceo("GET", shared_path)
    assert listed == current
    assert (current["id"], current["record_label"], current["owner_label"]) == (
        flow.followup_id,
        "Reed / F-71",
        PARTICIPANTS[SALES],
    )
    assert (current["due_date"], current["accepted_at"], current["status"]) == (
        DUE,
        accepted_at,
        "accepted",
    )
    assert (
        not {"instruction", "updates", "latest_update_id", "subscription_id", "case_id"}
        & current.keys()
    )
    assert all(value not in json.dumps(current) for value in (INSTRUCTION, STAFF_UPDATE, POSTING))
    assert current["source"] is None and current["bank_source"] is None
    assert current.get("finance") is None
    assert (await flow.outsider("GET", shared_list))[0]["items"] == []
    await flow.outsider("GET", shared_path, status=404)
    await flow.ceo("GET", flow.request_path, status=403)
    await flow.ceo("GET", flow.case_path, status=403)
    await flow.ceo("GET", flow.finance_source, status=403)
    await flow.ceo("POST", flow.request_path + "/accept", {}, status=403)
    await flow.ceo(
        "POST",
        flow.request_path + "/updates",
        {
            "command_id": "reviewer-cannot-update",
            "text": "Reviewer update",
        },
        status=403,
    )
    await flow.ceo("DELETE", share_path, status=(403, 404))

    set_ceo_source_access(host, connect, (INVOICE_SOURCE,))
    current, _ = await flow.ceo("GET", shared_path)
    assert current["source"]["artifact_id"] == AGED and current["bank_source"] is None
    assert current.get("finance") is None
    original, _ = await flow.ceo("GET", shared_path + "/source")
    assert "F-71" in original["content"] and "275000" in original["content"]
    await flow.ceo("GET", shared_path + "/bank-source", status=(403, 404))

    set_ceo_source_access(host, connect, (BANK_SOURCE,))
    current, _ = await flow.ceo("GET", shared_path)
    assert current["source"] is None and current["bank_source"]["artifact_id"] == BANK
    assert current.get("finance") is None
    posted, _ = await flow.ceo("GET", shared_path + "/bank-source")
    assert POSTING in posted["content"] and "75000" in posted["content"]
    assert "BANK-UNRELATED" not in posted["content"]
    await flow.ceo("GET", shared_path + "/source", status=(403, 404))

    set_ceo_source_access(host, connect, (INVOICE_SOURCE, BANK_SOURCE))
    current, _ = await flow.ceo("GET", shared_path)
    assert (
        current["source"]["artifact_id"] == AGED and current["bank_source"]["artifact_id"] == BANK
    )
    assert current["finance"] == {
        "currency": "NPR",
        "overdue_balance": "200000",
        "net_posted": "75000",
    }
    assert (await flow.ceo("GET", shared_list))[0]["items"][0].get("finance") is None
    await finance("DELETE", share_path)
    assert (await flow.ceo("GET", shared_list))[0]["items"] == []
    await flow.ceo("GET", shared_path, status=404)
    await flow.ceo("GET", shared_path + "/bank-source", status=(403, 404))
    await finance("POST", share_path, {"reviewer_id": CEO})
    restored, _ = await flow.ceo("GET", shared_path)
    assert restored == current
    assert (await flow.ceo("GET", shared_path + "/bank-source"))[0]["content"] == posted["content"]
    assert (await flow.ceo("GET", shared_path + "/source"))[0]["content"] == original["content"]
    host.source(
        BANK_SOURCE,
        BANK,
        [
            {
                "account": "Reed",
                "bill": "F-71",
                "posting": POSTING,
                "allocated_rupees": "70000",
                "currency": "NPR",
            }
        ],
        expected_revision=1,
    )
    stale, _ = await flow.ceo("GET", shared_path)
    assert stale["accepted_at"] == accepted_at and stale["bank_source"] is None
    assert stale.get("finance") is None
    assert stale["source"] == restored["source"]
    await flow.ceo("GET", shared_path + "/bank-source", status=(403, 404))
    await finance("DELETE", share_path)
    await finance("POST", share_path, {"reviewer_id": CEO})
    refreshed, _ = await flow.ceo("GET", shared_path)
    assert refreshed["accepted_at"] == accepted_at
    assert refreshed["bank_source"]["logical_revision"] == 2
    assert refreshed["finance"] == {
        "currency": "NPR",
        "overdue_balance": "205000",
        "net_posted": "70000",
    }
    revised_posting, _ = await flow.ceo("GET", shared_path + "/bank-source")
    assert POSTING in revised_posting["content"] and "70000" in revised_posting["content"]
    return {
        **receipt,
        "status": "pass",
        "accepted_at": accepted_at,
        "shared_status": restored,
        "revocation_and_restore": "pass",
        "stale_original_recovery": "pass",
        "independent_originals": {"aged": original["content"], "bank": posted["content"]},
    }


def serve_roles(host, assets, release, directory):
    with ExitStack() as stack:
        listeners = [
            stack.enter_context(socket.create_server(("127.0.0.1", 0))) for _ in PARTICIPANTS
        ]
        origins, apps = {}, {}
        for role, sock in zip(PARTICIPANTS, listeners, strict=True):
            port = sock.getsockname()[1]
            origin = f"http://127.0.0.1:{port}"
            origins[role] = origin + "/"
            product = ProductGoalBrowserHttpApp(
                host.runtime,
                policy=host.policies[role],
                bearer_secret=SecretStr(secrets.token_urlsafe(32)),
                origin=origin,
                secure_cookie=False,
                direct_local_access=True,
                require_session_context=True,
                release_id=release,
                shaurya_workspace=True,
                shaurya_workflow_home=True,
                shaurya_morning_brief=role == CEO,
                shaurya_follow_up_issuer=role == FINANCE,
                staff_questions=host.mailbox,
                operation_availability={"ask": False, "goal_create": False},
            )
            apps[port] = preview_host(product, assets, work_writes=True)

        async def router(scope, receive, send):
            port = scope["server"][1] if scope["type"] == "http" else listeners[0].getsockname()[1]
            await apps[port](scope, receive, send)

        (directory / "origins.json").write_text(
            json.dumps(
                {
                    "origins": origins,
                    "release_id": release,
                    "identity": source_identity(),
                },
                indent=2,
            )
        )
        server = uvicorn.Server(
            uvicorn.Config(
                router, lifespan="off", log_level="warning", proxy_headers=False, access_log=False
            )
        )
        server.run(sockets=listeners)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("baseline", "gate", "serve"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pg-socket", type=Path, default=Path("/tmp"))
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--native-proof", type=Path)
    args = parser.parse_args()
    if args.operation == "serve":
        if not (args.assets and args.native_proof):
            parser.error("Signed browser trials require local builds and an exact native proof")
        dirty = check_output(["git", "status", "--porcelain", "--", *SOURCE_SCOPES], cwd=ROOT)
        if dirty:
            parser.error("Browser trial source must match the sealed checkout")
        report = json.loads(args.native_proof.read_text())
        source = source_identity()
        if report.get("identity") != source or report.get("status") != "pass":
            parser.error("Exact passing source-bound native proof required")
        package = args.assets.resolve().parents[1]
        release = verify_release(
            package / "release.json", static_root=args.assets, runtime_root=package
        )
        if release.source_revision != source["head"]:
            parser.error("Browser release must match the native source revision")
    args.directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (
        isolated_database(args.pg_socket) as url,
        ConnectionPool(url, min_size=2, max_size=8, reset=reset_pool_connection) as pool,
    ):
        installation = args.directory / "installation"
        if args.operation == "gate":
            starting_source = source_identity()
            receipt = asyncio.run(native_gate(pool.connection, installation))
            assert starting_source == receipt["identity"] == source_identity()
            (args.directory / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")
            return
        host, finance, subscription = asyncio.run(seed(pool.connection, installation))
        if args.operation == "baseline":
            receipt, flow = asyncio.run(issue_request(host, finance, subscription))
            receipt["accepted_at"] = asyncio.run(accept_and_report(flow))
            receipt["status"] = "finance-and-staff-pass-ceo-access-denied"
            (args.directory / "result.json").write_text(json.dumps(receipt, indent=2))
            return
        set_ceo_source_access(host, pool.connection, (INVOICE_SOURCE, BANK_SOURCE))
        serve_roles(host, args.assets, release.release_id, args.directory)


if __name__ == "__main__":
    main()
