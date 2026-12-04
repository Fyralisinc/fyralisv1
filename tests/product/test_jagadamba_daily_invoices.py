import json
from base64 import b64decode, b64encode
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.jagadamba_invoice import ERP_RESOURCE
from fyralis.connectors.operations.local_formats import CSV, read_table, write_table
from fyralis.foundation import AccessLabel
from fyralis.tools import ArtifactRef
from tests.tools.test_dispatch import P
from tests.tools.test_jagadamba_invoice import export
from tests.tools.test_jagadamba_review import signed_reconciliation_requests


def test_daily_receiving_waits_for_complete_exports_then_publishes_once(tmp_path, monkeypatch):
    """OASIS UBL's 100 kg bill and 90 kg receipt, with synthetic later postings."""
    grants = {P}

    def store():
        return WorkArtifactService(
            {ERP_RESOURCE: (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
            authorize=lambda p, r: p in grants and r == ERP_RESOURCE,
        )

    def session(importer=False, finance=False):
        return signed_reconciliation_requests(
            store(),
            P,
            None,
            SimpleNamespace(can_request=lambda p: p == P) if finance else None,
            None,
            tmp_path,
            importer=importer,
        )

    importer, reader = session(True), session()
    path = "/api/invoices/daily"

    def at(day, hour="18"):
        return (
            path
            + "?"
            + urlencode({"plant": "PLANT-1", "as_of": (f"2026-11-{day}T{hour}:00:00+05:45")})
        )

    first_day, next_day = at(29), at(30)
    empty_body = json.loads(reader("GET", first_day)[2])
    assert empty_body["status"] == "awaiting_batch"
    assert empty_body["report"] is None

    def payload(day, revision, *, late=False):
        cutoff = f"2026-11-{day}T18:00:00+05:45"
        bill = ("invoice", "A", "", "100", "kg", "2026-11-29T15:00:00+05:45")
        records = [
            bill,
            ("receipt", "A", "658398-1", "90", "KG", ""),
            ("receipt_control", "A", "", "100" if late else "90", "kg", ""),
        ]
        if late:
            records.append(("receipt", "A", "658399-1", "10", "kg", ""))
        rows = read_table(export("A00095678", str(day), records), CSV)
        second = [
            ("invoice", "B", "", "1000", "KG", "2026-11-29T15:00:00+05:45"),
            ("receipt_control", "B", "", "0", "kg", ""),
        ]
        rows += read_table(export("INVOICE-B", str(day), second), CSV)
        for row in rows:
            row["posted_at"] = (
                cutoff
                if row["record_type"] == "receipt_control" or row["receipt_id"] == "658399-1"
                else "2026-11-29T13:00:00+05:45"
            )
        groups = {
            "invoices": [r for r in rows if r["record_type"] == "invoice"],
            "movements": [r for r in rows if r["record_type"] == "receipt"],
            "controls": [
                {**r, "movement_count": (2 if late else 1) if r["line_id"] == "A" else 0}
                for r in rows
                if r["record_type"] == "receipt_control"
            ],
        }
        return {
            "plant": "PLANT-1",
            "as_of": cutoff,
            "expected_revision": revision,
            **{key: b64encode(write_table(value, CSV)).decode() for key, value in groups.items()},
        }

    first = payload(29, None)
    assert reader("POST", path, first)[0] == 403
    status, _, raw = importer("POST", path, first)
    assert status == 201, raw
    report = json.loads(reader("GET", first_day)[2])
    first_rows = report["report"]["findings"]
    assert report["status"] == "ready"
    assert json.loads(reader("GET", at(29, "19"))[2])["status"] == "awaiting_batch"
    assert [(r["invoice_id"], r["gap"], r["status"]) for r in first_rows] == [
        ("A00095678", "0.01", "open"),
        ("INVOICE-B", "1", "open"),
    ]
    exception = {
        "plant": "PLANT-1",
        "revision": report["revision"]["logical_revision"],
        "finding_id": first_rows[0]["finding_id"],
    }
    assert reader("POST", path + "/exception", exception)[0] == 403
    finance = session(finance=True)
    status, _, raw = finance("POST", path + "/exception", exception)
    assert status == 200, raw
    opened = json.loads(raw)
    assert opened["invoice"]["invoice_id"] == "A00095678"
    assert finance("POST", path + "/exception", exception)[2] == raw
    selected = opened["invoice"]["revision"]
    detail_path = f"/api/invoices/{selected['artifact_id']}?" + urlencode(
        {
            "revision": selected["logical_revision"],
            "as_of": opened["as_of"],
        }
    )
    status, _, raw = finance("GET", detail_path)
    detail = json.loads(raw)
    assert status == 200 and detail["lines"][0]["gap"] == "0.01"
    derived = ArtifactRef.model_validate(detail["source"]["original"])
    batch = ArtifactRef.model_validate(report["revision"])
    assert store().manifest(P, derived).sources == (batch,)

    second = payload(30, 1, late=True)
    status, _, raw = importer("POST", path, dict(second, movements=None))
    assert status == 422 and b"movements" in raw
    stale = json.loads(session()("GET", next_day)[2])
    assert stale["status"] == "awaiting_batch" and stale["report"] == report["report"]
    second_movements = read_table(b64decode(second["movements"]), CSV)
    truncated = b64encode(write_table(second_movements[:1], CSV)).decode()
    status, _, raw = importer("POST", path, dict(second, movements=truncated))
    assert status == 422 and b"receiving control" in raw.lower()
    assert json.loads(reader("GET", next_day)[2]) == stale

    write = WorkArtifactService._write
    artifact_id = report["revision"]["artifact_id"]

    def interrupt_publish(target, body, *, immutable=False):
        if target.parent.name == "heads" and json.loads(body)["artifact_id"] == artifact_id:
            raise OSError("Interrupted daily brief publication")
        write(target, body, immutable=immutable)

    with monkeypatch.context() as fault:
        fault.setattr(WorkArtifactService, "_write", staticmethod(interrupt_publish))
        with pytest.raises(OSError, match="Interrupted daily brief"):
            importer("POST", path, second)
    assert json.loads(session()("GET", next_day)[2]) == stale

    status, _, raw = session(True)("POST", path, second)
    assert status == 201, raw
    assert session(True)("POST", path, second)[2] == raw
    updated = json.loads(session()("GET", next_day)[2])
    assert finance("POST", path + "/exception", exception)[0] == 422
    assert updated["status"] == "ready"
    updated_rows = updated["report"]["findings"]
    assert [(r["gap"], r["status"]) for r in updated_rows] == [("0", "cleared"), ("1", "open")]
    assert updated_rows[0]["finding_id"] == first_rows[0]["finding_id"]
    assert updated_rows[0]["receipt_rows"] == {"658398-1": 2, "658399-1": 3}
    source = updated["report"]["movements"]
    download = (
        f"/api/artifacts/{ERP_RESOURCE}/{source['artifact_id']}"
        f"?revision={source['logical_revision']}&download=1"
    )
    assert reader("GET", download)[2] == b64decode(second["movements"])
    assert importer("POST", path, dict(first, expected_revision=2))[0] == 422
    assert json.loads(reader("GET", next_day)[2]) == updated

    # An invoice that disappears even from the independent roster needs review.
    correction = dict(second, expected_revision=updated["revision"]["logical_revision"])
    for key in ("invoices", "controls"):
        rows = read_table(b64decode(second[key]), CSV)
        correction[key] = b64encode(
            write_table([r for r in rows if r["line_id"] == "A"], CSV)
        ).decode()
    assert importer("POST", path, correction)[0] == 201
    corrected = json.loads(reader("GET", next_day)[2])
    missing = corrected["report"]["findings"][1]
    assert missing["finding_id"] == first_rows[1]["finding_id"]
    assert (missing["status"], missing["invoice_row"], missing["gap"]) == (
        "needs_review",
        None,
        "1",
    )
    assert (
        importer(
            "POST", path, dict(second, expected_revision=corrected["revision"]["logical_revision"])
        )[0]
        == 422
    )
    assert json.loads(reader("GET", next_day)[2]) == corrected
    grants.clear()
    assert reader("GET", next_day)[0] == 403
    assert reader("GET", download)[0] == 403
