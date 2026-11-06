# MCP and native source live-qualification playbook

> **Historical only (superseded 2026-11-06).** The comparison campaign is closed and source
> acquisition is provider-native. This playbook is retained as qualification evidence, not as an
> active deployment procedure.

- **Pinned integration branch:** `codex/company-harness-mcp-integration`
- **Pinned executable commit:** `7790b1ce30b9df6775eca961dab100cff42f8dc0`
- **Audience:** the two engineers running real-credential source qualification
- **Purpose:** collect comparable facts before any MCP capability replaces a native capability
- **Not authorized by this document:** production activation, production credentials in Git,
  customer data in a PR, model egress, Think, source writes, or native-path retirement

This is the common procedure both testers must follow. Read the source-specific runbook before using
credentials. Current code and receipts override planning prose when they disagree.

## 1. Can live testing start now?

Yes, for the sources marked **ready now** below. A ready source has a guarded live entry point that
can keep credentials and captures outside the checkout. “Provider-free only” means its contracts and
fixtures exist but its real-provider runner is not yet a safe tester interface. Do not improvise a
one-off API or MCP dump for those sources; first add the smallest source-specific runner in a separate
reviewed change.

| Source | Tester | Live entry point on the pinned commit | Start now? | Current comparison boundary |
| --- | --- | --- | --- | --- |
| Slack | Friend | [Slack MCP onboarding](slack-mcp-tenant-onboarding-v1.md), `run_slack_mcp_ingestion.py`, existing company-trial path | Yes | MCP connection, discovery, channel history and thread hydration versus the approved native scope; DM/MPIM excluded from the MCP profile |
| Notion | Friend | [Notion MCP ingestion](notion-mcp-ingestion.md), `run_notion_mcp_ingestion.py`, existing company-trial path | Yes | MCP workspace/root discovery and current accessible content versus selected native roots; workspace completeness and file bytes remain bounded |
| Jira Cloud | Friend | `fyralis jira-mcp-onboarding`, current MCP runtime, [Jira Cloud trial handoff](jira-cloud-trial-handoff-v1.md), `run_jira_trial_handoff.py` | Partial | Connection/catalog/project discovery can be compared now; use the native trial runner as baseline. Mark any MCP capability without an executable live cycle `INCONCLUSIVE` |
| GitHub Cloud | Friend | [GitHub MCP ingestion](github-mcp-ingestion.md), `run_github_mcp_ingestion.py`, [GitHub App qualification](github-app-live-qualification-v1.md) | Yes | MCP work/code reads versus GitHub App capture for the same repositories and refs; code indexing/retrieval remains the shared downstream path |
| Fireflies | Sarthak | [Native qualification](fireflies-live-qualification-v1.md), [MCP qualification](fireflies-mcp-live-qualification-v1.md), `run_fireflies_live_qualification.py`, `run_fireflies_mcp_live_qualification.py` | Yes | Compare bounded transcript/summary history and field fidelity; native GraphQL/webhook ownership remains unchanged until accepted live evidence |
| Google Drive | Sarthak | [Native qualification](google-drive-live-qualification-v1.md), [MCP qualification](google-workspace-mcp-live-qualification-v1.md), `run_google_drive_live_qualification.py`, `run_google_drive_mcp_live_qualification.py` | Yes | Compare selected Drive/Docs/Sheets/PDF reads; native inventory/change/export/permission lifecycle remains authoritative unless separately proven |
| Gmail | Sarthak | [Native qualification](gmail-live-qualification-v1.md), [MCP qualification](google-workspace-mcp-live-qualification-v1.md), `run_gmail_live_qualification.py`, `run_gmail_mcp_live_qualification.py` | Yes | Compare selected mailbox snapshot reads; native History/watch/MIME/attachment lifecycle remains authoritative unless separately proven |
| Google Calendar | Sarthak | [Native qualification](google-calendar-live-qualification-v1.md), [MCP qualification](google-workspace-mcp-live-qualification-v1.md), `run_google_calendar_live_qualification.py`, `run_google_calendar_mcp_live_qualification.py` | Yes | Compare selected calendar/event reads; native sync-token/ACL/lifecycle remains authoritative unless separately proven |
| Grafana | Sarthak | [Native qualification](grafana-live-qualification-v1.md), [MCP qualification](grafana-mcp-live-qualification-v1.md), `run_grafana_live_qualification.py`, `run_grafana_mcp_live_qualification.py` | Yes | Compare selected dashboards, rules and bounded annotations with queries/writes disabled; native webhook/inventory/telemetry ownership remains unchanged |
| Telegram | Sarthak | [Telegram qualification](telegram-live-qualification-v1.md), `fyralis telegram-onboarding`, `run_telegram_live_qualification.py` | Yes, native only | Telegram intentionally uses official TDLib, not an unqualified MCP server; record native results and mark MCP capabilities not applicable/inconclusive |
| HiBob | Sarthak | provider-free MCP custody core only | No | Live catalog/result schema and a guarded runner are required before credentials |
| Ashby | Sarthak | provider-free MCP custody core only | No | Live OAuth/catalog/result schema and a guarded runner are required before credentials |
| AWS | Friend | provider-free MCP collectors only | No | Guarded live runner, account/profile/region scope and IAM-denial proof are required first |
| Figma | Friend | provider-free MCP known-root core only | No | Guarded live runner and exact known-file scope are required first |
| Miro | Friend | provider-free MCP discovery/read core only | No | Guarded live runner and exact team/board scope are required first |
| Discord | Friend | provider-free native core only | No | Bot installation, Gateway/REST runner and live schema proof are required first |
| Signal | Friend | provider-free native linked-device core only | No | Guarded linked-device runner, state custody and daemon supervision are required first |

