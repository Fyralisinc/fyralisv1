"""Versioned BYOC credential/config contracts; publisher and refresh credentials are forbidden."""

from __future__ import annotations

import contextlib
import ipaddress
import json
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.foundation import Contract


def validate_broker_url(value: str) -> str:
    p = urlsplit(value)
    loopback = False
    with contextlib.suppress(ValueError):
        loopback = ipaddress.ip_address(p.hostname or "").is_loopback
    if (
        not p.hostname
        or p.username
        or p.password
        or p.query
        or p.fragment
        or p.path not in {"", "/"}
        or (p.scheme != "https" and not (p.scheme == "http" and loopback))
    ):
        raise ValueError("Jira broker requires HTTPS or literal-loopback local qualification")
    return value.rstrip("/")


class JiraByocBrokerConfigV1(Contract):
    base_url: str
    deployment_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    credential_reference: EnvironmentSecretReferenceV1
    ca_certificate_path: Path | None = None

    @field_validator("ca_certificate_path")
    @classmethod
    def absolute_ca(cls, value: Path | None) -> Path | None:
        if value is not None and not value.is_absolute():
            raise ValueError("Jira broker CA path must be absolute")
        return value

    _url = field_validator("base_url")(validate_broker_url)


class JiraBrokerSiteV1(Contract):
    cloud_id: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=512)
    site_url: str = Field(min_length=1, max_length=2048)


class JiraBrokerAccessV1(Contract):
    schema_version: Literal["jira-broker-access-v1"] = "jira-broker-access-v1"
    tenant_id: str = Field(min_length=1, max_length=128)
    connector_installation_id: str = Field(min_length=1, max_length=128)
    deployment_id: str = Field(min_length=1, max_length=128)
    installation_generation: int = Field(ge=1)
    grant_id: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    revision: int = Field(ge=1)
    access_token: SecretStr = Field(repr=False)
    expires_at: float = Field(gt=0)
    sites: tuple[JiraBrokerSiteV1, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def token_bound(self) -> Self:
        raw = self.access_token.get_secret_value()
        if not raw or len(raw) > 8192 or any(ord(c) < 33 or ord(c) > 126 for c in raw):
            raise ValueError("Invalid broker access credential")
        return self

    def encoded(self) -> SecretStr:
        payload = self.model_dump(mode="json", exclude={"access_token"})
        payload["access_token"] = self.access_token.get_secret_value()
        return SecretStr(json.dumps(payload, sort_keys=True, separators=(",", ":")))
