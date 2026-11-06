# Slack source-local native restoration — 2026-11-06

Base: `b1640ab9`. Source branch: `codex/lane-b-slack`.

## Requirement and affected-path inventory

The violated requirement was one provider-native acquisition and normalization path per Slack
capability. Native Web API, export, signed event and reconciliation paths remained present, but the
governed normalizer also admitted MCP exchanges and MCP-specific resource identities. MCP runners,
ownership, observation and thread projections formed an additional source acquisition path.

| Boundary | Preserved native producers and consumers |
| --- | --- |
| Authority and discovery | `slack/types.py`, `discovery.py`, Web API `auth.test`, selected channel/user bindings; disabled-by-default configuration |
| History and export | `client.py`, `export.py`, bounded channel/thread pagination, selected export files, exact trial capture manifests |
| Durable acquisition | `governed.py`, shared acquisition state, V3 raw object storage/broker handoff, registered history/thread/file resources, incremental windows |
| Events | `events.py`, exact-byte v0 HMAC, request age, workspace/channel/generation binding, stable event identity and custody |
| Normalization | `normalizer.py`, native-only `governed_normalizer.py`; message/file snapshots, edit/delete events and explicit controls |
| Reconciliation/access | `inventory.py` complete admitted channel/thread/file inventory; `app/slack_authority.py` current-authority projection and `ingestion/slack.py` trusted adapter remain unchanged |
| Publication | Existing shared normalized delivery, canonical coordinator and sole Evidence writer; no connector-side Evidence or Think shortcut added |
| Recovery | Existing acquisition checkpoints and pending intent/restart tests preserved; PostgreSQL proofs not executed in this environment |

## Replacement and cleanup accounting

Added: nine focused provider-free regression cases and this source-local proof record.
Modified: Slack package exports and only the MCP-related hunks of the shared Slack normalizer.
Preserved: every native normalizer branch, parser/version identity, files, restricted conversations,
events, export, incremental-window and authority fix. No wholesale historical file restoration.

Removed after the native baseline passed: `slack/mcp_adoption.py`, `mcp_ingestion.py`,
`mcp_projection.py`, their package exports, Slack MCP ingestion/demo scripts, MCP ingestion tests
and `deploy/local/ingestion/slack-mcp.example.json`. There is no source-local MCP fallback,
dual writer, compatibility flag or replacement schema. Historical MCP plan/runbook remain explicitly
superseded evidence; migrations, failed runs, receipts and canonical/raw history remain intact.

No changes: schemas, migrations, dependencies/lockfile, shared runtime/configuration/registries,
application wiring, canonical writer, model Search MCP, frontend, production activation or shared
learning records. The integration owner updates shared journey/decisions/todo/learnings once the
source lanes merge; concurrent source work does not modify those shared records.

## Executed proof and limits

Before deletion, the native source suite passed **40 tests**, with **8 PostgreSQL cases deselected**
using `-m 'not postgres'`. The post-change focused suite passed **53 tests**, with **20 PostgreSQL
cases deselected**, in 15.76 seconds. It includes all `tests/connectors/test_slack*.py`,
`tests/ingestion/test_slack_adapter.py` and `tests/app/test_slack_installation_authority_store.py`.
New cases cover exact native page bytes and digest, next-cursor traversal,
bounded 429 retry, secret-safe rejected/oversized/malformed pages followed by an explicit successful
native retry, deterministic credential-free V3 normalization, duplicate/conflicting revisions,
retired MCP ingress/resource rejection and an AST guard against active source MCP imports/modules.

Existing native proofs cover selected-channel discovery, export symlink rejection, private/DM user
authority, configuration default-off, authority-generation drift, file custody/control, exact-byte
event signatures, duplicate event custody, edit/delete normalization, poll/event overlap and complete
versus partial reconciliation inventory. These are component/provider-free checks only.

Scoped Ruff, configured strict mypy with `--follow-imports=silent` on the Slack package, and
`git diff --check` pass. No provider credentials or live requests were used. PostgreSQL is present
but the local user role is absent and no authorized admin DSN was provided. Durable database
crash/restart, canonical deduplication/access projection, broker/object-store deployment and sustained
live behavior remain unverified here; existing tests were preserved, not counted as passing.

