# Fyralis V1 Fireflies ingestion plan

- **Date:** 2026-10-29
- **Status:** architecture direction approved by the project/change owner on 2026-10-29; FF1-local
  through FF8-local and the provider-free Fireflies live-runner composition are implemented, while
  live-provider and later boundaries remain separately scoped
- **Target:** Fireflies.ai GraphQL API and Webhooks V2, provider-free qualification first
- **Governing product plan:**
  [`fyralis-v1-product-completion-execution-plan.md`](fyralis-v1-product-completion-execution-plan.md)
- **Governing ingestion plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)
- **Donor use:** the local `fyraliscore` Fireflies research and connector are read-only historical
  input. They are not an implementation source of truth and must not be imported.

### 2026-11-14 production lifecycle update

Production onboarding now owns exact local disconnect, guided removal of the customer-managed
Fireflies webhook, and independent retirement of API and signing secrets. Webhook ingress requires
the exact durable lifecycle before and after custody. Successor reconnect, target-deployed recovery
and refreshed live delivery proof remain open.

## 1. Purpose

### Native restoration lifecycle — 2026-11-06

The approved native-ingestion restoration supersedes Fireflies source MCP, including connection
verification and onboarding preview. GraphQL principal verification and bounded discovery, exact
raw custody, signed webhook wake-ups and native meeting-dossier normalization are the sole active
Fireflies acquisition path. No native/MCP fallback or compatibility flag is retained.

Before implementation, the affected producer/consumer inventory is:

- **Added:** a source-local import-boundary regression gate for native-only Fireflies acquisition.
- **Modified:** Fireflies package exports, this plan and the native qualification runbook; the
  historical MCP plan/runbook receive an explicit superseded notice.
- **Superseded:** MCP qualification, capability ownership, connection verification and bounded
  onboarding-preview contracts, including their public source-local exports.
- **Retired/deleted:** `fireflies/mcp_{types,ingestion,adoption,onboarding_preview}.py`,
  `run_fireflies_mcp_live_qualification.py`, their four active test modules and unused sanitized
  MCP contract fixtures. Git history and the preserved reference branch retain implementation
  history; no failed-run bundles or qualification receipts are deleted.
- **Preserved:** native client, types, normalization, access, governed acquisition, custody,
  webhooks, document adaptation/composition and native capture/replay runner/tests. This includes
  exact numeric discovery/hydration identity dates versus descriptive `dateString`, nullable
  `fred_joined`, ordered keyword lists, independent transcript/analysis revisions, explicit parked
  outcomes, custody-before-progress and access/lifecycle fencing learned during qualification.
- **No change:** canonical Evidence contracts/writer, schemas, migrations, raw topics, deployment
  configuration, model/provider MCP Search, Think, live credentials and production activation.
  No active Fireflies source-MCP configuration exists outside the removed runner contracts.

Shared-seam owner: the native-ingestion integration owner. No shared runtime edit is required:
the global connector exports already expose only native Fireflies contracts and the generic MCP
scheduler does not admit Fireflies. Remaining integration cleanup is:

- `docs/runbooks/mcp-live-qualification-playbook.md`: retire the Fireflies MCP runner command/row.
- `docs/plans/fyralis-v1-mcp-source-migration-plan.md` and
  `docs/plans/mcp-live-runner-completion-v1.md`: label Fireflies MCP direction historical.
- `tests/connectors/test_acquisition_ownership.py` and its
  `fixtures/mcp/source-capability-ownership-v1.json`: reconcile the generic ownership fixture's
  hypothetical Fireflies MCP takeover with the final shared ownership-contract cleanup.
- Shared learning/current-position records: integrate this source result once the lanes merge.

These are outside this source commit and do not retain a Fireflies runtime acquisition path.
Schemas, migrations, release manifests and public snapshots require no Fireflies-local change.

Closeout proof on 2026-11-06: the focused provider-free run, including the native injected-client
capture/credential-free replay tests, passed **70 tests** with two optional gates skipped
(disposable S3/Kafka and opt-in representative load) and ten PostgreSQL tests deselected. The
preceding full focused run attempted those ten and failed during setup because the local PostgreSQL
socket/admin DSN was unavailable; no assertion failed. Scoped Ruff, strict mypy over eleven affected
source/test files, source-local architecture checks and diff whitespace checks pass. Source-local
runtime search has no `fyralis.connectors.mcp` dependency. Removed now: the MCP runtime/runner,
exports, active tests and unused fixtures listed above. Preserved now: every native implementation,
native test, historical plan/runbook/receipt and migration. Shared-seam integration and existing
live/deployment gates remain with their named owners; no new live or production claim is made.

Fireflies is not merely a transcript endpoint. It is a meeting information system containing
human speech, participant and attendance facts, meeting identity, provider-generated analysis,
access policy and a processing history that may continue after the call ends.

