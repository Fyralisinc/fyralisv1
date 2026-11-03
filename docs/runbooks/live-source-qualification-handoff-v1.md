# V1 implemented-source live qualification handoff

This document is the handoff to the engineer and Codex instance that will test Fyralis against
real provider accounts. It covers only source connectors already implemented in this repository:

- Slack;
- Notion;
- Jira Cloud;
- GitHub Cloud;
- Google Drive, including Docs, Sheets, text and PDF;
- Gmail;
- Google Calendar;
- Fireflies;
- Telegram; and
- Grafana.

Signal and every other source not listed above are not implemented and are deliberately omitted.
This is a live-qualification guide, not a statement that every connector is deployed or production
approved.

## 1. Instructions for the testing Codex instance

Start by reading, in this order:

1. repository `AGENTS.md`;
2. `docs/learnings/journey.md`, `decisions.md`, `todo.md` and `learnings.md`;
3. this document;
4. the source-specific plan and runbook named below; and
5. the connector, its tests and the exact command implementation before executing it.

Then record the exact commit, branch and dirty-tree state. Do not silently modify the connector to
make a live run pass. If a source lacks a live runner, add the smallest runner as a separate reviewed
boundary, test it first against an injected/mock provider, and preserve the connector's existing
custody, authority, lifecycle and receipt contracts.

Never put a provider token, private key, OAuth secret, session export, vault passphrase, company
content or database URL in chat, Git, a command argument, a committed `.env`, a fixture or a log.
Use hidden prompts or an approved external secret reference. Store captures under a mode-`0700`
directory outside the checkout; secret files must be mode `0600`.

Provider read permission does **not** authorize model egress. Run capture, replay, import, grounding,
access and retrieval checks first. Run provider-free scripted Think next. Use live Think only after
the company owner explicitly authorizes the exact content, model/provider, reasoning setting and
physical-call ceiling.

## 2. Current qualification status

| Source | Implemented path | Existing live command | Current evidence and next live gate |
| --- | --- | --- | --- |
| Slack | User-visible conversations, messages, threads and actors; sealed normalization and trial import | `run_company_trial_handoff.py`, `run_source_trial.py` | Controlled live trial exercised; repeat against the approved workspace and exact conversation allowlist |
| Notion | Selected page/database roots, recursive blocks, large-document sections, actors and containers | same as Slack | Controlled live trial exercised; repeat against approved roots and descendants |
| Jira Cloud | Project allowlist, issues, unrestricted comments, revisions, sealed import and grounding | `run_jira_trial_handoff.py` | Live canary and 11,301-observation load capture passed; qualify the target site/projects |
| GitHub Cloud | App-scoped work Evidence plus exact-commit CocoIndex code chunks, minimal structural graph, PR overlays and bounded hybrid code retrieval | `run_github_live_qualification.py`, `run_github_company_trial.py` | Private live repository and downstream retrieval exercised; qualify every approved repository |
| Google Drive | Inventory, changes, permissions, Docs/Sheets/text/PDF custody, structured projection, lifecycle and access | `run_google_drive_live_qualification.py` for selected roots under one user OAuth token | Provider-free capture/replay runner and mixed-format path are complete; first real-Google qualification remains |
| Gmail | Full sync/history, messages, threads, attachments, access/lifecycle, contextual retrieval and governed worker | `run_gmail_live_qualification.py` for one user-OAuth mailbox | Provider-free capture/replay runner and GM1-local through GM8-local complete; first real-Google qualification remains |
| Google Calendar | Calendar/event/ACL custody, recurring series, exceptions, access/lifecycle and bounded linked context | `run_google_calendar_live_qualification.py` for one user-OAuth subject | Provider-free capture/replay runner and CAL1-local through CAL8-local complete; first real-Google qualification remains |
| Fireflies | Transcript index/window capture, attributed utterances, provider analysis, access/lifecycle and meeting retrieval | `run_fireflies_live_qualification.py` | Provider-free capture/replay runner and FF1-local through FF8-local complete; first provider qualification remains |
| Telegram | Human-account dialog/message history and updates, media, lifecycle, visibility-first conversation context and pinned official TDLib owner process | `run_telegram_live_qualification.py` after one-time owner authorization | Provider-free live-runner composition and TG1-local through TG8b2b-owner complete; real native authorization/session/restart and provider semantics remain |
| Grafana | Alert/annotation signals, selected operational configuration, access-first context and disabled bounded saved-query telemetry | `run_grafana_live_qualification.py` for one exact selected organization and annotation window | Provider-free GF1–GF9c and capture/replay runner complete; first real Grafana read, webhook and telemetry-query qualification remain |

