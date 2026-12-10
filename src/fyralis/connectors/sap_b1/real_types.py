"""Explicit V2 real-schema profiles; permanent historical V1 contracts stay unchanged."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from fyralis.foundation import Contract

from .alternate_types import (
    Host,
    Identifier,
    Ref,
    SapB1DriverProfileV1,
    SapB1SdkProfileV1,
    SapB1TlsProfileV1,
    SecretRef,
)
from .mapping import (
    COLLECTIONS_PROFILE_V1,
    REAL_PROFILE_V2,
    WORKFLOWS_PROFILE_V1,
    resource_manifest_v2,
)
from .types import SapB1Failure, SapB1Resource, sap_b1_canonical_json

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Port = Annotated[int, Field(ge=1, le=65535)]
HANA_V2_CLIENT_TIMEOUT_MS = 20_000


class SapB1RealBoundsV2(Contract):
    """Finite total page work, including identity/metadata and failed cleanup."""

    max_records: Literal[8] = 8
    max_header_rows: Literal[9] = 9
    max_document_lines: Literal[16] = 16
    max_page_lines: Literal[128] = 128
    max_child_rows: Literal[129] = 129
    max_response_bytes: Literal[65536] = 65536
    max_pages: Literal[1] = 1
    contact_timeout_seconds: float = Field(default=2.0, ge=2.0, le=2.0)
    max_retries: Literal[0] = 0
    max_connect_calls: Literal[1] = 1
    max_identity_calls: Literal[1] = 1
    max_schema_calls: Literal[1] = 1
    max_cleanup_calls: Literal[1] = 1

    @model_validator(mode="before")
    @classmethod
    def exact_budget_types(cls, value: object) -> object:
        if isinstance(value, dict):
            for name, item in value.items():
                if name in cls.model_fields and type(item) is not type(
                    cls.model_fields[name].default
                ):
                    raise ValueError("budget numeric type differs")
        return value


class SapB1DatabaseBoundsV2(SapB1RealBoundsV2):
    """Canonical baseline limits bound into existing authority and custody artifacts."""

    max_header_calls: Literal[1] = 1
    max_child_calls: Literal[1] = 1
    max_physical_calls: Literal[6] = 6
    deadline_seconds: float = Field(default=16.0, ge=16.0, le=16.0)


class SapB1DiApiBoundsV2(SapB1RealBoundsV2):
    """14 source calls; local startup and two-second teardown fit within 32 seconds."""

    max_enumeration_calls: Literal[1] = 1
    max_child_calls: Literal[1] = 1
    max_object_read_calls: Literal[8] = 8
    max_physical_calls: Literal[14] = 14
    deadline_seconds: float = Field(default=32.0, ge=32.0, le=32.0)
    termination_grace_seconds: float = Field(default=2.0, ge=2.0, le=2.0)
    max_recordset_rows: Literal[160] = 160
    max_move_next_calls: Literal[160] = 160
    max_eof_checks: Literal[163] = 163
    max_field_cells: Literal[4096] = 4096
    max_release_calls: Literal[64] = 64


class SapB1SdkProfileV2(SapB1SdkProfileV1):
    """Manifest bytes are independently trusted composition inputs, never discovered grants."""

    expected_company_version: Annotated[int, Field(gt=0, le=2147483647)]
    # SDK registration manifest (CLSID/DLL/OS), distinct from the projection/query manifest.
    approved_manifest_sha256: Sha256


class SapB1SqlServerEndpointV2(Contract):
    db_server_type: Literal["dst_MSSQL2019"]
    host: Host


class SapB1HanaEndpointV2(Contract):
    db_server_type: Literal["dst_HANADB"]
    host: Host
    system_port: Port
    tenant_database: Identifier


SapB1DiServerV2 = Annotated[
    SapB1SqlServerEndpointV2 | SapB1HanaEndpointV2,
    Field(discriminator="db_server_type"),
]


class _RealConfigV2(Contract):
    company_db: Identifier
    resource: SapB1Resource
    credential_ref: SecretRef
    profile_version: Literal[
        "sap-b1-real-schema-v2",
        "sap-b1-real-schema-collections-v1",
        "sap-b1-real-schema-workflows-v1",
    ]
    projection_version: Literal[
        "sap-b1-four-resource-core-v2",
        "sap-b1-collections-core-v1",
        "sap-b1-workflows-core-v1",
    ]
    udf_policy: Literal["exclude_all_v2"]
    visibility_policy_ref: Ref
    independent_control_ref: Ref
    stable_extract_id: Ref
    cutoff_ref: Ref
    consistency: Literal["owner_stable_extract", "immutable_fixture"]

    def validate_versions(self, reader_version: str) -> None:
        versions = {
            REAL_PROFILE_V2: ("sap-b1-four-resource-core-v2", "sap-b1-four-resource-select-v2"),
            COLLECTIONS_PROFILE_V1: ("sap-b1-collections-core-v1", "sap-b1-collections-select-v1"),
            WORKFLOWS_PROFILE_V1: ("sap-b1-workflows-core-v1", "sap-b1-workflows-select-v1"),
        }
        if (self.projection_version, reader_version) != versions[self.profile_version]:
            raise ValueError("SAP projection and reader versions must match the approved profile")
        try:
            resource_manifest_v2(self.resource, profile_version=self.profile_version)
        except SapB1Failure:
            raise ValueError("SAP resource is outside the approved native profile") from None


class SapB1DatabaseConfigV2(_RealConfigV2):
    schema_version: Literal["sap-b1-database-config-v2"]
    method: Literal["database"]
    engine: Literal["sqlserver", "hana"]
    host: Host
    port: Port
    database: Identifier
    schema_name: Identifier
    driver_profile: SapB1DriverProfileV1
    tls: SapB1TlsProfileV1
    authentication: Literal["database_credentials"]
    query_set_version: Literal[
        "sap-b1-four-resource-select-v2",
        "sap-b1-collections-select-v1",
        "sap-b1-workflows-select-v1",
    ]
    bounds: SapB1DatabaseBoundsV2 = Field(default_factory=SapB1DatabaseBoundsV2)

    @property
    def connect_timeout_seconds(self) -> float:
        if self.engine == "hana":
            # Allow the client handshake plus time for the worker to return its result.
            return HANA_V2_CLIENT_TIMEOUT_MS / 1000 + self.bounds.contact_timeout_seconds
        return self.bounds.contact_timeout_seconds

    @property
    def schema_timeout_seconds(self) -> float:
        return 6.0 if self.engine == "hana" else self.bounds.contact_timeout_seconds

    @property
    def page_deadline_seconds(self) -> float:
        baseline_phase_seconds = self.bounds.contact_timeout_seconds
        return (
            self.bounds.deadline_seconds
            + (self.connect_timeout_seconds - baseline_phase_seconds)
            + (self.schema_timeout_seconds - baseline_phase_seconds)
        )

    @model_validator(mode="after")
    def exact_database_profile(self) -> SapB1DatabaseConfigV2:
        self.validate_versions(self.query_set_version)
        if self.driver_profile.name != {"sqlserver": "odbc18", "hana": "hdbcli"}[self.engine]:
            raise ValueError("engine driver profile differs")
        company_namespace = self.database if self.engine == "sqlserver" else self.schema_name
        if company_namespace != self.company_db:
            raise ValueError("company namespace differs")
        return self


class SapB1DiApiConfigV2(_RealConfigV2):
    schema_version: Literal["sap-b1-di-api-config-v2"]
    method: Literal["di_api"]
    server: SapB1DiServerV2
    sld_server: Host
    sld_port: Port
    windows_identity_ref: Ref
    sdk_profile: SapB1SdkProfileV2
    authentication: Literal["sld_company_credentials"]
    enumeration_version: Literal[
        "sap-b1-four-resource-select-v2",
        "sap-b1-collections-select-v1",
        "sap-b1-workflows-select-v1",
    ]
    bounds: SapB1DiApiBoundsV2 = Field(default_factory=SapB1DiApiBoundsV2)

    @model_validator(mode="after")
    def exact_di_profile(self) -> SapB1DiApiConfigV2:
        self.validate_versions(self.enumeration_version)
        return self


SapB1RealConfigV2 = Annotated[
    SapB1DatabaseConfigV2 | SapB1DiApiConfigV2,
    Field(discriminator="schema_version"),
]
REAL_CONFIG_ADAPTER: TypeAdapter[SapB1RealConfigV2] = TypeAdapter(SapB1RealConfigV2)


def sap_b1_real_authority_digest(config: SapB1RealConfigV2) -> str:
    """One installation-wide manifest across resources; native grants bind resource separately."""
    return hashlib.sha256(
        sap_b1_canonical_json(config.model_dump(mode="json", exclude={"resource"})).encode()
    ).hexdigest()
