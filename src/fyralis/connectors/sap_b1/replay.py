"""Credential-free replay of a bounded retained SAP raw bundle; output is hashes only."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path

from fyralis.connectors.runtime.types import RawDeliveryV1, deserialize_raw_capture_message
from fyralis.connectors.sap_b1.alternate_types import (
    METHOD_CONFIG_ADAPTER,
    SapB1ServiceLayerMethodV1,
)
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.real_types_v3 import EXPANDED_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.types import SapB1ConfigV1


def replay_bundle(path: Path) -> list[str]:
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("SAP replay bundle exceeds8MiB")
    bundle = json.loads(path.read_bytes())
    if set(bundle) != {"bindings", "deliveries"} or len(bundle["deliveries"]) > 64:
        raise ValueError("SAP replay bundle scope differs")
    bindings = {}
    for row in bundle["bindings"]:
        configs = []
        for value in row["configs"]:
            config = (
                EXPANDED_CONFIG_ADAPTER.validate_python(value)
                if value.get("schema_version")
                in {"sap-b1-database-config-v3", "sap-b1-di-api-config-v3"}
                else REAL_CONFIG_ADAPTER.validate_python(value)
                if value.get("schema_version")
                in {"sap-b1-database-config-v2", "sap-b1-di-api-config-v2"}
                else METHOD_CONFIG_ADAPTER.validate_python(value)
                if "method" in value
                else SapB1ConfigV1.model_validate(value)
            )
            configs.append(
                config.config if isinstance(config, SapB1ServiceLayerMethodV1) else config
            )
        bindings[(row["tenant_id"], row["source_instance_id"])] = tuple(configs)
    normalizer = SapB1RawNormalizerV1(bindings)
    result: list[str] = []
    for row in bundle["deliveries"]:
        wire = base64.b64decode(row["message"], validate=True)
        raw = base64.b64decode(row["raw"], validate=True)
        delivery = RawDeliveryV1(
            stream_name="fyralis.v1.raw.sap_b1",
            partition=row["partition"],
            offset=row["offset"],
            message=wire,
        )
        message = deserialize_raw_capture_message(wire)
        result.extend(
            hashlib.sha256(output.payload).hexdigest()
            for output in normalizer(message, raw, delivery)
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay_bundle(args.bundle)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
