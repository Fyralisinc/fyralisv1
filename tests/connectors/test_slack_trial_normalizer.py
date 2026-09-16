from pydantic import SecretStr

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import TrialFileCustody, TrialObservationSpool
from fyralis.connectors.slack import SlackClientV1, normalize_slack_capture_v1
from tests.support.connectors_slack_trial_acquisition import config, fixture
from tests.support.connectors_source_http import mock_source


def test_slack_capture_normalizes_messages_and_deduplicates_thread_parent(tmp_path) -> None:
    responses = [
        (200, {}, fixture("auth.json")),
        (200, {}, fixture("channels_page_1.json")),
        (200, {}, fixture("channels_page_2.json")),
        (200, {}, fixture("history_page_1.json")),
        (200, {}, fixture("history_page_2.json")),
        (200, {}, fixture("replies.json")),
    ]
    capture = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, _):
        configuration = config(base_url)
        SlackClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=lambda _: None,
        ).capture(capture)

    spool = TrialObservationSpool(tmp_path / "spool", capture.verify_sealed())
    summary = normalize_slack_capture_v1(capture, configuration, spool)
    manifest = spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    observations = spool.read_verified()

    assert summary.staged == 4  # three history messages plus one reply; parent is not duplicated
    assert manifest.record_count == 4
    assert {item.container_claim.reference_value for item in observations} == {"C-ALLOWED"}
    assert {item.container_claim.display_name for item in observations} == {"project-caf\u00e9"}
    assert any(item.payload.thread_timestamp == "1704067201.000000" for item in observations)
    assert all(item.source_created_at.tzinfo is not None for item in observations)
