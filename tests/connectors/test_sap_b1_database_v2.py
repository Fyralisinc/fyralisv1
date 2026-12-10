"""Independent relational values through the actual shared worker; OFFLINE only."""

import json
import multiprocessing
import time as clock
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.database_v2 import read_database_page_v2
from fyralis.connectors.sap_b1.extraction_v2 import decode_native_extraction_v2
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

from .test_sap_b1_database_metadata_v2 import BP, DOCUMENT, ITEM, LINES, config_v2, metadata_rows

KEYS = (
    "A",
    "A ",
    "a",
    "Ā",
    "é",
    "中",
    "Q';DROP TABLE OITM--",
    "B",
    *(f"P{i:02}" for i in range(24)),
)


def records(resource, count=32, lines=2):
    result = []
    for i in range(count):
        day = date(2026, 12, 6) if i % 3 else None
        if resource == "Items":
            row = (
                KEYS[i],
                "सामग्री" if i % 3 else None,
                "Y" if i % 2 else "N",
                day,
                93005 if day else None,
                Decimal("1234567890123.123456") if day else None,
            )
        elif resource == "BusinessPartners":
            row = (
                "Q';DROP--" if i == 6 else KEYS[i],
                "ग्राहक" if i % 3 else None,
                "C" if i % 2 else "S",
                day,
                235959 if day else None,
            )
        else:
            row = (
                i + 1,
                i + 1001,
                "I",
                "C-001",
                day,
                "USD",
                Decimal("123.123456"),
                None,
                Decimal("1.000001"),
                "C" if resource == "Invoices" else "Y",
                day,
                93005 if day else None,
            )
        result.append(row)
    return tuple(result)


@dataclass
class RealFixtureFactory:
    path: str
    fault: str = ""
    count: int = 32
    lines: int = 2

    def __call__(self, config, credentials):
        session = RealFixtureSession(self.path, config, self.fault, self.count, self.lines)
        session.event("connect")
        if self.fault == "slow_connect":
            clock.sleep(2.2)
        return session


@dataclass
class RealFixtureSession:
    path: str
    config: object
    fault: str
    count: int
    lines: int

    def event(self, item):
        with Path(self.path).open("a") as stream:
            stream.write(json.dumps(item) + "\n")

    def identity(self):
        self.event("identity")
        return (
            "WRONG" if self.fault == "identity" else self.config.database
        ), self.config.schema_name

    def schema(self):
        self.event("schema")
        if self.fault == "slow_schema":
            clock.sleep(2.25)
        rows = metadata_rows(self.config)
        return rows[:-1] if self.fault == "schema" else rows

    def select(self, sql, parameters):
        child = any(table in sql for table in ("[RDR1]", "[INV1]", '"RDR1"', '"INV1"'))
        self.event(
            [
                "children" if child else "headers",
                sql,
                [p.hex() if type(p) is bytes else p for p in parameters],
            ]
        )
        if (child and self.fault in ("child_hang", "cancel_hang")) or (
            not child and self.fault == "header_hang"
        ):
            clock.sleep(30)
        if child:
            rows = tuple(
                (key, line, "A", "लाइन", Decimal("1.000001"), Decimal("0.100001"), "USD")
                for key in parameters
                for line in range(self.lines)
            )[:129]
            if self.fault == "child_missing":
                return ()
            if self.fault == "child_duplicate":
                return rows[:1] * 2
            if self.fault == "child_foreign":
                return ((99999, *rows[0][1:]),)
            if self.fault == "child_order":
                return rows[::-1]
            if self.fault == "child_error":
                raise RuntimeError("secret-password/vendor-host")
            if self.fault == "response_bytes":
                return tuple((*r[:3], "क" * 200, *r[4:]) for r in rows)
            return rows
        native = records(self.config.resource, self.count, self.lines)
        encoding = "utf-16-le" if self.config.engine == "sqlserver" else "utf-16-be"

        def order(row):
            return row[0].encode(encoding) if type(row[0]) is str else row[0]

        native = tuple(sorted(native, key=order))
        native = tuple(r for r in native if not parameters or order(r) > parameters[0])[:9]
        if self.config.engine == "sqlserver":
            native = tuple(
                tuple(
                    datetime.combine(v, datetime.min.time()) if type(v) is date else v for v in row
                )
                for row in native
            )
        if self.fault == "header_duplicate":
            return native[:1] * 2
        if self.fault == "bad_sentinel":
            return (*native[:8], (*native[8][:2], "WRONG", *native[8][3:]))
        if self.fault == "float":
            return ((*native[0][:6], 0.1, *native[0][7:]),)
        if self.fault == "nonmidnight":
            return ((*native[0][:4], datetime(2026, 12, 6, 1), *native[0][5:]),)
        return native

    def cancel(self):
        self.event("cancel")
        if self.fault == "cancel_hang":
            clock.sleep(30)

    def close(self):
        self.event("close")
        if self.fault == "cleanup_hang":
            clock.sleep(30)
        if self.fault == "cleanup":
            raise RuntimeError("secret-password/vendor-host")


