# Jira source-local native restoration — 2026-11-06

Base: `b1640ab9ea5b696a45d1ccf0bf0fa1cd510a28f7`; branch: `codex/lane-b-jira`.
This is a provider-free source-local boundary, not integrated onboarding, live,
deployment or production qualification.

## Requirement and affected-path inventory

The restoration plan requires one native owner for Jira issues, comments and
history, with exact custody before checkpoint advancement. Jira's native path
remained intact, but its public package imported the additive MCP runner. Audit
also found that native changelog acquisition never existed: the expedited trial
plan explicitly deferred changelogs. Removing MCP alone could not establish a
native history path.

| Boundary | Existing producers and consumers | Treatment |
| --- | --- | --- |
| Authority/discovery | `types.py`, `discovery.py`; native trial onboarding and authority stores under `app/` | Preserve disabled default, site/account/Project/generation fencing and runtime-only secrets |
| Native issues/comments | `client.py`, `poller.py`, `state.py`, `trial_capture.py`, `governed.py` | Preserve existing fixes, bounded REST pagination and checkpoint ownership |
| Raw custody and delivery | Native trial file custody; governed raw V3/object-store/broker handoff; normalized delivery runtime | Preserve; no second Evidence writer |
| Normalization | `normalizer.py`, `trial_normalizer.py`, captured JSON; Jira ingestion adapters and trial scripts | Preserve source semantics, deterministic identities and unrestricted null-author comments |
| Lifecycle/access | `reconciliation.py`; normalized access/item/Project controls and shared authorization projection | Preserve explicit facts; incomplete inventory and 403/404 remain insufficient deletion evidence |
| Native changelogs | New `history.py`, exported by the source-local package | Official read-only endpoint into separate raw-only custody; no invented Evidence schema |
| MCP source runtime | `mcp_ingestion.py`, `mcp_adoption.py`, source package exports and focused MCP tests | Delete modules and source-specific tests after native replacement proof |
| Shared consumers | Root connector exports, app MCP onboarding/HTTP/CLI, common MCP policies/runtime and cross-source tests | Integration-owned; exact cleanup gate below |

The native history core accepts only IDs derived from an authority-matching,
verified sealed native issue capture. Each issue is checked against its selected
Project. It verifies the current account before new reads, uses the client's
bounded HTTP/request policy, and reuses the admitted comment-page and comment-item
ceilings as history bounds. It does not increase an existing budget. Pages use
`startAt`/`maxResults`/`total`/`isLast`; exact duplicates retain one history identity
and conflicting duplicates fail. A page is committed through the existing
object -> receipt -> checkpoint boundary. Interrupted captures resume from those
durable checkpoints; sealed replay verifies every byte with no HTTP calls.

The `jira_history` manifest and typed `raw_only_no_canonical_mapping` summary
deliberately prevent these pages from entering the issue/comment normalizer.
This proves bounded selected-issue changelog custody, not reconstruction of every
historical issue revision or a durable scheduled history pipeline.

## Lifecycle accounting and integration cleanup

Added: native bounded raw-history core, source-local regression gates and this
report. Modified: source-local exports only. Superseded/deleted: Jira MCP runner,
ownership adapter and source-specific MCP ingestion/onboarding tests. Preserved:
all native clients/pollers/normalizers/reconciliation, migrations, immutable raw
fixtures, receipts, historical plans and reference branch. No schemas, migrations,
deployment configuration, dependencies, canonical semantics or model/Think paths
change.

The integration owner prohibited shared/app changes in this source commit.
`retired.py` therefore provides six **import-only** symbols needed by the existing
shared connector export block: the required-tool tuple is empty and every legacy
constructor raises before I/O. This is not a working acquisition fallback or dual
writer. Owner: Lane B integration owner. Removal gate: remove the corresponding
root export block/`__all__` entries and app consumers, then delete `retired.py`,
its package imports/exports and its focused constructor assertion before claiming
integrated MCP removal. The source package has zero MCP transport imports now.

Exact remaining shared consumers from the final producer/consumer scan:

- `src/fyralis/connectors/__init__.py`: Jira MCP tool tuple and five class exports.
- `src/fyralis/app/jira_mcp_onboarding.py`, `jira_mcp_onboarding_http.py` and
  `cli.py`: retire the MCP service/UI/command; native operator onboarding remains
  an integration gate. The retired symbols do not promise compatibility with the
  old Pydantic app DTOs or old activation flow.
