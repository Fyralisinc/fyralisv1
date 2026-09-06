# Slack and Notion expedited end-to-end trial plan

- Status: execution authorized by Sarthak Sharma, requesting project/change owner. TRIAL-1 durable
  acquisition, TRIAL-2 normalization/sealed-spool and TRIAL-3 canonical-import boundaries are
  implemented locally as of 2026-09-06. TRIAL-4-local and the provider-free TRIAL-5 simulator
  composition are also implemented. The read-only OWNER-SANDBOX provider path and complete
  provider-free Think drain passed on 2026-09-06. The separately authorized one-batch OWNER-SANDBOX
  Notion and Slack Codex canaries also passed as two separately authorized one-batch runs on
  2026-09-06. A purpose-built 10,000-message/four-year Slack plus 18,000-block Notion scale run
  subsequently passed capture, canonical import, exact mandatory-context preflight and one
  provider-free Think batch. A fresh V2 rerun then passed the same scale with source-scoped actor
  grounding and 10,000 independent curated Project bindings, exact reversed-input replay and one
  bounded provider-free Think batch. TRIAL-6A through TRIAL-6C add provider-free discovery,
  secret-reference-only onboarding and selected private Slack capture. TRIAL-6D adds opt-in bounded
  acquisition concurrency across independent Slack conversations and selected Notion roots while
  preserving sequential pagination within each resource. TRIAL-6E adds opt-in shared request-start
  pacing and now passes a 48,000-block real-Notion synthetic owner-sandbox rehearsal. TRIAL-6F makes
  the controlled company handoff executable with hidden direct-token input, an encrypted local
  vault, protected inventory/config activation, a complete environment/database doctor, an
  operator-visible Slack-export fallback and a full-plan live Think drain guarded by exact egress
  and physical-call acknowledgments. Customer-data access and production operation remain external
  gates.
- Timebox: approximately 20 hours to a controlled company-data trial.
- Purpose: acquire and normalize a large, multi-year Slack/Notion corpus reliably, prove the
  complete V1 Evidence/Object/Think path on a staged cohort, and make the expensive model drain
  resumable and independently auditable.
- Claim boundary: this is a disposable, operator-run trial lane. It is not Phase 2–5 production
  ingestion, a production security qualification, a reusable customer connector release, or
  authorization to expose results to users.
- Governing production plan: `docs/plans/fyralis-v1-ingestion-production-readiness-plan.md` remains
  authoritative for production. This plan temporarily reorders local work; it does not weaken or
  close any production gate.

## 1. Fastest reliable outcome

The trial succeeds through four separately resumable commands, each with a sealed input/output
manifest and no secret or customer-content logging:

```text
Slack read API                    Notion read API
  auth.test                         users/me
  conversations.list               search/retrieve pages
  history + thread replies          recursive block children
           \                       /
            -> immutable content-addressed raw capture
                    -> durable raw manifest/checkpoints
                    -> strict NormalizedObservationV1 spool
                    -> complete normalized manifest and replay audit
                    -> Slack EvidenceCandidate / Notion DocumentOccurrence
                    -> canonical V1 Evidence + exact source-reference Object binding
                    -> frozen corpus/cohort and model-cost plan
                    -> existing assimilation worker and Semantic Loop (Think)
                    -> restartable State/Memory/run receipt inspection
```

Historical data is the success path for both providers. Slack signed events and Notion webhooks
are not on the critical path: the simulator exposes Slack live events, but a fresh installation
receives no historical webhook replay, and the simulator's Notion emit integration is not the
dependable backfill path.

Acquisition, normalization, canonical import and Think never run as one streaming command. The
entire selected source corpus is captured and normalized first. Its counts, hashes, coverage,
errors, truncations and estimated model batches are accepted before the first paid model call. A
small representative cohort then runs through Think; the full drain begins only if that canary is
green. An ingestion failure therefore cannot consume model budget, and a model failure never
requires another provider pull.

The trial preserves the production *stage boundaries* but does not force Slack or Notion through
the Jira-only `NormalizedEnvelopeV1`, PR 2B memory custody fakes, or PR 2D's fail-closed
`source_ingestion_v1` route. It uses durable local raw objects and an append-only normalized spool,
then the established direct V1 Evidence/document paths. This proves the large-corpus semantic
product flow and the contracts on either side of future S3/Kafka adapters; it does not prove the
production transport/readiness implementation.

Actual MinIO/Kafka are an optional, non-critical shadow assay after the complete simulator and
canonical-import gates pass. They must never sit between the frozen corpus and tomorrow's Think
run. Bringing real broker/object-store clients into V1's critical path now would require new runtime
dependencies, product selection, persistent offsets/leases and generalization of the current
Jira-shaped Phase 2 coordinator. That work cannot be qualified safely inside this timebox and adds
no model-layer evidence.

## 2. Current repository facts

Already implemented and reused unchanged:

- canonical `EvidenceCandidate` identity/digest and PostgreSQL Evidence append;
- exact source-reference Object registration, binding, Retrieval and trusted admission;
- restart-safe assimilation/reconciliation, fixed-count batching and State/Memory persistence;
- the opt-in `CodexCliProvider` and scripted provider;
- strict migration tooling and disposable PostgreSQL test support;
- structural document normalization and durable document-section routing for large Notion pages;
- donor-import guards and the Jira production-readiness route fence.

The complete operator composition, simulator proof, source-specific live canaries, large-source
rehearsals and direct-token company handoff now exist. Remaining inputs are external facts rather
than missing repository implementation: company consent and scope, provider credentials/access,
the company's Slack API tier or authorized export, model-data-egress authority, host capacity and
retention/destruction instructions.

The donor Slack/Notion connectors are reference material only. Their useful source identity,
pagination and normalization behavior may be re-expressed in small V1 modules, but V1 will not
import the donor, run its Observation writer, copy its batching/coordinator, or depend on the donor
repository at runtime.