The tester names are the recommended continuation of the existing work split. Change a row only in
the shared test ledger so two people never test or mutate the same installation unknowingly.

## 2. Shared preparation

Both testers must begin from the same bytes:

```bash
git fetch origin
git switch codex/company-harness-mcp-integration
git pull --ff-only
git merge-base --is-ancestor 7790b1ce30b9df6775eca961dab100cff42f8dc0 HEAD
git diff --quiet 7790b1ce30b9df6775eca961dab100cff42f8dc0 HEAD -- \
  src scripts migrations deploy architecture pyproject.toml uv.lock
test -z "$(git status --porcelain)"
uv sync --frozen
```

The branch may contain this documentation-only qualification packet after the pinned executable
commit; the second check proves that its executable source is unchanged. If a qualification fix is
required, branch from the current shared branch head and record the new commit in the report. Do not
silently continue on different source bytes.

The pinned executable commit includes the qualified Grafana Cloud v13 identity compatibility fix.
Documentation-only qualification commits may follow it, but each report must record the executable
commit and prove that the executable paths listed above are unchanged.

Create a protected artifact root outside the repository:

```bash
export FYRALIS_QUAL_ROOT="$HOME/fyralis-live-qualification"
install -d -m 700 "$FYRALIS_QUAL_ROOT"
install -d -m 700 "$FYRALIS_QUAL_ROOT/reports"
```

Never put a token, private key, OAuth code, refresh token, session export, vault passphrase, database
URL or captured company content in chat, Git, a command argument, a committed `.env`, a fixture or a
qualification report. Use the source runbook's hidden prompt, environment-variable reference or
external vault. Secret files must be mode `0600`; capture directories must be mode `0700`.

Before the first provider call, obtain written authorization that states:

- company/site/workspace/account;
- exact resource allowlist and time/history boundary;
- read-only credential identity and approved scopes;
- whether private channels, DMs, attachments or employee data are included;
- where encrypted/local artifacts may be stored and for how long; and
- that model egress and Think are **not** authorized unless separately stated.

Use synthetic or explicitly approved disposable items for edit/delete/move tests. A read grant does
not authorize source mutation.

## 3. One qualification sequence per source

Run each source independently. Do not test two source implementations against the same output
directory or database.

1. **Freeze identity.** Record branch, commit, tester, source, installation generation, approved
   scope and credential reference name. Record digests, never secret values.
2. **Provider-free preflight.** Run the source-specific focused tests named by its runbook. A failing
   provider-free check blocks the live call; it is not overridden by credentials.
3. **Discover only.** Perform identity, tool-catalog and visible-resource discovery. Review provider
   IDs with the owner before content capture. Discovery absence is not deletion.
4. **Pin the selection.** Write a disabled configuration containing only trusted IDs, allowed tools,
   profile/catalog digests and secret references. Activate a new installation generation only after
   review.
5. **Native baseline.** Where a native path exists, capture the exact approved scope and window with
   Think off. Seal the raw/provider receipt before cursor advancement.
6. **MCP shadow.** Against the same scope/window, run MCP into a separate capture root. MCP remains a
   non-writing shadow unless its current ownership manifest already says otherwise. Never let both
   paths write canonical Evidence for the same source item.
7. **Replay provider-off.** Remove credential availability and replay each sealed capture. Digests,
   normalized identities, revisions and terminal coverage must be deterministic.
8. **Pagination and coverage.** Exhaust every admitted cursor/page chain. Account for every expected
   root as observed, excluded, inaccessible, unsupported or capped. “No more visible pages” does not
   establish invisible-resource completeness.
9. **Incremental/restart.** Add or modify one approved disposable item, interrupt after raw custody
   but before downstream completion, then restart. No cursor skip or duplicate canonical effect is
   allowed.
10. **Access/lifecycle.** Narrow access or deselect one disposable resource. Test explicit provider
    deletion/move/revocation facts only where available. Never translate a 403, 404 or list absence
    into deletion.
