"""Compiled actual production Recordset reader through an offline activation facade."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.di_api_v3 import DiApiHelperCommandV3, read_di_api_page_v3
from fyralis.connectors.sap_b1.mapping_v3 import resource_manifest_v3
from fyralis.connectors.sap_b1.real_types_v3 import SapB1DiApiConfigV3
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import (
    expanded_profile,
    minimal_native_record_v3,
    selected_metadata_v3,
)
from tests.connectors.test_sap_b1_di_v2_protocol import prepare

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def executable_v3(tmp_path_factory):
    configured = os.environ.get("FYRALIS_DI_TEST_DOTNET")
    if not configured:
        pytest.skip("Scoped compiled DI proof requires FYRALIS_DI_TEST_DOTNET")
    dotnet = Path(configured)
    out = tmp_path_factory.mktemp("di-v3-build")
    subprocess.run(
        [
            str(dotnet),
            "build",
            str(ROOT / "services/sap-b1-di-helper/SapB1DiHelper.csproj"),
            "--no-restore",
            "--output",
            str(out),
            "--nologo",
        ],
        check=True,
        capture_output=True,
    )
    return dotnet, out / "SapB1DiHelper.dll"


def setup_v3(tmp_path, executable, resource="Items", engine="sqlserver", key=None):
    public, old = prepare(tmp_path, engine=engine)
    value = expanded_profile("di_api", resource, engine)
    value.update(
        company_db=old["company_db"],
        server=old["server"],
        windows_identity_ref=old["windows_identity_ref"],
        sdk_profile=old["sdk_profile"],
    )
    config = SapB1DiApiConfigV3.model_validate(value)
    record = minimal_native_record_v3(resource, key, with_children=True)
    spec = resource_manifest_v3(resource)

    def pairs(table, row):
        return [
            part
            for f in table["fields"]
            for part in (
                str(row[f["name"]]) if row[f["name"]] is not None else None,
                "1" if row[f["name"]] is None else "0",
            )
        ]

    metadata = [
        [str(v) if type(v) is not bool else "TRUE" if v else "FALSE" for v in row]
        for row in selected_metadata_v3(resource, engine)
    ]
    payload = dict(
        company_db=config.company_db,
        tenant_database="TENANT_ALPHA",
        company_version=config.sdk_profile.expected_company_version,
        metadata=metadata,
        headers=[pairs(spec, record)],
        children={
            c["property"]: [pairs(c, row) for row in record[c["property"]]]
            for c in spec["children"]
        },
    )
    (tmp_path / (resource + ".json")).write_text(json.dumps(payload))
    dotnet, assembly = executable

    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    command = DiApiHelperCommandV3(
        argv=(str(dotnet), str(assembly), "--automation-v3", str(public), str(tmp_path)),
        artifact_path=str(assembly),
        artifact_sha256=sha(assembly),
        executable_sha256=sha(dotnet),
        runtimeconfig_sha256=sha(assembly.with_suffix(".runtimeconfig.json")),
        deps_sha256=sha(assembly.with_suffix(".deps.json")),
    )
    return config, command, record, payload


@pytest.mark.parametrize("resource", RESOURCE_CATALOG)
@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_compiled_recordset_all_families(tmp_path, executable_v3, resource, engine):
    config, command, record, _payload = setup_v3(tmp_path, executable_v3, resource, engine)
    checks = []
    page = read_di_api_page_v3(
        config,
        "",
        lambda _: SapB1CredentialsV1(
            company_db=config.company_db, user_name="fixture", password="fixture"
        ),
        check_authority=lambda: checks.append(1),
        helper_command=command,
    )
    assert page.records == (record,)
    assert page.physical_contacts == 5 + len(resource_manifest_v3(resource)["children"])
    assert page.login_contacts == page.logout_contacts == 1
    assert page.read_contacts == page.physical_contacts - 2
    assert len(checks) >= page.physical_contacts


def test_compiled_refusal_correction_and_fresh_authority(tmp_path, executable_v3):
    config, command, record, payload = setup_v3(tmp_path, executable_v3, "Invoices")
    path = tmp_path / "Invoices.json"
    bad = json.loads(path.read_text())
    bad["metadata"][0][7] = "FALSE"
    path.write_text(json.dumps(bad))

    def credentials(_):
        return SapB1CredentialsV1(
            company_db=config.company_db, user_name="fixture", password="fixture"
        )

    with pytest.raises(SapB1Failure) as failure:
        read_di_api_page_v3(
            config, "", credentials, check_authority=lambda: None, helper_command=command
        )
    assert failure.value.kind == "di_schema_mismatch"
    path.write_text(json.dumps(payload))
    assert read_di_api_page_v3(
        config, "", credentials, check_authority=lambda: None, helper_command=command
    ).records == (record,)

    def deny():
        raise PermissionError("withdrawn")

    with pytest.raises(PermissionError):
        read_di_api_page_v3(config, "", credentials, check_authority=deny, helper_command=command)


def test_compiled_native_salesperson_minus_one_sentinel(tmp_path, executable_v3):
    config, command, record, _payload = setup_v3(tmp_path, executable_v3, "SalesPersons", key=-1)
    page = read_di_api_page_v3(
        config,
        "",
        lambda _: SapB1CredentialsV1(
            company_db=config.company_db, user_name="fixture", password="fixture"
        ),
        check_authority=lambda: None,
        helper_command=command,
    )
    assert page.records == (record,) and record["SlpCode"] == -1
