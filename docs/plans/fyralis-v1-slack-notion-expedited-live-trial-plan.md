# Slack and Notion expedited end-to-end trial plan

- Status: execution plan requested by Sarthak Sharma, requesting project/change owner, on
  2026-09-05; no source implementation is part of this planning change.
- Timebox: approximately 20 hours to a controlled company-data trial.
- Purpose: prove one bounded Slack-and-Notion path from provider reads through a versioned
  normalized observation and the existing V1 Evidence/Object/Think runtime.
- Claim boundary: this is a disposable, operator-run trial lane. It is not Phase 2–5 production
  ingestion, a production security qualification, a reusable customer connector release, or
  authorization to expose results to users.
- Governing production plan: `docs/plans/fyralis-v1-ingestion-production-readiness-plan.md` remains
  authoritative for production. This plan temporarily reorders local work; it does not weaken or
  close any production gate.

## 1. Fastest useful outcome

The trial succeeds when the same command can run these three stages, with stage receipts and no
secret or customer-content logging:

```text
Slack read API                    Notion read API
  auth.test                         users/me
  conversations.list               search pages
  history + thread replies          recursive block children
           \                       /
            -> NormalizedObservationV1
                    -> EvidenceCandidate / canonical V1 Evidence
                    -> source-reference Object registration and exact binding
                    -> existing assimilation worker and Semantic Loop (Think)
                    -> State/Memory/run receipt inspection
```

Historical data is the success path for both providers. Slack signed events and Notion webhooks
are not on the critical path: the simulator exposes Slack live events, but a fresh installation
receives no historical webhook replay, and the simulator's Notion emit integration is not the
dependable backfill path.

The trial deliberately does not force Slack or Notion through the Jira-only
`NormalizedEnvelopeV1`, PR 2B memory custody fakes, or PR 2D's fail-closed
`source_ingestion_v1` route. It uses the established direct V1 Evidence path already exercised by
synthetic/document proofs. This means it proves the semantic product flow, not the production
transport/readiness flow.

## 2. Current repository facts

Already implemented and reused unchanged:

- canonical `EvidenceCandidate` identity/digest and PostgreSQL Evidence append;
- exact source-reference Object registration, binding, Retrieval and trusted admission;
- restart-safe assimilation/reconciliation, fixed-count batching and State/Memory persistence;
- the opt-in `CodexCliProvider` and scripted provider;
- strict migration tooling and disposable PostgreSQL test support;
- structural document normalization if the bounded Notion page needs sectioning;
- donor-import guards and the Jira production-readiness route fence.

Missing for this trial:

- Slack and Notion V1 read clients and credential contracts;
- a small provider-neutral `NormalizedObservationV1` trial contract;
- Slack-message and Notion-page normalizers;
- a deterministic observation-to-`EvidenceCandidate` adapter;
- an operator-only composition that registers source descriptors/Objects, binds Evidence and drains
  existing Think work;
- one reproducible `/home/sarthak/spammer` end-to-end test and live-source dry-run procedure.

The donor Slack/Notion connectors are reference material only. Their useful source identity,
pagination and normalization behavior may be re-expressed in small V1 modules, but V1 will not
import the donor, run its Observation writer, copy its batching/coordinator, or depend on the donor
repository at runtime.

## 3. Trial contract and semantic boundary

`NormalizedObservationV1` is a closed, strict JSON contract owned by `fyralis.ingestion`. It is not
the donor's Kafka `NormalizedEnvelope`, and it does not pretend raw custody occurred. It contains:

- schema version and source type;
- trusted tenant, source-instance and installation-generation assertions that the trial runner
  verifies against its local run manifest;
- provider item ID, provider revision ID and immutable-event identity;
- evidence kind, normalized nonblank content and source locator;
- source-created/source-updated timestamps and author locator when present;
- a typed source-container claim: provider namespace, stable provider ID, source-provided display
  name and V1 Object kind;
- a tuple of sorted source attributes; and
- a digest of the source response used to produce the observation, for local replay diagnostics
  only. Raw payload bytes do not become Evidence identity and are not printed.

The observation-to-Evidence adapter:

1. reloads the exact trial manifest rather than trusting tenant/source fields alone;
2. rejects a source, workspace, channel or page outside the allowlist;
3. renders a stable source-context header plus source text, then creates one deterministic
   `EvidenceCandidate`;
4. uses an immutable-event item key that includes the provider revision for this one-shot trial,
   avoiding unsupported edit/delete reconciliation;
5. registers or reuses the source container through an exact provider source reference;
6. appends through the ordinary direct Evidence path and immediately binds the rendered,
   source-provided container display name to that Object with the provider source reference; and
