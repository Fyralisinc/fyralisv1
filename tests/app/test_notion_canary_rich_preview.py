"""Bounded disabled rich previews are honest about partial values and unverified files."""

import json

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app import source_onboarding_notion_canary as canary
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_slack_notion_native import (
    SlackNotionNativeOnboardingOperationsV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.evidence import EntitlementCapability
from tests.app.test_notion_managed_onboarding_sample import ME, blocks, config, metadata, responses
from tests.app.test_source_onboarding_notion_canary import config as legacy_config
from tests.app.test_source_onboarding_notion_canary import payloads
from tests.connectors.test_source_http import mock_source

SIGNED = "https://prod-files-secure.s3.us-west-2.amazonaws.com/private?X-Amz-Signature=NEVER-EXPOSE"


def hosted_file(*, source="file"):
    return {
        "id": "hosted-block",
        "type": "file",
        "has_children": False,
        "file": {
            "type": source,
            "name": "sample.txt",
            source: {"url": SIGNED},
            "caption": [{"plain_text": "Actual caption"}],
        },
    }


def rich_row(*, unsupported=False):
    row = metadata("row-a", {"type": "data_source_id", "data_source_id": "ds-0"})
    title = row["properties"].pop("Name")
    row["properties"] = {
        "A Formula": {
            "id": "f",
            "type": "formula",
            "formula": {"type": "unsupported", "unsupported": {}}
            if unsupported
            else {"type": "number", "number": 3},
        },
        "B Relation": {
            "id": "r",
            "type": "relation",
            "relation": [{"id": "related-page"}],
            "has_more": True,
        },
        "C Rollup": {
            "id": "u",
            "type": "rollup",
            "rollup": {"type": "number", "number": 7, "function": "sum"},
        },
        "Z Title": title,
    }
    return row


def schema():
    return {
        "object": "data_source",
        "id": "ds-0",
        "properties": {
            "Formula": {"id": "f", "type": "formula", "formula": {"expression": "1 + 2"}},
            "Relation": {"id": "r", "type": "relation", "relation": {}},
            "Rollup": {"id": "u", "type": "rollup", "rollup": {}},
            "Title": {"id": "title", "type": "title", "title": {}},
        },
    }


def previews(monkeypatch):
    seen = []
    original = canary.normalize_notion_document_v1

    def validate(document):
        seen.append(document)
        return original(document)

    monkeypatch.setattr(canary, "normalize_notion_document_v1", validate)
    return seen


@pytest.mark.parametrize("limit", [2, 3])
def test_actual_native_rich_canary_corrects_unsupported_result_without_new_requests(
    tmp_path, monkeypatch, limit
):
    seen = previews(monkeypatch)
    bad = [ME, schema(), blocks([rich_row(unsupported=True)])]
    good = [ME, schema(), blocks([rich_row()]), blocks([hosted_file()])]
    with mock_source(responses(bad + good)) as (origin, requests):
        configuration = config(origin, scopes={"data_source:ds-0"})
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, configuration)
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("synthetic"),
            activation_directory=tmp_path / "active",
        )
        with pytest.raises(canary.NotionCanaryCoverageError) as failed:
            operations.run_bounded_canary("notion", disabled, limit)
        assert failed.value.issue.provider_type == "formula"
        assert not configuration.enabled and not seen
        prior = tuple(
            disabled.parent.glob(f"notion-canary-g{configuration.installation_generation}-*")
        )
        assert len(prior) == 1 and not TrialFileCustody(prior[0]).is_sealed()
        assert operations.run_bounded_canary("notion", disabled, limit) == 1
        review = canary.validate_notion_canary_review_v2(disabled, configuration, expected_count=1)
        assert review.previewed_property_kinds == (
            ("formula", "relation") if limit == 2 else ("formula", "relation", "rollup")
        )
        assert review.omitted_property_kinds == (("rollup", "title") if limit == 2 else ("title",))
        assert review.partial_inline_reference_kinds == (
            ("relation",) if limit == 2 else ("relation", "rollup")
        )
        assert review.hosted_file_metadata_count == 1 and review.file_bytes_verified is False
        assert review.sampled_row_count == review.rendered_body_block_count == 1
        assert review.full_capture is False and review.partial_properties is True
        assert len(requests) == 7 and all("X-Amz" not in path for path, _ in requests)
        assert all("related-page" not in path for path, _ in requests)
        preview = seen[0]
        assert preview.entitlement.capability is EntitlementCapability.UNAVAILABLE
        text = "\n".join(block.text for block in preview.blocks)
        assert '"number":3' in text and '"reference_value":"related-page"' in text
        if limit == 3:
            assert '"C Rollup"' in text and '"value":7' in text
        else:
            assert '"C Rollup"' not in text
        assert "Actual caption" in text and preview.blocks[-1].native_block_id == "hosted-block"
        assert dict(preview.blocks[-1].attributes)["notion_file_bytes"] == "not_verified"
        assert "NEVER-EXPOSE" not in text and "X-Amz" not in text
        assert "bytes not verified" in text
        assert any("No file bytes" in message for message in review.preview_limits)
        assert any(
            "Linked pages were not read or authorized" in message
            for message in review.preview_limits
        )
        # Reopen protected review, not a fabricated full capture or attachment inventory.
        assert canary.validate_notion_canary_review_v2(disabled, configuration) == review
        assert (
            not configuration.enabled
            and not (tmp_path / "active" / "notion-installation.json").exists()
        )


