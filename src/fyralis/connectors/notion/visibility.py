"""Bounded source-attested access facts; these are not provider response bodies."""

from typing import Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract

from .client import NotionAcquisitionError


class NotionResourceAccessUnknown(NotionAcquisitionError):
    def __init__(self, *, status_code: int, resource_id: str) -> None:
        if status_code not in {403, 404}:
            raise ValueError("Notion resource access observation requires HTTP 403 or 404")
        self.status_code: Literal[403, 404] = 403 if status_code == 403 else 404
        self.resource_id = resource_id
        super().__init__("Notion resource access or existence is unknown")


class NotionAccessObservationV1(Contract):
    schema_version: Literal["notion-access-observation-v1"] = "notion-access-observation-v1"
    attestation_kind: Literal["source_http_status"] = "source_http_status"
    observation: Literal["access_or_existence_unknown"] = "access_or_existence_unknown"
    status_code: Literal[403, 404]
    resource_id: Annotated[str, Field(min_length=1, max_length=4096)]
    requested_resource_kind: Annotated[str, Field(min_length=1, max_length=128)]
