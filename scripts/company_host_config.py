"""Explicit, provider-disabled founder profiles; no accounts or inferred grants."""

import re
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app import ANALYTICS_RESOURCES, AnalyticsDomain, AnalyticsService, GoalHostPolicy
from fyralis.app.whatsapp_intake_review import WhatsAppTextReportProfile
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.execution.operating_inputs import StaffPresetName
from fyralis.foundation import AccessLabel, Contract
from fyralis.product.workflow_workspace_analytics import WorkflowAnalyticsScope


class AnalyticsWorkspace(Contract):
    domain: AnalyticsDomain
    root: Path
    access: Literal["read", "import"]
    required_compartments: frozenset[str] = frozenset()


class CompanyOperator(Contract):
    policy: GoalHostPolicy
    secret_file: Path
    shaurya_morning_brief: bool = Field(default=False, exclude_if=lambda value: not value)
    shaurya_follow_up_issuer: bool = Field(default=False, exclude_if=lambda value: not value)
    work_config: Path | None = Field(default=None, exclude_if=lambda value: value is None)
    invoice_access: Literal["read", "import"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    staff_display_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        pattern=r"\S",
        exclude_if=lambda value: value is None,
    )
    web_staff_questions: bool = Field(default=False, exclude_if=lambda value: not value)
    simulated_staff_questions: bool = Field(default=False, exclude_if=lambda value: not value)
    invoice_review: bool = Field(default=False, exclude_if=lambda value: not value)
    whatsapp_text_report_profile: WhatsAppTextReportProfile | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    invoice_review_evidence: Literal["document_and_voice", "reviewed_document"] = Field(
        default="document_and_voice", exclude_if=lambda value: value == "document_and_voice"
    )
    commitment_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        pattern=r"\S",
        exclude_if=lambda value: value is None,
    )
    commitment_lead: bool = Field(default=False, exclude_if=lambda value: not value)
    analytics_workspaces: tuple[AnalyticsWorkspace, ...] = Field(
        default=(), max_length=len(ANALYTICS_RESOURCES), exclude_if=lambda value: not value
    )

    workflow_setup_imports: tuple[StaffPresetName, ...] = Field(
        default=(), max_length=6, exclude_if=lambda value: not value
    )
    workflow_analytics_scopes: dict[str, WorkflowAnalyticsScope] = Field(
        default_factory=dict, max_length=100, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def check_workflow_grants(self):
        domains = {workspace.domain for workspace in self.analytics_workspaces}
        if any(
            not sid.strip() or scope.domain not in domains
            for sid, scope in self.workflow_analytics_scopes.items()
        ):
            raise ValueError(
                "Each subscription metric needs its own authorized analytics workspace"
            )

        if self.web_staff_questions and self.simulated_staff_questions:
            raise ValueError("Choose one staff channel per roster member")
        text_reports = self.whatsapp_text_report_profile
        if text_reports is not None and (
            text_reports.company_object_id not in self.policy.human_report_owner_object_ids
            or text_reports.compartment not in self.policy.principal.compartments
            or set(text_reports.sender_digests) != {str(self.policy.principal.principal_id)}
        ):
            raise ValueError(
                "WhatsApp text reports require a reviewed sender and signed report scope"
            )
        return self

    @property
    def staff_channel(self) -> Literal["web", "simulated_whatsapp"] | None:
        if self.web_staff_questions:
            return "web"
        return "simulated_whatsapp" if self.simulated_staff_questions else None

    def analytics_service(self) -> AnalyticsService | None:
        if not self.analytics_workspaces:
            return None
        principal = self.policy.principal
        inputs = {
            ANALYTICS_RESOURCES[workspace.domain]: (
                workspace.root,
                AccessLabel(
                    tenant_id=principal.tenant_id,
                    required_compartments=workspace.required_compartments,
                ),
            )
            for workspace in self.analytics_workspaces
        }
        import_domains = frozenset(
            workspace.domain
            for workspace in self.analytics_workspaces
            if workspace.access == "import"
        )
        return AnalyticsService(
            WorkArtifactService(
                inputs, authorize=lambda p, resource: p == principal and resource in inputs
            ),
            can_import=lambda p, domain: p == principal and domain in import_domains,
        )


class CompanyOperators(Contract):
    shaurya_workspace: bool = Field(default=False, exclude_if=lambda value: not value)
    operators: tuple[CompanyOperator, ...] = Field(min_length=1, max_length=20)
    reporting_timezone: str = Field(
        default="Asia/Kathmandu", exclude_if=lambda value: value == "Asia/Kathmandu"
    )

    @field_validator("reporting_timezone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError("Choose an IANA reporting timezone") from error
        return value

    def staff_display_names(self) -> dict[str, str]:
        return {
            str(operator.policy.principal.principal_id): name
            for operator in self.operators
            if operator.web_staff_questions
            and (name := operator.staff_display_name or operator.commitment_name)
        }

    workflow_knowledge_principal: str | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


def read_operators(
    path: Path,
    *,
    tenant: str,
    company: str,
    allow_human_reports: bool = False,
    work_enabled: bool = False,
    roster: CompanyOperators | None = None,
) -> tuple[tuple[CompanyOperator, SecretStr], ...]:
    config = (
        roster if roster is not None else CompanyOperators.model_validate_json(path.read_bytes())
    )
    principals: set[str] = set()
    actors: set[str] = set()
    credentials: set[str] = set()
    result = []
    for operator in config.operators:
        policy = operator.policy
        if str(policy.principal.tenant_id) != tenant or policy.company_name != company:
            raise ValueError("Every operator must belong to the selected tenant and company")
        if policy.actor_object_id is None:
            raise ValueError("Every team operator requires an existing canonical Person")
        actor, principal = str(policy.actor_object_id), str(policy.principal.principal_id)
        if not actor or not principal or actor in actors or principal in principals:
            raise ValueError("Operator principals and Person actors must be nonempty and unique")
        actors.add(actor)
        principals.add(principal)
        grants = policy.model_dump()
        if not work_enabled or operator.work_config is None:
            allowed_owners = {
                "product_goal_owner_object_ids",
                "next_owner_object_ids",
                "outcome_owner_object_ids",
            }
            if allow_human_reports:
                allowed_owners.add("human_report_owner_object_ids")
            if work_enabled:
                # Reviewers can inspect and commit their assigned Decisions without inference.
                allowed_owners.add("decision_owner_object_ids")
            if (
                any(
                    value
                    for key, value in grants.items()
                    if key.endswith("owner_object_ids") and key not in allowed_owners
                )
                or policy.capability_provider_object_id
                or operator.work_config is not None
            ):
                raise ValueError("Team release is read-only without a reviewed Work configuration")
        if not (
            policy.next_owner_object_ids <= policy.product_goal_owner_object_ids
            and policy.outcome_owner_object_ids <= policy.product_goal_owner_object_ids
        ):
            raise ValueError(
                "Saved Next/outcome read owners must be inside approved Goal read scope"
            )
        secret_path = operator.secret_file
        if not secret_path.is_absolute():
            secret_path = path.resolve().parent / secret_path
        if secret_path.stat().st_mode & 0o077:
            raise ValueError("Operator credential files must be private (chmod 600)")
        value = secret_path.read_text().strip()
        if len(value) < 32 or re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value, re.ASCII) is None:
            raise ValueError(
                "Use a distinct random bearer credential of at least 32 ASCII characters"
            )
        if value in credentials:
            raise ValueError("Operator access credentials must be distinct")
        credentials.add(value)
        result.append((operator, SecretStr(value)))
    return tuple(result)


def validate_operator_records(
    connect: Any, operators: tuple[tuple[CompanyOperator, SecretStr], ...]
) -> None:
    with connect() as connection:
        for operator, _secret in operators:
            policy = operator.policy
            actor = connection.execute(
                "SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                (str(policy.principal.tenant_id), str(policy.actor_object_id)),
            ).fetchone()
            if actor is None or actor[0] != "person":
                raise ValueError("Every team actor must identify an existing Person in this tenant")
            for owner in (
                policy.product_goal_owner_object_ids
                | policy.human_report_owner_object_ids
                | policy.decision_owner_object_ids
            ):
                if (
                    connection.execute(
                        "SELECT 1 FROM objects.objects WHERE tenant_id=%s AND object_id=%s",
                        (str(policy.principal.tenant_id), str(owner)),
                    ).fetchone()
                    is None
                ):
                    raise ValueError("Configured owners must exist in this tenant")
