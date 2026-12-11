# ruff: noqa: E402
# Installed runtime paths must be selected before importing Fyralis.
import argparse
import json
import pathlib
import shutil
import sys
import tempfile

parser = argparse.ArgumentParser(
    description="Verify an extracted SAP expansion wheel outside its checkout; fixtures are offline."
)
parser.add_argument("--installed", type=pathlib.Path, required=True)
parser.add_argument("--repo", type=pathlib.Path, required=True)
parser.add_argument("--output", type=pathlib.Path, required=True)
parser.add_argument("--helper-assembly", type=pathlib.Path)
parser.add_argument("--dotnet", type=pathlib.Path)
args = parser.parse_args()
installed = args.installed.resolve()
repo = args.repo.resolve()
proof = args.output.resolve().parent
assert not installed.is_relative_to(repo)
assert bool(args.helper_assembly) == bool(args.dotnet), (
    "Supply both helper assembly and dotnet, or neither"
)
proof.mkdir(parents=True, exist_ok=True)
sys.path[:0] = [str(installed), str(repo)]
from fyralis_sap_b1.registration import source_profile

from fyralis.app.sap_b1_source_composition import parse_config
from fyralis.connectors.sap_b1.di_api_v3 import read_di_api_page_v3
from fyralis.connectors.sap_b1.mapping_v3 import manifest_bytes_v3, resource_manifest_v3
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1
from tests.connectors.sap_b1_expanded_fixtures import expanded_profile
from tests.connectors.test_sap_b1_expanded_di import setup_v3

assert (
    manifest_bytes_v3()
    == (repo / "src/fyralis/connectors/sap_b1/expanded_schema_v3.json").read_bytes()
)
profiles = 0
for resource in RESOURCE_CATALOG:
    for method in ("database", "di_api"):
        for engine in ("sqlserver", "hana"):
            config = parse_config(expanded_profile(method, resource, engine))
            assert source_profile(config)[0] == method
            resource_manifest_v3(resource)
            profiles += 1
print("INSTALLED_PROFILES", profiles, flush=True)
if args.helper_assembly:
    dotnet = args.dotnet.resolve()
    assembly = args.helper_assembly.resolve()
    cases = 0
    for resource in RESOURCE_CATALOG:
        for engine in ("sqlserver", "hana"):
            folder = pathlib.Path(tempfile.mkdtemp(prefix="sap-installed-case-", dir=proof))
            try:
                config, command, expected, _ = setup_v3(
                    folder, (dotnet, assembly), resource, engine
                )
                checks = []
                page = read_di_api_page_v3(
                    config,
                    "",
                    lambda _, config=config: SapB1CredentialsV1(
                        company_db=config.company_db, user_name="fixture", password="fixture"
                    ),
                    check_authority=lambda checks=checks: checks.append(1),
                    helper_command=command,
                )
                assert page.records == (expected,), (resource, engine)
                assert len(checks) >= page.physical_contacts
                cases += 1
            finally:
                shutil.rmtree(folder)
    print("INSTALLED_COMPILED_READER_CASES", cases, flush=True)
else:
    cases = 0
origins = {}
for name, module in tuple(sys.modules.items()):
    if (
        name == "fyralis"
        or name.startswith("fyralis.")
        or name == "fyralis_sap_b1"
        or name.startswith("fyralis_sap_b1.")
    ) and getattr(module, "__file__", None):
        origin = pathlib.Path(module.__file__).resolve()
        assert origin.is_relative_to(installed), (name, str(origin))
        origins[name] = str(origin.relative_to(installed))
assert not any(name in sys.modules for name in ("pyodbc", "hdbcli", "clr"))
receipt = {"compiled_check": "executed" if args.helper_assembly else "not requested"}
receipt.update(installed_profiles=profiles, compiled_reader_cases=cases, module_origins=origins)
args.output.write_text(json.dumps(receipt, indent=2) + "\n")
print("INSTALLED_MODULE_ORIGINS", len(origins), flush=True)