The V1 connector should answer questions such as:

- What did a named participant actually say, and at what point in which meeting?
- What decision, objection, promise or unresolved risk emerged across a series of meetings?
- Which action item did Fireflies infer, and what transcript passages support or contradict it?
- Who attended, who organized and who merely appeared as an unresolved speaker label?
- Is a meeting one occurrence of a recurring calendar series?
- Has the transcript been edited, reprocessed or summarized since Fyralis last read it?
- May the current Fyralis principal still expose this material to a given route?

The connector must preserve enough source structure to answer these questions without making one
Evidence item per sentence, treating a whole multi-hour meeting as an indivisible blob, or
presenting Fireflies AI output as though a human said it.

## 2. Product decision in one sentence

Represent each Fireflies meeting as a **versioned meeting dossier** with separately attributed
human transcript, participant/attendance, provider-generated analysis, access and processing
layers; project bounded transcript sections into canonical Evidence and use exact meeting and
actor references for grounding and retrieval.

## 3. Why a meeting dossier is the right source model

```text
Fireflies meeting
  |
  +-- identity and timing
  |     transcript ID, title, organizer, occurrence ID, series ID, duration
  |
  +-- participants and attendance
  |     users, attendees, join/leave intervals, unresolved speaker labels
  |
  +-- human transcript
  |     edited text, raw transcription, sentence index, timestamps, speaker ID
  |
  +-- provider analysis
  |     summary, gist, outline, keywords, inferred action items, AI App output
  |
  +-- access envelope
  |     owner, privacy mode, explicit shares, channels, installation coverage
  |
  +-- processing and revision history
        transcribed, summarized, edited/reprocessed, unavailable/restricted
```

These layers have different authority:

| Layer | What it can establish | What it cannot establish |
| --- | --- | --- |
| Meeting identity | which source meeting/occurrence the content belongs to | that similarly titled meetings are the same |
| Human transcript | what Fireflies recorded or a user corrected as spoken | that the statement was true, approved or fulfilled |
| Attendance | provider-reported presence and time intervals | that every attendee spoke or agreed |
| Fireflies summary/action items | Fireflies' interpretation of the transcript | a human-authored commitment or authoritative fact |
| Privacy/share facts | provider-reported access state under the current authority | company-wide visibility when using an owner-scoped token |
| Webhook event | that Fireflies says a meeting changed and should be hydrated | the complete or canonical meeting content by itself |

Keeping the layers separate gives Think useful context while preserving the distinction between
source evidence and provider inference.

## 4. Current provider facts that govern the design

This plan uses the current official Fireflies documentation rather than historical donor
assumptions:

- the API is GraphQL and uses bearer-token authorization;
- transcript list queries return at most 50 records and use offset pagination;
- an individual transcript exposes sentence indices, raw and user-edited text, speaker data,
  participants, attendance, summary state, privacy, shares, channels and calendar identifiers;
- `calendar_id` identifies a recurring series while `cal_id` identifies an occurrence;
- summaries and action items are explicitly AI-generated;
- `audio_url` and `video_url` are short-lived URLs and require an eligible plan;
- Webhooks V2 can signal `meeting.transcribed`, `meeting.summarized` and `meeting.bot_joined`;
- Webhooks V2 signs the exact body with HMAC-SHA256 in `X-Hub-Signature`;
- optional resend events include a monotonic `reprocessed_at` for changed notes;
- a regular integration observes meetings within its actual user authority; team-wide webhooks and
  privacy bypass require Enterprise Super Admin capability;
- Fireflies rate limits vary by plan and may be pooled across a team; and
- GraphQL failures must be interpreted from the response's error structure, not only HTTP status.

Provider facts that cannot be proven with sanitized fixtures remain live-qualification
requirements. The implementation must not rely on deprecated singular filters or fields when a
current replacement exists.

## 5. Target end-to-end flow

```text
                       bounded historical discovery
                       date windows + overlap replay
                                  |
Fireflies Webhooks V2             v
signed change hint -------> meeting hydration scheduler
                                  |
                                  v
                    exact GraphQL transcript hydration
                    + request/query/version metadata
                                  |
                                  v
                  raw S3 custody + raw Kafka receipt
                                  |
                                  v
                    complete meeting-dossier replay
                                  |
             +--------------------+--------------------+
             |                    |                    |
             v                    v                    v
       transcript sections  participant/access   provider analysis
       (human-source layer)  and lifecycle facts  (attributed layer)
             |                    |                    |
             +--------------------+--------------------+
                                  |
                                  v
                     NormalizedEnvelopeV1 revisions
                                  |
                                  v
                    Evidence + durable pending receipt
                                  |
                                  v
            meeting Object + guarded actor/calendar hints
                                  |
                                  v
                current access and lifecycle authorization
                                  |
                                  v
                  existing retrieval and Think batching
                                  |
                                  v
                   cited Object-local State changes
```