## 3. Trial contract and semantic boundary

`NormalizedObservationV1` is a closed, strict JSON contract owned by `fyralis.ingestion`. It is not
the donor's Kafka `NormalizedEnvelope`. Every observation points to an exact content-addressed raw
object in the sealed trial capture. It contains:

- schema version and source type;
- trusted tenant, source-instance and installation-generation assertions that the trial runner
  verifies against its local run manifest;
- provider item ID, provider revision ID and immutable-event identity;
- a discriminated Slack-message or Notion-document payload, normalized nonblank content and source
  locator;
- source-created/source-updated timestamps and author locator when present;
- a typed source-container claim: provider namespace, stable provider ID, source-provided display
  name and V1 Object kind;
- a tuple of sorted source attributes; and
- the exact raw-object key/digest and normalizer version. Raw payload bytes do not become Evidence
  identity and are not printed.

The observation-to-Evidence adapter:

1. reloads the exact trial manifest rather than trusting tenant/source fields alone;
2. rejects a source, workspace, channel or page outside the allowlist;
3. renders a stable source-context header plus source text, then creates either one deterministic
   Slack `EvidenceCandidate` or a Notion `DocumentOccurrence` containing the complete bounded block
   tree;
4. uses an immutable-event item key that includes the provider revision for this one-shot trial,
   avoiding unsupported edit/delete reconciliation;
5. registers or reuses the source container through an exact provider source reference;
6. appends Slack through the ordinary direct Evidence path, and Notion through the existing
   structural document normalizer/ledger so large pages become stable bounded section Evidence;
7. immediately binds each inserted Slack item or Notion section using the provider source
   reference, then releases the Notion document route; and
8. permits the runner to start/drain Think only after an audit proves every routed Evidence in the
   run has exactly one trusted container binding; actor and unambiguous catalog bindings are
   additional resolved context. No worker runs concurrently with append/bind in this trial lane.

For Slack the source container is a channel (`slack.channel.id`, V1 `OTHER` Object). For Notion it
is a page (`notion.page.id`, V1 `DOCUMENT` Object). This establishes safe, deterministic Think
subjects without guessing projects or people. It does not claim that a channel or page is the
ultimate business Object model, and it does not replace the production typed-primary-claim work.

The source-context header is an adapter rendering of provider-returned metadata, not a claim found
inside the message/page prose. The container binding receipt is labelled
`trial-source-reference-v1`. The 2026-09-06 trial-grounding amendment also registers one
source-instance-scoped Person Object for every source-reported author locator and binds that actor
from an explicit source-context span. It does not merge Slack and Notion identities. An optional,
digest-committed operator catalog may label those actors and seed a small set of typed Objects and
aliases; only longest, non-overlapping, unambiguous exact mentions bind. Ambiguous aliases abstain,
and there is no fuzzy, probabilistic or model-driven Object creation.

### Durable trial custody and spool

The capture root is an explicitly supplied directory outside the source tree. Raw provider
responses are written atomically as `raw/<sha256>.json`; a strict append-only receipt records source,
resource, cursor, response digest and fetch status. Cursor advancement occurs only after the raw
object and receipt are durable. Normalization reads only those objects and writes deterministic
length-delimited observation records plus a manifest containing record count, ordered record
digests, source coverage, skips, truncations and a whole-spool digest. Reopening the same completed
capture verifies every byte before use.

This is deliberately a local implementation of the same object-custody/message-boundary concepts,
not an S3/Kafka claim. Its interfaces must remain narrow enough that later S3 and Kafka adapters can
replace the filesystem object store and spool without changing provider normalization or the V1
adapter.

## 4. Provider scope

### Slack

Implement only:

- bearer-token `auth.test` preflight;
- cursor-paginated `conversations.list`, with explicit public/private/IM/MPIM discovery modes;
- a fail-closed user-token check whenever private-channel or direct-message discovery is requested;
- an explicit channel-ID allowlist;
- bounded `conversations.history` plus `conversations.replies` for selected thread parents;
- an explicit oldest timestamp plus high but finite per-channel/page/message/request bounds;
- retry of transport/5xx failures and exact `429 Retry-After` handling;
- current snapshots of ordinary nonblank messages, including edited timestamp when present;
- stable channel/message/revision identity and safe skip receipts for unsupported/empty subtypes.

TRIAL-6A does not implement OAuth UI/callbacks or direct-message capture. A later separately tested
TRIAL-6 boundary may use a consenting user's OAuth token for explicitly selected private channels,
DMs and group DMs. It must never claim workspace-administrator visibility into conversations that
the authorizing user cannot see. Files, reactions as separate signals, deletes, edit reconciliation,
webhooks and continuous polling remain excluded. History is allowed only when every conversation ID
is manifest-allowlisted and the token is authorized.

Slack's current documentation applies a one-request-per-minute and 15-message page limit to many
non-Marketplace history/replies installations. At that rate, even ideal continuous acquisition is
only 900 messages per hour per method/workspace, so a multi-year workspace may be impossible to
pull before the trial. Preflight must identify the installed app class and observed response limits.
If the company app has the higher internal/Marketplace behavior, use the API with checkpoints. If
it has the restrictive behavior, the recommended large-history input is an authorized Slack export
captured into the same raw-object contract; use the API for identity/current-window validation.
An export path is reported separately and never described as API backfill.

### Notion

Implement only:

- bearer-token `users/me` preflight;
- explicit page-ID allowlisting, with page retrieval and search used only to fetch or inventory
  accessible pages when needed;
- page metadata and cursor-paginated recursive block-child reads;
- deterministic plain-text rendering for common text, heading, list, to-do, quote, callout, code and
  table-row blocks;