7. permits the runner to start/drain Think only after an audit proves every routed Evidence in the
   run has that exact binding. No worker runs concurrently with append/bind in this trial lane.

For Slack the source container is a channel (`slack.channel.id`, V1 `OTHER` Object). For Notion it
is a page (`notion.page.id`, V1 `DOCUMENT` Object). This establishes safe, deterministic Think
subjects without guessing projects or people. It does not claim that a channel or page is the
ultimate business Object model, and it does not replace the production typed-primary-claim work.

The source-context header is an adapter rendering of provider-returned metadata, not a claim found
inside the message/page prose. The binding receipt must label this resolver
`trial-source-reference-v1`. No general literal entity resolver or automatic Object creation is
added.

## 4. Provider scope

### Slack

Implement only:

- bearer-token `auth.test` preflight;
- cursor-paginated `conversations.list`;
- an explicit channel-ID allowlist;
- bounded `conversations.history` plus `conversations.replies` for selected thread parents;
- a fixed oldest timestamp, maximum pages, maximum messages and request timeout;
- retry of transport/5xx failures and exact `429 Retry-After` handling;
- current snapshots of ordinary nonblank messages, including edited timestamp when present;
- stable channel/message/revision identity and safe skip receipts for unsupported/empty subtypes.

Do not implement OAuth UI/callbacks, direct-message user tokens, files, reactions as separate
signals, deletes, edit reconciliation, workspace-wide history, webhooks or continuous polling.

Slack's current documentation applies especially restrictive history/replies rates to many
non-Marketplace applications. The company run therefore starts with one or two channels, a narrow
time window and a hard message cap. “Full flow” means every selected item reaches Think; it does not
mean all workspace history is copied.

### Notion

Implement only:

- bearer-token `users/me` preflight;
- explicit page-ID allowlisting, with page retrieval and search used only to fetch or inventory
  accessible pages when needed;
- page metadata and cursor-paginated recursive block-child reads;
- deterministic plain-text rendering for common text, heading, list, to-do, quote, callout, code and
  table-row blocks;
- fixed recursion, block and character limits with a visible truncation receipt;
- request timeout, bounded retry and exact `429 Retry-After` handling;
- one current immutable snapshot per selected page keyed by `last_edited_time`.

Do not implement comments, database/data-source semantics, page deletes/archives, incremental sync,
webhooks, unsupported media extraction, attachments or complete permission reconstruction.

Notion returns only content shared with the integration, and nested content requires recursive
block-child pagination. A `403` or `404` is reported as inaccessible/unknown and never inferred to
be deletion.

## 5. Trial safety contract

The executable must be impossible to confuse with a deployed role:

- it lives behind an explicit trial command and is never composed by `fyralis role run` or Helm;
- all source and Think switches default off;
- credentials are accepted only through environment-variable references and are never accepted as
  command-line values, persisted, echoed, included in exceptions or committed;
- real credentials must be entered by the owner in the local shell/secret mechanism, not pasted
  into chat;
- every run requires a fresh, single-company database and one explicit tenant ID;
- provider base URLs have no executable default: simulator runs must supply explicit loopback URLs,
  while live runs must supply the exact official HTTPS roots plus an explicit `--live-provider`
  acknowledgment;
- discovery/dry-run performs no Evidence append and no Think;
- ingestion and Think are separate switches, so normalized/Evidence counts can be inspected before
  any model call;
- no Think worker runs concurrently with acquisition, append or binding; the runner audits complete
  bindings before it composes the Think stage;
- Think requires a second explicit acknowledgment that selected content may leave the machine for
  the configured model provider;
- maximum sources, channels, pages, items, characters, provider calls and model calls are hard
  bounds;
- receipts contain IDs, digests, counts, cursors, failure categories and truncation facts, never
  tokens or full content;
- the trial serves no users and offers no query endpoint; results are inspected only by the
  requesting operator;
- data retention and database destruction are agreed before company credentials are used.

This lane uses tenant-wide `AccessLabel` only inside the isolated one-company database. It does not
have the Phase 5 mutable access overlay, RLS proof or revocation fences. Consequently it must not
ingest private/direct Slack conversations, individually restricted Notion pages, multiple tenants,
or data that is not approved for the selected model provider.

## 6. Implementation boundaries and gates

Each boundary is tests-first, self-reviewed, documented and committed separately.