The provider-free implementation uses a deterministic mock GraphQL server and signed webhook
fixtures. The production composition uses the already-proven shared Kafka/S3/coordinator path. The
normalizer, semantic contract, command derivation and canonical Evidence bytes must be identical in
both modes.

## 6. Installation and authority contract

One immutable installation generation should contain:

- Fyralis tenant and source-installation identities;
- a secret reference, never a token value;
- the verified Fireflies principal/user identity;
- one explicit coverage mode:
  - `principal_accessible`, or
  - `enterprise_super_admin_team`;
- optional approved channel/user/date ceilings;
- earliest approved history date and backfill bounds;
- whether Webhooks V2 resend-on-change is enabled;
- a webhook signing-secret reference when webhook delivery is enabled;
- transcript-text retention and provider-analysis inclusion choices; and
- a disabled-by-default activation state.

Coverage is an authority fact, not a convenience flag. A `principal_accessible` installation may
query only data visible to its verified API principal and receives ordinary webhook events only for
meetings that principal owns. It must never claim workspace completeness or use absence from its
result set to infer deletion. Super Admin mode requires live proof of the Enterprise capability and
the exact team identity.

Every raw resource, normalized envelope, command and current-head update must bind the installation
generation. A rotated token, changed coverage mode or changed selection creates a new generation;
old work cannot commit under it.

## 7. Acquisition and completeness

### 7.1 Backfill and polling

The transcript list is discovery, not canonical content. The client should:

1. scan bounded half-open date windows rather than one unbounded offset walk;
2. paginate each window at the provider maximum while recording every exact page;
3. deduplicate by transcript ID across pages and intentional overlap windows;
4. hydrate every discovered ID with the individual transcript query;
5. retain the exact discovery manifest and each hydration receipt;
6. advance the durable checkpoint only after raw custody and delivery are confirmed; and
7. replay a configurable overlap window to catch late processing and edits.

Offset pagination over a changing collection cannot prove global absence. A complete window proves
only which IDs were discovered under the exact authority and time/filter bounds. Missing IDs are
not deletion evidence.

### 7.2 Webhooks

Webhooks are authenticated wake-ups, never canonical content:

1. retain the exact request bytes;
2. verify `X-Hub-Signature` using HMAC-SHA256 and constant-time comparison before parsing;
3. reject missing/invalid signatures when a signing secret is configured;
4. validate the strict event schema and installation route;
5. deduplicate ordinary retries by the event identity and exact body digest;
6. use `reprocessed_at`, not delivery `timestamp`, to order resends for changed content;
7. enqueue transcript hydration; and
8. acknowledge only after the wake-up is durably recorded.

Poll, backfill and webhook overlap must converge on the same semantic meeting revision. A webhook
does not bypass rate budgets, custody, generation fences or access checks.

### 7.3 Rate and fairness policy

- reserve capacity for fresh meeting hydration so a large backfill cannot starve live meetings;
- respect `Retry-After` and provider reset headers exactly;
- bound per-installation concurrency and total in-flight response bytes;
- round-robin installations rather than draining one tenant first;
- persist retry state without logging token values or provider payloads; and
- surface coverage lag, oldest pending meeting and rate-budget exhaustion as content-free health.

## 8. Raw custody contract

Every canonical meeting revision must be reproducible from exact raw custody containing:

- GraphQL operation name, selected field-set version and query digest;
- strict variables and the source installation generation;
- HTTP status, relevant rate-limit headers and GraphQL error envelope;
- exact response bytes and digest;
- discovery window/page or verified webhook lineage;
- transcript ID and observed provider processing state; and
- object-store plus broker delivery receipts from the shared runtime.

The normalizer must reject partial GraphQL responses when an accompanying error could make any
required field incomplete. Unknown required enum values or invalid shapes are quarantined rather
than guessed.

Audio and video bytes are deliberately outside the first V1 implementation. Their expiring URLs,
sensitivity, size and plan requirements need a separate approved retention and custody boundary.
URLs may be retained only as volatile source metadata and must not affect stable Evidence bytes.

## 9. Canonical meeting representation

### 9.1 Primary Object

Each transcript ID proposes one source-grounded `Meeting` Object:

```text
source_system      = fireflies
source_object_type = meeting
source_object_id   = <transcript id>
```

Title, organizer, start time and meeting URL are attributes, not identity. Repeated meetings with
the same title remain distinct Objects. Calendar series and occurrence IDs are exact cross-source
join hints and must not silently merge the Meeting with a future Calendar Object.

### 9.2 Transcript sections

Do not create one Evidence item per sentence. Do not put an arbitrary-length meeting into one
Evidence body. Build deterministic bounded sections from the ordered sentence stream:

