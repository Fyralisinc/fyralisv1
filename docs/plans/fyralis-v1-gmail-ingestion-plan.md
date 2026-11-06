# Fyralis V1 Gmail ingestion plan

## 2026-11-06 — Native acquisition restoration

Gmail API acquisition is the sole active source architecture. The additive MCP experiment below
`fyralis-v1-gmail-mcp-ingestion-plan.md` is retired under the native restoration plan. The
replacement gate exercises native contracts, exact custody, MIME/attachments, History recovery,
push wake-ups, shared Workspace DWD and credential-free snapshot replay. No live Google access or
administrator grant is claimed.

Lifecycle inventory before implementation:

- Added: no runtime, schema, migration, configuration, credential, topic or compatibility flag.
- Modified: Gmail package exports and native/source-MCP plan status.
- Superseded and deleted: source-local MCP adoption, ingestion and types; Gmail MCP runner,
  synthetic MCP-only fixtures and executable tests. Google-only shared qualification helpers and
  their runner tests retire with the three-source family.
- Preserved: native API client, History resync/deletion classification, selected-mailbox fencing,
  MIME and attachment bytes, raw custody, normalization, governed workers, push wake-ups, native
  user-OAuth runner/replay and shared DWD authority/token refresh. Canonical writers, access,
  persistence, existing migrations, failed bundles and historical receipts are unchanged.
- SHARED-SEAM: integration owner removes the cross-source
  `test_mcp_collaboration_google_adoption.py` consumer and updates shared qualification playbook,
  capability registries and learning records. Its committed proof JSON remains historical evidence.
  This is an integration obligation, not a runtime fallback or a new deferred feature.

No temporary dual path remains in the Gmail package. Live DWD, deployed watch delivery and exact
filtered incremental lifecycle retain their separately recorded external qualification gates.
Executed proof and integration seams are recorded in
`../reports/google-workspace-native-restoration-20261106.md`.

- **Date:** 2026-10-29
- **Status:** GM1-local through GM8-local and the provider-free user-OAuth live-runner composition
  are implemented; real-provider and later boundaries remain disabled until their own gates pass
- **Target:** Gmail API v1, read-only mailbox ingestion
- **Governing product plan:**
  [`fyralis-v1-product-completion-execution-plan.md`](fyralis-v1-product-completion-execution-plan.md)
- **Governing ingestion plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)
- **Donor use:** any local `fyraliscore` email code is read-only audit material. It is not an
  implementation source of truth and must not be imported.

## 1. Purpose

Gmail is not a tenant-global event stream. It is a collection of separately authorized mailboxes,
each containing message occurrences, mailbox-local conversation grouping, labels and a bounded
change history. Fyralis needs the actual communication while preserving who could read which copy,
what Google reported, and what remains merely an untrusted email assertion.

The connector should help answer questions such as:

- What decision, promise, risk or request was communicated, by whom and in which conversation?
- What changed after a previous message, and which exact reply supplied the new information?
- Which document was attached, and what message supplied its business context?
- Which people and projects are repeatedly involved in a topic across mail, meetings and work tools?
- Is a result current under the exact selected mailbox authority?

It must not equate an address header with a verified identity, infer company-wide visibility from an
administrator credential, or duplicate the same quoted thread body into every canonical revision.

## 2. Product decision in one sentence

Represent each **mailbox-local message occurrence** as one versioned communication document, bind it
to one mailbox-local Thread Object, retain attachments as separately typed children, and reconcile
changes from exact Gmail history while deduplicating repeated copies only at retrieval—not by
collapsing their custody or access.

## 3. Source model and authority

```text
Gmail installation generation
  |
  +-- selected mailbox A ------------------------ selected mailbox B
  |      |                                             |
  |      +-- history cursor                            +-- independent cursor
  |      +-- message occurrence m1                     +-- occurrence m1-copy
  |      |      +-- headers/body/attachments           |      +-- own labels/access
  |      |      +-- mailbox-local thread t1            |      +-- own thread ID
  |      +-- message occurrence m2                     +-- ...
  |
  +-- explicit coverage ceiling and retention policy
```

One OAuth user grants only that user's mailbox. A Workspace administrator login does not by itself
grant all mailboxes. Domain-wide delegation is a separate administrator-approved authority that
must still name the exact mailbox subjects Fyralis may impersonate. Every raw object, cursor,
normalized document and entitlement therefore binds:

