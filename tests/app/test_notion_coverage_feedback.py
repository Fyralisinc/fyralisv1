"""Known bounded feedback never becomes a compatibility claim or arbitrary error disclosure."""

import html

import pytest

from fyralis.app.notion_coverage_state import NotionCoverageSummaryV1
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_notion_canary import (
    NotionCanaryCoverageError,
    NotionCanaryReviewV2,
)
from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from fyralis.connectors.notion.coverage import NotionCoverageIssueV1
from tests.app.test_source_onboarding_slack_notion_http import StubService


def app_with_summary(summary, *, review=None):
    service = StubService()
    bridge = SlackNotionSourceOnboardingBridgeV1(
        service,
        installation_generation=7,
        canary_item_limit=2,
        slack_secret_reference=SourceSecretReferenceV1(secret_id="secret://fixture/slack"),
        notion_secret_reference=SourceSecretReferenceV1(secret_id="secret://fixture/notion"),
        run_bounded_canary=lambda *_: 1,
        activate_installation=lambda *_: None,
    )
    bridge.complete_oauth("notion", installation_generation=7, state="state", code="code")
    bridge.verify_authority("notion", installation_generation=7)
    bridge.save_notion_selection(
        installation_generation=7, page_ids=frozenset({"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"})
    )
    bridge.run_canary("notion", installation_generation=7)
    bridge.mark_ready("notion", installation_generation=7)
    bridge.activate("notion", installation_generation=7)
    return SlackNotionSourceOnboardingHttpApp(
        bridge,
        provider="notion",
        installation_generation=7,
        notion_current_coverage=lambda: (summary, {"data_source/table-a": "Tasks <private>"}),
        notion_canary_review=lambda: review,
    )


def test_canary_limits_render_from_verified_review_without_full_capture_claim():
    review = NotionCanaryReviewV2(
        tenant_id="tenant-fixture",
        connector_installation_id="notion-fixture",
        installation_generation=7,
        configuration_digest="a" * 64,
        capture_root="/private/notion-preview",
        capture_digest="b" * 64,
        item_limit=2,
        selected_count=1,
        sampled_scope_ids=("data_source:table-a",),
        sampled_work_count=1,
        sampled_row_count=1,
        sampled_page_block_count=0,
        rendered_body_block_count=1,
        captured_body_block_count=1,
        metadata_only_row_count=0,
        empty_data_source_ids=(),
        previewed_property_kinds=("formula", "relation"),
        omitted_property_kinds=("rollup",),
        partial_inline_reference_kinds=("relation",),
        hosted_file_metadata_count=1,
    )
    page = app_with_summary(None, review=review).handle(
        "GET", "/", {}, b"", csrf_token="operator"
    )
    assert page.status == 200
    for limit in review.preview_limits:
        assert html.escape(limit).encode() in page.body
    assert b"full property/block capture are not qualified" in page.body
    assert b"/private/notion-preview" not in page.body


@pytest.mark.parametrize("summary", [None, NotionCoverageSummaryV1(0, 0, 0, (), False, None)])
def test_no_coverage_observations_remain_unknown_after_activation(summary):
    page = app_with_summary(summary).handle("GET", "/", {}, b"", csrf_token="operator")
    assert page.status == 200 and b"Awaiting first complete acquisition observations" in page.body
    assert b"Compatibility is unknown" in page.body
    assert page.headers["Cache-Control"] == "no-store"


def test_live_limit_counts_names_and_fixed_bound_are_actionable_without_raw_values():
    issues = tuple(
        NotionCoverageIssueV1(
            f"data_source/table-a/page/row-{index}", "property", "formula", "DO-NOT-RENDER"
        )
        for index in range(50)
    )
    page = app_with_summary(NotionCoverageSummaryV1(60, 51, 51, issues, True, None)).handle(
        "GET", "/", {}, b"", csrf_token="operator"
    )
    assert page.status == 200 and b"Showing 50 of 51" in page.body
    assert b"51 resources" in page.body and b"Tasks &lt;private&gt;" in page.body
    assert b"DO-NOT-RENDER" not in page.body and b"dedicated supported page" in page.body
    assert b"need not be deleted" in page.body and b"Start reviewed reconnect" in page.body
    assert b"Unvisited resources, future rows" in page.body
    assert b"full company Notion compatibility" in page.body


def test_table_schema_limit_is_not_mislabeled_as_one_bad_row():
    issue = NotionCoverageIssueV1("data_source/table-a", "property", "relation", "")
    page = app_with_summary(NotionCoverageSummaryV1(1, 1, 1, (issue,), False, None)).handle(
        "GET", "/", {}, b"", csrf_token="operator"
    )
    assert b"table-schema limitation may affect every row" in page.body
    assert b"relation" in page.body


@pytest.mark.parametrize("kind", ["future_unknown_type", "secret-private-token"])
def test_canary_and_current_summary_reject_undeclared_types(kind):
    issue = NotionCoverageIssueV1("page/page-a", "property", kind, "")
    with pytest.raises(ValueError, match="descriptor"):
        NotionCanaryCoverageError(issue, display_name="Reviewed page")
    with pytest.raises(ValueError, match="declared"):
        NotionCoverageSummaryV1(1, 1, 1, (issue,), False, None)


def test_canary_typed_error_is_safe_and_remains_source_feedback():
    issue = NotionCoverageIssueV1("data_source/table-a", "property", "files", "DO-NOT-RENDER")
    error = NotionCanaryCoverageError(issue, display_name="Reviewed table")
    assert isinstance(error, TrialOnboardingError)
    assert "DO-NOT-RENDER" not in str(error)


def test_verified_uuid_row_gets_fixed_origin_provider_link_and_labels_stay_escaped():
    identifier = "153104cd-477e-809d-8dc4-ff2d96ae3090"
    issue = NotionCoverageIssueV1(f"data_source/table-a/page/{identifier}", "block", "equation", "")
    page = app_with_summary(NotionCoverageSummaryV1(1, 1, 1, (issue,), False, None)).handle(
        "GET", "/", {}, b"", csrf_token="operator"
    )
    assert b'href="https://www.notion.so/153104cd477e809d8dc4ff2d96ae3090"' in page.body
    assert b"Open affected page" in page.body and b'rel="noopener noreferrer"' in page.body
    assert b"Tasks &lt;private&gt;" in page.body
    assert (
        SlackNotionSourceOnboardingHttpApp._notion_resource_link("page/https://evil.invalid") == ""
    )
    assert SlackNotionSourceOnboardingHttpApp._notion_resource_link("page/synthetic-page") == ""
