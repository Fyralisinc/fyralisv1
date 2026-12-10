"""Offline declarations before native installation registration; never grants authority."""

from __future__ import annotations

from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.connectors import SapB1ConfigV1
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.foundation import Contract

Ref = Annotated[
    str,
    Field(
        min_length=1,
        max_length=512,
        pattern=r"^[^\s\x00-\x1f\x7f](?:[^\x00-\x1f\x7f]*[^\s\x00-\x1f\x7f])?$",
    ),
]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0)]


class PartnerIdentityV1(Contract):
    source_instance_id: Ref
    company_db: Annotated[Ref, Field(max_length=256)]
    environment: Literal["sandbox", "production"]
    confirmed_source_instance_id: Ref
    confirmed_company_db: Annotated[Ref, Field(max_length=256)]
    confirmed_environment: Literal["sandbox", "production"]
    independent_confirmation_ref: Ref
    known_record_evidence_ref: Ref


class PartnerAccessV1(Contract):
    service_root: Annotated[str, Field(min_length=1, max_length=2048)]
    b1_version_patch: Ref
    database_engine: Literal["hana", "sql"]
    api_version: Literal["v1", "v2"]
    authentication: Literal["standard", "alternate", "interactive_only"]
    route: Literal["direct", "private", "gateway", "outbound_only", "unavailable"]
    api_permission: bool
    network_permission: bool
    integration_account_permitted: bool
    sandbox_approved: bool
    ca_trust_ref: Ref
    account_restrictions_ref: Ref
    network_approval_ref: Ref

    @model_validator(mode="after")
    def validate_root(self) -> PartnerAccessV1:
        SapB1ConfigV1(
            service_root=self.service_root,
            company_db="declaration",
            resource="Items",
            database_engine=self.database_engine,
        )
        if not self.service_root.endswith("/b1s/" + self.api_version):
            raise ValueError("inconsistent API declaration")
        return self


class PartnerResourceV1(Contract):
    resource: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,127}$")]
    expected_records: Count
    visibility_ref: Ref
    independent_control_ref: Ref
    approval_ref: Ref


class PartnerTargetsV1(Contract):
    largest_record_bytes: Annotated[int, Field(gt=0)]
    page_bytes: Annotated[int, Field(gt=0)]
    records_per_page: Annotated[int, Field(gt=0)]
    concurrency: Annotated[int, Field(gt=0)]
    physical_calls: Annotated[int, Field(gt=0)]
    calls_per_minute: Positive
    contact_timeout_seconds: Positive
    session_limit: Annotated[int, Field(gt=0)]
    session_lifetime_seconds: Positive
    initial_import_seconds: Positive
    refresh_seconds: Positive
    maximum_source_age_seconds: Positive
    memory_bytes: Annotated[int, Field(gt=0)]
    spool_bytes: Annotated[int, Field(gt=0)]
    storage_bytes: Annotated[int, Field(gt=0)]
    recovery_time_seconds: Positive
    recovery_point_seconds: Nonnegative

    @model_validator(mode="after")
    def consistent_targets(self) -> PartnerTargetsV1:
        if self.largest_record_bytes > self.page_bytes or self.concurrency > self.session_limit:
            raise ValueError("inconsistent numeric targets")
        return self


