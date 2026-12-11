"""Closed local source composition; no optional driver or COM import on module load."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fyralis.connectors import (
    METHOD_CONFIG_ADAPTER,
    REAL_CONFIG_ADAPTER,
    SapB1AlternateConfig,
    SapB1ConfigV1,
    SapB1CredentialsV1,
    SapB1DatabaseConfigV1,
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV1,
    SapB1DiApiConfigV2,
    SapB1Failure,
    SapB1PageV1,
    SapB1RealConfigV2,
    SapB1ServiceLayerMethodV1,
    sap_b1_alternate_authority_digest,
    sap_b1_authority_digest,
    sap_b1_real_authority_digest,
)
from fyralis.connectors.sap_b1.real_types_v3 import (
    EXPANDED_CONFIG_ADAPTER,
    SapB1DatabaseConfigV3,
    SapB1DiApiConfigV3,
    SapB1ExpandedConfigV3,
    sap_b1_expanded_authority_digest,
)

Config = SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3


def parse_config(value: object) -> Config:
    """Select by explicit version, never try another decoder after validation fails."""
    if not isinstance(value, dict):
        raise ValueError("SAP method configuration invalid")
    version = value.get("schema_version")
    if (version is not None and type(version) is not str) or (
        "method" in value and type(value["method"]) is not str
    ):
        raise ValueError("SAP method configuration invalid")
    if version in {"sap-b1-database-config-v3", "sap-b1-di-api-config-v3"}:
        return EXPANDED_CONFIG_ADAPTER.validate_python(value)
    if version in {"sap-b1-database-config-v2", "sap-b1-di-api-config-v2"}:
        return REAL_CONFIG_ADAPTER.validate_python(value)
    if (
        value.get("method") in {"database", "di_api"}
        and version
        != {"database": "sap-b1-database-config-v1", "di_api": "sap-b1-di-api-config-v1"}[
            value["method"]
        ]
    ):
        raise ValueError("SAP method configuration version invalid")
    if "method" in value:
        parsed = METHOD_CONFIG_ADAPTER.validate_python(value)
        return parsed.config if isinstance(parsed, SapB1ServiceLayerMethodV1) else parsed
    return SapB1ConfigV1.model_validate(value)


def authority_digest(config: Config) -> str:
    if isinstance(config, SapB1ConfigV1):
        return sap_b1_authority_digest(config)
    if isinstance(config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)):
        return sap_b1_expanded_authority_digest(config)
    if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)):
        return sap_b1_real_authority_digest(config)
    return sap_b1_alternate_authority_digest(config)


def adapter_parameters(config: Config, value: object) -> dict[str, Any]:
    """Validate a bounded, closed manifest. Factory owners verify all actual pins."""
    if not isinstance(value, dict) or set(value) != {
        "schema_version",
        "method",
        "engine",
        "parameters",
    }:
        raise SapB1Failure("local_adapter_configuration_invalid")
    engine = getattr(config, "engine", None)
    if (
        isinstance(config, SapB1ConfigV1)
        or value["schema_version"] != "sap-b1-local-adapter-v1"
        or value["method"] != config.method
        or value["engine"] != engine
        or not isinstance(value["parameters"], dict)
    ):
        raise SapB1Failure("local_adapter_configuration_invalid")
    parameters = dict(value["parameters"])
    expected = (
        {"driver_path", "bridge_sha256", "ca_ref", "system_ca_sha256"}
        if engine == "sqlserver"
        else {
            "package_pins",
            "ca_ref",
            "trust_store_path",
            "trust_store_sha256",
            "key_store_path",
            "key_store_sha256",
        }
        if engine == "hana"
        else {
            "argv",
            "artifact_path",
            "artifact_sha256",
            "executable_sha256",
            "runtimeconfig_sha256",
            "deps_sha256",
        }
    )
    if set(parameters) != expected:
        raise SapB1Failure("local_adapter_configuration_invalid")
    for key, item in parameters.items():
        if key in {"argv", "package_pins"}:
            if not isinstance(item, list) or not item or len(item) > 256:
                raise SapB1Failure("local_adapter_configuration_invalid")
            if key == "argv":
                if len(item) > 10 or any(
                    type(part) is not str or not part or len(part) > 4096 or "\x00" in part
                    for part in item
                ):
                    raise SapB1Failure("local_adapter_configuration_invalid")
                parameters[key] = tuple(item)
            else:
                if any(
                    not isinstance(pair, list)
                    or len(pair) != 2
                    or any(type(part) is not str or not part or len(part) > 4096 for part in pair)
                    for pair in item
                ):
                    raise SapB1Failure("local_adapter_configuration_invalid")
                parameters[key] = tuple(tuple(pair) for pair in item)
        elif type(item) is not str or not item or len(item) > 4096 or "\x00" in item:
            raise SapB1Failure("local_adapter_configuration_invalid")
    for key, item in parameters.items():
        if key.endswith("_sha256") and re.fullmatch("[0-9a-f]{64}", item) is None:
            raise SapB1Failure("local_adapter_configuration_invalid")
        if key.endswith("_path") and not Path(item).is_absolute():
            raise SapB1Failure("local_adapter_configuration_invalid")
    if "package_pins" in parameters and any(
        (
            path not in {"__init__.py", "dbapi.py", "resultrow.py"}
            and re.fullmatch(r"__pycache__/[A-Za-z0-9_][A-Za-z0-9_.-]*\.pyc", path) is None
        )
        or re.fullmatch("[0-9a-f]{64}", digest) is None
        for path, digest in parameters["package_pins"]
    ):
        raise SapB1Failure("local_adapter_configuration_invalid")
    return parameters


def _database_factory(
    config: SapB1DatabaseConfigV1 | SapB1DatabaseConfigV2 | SapB1DatabaseConfigV3,
    parameters: dict[str, Any],
) -> Any:
    if config.engine == "sqlserver":
        from fyralis.connectors import Odbc18Factory

        return Odbc18Factory(**parameters)
    from fyralis.connectors import HdbcliFactory

    return HdbcliFactory(**parameters)


def verify_local_artifacts(config: Config, adapter: object) -> None:
    """Local pin verification only: no secret, client import, process or source I/O."""
    parameters = adapter_parameters(config, adapter)
    if isinstance(config, (SapB1DatabaseConfigV1, SapB1DatabaseConfigV2, SapB1DatabaseConfigV3)):
        _database_factory(config, parameters).verify_local_artifacts(config)
        return
    if isinstance(config, SapB1DiApiConfigV3):
        from fyralis.connectors.sap_b1.di_api_v3 import (
            DiApiHelperCommandV3,
            verify_local_helper_artifacts_v3,
        )

        verify_local_helper_artifacts_v3(config, DiApiHelperCommandV3(**parameters))
        return
    if isinstance(config, SapB1DiApiConfigV2):
        from fyralis.connectors import (
            DiApiHelperCommandV2,
            verify_local_helper_artifacts_v2,
        )

        verify_local_helper_artifacts_v2(config, DiApiHelperCommandV2(**parameters))
        return
    raise SapB1Failure("local_artifact_verification_unsupported")


def read_source_page(
    config: Config,
    cursor: str,
    resolve: Callable[[str], SapB1CredentialsV1],
    *,
    check_authority: Callable[[], None],
    adapter: object,
) -> SapB1PageV1:
    """Called only by the existing native fresh-read branch, after retained recovery."""
    parameters = adapter_parameters(config, adapter)
    if isinstance(config, (SapB1DatabaseConfigV1, SapB1DatabaseConfigV2, SapB1DatabaseConfigV3)):
        factory = _database_factory(config, parameters)
        if isinstance(config, SapB1DatabaseConfigV3):
            from fyralis.connectors.sap_b1.database_v3 import read_database_page_v3

            return read_database_page_v3(
                config, cursor, resolve, check_authority=check_authority, driver_factory=factory
            )
        if isinstance(config, SapB1DatabaseConfigV2):
            from fyralis.connectors import read_database_page_v2

            return read_database_page_v2(
                config, cursor, resolve, check_authority=check_authority, driver_factory=factory
            )
        from fyralis.connectors import read_database_page

        return read_database_page(
            config, cursor, resolve, check_authority=check_authority, driver_factory=factory
        )
    if isinstance(config, SapB1DiApiConfigV3):
        from fyralis.connectors.sap_b1.di_api_v3 import DiApiHelperCommandV3, read_di_api_page_v3

        return read_di_api_page_v3(
            config,
            cursor,
            resolve,
            check_authority=check_authority,
            helper_command=DiApiHelperCommandV3(**parameters),
        )
    if isinstance(config, SapB1DiApiConfigV2):
        from fyralis.connectors import DiApiHelperCommandV2, read_di_api_page_v2

        return read_di_api_page_v2(
            config,
            cursor,
            resolve,
            check_authority=check_authority,
            helper_command=DiApiHelperCommandV2(**parameters),
        )
    if not isinstance(config, SapB1DiApiConfigV1):
        raise SapB1Failure("local_adapter_configuration_invalid")
    from fyralis.connectors import DiApiHelperCommand, read_di_api_page

    return read_di_api_page(
        config,
        cursor,
        resolve,
        check_authority=check_authority,
        helper_command=DiApiHelperCommand(**parameters),
    )