def test_inline_array_rollup_is_explicitly_omitted_without_unvalidated_dump(tmp_path, monkeypatch):
    seen = previews(monkeypatch)
    row = metadata("row-a", {"type": "data_source_id", "data_source_id": "ds-0"})
    row["properties"]["Computed"] = {
        "id": "u",
        "type": "rollup",
        "rollup": {
            "type": "array",
            "function": "show_original",
            "array": [{"type": "url", "url": SIGNED}],
        },
    }
    with mock_source(responses([ME, schema(), blocks([row]), blocks()])) as (origin, requests):
        configuration = config(origin, scopes={"data_source:ds-0"})
        review = canary.capture_notion_onboarding_canary_v2(
            configuration=configuration,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            root=tmp_path / "sample",
            current_configuration=lambda: configuration,
            item_limit=2,
        )
        assert review.omitted_property_kinds == ("rollup",)
        assert review.previewed_property_kinds == ("title",)
        assert any(
            "rollup" in message and "not qualified" in message for message in review.preview_limits
        )
        assert "NEVER-EXPOSE" not in "".join(block.text for block in seen[0].blocks)
        assert len(requests) == 4


@pytest.mark.parametrize("fault", ["button-column", "external-file", "malformed-formula"])
def test_unsupported_and_malformed_controls_never_seal_rich_sample(tmp_path, fault):
    declarations = schema()
    row = rich_row()
    if fault == "button-column":
        declarations["properties"]["Button"] = {"id": "button", "type": "button", "button": {}}
        values = [ME, declarations]
    else:
        if fault == "malformed-formula":
            row["properties"]["A Formula"]["formula"] = {"type": "number", "number": "bad"}
        values = [ME, declarations, blocks([row])]
        if fault == "external-file":
            values.append(blocks([hosted_file(source="external")]))
    with mock_source(responses(values)) as (origin, requests):
        configuration = config(origin, scopes={"data_source:ds-0"})
        root = tmp_path / "sample"
        expected = canary.NotionCanaryCoverageError if fault != "malformed-formula" else ValueError
        with pytest.raises(expected):
            canary.capture_notion_onboarding_canary_v2(
                configuration=configuration,
                credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                root=root,
                current_configuration=lambda: configuration,
                item_limit=3,
            )
        assert not TrialFileCustody(root).is_sealed()
        assert len(requests) == len(values)


def test_legacy_hosted_file_preview_retains_three_operations_and_no_bytes(tmp_path, monkeypatch):
    seen = previews(monkeypatch)
    values = payloads()
    values[2]["results"] = [hosted_file()]
    with mock_source(responses(values)) as (origin, requests):
        configuration = legacy_config(origin)
        assert (
            canary.capture_notion_onboarding_canary_v1(
                configuration=configuration,
                credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                root=tmp_path / "sample",
                current_configuration=lambda: configuration,
                item_limit=1,
            )
            == 1
        )
        assert len(requests) == 3
        assert "NEVER-EXPOSE" not in "".join(block.text for block in seen[0].blocks)
        assert "bytes not verified" in seen[0].blocks[0].text


