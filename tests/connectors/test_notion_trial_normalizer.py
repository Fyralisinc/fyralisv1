from pydantic import SecretStr

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionClientV1,
    NotionTrialLimitsV1,
    normalize_notion_capture_v1,
)
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from tests.support.connectors_notion_trial_acquisition import config, fixture
from tests.support.connectors_source_http import mock_source


def test_notion_capture_normalizes_recursive_blocks_into_one_document_observation(tmp_path) -> None:
    responses = [
        (200, {}, fixture("me.json")),
        (
            200,
            {},
            fixture("page.json").replace(
                b"2026-09-01T00:00:00.000Z", b"2026-09-01T05:45:00.000+05:45"
            ),
        ),
        (200, {}, fixture("blocks_page_1.json")),
        (200, {}, fixture("blocks_page_2.json")),
        (200, {}, fixture("nested_blocks.json")),
    ]
    capture = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, _):
        configuration = config(base_url)
        NotionClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=lambda _: None,
        ).capture(capture)

    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    summary = normalize_notion_capture_v1(capture, configuration, spool)
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    observations = spool.read_verified()

    assert summary.staged == 1
    assert len(observations) == 1
    document = observations[0]
    assert document.provider_item_id == "page-root"
    assert document.provider_revision_id == "2026-09-01T00:00:00.000000+00:00"
    assert document.container_claim.reference_namespace == "notion.page.id"
    assert [block.text for block in document.payload.blocks] == [
        "Hello caf\u00e9",
        "Details",
        "Nested one",
        "Nested two",
    ]
    assert document.payload.blocks[2].parent_block_id == "block-child"


def test_notion_normalization_stops_at_the_configured_page_character_bound(tmp_path) -> None:
    responses = [
        (200, {}, fixture("me.json")),
        (200, {}, fixture("page.json")),
        (200, {}, fixture("blocks_page_1.json")),
        (200, {}, fixture("blocks_page_2.json")),
        (200, {}, fixture("nested_blocks.json")),
    ]
    capture = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, _):
        configuration = config(
            base_url,
            limits=NotionTrialLimitsV1(max_characters_per_page=8),
        )
        NotionClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=lambda _: None,
        ).capture(capture)

    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    summary = normalize_notion_capture_v1(capture, configuration, spool)
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    document = spool.read_verified()[0]

    assert [block.text for block in document.payload.blocks] == ["Hello ca"]
    assert summary.truncation_reasons == ("page_character_bound:1",)