- preserve sentence index, start/end time, speaker ID and display label;
- join adjacent sentences into speaker turns;
- group turns into bounded windows using deterministic character/token and duration ceilings;
- prefer boundaries at speaker or provider-outline changes but never depend solely on an AI
  summary to establish human transcript structure;
- derive section identity from the meeting ID plus stable source-span boundaries;
- retain exact source ranges so retrieval can return neighboring context; and
- let a local edit change only affected section revisions when stable source spans permit it.

The current user-editable `text` is the canonical displayed transcript. `raw_text` is separately
retained as source transcription provenance when present. Neither is duplicated as a second set of
Think-bearing Evidence. A correction must be visible as a new meeting revision, not overwritten.

### 9.3 Meeting header and attendance

One deterministic header section should contain only source-grounded metadata useful to retrieval:

- title, time and duration;
- organizer and provider user;
- participant/attendee identities exactly as returned;
- attendance intervals when supplied;
- recurring-series and occurrence references;
- meeting channel references; and
- processing state.

Participant email or stable provider user ID can create a guarded actor reference. Display name or
speaker label alone remains unresolved. Attendance does not imply speech, agreement or ownership.

### 9.4 Provider-generated analysis

Summary, gist, outline, keywords and action items should be stored as a separate attributed
analysis section only when enabled:

```text
content_authority = provider_generated_analysis
generated_by      = fireflies
derived_from      = <exact meeting transcript revision>
summary_status    = processed
```

This section is searchable and may help select transcript passages, but:

- it must never be serialized as though a participant said it;
- Think citations should prefer exact transcript sections for durable factual claims;
- an inferred action item is not a confirmed assignee commitment without supporting human text;
- summary failure/skipping does not invalidate an otherwise complete transcript; and
- later summary regeneration produces a distinct analysis revision without changing unchanged
  human transcript bytes.

Arbitrary AI Apps, AskFred threads, sentiment labels and analytics are not part of the initial
canonical model. Their semantics and model-layer value require separate evaluation.

## 10. Access and authorization

The connector must persist exact source access facts separately from canonical content:

- installation coverage mode and verified principal;
- meeting owner/provider user;
- privacy mode;
- participant, teammate and workspace-user sets;
- explicit `shared_with` entries;
- channel membership references when complete; and
- installation generation and observation time.

The policy converter may create an entitlement only from a complete, authority-bound fact set it
understands. Unknown privacy modes, unresolved users, incomplete channel membership or a partial
response fail closed. Public-link semantics must not become tenant-wide visibility without an
explicit approved policy.

FF5-local implements this boundary through an installation-bound mapping policy rather than
guessing provider wire values from human-facing labels. Sanitized fixtures qualify exact synthetic
privacy values for owner, participant, teammate, teammate-plus-participant and
teammate-plus-public-link scopes. Public-link scope is deliberately under-granted to mapped
teammates; it never becomes tenant-wide. The current public GraphQL documentation does not specify
the raw privacy enum or the `shared_with` response shape, so exact live values and explicit shares
remain an FF-live qualification requirement. Any unrecognized or incomplete value is unavailable,
not permissive.

Access is evaluated twice:

1. before a new revision can become current; and
2. whenever privacy, sharing, channel membership, installation selection or generation changes.

Stored Evidence remains immutable but immediately becomes unavailable to retrieval and Think when
the current entitlement narrows. Restoring access reuses the ordinary current-revision path; it
does not fabricate a new transcript.

## 11. Revision and lifecycle rules

Fireflies processing is asynchronous:

```text
meeting ends
  -> transcript processing
  -> meeting.transcribed
  -> transcript may be edited/reprocessed
  -> summary processing
  -> meeting.summarized
  -> summary may be regenerated/reprocessed
```

Therefore:

- a complete transcript can become durable and pending grounding before a summary exists;
- summary status `processing`, `failed` or `skipped` is not a transcript failure;
- exact semantic digests, not webhook delivery time, identify content revisions;
- equal provider revision markers with different required content are a conflict and quarantine;
- an older resend cannot replace a newer current head;
- a changed transcript supersedes its previous transcript sections through the document lifecycle;
- a summary-only change supersedes only the provider-analysis section when transcript bytes are
  unchanged; and
- absence from list results never claims deletion.

### 11.1 Operation matrix