| Boundary | Target elapsed time | Adds | Gate | Explicitly does not add |
|---|---:|---|---|---|
| TRIAL-0 plan | 0.5 h | This governing expedited plan | Plan states the compromise, lifecycle and live stop points | Source code or external access |
| TRIAL-1 source reads | 3 h | Strict credential/config types; stdlib HTTP transport; Slack and Notion bounded read clients; sanitized fixtures | Unit/contract tests cover auth rejection, pagination, 429, timeout/5xx retry, malformed JSON, allowlists, Slack threads and nested Notion blocks | Evidence, database, donor import, OAuth, webhooks or Think |
| TRIAL-2 normalization/adaptation | 3 h | `NormalizedObservationV1`; Slack message and whole-page Notion normalizers; deterministic adapter to `EvidenceCandidate`; typed source-container commitment | Golden fixtures prove Unicode/time normalization, ordering, stable replay, raw-volatility separation, empty-content skips, identity collision rejection and source-attribute namespace protection | Provider access, persistence, Object guessing or Think |
| TRIAL-3 canonical trial runner | 4 h | App-level orchestration; manifest verification; source registration; Evidence append; source-reference Object registration/binding; dry-run/ingest/Think stage switches; metadata-only receipt | Disposable-Postgres tests prove duplicate rerun, exact bindings, no unbound Think claim, bounded drain, restart after append and scripted-provider State result | PR 2D readiness promotion, Kafka/S3, migrations, deployed workers, serving or live access |
| TRIAL-4 simulator E2E | 3 h | Reproducible scripts/runbook against `/home/sarthak/spammer` Slack :7001 and Notion :7006 | Fresh seed reaches normalized observations, Evidence, bound Objects and scripted Think; rerun creates no duplicate Evidence/State. Then one capped Codex-CLI synthetic Think run succeeds or is recorded honestly as non-green | Company data or production claim |
| OWNER-SANDBOX | 2 h | Owner's real Slack/Notion tokens, one or two explicitly allowed resources | Auth/inventory dry-run, then bounded ingest, inspect, capped Think, replay; no secret/content leakage | Company data or broad backfill |
| COMPANY-TRIAL | 2–3 h | Consenting company's tokens and agreed small scope | Dry-run receipt accepted, ingest counts accepted, capped Think run and replay receipt captured, data cleanup performed as agreed | Production activation, serving, broad history or Phase 5 claim |

The engineering critical path is approximately 13.5 hours before owner credentials, leaving roughly
6.5 hours for integration surprises, the owner sandbox and the company run. If TRIAL-3 is not green
by hour 10 or the full simulator flow is not green by hour 14, reduce the number of selected items
and block types; do not remove tenant/source verification, credential redaction, idempotency,
binding, or the separate Think acknowledgment.

## 7. Target package map

```text
src/fyralis/ingestion/observation.py
    strict NormalizedObservationV1 and pure EvidenceCandidate adaptation

src/fyralis/connectors/http.py
    minimal bounded stdlib JSON transport shared by these two clients only

src/fyralis/connectors/slack/{types,client,normalizer}.py
    Slack read/config contract and provider-record -> observation

src/fyralis/connectors/notion/{types,client,normalizer}.py
    Notion read/config contract, page assembly and provider-record -> observation

src/fyralis/app/source_trial.py
    top-layer manifest, dry-run, append, exact source-reference binding and Think drain

scripts/run_source_trial.py
    operator entry point; disabled unless explicit stage switches are supplied

tests/ingestion/test_trial_observation.py
tests/connectors/slack/*
tests/connectors/notion/*
tests/app/test_source_trial_postgres.py
tests/e2e/test_spammer_slack_notion_trial.py
tests/.../fixtures/{slack,notion}/
docs/runbooks/slack-notion-source-trial-v1.md
```

Dependency direction is:

```text
foundation + evidence <- ingestion <- connectors <- app/source_trial <- script
objects + workflows + providers -----------------------^
```

`ingestion` does not import `connectors`, and provider packages do not import Evidence, Objects,
workflows, app or donor modules. App is the only composition layer allowed to join those contracts.
The architecture check must reject `fyraliscore`, `services.*`, `lib.shared.*` and
`lib.observability.*` imports in every new runtime file.

## 8. Acceptance sequence

### Simulator

1. Reset and prepare a small deterministic spammer company.
2. Start Slack and Notion mocks on their documented loopback ports.
3. Run source preflight and inventory; select two Slack channels and two Notion pages.
4. Run normalization dry-run and verify counts, source identities and truncation/skip facts.
5. Ingest into a fresh disposable V1 database with Think off.
6. Verify every accepted observation has one Evidence and one resolved source-reference binding.
7. Run scripted Think and verify every routed Evidence is terminally accounted.
8. Repeat the exact command and verify no duplicate Evidence, Object, binding or State effect.
9. Arm 429, revoke a token, return malformed JSON and interrupt after one append; verify bounded
   retry/fail-closed/resume behavior.
10. Run one small opt-in Codex-CLI Think batch on synthetic content and inspect the resulting State
    plus model-call receipt.