The absence of a friendly live runner does not mean the source core is missing. It means no one has
yet composed real credentials and provider responses into that tested core. Do not bypass the core
with a one-off API dump.

## 3. Common live-test ladder

Apply this sequence independently to each source. Use a fresh provider selection, external artifact
directory, source instance and installation generation. Use a fresh database for a qualification
run unless an incremental/restart test explicitly requires the prior state.

1. **Authority and scope:** obtain written read authority, enumerate exact accounts/resources, and
   configure the connector disabled by default. Prefer provider-owned read-only apps/accounts.
2. **Discovery:** call only provider inventory APIs and review the returned IDs with the owner.
   Absence is not deletion.
3. **Activation:** make an immutable enabled copy of the reviewed allowlist and record the
   installation generation.
4. **Capture and custody:** store exact provider request/response bytes and permission/authority
   facts before advancing a cursor or acknowledging delivery.
5. **Deterministic replay:** disconnect provider access and replay the sealed capture. Normalized
   revisions and digests must be identical and no provider call may occur.
6. **Canonical import:** migrate a disposable PostgreSQL/pgvector database, import through the
   existing Evidence path, and confirm source-grounded Object/actor commitments. Repeat the import
   and confirm idempotency.
7. **Access and lifecycle, where implemented:** narrow permission or deselect one resource, edit one
   item, and where safe delete/move one disposable item. Stored history must remain immutable;
   current retrieval and routing must reflect a qualified newer restrictive fact. A 403/404 or
   missing list item alone must never be guessed as deletion. For the expedited Slack/Notion and
   Jira trial lanes, record the narrower limitations stated below instead of inventing lifecycle
   behavior.
8. **Restart:** interrupt after durable custody but before downstream completion, then restart.
   The cursor must not skip content and replay must not duplicate canonical effects.
9. **Source-specific retrieval:** run the checks in sections 5-14. Retrieval must use only currently
   visible material and preserve exact source/commit/conversation lineage.
10. **Provider-free Think:** freeze exact batches and run the scripted/no-change model. This proves
    composition and batching with zero external model calls.
11. **Optional live Think:** only after separate written model-egress authorization. Freeze a small
    reviewed batch and call ceiling; retain receipts and stop on any authority, access or lineage
    mismatch.

For a large corpus, first run a tiny canary, then a representative bounded load, then incremental
refresh. Do not use an unbounded first request. Capture counts, bytes, provider calls, pagination,
rate-limit/flood waits, retries, elapsed time, peak RSS, database growth and lag. A fast canary does
not prove scale; a large successful capture does not prove model quality.

## 4. Common environment and evidence bundle

From the repository root:

```bash
unset VIRTUAL_ENV
uv sync --frozen --all-groups
install -d -m 700 /absolute/protected/fyralis-live-qualification
git rev-parse HEAD
git status --short --branch
```

Use the exact pinned PostgreSQL/pgvector image and migration procedure in the applicable runbook.
Do not reuse a company database from an earlier failed run. Keep these artifacts together:

- token-free installation configuration and reviewed resource inventory;
- exact capture/custody manifests and digests;
- normalized spool and digest;
- import, grounding/access and lifecycle receipts;
- retrieval query/result receipts with content redacted from the summary;
- Think preflight and scripted receipt;
- content-free resource/latency/error summary; and
- the exact commit, dependency lock digest and provider/API version observed.

The final report must say `passed`, `failed`, `not run` or `blocked` for each ladder step. It must not
call a suite green when any test failed or was skipped unexpectedly.