| Operation | Required behavior |
| --- | --- |
| Duplicate list/webhook/hydration delivery | replay exact receipt and canonical effect |
| Transcript first, summary later | publish transcript revision; add attributed analysis later |
| User edits transcript text | hydrate, preserve prior Evidence, replace affected current sections |
| Meeting reprocessed | order by `reprocessed_at` hint, then accept only hydrated semantic revision |
| Same marker, different required content | quarantine conflict; do not choose arbitrarily |
| Privacy or sharing narrows | park routes and hide all stored meeting Evidence immediately |
| Channel membership narrows | recompute only from complete channel authority; otherwise fail closed |
| Installation coverage narrows | hide out-of-scope meetings without claiming deletion |
| Installation disabled/disconnected | replace current access with unavailable; retain immutable Evidence |
| Installation generation changes | fence the prior generation and hide stored Evidence until requalified |
| Unknown privacy or unresolved subject | fail closed without releasing a route |
| Token revoked/disconnected | current source authority unavailable; hide routes and stop acquisition |
| Installation generation changes | fence old work; reacquire under the new generation |
| Meeting not returned by discovery | no deletion inference |
| Explicit unavailable/not-found result | classify access versus deletion only if provider semantics prove it |
| Access restored | reacquire exact current dossier and authorize through normal gates |
| Summary failed/skipped | retain transcript; expose status; do not synthesize analysis |

## 12. Retrieval and Think behavior

Fireflies should improve Think through high-quality meeting Evidence, not by triggering one model
call per utterance.

The existing assimilation/reconciliation batching remains unchanged. The retrieval index sees:

- meeting title/time/series/occurrence metadata;
- participants and exact actor references;
- bounded transcript sections with speaker/time/source spans;
- attributed provider-analysis sections; and
- the grounded Meeting Object and any separately resolved Project/Person Objects.

Example:

```text
Question: Why was the Atlas launch moved and who owns the follow-up?

Retrieval:
  1. finds meetings linked to Atlas by grounded Object/context;
  2. ranks transcript sections containing launch, delay and related concepts;
  3. expands to neighboring sections for the complete exchange;
  4. uses Fireflies' action-item summary only as an attributed retrieval hint;
  5. returns exact speaker/timestamp citations to Think.

Think may conclude:
  "The date moved because the authorization audit was incomplete; Mina offered to
   schedule the review. Fireflies also generated an action item assigning Mina, but
   the durable claim is cited to her exact transcript statement."
```

Long-meeting retrieval quality must be evaluated independently from ingestion correctness. The
first quality set should contain decisions, objections, commitments, corrections, recurring
meetings, ambiguous speakers and summary/transcript disagreement.

## 13. Cross-source value

Fireflies becomes more valuable when exact identifiers are joined conservatively:

- `cal_id` can match a Google/Outlook calendar occurrence after that connector proves the same
  provider identifier;
- `calendar_id` can group a recurring meeting series without merging its occurrences;
- participant email may resolve to an existing Person only through the governed actor resolver;
- a meeting may support a Project or System state when its transcript is explicitly grounded;
- Slack/Email/Notion references can provide corroborating Evidence, not automatic identity; and
- meeting URLs and titles are retrieval hints, never cross-source primary keys.

No new generic relationship engine is required for the first Fireflies boundary. Reuse existing
Objects, guarded grounding and retrieval. Add a new relation only after a fixture proves a current
question cannot be answered with those contracts.

## 14. Package and dependency map

### 14.1 New connector package

```text
src/fyralis/connectors/fireflies/
  __init__.py
  types.py          installation, authority, discovery and hydrated dossier types
  errors.py         strict provider/GraphQL error taxonomy
  client.py         read-only GraphQL transport and bounded pagination
  webhooks.py       exact-byte Webhooks V2 verification and wake-up types
  discovery.py      date-window manifests and transcript-ID discovery
  custody.py        Fireflies raw-resource identities and replay validation
  normalization.py  meeting dossier and deterministic transcript sections
  access.py         complete source access facts and fail-closed conversion
  lifecycle.py      transcript/summary/reprocessed/current-head transitions
  governed.py       shared runtime acquisition/normalization composition

src/fyralis/connectors/fireflies_documents.py
                    dossier-to-shared-document adaptation; kept outside the source-only package
                    because it depends on canonical Evidence document contracts
```

Files should be introduced only in the boundary that exercises them; this map is not permission to
create empty abstractions.

### 14.2 Application composition

Add the minimum Fireflies-specific composition under `src/fyralis/app/` only when shared contracts
cannot express the required transition. Prefer the existing acquisition, raw custody, document
projection, grounding, authorization, lifecycle-head and worker services. Do not repeat the
Drive-specific proliferation of narrowly named application modules.

Expected additions, staged by need:

```text
src/fyralis/app/fireflies_authority.py
src/fyralis/app/fireflies_documents.py
src/fyralis/app/fireflies_lifecycle.py
```

### 14.3 Dependency direction

```text
domain/evidence/ingestion contracts
             ^
             |
connectors.fireflies ----> connectors.runtime/shared document contracts
             ^
             |
        app composition ----> infrastructure adapters
```

Rules:

- `domain`, `ingestion` and shared connector contracts never import Fireflies;
- Fireflies never imports donor code or another provider connector;
- Fireflies may depend on shared connector runtime/document contracts and stable domain types;
- infrastructure implements ports; connector semantics do not import Kafka/S3/PostgreSQL clients;
- model/Think code never imports the provider connector; and
- scoped architecture tests reject `fyraliscore` and cross-provider imports.

## 15. Provider-free fixture and test matrix

Immutable fixtures should include:

1. ordinary short meeting with organizer, participants and processed summary;
2. multi-hour meeting with tens of thousands of Unicode characters;
3. recurring meeting occurrences sharing `calendar_id` but distinct `cal_id`/transcript IDs;
4. edited `text` differing from `raw_text`;
5. missing email, unknown speaker and duplicate display names;
6. join/leave/rejoin attendance intervals;
7. transcript available while summary is processing, failed and skipped;
8. summary regeneration with unchanged transcript;
9. transcript reprocessing with changed content;
10. summary contradicting or overclaiming the transcript;
11. every documented privacy mode plus an unknown mode;
12. explicit shares and channel-scoped meetings;
13. valid, invalid, missing and body-substituted webhook signatures;
14. retry, out-of-order and monotonic `reprocessed_at` events;
15. HTTP success with GraphQL errors/partial data;
16. pagination, moving windows, duplicates and overlap replay;
17. `429`, reset headers, timeout, malformed JSON and bounded response failures;
18. token revocation, permission narrowing, disconnect and generation change;
19. same revision marker with different content;
20. volatile audio/video URLs with stable transcript semantic bytes; and
21. an explicitly unavailable transcript whose provider response is not sufficient to infer
    deletion.

### 15.1 Required proof layers

```text
pure contract/unit
  -> mock GraphQL/webhook component
  -> disposable S3/Kafka/PostgreSQL integration
  -> deterministic replay and operation matrix
  -> representative transcript/backfill load
  -> retrieval/Think quality set with synthetic meetings
  -> separately authorized live Fireflies shadow with Think off
```

The representative load should include thousands of meetings, long transcripts, summary-later
updates, webhook/poll overlap and rate-budget simulation. It must measure raw bytes, sentences,
sections, Evidence revisions, elapsed time, peak memory, retry count and lag. Passing a parser-only
load is not a deployed throughput claim.

## 16. Implementation boundaries

| Boundary | Smallest deliverable | Gate |
| --- | --- | --- |
| FF0 — this plan | Source semantics, authority, canonical model, operation matrix and proof sequence | Documentation review and named owner decisions; no source code |
| FF1-local | Disabled installation/coverage types, strict GraphQL contracts and mock server | Sanitized auth, modern field set, 50-item pagination, GraphQL errors, rate limits; no custody or Evidence |
| FF2-local | Bounded discovery, individual hydration and exact shared raw custody | Restart/duplicate/partial-write/generation proof through disposable S3/Kafka; no semantic projection |
| FF3-local | Deterministic meeting dossier and transcript section normalizer | Long/edited/Unicode/recurring/missing-speaker fixtures; stable semantic/custody digests |
| FF4-local | Canonical meeting document, Meeting Object proposal and guarded actor references | Durable pending Evidence/receipt, exact grounding, no READY before access |
| FF5-local | Complete privacy/share/coverage conversion and current authorization | Stored Evidence hides on narrowing/disconnect/generation changes; unknown/incomplete access fails closed |
| FF6-local | Signed Webhooks V2 and poll/backfill convergence | Exact-byte signature, retry/resend ordering, summary-later, reprocessing and conflict matrix |
| FF7-local | Attributed provider-analysis sections and meeting retrieval quality | Summary/action-item provenance, transcript-first citations and disagreement set pass |
| FF8-local | Full lifecycle/recovery and representative scale | Crash/replay/rate/fairness/load receipts; absence never implies deletion |
| FF-live-runner | Protected one-command bounded capture, exact local custody/normalization and provider-off replay | Injected provider proves resume, sealed replay and content-free receipt; no live-provider claim |
| FF-live | Approved live Fireflies shadow | Exact tenant/principal/coverage/plan/history/retention; parity and lifecycle proof with Think off |
| FF-think | Separately approved bounded Think qualification | Selected meeting scope, egress/model/cost cap and quality comparison |

Each boundary is one reviewable local commit. Tests precede its smallest implementation. FF-live
and FF-think are separate gates; live source access does not authorize model egress.

