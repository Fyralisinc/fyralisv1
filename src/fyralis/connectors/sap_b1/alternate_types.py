"""Closed alternate-method Items contracts; declarations never grant native authority."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from fyralis.foundation import Contract

from .types import SapB1ConfigV1, sap_b1_canonical_json

SapB1Method = Literal["service_layer", "database", "di_api"]
Ref = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$")]
Identifier = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
]
Host = Annotated[
    str, Field(min_length=1, max_length=253, pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")
]
SecretRef = Annotated[str, Field(pattern=r"^secret://[A-Za-z0-9][A-Za-z0-9_./-]{0,240}$")]


class SapB1AlternateBoundsV1(Contract):
    max_records: Literal[8] = 8
    max_response_bytes: Literal[65536] = 65536
    max_pages: Literal[1] = 1
    contact_timeout_seconds: float = Field(default=2.0, ge=2.0, le=2.0)
    max_connect_calls: Literal[1] = 1
    max_identity_calls: Literal[1] = 1
    max_cleanup_calls: Literal[1] = 1
    max_retries: Literal[0] = 0

    @model_validator(mode="before")
    @classmethod
    def exact_numeric_types(cls, value: object) -> object:
        if isinstance(value, dict):
            for name, item in value.items():
                if name in cls.model_fields and type(item) is not type(
                    cls.model_fields[name].default
                ):
                    raise ValueError("budget numeric type differs")
        return value


class SapB1DatabaseBoundsV1(SapB1AlternateBoundsV1):
    max_schema_calls: Literal[1] = 1
    max_query_calls: Literal[1] = 1
    max_physical_calls: Literal[5] = 5
    deadline_seconds: float = Field(default=12.0, ge=12.0, le=12.0)


class SapB1DiApiBoundsV1(SapB1AlternateBoundsV1):
    max_enumeration_calls: Literal[1] = 1
    max_object_read_calls: Literal[8] = 8
    max_physical_calls: Literal[12] = 12
    deadline_seconds: float = Field(default=28.0, ge=28.0, le=28.0)
    termination_grace_seconds: float = Field(default=2.0, ge=2.0, le=2.0)


class SapB1DriverProfileV1(Contract):
    name: Literal["odbc18", "hdbcli"]
    version: Annotated[str, Field(pattern=r"^[0-9]+(?:\.[0-9]+){1,3}$")]
    artifact_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class SapB1TlsProfileV1(Contract):
    verify_certificate: Literal[True] = True
    verify_hostname: Literal[True] = True
    ca_ref: Ref

    @model_validator(mode="before")
    @classmethod
    def exact_booleans(cls, value: object) -> object:
        if isinstance(value, dict) and any(
            name in value and value[name] is not True
            for name in ("verify_certificate", "verify_hostname")
        ):
            raise ValueError("verified TLS required")
        return value


class SapB1SdkProfileV1(Contract):
    b1_patch: Ref
    sdk_version: Ref
    bitness: Literal[32, 64]
    windows_version: Ref

    @model_validator(mode="before")
    @classmethod
    def exact_bitness(cls, value: object) -> object:
        if isinstance(value, dict) and "bitness" in value and type(value["bitness"]) is not int:
            raise ValueError("SDK bitness type differs")
        return value


class _AlternateConfig(Contract):
    company_db: Identifier
    resource: Literal["Items"] = "Items"
    credential_ref: SecretRef
    projection_version: Literal["sap-b1-items-core-v1"] = "sap-b1-items-core-v1"
    visibility_policy_ref: Ref
    independent_control_ref: Ref
    stable_extract_id: Ref
    cutoff_ref: Ref
    consistency: Literal["owner_stable_extract", "immutable_fixture"]


class SapB1DatabaseConfigV1(_AlternateConfig):
    schema_version: Literal["sap-b1-database-config-v1"] = "sap-b1-database-config-v1"
    method: Literal["database"]
    engine: Literal["sqlserver", "hana"]
    host: Host
    port: Annotated[int, Field(ge=1, le=65535)]
    database: Identifier
    schema_name: Identifier
    driver_profile: SapB1DriverProfileV1
    tls: SapB1TlsProfileV1
    authentication: Literal["database_credentials"] = "database_credentials"
    query_set_version: Literal["sap-b1-items-select-v1"] = "sap-b1-items-select-v1"
    bounds: SapB1DatabaseBoundsV1 = Field(default_factory=SapB1DatabaseBoundsV1)

    @model_validator(mode="after")
    def exact_engine_profile(self) -> SapB1DatabaseConfigV1:
        if self.driver_profile.name != {"sqlserver": "odbc18", "hana": "hdbcli"}[self.engine]:
            raise ValueError("engine driver profile differs")
        company_namespace = self.database if self.engine == "sqlserver" else self.schema_name
        if company_namespace != self.company_db:
            raise ValueError("company database differs")
        return self


class SapB1DiApiConfigV1(_AlternateConfig):
    schema_version: Literal["sap-b1-di-api-config-v1"] = "sap-b1-di-api-config-v1"
    method: Literal["di_api"]
    server: Host
    sld_server: Host
    sld_port: Annotated[int, Field(ge=1, le=65535)]
    db_server_type: Literal["dst_MSSQL2019", "dst_HANADB"]
    windows_identity_ref: Ref
    sdk_profile: SapB1SdkProfileV1
    authentication: Literal["company_credentials"] = "company_credentials"
    enumeration_version: Literal["sap-b1-items-keys-v1"] = "sap-b1-items-keys-v1"
    bounds: SapB1DiApiBoundsV1 = Field(default_factory=SapB1DiApiBoundsV1)


class SapB1ServiceLayerMethodV1(Contract):
    method: Literal["service_layer"]
    config: SapB1ConfigV1


SapB1AlternateConfig = SapB1DatabaseConfigV1 | SapB1DiApiConfigV1
SapB1MethodConfigV1 = Annotated[
    SapB1ServiceLayerMethodV1 | SapB1DatabaseConfigV1 | SapB1DiApiConfigV1,
    Field(discriminator="method"),
]
METHOD_CONFIG_ADAPTER: TypeAdapter[SapB1MethodConfigV1] = TypeAdapter(SapB1MethodConfigV1)


def sap_b1_alternate_authority_digest(config: SapB1AlternateConfig) -> str:
    """Installation-wide exact profile; native resource grants remain separate."""
    return hashlib.sha256(
        sap_b1_canonical_json(config.model_dump(mode="json", exclude={"resource"})).encode()
    ).hexdigest()


def alternate_ingress(config: SapB1AlternateConfig) -> str:
    return {"database": "sap_b1_database_poll", "di_api": "sap_b1_di_api_poll"}[config.method]
