"""Keep provider decoding out of the shared ingestion runtime, including cold imports."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_architecture import check_file

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "module",
    ["fyralis.ingestion", "fyralis.connectors", "fyralis.app.sap_b1_ingestion_capability"],
)
def test_sap_public_contracts_import_in_a_fresh_process(module):
    program = f"""
import importlib, sys
importlib.import_module({module!r})
from fyralis import connectors, ingestion
from fyralis.connectors.sap_b1 import evidence, types
assert connectors.adapt_sap_b1_snapshot_v1 is evidence.adapt_sap_b1_snapshot_v1
assert connectors.TrustedSapB1RealAuthorityV2 is evidence.TrustedSapB1RealAuthorityV2
assert types.SapB1Resource is ingestion.SapB1Resource
assert not hasattr(ingestion, 'decode_native_extraction_v2')
assert not hasattr(sys.modules['fyralis.ingestion.sap_b1'], 'adapt_sap_b1_snapshot_v1')
assert 'fyralis.ingestion.gateway_application' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src:."},
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr


def test_sap_implementation_boundaries_have_no_architecture_exceptions():
    for path in (
        "ingestion/sap_b1.py",
        "ingestion/coordinator.py",
        "connectors/sap_b1/evidence.py",
        "connectors/sap_b1/normalization.py",
        "connectors/erp_synthetic/normalization.py",
        "app/sap_b1_ingestion_capability.py",
    ):
        assert check_file(ROOT / "src/fyralis" / path) == []
