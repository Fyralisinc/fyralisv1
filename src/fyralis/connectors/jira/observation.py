"""Bounded, source-attested known-issue observations over exact provider page bytes.

Only the governed producer derives prior/current inventory facts from verified durable receipts.
The normalizer remains pure: it reads this immutable attestation, never mutable S3/SQL state.
"""

from __future__ import annotations

import json
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from fyralis.foundation import Contract

JiraObservationId = Annotated[str, Field(pattern=r"^[1-9][0-9]*$", max_length=512)]


class JiraObservationReceiptV1(Contract):
    object_key: Annotated[str, Field(pattern=r"^raw/v3/[a-f0-9]{64}$")]
    digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class JiraKnownIssueObservationV1(Contract):
    schema_version: Literal["jira-known-issue-observation-v1"] = "jira-known-issue-observation-v1"
    issue_id: JiraObservationId
    project_id: JiraObservationId
    metadata_status: Literal[200, 403, 404]
    metadata_body: Annotated[str, Field(max_length=16_777_216)] | None
    comments_status: Literal[200, 403, 404] | None
    comments_body: Annotated[str, Field(max_length=16_777_216)] | None
    complete: bool
    restore_issue_access: bool = False
    prior_comment_ids: Annotated[tuple[JiraObservationId, ...], Field(max_length=10_000)] = ()
    observed_comment_ids: Annotated[tuple[JiraObservationId, ...], Field(max_length=10_000)] = ()
    receipt_references: Annotated[tuple[JiraObservationReceiptV1, ...], Field(max_length=200)] = ()

    @model_validator(mode="after")
    def valid_observation(self) -> Self:
        for values in (self.prior_comment_ids, self.observed_comment_ids):
            if tuple(sorted(set(values))) != values:
                raise ValueError("Jira observation IDs must be unique and sorted")
        if self.metadata_status != 200:
            if self.restore_issue_access:
                raise ValueError("unknown Jira issue cannot restore access")
            if (
                self.metadata_body is not None
                or self.comments_status is not None
                or self.comments_body is not None
                or not self.complete
            ):
                raise ValueError("unknown Jira issue cannot attest a comment response")
        elif self.metadata_body is None or self.comments_status is None:
            raise ValueError("Jira observation lacks its exact metadata response")
        elif self.comments_status == 200:
            if self.comments_body is None:
                raise ValueError("Jira observation lacks its exact comment response")
        elif self.comments_body is not None or not self.complete:
            raise ValueError("unknown Jira comments cannot attest a complete provider page")
        return self


def serialize_jira_known_issue_observation_v1(
    value: JiraKnownIssueObservationV1, *, maximum_bytes: int
) -> bytes:
    raw = json.dumps(
        value.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    if len(raw) > maximum_bytes:
        raise ValueError("Jira observation exceeds the existing response byte ceiling")
    return raw


def deserialize_jira_known_issue_observation_v1(raw: bytes) -> JiraKnownIssueObservationV1:
    if len(raw) > 16_777_216:
        raise ValueError("Jira observation exceeds the maximum source response ceiling")
    return JiraKnownIssueObservationV1.model_validate_json(raw)