def test_rich_review_metadata_is_finite_and_old_review_defaults_are_safe(tmp_path):
    with mock_source(
        responses(
            [
                ME,
                schema(),
                blocks(),
            ]
        )
    ) as (origin, _):
        configuration = config(origin, scopes={"data_source:ds-0"})
        review = canary.capture_notion_onboarding_canary_v2(
            configuration=configuration,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            root=tmp_path / "sample",
            current_configuration=lambda: configuration,
            item_limit=2,
        )
    raw = review.model_dump(mode="json")
    for field, value in (
        ("previewed_property_kinds", ["<unsafe>"]),
        ("file_bytes_verified", True),
        ("hosted_file_metadata_count", 1),
    ):
        with pytest.raises(ValidationError):
            canary.NotionCanaryReviewV2.model_validate_json(json.dumps({**raw, field: value}))
    for field in (
        "previewed_property_kinds",
        "omitted_property_kinds",
        "partial_inline_reference_kinds",
        "hosted_file_metadata_count",
        "file_bytes_verified",
    ):
        raw.pop(field)
    restored = canary.NotionCanaryReviewV2.model_validate_json(json.dumps(raw))
    assert restored.file_bytes_verified is False and restored.hosted_file_metadata_count == 0
    assert restored.full_capture is False and restored.partial_properties is True


@pytest.mark.parametrize("empty", [False, True])
def test_file_column_correction_previews_only_safe_observations_with_existing_budget(
    tmp_path, monkeypatch, empty
):
    seen = previews(monkeypatch)
    declarations = {
        "object": "data_source",
        "id": "ds-0",
        "properties": {"Files": {"id": "files-id", "type": "files", "files": {}}},
    }

    def row(values):
        value = metadata("row-a", {"type": "data_source_id", "data_source_id": "ds-0"})
        value["properties"] = {"Files": {"id": "files-id", "type": "files", "files": values}}
        return value

    invalid = [{"name": "private.pdf", "type": "file", "file": {"url": "file:///private"}}]
    files = (
        []
        if empty
        else [
            {"name": "sample.pdf", "type": "file", "file": {"url": SIGNED}},
            {
                "name": "external.txt",
                "type": "external",
                "external": {"url": "https://external.invalid/file?token=NEVER-EXPOSE"},
            },
            {"name": "upload.txt", "type": "file_upload", "file_upload": {"id": "upload-a"}},
        ]
    )
    values = [
        ME,
        declarations,
        blocks([row(invalid)]),
        ME,
        declarations,
        blocks([row(files)]),
        blocks(),
    ]
    with mock_source(responses(values)) as (origin, requests):
        configuration = config(origin, scopes={"data_source:ds-0"})
        disabled = tmp_path / "disabled" / "notion-installation.json"
        write_private_contract(disabled, configuration)
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=lambda _: SecretStr("synthetic"),
            activation_directory=tmp_path / "active",
        )
        with pytest.raises(TrialOnboardingError) as rejected:
            operations.run_bounded_canary("notion", disabled, 2)
        assert isinstance(rejected.value.__cause__, ValueError)
        assert "files URL" in str(rejected.value.__cause__)
        assert not seen
        assert operations.run_bounded_canary("notion", disabled, 2) == 1
        review = canary.validate_notion_canary_review_v2(disabled, configuration, expected_count=1)
        assert review.previewed_property_kinds == ("files",)
        assert review.file_bytes_verified is False
        assert any("not stable file identities" in value for value in review.preview_limits)
        text = "\n".join(block.text for block in seen[0].blocks)
        assert all(secret not in text for secret in ("NEVER-EXPOSE", "X-Amz", "external.invalid"))
        if empty:
            assert '"references":[]' in text
        else:
            assert "sample.pdf" in text and "observation_locator_not_file_identity" in text
            assert '"byte_custody":"not_performed"' in text
        assert len(requests) == 7
        assert not configuration.enabled
