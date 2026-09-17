"""Disabled exact-issuer federation for multi-company pull-code decisions."""

from collections.abc import Sequence
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionCommandV1,
    GitHubPullCodeAdmissionIdentityV1,
)
from fyralis.app.github_pull_code_identity import (
    GitHubPullCodeOidcConfigV1,
    OidcAuthenticationError,
    oidc_token_untrusted_issuer_v1,
)
from fyralis.foundation import Contract


class GitHubPullCodeOidcFederationConfigV1(Contract):
    schema_version: Literal["github-pull-code-oidc-federation-config-v1"] = (
        "github-pull-code-oidc-federation-config-v1"
    )
    enabled: bool = False
    issuer_configurations: Annotated[
        tuple[GitHubPullCodeOidcConfigV1, ...], Field(max_length=1000)
    ] = ()

    @model_validator(mode="after")
    def enabled_federation_has_unique_enabled_issuers(
        self,
    ) -> "GitHubPullCodeOidcFederationConfigV1":
        if self.enabled and not self.issuer_configurations:
            raise ValueError("enabled OIDC federation issuer configurations are required")
        if not self.enabled and self.issuer_configurations:
            raise ValueError("disabled OIDC federation cannot configure issuers")
        if any(
            not configuration.enabled or configuration.issuer is None
            for configuration in self.issuer_configurations
        ):
            raise ValueError("OIDC federation issuer configurations must be enabled")
        issuers = tuple(configuration.issuer for configuration in self.issuer_configurations)
        if len(issuers) != len(set(issuers)):
            raise ValueError("OIDC federation issuers must be unique")
        return self


class _DecisionService(Protocol):
    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        bearer_token: str,
    ) -> object: ...


class GitHubPullCodeOidcFederatedDecisionServiceV1:
    """Route only by an exact preconfigured issuer, then require full service verification."""

    def __init__(
        self,
        configuration: GitHubPullCodeOidcFederationConfigV1,
        *,
        services: Sequence[tuple[str, _DecisionService]],
    ) -> None:
        if type(configuration) is not GitHubPullCodeOidcFederationConfigV1:
            raise TypeError("OIDC federation requires exact configuration")
        self._configuration = GitHubPullCodeOidcFederationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        service_map: dict[str, _DecisionService] = {}
        for item in services:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TypeError("OIDC federation service binding is invalid")
            issuer, service = item
            if type(issuer) is not str or not callable(getattr(service, "decide", None)):
                raise TypeError("OIDC federation service binding is invalid")
            if issuer in service_map:
                raise ValueError("OIDC federation service issuers must be unique")
            service_map[issuer] = service
        configured_issuers = {
            configuration.issuer for configuration in self._configuration.issuer_configurations
        }
        if set(service_map) != configured_issuers:
            raise ValueError("OIDC federation services must exactly match configured issuers")
        self._services = service_map

    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        bearer_token: str,
    ) -> object:
        try:
            if not self._configuration.enabled:
                raise ValueError("disabled")
            issuer = oidc_token_untrusted_issuer_v1(bearer_token)
            service = self._services.get(issuer)
            if service is None:
                raise ValueError("unregistered issuer")
        except Exception:
            raise OidcAuthenticationError("OIDC caller authentication failed") from None
        return service.decide(identity, command, bearer_token=bearer_token)