- high but finite recursion, block, page and character limits with a visible truncation receipt;
- request timeout, bounded retry and exact `429 Retry-After` handling;
- one current immutable snapshot per selected page keyed by `last_edited_time`.

Do not implement comments, database/data-source semantics, page deletes/archives, incremental sync,
webhooks, unsupported media extraction, attachments or complete permission reconstruction. The
selected page allowlist may be large, but it remains explicit and sealed in the manifest.

Notion returns only content shared with the integration, and nested content requires recursive
block-child pagination. A `403` or `404` is reported as inaccessible/unknown and never inferred to
be deletion.

## 5. Trial safety contract

The executable must be impossible to confuse with a deployed role:

- it lives behind an explicit trial command and is never composed by `fyralis role run` or Helm;
- all source and Think switches default off;
- credentials are accepted only through hidden prompts or environment-variable references and are
  never accepted as command-line values, echoed, included in exceptions or committed; provider
  tokens persisted for restart are GPG/AES-256 encrypted in a mode-0600 local vault;
- real credentials must be entered by the owner in the local shell/secret mechanism, not pasted
  into chat;
- every run requires a fresh, single-company database and one explicit tenant ID;
- every run requires a fresh capture directory on an encrypted local volume with enough measured
  free space for the bounded raw corpus and normalized spool;
- provider base URLs have no executable default: simulator runs must supply explicit loopback URLs,
  while live runs must supply the exact official HTTPS roots plus an explicit `--live-provider`
  acknowledgment;
- discovery/dry-run performs no Evidence append and no Think;
- capture, normalization, canonical import and Think are separate commands; a later stage accepts
  only the exact completed manifest digest from the prior stage;
- Think cannot start until raw/normalized counts, skips, truncations, binding coverage, pending-route
  count, batch count and estimated prompt characters have been written to a frozen preflight
  receipt;
- no Think worker runs concurrently with acquisition, append or binding; the runner audits complete
  bindings before it composes the Think stage;
- Think requires a second explicit acknowledgment that selected content may leave the machine for
  the configured model provider;
- maximum sources, channels, pages, items, characters, provider calls and model calls are hard
  bounds;
- a model call cap stops only before claiming the next batch; committed and retryable V1 workflow
  state remains restartable from the same frozen database and spool;
- receipts contain IDs, digests, counts, cursors, failure categories and truncation facts, never
  tokens or full content;
- the trial serves no users and offers no query endpoint; results are inspected only by the
  requesting operator;
- data retention and database destruction are agreed before company credentials are used.

This lane uses tenant-wide `AccessLabel` only inside the isolated one-company database. It does not
have the Phase 5 mutable access overlay, RLS proof or revocation fences. Consequently it may ingest
private/direct Slack conversations or restricted Notion pages only when the company has approved
model processing, each private resource is explicitly selected, and Slack DM access is limited to
separately consenting users. It must not ingest multiple tenants in one database or any data not
approved for the selected model provider.

## 6. Implementation boundaries and gates

Each boundary is tests-first, self-reviewed, documented and committed separately.