Implementation status on 2026-11-03: FF1-local through FF8-local and FF-live-runner are complete.
The runner requires protected installation configuration, a secret environment reference and an
explicit live-read acknowledgement; it verifies the expected provider principal, resumes exact
index/transcript custody, seals it and produces deterministic dossiers plus a content-free receipt.
`--replay-only` uses no credential or provider client. This is provider-free runner qualification,
not a real Fireflies, webhook, deployed-worker, production or Think claim. FF2 activates only
`fyralis.v1.raw.fireflies`; normalized/control/DLQ Fireflies topics remain absent because the local
document lifecycle replays exact raw custody directly. FF-live/C19 must qualify an operated
raw-to-document worker plus DLQ/redrive or explicitly approve and prove another durable equivalent
before deployment; empty speculative topics are not activated. FF3 revalidates exact custody and
produces a typed meeting dossier with bounded transcript sections, separately attributed provider
analysis and
independent transcript/analysis/dossier revisions. FF4 maps only the human transcript revision into
the shared structural document path, durably stores its sections pending access and binds them to
one exact Meeting Object. Stable actor identifiers remain guarded references rather than automatic
Person Objects. The grounding-only entitlement is not a provider-access claim: no ordinary company
principal can see the sections, and no generic route/readiness effect exists before FF5. Expiring
media URLs, plan-gated analytics and arbitrary AI App output remain excluded. FF5 replaces that
internal-only entitlement with an exact installation- and policy-bound current entitlement. Stored
Evidence becomes visible only to mapped principals and is hidden immediately on narrowing,
disconnect or generation change. FF5 still releases no generic route: signed webhook/poll
convergence and restartable local lifecycle remain later gates at that boundary, while Think stays
separately gated. Exact live privacy values and
the provider's explicit-share shape remain FF-live qualification facts.
FF6 verifies Webhooks V2 HMAC over exact request bytes before strict parsing, binds each event and
cursor to complete installation authority, and orders resends by `reprocessed_at` rather than the
retry-varying delivery timestamp. Poll and webhook wake-ups coalesce into one transcript hydration;
webhook-only IDs hydrate through the same strict individual query and recover their meeting date
from its exact response. Hydrated dossier digests—not webhook claims—classify duplicates,
transcript/analysis changes, stale work and equal-marker conflicts. `meeting.bot_joined` is ignored
for canonical ingestion. Durable webhook scheduling/acknowledgement and public HTTPS activation
remain FF8 and FF-live work respectively at that boundary; FF8 now supplies the local durable raw
wake-up while a public receiver remains absent.
FF7 maps only a nonempty processed provider analysis into its own independently versioned document.
Every independently retrievable section contains an explicit Fireflies-generated/not-human-speech
warning, binds its analysis revision to the exact transcript revision it interpreted, and grounds
to the same Meeting Object without entering the human transcript document. Current meeting access
applies to the analysis document and revocation hides it immediately. Provider analysis remains a
retrieval hint; no Think prompt, route, batching or truth-admission behavior changes.
FF8 places bounded live-overlap and historical windows on the shared PostgreSQL acquisition state,
retains exact list-query variables plus provider bytes before advancing a cursor, and hydrates every
discovered meeting through the existing individual-transcript custody path. A crash after list-page
custody resumes without refetching that page; live work runs before due backfill and backfill runs
as soon as the live resource is deferred. Exhausted provider failures durably defer the resource
without moving its cursor, while the bounded shared HTTP client honors valid `Retry-After` values.
Each later live cycle starts at the previous durable cycle end minus overlap, so a worker outage
extends the next window instead of silently losing everything older than a fixed lookback. Verified
webhook bytes are acknowledged only after the shared object-store and raw-broker receipt, and a
partial broker failure resumes idempotently.
Provider absence or inaccessible responses leave the cursor unchanged and never create deletion.
One provider-free composed test reaches separately attributed, currently authorized transcript and
analysis Evidence while the Think outbox remains empty. A deterministic 2,000-meeting load with
85,600 sentences, ten 600-sentence meetings and 200 summary-later revisions produced 8,165 unique
section Evidence revisions in 6.701 seconds with 530,432,000-byte peak RSS on the qualification
host. This is local proof, not production capacity. Fireflies normalized/control/DLQ topics, a
public HTTPS receiver and deployed worker composition remain absent; live-provider qualification
and any Think route/model use remain FF-live and FF-think gates.

## 17. Approved architectural defaults

The project/change owner's 2026-10-29 instruction to begin implementation accepted these defaults
as architectural direction. It did not authorize live credentials, company data, model egress,
Think activation or production deployment:

1. **Transcript retention.** Recommend ingesting verbatim edited transcript text plus raw-text
   provenance because exact statements are the principal product value. Alternative: summaries
   only, which is cheaper but cannot support source-grounded claims.
2. **Provider analysis.** Recommend including Fireflies summary/action items as separately
   attributed derived content, never human fact. Alternative: omit them initially, losing useful
   retrieval hints but simplifying semantics.
3. **Media.** Recommend excluding audio/video bytes and expiring download URLs from V1 canonical
   custody. Alternative: a later separately approved media-retention boundary.
