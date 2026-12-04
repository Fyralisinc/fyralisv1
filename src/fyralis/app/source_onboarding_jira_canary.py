"""Seal a disabled Jira work sample and exercise the current native parser locally.

Preview envelopes are discarded: local delivery coordinates and ephemeral typed authority are
parser inputs only, never Kafka provenance, activation, or published Evidence.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from fyralis.app.source_activation_jira import jira_activation_authority_v1
from fyralis.connectors import SourceRuntimeCredentialV1
from fyralis.connectors import (
    JiraAcquisitionError,
    JiraCloudCaptureClientV1,
    JiraCloudCaptureLimitsV1,
    JiraCloudTrialInstallationConfigV1,
    normalize_jira_resource_page_v3,
)
from fyralis.connectors import JIRA_RICH_ISSUE_FIELDS as _RICH_ISSUE_FIELDS
from fyralis.connectors import parse_jira_trial_json as _json, jira_trial_list as _list
from fyralis.connectors import (
    NormalizationOutputKindV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    TrialFileCustody,
)
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)


def capture_jira_onboarding_canary_v1(
    *,
    configuration: JiraCloudTrialInstallationConfigV1,
    credential: SourceRuntimeCredentialV1,
    root: Path,
    current_configuration: Callable[[], JiraCloudTrialInstallationConfigV1 | None],
    item_limit: int,
    provider_free_base_url: str | None = None,
    credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
) -> int:
    """Two-request maximum; caller supplies a distinct custody root for each explicit review.

    A sealed sample may resume the same review after its hashes, principal, scope and current
    disabled configuration are rechecked. This bounded sample never claims complete history.
    """
    if type(item_limit) is not int or not 1 <= item_limit <= 100:
        raise ValueError("Jira onboarding canary item limit is invalid")

    def check_current() -> None:
        if configuration.enabled or current_configuration() != configuration:
            raise JiraAcquisitionError("Jira canary disabled authority changed; review scope again")

    check_current()
    client = JiraCloudCaptureClientV1(
        configuration,
        credential,
        limits=JiraCloudCaptureLimitsV1(
            page_size=item_limit,
            max_issue_pages_per_project=1,
            max_comment_pages_per_issue=1,
            max_issues=item_limit,
            max_comments=item_limit,
            max_requests=2,
        ),
        provider_free_base_url=provider_free_base_url,
        credential_refresh=credential_refresh,
    )
    custody = TrialFileCustody(root)
    # Bind review location and sample size as well as the complete disabled configuration.
    # Copying an earlier review's custody cannot silently certify a fresh review.
    digest = hashlib.sha256(
        json.dumps(
            {
                "configuration": configuration.model_dump(mode="json"),
                "item_limit": item_limit,
                "review_root": str(root.resolve()),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    custody.bind_authority(client._authority().model_copy(update={"configuration_digest": digest}))
    project_id = min(configuration.allowed_project_ids, key=int)
    resource_id = f"canary:issues:{project_id}"
    resources = ("identity", resource_id)
    if custody.is_sealed():
        manifest = custody.verify_sealed()
        if manifest.source_type != "jira" or set(manifest.resource_ids) != set(resources):
            raise JiraAcquisitionError("Jira canary custody scope changed")
    for resource in resources:
        pages = custody.read_resource_pages("jira", resource)
        if len(pages) > 1:
            raise JiraAcquisitionError("Jira canary has unexpected pages")
        if pages:
            if len(pages[0][1]) > configuration.http_limits.max_response_bytes:
                raise JiraAcquisitionError("Jira canary exceeded its HTTP response bound")
            if resource == "identity" and (
                _json(pages[0][1], "identity").get("accountId") != configuration.expected_account_id
            ):
                raise JiraAcquisitionError(
                    "Jira canary principal changed; verify the account again"
                )
            continue
        check_current()
        if resource == "identity":
            response = client._get("/rest/api/3/myself")
        else:
            response = client._post(
                "/rest/api/3/search/jql",
                {
                    "fields": sorted(_RICH_ISSUE_FIELDS),
                    "jql": f"project = {project_id} ORDER BY id ASC",
                    "maxResults": item_limit,
                },
            )
        check_current()
        custody.commit_page(
            source_type="jira",
            resource_id=resource,
            cursor_before=None,
            cursor_after=None,
            complete=True,  # The bounded sample, never the project's historical inventory.
            raw_response=response.raw,
        )
        if resource == "identity" and (
            _json(response.raw, "identity").get("accountId") != configuration.expected_account_id
        ):
            raise JiraAcquisitionError("Jira canary principal changed; verify the account again")
    identity = _json(custody.read_resource_pages("jira", "identity")[0][1], "identity")
    if identity.get("accountId") != configuration.expected_account_id:
        raise JiraAcquisitionError("Jira canary principal changed; verify the account again")
    receipt, raw = custody.read_resource_pages("jira", resource_id)[0]
    issues = _list(_json(raw, "issue page").get("issues"), "issues")
    if len(issues) > item_limit or len(raw) > configuration.http_limits.max_response_bytes:
        raise JiraAcquisitionError("Jira canary exceeded its bounded work sample")
    # Explicitly local preview coordinates. Nothing is sent to a broker, authority DB or canonical
    # writer. The temporary enabled copy satisfies the parser's active-authority precondition only.
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=receipt.raw_digest[:32],
        captured_at=datetime.now(UTC),
        ingress_kind="jira_poll",
        resource_kind="jira_project_issues",
        resource_id=f"project/{project_id}",
        stream_name="local.jira.onboarding.preview",
        object_key=f"raw/v3/{receipt.raw_digest}",
        object_content_digest=receipt.raw_digest,
        object_content_length=receipt.raw_length,
    )
    outputs = normalize_jira_resource_page_v3(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=message.model_dump_json().encode(),
        ),
        authority=jira_activation_authority_v1(configuration.model_copy(update={"enabled": True})),
        producer_versions=ProducerVersionsV1(
            connector_version="jira-governed-v1",
            parser_version="jira-adf-v1",
            normalizer_version="jira-normalizer-v1",
        ),
    )
    snapshots = [
        deserialize_normalized_envelope(output.payload)
        for output in outputs
        if output.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    ]
    if len(snapshots) != len(issues) or any(
        not isinstance(item.root, EvidenceSnapshotEnvelopeV1) for item in snapshots
    ):
        raise JiraAcquisitionError("Jira canary did not normalize its work sample")
    check_current()
    custody.seal("jira", resources)
    custody.verify_sealed()
    check_current()
    return len(snapshots)


__all__ = ["capture_jira_onboarding_canary_v1"]
