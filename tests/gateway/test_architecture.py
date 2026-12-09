"""Mutate actual gateway import policy; bridge declarations grant no general access."""

from pathlib import Path

import pytest

from scripts.check_architecture import SOURCE, check_file


def source_file(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.mark.parametrize(
    "module", ["fyralis.product", "fyralis.app", "fyralis.connectors.sap_b1", "fyralis.providers"]
)
def test_generic_core_refuses_native_owner_import_and_accepts_foundation(tmp_path, module):
    path = source_file(tmp_path, "gateway/core.py", f"import {module}\n")
    assert any("cannot import" in row.message for row in check_file(path, tmp_path))
    path.write_text("from fyralis.foundation import PrincipalContext\n")
    assert not check_file(path, tmp_path)


@pytest.mark.parametrize("module", ["fyralis_gateway_web", "fyralis_whatsapp", "fyralis_sap_b1"])
def test_plugin_import_cannot_escape_named_native_composer(tmp_path, module):
    path = source_file(tmp_path, "app/unapproved.py", f"import {module}\n")
    assert any("external import" in row.message for row in check_file(path, tmp_path))
    core = source_file(tmp_path, "gateway/core.py", f"import {module}\n")
    assert any("external import" in row.message for row in check_file(core, tmp_path))


@pytest.mark.parametrize("module", ["hdbcli", "pyodbc", "win32com", "comtypes", "clr"])
def test_generic_core_cannot_import_optional_vendor_sdk(tmp_path, module):
    path = source_file(tmp_path, "gateway/core.py", f"import {module}\n")
    assert any(
        "gateway cannot import forbidden" in row.message for row in check_file(path, tmp_path)
    )


def test_native_bridge_allowance_is_exact_module_and_path(tmp_path):
    path = source_file(
        tmp_path,
        "ingestion/gateway_application.py",
        "from fyralis.app.sap_b1_source_composition import authority_digest\n",
    )
    assert not check_file(path, tmp_path)
    path.write_text("from fyralis.app.policy import PrincipalContext\n")
    assert any("cannot import" in row.message for row in check_file(path, tmp_path))
    other = source_file(
        tmp_path,
        "ingestion/unapproved.py",
        "from fyralis.app.sap_b1_source_composition import authority_digest\n",
    )
    assert any("cannot import" in row.message for row in check_file(other, tmp_path))


def test_public_gateway_contract_does_not_open_private_submodules(tmp_path):
    path = source_file(
        tmp_path,
        "product/gateway_application.py",
        "from fyralis.gateway.contracts.channel import ChannelInput\n",
    )
    assert not check_file(path, tmp_path)
    path.write_text("from fyralis.gateway.unknown import ArbitraryOwner\n")
    assert any("public package" in row.message for row in check_file(path, tmp_path))


def test_actual_new_native_gateway_seams_have_no_architecture_debt():
    paths = [
        *SOURCE.joinpath("gateway").rglob("*.py"),
        SOURCE / "product/gateway_application.py",
        SOURCE / "ingestion/gateway_application.py",
        SOURCE / "app/gateway_runtime.py",
        SOURCE / "app/source_gateway_runtime.py",
    ]
    assert not [row for path in paths for row in check_file(path)]