| Boundary | Target elapsed time | Adds | Gate | Explicitly does not add |
|---|---:|---|---|---|
| TRIAL-0R plan | 0.5 h | This revised large-corpus plan and the S3/Kafka decision | Plan separates full capture, sealed import and paid Think | Source code or external access |
| TRIAL-1 durable acquisition | 4 h | Strict credential/config types; bounded stdlib HTTP; content-addressed raw store; durable cursor/receipt; Slack API/export and Notion read clients | Tests cover atomic object-before-cursor ordering, restart, auth rejection, pagination, 429, timeout/5xx retry, malformed JSON, allowlists, Slack threads and nested Notion blocks | Evidence, donor import, OAuth, webhooks or Think |
| TRIAL-2 normalization/spool | 3 h | Strict `NormalizedObservationV1`; Slack message and structural Notion-page normalizers; deterministic append-only spool and final manifest | Golden/replay tests prove Unicode/time normalization, deterministic order, exact raw linkage, empty/unsupported handling, stable repeated normalization and tamper rejection | Provider access, canonical DB writes or Think |
| TRIAL-3 canonical bulk import | 4 h | Slack Evidence and Notion document adapters; source registration; Object registration/binding; document route release; cohort selection; preflight/cost receipt | Disposable-Postgres tests prove replay, exact binding coverage, no unbound claims, document sectioning, large synthetic import throughput and identical corpus digest after restart | PR 2D readiness promotion, deployed workers, serving or live access |
| TRIAL-4-local provider-free control | implemented | Frozen exact batch/spend plan; exact Retrieval mandatory-context accounting; environment-only database reference; scripted no-change drain; hard prompt/call caps; pause/resume and content-free receipts | Disposable PostgreSQL proves exact byte-digest handoff, no-claim preflight, rejection before claim when a batch exceeds bootstrap capacity, complete scripted accounting, fixed membership, restart and zero State effects/external calls | External model, paid call, data egress or model-quality claim |
| TRIAL-4-live model execution | source-specific owner-sandbox canaries passed; full company execution is externally gated | Existing Codex model lane, exact egress acknowledgment and an exact frozen-preflight physical-call-ceiling acknowledgment; omission of an optional batch limit drains all pending frozen batches | Historical isolated canaries completed successfully; tests prove partial/resumed multi-batch drain with exact membership/accounting and no trial-only one/five/25 ceiling | Unacknowledged egress/spend, production activation or a model/provider other than the existing lane |
| TRIAL-5 simulator E2E | implemented | Reproducible runbook and opt-in loopback-only gate against `/home/sarthak/spammer`; deterministic ingestion-scale corpus and large synthetic rehearsal | Complete capture/normalize/import/preflight/scripted-Think is green; replay is required before Think claims; acquisition/import throughput and projected model calls are measured before live use | Company data, external model or production claim |
| TRIAL-6A safe discovery | implemented locally | Bounded Slack public/private/IM/MPIM and Notion shared-page inventory; explicit human-user token check; canonical JSON POST; disabled configuration generation and mode-0600 collision-safe output | Sanitized HTTP tests prove pagination, stable ordering, workspace/user identity, token omission, undiscovered-resource rejection and private-output permissions; architecture/contracts/types remain green | OAuth, callbacks, tunnels, provider writes, DM capture, database or Think |
| TRIAL-6B OAuth onboarding | implemented provider-free | Minimal V1-owned loopback Slack/Notion start/callback service, one-time provider-bound state, exact redirects, customer-owned Slack user-scope manifest, private temporary token storage and escaped resource-selection UI that emits disabled configs | Mock OAuth success/denial/replay/wrong-workspace/scope/secret-redaction, discovery/selection and loopback/session/origin tests pass; executable diagnostics reveal no credentials | Real provider or tunnel execution, multiple Slack consenting users, company data, paid Think, donor imports or production deployment claim |
| TRIAL-6C private capture | implemented provider-free | Explicitly selected consenting-user Slack private-channel/DM/MPIM capture through the existing sealed trial path; public-only configuration/digest behavior remains compatible | Sanitized mocks prove user-token enforcement, selected-ID metadata custody, typed conversation containers and thread-parent deduplication; the sibling spammer's 21 two-token/conversation tests pass, and a disposable live-local run sealed/replayed/imported 373 DM/MPIM Evidence with 746 bindings before one five-route scripted Think batch | Arbitrary employee DMs, multi-user token aggregation, implicit scope broadening, webhooks, real provider access or production authorization |
| TRIAL-6D bounded acquisition concurrency | implemented provider-free | Explicit one-to-16 acquisition-worker limit; concurrent independent Slack histories/replies and selected Notion roots; atomic shared HTTP/message/block budgets; deterministic sealed resource ordering | Barrier tests prove two roots overlap only when configured; existing pagination, private capture, normalization, onboarding and source-trial regressions remain green | Concurrent pagination within one resource, distributed workers/leases, provider-limit bypass, Kafka/S3 runtime, company data or production throughput claim |
| TRIAL-6E provider request pacing | owner-sandbox synthetic live qualified | Optional zero-to-60-second minimum interval shared by all request attempts from one source client; monotonic scheduling; default-zero digest compatibility | Concurrent fake-clock tests prove exact spacing; a real Notion synthetic run created then captured 48,000 blocks with two readers sharing 350 ms pacing, zero capture skips/truncations and exact credential-free replay | Dynamic rate adaptation, distributed quota coordination, customer-data throughput claim or production traffic |
| TRIAL-6F company handoff | implemented locally | Hidden direct-token entry; GPG-encrypted provider-token vault; token-free discovery/configuration; explicit activation; environment/database/disk/Codex doctor; composed Slack-export command; large-corpus contract ceilings; concise full-flow runbook; full live drain with exact call-ceiling acknowledgment | Encrypted-at-rest/wrong-passphrase/token-redaction, scope/config activation, positive Slack timestamp, API/export sealed replay, exact multi-batch live membership/accounting, architecture/contracts/lint/type/regression and disposable PostgreSQL handoff gates pass | Hosted secret manager/OAuth app, real company authorization or credentials, access overlays, production transport/deployment, continuous sync or production readiness |
| OPTIONAL-TRANSPORT-SHADOW | <=2 h, buffer only | Local MinIO/Kafka containers and byte/count round-trip of the frozen raw/normalized manifests | Shadow output exactly matches frozen manifest; failures do not block Think | Production adapters, offsets, deployed workers or canonical writes |
| OWNER-SANDBOX | provider path, large synthetic Notion ingestion and isolated Notion/Slack live-model batches passed | Owner's real tokens and explicitly allowlisted synthetic/sample content | Read-only auth/inventory, 48,000-block Notion capture, normalize, sealed replay, canonical import, provider-free Think and one explicitly acknowledged live-model batch per source pass | Company data, automatic paid continuation or full backfill |
| COMPANY-TRIAL | separately elapsed | Consenting company's credentials/export and sealed scope | Full selected capture/normalization completes; canonical preflight accepted; staged Think canary then capped/full drain | Production activation, serving or Phase 5 claim |

TRIAL-1 implementation evidence is limited to sanitized/provider-free tests. It provides strict
disabled-by-default configuration and environment-secret references, bounded read-only HTTP,
allowlisted Slack history/thread acquisition, an already-extracted Slack export reader, allowlisted
Notion page/recursive-block acquisition, and local content-addressed raw custody with exact
configuration/generation fencing. Raw bytes are durable before a content-free receipt, and the
receipt is durable before its cursor.

TRIAL-2 seals each completed acquisition to the exact authority, resource set, receipt chain and
raw-object digests before normalization. It adds a strict versioned `NormalizedObservationV1`,
source/payload/container identity checks, Slack message and depth-first structural Notion document
normalizers, and a deterministic length-delimited observation spool. Repeated equal normalization
is idempotent even when raw lineage is volatile; equal source identity/revision with different
normalized content fails closed. The spool manifest pins authority, ordered observation identities,
wire digests, skip/truncation accounting and the complete spool digest. Immutable fixtures and
provider-free replay/tamper tests qualify only this local boundary. There is still no operator
command, observation-to-Evidence adapter, canonical import, database write, Object binding, model
call, Think activation or live-provider qualification.