- tenant, connector installation and immutable generation;
- verified Google principal and authorization mode;
- exact selected mailbox address and stable provider subject when available;
- approved label/query/history/retention ceilings; and
- the scope set actually granted.

The initial scope is `gmail.readonly`. It is a Google restricted scope. A public hosted deployment
that stores or transmits this data may require OAuth verification and a security assessment. The
BYOC deployment decision does not erase those Google policy requirements.

## 4. Canonical semantic units

### 4.1 Message occurrence

The primary immutable identity is `(installation generation, mailbox, Gmail message ID)`. The
semantic revision includes:

- mailbox-local Gmail message and thread IDs;
- `historyId`, `internalDate`, size and current labels as source facts;
- normalized RFC headers needed for meaning and provenance;
- deterministic plain-text and sanitized HTML-derived body blocks;
- MIME part structure and attachment references;
- provider classification-label values when explicitly enabled and qualified; and
- exact raw-custody lineage outside Evidence identity.

`internalDate` is the provider ordering field. The RFC `Date` header remains visible provenance but
cannot override provider ordering. `From`, `Sender`, `To`, `Cc`, `Reply-To`, `Message-ID`,
`In-Reply-To` and `References` are untrusted message assertions, not verified people or graph edges.
Malformed or duplicate headers are retained deterministically rather than silently repaired.

### 4.2 Thread

Gmail's thread ID is mailbox-local. Fyralis creates one exact MailThread Object for it and binds
each message occurrence independently. A new reply adds or updates one message occurrence; it does
not rewrite a single giant thread Evidence item. Retrieval may assemble the current ordered thread
from authorized message occurrences.

RFC `Message-ID` and reference headers can be guarded cross-mailbox join hints. They cannot merge
Objects automatically because senders can omit or forge them and different mailboxes have distinct
custody and access.

### 4.3 Attachments

Attachment metadata is part of the message occurrence. Non-inline attachment bytes are separately
custodied by exact message/part/attachment identity and linked to the parent message. Supported
textual documents should eventually reuse the existing bounded document interpreters; unsupported,
encrypted, oversized or malware-policy-rejected attachments remain typed parked children. Inline
images, tracking pixels and remote URLs are not fetched in V1.

### 4.4 Repeated and quoted content

One delivered email can appear in several selected mailboxes. Fyralis preserves every occurrence
because access, labels and lifecycle differ. Retrieval may fuse identical normalized content under
the same RFC `Message-ID` plus content digest, but canonical storage never erases the occurrences.

Quoted replies and signatures are marked as derived body regions when deterministic parsing can
prove them. The original bytes remain in custody. Uncertain text remains ordinary body content;
the normalizer must not delete possible evidence merely to reduce repetition.

## 5. End-to-end target flow

```text
bounded initial mailbox sync             Pub/Sub notification (wake-up only)
messages.list + per-message get                       |
              |                                       v
              +----------------------------> history.list recovery
                                                   |
                                                   v
                                      exact changed message identities
                                                   |
                                                   v
                                      exact message/attachment reads
                                                   |
                                                   v
                                      raw S3 custody + Kafka receipt
                                                   |
                                                   v
                                      deterministic MIME normalization
                                                   |
                              +--------------------+--------------------+
                              |                    |                    |
                              v                    v                    v
                         body sections       thread binding      attachment children
                              |                    |                    |
                              +--------------------+--------------------+
                                                   |
                                                   v
                                  canonical Evidence pending grounding
                                                   |
                                                   v
                                  current mailbox-bound authorization
                                                   |
                                                   v
                                    existing retrieval and Think batching
```

Push delivery is optional acceleration. It carries a mailbox and history marker, not message
content, and it can be delayed or dropped. The durable recovery source is `history.list` plus
periodic polling. A watch must be renewed before expiration; current Google guidance requires at
least every seven days and recommends daily renewal.

## 6. Acquisition and cursor rules

### 6.1 Initial and recovery sync

The first sync lists messages inside an explicit date/label/query ceiling, custodies every exact
page, then reads each issued message ID. It records a complete manifest and a recent history marker
only after all accepted raw objects are durable.

Incremental sync pages `history.list` from the last durable marker and uses the specific change
arrays (`messagesAdded`, `messagesDeleted`, `labelsAdded`, `labelsRemoved`). History IDs are
increasing but not contiguous. An expired marker can return `404`; this means **full resync is
required**, not that a message was deleted.

