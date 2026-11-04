from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors.mcp.runtime import (
    McpCyclePlanV1,
    McpLanePolicyV1,
    McpSourceV1,
    mcp_cycle_id_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
PositiveInteger = Annotated[int, Field(ge=1)]


class McpLanePurposeV1(StrEnum):
    SOURCE_REFRESH = "source_refresh"
    CHILD_REFRESH = "child_refresh"
    COMPLETE_RECONCILIATION = "complete_reconciliation"
    DISCOVERY_RECONCILIATION = "discovery_reconciliation"
    ASYNC_TASK_COMPLETION = "async_task_completion"


class McpSourceLaneV1(Contract):
    """One source-owned lane and its role in source convergence."""

    policy: McpLanePolicyV1
    purpose: McpLanePurposeV1
    scope_statement: NonBlank
    refreshes_source: bool
    reconciliation: bool
    full_accounting: bool

    @model_validator(mode="after")
    def purpose_matches_lifecycle(self) -> McpSourceLaneV1:
        if self.purpose is McpLanePurposeV1.ASYNC_TASK_COMPLETION and (
            self.refreshes_source or self.reconciliation or self.full_accounting
        ):
            raise ValueError("asynchronous task polling is not source refresh or reconciliation")
        if self.reconciliation and (not self.refreshes_source or not self.full_accounting):
            raise ValueError("reconciliation lanes must refresh and terminally account for scope")
        return self


class McpSourcePolicyV1(Contract):
    """Provider-visible completeness and scheduling policy for one MCP source."""

    source: McpSourceV1
    root_semantics: NonBlank
    completeness_statement: NonBlank
    gap_statements: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    absence_is_deletion: Literal[False] = False
    lanes: Annotated[tuple[McpSourceLaneV1, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def named_values_are_unique(self) -> McpSourcePolicyV1:
        names = tuple(lane.policy.lane for lane in self.lanes)
        if len(names) != len(set(names)):
            raise ValueError("MCP source lane names must be unique")
        if len(self.gap_statements) != len(set(self.gap_statements)):
            raise ValueError("MCP source gap statements must be unique")
        return self

    def lane(self, name: str) -> McpSourceLaneV1:
        for lane in self.lanes:
            if lane.policy.lane == name:
                return lane
        raise ValueError(f"unknown MCP lane {name!r} for {self.source.value}")


def _cadence(
    lane: str,
    *,
    changed: timedelta,
    stable: timedelta,
    incomplete: timedelta = timedelta(minutes=1),
    max_retry_after: timedelta = timedelta(minutes=15),
    retry_limit: int = 8,
) -> McpLanePolicyV1:
    return McpLanePolicyV1(
        lane=lane,
        changed_interval=changed,
        stable_interval=stable,
        incomplete_interval=incomplete,
        max_retry_after=max_retry_after,
        retry_limit=retry_limit,
    )


def _lane(
    policy: McpLanePolicyV1,
    purpose: McpLanePurposeV1,
    statement: str,
    *,
    refreshes_source: bool = True,
    reconciliation: bool = False,
    full_accounting: bool = False,
) -> McpSourceLaneV1:
    return McpSourceLaneV1(
        policy=policy,
        purpose=purpose,
        scope_statement=statement,
        refreshes_source=refreshes_source,
        reconciliation=reconciliation,
        full_accounting=full_accounting,
    )


_POLICIES: dict[McpSourceV1, McpSourcePolicyV1] = {
    McpSourceV1.JIRA: McpSourcePolicyV1(
        source=McpSourceV1.JIRA,
        root_semantics=(
            "Every selected Jira Project is a root; issue inventory, comments and changelogs are "
            "exhausted only inside those Projects."
        ),
        completeness_statement=(
            "Complete means every terminal page and known child of every selected Project is "
            "accounted for within the Jira MCP surface."
        ),
        gap_statements=(
            "Jira MCP exposes neither webhooks nor a durable provider change cursor.",
            "An inaccessible or absent issue may be deleted, permission-narrowed, secured, moved, "
            "or outside selected Projects; absence is not deletion.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "fast_overlap", changed=timedelta(minutes=5), stable=timedelta(minutes=15)
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Exhaust an updated-time overlap and hydrate every changed issue and child.",
            ),
            _lane(
                _cadence(
                    "rolling_child_refresh", changed=timedelta(days=1), stable=timedelta(days=7)
                ),
                McpLanePurposeV1.CHILD_REFRESH,
                "Sweep active children daily and stable closed-issue children at least weekly.",
            ),
            _lane(
                _cadence(
                    "complete_reconciliation",
                    changed=timedelta(hours=12),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Exhaust selected-Project issue and child inventories from contiguous page chains.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.NOTION: McpSourcePolicyV1(
        source=McpSourceV1.NOTION,
        root_semantics=(
            "The qualified known/configured roots manifest, admitted categories and recursively "
            "disclosed children are followed to cursor or fixed-point terminal states."
        ),
        completeness_statement=(
            "Complete means every accessible page of every qualified root/category is terminally "
            "accounted for, not that the workspace is globally inventoried."
        ),
        gap_statements=(
            "Search and known/configured roots cannot prove complete Notion workspace inventory.",
            "Version history is bounded by plan retention and edit access; unavailable history is "
            "an explicit gap.",
            "Inaccessible backlinks, capped groups/recent pages and unsupported categories remain "
            "explicitly incomplete; absence is not deletion.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "root_fixed_point_refresh",
                    changed=timedelta(minutes=5),
                    stable=timedelta(minutes=30),
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Refresh known roots and recursively follow every newly disclosed child.",
            ),
            _lane(
                _cadence(
                    "bounded_history_refresh",
                    changed=timedelta(hours=1),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.CHILD_REFRESH,
                "Refresh each accessible retained history window and report its earliest boundary.",
            ),
            _lane(
                _cadence(
                    "complete_reconciliation",
                    changed=timedelta(hours=6),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Re-run every qualified root and category to cursor/fixed-point completion.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.GITHUB: McpSourcePolicyV1(
        source=McpSourceV1.GITHUB,
        root_semantics=(
            "Each selected repository root includes complete open work, bounded closed history, "
            "all admitted child conversations and current code snapshots."
        ),
        completeness_statement=(
            "Complete means all open items plus the configured closed-history window, child "
            "fan-out and current selected code heads are terminally accounted for."
        ),
        gap_statements=(
            "Closed work before the configured history boundary is outside admitted MCP history.",
            "Polling absence has no deletion meaning; exact deletion lifecycle is unsupported.",
            "Current code snapshots do not establish unavailable historical repository contents.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "open_and_incremental_refresh",
                    changed=timedelta(minutes=2),
                    stable=timedelta(minutes=10),
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Reread all open work and overlap closed work since the last capture boundary.",
            ),
            _lane(
                _cadence(
                    "current_code_refresh",
                    changed=timedelta(minutes=10),
                    stable=timedelta(hours=1),
                ),
                McpLanePurposeV1.CHILD_REFRESH,
                "Refresh exact default and admitted pull-request head snapshots when heads change.",
            ),
            _lane(
                _cadence(
                    "complete_reconciliation",
                    changed=timedelta(hours=6),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Exhaust open inventory, bounded closed history and every admitted child resource.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.SLACK: McpSourcePolicyV1(
        source=McpSourceV1.SLACK,
        root_semantics=(
            "Every admitted channel root includes its accessible retained history and every "
            "disclosed thread root/reply within qualified MCP limits."
        ),
        completeness_statement=(
            "Complete means every accessible admitted channel-history page and disclosed thread is "
            "terminally captured at the observation time."
        ),
        gap_statements=(
            "Workspace retention and qualified MCP pagination bound the available Slack history.",
            "Reliable edit/delete/file-byte lifecycle parity is unsupported by MCP polling.",
            "A message absent from channel or thread reads is not deletion evidence.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "active_thread_refresh",
                    changed=timedelta(seconds=75),
                    stable=timedelta(minutes=5),
                    incomplete=timedelta(seconds=75),
                    max_retry_after=timedelta(minutes=10),
                ),
                McpLanePurposeV1.CHILD_REFRESH,
                "Prioritize active admitted channels and threads under the 48-call/minute budget.",
            ),
            _lane(
                _cadence(
                    "complete_channel_reconciliation",
                    changed=timedelta(hours=6),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Exhaust all admitted channel histories and every disclosed thread.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.AWS: McpSourcePolicyV1(
        source=McpSourceV1.AWS,
        root_semantics=(
            "Every configured profile/account and every enabled region is a collector root; each "
            "source-owned collector emits a current point-in-time snapshot."
        ),
        completeness_statement=(
            "Complete means every expected collector operation for every configured account/region "
            "is observed, excluded, inaccessible, capped or unsupported for that snapshot cycle."
        ),
        gap_statements=(
            "IAM denial, unsupported services and provider pagination caps remain explicit gaps.",
            "Collector snapshots are current observations; resource absence is not deletion.",
            "AWS asynchronous task completion polling does not refresh source state.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "task_completion_poll",
                    changed=timedelta(seconds=2),
                    stable=timedelta(seconds=30),
                    incomplete=timedelta(seconds=2),
                    max_retry_after=timedelta(minutes=1),
                    retry_limit=20,
                ),
                McpLanePurposeV1.ASYNC_TASK_COMPLETION,
                "Poll an already-started run_script task to its terminal result, at most 20 times.",
                refreshes_source=False,
            ),
            _lane(
                _cadence(
                    "collector_snapshot_refresh",
                    changed=timedelta(minutes=15),
                    stable=timedelta(hours=6),
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Run fixed current-state collectors across every configured account and region.",
            ),
            _lane(
                _cadence(
                    "complete_reconciliation",
                    changed=timedelta(hours=6),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Repeat every expected collector and reconcile its API-call audit terminally.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.FIGMA: McpSourcePolicyV1(
        source=McpSourceV1.FIGMA,
        root_semantics=(
            "Every configured known Design or FigJam file is a root; Design pages/top-level "
            "children and whole FigJam files are traversed without workspace inventory claims."
        ),
        completeness_statement=(
            "Complete means every configured known root and disclosed admitted child is terminally "
            "accounted for in its current snapshot."
        ),
        gap_statements=(
            "Figma MCP cannot prove workspace inventory completeness beyond configured known "
            "roots.",
            "Binary assets, temporary asset downloads and version history are unsupported gaps.",
            "A configured root absent or inaccessible on refresh is not deletion or permission-"
            "revocation proof.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "known_root_refresh",
                    changed=timedelta(minutes=10),
                    stable=timedelta(hours=1),
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Refresh current snapshots of changed configured Design and FigJam roots.",
            ),
            _lane(
                _cadence(
                    "complete_known_root_reconciliation",
                    changed=timedelta(hours=6),
                    stable=timedelta(days=1),
                ),
                McpLanePurposeV1.COMPLETE_RECONCILIATION,
                "Retraverse every configured root and every currently disclosed admitted child.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
    McpSourceV1.MIRO: McpSourcePolicyV1(
        source=McpSourceV1.MIRO,
        root_semantics=(
            "One configured team is the root; spaces, recursive sections and queryless search "
            "discover current boards, which are refreshed through admitted read surfaces."
        ),
        completeness_statement=(
            "Complete means every board disclosed by the exhausted admitted discovery surfaces is "
            "observed, excluded or inaccessible, not that team inventory is provider-certified."
        ),
        gap_statements=(
            "Inaccessible or unsearchable boards remain explicit gaps outside the visible set.",
            "Miro discovery exhaustion is not provider-certified team inventory completeness.",
            "Latest Update history is unsupported and board absence is not deletion evidence.",
        ),
        lanes=(
            _lane(
                _cadence(
                    "board_refresh", changed=timedelta(minutes=5), stable=timedelta(minutes=30)
                ),
                McpLanePurposeV1.SOURCE_REFRESH,
                "Refresh current admitted reads for discovered accessible boards.",
            ),
            _lane(
                _cadence("full_rediscovery", changed=timedelta(hours=6), stable=timedelta(days=1)),
                McpLanePurposeV1.DISCOVERY_RECONCILIATION,
                "Exhaust spaces, recursive sections and queryless search, then refresh every "
                "board.",
                reconciliation=True,
                full_accounting=True,
            ),
        ),
    ),
}


def mcp_source_policy_v1(source: McpSourceV1) -> McpSourcePolicyV1:
    return _POLICIES[source]


def build_mcp_source_cycle_plan_v1(
    *,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    connector_installation_id: str,
    installation_generation: int,
    source: McpSourceV1,
    authority_digest: str,
    resource_roots: tuple[str, ...],
    opened_at: datetime,
    lane: str,
) -> McpCyclePlanV1:
    """Build an exact runtime cycle from source authority and its admitted roots."""

    if len(resource_roots) != len(set(resource_roots)):
        raise ValueError("MCP resource roots must be unique")
    lane_definition = mcp_source_policy_v1(source).lane(lane)
    resource_ids = tuple(sorted(resource_roots))
    cycle_id = mcp_cycle_id_v1(
        tenant_id=str(tenant_id),
        source_instance_id=str(source_instance_id),
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        source=source,
        lane=lane_definition.policy.lane,
        authority_digest=authority_digest,
        resource_ids=resource_ids,
        opened_at=opened_at,
    )
    return McpCyclePlanV1(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        source=source,
        authority_digest=authority_digest,
        cycle_id=cycle_id,
        opened_at=opened_at,
        lane_policy=lane_definition.policy,
        resource_ids=resource_ids,
        reconciliation=lane_definition.reconciliation,
    )