TRIAL-3 additionally binds the normalized spool to the exact capture digest and provides a pure
Slack-Evidence/Notion-document adapter plus a local-only canonical importer. The importer performs a
complete no-write count/size bound first, registers existing V1 source descriptors and exact
source-container Objects, appends only through the existing Evidence/document ledgers, binds every
routed Evidence to the exact source reference, and releases a Notion aggregate route only after all
of its sections are bound. Bounded parallel workers reduce connection-bound import time without
bypassing canonical writers; interruption replays the same deterministic commands. Its immutable,
content-free receipt pins input capture/spool digests, corpus digest, source/time/count distribution,
skip/truncation facts, exact binding/route coverage, a source-balanced cohort, fixed-count batch plan,
Evidence characters/bytes and a trigger-Evidence-only token upper bound. Complete Retrieval/context
prompt size and paid-model cost remain a TRIAL-4 preflight responsibility. There is still no operator
CLI, model call, Think activation, live provider access, migration or production-readiness claim.

TRIAL-4-local now adds a separate operator command for read-only Think preflight and provider-free
scripted drain. Each handoff requires the exact SHA-256 of the preceding content-free receipt. The
preflight claims no route: it freezes deterministic pending-route/Evidence membership, fixed-count
batches, trigger sizes, the exact mandatory Retrieval cost of Evidence plus locators, distinct
source descriptors and bound Objects, current semantic budgets, worst-case physical calls, enforced
rendered-prompt characters and estimated input tokens. It rejects the plan before writing a receipt
when any batch exceeds the configured Retrieval bootstrap budget. The corrected active receipt is
`trial-think-preflight-v2`; V1 remains parseable only as historical evidence and no controller
executes it. The drain uses the existing runtime composition,
fixed-count worker, Codex prompt renderer and evaluation hard-cap adapter, but delegates every turn
to a local `no_change` fake. It can pause and resume only at complete frozen batch boundaries;
published batches must be an exact prefix. Its receipts include only IDs, digests, counts and call
sizes. It has no external-provider selector, performs zero subprocess/model calls and creates zero
State effects.

TRIAL-4-live initially had an explicit one-batch command with no model or fallback selector. It
required a positive data-egress flag, accepted only an exact frozen preflight digest, ran exactly
one pending batch, enforced at most five physical calls and 60,000 rendered prompt characters per
call, and wrote a content-free V1 result receipt. The 2026-09-06 OWNER-SANDBOX canary sent the first ten frozen
Evidence through the existing `gpt-5.6-sol`/medium State-only lane. One search turn and one
finalization turn completed, all ten routes published, three supported State effects were recorded
across three Objects, and five batches remained pending. Frozen canonical ordering made all ten
members Notion-derived, so that run alone proved only the live Notion semantic handoff. The process
stopped there.

TRIAL-6F supersedes that artificial trial-volume limit for new execution while retaining V1
receipts as history. The V2 live receipt permits all pending frozen batches, or an explicit optional
partial count, and derives its model-call bound from the existing five-call-per-batch Semantic
configuration. The operator must acknowledge that exact derived ceiling as well as data egress
before the first call. Omission of the optional batch count drains the full frozen plan; it does not
automatically authorize company content, model access or cost.

A separately authorized fresh Slack-only database then imported the same sealed 28-observation
Slack spool as 28 canonical Evidence and froze three batches. Its first ten-Evidence batch completed
with one search and one finalization call, rendered 24,054 and 31,793 prompt characters, published
exactly ten Slack routes, and created three supported State effects across the three channel Objects.
Those effects materialized thirteen coherent attributed entries plus two relevant open
Investigations. Eighteen routes/two batches remained pending. The disposable database was destroyed
after review, so this is source-specific qualification evidence rather than a persistent continuation
point. Any broader drain still requires a newly frozen run and separate authority.

TRIAL-5 adds explicit `capture-normalize` and `import` operator stages without adding another
runtime path. Strict JSON configuration carries only an environment-secret reference; the token is
resolved at the last responsible moment and never appears in command arguments or receipts. A
sealed rerun verifies the source type, complete custody/spool bytes and exact authority-bearing
configuration before reusing artifacts without provider access. The opt-in E2E test refuses
non-loopback providers and non-synthetic tenant names, then composes both actual mock HTTP servers
through canonical import, exact preflight and the existing local no-change Think controller. It has
no sibling-repository Python import or deployed-role effect.

The 2026-09-06 large synthetic rehearsal selected 14 readable public Slack channels and 1,362
Notion pages. It sealed 2,246 Slack plus 1,362 Notion observations in 10.48 and 48.16 seconds,
respectively; four-worker canonical import produced exactly 3,608 Evidence/bindings/pending routes
in 180.94 seconds; and preflight covered 361 ten-item batches in 1.21 seconds. The complete scripted
drain published all 3,608 routes in 1,100 seconds with 361 local calls, zero retryable/failed batches,
zero external calls and zero State effects. The preflight's worst case remains 1,805 physical calls
and 27,075,000 estimated input tokens, so this result does not authorize or economically qualify a
full paid drain. A separate 12-observation opt-in E2E rerun proved sealed capture replay, identical
canonical-import replay and one scripted batch in 5.38 seconds. Simulator preparation itself was
non-green because an unrelated Mercury seed collided after the requested Slack/Notion corpus had
already replayed; that sibling-repository defect is a recorded limitation, not a green claim.

A second purpose-built scale profile then generated exactly 10,000 Slack messages across five
channels and four years, plus three Notion pages containing 6,000 blocks/4.8 million source
characters each. Capture sealed all 10,000 Slack observations and all three Notion observations
with zero skips or truncations. The final-candidate four-worker canonical import completed in
358.38 seconds at a 293,664 KiB maximum resident set and wrote exactly 15,940 Evidence, bindings and
pending routes:
10,000 Slack Evidence plus 1,980 bounded sections for each Notion page. No Evidence was blank or
over 8,000 characters. The first ten-item Think plan exposed a previously underestimated mandatory
Retrieval context and failed closed before a model call; the corrected preflight now includes every
cost Retrieval enforces. Reverse-order same-database import replay reproduced the exact receipt in
244.55 seconds. A fresh V2 five-item plan measured a maximum 16,659 mandatory characters under the
20,000-character cap, and one real provider-free assimilation batch completed with one local call,
zero external calls/failures/State effects and a 23,206-character rendered prompt.
After the V1/V2 compatibility refactor, the final code resumed the exact same plan at its next
complete batch and rendered 42,132 characters under the 60,000-character cap, again with one local
call and zero external calls/failures/State effects. Ten routes were published in total and 15,930
remained pending.
Import replay was intentionally attempted after that route publication and rejected because the
import audit requires every imported route still pending. Therefore deterministic import replay
must run before any Think stage; the earlier byte-identical replay proof remains valid, while this
post-claim rejection is fail-closed ordering evidence rather than replay success.