The cursor advances only after every page and issued message mutation is durably classified. A
crash replays exact custody without skipping work. One mailbox's rate limit or failure cannot stop
other mailbox resources.

### 6.2 Deletion and label changes

- an exact `messagesDeleted` history record may retire that mailbox occurrence after predecessor
  and authority checks;
- list absence, `messages.get` `403`/`404`, an expired history cursor or lost installation authority
  never proves deletion;
- label changes create a new mailbox-state revision but do not rewrite stable body semantics;
- Trash and Spam inclusion is an explicit installation policy, not an implicit API default; and
- drafts are excluded initially because unsent text has different authority and lifecycle.

### 6.3 Bounded throughput

The scheduler uses mailbox-level fairness, bounded per-mailbox concurrency and bounded response/
attachment bytes. Current quota accounting must be configurable because Google changed Gmail API
quotas in 2026. At plan time, `messages.list` costs 5 units, `messages.get` full/raw costs 60,
`history.list` costs 2 and `attachments.get` costs 20; live qualification must re-check them.
Provider `429`, retryable `403` quota reasons and `5xx` use bounded jittered exponential backoff.
Authentication, domain-policy and shape failures park or disable rather than retry forever.

## 7. MIME and content normalization

The normalizer operates only on exact custodied bytes and is deliberately strict:

1. validate bounded JSON and MIME recursion/part counts before decoding;
2. decode base64url and transfer encodings with explicit size ceilings;
3. preserve media type, charset and content-disposition provenance;
4. prefer a valid `text/plain` alternative while retaining a deterministic sanitized rendering of
   HTML-only mail;
5. remove executable markup, remote-resource loading and active content;
6. preserve URLs as untrusted text without fetching them;
7. emit stable message/header/body blocks with source part coordinates; and
8. park encrypted, malformed or limit-exceeded content without inventing empty success.

Email content is untrusted input and may contain prompt injection. It enters Evidence as source
material, never as system or tool instructions.

## 8. Access model

Gmail does not expose a per-message ACL comparable to Drive. Access derives from the mailbox copy
and current installation policy:

- the mailbox owner is the only default readable principal;
- an administrator or domain-wide-delegated acquisition identity is not automatically a reader;
- a company may later approve a mapped organizational audience, but that is an explicit policy
  with a new authority revision;
- disabling a mailbox, narrowing its selection or replacing the installation generation hides all
  of that mailbox's stored Evidence immediately; and
- duplicated copies in other still-authorized mailboxes remain independently visible.

Header recipients do not receive Fyralis access merely because their addresses appear in a
message. Unknown subjects and incomplete authority fail closed. Think routes remain disabled until
grounding and this current authorization are both complete.

## 9. Object and retrieval contract

The initial exact source Objects are:

- `MailThread`: mailbox plus Gmail thread ID;
- `MailMessage`: mailbox plus Gmail message ID; and
- optionally `MailAttachment`: exact parent message plus MIME part/attachment ID.

Stable normalized addresses become guarded actor references. They do not create or merge Person
Objects by display name. Calendar event IDs, Drive links, Jira keys, GitHub references and other
cross-source strings remain retrieval hints until a separately qualified resolver proves them.

Retrieval starts from authorized message Evidence and may expand to:

1. adjacent authorized messages in the same exact thread;
2. the parent message or supported attachment child;
3. occurrence-equivalent copies visible to the requesting principal; and
4. guarded cross-source hints under the existing retrieval budget.

Every returned excerpt retains mailbox, message, thread, body-part and attachment coordinates.

## 10. Operation matrix

