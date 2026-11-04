from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors.mcp.runtime import McpSourceV1, mcp_cycle_id_v1
from fyralis.connectors.mcp.source_policies import (
    McpLanePurposeV1,
    build_mcp_source_cycle_plan_v1,
    mcp_source_policy_v1,
)

NOW = datetime(2026, 11, 4, 12, tzinfo=UTC)
AUTHORITY = "a" * 64


def test_every_source_has_adaptive_refresh_and_periodic_full_accounting() -> None:
    policies = {source: mcp_source_policy_v1(source) for source in McpSourceV1}

    assert set(policies) == set(McpSourceV1)
    for policy in policies.values():
        refreshes = [lane for lane in policy.lanes if lane.refreshes_source]
        full = [lane for lane in policy.lanes if lane.reconciliation]

        assert refreshes
        assert full
        assert any(lane.policy.changed_interval < lane.policy.stable_interval for lane in refreshes)
        assert all(lane.full_accounting for lane in full)
        assert policy.absence_is_deletion is False
        assert policy.gap_statements


def test_source_lanes_are_distinct_and_encode_required_semantics() -> None:
    jira = mcp_source_policy_v1(McpSourceV1.JIRA)
    assert jira.lane("fast_overlap").policy.changed_interval == timedelta(minutes=5)
    assert jira.lane("fast_overlap").policy.stable_interval == timedelta(minutes=15)
    assert jira.lane("rolling_child_refresh").policy.changed_interval == timedelta(days=1)
    assert jira.lane("rolling_child_refresh").policy.stable_interval == timedelta(days=7)
    assert jira.lane("complete_reconciliation").reconciliation

    notion = mcp_source_policy_v1(McpSourceV1.NOTION)
    assert "known/configured roots" in notion.root_semantics
    assert any("retention" in gap for gap in notion.gap_statements)

    github = mcp_source_policy_v1(McpSourceV1.GITHUB)
    assert "bounded closed history" in github.root_semantics
    assert github.lane("open_and_incremental_refresh").policy.changed_interval == timedelta(
        minutes=2
    )
    assert github.lane("current_code_refresh").purpose is McpLanePurposeV1.CHILD_REFRESH

    slack = mcp_source_policy_v1(McpSourceV1.SLACK)
    assert slack.lane("active_thread_refresh").policy.changed_interval == timedelta(seconds=75)
    assert slack.lane("complete_channel_reconciliation").reconciliation
    assert any("edit/delete/file" in gap for gap in slack.gap_statements)

    figma = mcp_source_policy_v1(McpSourceV1.FIGMA)
    assert "configured known" in figma.root_semantics
    assert any("workspace inventory" in gap for gap in figma.gap_statements)

    miro = mcp_source_policy_v1(McpSourceV1.MIRO)
    assert miro.lane("full_rediscovery").purpose is McpLanePurposeV1.DISCOVERY_RECONCILIATION
    assert any("unsearchable" in gap for gap in miro.gap_statements)


def test_aws_task_polling_is_not_a_source_refresh_cadence() -> None:
    aws = mcp_source_policy_v1(McpSourceV1.AWS)
    task_poll = aws.lane("task_completion_poll")
    refresh = aws.lane("collector_snapshot_refresh")

    assert task_poll.purpose is McpLanePurposeV1.ASYNC_TASK_COMPLETION
    assert task_poll.refreshes_source is False
    assert task_poll.reconciliation is False
    assert refresh.refreshes_source is True
    assert task_poll.policy.changed_interval == timedelta(seconds=2)
    assert refresh.policy.changed_interval == timedelta(minutes=15)
    assert any("absence" in gap and "deletion" in gap for gap in aws.gap_statements)


def test_plan_builder_sorts_roots_and_derives_exact_identity() -> None:
    plan = build_mcp_source_cycle_plan_v1(
        tenant_id="tenant-a",
        source_instance_id="github:tenant-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        source=McpSourceV1.GITHUB,
        authority_digest=AUTHORITY,
        resource_roots=("repository/zeta", "repository/alpha"),
        opened_at=NOW,
        lane="complete_reconciliation",
    )

    assert plan.resource_ids == ("repository/alpha", "repository/zeta")
    assert plan.reconciliation is True
    assert plan.cycle_id == mcp_cycle_id_v1(
        tenant_id="tenant-a",
        source_instance_id="github:tenant-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        source=McpSourceV1.GITHUB,
        lane="complete_reconciliation",
        authority_digest=AUTHORITY,
        resource_ids=plan.resource_ids,
        opened_at=NOW,
    )

    assert plan == build_mcp_source_cycle_plan_v1(
        tenant_id="tenant-a",
        source_instance_id="github:tenant-a",
        connector_installation_id="installation-a",
        installation_generation=3,
        source=McpSourceV1.GITHUB,
        authority_digest=AUTHORITY,
        resource_roots=("repository/alpha", "repository/zeta"),
        opened_at=NOW,
        lane="complete_reconciliation",
    )


def test_plan_builder_rejects_unknown_lane_and_duplicate_roots() -> None:
    common = {
        "tenant_id": "tenant-a",
        "source_instance_id": "miro:tenant-a",
        "connector_installation_id": "installation-a",
        "installation_generation": 1,
        "source": McpSourceV1.MIRO,
        "authority_digest": AUTHORITY,
        "opened_at": NOW,
    }
    with pytest.raises(ValueError, match="unknown MCP lane"):
        build_mcp_source_cycle_plan_v1(**common, resource_roots=("team/team-a",), lane="not-a-lane")
    with pytest.raises(ValueError, match="unique"):
        build_mcp_source_cycle_plan_v1(
            **common,
            resource_roots=("team/team-a", "team/team-a"),
            lane="board_refresh",
        )