After the grounding amendment, a new fresh-database rehearsal reused the same sealed scale corpus
with provider processes stopped and credential variables absent. The Slack and Notion spools again
verified at 10,000 and three observations. The corrected synthetic catalog deliberately selected a
Project phrase present once in every Slack message body rather than the source-container title:
container-title spans are reserved, so the resolver correctly refused the first overlapping catalog
choice. Fresh V2 import produced 15,940 Evidence, 11 Objects and exactly 41,880 resolved bindings:
15,940 source containers, 15,940 source-scoped actors and 10,000 curated Project mentions. It took
approximately 14.6 minutes locally; reversed-input replay took approximately 9.5 minutes and emitted
byte-identical receipt SHA-256 `f02fed286cc64c4f49018e1b2129af9d0defa3092e8a79678fba477edf8c3057`.
No Evidence was blank or exceeded 8,000 characters, and no current binding was ambiguous.

Exact V2 preflight covered all 3,188 five-item batches in 2.92 seconds. The largest mandatory
context was 16,962 characters under the 20,000-character bootstrap cap; the largest trigger was
16,444 characters. One provider-free batch completed in 16.77 seconds with one scripted call, zero
external calls/failures/State effects and exactly five published routes, leaving 15,935 pending.
The unchanged conservative full-plan ceiling remains 15,940 physical calls and 239,100,000 estimated
input tokens. This is local correctness and restart evidence, not provider throughput, paid-drain
authorization, a production SLO or company-data qualification.

The 2026-09-06 owner-sandbox qualification used one rotated Slack bot token and one Notion internal
connection token from a protected file outside the repository. Exact read-only identity and access
checks selected three public bot-member Slack channels and five child Notion pages. Slack sealed 28
observations; the first Notion attempt failed closed because equivalent compact and hyphenated UUID
spellings compared unequal. That failed generation remains preserved. A tests-first canonical UUID
repair and a fresh installation generation then sealed five Notion observations. Both sources
replayed byte-identically with credentials absent. Canonical import replayed byte-identically and
produced 54 Evidence, 8 exact source-reference Objects, 54 current bindings and 54 pending routes.
The six-batch provider-free drain completed with six local calls, zero retries/failures/external
calls/State effects and no remaining route. Its conservative preflight ceiling was 30 physical
calls, 1,800,000 rendered prompt characters and 450,000 estimated input tokens. No live model,
company data, provider write, production transport or deployment was used or qualified.

The engineering critical path is approximately 16 hours before owner credentials, leaving about
four hours for integration surprises and the owner sandbox. Company acquisition time is additional
and depends on provider volume/rate limits; it can start as soon as TRIAL-1 passes and run while
later local work continues against the simulator. If canonical import is not green by hour 12 or the
simulator path is not green by hour 16, skip the optional MinIO/Kafka shadow and reduce unsupported
content breadth—not custody ordering, manifest verification, tenant/source checks, idempotency,
binding coverage or paid-Think gates.

## 7. Target package map

```text
src/fyralis/ingestion/observation.py
    strict NormalizedObservationV1 contract and deterministic wire/identity functions

src/fyralis/connectors/http.py
    minimal bounded stdlib JSON transport shared by these two clients only

src/fyralis/connectors/runtime/trial_files.py
    content-addressed atomic raw objects, append-only receipts/checkpoints and capture sealing

src/fyralis/connectors/runtime/trial_spool.py
    deterministic staged observation records, sealed length-delimited replay and manifest

src/fyralis/connectors/slack/{types,client,normalizer}.py
    Slack API/export read contract and provider-record -> observation

src/fyralis/connectors/notion/{types,client,normalizer}.py
    Notion read/config contract, page assembly and provider-record -> observation

src/fyralis/ingestion/trial_adapter.py
    future TRIAL-3 pure Slack-Evidence/Notion-document adaptation

src/fyralis/app/source_trial.py
    top-layer stage manifests, bulk import, exact source-reference binding and provider-free control

scripts/run_source_trial.py
    explicit API/export capture, normalize, import, Think-preflight, scripted and acknowledged
    complete live-drain stages

scripts/run_trial_credentials.py
    hidden Slack/Notion token input and GPG-encrypted local-vault checks

scripts/run_company_trial_handoff.py
    protected live inventory, reviewed configuration/activation and complete environment doctor

tests/ingestion/test_trial_observation.py
tests/connectors/test_trial_file_custody.py
tests/connectors/slack/*
tests/connectors/notion/*
tests/app/test_source_trial_postgres.py
tests/e2e/test_spammer_slack_notion_trial.py
tests/.../fixtures/{slack,notion}/
docs/examples/{slack,notion}-source-trial-config.json
docs/runbooks/slack-notion-source-trial-v1.md
docs/runbooks/company-slack-notion-handoff-v1.md
```

Dependency direction is:

```text
foundation + evidence <- ingestion <- connectors/runtime <- app/source_trial <- script
objects + workflows + providers + local durable files -------------------^
```

`ingestion` does not import `connectors`, and provider packages do not import Evidence, Objects,
workflows, app or donor modules. App is the only composition layer allowed to join those contracts.
The architecture check must reject `fyraliscore`, `services.*`, `lib.shared.*` and
`lib.observability.*` imports in every new runtime file.