| Source event | Required behavior |
| --- | --- |
| new delivered message | custody exact response, normalize one occurrence, bind thread, authorize current mailbox copy |
| reply in existing thread | add one message occurrence; do not rewrite earlier message Evidence |
| body/header bytes change under same ID | create successor revision; equal marker/different content conflicts fail closed |
| label add/remove | update mailbox-state revision; body revision remains stable when content is unchanged |
| exact `messagesDeleted` history event | retire only that mailbox occurrence after exact predecessor/current-authority check |
| list absence or get `403`/`404` | no deletion inference; defer/resync according to typed cause |
| expired history marker (`404`) | bounded full resync; preserve existing Evidence until exact reconciliation |
| mailbox deselected or connector disabled | hide every occurrence from that mailbox immediately |
| installation generation changes | fence old work; recapture under new authority before promotion |
| duplicate delivery/custody replay | return the exact existing result and resume incomplete downstream work |
| same message in two mailboxes | retain two occurrences/access envelopes; optionally fuse at retrieval |
| attachment added/changed | exact child custody and successor; parent lineage retained |
| attachment unavailable/oversized/encrypted | typed parked child; message may still succeed with explicit incompleteness |
| Pub/Sub delivery repeated/dropped | coalesce wake-ups; periodic history recovery remains authoritative |
| access changes after Evidence storage | immutable Evidence stays stored but is no longer retrievable/routable |

## 11. Package dependency graph

```text
fyralis.connectors.gmail.types/errors
  <- client <- custody
  <- normalization

fyralis.connectors.gmail.types + ingestion/evidence document contracts
  <- fyralis.connectors.gmail_documents
  <- fyralis.app.gmail_documents -> sole Evidence/Object stores
  <- fyralis.app.gmail_access -> sole document-entitlement store/current visibility

future, inactive paths: lifecycle <- governed

fyralis.connectors.gmail may depend on:
  fyralis.ingestion contracts/command authority
  shared connector HTTP/acquisition/custody ports
  shared document projection and grounding application services

fyralis.ingestion must not depend on connectors.gmail.
No V1 module may import donor fyraliscore ingestion or Gmail code.
```

The connector reuses the sole canonical Evidence writer, current authorization, acquisition state,
Kafka/S3 ports and Think batching. It must not add a Gmail-specific Evidence ledger, scheduler,
readiness authority or model path.

## 12. Provider-free fixture matrix

Fixtures must cover:

- plain text, HTML-only and multipart alternatives;
- Unicode/charset/transfer-encoding combinations;
- nested MIME, inline images and remote tracking URLs;
- large bodies, many recipients, many parts and oversized attachments;
- normal reply, forwarded mail, repeated quotations and signatures;
- duplicate/invalid headers, absent `Message-ID`, spoofed display names and Bcc absence;
- mailing lists, aliases and automated mail;
- same RFC message in two mailboxes with different Gmail IDs/labels;
- pagination, duplicate pages, history gaps and expired history markers;
- exact deletion, label changes, Trash/Spam policy and ambiguous `403`/`404`;
- installation generation change, mailbox deselection and credential loss;
- `429`, retryable quota `403`, `5xx`, malformed JSON and timeout;
- duplicate Pub/Sub wake-ups, missed wake-ups and watch renewal;
- attachment replay, malformed MIME, encrypted/unsupported/limit outcomes; and
- same history marker with different content conflict.

Representative provider-free load should use multiple mailboxes, long threads, repeated copies,
attachment-heavy messages and a large historical backfill while measuring API-equivalent request
units, raw bytes, messages, MIME parts, Evidence sections, elapsed time, peak memory, retry count and
lag. Parser throughput is not deployed or provider capacity.

## 13. Implementation boundaries

| Boundary | Smallest deliverable | Gate |
| --- | --- | --- |
| GM0 — this plan | Source model, authority, canonical units, operation matrix and certification sequence | Documentation and architecture review; no source code |
| GM1-local | Disabled installation/mailbox coverage contracts and strict read-only HTTP client | Principal verification, least scope, message/history page contracts, pagination/errors against loopback mock |
| GM2-local | Exact message and attachment custody | Request/response lineage, restart, duplicate, collision and generation proof through shared S3/Kafka |
| GM3-local | Bounded deterministic MIME normalization | Plain/HTML/multipart/Unicode/quoted/limit/malformed fixture matrix and stable revisions |
| GM4-local | Canonical message document and exact thread/message grounding | Durable pending Evidence, exact Objects, guarded actors, no broad access or Think |
| GM5-local | Mailbox occurrence authorization and cross-mailbox duplicate handling | Owner-only default, narrowing/disconnect/generation revocation, retrieval-only fusion |
| GM6-local — locally complete for unfiltered mailbox coverage | History/full-sync convergence and exact lifecycle | Expired cursor resync, deletion/label matrix, crash replay and absence ambiguity; query/label-filtered incremental coverage remains fail-closed |
| GM7-local — locally complete | Attachment document projection and contextual retrieval | Bounded text/PDF interpretation, typed parked children, parent/thread context, owner-only visibility and prompt-injection isolation |
| GM8-local — locally complete | Governed lifecycle and representative scale | Credential-bound mailbox fairness, full-sync/history recovery, authenticated-boundary push wake-ups, representative load receipt and zero Think routes |
| GM-live-runner — locally complete | Protected one-command snapshot for one user-OAuth mailbox | Exact discovery/message/attachment custody, restart and provider-off replay pass against an injected provider; no live-provider claim |
| GM-DWD-local — locally complete | Shared Workspace DWD authority and subject-token issuer | Synthetic service-account JWT, exact subject/scope binding, cache/refresh/401 recovery and Gmail composition pass without Google access |
| GM-live | Approved live Gmail shadow | Exact organization, mailboxes, OAuth/DWD mode, scope verification, retention, quotas and lifecycle with Think off |
| GM-think | Separately approved bounded model qualification | Exact mailbox/message scope, egress/model/cost ceiling and quality comparison |

