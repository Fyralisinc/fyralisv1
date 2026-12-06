"""Pure closed alternate-method admission; no secrets, I/O, or native grants."""

from typing import Literal

from pydantic import ValidationError

from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
from fyralis.foundation import Contract


class SapB1AlternateReadinessV1(Contract):
    schema_version: Literal["sap-b1-alternate-readiness-v1"] = "sap-b1-alternate-readiness-v1"
    scope: Literal["offline_declarations_only"] = "offline_declarations_only"
    activation_authorized: Literal[False] = False
    status: Literal["invalid_profile", "offline_ready", "service_layer_profile"]
    action: str


def evaluate_sap_b1_alternate_onboarding(value: object) -> SapB1AlternateReadinessV1:
    try:
        config = METHOD_CONFIG_ADAPTER.validate_python(value)
    except (ValidationError, ValueError, TypeError):
        return SapB1AlternateReadinessV1(
            status="invalid_profile",
            action="Correct the closed method profile, exact company/driver, visibility and independent control references; remove secrets and unsupported settings.",
        )
    if config.method == "service_layer":
        return SapB1AlternateReadinessV1(
            status="service_layer_profile",
            action="Use the existing Service Layer onboarding and native admission.",
        )
    return SapB1AlternateReadinessV1(
        status="offline_ready",
        action="Run the fabricated OFFLINE qualification; obtain separate native installation and resource approval before acquisition.",
    )