def trace(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def read(config, path, *, cursor="", fault="", count=32, lines=2, check=lambda: None):
    return read_database_page_v2(
        config,
        cursor,
        lambda _: SapB1CredentialsV1(config.company_db, "reader", "secret"),
        check_authority=check,
        driver_factory=RealFixtureFactory(str(path), fault, count, lines),
    )


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_four_resources_32_native_headers_four_pages_and_exact_values(engine, resource, tmp_path):
    config, path, cursor, actual = config_v2(resource, engine), tmp_path / "trace", "", []
    document = resource in ("Orders", "Invoices")
    for page_number in range(4):
        page = read(config, path, cursor=cursor)
        assert (
            page.physical_contacts,
            page.read_contacts,
            page.login_contacts,
            page.logout_contacts,
        ) == ((6, 4, 1, 1) if document else (5, 3, 1, 1))
        assert len(page.records) == 8 and page.cycle_complete == (page_number == 3)
        assert (
            len(page.raw_response) <= 65536
            and decode_native_extraction_v2(
                config, page.raw_response, expected_cursor_before=cursor
            ).records
            == page.records
        )
        actual.extend(page.records)
        cursor = page.cursor_after
    assert cursor == FINAL_CURSOR
    encoding = "utf-16-le" if engine == "sqlserver" else "utf-16-be"
    expected = sorted(
        records(resource),
        key=lambda row: row[0].encode(encoding) if type(row[0]) is str else row[0],
    )
    names = [
        row[0]
        for row in (
            ITEM if resource == "Items" else BP if resource == "BusinessPartners" else DOCUMENT
        )
    ]
    for got, original in zip(actual, expected, strict=True):
        assert tuple(got[name] for name in names) == tuple(
            v.isoformat() if type(v) is date else v for v in original
        )
        if document:
            assert got["DocumentLines"] == [
                dict(
                    zip(
                        [r[0] for r in LINES],
                        (
                            got["DocEntry"],
                            line,
                            "A",
                            "लाइन",
                            Decimal("1.000001"),
                            Decimal("0.100001"),
                            "USD",
                        ),
                        strict=True,
                    )
                )
                for line in range(2)
            ]
    events = trace(path)
    assert events.count("connect") == 4 and events.count("close") == 4
    assert sum(type(e) is list and e[0] == "headers" for e in events) == 4
    assert sum(type(e) is list and e[0] == "children" for e in events) == (4 if document else 0)
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        read(config, path, cursor=cursor)
    assert trace(path) == events


@pytest.mark.parametrize("resource", ["Items", "Orders"])
def test_empty_page_skips_children_without_invented_contacts(tmp_path, resource):
    path = tmp_path / "trace"
    page = read(config_v2(resource), path, count=0)
    assert page.records == () and page.cycle_complete and page.physical_contacts == 5
    assert page.read_contacts == 3
    assert len(trace(path)) == 5 and not any(
        type(e) is list and e[0] == "children" for e in trace(path)
    )


@pytest.mark.parametrize(
    "fault,kind",
    [
        ("identity", "database_identity_mismatch"),
        ("schema", "database_schema_mismatch"),
        ("bad_sentinel", "invalid_real_projection"),
        ("header_duplicate", "database_key_order_mismatch"),
        ("child_missing", "invalid_real_projection"),
        ("child_duplicate", "invalid_real_children"),
        ("child_foreign", "invalid_real_children"),
        ("child_order", "invalid_real_children"),
        ("child_error", "database_children_failed"),
        ("float", "invalid_real_projection"),
        ("nonmidnight", "database_invalid_result"),
    ],
)
def test_faults_stop_without_progress_and_explicit_correction_completes(tmp_path, fault, kind):
    config, path = config_v2("Orders"), tmp_path / "trace"
    with pytest.raises(SapB1Failure) as caught:
        read(config, path, fault=fault)
    assert caught.value.kind == kind and "secret-password" not in str(caught.value)
    events = trace(path)
    assert events.count("connect") == 1 and events.count("close") == 1
    if fault == "bad_sentinel":
        assert not any(type(e) is list and e[0] == "children" for e in events)
    assert read(config, tmp_path / "corrected").records


@pytest.mark.parametrize(
    "count,lines,fault,kind",
    [
        (1, 17, "", "invalid_real_projection"),
        (8, 17, "", "invalid_real_children"),
        (8, 16, "response_bytes", "invalid_extraction"),
    ],
)
def test_child_and_response_bounds_reject_then_correct(tmp_path, count, lines, fault, kind):
    config = config_v2("Orders")
    with pytest.raises(SapB1Failure) as caught:
        read(config, tmp_path / "bad", count=count, lines=lines, fault=fault)
    assert caught.value.kind == kind
    page = read(config, tmp_path / "corrected", count=8, lines=16)
    assert len(page.records) == 8 and sum(len(r["DocumentLines"]) for r in page.records) == 128


def test_hana_slow_connect_succeeds_with_query_timeout_still_bounded(tmp_path):
    config = config_v2("Orders", "hana")
    path = tmp_path / "slow_connect"
    assert read(config, path, fault="slow_connect").physical_contacts == 6
    assert trace(path).count("connect") == trace(path).count("close") == 1

    path = tmp_path / "slow_query"
    start = clock.monotonic()
    with pytest.raises(SapB1Failure, match="database_timeout"):
        read(config, path, fault="header_hang")
    assert clock.monotonic() - start < 7 and not multiprocessing.active_children()
    assert trace(path).count("connect") == 1
    assert read(config, tmp_path / "corrected").records


def test_slow_schema_gets_the_longer_hana_budget_only(tmp_path):
    hana = config_v2("Orders", "hana")
    path = tmp_path / "hana"
    assert read(hana, path, fault="slow_schema").physical_contacts == 6
    assert trace(path).count("schema") == trace(path).count("close") == 1

    sqlserver = config_v2("Orders", "sqlserver")
    path = tmp_path / "sqlserver"
    with pytest.raises(SapB1Failure, match="database_timeout"):
        read(sqlserver, path, fault="slow_schema")
    assert trace(path).count("schema") == 1
    assert not any(type(event) is list and event[0] == "headers" for event in trace(path))
    assert not multiprocessing.active_children()
    assert read(sqlserver, tmp_path / "corrected").records


@pytest.mark.parametrize("fault", ["child_hang", "cancel_hang", "cleanup", "cleanup_hang"])
def test_deadline_cancel_cleanup_and_recoverable_bytes(tmp_path, fault):
    config, path, start = config_v2("Orders"), tmp_path / "trace", clock.monotonic()
    if fault.startswith("cleanup"):
        page = read(config, path, fault=fault)
        assert (
            page.session_cleanup_required and page.physical_contacts == 6 and len(page.records) == 8
        )
    else:
        with pytest.raises(SapB1Failure, match="database_timeout"):
            read(config, path, fault=fault)
        assert trace(path).count("cancel") == 1
    assert clock.monotonic() - start < 16 and not multiprocessing.active_children()
    assert read(config, tmp_path / "corrected").records


def test_authority_withdrawal_before_children_prevents_child_select_and_restores(tmp_path):
    config, path, calls = config_v2("Orders"), tmp_path / "trace", []

    def check():
        calls.append(1)
        if len(calls) >= 6:
            raise PermissionError("revoked")

    with pytest.raises(PermissionError, match="revoked"):
        read(config, path, check=check)
    assert not any(type(e) is list and e[0] == "children" for e in trace(path))
    assert trace(path).count("close") == 1 and read(config, tmp_path / "restored").records