Every boundary is a separate local commit. Live access does not authorize model egress. No Gmail
route is production-claimable before C19/C20 qualifies deployed identities, transport, retention,
recovery and Google restricted-scope obligations.

Implementation status through 2026-11-05: GM-live-runner now composes one exact user-OAuth mailbox
into restartable local discovery/message custody, deterministic normalization and provider-off
replay. GM-DWD-local adds one shared, memory-only DWD issuer that loads an opaque service-account
key reference, signs an exact subject/scopes RS256 assertion, performs a bounded token exchange,
refreshes five minutes early and retries one source `401` only after invalidation/remint. A strict
black-box spammer run now proves the shared issuer, bounded Admin SDK Directory discovery, active
selected-subject admission and Gmail/Calendar/Drive reads through one authority. Directory discovery
does not widen the explicit DWD or source allowlists. This remains provider-free proof; it does not
claim a real Workspace administrator grant, live impersonation, continuous History/watch or
production secret delivery. GM1-local provides a closed
disabled-by-default installation
contract, exact `gmail.readonly` scope, explicit user-OAuth versus domain-wide-delegation mode and
sorted selected mailboxes. Every runtime credential is bound to one mailbox subject even when one
installation selects many domain-wide-delegated mailboxes. A loopback-tested read-only client
strictly verifies that mailbox's profile and reads one bounded message-list or history page with
exact repeated-label query encoding, closed response fields, increasing history IDs, typed expired
history and generation rechecks. Exact message/body/attachment custody begins in GM2; GM1 stores no
provider bytes and creates no Evidence. GM2 reads one exact `format=FULL` message plus every
attachment response issued by its bounded MIME tree, verifies identities/sizes and commits one
atomic versioned bundle through the shared raw object-store and confirmed `fyralis.v1.raw.gmail`
broker lane. GM3 replays only that sealed bundle, verifies every embedded response and attachment,
walks bounded MIME, prefers plain text inside an alternative, sanitizes HTML without network I/O,
preserves authored/quoted/signature regions and emits separate content, mailbox-state, full
semantic and raw-custody digests. Raw JSON formatting therefore cannot change message semantics,
while label/history changes cannot masquerade as body changes. No normalized/control/DLQ Gmail
topics are active. GM4 converts the dossier into one internal-only message document, persists it
through the sole canonical Evidence ledger and binds every inserted section to distinct exact
mailbox-message and mailbox-thread source Objects. Header addresses remain guarded assertions, not
Person Objects. GM5 replaces that internal-only head with an owner-only current entitlement when
the exact installation authority still matches. Disablement, mailbox deselection, generation
change and any authority mismatch fail closed; older observations cannot restore newer revocation.
Canonical mailbox occurrences remain separate. A retrieval-only selector may suppress visible
copies only when one guarded RFC `Message-ID` and a mailbox-independent semantic-content digest
both match. GM6 adds one shared live acquisition resource per selected unfiltered mailbox. It
custodies each full-sync or history discovery page, durably applies every issued mutation, and only
then advances the compare-and-swap cursor. Immutable mailbox-state revisions retain current labels
and exact deletion separately from stable body Evidence. Active heads carry typed full- or
history-hydration custody provenance; deleted heads require typed exact history-deletion
provenance. An exact deleted head can revoke an already stored occurrence through the existing
entitlement service. Expired history starts a bounded full resync from a newly verified marker;
list absence and ambiguous `403`/`404` never delete. Query/label-filtered configurations remain
rejected because Gmail history does not reproduce the complete `messages.list` predicate. Deployed
operation and Think remain absent.

