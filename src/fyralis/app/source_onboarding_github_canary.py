"""Bounded disabled GitHub work capture for administrator review."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fyralis.connectors import (
    GitHubCapabilityV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubCollectionV1,
    GitHubInstallationAuthorityV1,
    GitHubRuntimeCredentialV1,
    TrialFileCustody,
)
from fyralis.connectors import (
    GitHubReadOnlyClientV1 as _GitHubReadOnlyClientV1,
)
from fyralis.connectors import (
    github_acquisition_array as _array,
)
from fyralis.connectors import (
    github_acquisition_object as _object,
)
from fyralis.connectors import (
    github_capture_authority as _capture_authority,
)
from fyralis.connectors import (
    github_work_record as _work_record,
)


def capture_github_onboarding_canary_v1(
    *,
    configuration: GitHubCloudAcquisitionConfigV1,
    credential: GitHubRuntimeCredentialV1,
    root: Path,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    opener: Any = None,
    sleep: Callable[[float], None],
) -> int:
    """Custody and parse one page; a full page never asserts historical completeness."""
    authority = configuration.authority
    if not authority.enabled or current_authority() != authority:
        raise ValueError("GitHub canary authority changed")
    required = {GitHubCapabilityV1.ISSUES, GitHubCapabilityV1.PULL_REQUESTS}
    if not required.issubset(authority.enabled_capabilities):
        raise ValueError("GitHub work canary requires Issues and Pull requests read permissions")
    custody = TrialFileCustody(root)
    custody.bind_authority(_capture_authority(authority))
    repository = authority.allowed_repository_ids[0]
    resource = f"repository:{repository}:open_work_items:none"
    stored = custody.read_resource_pages("github", resource)
    if stored:
        if len(stored) != 1:
            raise ValueError("GitHub canary has unexpected pages")
        raw = stored[0][1]
        from fyralis.connectors import parse_closed_github_json as _closed_json

        value = _closed_json(raw)
    else:
        client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)
        raw, value = client.get(
            f"/repositories/{repository}/issues",
            {
                "state": "open",
                "sort": "updated",
                "direction": "desc",
                "per_page": configuration.page_size,
                "page": 1,
            },
        )
        items = _array(value, "canary work page")
        if len(items) > configuration.page_size:
            raise ValueError("GitHub canary exceeded the item bound")
        if current_authority() != authority:
            raise ValueError("GitHub canary authority changed")
        custody.commit_page(
            source_type="github",
            resource_id=resource,
            cursor_before=None,
            cursor_after="2",
            complete=False,
            raw_response=raw,
        )
    items = _array(value, "canary work page")
    if len(items) > configuration.page_size:
        raise ValueError("GitHub canary exceeded the item bound")
    for item in items:
        _work_record(
            _object(item, "canary work item"), repository, GitHubCollectionV1.OPEN_WORK_ITEMS, None
        )
    if current_authority() != authority:
        raise ValueError("GitHub canary authority changed")
    return len(items)


__all__ = ["capture_github_onboarding_canary_v1"]
