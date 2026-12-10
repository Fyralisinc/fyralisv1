"""Provider-free expanded native extraction, independent fixed queries and phase counts."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from fyralis.connectors.sap_b1.database_v3 import read_database_page_v3
from fyralis.connectors.sap_b1.extraction_v3 import (
    decode_native_cursor_v3,
    decode_native_extraction_v3,
    encode_native_cursor_v3,
    encode_native_extraction_v3,
)
from fyralis.connectors.sap_b1.mapping_v3 import (
    fixed_query_v3,
    native_key_values_v3,
    resource_manifest_v3,
    validate_native_record_v3,
)
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import (
    expanded_config,
    minimal_native_record_v3,
    selected_metadata_v3,
)
from tests.connectors.test_sap_b1_real_contracts import profile


class ExpandedFixtureSession:
    def __init__(self, config, credentials):
        self.config = config
        self.record = minimal_native_record_v3(config.resource, with_children=True)
        self.spec = resource_manifest_v3(config.resource)

    def identity(self):
        return self.config.database, self.config.schema_name

    def schema(self):
        return selected_metadata_v3(self.config.resource, self.config.engine)

    def select(self, sql, parameters):
        q = fixed_query_v3(self.config.resource, self.config.engine, self.config.schema_name)
        if (sql, parameters) == q:
            spec = self.spec
            record = self.record
        else:
            for c in self.spec["children"]:
                if (sql, parameters) == fixed_query_v3(
                    self.config.resource,
                    self.config.engine,
                    self.config.schema_name,
                    child_property=c["property"],
                    child_keys=(native_key_values_v3(self.config.resource, self.record),),
                ):
                    spec = c
                    record = self.record[c["property"]][0]
                    break
            else:
                raise AssertionError("Unapproved query")
        return (
            tuple(
                date.fromisoformat(record[f["name"]])
                if f["kind"] == "date" and record[f["name"]] is not None
                else record[f["name"]]
                for f in spec["fields"]
            ),
        )

    def cancel(self):
        pass

    def close(self):
        pass


def credentials(_):
    return SapB1CredentialsV1(company_db="FIXTURE_ALPHA", user_name="fixture", password="fixture")


@pytest.mark.parametrize("resource", RESOURCE_CATALOG)
@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_expanded_database_real_supervisor_all_families(resource, engine):
    config = expanded_config(resource=resource, engine=engine)
    checks = []
    page = read_database_page_v3(
        config,
        "",
        credentials,
        check_authority=lambda: checks.append(True),
        driver_factory=ExpandedFixtureSession,
    )
    assert page.records == (minimal_native_record_v3(resource, with_children=True),)
    assert page.cycle_complete and page.cursor_after == FINAL_CURSOR
    assert page.physical_contacts == 5 + len(resource_manifest_v3(resource)["children"])
    assert page.login_contacts == page.logout_contacts == 1
    assert len(checks) == page.physical_contacts + 1
    assert decode_native_extraction_v3(config, page.raw_response).records == page.records


@pytest.mark.parametrize("resource", RESOURCE_CATALOG)
def test_expanded_cursor_projection_and_historical_admission(resource):
    config = expanded_config(resource=resource)
    record = minimal_native_record_v3(resource, with_children=True)
    key = native_key_values_v3(resource, record)
    cursor = encode_native_cursor_v3(config, key)
    assert decode_native_cursor_v3(config, cursor) == key
    page = encode_native_extraction_v3(config, (record,), "", FINAL_CURSOR, True)
    assert page.records == (record,)
    with pytest.raises(SapB1Failure):
        decode_native_extraction_v3(
            expanded_config(resource=resource, engine="hana"), page.raw_response
        )
    if resource not in ("Items", "BusinessPartners", "Orders", "Invoices"):
        with pytest.raises(ValidationError):
            REAL_CONFIG_ADAPTER.validate_python(profile(resource=resource))


def test_composite_queries_binary_identity_and_no_interpolation():
    query, params = fixed_query_v3("SpecialPrices", "sqlserver", "dbo", cursor=("A'--", "item"))
    assert "A'--" not in query and len(params) == 3
    assert params == (
        "A'--".encode("utf-16-le"),
        "A'--".encode("utf-16-le"),
        "item".encode("utf-16-le"),
    )
    with pytest.raises(SapB1Failure):
        fixed_query_v3("Items", "sqlserver", "dbo; DROP TABLE OITM")


def test_rich_values_children_and_decimal_remain_exact():
    r = minimal_native_record_v3("Invoices", with_children=True)
    r.update(
        DocTotal=Decimal("9007199254740.123456"),
        DocTotalFC=Decimal("123.450000"),
        PaidToDate=Decimal("44.200000"),
    )
    r["DocumentLines"][0].update(
        Quantity=Decimal("2.250000"),
        Price=Decimal("12.123456"),
        BaseEntry=17,
        BaseLine=0,
        BaseType=17,
    )
    c = expanded_config(resource="Invoices")
    page = encode_native_extraction_v3(c, (r,), "", FINAL_CURSOR, True)
    assert page.records[0]["DocTotal"] == Decimal("9007199254740.123456")
    bad = {**r, "U_Private": "excluded"}
    with pytest.raises(SapB1Failure):
        validate_native_record_v3("Invoices", bad)
    r["DocumentLines"][0]["DocEntry"] = 999
    with pytest.raises(SapB1Failure):
        validate_native_record_v3("Invoices", r)


class SalesSentinelSession(ExpandedFixtureSession):
    def __init__(self, config, credential):
        super().__init__(config, credential)
        self.record = minimal_native_record_v3("SalesPersons", -1)


def test_native_salesperson_minus_one_sentinel_driver_and_cursor():
    config = expanded_config(resource="SalesPersons")
    page = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=SalesSentinelSession
    )
    assert page.records[0]["SlpCode"] == -1
    cursor = encode_native_cursor_v3(config, (-1,))
    assert decode_native_cursor_v3(config, cursor) == (-1,)
    with pytest.raises(SapB1Failure):
        encode_native_cursor_v3(config, (-2,))