## 5. Slack

Read:

- `docs/runbooks/tester-slack-notion-credentials-v1.md`;
- `docs/runbooks/company-slack-notion-handoff-v1.md`; and
- `docs/plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md`.

### How it is implemented

The live trial uses a read-only Slack **User OAuth Token** (`xoxp-`), not a bot token. It discovers
the conversations visible to that consenting user, then captures only reviewed conversation IDs.
Public channels, private channels, DMs and group DMs are limited to what that user can already see;
it cannot expose other employees' private conversations. Messages, edits, threads, reactions,
channel identity and actor references normalize into sealed source observations before canonical
import. Independent conversation workers provide bounded concurrency while pagination stays
ordered within one conversation.

### Credentials and test

Create the read-only app from `docs/examples/slack-company-trial-app-manifest.json`, install it as
the consenting user, and store the token through `run_trial_credentials.py` hidden input. Follow the
company runbook exactly through `discover`, `configure`, `activate`, `doctor`,
`capture-normalize`, `import`, `think-preflight` and `think-scripted`.

Include at least one public channel, one private channel, one DM, one group DM if approved, one
thread, one edited message, reactions, a bot-authored message and a long conversation. Confirm:

- only allowlisted conversations are present;
- thread/reply and actor/channel lineage survives replay and import;
- edits produce a newer revision without deleting old Evidence;
- the same spool/import is idempotent;
- thread parent/reply source relationships stay inside the selected conversation; and
- the run does not claim continuous synchronization or current-access revocation behavior.

Do not claim workspace-wide DM coverage. The correct expected result is the consenting user's
visibility. This expedited path has no mutable access overlay or delete/edit reconciliation; a new
capture can observe content changes, but it does not qualify production lifecycle convergence.

## 6. Notion

Use the same three Slack/Notion documents from section 5.

### How it is implemented

An internal Notion connection receives read access only to reviewed root pages/databases. Fyralis
discovers visible roots, walks their approved descendants, retains block/page ancestry and actor
references, and turns large documents into stable bounded sections rather than one oversized
prompt item. Independent root workers are bounded by a shared provider pacing policy.

### Credentials and test

Create the connection through **Ctrl/Cmd+K -> Connections -> New connection**, enable `Read
content`, share only approved roots, and store the installation token through hidden input. Follow
the shared runbook through scripted Think.

Test a page tree containing nested pages, a database/page, headings, lists, tables, links, a very
large document and an edited/moved/deleted disposable page. Confirm:

- no unshared page appears;
- parent/child and section ordering are stable;
- a large page is completely represented by bounded, independently retrievable sections;
- retrieval returns the relevant section plus bounded document context, not the entire workspace;
- captured revisions replay deterministically; and
- the run does not claim continuous move/delete/access reconciliation.

The expedited Notion path has no mutable access overlay or continuous lifecycle worker. Removing a
connection's page access is a provider-scope test for a later fresh capture, not proof that the
existing trial database immediately revokes that page.

## 7. Jira Cloud

Read `docs/runbooks/jira-cloud-trial-handoff-v1.md` and
`docs/plans/fyralis-v1-jira-expedited-trial-integration-plan.md`.

### How it is implemented

The current live path is for Jira **Cloud**. A dedicated account/API token discovers projects; the
reviewed immutable project IDs become the allowlist. Capture paginates issues and unrestricted
comments, stores exact raw pages, normalizes deterministically, then imports Project-, issue- and
account-grounded Evidence. A comment with no provider author remains unattributed; Fyralis does not
invent a person.

### Credentials and test

Use a read-only Atlassian account, exact `https://*.atlassian.net` site origin and API token stored
in the encrypted credential vault. Run the runbook's `discover`, `configure`, `activate`, `doctor`,
`capture-normalize`, `import`, `think-preflight` and `think-scripted` stages.

