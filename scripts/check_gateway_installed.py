"""Execute selected native gateway journeys with every Fyralis module outside checkout.

Run test-gateway-packaging first to create the matching artifact pointer. Existing
owned PostgreSQL fixture DSNs must be supplied by the caller; no service is started.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARTIFACTS = Path("/tmp/fyralis-gateway-installed-artifacts-20261207.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS)
    args = parser.parse_args()
    artifacts = json.loads(args.artifacts.read_text())
    installed = Path(artifacts["installed"]).resolve()
    if not installed.is_dir() or installed.is_relative_to(ROOT):
        raise ValueError("Installed native proof requires its actual wheel target outside checkout")
    owner = installed.parent / ".gateway-proof-owner"
    if not owner.is_file() or owner.read_text() != "gateway-core-v1-20261207\n":
        raise ValueError("Installed native proof artifact ownership differs")
    wheels = Path(artifacts["wheels"]).resolve()
    expected = artifacts["sha256"]
    actual = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in wheels.glob("*.whl")
    }
    if len(actual) != 4 or actual != expected:
        raise ValueError("The four installed proof wheel artifacts differ from their receipt")
    modules = {
        "web": "fyralis_gateway_web",
        "whatsapp": "fyralis_whatsapp",
        "sap_b1": "fyralis_sap_b1",
    }
    for plugin, module in modules.items():
        source = ROOT / "plugins" / plugin / "python/src" / module
        expected_module = {
            str(path.relative_to(source)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in source.rglob("*.py")
        }
        actual_module = {
            str(path.relative_to(installed / module)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (installed / module).rglob("*.py")
        }
        if actual_module != expected_module:
            raise ValueError("The installed plugin is not the current source candidate: " + module)
    # Native test fixtures import the separate evaluation harness, which is not a
    # runtime distribution. Freeze it outside checkout too, without adding it to
    # the controlled root wheel or relaxing any runtime package origin assertion.
    harness = installed.parent / "harness"
    evaluation = ROOT / "fyralis_evaluation"
    shutil.copytree(
        evaluation,
        harness / "fyralis_evaluation",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    harness_sources = {
        str(path.relative_to(evaluation)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in evaluation.rglob("*.py")
    }
    if harness_sources != {
        str(path.relative_to(harness / "fyralis_evaluation")): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in (harness / "fyralis_evaluation").rglob("*.py")
    }:
        raise ValueError("The external evaluation harness differs from current fixture sources")
    print(
        "GATEWAY_INSTALLED_HARNESS "
        + json.dumps(
            {"kind": "test-fixture-only", "sources_sha256": harness_sources}, sort_keys=True
        ),
        flush=True,
    )
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    code = r"""
import json,sys
from pathlib import Path
installed=Path(sys.argv[1]).resolve(); root=Path(sys.argv[2]).resolve(); harness=Path(sys.argv[3]).resolve()
assert not harness.is_relative_to(root)
sys.path[:0]=[str(installed),str(harness),str(root)]
import fyralis
assert Path(fyralis.__file__).resolve().is_relative_to(installed)
from fyralis.gateway.compatibility import core_candidate_digest
assert core_candidate_digest(installed/'fyralis')==core_candidate_digest(root/'src/fyralis'),'Installed core is not the current source candidate'
import pytest
targets=[
    str(root/'tests/gateway/test_source_sap.py')+'::test_source_plugin_four_resources_native_recovery_canonical_grounding_app',
    str(root/'tests/e2e/test_gateway_core_journey.py')+'::test_sap_changed_literal_both_channels_reviewed_native_work_and_cold_recovery',
]
status=pytest.main(['-c',str(root/'pyproject.toml'),'-o','pythonpath=','-x','--tb=short','-s',*targets])
origins={}; harness_origins={}
for name,module in tuple(sys.modules.items()):
    if name.startswith('fyralis') and getattr(module,'__file__',None):
        origin=Path(module.__file__).resolve()
        if name=='fyralis_evaluation' or name.startswith('fyralis_evaluation.'):
            assert origin.is_relative_to(harness),(name,str(origin))
            harness_origins[name]=str(origin.relative_to(harness))
            continue
        assert origin.is_relative_to(installed),(name,str(origin))
        origins[name]=str(origin.relative_to(installed))
assert all(name in origins for name in ('fyralis.gateway.core','fyralis.product.gateway_application','fyralis.ingestion.gateway_application','fyralis_gateway_web','fyralis_whatsapp.adapter','fyralis_sap_b1.adapter'))
assert not any(name in sys.modules for name in ('pyodbc','hdbcli','clr'))
print('GATEWAY_INSTALLED_ORIGINS '+json.dumps({'module_count':len(origins),'origins':origins,'evaluation_harness_origins':harness_origins},sort_keys=True),flush=True)
raise SystemExit(status)
"""
    return subprocess.run(
        [sys.executable, "-I", "-c", code, str(installed), str(ROOT), str(harness)],
        cwd=installed.parent,
        env=environment,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
