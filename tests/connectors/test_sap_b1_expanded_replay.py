"""Cold-process expanded bundle replay retains exact typed records without clients."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    capture_raw_page_v3,
)
from fyralis.connectors.sap_b1.extraction_v3 import encode_native_extraction_v3
from fyralis.connectors.sap_b1.replay import replay_bundle
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import FINAL_CURSOR
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion.sap_b1 import sap_b1_registered_format_v3
from tests.connectors.sap_b1_expanded_fixtures import expanded_config, minimal_native_record_v3


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_all_expanded_families_cold_replay_without_credentials_or_clients(method, tmp_path):
    configs = tuple(expanded_config(method, r) for r in RESOURCE_CATALOG)
    deliveries = []
    for index, c in enumerate(configs):
        record = minimal_native_record_v3(c.resource, with_children=True)
        page = encode_native_extraction_v3(c, (record,), "", FINAL_CURSOR, True)
        command = RawCaptureCommandV3(
            tenant_id=TenantId("expanded-replay-tenant"),
            source_instance_id=SourceInstanceId("expanded-replay-source"),
            connector_installation_id="expanded-replay-install",
            installation_generation=3,
            capture_id=f"{index:032x}",
            captured_at=datetime(2026, 12, 10, tzinfo=UTC),
            ingress_kind=sap_b1_registered_format_v3(c).ingress_kind,
            resource_kind=c.resource.lower(),
            resource_id=c.resource,
            stream_name="fyralis.v1.raw.sap_b1",
        )
        broker = InMemoryRawBroker()
        receipt = capture_raw_page_v3(
            command,
            SimpleNamespace(
                installation_generation=3,
                raw_response=page.raw_response,
                raw_digest=hashlib.sha256(page.raw_response).hexdigest(),
            ),
            objects=InMemoryRawObjectStore(),
            broker=broker,
            partition_key="c" * 64,
        )
        deliveries.append(
            dict(
                message=base64.b64encode(broker.messages[-1]).decode(),
                raw=base64.b64encode(page.raw_response).decode(),
                partition=receipt.broker_receipt.partition,
                offset=receipt.broker_receipt.offset,
            )
        )
    path = tmp_path / "expanded-replay.json"
    path.write_text(
        json.dumps(
            dict(
                bindings=[
                    dict(
                        tenant_id="expanded-replay-tenant",
                        source_instance_id="expanded-replay-source",
                        configs=[c.model_dump(mode="json") for c in configs],
                    )
                ],
                deliveries=deliveries,
            )
        )
    )
    expected = replay_bundle(path)
    cold = subprocess.run(
        [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    assert json.loads(cold.stdout) == expected
    assert len(expected) == 34 and len(set(expected)) == 34