Select at least two disposable projects and exercise issue/comment pagination and edits. Use a
disposable issue move, project deselection, permission narrowing and deletion to verify the trial
path remains fail-closed: it must not infer deletion from a `403`, `404` or list absence. Confirm
exact project/issue grounding, stable re-import and generation fencing. The expedited trial is a
bounded snapshot/import path, not proof of complete move/delete/access-overlay convergence. The
target site must separately qualify its revision, history-window and rate-limit behavior. Jira
Server/Data Center is not covered by this connector.

## 8. GitHub Cloud and code retrieval

Read:

- `docs/runbooks/github-app-live-qualification-v1.md`;
- `docs/runbooks/github-company-trial-v1.md`; and
- `docs/plans/fyralis-v1-github-ingestion-and-code-graph-plan.md`.

### How it is implemented

A read-only GitHub App is installed on **only selected repositories**. Issues, pull requests,
comments, reviews and commits become ordinary Evidence. Separately, an exact clean checkout at the
provider-confirmed commit is parsed by pinned CocoIndex Core into logical code chunks. Fyralis
stores file-to-chunk and structural-neighbor relationships, retains optional Python/Rust/Go symbol
enrichment, and can build an exact open-PR head overlay. The default-branch or PR snapshot is chosen
from trusted Evidence/repository authority, not from an arbitrary model-supplied repository name.

Code is retrieval context, not canonical Evidence and not independent proof of company State.
`search_code_v2` uses lexical/exact-symbol retrieval first and can use the pinned local Jina code
embedding path for hybrid vector retrieval. A PR query searches its exact changed-head paths first,
then the effective base-minus-changed view. Advanced SCIP/language-server experiments are not the
selected V1 company path and must not be enabled as a prerequisite.

### Credentials and test

Use a GitHub App with read-only Metadata, Contents, Issues and Pull requests permissions and only
approved repositories. Protect its PEM outside the checkout. Run one bounded live qualification
per repository, then follow the company-trial runbook to compose work Evidence and the exact-commit
graph. Start lexical-first. Enable hybrid embeddings only with the runbook's exact pinned local
model artifacts and sufficient CPU/RAM/time.

Test a default-branch issue/commit and an open PR whose head changes a known function. Confirm:

- every work item is tied to the correct repository and immutable provider ID;
- graph generation records the exact commit and clean checkout;
- every selected source file has generic searchable chunks even if symbol enrichment fails;
- exact-symbol/lexical search returns correct path/line/commit snippets;
- PR retrieval returns the head version for changed paths and base content for unchanged paths;
- a model-requested search cannot cross repositories, commits, overlays or current access;
- code snippets remain contextual citations and do not become Evidence; and
- lexical and hybrid results, build time, index size and retrieval latency are reported separately.

Live Think is optional and separately authorized. A provider-free scripted Think run with zero
external calls is the default completion gate.

## 9. Google Drive

Read the Google Drive sections of `docs/plans/fyralis-v1-product-completion-execution-plan.md` and
the C17A3 entries in `docs/learnings/journey.md`.

### How it is implemented

Drive inventory and change streams are bound to selected roots and exact permission snapshots.
Google Docs, Sheets, UTF-8 text and PDFs share one canonical document path. Sheets preserve
workbook/sheet/table blocks, A1 coordinates, displayed values and formula provenance. PDFs preserve
page structure; encrypted, malformed, image-only/OCR-required and over-limit documents produce
typed parked outcomes rather than partial truth. Shortcuts and folders preserve source structure.
Current-file lifecycle, permission narrowing, deletion/move-out and generation changes converge
without erasing immutable Evidence.

### First live qualification

Use the tested read-only runner in `docs/runbooks/google-drive-live-qualification-v1.md` for the
initial stable snapshot and provider-off replay. Then continue with the lifecycle and retrieval
checks below; the snapshot runner alone does not prove deployed change-feed convergence.

Use a read-only Google identity and a disposable selected root containing Docs, Sheets with formulas
and dates, text, a text PDF, an image-only PDF, an encrypted/malformed test PDF, nested folders, a
shortcut and an externally updated PDF. Test edits, moves, deletion and permission narrowing.
Expected results are stable structured sections for supported content, explicit parked results for
unsupported/unsafe content, exact permission-bound retrieval, deterministic replay and no route
before grounding/access readiness. OCR is not silently performed.