The production onboarding sequence (disabled generation → authority verification → selected scope →
bounded canary → explicit activation) remains an integration gate. Existing default-off, selected
scope and authority mismatch checks do not prove an operator can complete that full sequence.
`SlackProviderFreeAcquisitionConfigV1` intentionally accepts literal loopback HTTP only; this work
does not convert that governed fixture boundary into a deployment-qualified HTTPS provider client.
The native trial Web API client has its existing HTTPS provider path, but its file-based custody
must not be equated with deployed governed custody. Expired-cursor retry proof is explicit component
retry, not a claim of automatic durable cursor reset.

## Integration-owned seams and exact cleanup gate

This source commit intentionally requires shared integration cleanup before ordinary repository
imports succeed: `src/fyralis/connectors/__init__.py` imports and exports the retired
`SlackMcpToolBindingsV1`. Scoped pytest proof removes only that obsolete import line **in memory**
using a `SourceFileLoader.get_code` wrapper; no shared file is edited. This is conditional source
proof, not a claim that the standalone branch or integrated repository is green.

Reproduce the conditional source proof without editing shared files:

```bash
uv run --frozen python -c '
import glob
import importlib.machinery as m
import pytest
original = m.SourceFileLoader.get_code
def source_code(loader, name):
    if name == "fyralis.connectors":
        source = loader.get_source(name).replace("    SlackMcpToolBindingsV1,\n", "")
        return compile(source, loader.path, "exec")
    return original(loader, name)
m.SourceFileLoader.get_code = source_code
raise SystemExit(pytest.main(sorted(glob.glob("tests/connectors/test_slack*.py")) + [
    "tests/ingestion/test_slack_adapter.py",
    "tests/app/test_slack_installation_authority_store.py", "-m", "not postgres"]))
'
uv run --frozen ruff check src/fyralis/connectors/slack tests/connectors/test_slack_native_restoration.py
uv run --frozen mypy --follow-imports=silent src/fyralis/connectors/slack
git diff --check
```

Owner: native-restoration integration owner. Gate: merge both source lanes, remove all active shared
MCP producers/consumers, then run ordinary unmodified imports, affected architecture/contract checks
and integrated native suites. Remaining targets from the consumer scan:

- `src/fyralis/connectors/__init__.py`: retired Slack MCP binding import and `__all__` entry.
- `src/fyralis/app/slack_mcp_runtime.py`, `slack_mcp_onboarding.py`,
  `slack_mcp_onboarding_http.py` and `tests/app/test_slack_mcp_onboarding.py`: obsolete app-only MCP
  composition/onboarding and its tests, outside this source-local ownership.
- `tests/connectors/test_mcp_collaboration_google_adoption.py`: cross-source ownership imports and
  expectations; shared capability/near-live policy registries retain Slack MCP ownership semantics.
- `docs/runbooks/mcp-live-qualification-playbook.md`: shared active Slack MCP row references the
  now-removed runners; replace during shared documentation cleanup.
- Shared database-access declarations and release manifests mention historical Slack MCP tables;
  historical migrations remain immutable. Any access removal/forward table cleanup is integration
  work under the plan's migration/replay gate, not silent historical evidence deletion.

## Official provider contract verification

Checked on 2026-11-06 against official Slack documentation:

- [History](https://docs.slack.dev/reference/methods/conversations.history/) and
  [replies](https://docs.slack.dev/reference/methods/conversations.replies/) use bounded pagination;
  retained/visible channel and thread coverage is authority dependent, not workspace history proof.
- [Rate limits](https://docs.slack.dev/apis/web-api/rate-limits/) vary by app distribution profile;
  fixed fixture request rates do not qualify a deployment's provider allowance.
- [Signed requests](https://docs.slack.dev/authentication/verifying-requests-from-slack/) require
  raw-body signature verification and timestamp validation.
- [Events API](https://docs.slack.dev/apis/events-api/) delivery is tied to subscribed events and
  granted visibility and may retry. Native duplicate handling and reconciliation remain necessary.

No source-local test result establishes complete retained history, deletion from missing list
entries, live-provider reliability, lower failure incidence or production qualification.