11. **Rate and failure behavior.** Capture actual retry/rate headers, malformed-response handling,
    catalog drift and credential revocation without logging secrets or content in the report.
12. **Shared downstream path.** If canonical import is in scope, use a disposable local database and
    exactly one selected acquisition path. Verify idempotent Evidence import, access filtering and
    source-specific retrieval. Keep Think and external model egress off.
13. **Write the report and receipt.** Copy the template, validate every capability independently and
    hash each sanitized proof artifact. Raw company artifacts stay outside Git.

## 4. Capability verdicts

Use the acquisition capabilities already defined by `AcquisitionCapabilityV1`:

`connection`, `resource_discovery`, `historical_backfill`, `incremental_scan`, `live_wakeup`,
`item_hydration`, `attachments`, `reconciliation`, `deletion_revocation`, `fresh_retrieval`, and
`canonical_writer`.

Every acquisition capability being compared receives exactly one verdict:

| Verdict | Meaning |
| --- | --- |
| `MCP_REPLACE_NATIVE` | Live MCP proved equal or better correctness for this capability. This only proposes a later cutover; it does not activate or retire anything. |
| `HYBRID_MCP_NATIVE` | MCP proved a strict subset; native retains named missing capabilities. |
| `NATIVE_REMAINS_OWNER` | MCP lacks required fidelity, coverage, lifecycle behavior or reliability. |
| `INCONCLUSIVE` | Evidence is missing, incomparable or the live runner does not exist. Ownership cannot change. |

The first ten capabilities receive one of the four verdicts. `canonical_writer` is a fixed invariant,
not an MCP/native competition: it remains `shared_pipeline`. Neither a provider API nor MCP writes
canonical Evidence directly.

Do not average capability results into a single “source passed” label. A plausible result is:

```text
connection:            MCP_REPLACE_NATIVE
resource_discovery:    MCP_REPLACE_NATIVE
historical_backfill:   MCP_REPLACE_NATIVE
incremental_scan:      HYBRID_MCP_NATIVE
live_wakeup:           NATIVE_REMAINS_OWNER
deletion_revocation:   NATIVE_REMAINS_OWNER
canonical_writer:      shared_pipeline (unchanged)
```

## 5. Required proof bundle

Each source report must reference sanitized, content-free evidence for:

- exact source commit and clean/dirty status;
- written authorization reference;
- provider identity and approved resource IDs, redacted where necessary;
- granted scopes and credential type, never the credential value;
- native and MCP tool/catalog/profile digests;
- discovered, selected, captured, normalized, skipped, inaccessible and capped counts;
- earliest/latest provider timestamps and declared history boundary;
- pagination terminal states;
- provider-off replay digest equality;
- restart point and post-restart outcome;
- access narrowing, move and deletion conclusions;
- observed rate limits/retry behavior;
- raw custody and normalized receipt digests;
- canonical import target (`none` or `disposable_local`) and idempotency result;
- credential/content logging checks; and
- an explicit statement that production activation and model egress stayed false.

Use [the report template](../templates/mcp-source-qualification-report.md) and validate the companion
JSON against [the receipt schema](../templates/mcp-source-qualification-receipt.schema.json). Commit
only sanitized reports and content-free receipts. Never commit the external capture root.

## 6. Coordination and branch rules

1. Create one qualification branch per source from the shared branch head whose executable tree
   matches the pinned commit, for example
   `qualification/slack-live-20261104`.
2. A qualification change may add a guarded runner, sanitized fixtures, content-free receipts and
   documentation. It must not change acquisition ownership or activate a deployed source.
3. Keep native and MCP capture roots, source-instance IDs and installation generations distinct.
4. Report a blocker immediately when provider scope, credentials or approved resources differ from
   the written authority. Do not broaden scope for convenience.
5. Merge qualification evidence first. Review all capability verdicts centrally.
6. Only then create a separate cutover PR for capabilities explicitly accepted by the change owner.
   That PR must update the ownership manifest, deployment configuration, rollback path and native
   cleanup gate. No qualification PR may do this implicitly.

## 7. Stop conditions

Stop the source run without attempting to “make it pass” if:

- the repository commit or selected tool-profile digest differs from the report;
- credentials, authorization codes or content appear in logs or Git;
- the provider identity or selected resources differ from owner-approved IDs;
- a checkpoint advances before exact raw custody;
- a resource disappears without an explicit deletion/revocation fact;
- MCP and native paths could both write the same canonical source item;
- replay requires provider access or produces different normalized bytes;
- a cap, inaccessible resource or unsupported category is omitted from coverage;
- the runner attempts a write, external model call or production activation; or
- the source is marked “provider-free only” in section 1 and no reviewed live runner exists.

Passing this playbook establishes bounded live evidence for the exact account, scope, profile and
time window tested. It does not establish universal history completeness, production capacity,
provider certification or permission to retire a native path.
