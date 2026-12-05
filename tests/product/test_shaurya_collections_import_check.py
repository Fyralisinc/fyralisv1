"""Run the Ops cutoff check through signed Collections setup and upload over TLS."""

import base64
import json
import socket
import ssl
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

import httpx2
import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from scripts.serve_company_preview import NoModel, preview_host
from tests.support.staff_workflow_host import IMPORTER, TENANT, mount_staff_workflow_host

AGED = "aged-bills.csv"
BANK = "bank-allocations.csv"
FIRST_CUTOFF = "2026-12-03T16:00:00+05:45"
NEXT_CUTOFF = "2026-12-04T16:00:00+05:45"
OPERATOR = "finance-reader"
SALES = "sales"
RELEASE = "shaurya-synthetic-import-check"
REDIRECT_CREDENTIAL = "synthetic-cutoff-probe-redirect-test-only"
CREDENTIALS = {
    OPERATOR: "cutoff-fixture-auth-0123456789a=",
    IMPORTER: "synthetic-cutoff-probe-test-credential-import",
    SALES: "synthetic-cutoff-probe-test-credential-sales",
}


@contextmanager
def _signed_tls(host, folder):
    cert, key = folder / "server.crt", folder / "server.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=Shaurya Collections test",
            "-addext",
            "subjectAltName=IP:127.0.0.1,DNS:localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        timeout=20,
    )
    with socket.create_server(("127.0.0.1", 0)) as listener:
        origin = f"https://127.0.0.1:{listener.getsockname()[1]}"
        profiles = []
        for role, raw_secret in CREDENTIALS.items():
            secret = SecretStr(raw_secret)
            app = ProductGoalBrowserHttpApp(
                host.runtime,
                policy=host.policies[role],
                bearer_secret=secret,
                origin=origin,
                secure_cookie=True,
                require_session_context=True,
                shaurya_workspace=True,
                release_id=RELEASE,
            )
            profiles.append((secret, app))
        app = preview_host(ProductOperatorRouter(tuple(profiles)), host.web, work_writes=True)
        requests = []

        async def observed_app(scope, receive, send):
            requests.append((scope["method"], scope["path"]))
            if (
                dict(scope["headers"]).get(b"authorization")
                == f"Bearer {REDIRECT_CREDENTIAL}".encode()
            ):
                location = origin.replace("127.0.0.1", "localhost") + "/redirect-target"
                await send(
                    {
                        "type": "http.response.start",
                        "status": 307,
                        "headers": [(b"location", location.encode())],
                    }
                )
                await send({"type": "http.response.body", "body": b""})
                return
            await app(scope, receive, send)

        server = uvicorn.Server(
            uvicorn.Config(
                observed_app,
                ssl_certfile=cert,
                ssl_keyfile=key,
                access_log=False,
                log_level="warning",
                lifespan="off",
                proxy_headers=False,
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            yield origin, cert, requests
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def test_cutoff_monitor_alerts_on_partial_import_and_recovers(
    postgres_database_url,
    tmp_path,
    instant,
    record_property,
):
    aged_rows = [
        {
            "account": "Private sample dealer",
            "bill": "Synthetic invoice",
            "overdue_rupees": "275000",
            "days_late": "20",
            "rep": SALES,
        }
    ]
    bank_rows = [
        {
            "account": "Private sample dealer",
            "bill": "Synthetic invoice",
            "posting": "B1",
            "allocated_rupees": "75000",
            "currency": "NPR",
        }
    ]
    no_model = NoModel()
    with ConnectionPool(postgres_database_url, reset=reset_pool_connection) as pool:
        host = mount_staff_workflow_host(
            pool.connection,
            tmp_path / "installation",
            clock=FrozenClock(instant),
            ask_model=no_model,
            work_model=no_model,
            author_model=no_model,
            sources=("aged-erp", "bank-erp"),
            owner=OPERATOR,
            staff=(SALES,),
            staff_channel="web",
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            AGED: {"artifact_id": AGED, "resource_id": "aged-erp"},
                            BANK: {"artifact_id": BANK, "resource_id": "bank-erp"},
                        },
                        "staff": {"sales": SALES},
                    }
                ),
            },
        )
        first_aged = host.source_payload("aged-erp", AGED, aged_rows)
        first_bank = host.source_payload("bank-erp", BANK, bank_rows)
        next_aged = host.source_payload(
            "aged-erp",
            AGED,
            [{**aged_rows[0], "days_late": "21"}],
            1,
        )
        aged_path, bank_path = tmp_path / AGED, tmp_path / BANK
        control_path = tmp_path / "independent-finance-control.json"
        receipt_path = tmp_path / "finance-preflight.json"
        credential = tmp_path / "probe-secret"
        credential.write_text(CREDENTIALS[OPERATOR] + "\n")
        credential.chmod(0o600)
        observed = []

        def confirm(cutoff, aged, bank, expected_balance):
            aged_path.write_bytes(base64.b64decode(aged.data_base64))
            bank_path.write_bytes(base64.b64decode(bank.data_base64))
            control_path.write_text(
                json.dumps(
                    {
                        "account": "Private sample dealer",
                        "bill": "Synthetic invoice",
                        "aged_amount_basis": "gross",
                        "expected_balance": expected_balance,
                        "aged_cutoff": cutoff,
                        "allocations_cutoff": cutoff,
                        "balance_cutoff": cutoff,
                    }
                )
            )
            started = time.monotonic()
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.check_shaurya_collections_exports",
                    "--aged",
                    str(aged_path),
                    "--allocations",
                    str(bank_path),
                    "--control",
                    str(control_path),
                ],
                capture_output=True,
                timeout=20,
            )
            assert result.returncode == 0 and not result.stderr, result.stderr
            receipt_path.write_bytes(result.stdout)
            observed.append(
                {
                    "step": "Finance preflight",
                    "cutoff": cutoff,
                    "exit": result.returncode,
                    "seconds": round(time.monotonic() - started, 3),
                }
            )

        with (
            _signed_tls(host, tmp_path) as (origin, cert, requests),
            httpx2.Client(
                base_url=origin,
                verify=ssl.create_default_context(cafile=str(cert)),
                trust_env=False,
                headers={"Origin": origin},
            ) as importer,
        ):
            login = importer.post(
                "/api/session",
                headers={"Authorization": "Bearer " + CREDENTIALS[IMPORTER]},
            )
            assert login.status_code == 201
            importer.headers.update(
                {
                    "X-Fyralis-CSRF": login.json()["csrf_token"],
                    "X-Fyralis-Session-Context": login.json()["session_context"],
                }
            )

            def publish(export):
                outcome = importer.post("/api/artifacts", json=export.model_dump(mode="json"))
                assert outcome.status_code == 201
                return outcome.json()["artifact"]["logical_revision"]

            def check(cutoff, code, status, *, tenant=TENANT, release_id=RELEASE):
                started = time.monotonic()
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "scripts.check_shaurya_collections_import",
                        "--origin",
                        origin,
                        "--credential-file",
                        str(credential),
                        "--expected-cutoff",
                        cutoff,
                        "--finance-receipt",
                        str(receipt_path),
                        "--ca-file",
                        str(cert),
                        "--tenant",
                        tenant,
                        "--release-id",
                        release_id,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                assert result.returncode == code, result.stderr
                assert (result.stdout + result.stderr).strip() == status
                assert not (result.stdout if code else result.stderr)
                observed.append(
                    {
                        "step": status,
                        "cutoff": cutoff,
                        "exit": result.returncode,
                        "seconds": round(time.monotonic() - started, 3),
                    }
                )

            confirm("2026-12-03T10:15:00+00:00", first_aged, first_bank, "200000")
            assert publish(first_aged) == 1
            check(FIRST_CUTOFF, 1, "ALERT: bank-allocations.csv is missing.")
            assert publish(first_bank) == 1
            check(FIRST_CUTOFF, 0, "OK: both Collections exports match the approved cutoff.")
            check(NEXT_CUTOFF, 1, "ALERT: Finance receipt is for a different reporting cutoff.")
            receipt_path.write_text(json.dumps({"result": "pass", "cutoff": NEXT_CUTOFF}))
            check(NEXT_CUTOFF, 1, "ALERT: Finance receipt is missing or invalid.")

            confirm(NEXT_CUTOFF, first_aged, first_bank, "200000")
            before = len(requests)
            check(
                NEXT_CUTOFF, 1, "ALERT: Signed session is for a different tenant.", tenant="other"
            )
            assert requests[before:] == [("POST", "/api/session"), ("DELETE", "/api/session")]
            before = len(requests)
            check(
                NEXT_CUTOFF,
                1,
                "ALERT: Signed session is for a different release.",
                release_id="other",
            )
            assert requests[before:] == [("POST", "/api/session"), ("DELETE", "/api/session")]
            check(NEXT_CUTOFF, 0, "OK: both Collections exports match the approved cutoff.")

            invalid_bank = host.source_payload("bank-erp", BANK, [{"invalid_header": "0"}], 1)
            next_bank = host.source_payload(
                "bank-erp",
                BANK,
                [{**bank_rows[0], "allocated_rupees": "100000"}],
                2,
            )
            confirm(NEXT_CUTOFF, next_aged, next_bank, "175000")
            assert publish(next_aged) == 2
            check(NEXT_CUTOFF, 1, "ALERT: bank-allocations.csv does not match the Finance receipt.")
            assert publish(invalid_bank) == 2
            check(NEXT_CUTOFF, 1, "ALERT: bank-allocations.csv is invalid.")
            assert publish(next_bank) == 3
            check(NEXT_CUTOFF, 0, "OK: both Collections exports match the approved cutoff.")

            credential.write_text(CREDENTIALS[SALES])
            check(NEXT_CUTOFF, 1, "ALERT: Signed Collections setup read returned HTTP 403.")
            credential.write_text(REDIRECT_CREDENTIAL)
            before = len(requests)
            check(NEXT_CUTOFF, 1, "ALERT: Signed session request returned HTTP 307.")
            assert requests[before:] == [("POST", "/api/session")]
        record_property("cutoff_check", json.dumps(observed))