### Owner sandbox

1. Owner supplies tokens through the local shell and names exact resource IDs.
2. Preflight only; compare returned workspace identities with the manifest.
3. Dry-run at five items per source and inspect metadata-only receipts.
4. Ingest with Think off; inspect Evidence and bindings.
5. Enable at most one small Think batch after explicit data-egress acknowledgment.
6. Replay and then destroy the sandbox database.

### Company trial

Repeat the same artifact and commands with a new tenant and fresh database. Start with one Slack
channel, one Notion page, at most 15 Slack messages, at most 3 Notion pages/30,000 rendered
characters total, and a small model-call cap. Expand only after the first receipt is accepted.

## 9. Blocking edge cases for tomorrow

Must be green before company data:

- invalid/revoked credentials fail without leaking the token;
- provider identity does not match the run manifest;
- a discovered resource is not automatically authorized;
- Slack and Notion cursor pagination terminates and cannot loop forever;
- `429 Retry-After`, timeout and transient 5xx handling are bounded;
- `403`/`404` never means delete;
- duplicate provider delivery and full command replay are idempotent;
- same identity/revision with different normalized content stops as a conflict;
- empty/bot/system Slack events and unsupported/empty Notion blocks cannot create blank Evidence;
- Slack thread replies and nested Notion blocks are bounded and attributed to their container;
- timezone and Unicode normalization do not change identity on replay;
- oversized pages/messages are deterministically truncated or skipped with a receipt before model
  input limits are reached;
- no Evidence reaches Think without its exact source-reference binding;
- an interrupted ingest can resume without repulling already durable Evidence into another State
  effect;
- dry-run, ingest-only and Think-enabled modes cannot be confused.

Deferred until the production plan resumes:

- permission revocation/narrowing after ingestion, RLS and multi-tenant serving;
- Slack deletes/edits, channel archive/move, complete threads/files/DMs and continuous events;
- Notion archive/delete, comments, databases/data sources, deep unsupported blocks and webhooks;
- Kafka/S3/raw custody, persistent provider checkpoints, deployed workers and operational HA;
- production primary-Object readiness, authorization overlays and route promotion;
- broad backfill, capacity/SLO qualification and provider parity claims.

## 10. Fallback ladder

Fallbacks preserve the meaning of the evidence rather than disguising a partial run:

1. If workspace discovery is slow or rate-limited, require explicit Slack channel IDs and Notion
   page IDs; do not broaden discovery.
2. If Slack history limits make the window too large, reduce to the newest 15 messages in one
   channel; do not bypass `Retry-After`.
3. If a Notion block type is unsupported, record and skip that block while retaining the page's
   supported text and a truncation/coverage fact.
4. If live provider ingestion succeeds but Think fails, retain the disposable database and rerun
   only the bounded Think stage; do not reacquire or duplicate Evidence.
5. If a live API cannot be made green, an operator-exported sanitized JSON fixture may prove the
   downstream bridge, but the receipt must say `offline_fixture`; it cannot be reported as a live
   provider success.
6. If the simulator path is not green, do not use company credentials.

## 11. Concrete external facts required before company Think

Immediately before real company access, the requesting owner must provide or confirm:

1. written company consent for this bounded read and model-processing trial;
2. the company display name, one Slack team/workspace ID, exact allowed Slack channel IDs, one
   Notion workspace identity, and exact allowed Notion page IDs;
3. read-only tokens installed with access to only those resources, entered outside chat;
4. whether private Slack channels or restricted Notion pages are excluded (recommended: exclude
   both for this trial);
5. the model provider/model and confirmation that the selected company content may be sent to it;
6. the maximum source window/item count and model-call/cost cap; and
7. the retention deadline and authorization to destroy the disposable database and trial outputs.

Recommended default: one public/internal Slack channel, one ordinary shared Notion page, the newest
15 Slack messages, at most 30,000 Notion characters, one isolated tenant/database, no serving, a
maximum of five model calls, and deletion immediately after the accepted receipt is exported.

## 12. Return to the production plan

After the trial, keep only reusable, reviewed provider clients, strict fixtures and pure
normalization contracts that satisfy the normal architecture rules. The trial composition remains
disabled and is deleted once equivalent Phase 2–5 Slack/Notion production paths exist. Its owner is
the requesting project/change owner; removal evidence is a green production source-to-Think canary
through the governed readiness path.

Resume from the current PR 2D-local position. Do not mark Jira live qualification complete, do not
promote `source_ingestion_v1` routes, and do not treat the trial's direct Evidence route as an
authorization precedent. Slack and Notion become later connector work packages under the original
plan, with their live access, revocation, custody, grounding, RLS and activation gates intact.