## 10. Gmail

Read `docs/plans/fyralis-v1-gmail-ingestion-plan.md`.

### How it is implemented

Gmail uses `gmail.readonly` with either user OAuth or approved domain-wide delegation bound to one
mailbox subject. Full sync plus exact Gmail History converges messages, labels, threads and
deletions. Text/HTML bodies are sanitized, quote/signature structure is retained, and supported
text/PDF attachments become separately authorized child documents. Copies in different mailboxes
remain distinct access occurrences and may be fused only during visible retrieval.

### First live qualification

Use the tested snapshot runner in `docs/runbooks/gmail-live-qualification-v1.md` for one user-OAuth
mailbox and provider-off replay. Then use the existing governed path to qualify History restart and
expired-history resync; the snapshot runner alone does not prove continuous convergence. Do not
request send/modify scopes.

Exercise threads, HTML/text alternatives, quoted replies, signatures, labels, text/PDF and unsafe or
oversized attachments, deletion and mailbox/account revocation. Confirm message/thread/attachment
lineage, owner-only visibility, independent parent/child access checks, deterministic replay and
bounded thread/attachment retrieval. Query/label-filtered incremental coverage remains fail-closed;
the locally qualified lifecycle assumes unfiltered mailbox coverage.

## 11. Google Calendar

Read `docs/plans/fyralis-v1-google-calendar-ingestion-plan.md`.

### How it is implemented

Calendar uses exact read-only scopes and binds OAuth or domain-wide delegation to one subject.
CalendarList, Events and readable ACL facts have independent custody/cursors. Fyralis preserves
timed/all-day events, time zones, recurring masters, exceptions, participants, visibility and event
types, then derives bounded occurrence views at retrieval time. Polling remains authoritative;
provider watch notifications are only wake-ups.

### First live qualification

Use the tested read-only runner in
`docs/runbooks/google-calendar-live-qualification-v1.md`. Use approved calendars containing
timed/all-day events, recurrence, exception, cancellation, move, visibility change, attendees, a
Drive attachment and a meeting corresponding to a Fireflies transcript. Exercise Events,
CalendarList and ACL token expiry independently.

Confirm exact master/exception reconstruction, current ACL filtering and lifecycle convergence.
Drive context is included only through an exact authorized file reference. A Fireflies meeting match
requires the qualified time/participant rule and remains a labelled retrieval hypothesis, not a
canonical identity merge.

## 12. Fireflies

Read `docs/plans/fyralis-v1-fireflies-ingestion-plan.md`.

### How it is implemented

Fireflies capture scans bounded half-open meeting windows, stores the exact transcript index and
transcript response before cursor advancement, and converges historical polling with verified
webhook wake-ups. Human utterances preserve speaker attribution and exact source ranges. Provider
summary/action-item/analysis sections are stored separately and explicitly labelled as
Fireflies-generated, not human speech. Access/account lifecycle controls current visibility.

Long transcripts are segmented into independently retrievable sections. Retrieval may expand a hit
to a bounded neighboring transcript range using exact source ranges. It may use provider analysis
as an attributed hint, but substantive claims must cite transcript content and disagreement between
analysis and transcript must remain visible.

### First live qualification

Use the tested read-only runner in
[`fireflies-live-qualification-v1.md`](fireflies-live-qualification-v1.md) to capture a bounded
window, seal exact index/transcript custody, normalize from those bytes and prove provider-off
replay. Use an approved read-only API credential/account and a corpus
with short and long meetings, multiple speakers, corrections, action items, provider summaries,
missing/unknown speakers, restricted meetings and a transcript updated after the first poll.

Confirm pagination/window overlap does not duplicate meetings, replay makes no provider call,
speaker/time/source ranges survive import, access revocation hides current retrieval, and a long-
meeting question returns the relevant utterances plus bounded neighbors. Deliberately include one
provider-summary/transcript disagreement and confirm the summary is not treated as ground truth.
Webhook acknowledgement is valid only after raw custody; polling remains the recovery authority.
The runner does not compose the public webhook or deployed raw-to-document worker and therefore
does not by itself pass FF-live or production readiness.