## 8. Acceptance sequence

### Simulator

1. Reset and prepare a medium deterministic spammer company, then repeat the no-model acquisition
   and import gates at the largest practical simulator size.
2. Start Slack and Notion mocks on their documented loopback ports.
3. Capture all manifest-selected channels/pages to a fresh raw directory; interrupt mid-page and
   mid-channel, resume, and verify raw count/digest equality with an uninterrupted reference.
4. Normalize the sealed raw capture twice into separate spools; require byte-identical observation
   order, counts and whole-spool digest.
5. Import one spool into a fresh disposable V1 database with Think off. Verify every routed Slack
   Evidence and Notion section has exactly one resolved container source-reference binding, every
   author-bearing item has its source-scoped actor binding, catalog collisions abstain, and every
   Notion document route is released only afterward.
6. Generate the corpus preflight: source/time distribution, raw/normalized/Evidence counts, skips,
   truncations, duplicate/conflict counts, pending routes, batch plan, prompt-character estimate and
   configured physical-call ceiling.
7. Replay capture, normalization and import before any Think claim and verify no duplicate raw
   object, observation, Evidence, Object, binding or route. Once Think publishes a route, the strict
   import audit is expected to reject a later import replay.
8. Run the scripted provider first over one planned batch, then over any separately accepted larger
   provider-free drain, to prove route selection, fixed batch membership, restart and terminal
   accounting without external model cost.
9. Arm 429, revoke a token, return malformed JSON, tamper with one raw object/spool record, exhaust
   disk-space preflight and interrupt after one append; verify bounded fail-closed/resume behavior.
10. Run an opt-in Codex-CLI Think drain over the complete accepted synthetic plan after acknowledging
    the exact preflight physical-call ceiling. Stop on any unaccounted batch, protocol failure or
    unexpected repair spike.

### Owner sandbox

1. Owner enters tokens through hidden prompts into the encrypted local vault and approves exact
   resource IDs from protected discovery output.
2. Preflight only; compare returned workspace identities with the manifest.
3. Capture and normalize a moderate sample, inspect the sealed manifest, then import with Think off.
4. Inspect Evidence, document sections, bindings and the projected full-corpus call/character plan.
5. Enable the accepted Think plan after explicit data-egress and physical-call-ceiling
   acknowledgment.
6. Replay without provider reads, then destroy the sandbox database/capture as agreed.

### Company trial

Repeat the same artifact and commands with a new tenant, capture root and database. Capture and
normalize the complete agreed corpus before Think. Start canonical import with a manifest-selected
corpus spanning both sources and the history window. Review the full preflight and, after explicit
company/model authority, drain every pending frozen batch through the existing fixed-count workflow.
There is no trial-only batch ceiling. The full corpus stays frozen, so a restart never requires
another source read.

### Spend-protection gate

Immediately before paid execution, record the exact pending Evidence IDs, fixed batch membership,
mandatory Retrieval-context characters, rendered-prompt upper bound, maximum search rounds,
physical-call ceiling and
estimated token range. The estimate is planning evidence, not provider billing truth. After each
stage compare attempted/successful/repaired/failed calls, State effects and elapsed time with the
ceiling. Any non-green result stops while preserving the exact resumable workflow state. Requiring
the operator to repeat the frozen plan's exact derived physical-call ceiling protects against
accidental spend and remains stable across a partial or resumed execution. Each execution receipt
also records its smaller selected-batch maximum. Neither value imposes an artificial batch cap.

Do not change model prompts, Semantic contracts or State behavior for the trial. Preserve existing
fixed-count downstream batching. Import both completed sources into one fresh database and choose a
fixed batch size whose worst-case normalized trigger content fits the existing
bootstrap budget. If the projected call count or cost is unacceptable, do not begin live Think;
do not silently summarize, drop or merge source Evidence
to make the bill smaller.

Acquisition concurrency is an explicit installation limit, defaults to one for compatibility and
may be raised to four for the disposable large-corpus trial. Slack parallelizes complete histories
and complete reply threads across different selected conversations. Notion parallelizes selected
root page trees and claims each encountered block resource once when selected trees overlap. Cursor
pagination and nested traversal inside one claimed resource remain sequential so durable checkpoint
ordering is unchanged. All workers share exact atomic request and content-count bounds, and sealing
sorts the completed resource set. This reduces elapsed provider wait where the provider permits it;
it does not override `Retry-After`, provider quotas or the need for an authorized export when Slack's
history tier is intrinsically restrictive.

For live Notion capture, set `http_limits.minimum_request_interval_milliseconds` to `350`. The
shared monotonic schedule applies across every configured acquisition worker and every retry, which
keeps request starts below the currently documented average three-per-second connection limit while
retaining bounded `429 Retry-After` recovery. Zero remains the provider-free/default behavior and is
omitted from historical configuration authority; selecting a nonzero interval changes the authority
digest and requires a fresh capture root.

## 9. Blocking edge cases for tomorrow

Must be green before company data:

- invalid/revoked credentials fail without leaking the token;
- provider identity does not match the run manifest;
- a discovered resource is not automatically authorized;
- Slack and Notion cursor pagination terminates and cannot loop forever;
- a cursor advances only after its exact raw object and receipt are durable, and resume cannot skip
  or duplicate a page;
- `429 Retry-After`, timeout and transient 5xx handling are bounded;
- `403`/`404` never means delete;
- duplicate provider delivery and full command replay are idempotent;
- same identity/revision with different normalized content stops as a conflict;
- raw/spool corruption, incomplete manifests, count/digest mismatch and insufficient local disk
  stop before canonical import or model calls;
