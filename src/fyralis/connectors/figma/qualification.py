from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from pydantic import model_validator

from fyralis.connectors.mcp import McpToolCatalogV1
from fyralis.foundation import Contract

from .types import FigmaMcpInstallationAuthorityV1

_ENVIRONMENT_REFERENCE = re.compile(
    r"^secret://environment/(?P<name>FYRALIS_FIGMA_OAUTH_[A-Z0-9_]{1,100})$"
)


class FigmaLiveQualificationConfigV1(Contract):
    """Protected, disabled-first configuration for one exact Figma live read."""

    schema_version: Literal["figma-live-qualification-config-v1"] = (
        "figma-live-qualification-config-v1"
    )
    enabled: bool = False
    authorization_reference: str
    authority: FigmaMcpInstallationAuthorityV1
    expected_catalog: McpToolCatalogV1

    @model_validator(mode="after")
    def qualification_is_exactly_pinned(self) -> FigmaLiveQualificationConfigV1:
        if not self.authorization_reference.strip():
            raise ValueError("Figma qualification requires a written authorization reference")
        if self.enabled != self.authority.enabled:
            raise ValueError("Figma qualification and source authority enabled state must agree")
        try:
            profile_digest = self.expected_catalog.profile_digest(
                self.authority.mcp.allowed_tool_names
            )
        except ValueError as error:
            raise ValueError("Figma expected catalog omitted a selected read tool") from error
        if profile_digest != self.authority.mcp.expected_tool_profile_digest:
            raise ValueError("Figma expected catalog does not match the selected profile")
        selected = tuple(
            tool
            for tool in self.expected_catalog.tools
            if tool.name in self.authority.mcp.allowed_tool_names
        )
        if any(
            tool.annotations is None or tool.annotations.get("readOnlyHint") is not True
            for tool in selected
        ):
            raise ValueError("Figma expected catalog contains an unqualified selected tool")
        if _ENVIRONMENT_REFERENCE.fullmatch(self.authority.mcp.credential_reference) is None:
            raise ValueError("Figma OAuth secret reference is outside the allowed namespace")
        return self

    @property
    def credential_environment_variable(self) -> str:
        match = _ENVIRONMENT_REFERENCE.fullmatch(self.authority.mcp.credential_reference)
        if match is None:  # pragma: no cover - construction validates this invariant
            raise ValueError("Figma OAuth secret reference is invalid")
        return match.group("name")

    @property
    def scope_digest(self) -> str:
        """Digest of the exact approved roots, profile, bounds and authority."""
        basis = {
            "authorization_reference": self.authorization_reference,
            "authority": self.authority.model_dump(mode="json"),
            "expected_catalog_digest": self.expected_catalog.digest,
            "schema_version": self.schema_version,
        }
        encoded = json.dumps(
            basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        return hashlib.sha256(encoded).hexdigest()
