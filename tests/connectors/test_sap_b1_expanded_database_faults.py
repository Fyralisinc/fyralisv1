"""Actual supervised V3 database fault/correction, authority and continuation proofs."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.database_v3 import read_database_page_v3
from fyralis.connectors.sap_b1.extraction_v3 import decode_native_cursor_v3
from fyralis.connectors.sap_b1.mapping_v3 import (
    fixed_query_v3,
    native_key_values_v3,
    resource_manifest_v3,
)
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import expanded_config, minimal_native_record_v3
from tests.connectors.test_sap_b1_expanded_database import ExpandedFixtureSession, credentials


@dataclass
class FaultFactory:
    log: str
    fault: str = ""

    def __call__(self, config, credential):
        return FaultSession(config, credential, self.log, self.fault)


class FaultSession(ExpandedFixtureSession):
    def __init__(self, config, credential, log, fault):
        super().__init__(config, credential)
        self.log, self.fault = log, fault
        self.event("connect")

    def event(self, phase):
        with Path(self.log).open("a") as stream:
            stream.write(json.dumps(phase) + "\n")

    def identity(self):
        self.event("identity")
        return (
            ("FOREIGN_COMPANY", self.config.schema_name)
            if self.fault == "company"
            else super().identity()
        )

    def schema(self):
        self.event("schema")
        rows = list(super().schema())
        if self.fault == "metadata_unknown":
            row = list(rows[0])
            row[1] = "U_Unapproved"
            rows[0] = tuple(row)
        if self.fault == "metadata_type":
            row = list(rows[0])
            row[2] = "UNAPPROVED"
            rows[0] = tuple(row)
        if self.fault == "metadata_unique":
            row = list(rows[0])
            row[7] = False
            rows[0] = tuple(row)
        return tuple(rows)

    def select(self, sql, parameters):
        header = fixed_query_v3(self.config.resource, self.config.engine, self.config.schema_name)
        prop = "query"
        if (sql, parameters) != header:
            prop = next(
                c["property"]
                for c in self.spec["children"]
                if (sql, parameters)
                == fixed_query_v3(
                    self.config.resource,
                    self.config.engine,
                    self.config.schema_name,
                    child_property=c["property"],
                    child_keys=(native_key_values_v3(self.config.resource, self.record),),
                )
            )
        self.event(prop)
        if self.fault == "timeout" and prop == "query":
            time.sleep(2.3)
        rows = super().select(sql, parameters)
        if prop == self.spec["children"][0]["property"]:
            if self.fault == "overbound":
                return rows * 17
            if self.fault == "duplicate":
                return rows * 2
            if self.fault == "cross_parent":
                values = list(rows[0])
                child = self.spec["children"][0]
                position = next(
                    i
                    for i, f in enumerate(child["fields"])
                    if f["name"] == child["parent_fields"][0]
                )
                values[position] = 999 if type(values[position]) is int else "FOREIGN"
                return (tuple(values),)
        return rows

    def cancel(self):
        self.event("cancel")

    def close(self):
        self.event("cleanup")
        if self.fault == "cleanup":
            raise OSError("vendor detail must not escape")


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.mark.parametrize(
    "fault,kind,last",
    [
        ("company", "database_identity_mismatch", "identity"),
        ("metadata_unknown", "database_schema_mismatch", "schema"),
        ("metadata_type", "database_schema_mismatch", "schema"),
        ("metadata_unique", "database_schema_mismatch", "schema"),
        ("overbound", "invalid_expanded_children", "last_child"),
        ("duplicate", "invalid_expanded_children", "last_child"),
        ("cross_parent", "invalid_expanded_children", "last_child"),
    ],
)
def test_supervised_fault_then_explicit_corrected_retry(tmp_path, fault, kind, last):
    log = tmp_path / "contacts.jsonl"
    config = expanded_config()
    with pytest.raises(SapB1Failure, match=kind) as failure:
        read_database_page_v3(
            config,
            "",
            credentials,
            check_authority=lambda: None,
            driver_factory=FaultFactory(str(log), fault),
        )
    assert "vendor detail" not in str(failure.value)
    failed = events(log)
    if last == "last_child":
        last = resource_manifest_v3("Items")["children"][-1]["property"]
    assert failed[-1] == "cleanup" and failed[-2] == last
    before = len(failed)
    corrected = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=FaultFactory(str(log))
    )
    assert corrected.records == (minimal_native_record_v3("Items", with_children=True),)
    assert events(log)[before:] == [
        "connect",
        "identity",
        "schema",
        "query",
        "ItemWarehouseInfoCollection",
        "ItemPrices",
        "ItemPreferredVendors",
        "cleanup",
    ]
    assert corrected.physical_contacts == 8 and corrected.cycle_complete


@pytest.mark.parametrize("child_index", range(5))
def test_fresh_authority_before_each_child_prevents_ungranted_query_and_can_correct(
    tmp_path, child_index
):
    log = tmp_path / "contacts.jsonl"
    config = expanded_config(resource="Invoices")
    children = resource_manifest_v3("Invoices")["children"]
    checks = 0

    def check():
        nonlocal checks
        checks += 1
        if checks >= 6 + child_index:
            raise PermissionError("withdrawn")

    with pytest.raises(PermissionError):
        read_database_page_v3(
            config, "", credentials, check_authority=check, driver_factory=FaultFactory(str(log))
        )
    failed = events(log)
    assert failed == [
        "connect",
        "identity",
        "schema",
        "query",
        *(c["property"] for c in children[:child_index]),
        "cleanup",
    ]
    assert children[child_index]["property"] not in failed
    corrected = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=FaultFactory(str(log))
    )
    assert corrected.records and corrected.physical_contacts == 10


@pytest.mark.parametrize("fault", ["timeout", "cleanup"])
def test_timeout_cancellation_or_acknowledged_cleanup_failure_then_correction(tmp_path, fault):
    log = tmp_path / "contacts.jsonl"
    config = expanded_config()
    if fault == "timeout":
        with pytest.raises(SapB1Failure, match="database_timeout"):
            read_database_page_v3(
                config,
                "",
                credentials,
                check_authority=lambda: None,
                driver_factory=FaultFactory(str(log), fault),
            )
        assert events(log)[-2:] == ["cancel", "cleanup"]
        assert "ItemWarehouseInfoCollection" not in events(log)
    else:
        page = read_database_page_v3(
            config,
            "",
            credentials,
            check_authority=lambda: None,
            driver_factory=FaultFactory(str(log), fault),
        )
        assert page.session_cleanup_required and page.records
        assert page.physical_contacts == 8
    corrected = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=FaultFactory(str(log))
    )
    assert not corrected.session_cleanup_required and corrected.cycle_complete


@dataclass
class CompositePageFactory:
    offset: int = 0
    unordered: bool = False

    def __call__(self, config, credential):
        return CompositePageSession(config, credential, self.offset, self.unordered)


class CompositePageSession(ExpandedFixtureSession):
    def __init__(self, config, credential, offset, unordered):
        super().__init__(config, credential)
        self.offset = offset
        self.unordered = unordered
        self.records = [
            minimal_native_record_v3(
                "SpecialPrices", (f"C{i // 3}", f"I{i % 3}"), with_children=True
            )
            for i in range(12)
        ]

    def select(self, sql, parameters):
        before = (
            native_key_values_v3("SpecialPrices", self.records[self.offset - 1])
            if self.offset
            else None
        )
        if (sql, parameters) == fixed_query_v3(
            "SpecialPrices", self.config.engine, self.config.schema_name, cursor=before
        ):
            spec = self.spec
            records = self.records[self.offset : self.offset + 9]
            if self.unordered:
                records = list(reversed(records))
        else:
            current = self.records[self.offset : self.offset + 8]
            child = next(
                c
                for c in self.spec["children"]
                if (sql, parameters)
                == fixed_query_v3(
                    "SpecialPrices",
                    self.config.engine,
                    self.config.schema_name,
                    child_property=c["property"],
                    child_keys=tuple(native_key_values_v3("SpecialPrices", r) for r in current),
                )
            )
            spec = child
            records = [r[child["property"]][0] for r in current]
        return tuple(
            tuple(
                date.fromisoformat(r[f["name"]])
                if f["kind"] == "date" and r[f["name"]] is not None
                else r[f["name"]]
                for f in spec["fields"]
            )
            for r in records
        )


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_actual_composite_two_page_continuation_has_no_skips_or_duplicates(engine):
    config = expanded_config(resource="SpecialPrices", engine=engine)
    first = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=CompositePageFactory()
    )
    assert len(first.records) == 8 and not first.cycle_complete
    assert decode_native_cursor_v3(config, first.cursor_after) == ("C2", "I1")
    second = read_database_page_v3(
        config,
        first.cursor_after,
        credentials,
        check_authority=lambda: None,
        driver_factory=CompositePageFactory(8),
    )
    assert len(second.records) == 4 and second.cursor_after == FINAL_CURSOR
    assert [
        native_key_values_v3("SpecialPrices", r) for r in (*first.records, *second.records)
    ] == [(f"C{i // 3}", f"I{i % 3}") for i in range(12)]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"child_property": "DROP TABLE OITM", "child_keys": ("key",)},
        {"child_property": "ItemPrices", "child_keys": ()},
        {"child_property": "ItemPrices", "child_keys": ("key",), "cursor": "extra"},
        {"cursor": ("wrong", "arity")},
        {"cursor": True},
    ],
)
def test_fixed_query_rejects_arbitrary_paths_or_invalid_key_shapes(kwargs):
    with pytest.raises(SapB1Failure):
        fixed_query_v3("Items", "sqlserver", "dbo", **kwargs)


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
@pytest.mark.parametrize("sdk_text", [False, True])
def test_hostile_valid_native_key_is_encoded_or_parameterized_never_interpolated(engine, sdk_text):
    hostile = "x');DROP--"
    query, parameters = fixed_query_v3(
        "SpecialPrices", engine, "dbo", cursor=(hostile, hostile), sdk_text=sdk_text
    )
    assert hostile not in query
    assert parameters == () if sdk_text else len(parameters) == 3


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_unordered_composite_header_page_refuses_and_corrected_order_completes(engine):
    config = expanded_config(resource="SpecialPrices", engine=engine)
    with pytest.raises(SapB1Failure, match="database_key_order_mismatch"):
        read_database_page_v3(
            config,
            "",
            credentials,
            check_authority=lambda: None,
            driver_factory=CompositePageFactory(unordered=True),
        )
    corrected = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=CompositePageFactory()
    )
    assert len(corrected.records) == 8 and not corrected.cycle_complete