class PartnerOperationsV1(Contract):
    reporting_timezone: Ref
    reporting_cutoffs_ref: Ref
    maintenance_windows_ref: Ref
    retention_days: Positive
    retention_policy_ref: Ref
    partner_contact_ref: Ref
    administrator_ref: Ref
    data_owner_ref: Ref
    finance_owner_ref: Ref
    incident_owner_ref: Ref

    @field_validator("reporting_timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("invalid timezone") from None
        return value


class SapB1PartnerProfileV1(Contract):
    schema_version: Literal["sap-b1-partner-profile-v1"]
    private_ticket_ref: Ref
    identity: PartnerIdentityV1
    access: PartnerAccessV1
    approved_resources: Annotated[list[PartnerResourceV1], Field(min_length=1, max_length=128)]
    discovered_resources: Annotated[list[Ref], Field(max_length=128)]
    additional_data_or_change_required: bool
    targets: PartnerTargetsV1
    operations: PartnerOperationsV1

    @model_validator(mode="after")
    def standard_lifecycle_budget(self) -> SapB1PartnerProfileV1:
        SapB1ConfigV1(
            service_root=self.access.service_root,
            company_db=self.identity.company_db,
            resource="Items",
            database_engine=self.access.database_engine,
        )
        if self.access.authentication == "standard" and self.targets.physical_calls < 3:
            raise ValueError("insufficient lifecycle contacts")
        return self

    @field_validator("approved_resources")
    @classmethod
    def distinct_resources(cls, value: list[PartnerResourceV1]) -> list[PartnerResourceV1]:
        if len({r.resource for r in value}) != len(value):
            raise ValueError("duplicate approved resource")
        return value


ACTIONS = {
    "missing_declarations": "Complete every required declaration and independent evidence reference using the V1 schema in the onboarding runbook.",
    "invalid_profile": "Correct the profile using the closed V1 schema; remove unsupported fields and secret material.",
    "invalid_json": "Provide one bounded UTF-8 JSON object without duplicate keys or nonfinite numbers.",
    "input_unavailable": "Provide a readable regular private profile file without symlinks.",
    "identity_mismatch": "Ask the independent owner to confirm source, company and environment; explicitly correct the declaration.",
    "sandbox_required": "Obtain approval for the exact sandbox before requesting sandbox qualification.",
    "api_permission_required": "Ask the partner administrator to enable the agreed API permission; then explicitly recheck.",
    "network_permission_required": "Ask the partner administrator to approve the agreed network route; then explicitly recheck.",
    "account_permission_required": "Ask the partner administrator to permit the integration account and its restrictions.",
    "machine_auth_required": "Ask the partner for an approved machine authentication mechanism; browser sessions cannot qualify.",
    "route_unavailable": "Agree an accessible API route with the partner or retain the reviewed export workflow.",
    "G9_required": "Qualify the specifically required alternative authentication or gateway through G9.",
    "G10_required": "Qualify the required outbound-only SAP adapter through G10.",
    "G11_required": "Qualify the specifically required additional resource or change mechanism through G11.",
}
IssueCode = Literal[
    "missing_declarations",
    "invalid_profile",
    "invalid_json",
    "input_unavailable",
    "identity_mismatch",
    "sandbox_required",
    "api_permission_required",
    "network_permission_required",
    "account_permission_required",
    "machine_auth_required",
    "route_unavailable",
    "G9_required",
    "G10_required",
    "G11_required",
]

ReportStatus = Literal[
    "incomplete",
    "partner_blocked",
    "compatibility_required",
    "ready_for_authorized_sandbox_qualification",
]
RequiredPackage = Literal["G9", "G10", "G11"]


class PartnerIssueV1(Contract):
    code: IssueCode
    action: str


class SapB1PartnerReportV1(Contract):
    schema_version: Literal["sap-b1-partner-report-v1"] = "sap-b1-partner-report-v1"
    scope: Literal["offline_declarations_only"] = "offline_declarations_only"
    activation_authorized: Literal[False] = False
    status: ReportStatus
    issues: list[PartnerIssueV1]
    required_packages: list[RequiredPackage]


def onboarding_report(codes: list[IssueCode]) -> SapB1PartnerReportV1:
    """Produce only fixed public text; caller must never supply input-derived codes."""
    codes = list(dict.fromkeys(codes))
    conditional_packages: tuple[RequiredPackage, ...] = ("G9", "G10", "G11")
    packages = [p for p in conditional_packages if p + "_required" in codes]
    status: ReportStatus
    if any(
        c in codes
        for c in ("missing_declarations", "invalid_profile", "invalid_json", "input_unavailable")
    ):
        status = "incomplete"
    elif any(c not in ("G9_required", "G10_required", "G11_required") for c in codes):
        status = "partner_blocked"
    elif packages:
        status = "compatibility_required"
    else:
        status = "ready_for_authorized_sandbox_qualification"
    return SapB1PartnerReportV1(
        status=status,
        issues=[PartnerIssueV1(code=c, action=ACTIONS[c]) for c in codes],
        required_packages=packages,
    )


def evaluate_sap_b1_partner_onboarding(value: object) -> SapB1PartnerReportV1:
    """Validate declarations, including incomplete attempts; perform no provider/native I/O."""
    codes: list[IssueCode] = []
    try:
        profile = SapB1PartnerProfileV1.model_validate(value)
    except ValidationError as exc:
        errors = exc.errors(include_input=False, include_url=False)
        codes.append(
            "missing_declarations"
            if all(e["type"] == "missing" for e in errors)
            else "invalid_profile"
        )
        # Missing declarations must not conceal observed partner blockers or variants.
        raw = value if isinstance(value, dict) else {}
    else:
        raw = profile.model_dump()
    access = raw.get("access")
    access = access if isinstance(access, dict) else {}
    access_checks: tuple[tuple[str, IssueCode], ...] = (
        ("api_permission", "api_permission_required"),
        ("network_permission", "network_permission_required"),
        ("integration_account_permitted", "account_permission_required"),
        ("sandbox_approved", "sandbox_required"),
    )
    for name, code in access_checks:
        if access.get(name) is False:
            codes.append(code)
    identity = raw.get("identity")
    identity = identity if isinstance(identity, dict) else {}
    for name in ("source_instance_id", "company_db", "environment"):
        if (
            name in identity
            and "confirmed_" + name in identity
            and identity[name] != identity["confirmed_" + name]
        ):
            codes.append("identity_mismatch")
    if identity.get("environment") == "production":
        codes.append("sandbox_required")
    if access.get("authentication") == "interactive_only":
        codes.extend(("machine_auth_required", "G9_required"))
    if access.get("authentication") == "alternate" or access.get("route") == "gateway":
        codes.append("G9_required")
    if access.get("route") == "outbound_only":
        codes.append("G10_required")
    if access.get("route") == "unavailable":
        codes.append("route_unavailable")
    resources = raw.get("approved_resources", [])
    if raw.get("additional_data_or_change_required") is True or (
        isinstance(resources, list)
        and any(
            isinstance(r, dict)
            and isinstance(r.get("resource"), str)
            and (
                r["resource"] not in RESOURCE_CATALOG
                or not RESOURCE_CATALOG[r["resource"]].service_layer_collection
            )
            for r in resources
        )
    ):
        codes.append("G11_required")
    return onboarding_report(codes)