GM7 replays exact child bytes from the sealed GM2 bundle while preserving GM3's descriptor-only
message dossier. Bounded UTF-8 text and text-bearing PDF children become separate document
occurrences with exact attachment, parent-message and thread lineage. Unsupported, malformed,
encrypted, OCR-required, empty and over-limit children remain typed parked outcomes with no
Evidence. Interpreted content is marked as untrusted source material at both document and block
boundaries. Current access is mailbox-owner-only under the same installation authority as the
parent, and contextual retrieval checks current visibility for parent and child independently.
No schema, deployed lifecycle, route, model or Think behavior changes in GM7.

GM8 pins each acquisition worker to the exact mailbox subject of its credential, so a delegated
installation may cover many mailboxes without allowing one subject token to lease another
mailbox. The shared lease store now supports an exact resource selector and an idempotent wake that
changes only `next_eligible_at`; it never changes the durable cursor. A strict wrapped Pub/Sub
payload parser and coalescer retain only the greatest history marker per mailbox after an external
authentication boundary, then schedule the authoritative periodic/history worker sooner. Dropped
pushes remain recoverable through polling. A bounded local cycle gives every supplied mailbox one
turn and continues after a typed failure. Provider-free composition reaches owner-visible message
and attachment Evidence with zero readiness or Think routes. A content-free local receipt covers
5,000 messages across eight mailboxes, 1,250 attachment children, 200 threads and 50 duplicate-copy
groups in 7.516 seconds at about 83.6 MiB peak RSS. This is parser/composition evidence, not live
Google behavior or production capacity. Deployed JWT verification, watch registration/renewal,
public delivery and live quota behavior remain TODO-20261029-099.

## 14. Replacement and cleanup lifecycle

### Added by this source

- one Gmail connector package, sanitized fixtures and scoped architecture tests;
- installation/mailbox authority, MIME message and attachment contracts;
- exact Gmail raw resources and normalized message revisions; and
- provider-free and later live qualification receipts.

### Modified

- the source capability registry and disabled runtime composition;
- source-specific release/operation matrices; and
- learning records after each completed boundary.

### Superseded

- any donor or ad-hoc email assumptions are superseded as design references only; no donor code is
  ported or imported.

### Preserved

- `NormalizedEnvelopeV1`, Evidence canonicalization and trusted command derivation;
- shared S3/Kafka custody, acquisition state and coordinator;
- durable pending-grounding outcome and sole readiness writer;
- existing document parsers, Object bridge, retrieval and Think batching; and
- historical migrations, receipts and failed-run artifacts.

### Not added in GM0

No runtime code, schema, migration, topic, credential, provider access, model call, Think route or
production deployment changes. Temporary paths introduced later must name their owner and removal
gate in the boundary that introduces them.

## 15. Deliberately excluded from initial Gmail certification

- sending, drafting, deleting, modifying labels or any other write;
- Google Chat, Contacts, Tasks and Calendar semantics;
- remote image/link crawling or malware execution;
- S/MIME or client-side-encrypted body decryption;
- drafts as company facts;
- tenant-wide visibility inferred from administrator acquisition;
- Person identity inferred from display name or address alone;
- canonical collapse of copies across mailboxes;
- Vault/legal-hold/eDiscovery claims; and
- automatic Think activation.

## 16. Current official references

- [Synchronize clients](https://developers.google.com/workspace/gmail/api/guides/sync)
- [Push notifications](https://developers.google.com/workspace/gmail/api/guides/push)
- [Messages resource](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages)
- [Message get](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get)
- [History list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.history/list)
- [Threads](https://developers.google.com/workspace/gmail/api/guides/threads)
- [Scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Server-side authorization](https://developers.google.com/workspace/gmail/api/auth/web-server)
- [Usage limits](https://developers.google.com/workspace/gmail/api/reference/quota)
- [Error handling](https://developers.google.com/workspace/gmail/api/guides/handle-errors)

These facts were checked on 2026-10-29. GM-live must re-check current documentation and the exact
approved account rather than treating this plan as permanent provider truth.