## 13. Telegram

Read `docs/plans/fyralis-v1-telegram-ingestion-plan.md`.

### How it is implemented

Telegram requires a consenting **human account** because a bot cannot enumerate the user's existing
DMs and groups. Fyralis owns one long-lived official TDLib process per account. The official TDLib
source commit, Linux AMD64 build and `libtdjson.so` ABI are digest-pinned. The owner process resolves
secret references only in-process, keeps the encrypted TDLib database under a private session root,
and supports QR login or phone/code/password fallback without serializing those values.

Selected dialogs are backfilled while live updates enter the same exact raw custody path. Messages,
edits, deletes, replies, topics, forwards, albums, reactions, polls, service events and safe media
children have typed revisions and lifecycle. DMs default to the account owner; groups require an
explicit principal audience. Retrieval first rechecks current parent and child visibility, then may
return bounded reply/topic/album links and chronological neighbors. Those relationships improve
conversation comprehension but never rewrite Evidence or grant access.

### First live qualification

Use [`telegram-live-qualification-v1.md`](telegram-live-qualification-v1.md). The existing
`run_telegram_tdlib_owner.py` performs one-time QR/phone/code/2FA authorization and dialog inventory;
the live-qualification command then starts that same official line-framed owner, verifies its pinned
identity and account, checkpoints exact selected update/history pages, normalizes them and proves
provider-off replay. There is no second TDLib client, direct ad-hoc export or live mock fallback.

The human tester must provide a Telegram API application ID/hash from `my.telegram.org`, a
consenting test account, approved dialog IDs/audiences and acceptance of current Telegram terms.
Use secret references and a protected external session root. Start with disposable dialogs covering
a DM, group, forum topic, reply chain, album/media, reaction/poll, edit and delete. Then restart the
owner using the same encrypted session root.

Pass only if real QR or phone/code/2FA authorization completes without secret logging; provider
history and updates converge without gaps/duplicates; the official owner restarts and reuses the
session; flood waits and resource telemetry are bounded; access narrowing hides stored content; and
reply/topic/album/neighborhood retrieval never crosses current visibility. This gate qualifies the
actual provider and current terms only. It does not authorize model egress or production activation.

## 14. Grafana

Read:

- `docs/runbooks/grafana-live-qualification-v1.md`; and
- `docs/plans/fyralis-v1-grafana-ingestion-plan.md`.

### How it is implemented

Grafana has three deliberately separate planes. Selected Grafana-managed alert transitions and
annotations are durable source signals. Selected folder, dashboard, panel, alert-rule, saved-query
and data-source relationships form a small versioned **operational context map**; configuration
revisions do not independently trigger Think. Metrics remain in their existing backend. Only an
already-visible alert or other trusted context result may select an exact saved Prometheus/Mimir
query for a bounded time window, and telemetry results remain cited retrieval context rather than
canonical Evidence.

The context map is the Grafana analogue of the GitHub code graph, but it is intentionally much
smaller:

```text
folder -> dashboard -> panel -> exact saved query -> allowed data source
alert rule -----------------> optional dashboard/panel
visible alert Evidence -----> current authorized rule/context only
```

Fyralis never accepts an arbitrary model-written query, never infers these edges from names, and
never copies the customer's complete metrics, logs or traces estate. Context traversal and query
execution both recheck the current installation generation, resource lifecycle and configured
audience. Saved-query telemetry is disabled by default and currently supports only separately
qualified static Prometheus/Mimir expressions.

### First live qualification

Use `docs/runbooks/grafana-live-qualification-v1.md` with one exact organization, supported API
profile, read-only service-account token, explicit folder/dashboard/alert-rule UIDs and one bounded
annotation window. Run capture, unset the token and run `--replay-only`. Confirm:

- the configured server major version and organization match before any selected-resource read;
- every selected folder, dashboard and Grafana-managed alert rule appears exactly once;
- saturated annotation windows split until every retained leaf is complete or fail closed;
- restart skips already-custodied resources without changing the receipt;
- provider-off replay constructs no Grafana client and reproduces the receipt byte-for-byte; and
- neither the receipt nor ordinary logs contain the token, raw company content or data-source
  secrets.

The current live runner proves only selected configuration/annotation reads, exact local custody,
deterministic normalization and provider-off replay. It does **not** receive alert webhooks, write
Evidence, build the persisted operational context map from live data, execute telemetry queries or
run Think. Record those steps as `not run`, not `passed`, unless a separately reviewed live boundary
has composed them.

Before claiming the context-map or telemetry gates, use a disposable selected dashboard and alert
rule with exact provider IDs and verify the following through the governed path:

- folder containment, dashboard-to-panel, rule-to-dashboard/panel and
  panel-to-saved-query/data-source edges match the provider configuration exactly;
- moving or deleting a disposable dashboard/rule replaces or retires the current node without
  rewriting prior Evidence or context history;
- access narrowing hides the node and prevents dependent queries before any provider query runs;
- only the exact saved static query reachable from visible Evidence can execute, within the fixed
  time, series, point, byte and concurrency ceilings;
- an arbitrary query, unbound template variable, disallowed data source, stale resource head or
  excessive response fails closed; and
- the exact telemetry request and response receive custody while the returned series remains
  noncanonical retrieval context and triggers no Think work by itself.

Until a live webhook endpoint and governed telemetry runner exist, use the provider-free Grafana
regressions to verify those contracts:

```bash
PYTHONPATH=src:. .venv/bin/python -m pytest -q \
  tests/connectors/test_grafana_context_map.py \
  tests/connectors/test_grafana_telemetry.py \
  tests/app/test_grafana_context.py \
  tests/connectors/test_grafana_governed_runtime.py \
  tests/connectors/test_grafana_runtime_durability.py
```

Passing these tests plus the live capture/replay runner does not qualify real webhook delivery,
Grafana permissions, data-source query behavior, provider quotas, production capacity, model egress
or Think activation.

## 15. Cross-source checks

After every source passes independently, use one fresh combined database and a small, owner-approved
corpus. Prove these relationships without inventing global identity:

- a Calendar event retrieves its exact authorized Drive attachment;
- a Calendar/Fireflies meeting association is labelled as a hypothesis and requires the qualified
  time plus participant evidence;
- a Gmail attachment and its parent/thread are independently access checked;
- Slack/Notion/Jira/GitHub actor references remain source-grounded unless an explicit reviewed
  identity binding connects them;
- GitHub work Evidence can request code from only its exact repository/commit or PR overlay; and
- Fireflies and Telegram conversation expansion remains bounded and visibility-first.

Run one provider-free scripted Think batch across the selected source Evidence. Do not infer that
this proves live model quality. If a live multi-source Think check is separately authorized, cap it
to one reviewed batch first and verify every retrieved item against current authority before model
handoff.

## 16. Completion report template

Return this content-free summary to the project owner:

```text
Source:
Repository commit / dependency lock digest:
Provider account/site class (no secrets):
Approved resource IDs/count:
Installation generation:
Discovery: passed | failed | not run
Capture/custody: passed | failed | not run
Provider-off replay: passed | failed | not run
Import/grounding/access: passed | failed | not run
Lifecycle/restart: passed | failed | not run
Source-specific retrieval: passed | failed | not run
Scripted Think (external calls must be 0): passed | failed | not run
Live Think authorization and result: not authorized | not run | passed | failed
Captured items/bytes/provider calls/pages:
Retries/rate limits/flood waits:
Elapsed time/peak RSS/database growth:
Unexpected skips/truncations/parked outcomes:
Artifact root and manifest digest:
Known limitations:
Exact next action:
```

Do not include company content or credentials in that report. Preserve the protected evidence bundle
until the agreed retention deadline, then revoke trial credentials and delete the disposable local
database/session/artifacts under owner authorization.
