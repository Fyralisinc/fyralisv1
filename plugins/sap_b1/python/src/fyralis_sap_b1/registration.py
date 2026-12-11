"""Closed profiles describe existing readers; registration grants no source access."""

from fyralis.app.sap_b1_source_composition import Config
from fyralis.connectors import (
    SapB1ConfigV1,
    SapB1DatabaseConfigV1,
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV1,
    SapB1DiApiConfigV2,
)
from fyralis.connectors.sap_b1.real_types_v3 import SapB1DatabaseConfigV3, SapB1DiApiConfigV3


def source_profile(config: Config) -> tuple[str, str]:
    if type(config) is SapB1ConfigV1:
        return "service_layer", "sap-b1-service-layer-v1"
    versions = {
        SapB1DatabaseConfigV3: ("database", "sap-b1-database-v3"),
        SapB1DiApiConfigV3: ("di_api", "sap-b1-di-api-v3"),
        SapB1DatabaseConfigV1: ("database", "sap-b1-database-v1"),
        SapB1DatabaseConfigV2: ("database", "sap-b1-database-v2"),
        SapB1DiApiConfigV1: ("di_api", "sap-b1-di-api-v1"),
        SapB1DiApiConfigV2: ("di_api", "sap-b1-di-api-v2"),
    }
    selected = versions.get(type(config))
    if selected is None:
        raise ValueError("Unsupported SAP source profile")
    method, profile = selected
    engine: str
    if isinstance(config, (SapB1DatabaseConfigV1, SapB1DatabaseConfigV2, SapB1DatabaseConfigV3)):
        engine = config.engine
    elif isinstance(config, (SapB1DiApiConfigV2, SapB1DiApiConfigV3)):
        engine = config.server.db_server_type
    elif isinstance(config, SapB1DiApiConfigV1):
        engine = config.db_server_type
    else:
        raise ValueError("Unsupported SAP source profile")
    return method, profile + ":" + engine