- empty/bot/system Slack events and unsupported/empty Notion blocks cannot create blank Evidence;
- Slack thread replies and nested Notion blocks are bounded and attributed to their container;
- timezone and Unicode normalization do not change identity on replay;
- oversized pages/messages are deterministically truncated or skipped with a receipt before model
  input limits are reached;
- no Evidence reaches Think without its exact source-reference binding;
- preflight accounts for Evidence content, locators, source descriptors and bound Objects, and
  rejects any fixed batch that cannot fit the configured Retrieval bootstrap budget;
- an interrupted ingest can resume without repulling already durable Evidence into another State
  effect;
- capture, normalize, import-only and Think-enabled modes cannot be confused;
- a paid run cannot exceed its exact call ceiling or silently advance to the next canary stage.

Deferred until the production plan resumes:

- permission revocation/narrowing after ingestion, RLS and multi-tenant serving;
- Slack deletes/edits, channel archive/move, complete threads/files/DMs and continuous events;
- Notion archive/delete, comments, databases/data sources, deep unsupported blocks and webhooks;
- production Kafka/S3 adapters, broker offsets, distributed provider leases, deployed workers and
  operational HA;
- production primary-Object readiness, authorization overlays and route promotion;
- broad backfill, capacity/SLO qualification and provider parity claims.

## 10. Fallback ladder

Fallbacks preserve the meaning of the evidence rather than disguising a partial run:

1. If workspace discovery is slow or rate-limited, require the complete approved Slack channel-ID
   and Notion page-ID manifests; do not broaden discovery.
2. If Slack's installation has the restrictive history limit, use an authorized company Slack
   export for the historical corpus and the API for identity/current-window validation. If no export
   exists, record the mathematically reachable API window and reduce the corpus honestly; never
   bypass `Retry-After` or claim complete history.
3. If a Notion block type is unsupported, record and skip that block while retaining the page's
   supported text and a truncation/coverage fact.
4. If provider capture succeeds but normalization/import/Think fails, retain the sealed prior-stage
   artifacts and resume only the failed stage; do not reacquire or duplicate Evidence.
5. If a live API cannot be made green, an operator-exported sanitized JSON fixture may prove the
   downstream bridge, but the receipt must say `offline_fixture`; it cannot be reported as a live
   provider success.
6. If the simulator path is not green, do not use company credentials.

## 11. Concrete external facts required before company Think

Immediately before real company access, the requesting owner must provide or confirm:

1. written company consent for this bounded read and model-processing trial;
2. the company display name, Slack team/workspace ID, complete allowed Slack channel IDs, Notion
   workspace identity, and complete allowed Notion page IDs;
3. read-only tokens installed with access to only those resources, entered outside chat;
4. whether the Slack app is Marketplace-approved, an internal/customer-built app subject to the
   restrictive history limit, or another class—and whether an authorized Slack export is available;
5. whether private Slack channels or restricted Notion pages are excluded (recommended: exclude
   both unless every item may be processed by the same trial principal and model provider);
6. the model provider/model and confirmation that all selected company content may be sent to it;
7. the full source date window, approximate Slack-message/Notion-page volumes and explicit
   acceptance of the preflight's computed model-call/token exposure; and
8. capture/database capacity, retention deadline and authorization to destroy the disposable
   database and trial outputs.

Recommended default: capture, normalize and import the complete explicitly approved corpus, review
the complete preflight, then run the full fixed-count Think plan after the exact physical-call
ceiling is accepted. Use one isolated tenant/database, no serving, encrypted local artifacts, and
delete the capture/database immediately after the accepted receipts and required diagnostics are
exported.

## 12. Replacement and cleanup accounting

- Added: two read clients, durable local trial custody/spool, a strict normalized-observation
  contract, pure adapters, an operator-only app composition, encrypted credential vault,
  activation/doctor and Slack-export commands, tests, receipts and runbooks.
- Modified: public connector/ingestion exports and architecture fixtures only as needed for these
  exact contracts. Existing Evidence, document, Object, workflow and model semantics are not
  changed.
- Superseded: the first thin direct-poller version of this expedited plan. The revised path captures
  and seals the full selected corpus before canonical import or paid Think. The content-only
  `trial-think-preflight-v1` plan is also superseded for execution by V2 mandatory-context
  accounting; V1 receipts remain historical evidence and are never upgraded in place. TRIAL-6F
  also supersedes plaintext disposable OAuth token storage, manual token-to-environment copying and
  the live V1 one-batch ceiling; the new vault/direct-token/V2 receipt path replaces them.
- Preserved: every historical migration/artifact, PR 0B–2D contract, the fail-closed
  `source_ingestion_v1` route, donor-import exclusion, direct synthetic/document behavior, existing
  fixed-count Think batching and every production gate.
- Retired or deleted now: plaintext trial-token writing, manual provider-token copying and new
  execution through the one-batch live V1 contract. Historical V1 receipts remain readable.
- Temporary owner and cleanup gate: the requesting project/change owner owns the trial command,
  local custody format and direct-route exception. Delete the trial composition and local-custody
  implementation after equivalent Slack/Notion source-to-Think canaries pass through the governed
  Phase 2–5 production path. Reusable strict provider clients, fixtures and pure normalizers may
  remain only after ordinary review and architecture checks.

## 13. Return to the production plan

After the trial, keep only reusable, reviewed provider clients, strict fixtures and pure
normalization contracts that satisfy the normal architecture rules. The trial composition remains
disabled and is deleted once equivalent Phase 2–5 Slack/Notion production paths exist. Its owner is
the requesting project/change owner; removal evidence is a green production source-to-Think canary
through the governed readiness path.

Resume from the current PR 2D-local position. Do not mark Jira live qualification complete, do not
promote `source_ingestion_v1` routes, and do not treat the trial's direct Evidence route as an
authorization precedent. Slack and Notion become later connector work packages under the original
plan, with their live access, revocation, custody, grounding, RLS and activation gates intact.