- `src/fyralis/connectors/mcp/runtime.py` and `source_policies.py`: Jira enum,
  source policy and shared scheduling surfaces, owned by shared cleanup.
- `tests/connectors/test_jira_grafana_mcp_ownership.py`: imports the deleted
  Jira adoption adapter; remove during cross-source cleanup. Common
  `test_mcp_source_policies.py`, `test_mcp_near_live_runtime.py`,
  `test_mcp_ingestion_pipeline.py` and `test_mcp_oauth.py` retain Jira MCP cases.

No Jira-specific MCP script existed under `scripts/`; native Jira population,
handoff and scale-rehearsal scripts are preserved. Historical MCP documentation
remains evidence superseded by the native restoration plan. Shared journey,
decisions, TODO and learning records are intentionally untouched by this lane;
the integration owner consolidates their updates after source integration.

## Executed proof and remaining gaps

Baseline native gate before deletion: **76 passed, 1 PostgreSQL-dependent case
deselected**. Initial bounded native-history replacement gate: **14 passed**.
After deletion, the complete focused provider-free gate: **91 passed, 1
PostgreSQL-dependent case deselected**:

```sh
uv run --frozen pytest \
  tests/connectors/test_jira_acquisition_contract.py \
  tests/connectors/test_jira_acquisition_runtime.py \
  tests/connectors/test_jira_normalization_delivery.py \
  tests/connectors/test_jira_reconciliation.py \
  tests/connectors/test_jira_resource_normalizer.py \
  tests/connectors/test_jira_trial_capture_normalize.py \
  tests/connectors/test_jira_trial_discovery.py \
  tests/connectors/test_jira_native_restoration.py -m 'not postgres'
```

| Requirement | Executed proof | Remaining gate |
| --- | --- | --- |
| Authority/secrets | Native configuration/discovery/runtime denial, account/generation checks, safe diagnostics; history authority rejection then explicit correction completes | Least-privilege tenant grants and production secret delivery |
| Discovery/backfill | Project pagination, issue/comment pagination, exact overlap, bounded retries, stale leases, replay and checkpoint assertions | Live tenant completeness/rate behavior |
| Custody/restart | Native raw-byte tamper and replay; history crashes after raw, receipt and checkpoint; exact duplicate history identity | History broker/PostgreSQL composition and deployed recovery |
| Lifecycle/access | Existing explicit delete/move/Project removal and restrictive access controls; ambiguous absence/403/404 containment | Provider-authoritative live mutation/revocation qualification |
| Normalization | Existing deterministic native issue/comment fixtures and delivery ordering; history rejected by normalizer | Historical revision canonical mapping deliberately absent |
| MCP retirement | AST guard across all Jira source modules; retired constructor fails before I/O | Shared consumers and integration-only seam retirement above |
| Onboarding | Existing native disabled-by-default configuration, discovery and guarded acquisition retained | Integrated verify/select/canary/explicit-activation flow unverified |

Scoped Ruff passes for `src/fyralis/connectors/jira` and the new test; formatting
passes for changed Python files. Configured strict mypy passes for `history.py`,
`retired.py` and source `__init__.py` with `--follow-imports=silent` (three checked
source files, not a whole-repository typing claim). `git diff --check` passes.
The PostgreSQL governed-acquisition suite and deployed broker/object-store tests
were not executed. No real credentials, provider content or paid/model calls
were used. Passing tests establish neither production reliability nor reduced
failure incidence.

## Official provider contracts checked

Verified 2026-11-06:

- [Jira enhanced issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/):
  native `/rest/api/3/search/jql` with explicit fields and continuation tokens.
- [Jira issue comments](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/):
  native paginated comment reads; visibility depends on Project, issue security
  and comment restrictions.
- [Jira changelogs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/#api-rest-api-3-issue-issueidorkey-changelog-get):
  paginated oldest-first per-issue history and browse/issue-security permissions.
  Provider pagination links are not followed; the configured origin and derived
  issue ID construct every bounded request.
- [Atlassian REST authentication](https://developer.atlassian.com/cloud/jira/platform/basic-auth-for-rest-apis/):
  email plus API token remains the preserved script/trial profile. Atlassian
  recommends OAuth 2.0 for integrations and warns against apps collecting API
  tokens. This change does not claim a qualified enterprise authentication flow.

Native provider-shape fixes, scope/access restrictions and deterministic
normalization were preserved rather than restored from old snapshots.
