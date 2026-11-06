# Native ingestion restoration integration closeout

- **Date:** 2026-11-06
- **Integration base:** `1447beed41f00d12212c5ed23846ac3f115e3c9d`
- **Lane B merge:** PR #15
- **Scope:** shared source-MCP retirement and cross-source native integration

## Outcome

Both native source lanes are merged. Active source acquisition no longer imports or routes through
the common MCP acquisition runtime. Source exports, CLI commands, onboarding helpers, active local
configuration, cross-source tests and the public contract snapshot now describe one native source
architecture. A regression test prevents source connectors from importing the retired package.

The cleanup is intentionally role-specific. `CodexSearchMcpServer` remains the private model
Search/code-context transport, and the approved-operation MCP bridge remains a tool transport.
Their focused tests pass. Historical database migrations, qualification fixtures, reports and
receipts remain unchanged and inert.

## Lifecycle accounting

| Category | Result |
| --- | --- |
| Added | Cross-source architecture guard; integration closeout and current-position records |
| Modified | Connector exports, Jira exports, application CLI, public contract snapshot, historical MCP runbook status |
| Superseded | Source acquisition MCP, hybrid source ownership and MCP-first source onboarding |
| Retired/deleted | Shared source MCP client/OAuth/policy/pipeline/runtime; near-live runtime; Slack/Jira MCP onboarding/runtime; source ownership registry; active source-MCP examples and obsolete tests |
| Preserved | Native connectors and later provider fixes; model Search MCP; operation-tool MCP; GitHub code graph/retrieval; Google DWD; historical migrations, fixtures, reports, receipts and reference branch |
| No change | Canonical Evidence semantics/writer, batching, Think/model policy, actor/entity resolution, unrelated product UI and production activation |

There is no compatibility flag, dual read, dual write or fallback owner to clean up later.

## Review and proof

PR #15 was based on the frozen native-restoration base, was mergeable and followed Lane B source
ownership. Its focused source closeout rerun passed 157 tests, Ruff, strict mypy and changed-file
architecture gates. The only procedural deviation was deletion of a shared Jira MCP onboarding test
inside the lane; its source bridge already failed closed, and this integration removed the matching
shared runtime rather than restoring an obsolete test.

After the merge, a focused integrated suite covering all restored source families, native Telegram/
Discord/Signal boundaries, the model Search MCP and approved-operation MCP bridge completed at 100%
with exit status zero. The complete non-PostgreSQL connector suite also completed at 100% with exit
status zero. Migration-bundle wheel reproducibility, migration lifecycle, release contract, contract
snapshot, changed-file architecture, strict affected-file mypy, Ruff, formatting and diff checks
pass. PostgreSQL-marked cases remain a separate deployed-service gate and are not reported as
passing here.

## Deliberately open gates

| Area | Current proven boundary | Open gate |
| --- | --- | --- |
| HiBob | Bounded selected-profile native custody/replay/control | Reviewed canonical/access mapping, broader lifecycle only if required, live tenant |
| Ashby | Bounded jobs native custody/replay/control | Replay-position composition, canonical/access mapping, live tenant |
| AWS | Bounded selected tagged-resource native custody/replay/control | Shared control composition, canonical/access mapping, live account/role |
| Figma | Configured file/direct-folder native custody and typed control | Replay-context composition, canonical/access mapping, live tenant |
| Miro | Selected visible-board/current-item native custody/replay/control | Shared control composition, canonical/access mapping, live tenant |
| Google Workspace | Native OAuth/provider-free DWD contracts | Administrator-controlled live DWD and deployed secret/revocation proof |
| Shared runtime | Provider-free and focused source gates | Deployed PostgreSQL/Kafka/object-store crash/recovery and operator onboarding |

Figma and Ashby raw messages do not currently carry enough replay position to construct their typed
controls in the generic raw-normalizer worker. This integration does not invent that missing context
or activate topics that cannot be consumed correctly. AWS, HiBob and Miro already have source-local
raw normalizer adapters, but their shared control topics remain inactive until the same canonical and
access review. This is an explicit semantic gate, not unfinished MCP cleanup.