4. **Coverage modes.** Recommend implementing honest `principal_accessible` and
   `enterprise_super_admin_team` contracts. The installation must explicitly select one, and the
   live company must separately prove the team-wide mode before using it.
5. **Public-link privacy.** Recommend fail-closed handling until a company policy explicitly maps
   Fireflies link access into Fyralis entitlements. Alternative: tenant-wide exposure, which is too
   broad to assume.
6. **Webhooks.** Recommend provider-free V2 verification in FF6 and polling as the complete recovery
   path; public HTTPS activation waits for deployment qualification.

Each later boundary must still prove the behavior before claiming it complete.

## 18. Deliberately excluded from initial V1 Fireflies certification

- audio/video download or speech re-transcription;
- real-time meeting streaming;
- uploading media, adding a live meeting or any write mutation;
- AskFred conversations or Fireflies MCP output;
- arbitrary AI App output beyond the separately approved canonical analysis fields;
- Bites, sentiment scores and provider analytics as canonical truth;
- audit-event beta, contacts and user-group ingestion without a demonstrated product question;
- inferred participant identity from display name alone;
- deletion inferred from list absence or ambiguous `403`/`404` behavior;
- workspace-complete claims from an owner-scoped token; and
- automatic Think activation.

These exclusions prevent an unbounded provider surface from obscuring the executable core. They
may be revisited when a concrete retrieval or State question proves their value.

## 19. Replacement and cleanup lifecycle

### Added by the planned implementation

- one Fireflies connector package, fixtures and scoped architecture tests;
- installation/coverage and meeting-dossier contracts;
- exact Fireflies raw resource identities and normalized revisions;
- meeting document/grounding/access/lifecycle composition; and
- provider-free and later live qualification receipts.

### Modified

- the source capability registry and disabled runtime composition;
- shared source onboarding documentation;
- source-specific test and release matrices; and
- current-position records after each completed boundary.

### Superseded

- the donor's shallow one-observation Fireflies model and outdated provider assumptions are
  superseded as design references only. They are not active V1 runtime paths.

### Retired or deleted

- no current V1 production code, schema or migration is retired by FF0;
- any temporary provider-free direct composition introduced later must name its removal gate when
  added; and
- no dual writer or alternate Evidence path may survive provider integration.

### Deliberately preserved

- `NormalizedEnvelopeV1`, Evidence canonicalization and trusted command derivation;
- the shared raw S3/Kafka custody runtime;
- durable pending-grounding outcomes;
- document projection, exact grounding, sole readiness writer and current authorization;
- existing Think batching and retrieval contracts; and
- historical migrations, receipts and failed-run artifacts.

### No change in FF0

Runtime code, schemas, migrations, configuration, tests, credentials, provider access, production
infrastructure, Object semantics and Think are unchanged. FF0 is documentation only.

## 20. Official research sources

- [API introduction](https://docs.fireflies.ai/getting-started/introduction)
- [Authorization](https://docs.fireflies.ai/fundamentals/authorization)
- [Transcripts query](https://docs.fireflies.ai/graphql-api/query/transcripts)
- [Transcript schema](https://docs.fireflies.ai/schema/transcript)
- [Sentence schema](https://docs.fireflies.ai/schema/sentence)
- [Summary schema](https://docs.fireflies.ai/schema/summary)
- [MeetingInfo schema](https://docs.fireflies.ai/schema/meeting-info)
- [Webhooks V2](https://docs.fireflies.ai/graphql-api/webhooks-v2)
- [Super Admin](https://docs.fireflies.ai/fundamentals/super-admin)
- [Rate limits](https://docs.fireflies.ai/fundamentals/limits)
- [Errors](https://docs.fireflies.ai/fundamentals/errors)
- [Deprecated fields](https://docs.fireflies.ai/additional-info/deprecated)

These URLs describe provider behavior as observed on 2026-10-29. FF-live must re-check the
documentation and verify behavior against the approved account before making provider-compatibility
claims.

## 2026-11-07 downstream closeout

Fireflies' active discovery, transcript and webhook custody now writes only timestamped raw V3
records with one stable partition per installation generation. Prepared capture commands retain
their original timestamp across recovery. Transcript raw records replay into the existing meeting
and meeting-analysis documents and then into their existing sole canonical projectors; discovery
and non-document webhook records remain typed controls.

Provider-free PostgreSQL proof passes from V3 custody through both real Fireflies canonical
projectors. Historical V2 transcript replay remains solely for evidence already captured; there is
no V2/V3 dual write, schema or migration. Continuous local acquisition, normalization and document
projection then processed a complete live transcript into 11 canonical source items through real
Kafka/object custody. One different provider meeting with unavailable sentences remained parked
rather than becoming incomplete canonical content. After restart, both Fireflies groups returned to
zero lag with the canonical count unchanged. This closes the local operational gate; deployed
orchestrator recovery and production capacity are not claimed.
