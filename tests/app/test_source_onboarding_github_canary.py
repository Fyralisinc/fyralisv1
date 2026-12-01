from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_github_canary import capture_github_onboarding_canary_v1
from fyralis.connectors.github import GitHubCloudAcquisitionConfigV1, GitHubRuntimeCredentialV1
from fyralis.connectors.runtime import TrialFileCustody
from tests.app.test_source_onboarding_github_runtime import (
    _authority,
    _config,
    _Opener,
    _work_page,
)


def test_full_page_canary_custodies_work_without_asserting_history_complete(tmp_path: Path) -> None:
    config = _config(tmp_path)
    authority = _authority().model_copy(update={"enabled": True})
    opener = _Opener([_work_page()])
    root = tmp_path / "canary"

    def capture() -> int:
        return capture_github_onboarding_canary_v1(
            configuration=GitHubCloudAcquisitionConfigV1(
                authority=authority,
                http_limits=config.http_limits,
                page_size=1,
                max_pages=1,
                max_resources=1,
                max_requests=1,
            ),
            credential=GitHubRuntimeCredentialV1(secret=SecretStr("token")),
            root=root,
            current_authority=lambda: authority,
            opener=opener,
            sleep=lambda _: None,
        )

    assert capture() == 1
    pages = TrialFileCustody(root).read_resource_pages(
        "github", "repository:501:open_work_items:none"
    )
    assert len(pages) == 1
    assert pages[0][1] == _work_page()
    assert pages[0][0].complete is False
    assert capture() == 1
    assert len(opener.requests) == 1


def test_malformed_work_is_custodied_but_cannot_pass_canary(tmp_path: Path) -> None:
    config = _config(tmp_path)
    authority = _authority().model_copy(update={"enabled": True})
    with pytest.raises(ValueError):
        capture_github_onboarding_canary_v1(
            configuration=GitHubCloudAcquisitionConfigV1(
                authority=authority,
                http_limits=config.http_limits,
                page_size=1,
                max_pages=1,
                max_resources=1,
                max_requests=1,
            ),
            credential=GitHubRuntimeCredentialV1(secret=SecretStr("token")),
            root=tmp_path / "canary",
            current_authority=lambda: authority,
            opener=_Opener([b'[{"id":701}]']),
            sleep=lambda _: None,
        )
    pages = TrialFileCustody(tmp_path / "canary").read_resource_pages(
        "github", "repository:501:open_work_items:none"
    )
    assert pages[0][1] == b'[{"id":701}]'
