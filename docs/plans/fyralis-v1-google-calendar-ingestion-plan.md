# Fyralis V1 Google Calendar ingestion plan

## 2026-11-06 — Native acquisition restoration

Native CalendarList, Events and ACL acquisition is the sole active source architecture. The
source-local MCP snapshot/lookup experiment is retired under the native restoration plan. The
replacement gate exercises the three native collections, exact custody, recurrence/cancellation,
sync expiry, authority fencing, shared Workspace DWD and provider-off native snapshot replay.
No live Google access or administrator grant is claimed.

Lifecycle inventory before implementation:

- Added: no runtime, schema, migration, configuration, credential, topic or compatibility flag.
- Modified: Calendar package exports and native/source-MCP plan status.
- Superseded and deleted: Calendar MCP adoption, ingestion, types, qualification runner,
  synthetic MCP-only fixtures and tests; the Google-only qualification helper/test retire with
  Gmail and Drive.
- Preserved: CalendarList/Events/ACL clients and independent sync cursors, terminal CalendarList
  metadata compatibility, custody, normalization, recurrence, cancellation/access semantics,
  governed subject workers, authenticated wake-up contracts, user-OAuth native runner/replay and
  shared Workspace DWD. Existing canonical writers, schemas, migrations and historical proof
  artifacts remain unchanged.
- SHARED-SEAM: integration owner retires the cross-source Google/Slack/Notion adoption test and
  updates the shared playbook, registries and learning records. Preserve its historical proof JSON.

No dual acquisition path remains in this package. Existing deployed/live qualification gates stay
explicit; source-MCP live comparison is superseded, not a requirement for native activation.
Executed proof and integration seams are recorded in
`../reports/google-workspace-native-restoration-20261106.md`.

- **Date:** 2026-10-29
- **Status:** CAL8-local is implemented and provider-free qualified; later boundaries remain
  disabled until their own local, live and release gates pass
- **Target:** Google Calendar API v3, read-only calendar and event ingestion
- **Governing product plan:**
  [`fyralis-v1-product-completion-execution-plan.md`](fyralis-v1-product-completion-execution-plan.md)
- **Governing ingestion plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)
- **Donor use:** any local `fyraliscore` calendar code is read-only audit material. It is not an
  implementation source of truth and must not be imported.

## 1. Purpose

Google Calendar is the company's time and coordination record, not proof that a meeting happened or
that an invited person attended. Its useful source facts include what was scheduled, when and where,
who organized or was invited, how invitees responded, what series or exception an occurrence belongs
to, which source documents were attached, and how that plan changed or was cancelled.

The connector should help answer questions such as:

- What meetings, deadlines, launches or absences are scheduled for a project and who is involved?
- When was a plan moved, cancelled or materially changed, and which exact calendar copy reported it?
- Which meeting links to a Drive document, Fireflies transcript or Gmail-created event?
- Is a claimed decision supported by an actual meeting artifact, or only by a calendar invitation?
- Which upcoming commitments conflict or lack an accepted owner?

It must not turn an invitation into attendance, an attendee address into a verified Person, a
conference link into authorization, a recurring rule into unbounded Evidence, or administrator
acquisition into company-wide read access.

## 2. Product decision in one sentence

Represent each **subject-and-calendar-local event copy** as a versioned coordination document,
preserve recurring masters and exceptions as exact linked source resources, reconcile CalendarList,
ACL and Events collections through independent sync tokens, and fuse equivalent copies only during
authorized retrieval.

## 3. Source model and authority

```text
Google Calendar installation generation
  |
  +-- credential subject A ---------------- credential subject B
  |      |                                        |
  |      +-- CalendarList cursor                  +-- independent CalendarList cursor
  |      +-- selected calendar C1                 +-- selected calendar C2
  |             +-- Events cursor                       +-- Events cursor
  |             +-- ACL cursor when readable            +-- ACL cursor when readable
  |             +-- event copy e1                        +-- event copy e1-copy
  |             +-- recurring master r1                  +-- ...
  |                    +-- changed/cancelled exception x1
  |
  +-- explicit selected-subject, selected-calendar and event-type ceilings
```

One user OAuth credential grants only the calendars visible to that user. Domain-wide delegation is
a separate administrator-approved authority, and each delegated token still impersonates exactly
one approved subject. One installation may select several subjects, but each runtime credential and
worker must be bound to one subject before provider I/O.

Every raw resource, cursor, document and entitlement binds:

- tenant, connector installation and immutable generation;
- exact Google Cloud/OAuth client authority and authorization mode;
- exact credential subject represented by the token;
- exact calendar ID selected from that subject's current CalendarList;
- approved event types and Evidence-admission/retention policy; and
- the exact granted scope set.

The proposed least-privilege read set is `calendar.events.readonly`,
`calendar.calendarlist.readonly` and `calendar.acls.readonly`. ACL reads can still be unavailable to a
subject whose provider role cannot read them; that condition narrows access rather than widening it.
CAL1 must prove whether these exact scopes cover every intended read and must not silently replace
them with a write-capable or broad Calendar scope.

The CalendarList is discovery, not authorization to ingest everything it contains. A calendar must
be explicitly selected, currently present for the credential subject and readable at the required
detail level. `freeBusyReader` coverage is not event-detail coverage and produces no canonical event
Evidence in the initial implementation.

## 4. Canonical semantic units

### 4.1 Calendar-local event copy

The primary immutable identity is:

```text
(installation generation, credential subject, calendar ID, Google event ID)
```

The same real-world invitation can appear as different provider copies with different event IDs,
private fields, attendee responses, visibility and lifecycle. Fyralis preserves those copies. An
`iCalUID` is a guarded equivalence hint, not a canonical merge key. It is shared by recurring
occurrences and can cross calendar systems.

One semantic revision includes only provider-returned fields needed for meaning and provenance:

- event status/type, summary, description and location;
- all-day or timed start/end with original time-zone context;
- organizer, creator and attendee assertions, including response/optional/resource flags;
- recurrence rules, recurring master ID and original occurrence start where present;
- sequence, updated time and stable event identity fields;
- transparency/visibility and whether attendees were omitted;
- conference type and non-secret display metadata;
- Drive attachment IDs/titles/media types as guarded references; and
- exact source-copy/calendar coordinates.

ETag and exact raw bytes remain custody/replay facts. A stable semantic digest is separate from raw
serialization so key order or response formatting cannot create a false event revision. Same source
clock/identity with different semantic content is a conflict, not last-write-wins.

### 4.2 Recurring master and exceptions

The source graph is preserved rather than flattened:

```text
recurring master event
  +-- recurrence rules and series identity
  +-- changed exception (recurringEventId + originalStartTime)
  +-- cancelled exception (recurringEventId + originalStartTime)
```

The canonical source does not create one permanent Evidence row for every theoretical future
occurrence. The master and explicit provider exceptions are durable. Retrieval may materialize a
bounded occurrence window from the exact rules, time zone and exceptions, with the result labelled
as a derived view. A changed exception is its own source event copy. Cancelling one occurrence does
not delete the series; cancelling the master does not erase historical revisions.

### 4.3 Event families

Calendar exposes semantically different event types:

- `default`: ordinary meetings, deadlines and coordination events;
- `fromGmail`: Gmail-derived schedule facts, retained as Calendar assertions without merging into
  Gmail Evidence;
- `focusTime` and `outOfOffice`: personal availability/status facts;
- `workingLocation`: sensitive location/status data; and
- `birthday`: personal/contact data with little initial company-state value.

CAL1 keeps an explicit closed event-type policy. The proposed V1 default admits `default` and
`fromGmail`. Focus/out-of-office may be enabled as minimal status Evidence by explicit policy.
Working location and birthdays remain excluded until an owner selects their product value,
retention and privacy treatment. Unknown future event types fail closed instead of becoming generic
events.

### 4.4 Attachments, conference data and descriptions

Calendar attachments are references, not attachment custody. A Drive `fileId` may link to the
independently authorized Drive source; the Calendar connector does not fetch the URL. Conference
join links, dial-in PINs and access codes are not indexed as ordinary Evidence or written to logs.
Non-secret provider/conference type can remain searchable. Descriptions and locations are untrusted
source text: URLs are retained as text where policy allows but are never fetched or executed.

## 5. End-to-end target flow

```text
subject-bound credential
          |
          v
CalendarList full/incremental sync ---- CalendarList watch (wake-up only)
          |
          v
explicit currently selected calendars
          |
          +--------------------+
          |                    |
          v                    v
    Events sync            ACL sync when readable
          |                    |
          +------ exact raw custody + independent cursors
                               |
                               v
                 deterministic event normalization
                               |
                +--------------+----------------+
                |              |                |
                v              v                v
          event document  series/exception  guarded actor,
                          relationships      Drive/conference hints
                |              |                |
                +--------------+----------------+
                               |
                               v
                   canonical Evidence pending grounding
                               |
                               v
                  current calendar-copy authorization
                               |
                               v
                   existing retrieval and Think batching
```

Events, CalendarList and ACL are separate authority collections with separate cursors and raw
custody. A notification only wakes the relevant durable resource; it never supplies event content,
changes a cursor or proves deletion. Periodic incremental recovery remains authoritative.

## 6. Acquisition and cursor rules

### 6.1 Subject and calendar discovery

Each subject has one durable CalendarList resource. A full list includes hidden/deleted entries as
required for later incremental consistency and locally applies the configured calendar allowlist.
The connector does not use `minAccessRole` or organization-only provider filters as a substitute for
local policy because Google does not permit those filters with a CalendarList sync token.

Only a complete, custodied terminal page chain may issue or retire selected-calendar work. A changed
CalendarList entry, ACL or calendar metadata requires re-evaluating access but does not by itself
rewrite event content.

### 6.2 Complete event synchronization versus content policy

Google does not allow `timeMin`, `timeMax`, `q`, `orderBy`, `updatedMin` or extended-property filters
with an Events sync token. Therefore the authoritative lifecycle resource uses an unfiltered,
non-expanded (`singleEvents=false`) collection with deleted events included and a fixed explicit
event-type set. Its initial full sync can be large and must be restartable across bounded pages.

An Evidence-admission or retention window is applied **after exact custody and classification**. It
cannot change the provider query while claiming the same lifecycle cursor. If a deployment chooses
a partial acquisition filter, it must use a separately named incomplete-coverage mode and cannot
claim exact deletion, move or historical convergence outside that window.

The next sync token appears only on the terminal page. The durable cursor advances only after every
page and issued mutation is custodied and classified. A `410 Gone` expires that collection's token
and triggers a new full sync; it does not delete prior Evidence. A page token is opaque and may be
followed only against the same provider origin and exact frozen query.

### 6.3 ACL synchronization

Where the credential subject can read a calendar's ACL, the connector keeps a separate full/
incremental ACL chain with deleted rules included. `role=none` is an exact ACL-rule removal, but it
does not prove how organization policy, group membership or event-private visibility resolved for a
particular person. Unknown groups/domains and unavailable ACLs therefore fail closed.

Where ACL reads are forbidden despite the granted scope, Calendar event acquisition may continue
for the exact credential subject, but no additional Fyralis principals inherit access from that
calendar.

### 6.4 Bounded throughput and failures

Scheduling is fair by credential subject and selected calendar. Every lease has bounded pages,
events, bytes and elapsed time; a large historical sync yields without preventing current work on
other calendars. Rate limiting and `5xx` use bounded jittered retry. Authentication, scope, policy,
shape and same-revision conflicts park or disable rather than retry forever. Provider error bodies,
tokens and conference secrets never enter diagnostics.

## 7. Time, recurrence and deterministic normalization

The normalizer operates only on exact custodied responses and must:

1. distinguish all-day `date` values from timed `dateTime` values;
2. treat an all-day end date as exclusive and never invent a wall-clock instant;
3. validate IANA time-zone names and preserve both original local representation and normalized UTC
   instant for timed events;
4. make offset-equivalent timestamps semantically equal without erasing original provenance;
5. preserve RFC 5545 recurrence lines deterministically and reject unsupported/malformed rules;
6. keep recurring masters, ordinary events and exceptions distinct;
7. sort set-like participants and attachments by stable provider coordinates while preserving
   meaningful provider order where documented;
8. mark `attendeesOmitted=true` as incomplete rather than treating an absent attendee as removed;
9. sanitize description/location text without resolving URLs or interpreting instructions; and
10. keep content, schedule/participant state and raw-custody digests independently inspectable.

An invitee response is a provider-reported scheduling response, not proof of physical or virtual
attendance. An event in the past is not proof that it occurred. A cancelled event is a source status
transition, not deletion of its historical content.

## 8. Access model

The safest default principal is the exact credential subject whose calendar copy was acquired.
Administrator setup, DWD acquisition authority, organizer/creator/attendee fields and a domain
string do not themselves grant Fyralis access.

Additional access requires a current, complete policy decision over:

- current selected subject and calendar membership;
- current CalendarList role and exact calendar identity;
- a complete readable ACL snapshot where applicable;
- event visibility/private-detail shape and whether attendee data was omitted;
- mapped current user/group/domain principals; and
- the exact installation generation and authority revision.

Provider ACL `reader` can still hide private-event details. The connector authorizes only the bytes
actually returned to the credential subject and never reconstructs hidden details. Group/domain
rules require a separately current membership resolver; they do not expand from the email string.

Calendar deselection, loss of subject authority, ACL narrowing, role downgrade, calendar removal,
connector disablement or generation replacement immediately hides already-stored Evidence affected
by that authority. Immutable Evidence and raw custody remain for audit/retention; they are not
routable or retrievable. Stale grants cannot overwrite a newer restrictive observation.

## 9. Object, actor and retrieval contract

The initial exact source Objects are:

- one calendar event-copy Object for subject/calendar/event ID;
- one recurring-series Object for a master where applicable; and
- the existing Drive document Object only after the independent Drive connector resolves an exact
  attachment ID under current Drive authority.

Existing broad Object kinds are reused with versioned Calendar source-reference namespaces; CAL0
does not add an Object-kind migration. Organizer, creator and attendee emails become guarded actor
references, not Person Objects or identity merges. Calendar resource attendees (rooms/equipment)
are not people.

Retrieval starts from currently authorized event Evidence and may expand within a bounded budget to:

1. its recurring master and explicit changed/cancelled exceptions;
2. another visible calendar-local copy with matching `iCalUID` and semantic facts;
3. an independently authorized Drive attachment;
4. a visible Fireflies meeting/transcript linked by qualified meeting identity or bounded time/
   participant hints; and
5. visible Gmail or other source context through guarded links, never by address alone.

Every result retains subject, calendar, event, series/exception and field coordinates. Cross-source
matching is a retrieval hypothesis unless an exact provider ID relationship proves it. No Calendar
boundary changes the model prompt, model-call budget or Think batching.

## 10. Operation matrix

| Source event | Required behavior |
| --- | --- |
| event created | custody exact copy, normalize, bind event/series, authorize current subject/policy |
| summary/description/location changes | create semantic successor; retain predecessor |
| time/time-zone/all-day changes | create schedule successor without inventing occurrence/attendance |
| attendee or response changes | create participant-state successor; omission remains incomplete |
| recurring master changes | update master; derive bounded occurrence views only at retrieval |
| one recurring exception changes | update only exact exception plus relationship to master |
| one recurring instance cancelled | exact cancelled exception; do not cancel series |
| event `status=cancelled` from complete sync | retire current copy after predecessor/current-authority check; preserve history |
| event moved between calendars/organizers | process exact cancellation/new copy independently; `iCalUID` is only a guarded link |
| event becomes private or returned detail narrows | replace/revoke readable detail according to current authority; never retain stale visibility |
| calendar ACL narrows or role is downgraded | hide affected already-stored Evidence before any new release |
| calendar removed/deselected | stop acquisition and hide its Evidence; list absence outside complete sync proves nothing |
| subject removed or credential revoked | fence work and hide every copy dependent on that subject |
| installation generation changes | reject old work/cursors; recapture before promotion |
| CalendarList/Events/ACL sync token returns `410` | full resync only that collection; no deletion inference |
| ordinary `403`/`404` or timeout | typed ambiguity/retry/restriction; never guess deletion |
| duplicate page/event/notification | idempotent exact replay; resume incomplete downstream work |
| same source clock with different content | quarantine conflict; do not choose arrival order |
| same event visible on several calendars | preserve copies/access; optional visible-only retrieval fusion |
| attachment present | retain guarded Drive ID/reference; never fetch through Calendar |
| conference data present | retain non-secret type metadata; do not index credentials/join secrets |
| unsupported/unknown event type | typed parked record; no generic Evidence |
| push repeated/dropped/late | coalesce wake-up; periodic sync remains authoritative |
| access changes after Evidence storage | immutable bytes remain stored but become non-retrievable/non-routable |

## 11. Package dependency graph

```text
fyralis.connectors.google_calendar.types/errors
  <- client <- custody
  <- normalization

fyralis.connectors.google_calendar.types + shared document contracts
  <- fyralis.connectors.google_calendar_documents
  <- fyralis.app.google_calendar_documents -> sole Evidence/Object stores
  <- fyralis.app.google_calendar_access -> sole entitlement/current visibility stores

fyralis.connectors.google_calendar.lifecycle
  <- future governed worker

fyralis.app.google_calendar_context
  <- exact normalized Calendar facts + already visibility-filtered source candidates
```

`fyralis.connectors.google_calendar` may depend only on source-neutral ingestion contracts,
command authority, shared HTTP/acquisition/custody ports and shared document contracts. The
application layer owns persistence, grounding and access. `fyralis.ingestion` must not import the
connector. Calendar may emit guarded references to Drive/Fireflies/Gmail but must not import their
runtime clients or bypass their authorization services.

No V1 module may import donor `fyraliscore` ingestion or Calendar code. Architecture checks must
reject donor imports and connector-to-app/model/readiness dependencies before CAL1 closes.

## 12. Provider-free fixture and load matrix

Immutable sanitized fixtures must cover:

- timed events with `Z`, positive/negative offsets and equivalent instants;
- all-day exclusive ends, daylight-saving boundaries and invalid time zones;
- Unicode summaries/descriptions/locations and raw JSON key-order volatility;
- one-off, recurring master, normal instance, changed exception and cancelled exception;
- recurrence rules with exclusions/additional dates and malformed/unsupported rules;
- default/fromGmail/focus/out-of-office/working-location/birthday/unknown event types;
- organizer, creator, optional/resource attendees and every response state;
- `attendeesOmitted`, large groups and same-copy participant changes;
- private/confidential/default/public visibility and detail-redacted responses;
- conference metadata, secret-bearing entry points and Drive attachments;
- same `iCalUID` across subjects/calendars with equal and different content;
- CalendarList, Events and ACL pagination with independent terminal sync tokens;
- exact cancelled events/ACL `none`, ambiguous absence and all three token-expiry paths;
- duplicate/reordered pages, provider clock collisions and generation changes;
- `429`, retryable `5xx`, non-retryable auth/scope failures, timeout and malformed JSON;
- repeated/missed/late watch wake-ups and channel renewal/expiration; and
- prompt-like descriptions that remain untrusted Evidence.

Representative provider-free load should include many subjects/calendars, long historical event
sets, recurring series with exceptions, duplicate copies and ACL churn. It records pages, raw bytes,
events, exceptions, participants, Evidence sections, elapsed time, peak memory, retry count, cursor
lag and zero model calls. Local parser/scheduler throughput is not a production or Google-quota
claim.

## 13. Implementation boundaries

| Boundary | Smallest deliverable | Gate |
| --- | --- | --- |
| CAL0 — this plan | Source model, authority, canonical units, operation/access matrix and certification sequence | Documentation and architecture review; no source code |
| CAL1-local — locally complete | Disabled subject/calendar/event-type contracts and strict read-only client | Exact scopes, subject binding, CalendarList/Events/ACL one-page contracts, pagination/errors against loopback mock |
| CAL2-local — locally complete | Exact CalendarList, Events and readable-ACL custody | Independent request/response/cursor lineage, restart, duplicate, collision and generation proof through shared S3/Kafka |
| CAL3-local — locally complete | Deterministic event/series normalization | Time-zone/all-day/recurrence/exception/participant/event-type/secret/limit fixture matrix and stable revisions |
| CAL4-local — locally complete | Canonical coordination documents and exact event/series grounding | Durable pending Evidence, exact Objects, guarded actors/attachments, no broad access or Think |
| CAL5-local — locally complete | Current subject/calendar-copy authorization and visible-only duplicate fusion | Owner/subject default, ACL/visibility narrowing, disconnect/deselection/generation revocation and no stale grants |
| CAL6-local — locally complete | CalendarList/Events/ACL convergence and exact lifecycle | Three independent token-expiry resyncs, cancellation/move/access matrix, crash replay and absence ambiguity |
| CAL7-local — locally complete | Bounded recurring occurrence and cross-source context retrieval | Exact master/exception view, independently authorized Drive attachment and meeting context, no secret leakage |
| CAL8-local — locally complete | Governed lifecycle, watch wake-ups and representative scale | Subject-bound fairness, cursor-preserving notifications, provider-free complete path, load receipt and zero Think routes |
| CAL-live-runner — locally complete | Protected one-subject user-OAuth snapshot, exact local custody and provider-off replay | Injected-provider CalendarList/Events/ACL capture and byte-identical replay without token/client |
| CAL-DWD-local — locally complete | Shared Workspace DWD authority and subject-token issuer | Synthetic service-account JWT, exact subject/scope binding, cache/refresh/401 recovery and Calendar composition pass without Google access |
| CAL-live | Approved live Google Calendar shadow | Exact organization, subjects, selected calendars, OAuth/DWD, scopes, ACL limits, quotas, event types and lifecycle with Think off |
| CAL-think | Separately approved bounded model qualification | Exact subject/calendar/event scope, egress/model/cost ceiling and quality comparison |

Every boundary is a separate local commit. Live Calendar access does not authorize model egress.
No Calendar route is production-claimable before C19/C20 qualifies deployed identities, transport,
retention, recovery, notification authentication and Google OAuth obligations.

Implementation status through 2026-11-05: CAL-DWD-local adds the shared Workspace DWD issuer used
by Calendar, Gmail and Drive. It signs exact subject/scopes assertions from an opaque key reference,
keeps access tokens only in memory, refreshes early and allows one bounded `401` remint. Calendar
composition accepts only DWD-mode installations, selected subjects, exact Calendar read-only scopes
and the same tenant. A strict black-box spammer run now proves Directory-grounded active subject
selection and CalendarList acquisition through that same issuer. It also qualifies documented
standard CalendarList metadata and terminal pages without continuation tokens; Events and ACL pages
retain their stricter continuation contract. This is provider-free proof, not a live administrator
grant or production secret-delivery qualification.

CAL1-local provides a closed disabled-by-default installation
contract with exact user-OAuth versus domain-wide-delegation mode, sorted selected subjects and
calendars, and the exact three read-only Events, CalendarList and ACL scopes. User OAuth selects one
subject; a domain-wide installation may select several, while every runtime credential remains
bound to exactly one subject. The initial event-type policy admits only default, Gmail-derived,
focus-time and out-of-office values; working location, birthdays and unknown future types cannot be
configured.

A strict loopback-tested client reads one bounded CalendarList, Events or ACL page. It requests
deleted/hidden authority facts explicitly, keeps recurring events non-expanded, uses no date/query
filters, preserves exact response bytes and rejects unknown top-level fields, substituted primary
identity, duplicate IDs, page overflow, malformed continuation state and configuration changes.
Each collection has an independent typed `410` full-resync outcome. Event `403`/`404` remains
ambiguous and ACL denial becomes an explicit unavailable result; neither means deletion.

CAL2-local now seals every acquired CalendarList, Events and readable-ACL page as a deterministic
`google-calendar-raw-page-v1` bundle through the shared V2 object-store and confirmed-broker
custody contract. The bundle preserves the exact provider response bytes and their digest while
binding the installation authority digest, generation, credential subject, collection, selected
calendar, exact request cursor and exact returned continuation. CalendarList, Events and ACL use
independent capture identities; an exact duplicate resumes idempotently after a partial publish,
while the same identity with different bytes conflicts. Only `fyralis.v1.raw.google_calendar` is
active. Normalized/control/DLQ topics, lifecycle cursor advancement, workers and downstream
semantics remain absent until their named boundaries.

CAL3-local now replays only sealed Events bundles into bounded deterministic page dossiers and
calendar-local event copies. Timed boundaries retain the provider representation and qualified IANA
zone while semantic schedule revisions use a normalized UTC instant; offset-equivalent values
therefore converge without losing provenance. All-day boundaries remain dates with an exclusive
end. Recurring masters, changed exceptions, cancelled exceptions and standalone copies remain
distinct, with strict supported recurrence lines and no theoretical occurrence expansion.

Content, schedule and participant revisions are independently stable. Provider formatting, object
key order, event page order, ETag and source-clock-only volatility do not change semantic identity;
the same source clock with different semantic content does. Actor emails and Drive IDs remain
guarded source assertions, attendee responses never claim attendance, and set-like attendees,
attachments and recurrence lines are unique and sorted. Conference join coordinates, PINs,
passcodes and attachment URLs remain only in exact raw custody; the dossier retains non-secret
conference type and Drive file identity. Unknown/unselected event types, malformed zones/times/
recurrence, authority substitution, duplicate identities and configured ceilings fail closed. No
Evidence, Object, access, cursor or route behavior is added.

CAL4-local turns each selected normalized event copy into one internal-only coordination document.
The source-grounded primary claim uses a canonical identity over installation generation,
credential subject, calendar and event ID. Recurring masters and explicit exceptions also carry a
separate exact series identity. Every canonical section repeats one trusted identity heading with
distinct event and series mention spans, so existing Object binding can resolve both without
conflating their namespaces. Both Objects use the existing broad `other` kind; no migration or
model-layer kind is added.

Organizer, creator and non-resource attendee emails remain sorted guarded actor references rather
than Person Objects. Calendar Drive IDs remain guarded attachment assertions rather than fetching,
authorizing or registering Drive documents. Projection admits only its authority-derived grounding
principal, writes through the existing document/Evidence ledger and leaves the resulting document
route pending. It creates no generic route, readiness record, access grant, grounding work item,
model call or Think outbox entry. Current user access remains exclusively CAL5.

CAL5-local replaces grounding-only visibility with exactly the configured owner principal of the
credential subject, and only while the same installation, generation, subject, selected calendar
and full authority digest remain current. Provider administrators, organizer/creator/attendee
addresses, domains and Calendar ACL strings grant nobody implicitly. Disablement, installation
replacement, generation change, subject/calendar deselection or any changed authority fails closed
and hides already-stored Evidence. The existing monotonic entitlement ledger prevents an older
allow observation from undoing a newer revocation.

Canonical copies remain separate. Where an event has one `iCalUID`, a guarded retrieval-only fusion
key additionally requires identical content, schedule and participant revisions. Retrieval filters
every candidate through current principal visibility before grouping and chooses a deterministic
representative. The key never merges Evidence, Objects, custody or entitlements, and differing copy
  state cannot fuse. Additional ACL-derived principals remain unavailable until CAL6 has a complete
current ACL state; CAL5's owner-only decision is deliberately narrower, not an inferred ACL grant.

CAL6-local now gives CalendarList, Events and ACL separate stable live-resource identities and
opaque cursors. A typed `410` clears and versions only the exactly leased collection cursor while
retaining its fencing lease; no other subject, calendar or collection cursor changes. Each
custodied page is classified at its trusted local cursor version. Immutable revisions and one
current head per subject/collection/calendar/item make exact replay a no-op, ignore stale work and
reject same-version/different-content conflicts.

Only explicit provider facts change lifecycle state: CalendarList `deleted=true`, event
`status=cancelled`, ACL `role=none`, or typed ACL unavailability. Ordinary `403`/`404`, timeout and
absence create no destructive fact. Event moves remain an exact cancellation in one calendar and
an independent current copy in another; `iCalUID` does not convert them into one mutation. Current
access snapshots are fail-closed and bind tenant, source, installation, generation and authority
digest before they may narrow an entitlement. Group/domain membership and broader ACL-derived
grants remain unimplemented, as do deployed workers, watch delivery, routes, readiness and Think.

CAL7-local adds only derived retrieval behavior. A caller supplies a timezone-aware window of at
most 366 days and an explicit result ceiling; the mature RFC recurrence engine materializes exact
master rules, then applies changed and cancelled exceptions by their original occurrence identity.
Moved-in exceptions can enter the window, moved-out exceptions leave it, and the result says
`persisted=false`. No theoretical occurrence becomes Evidence or an Object.

Context selection consumes only source/document pairs already visibility-filtered by existing
retrieval authority. Exact Calendar series and Drive-file references are distinguished from a
Fireflies meeting hypothesis, which requires bounded start-time proximity plus at least two shared
source actor assertions. Email alone never links meetings. Gmail context is not fabricated because
Calendar exposes no exact Gmail message/thread ID; it remains unavailable until a real guarded
provider relationship exists. Selection is bounded and deterministic and fetches no other source.
No route, readiness, prompt, model-call or Think batching behavior changes.

CAL8-local composes the provider-free acquisition path without deploying it. One worker is bound to
one exact credential subject and may lease only that subject's pre-registered CalendarList, Events
and ACL resources. It gives each supplied subject one bounded turn, custodies one deterministic
governed page before lifecycle classification and advances the opaque collection cursor only after
both are durable. The governed page contains the exact typed page plus the immutable CAL2 raw
bundle, so a crash after custody replays without another provider read or a second response parser.
Typed sync expiry invalidates only the leased collection and immediately resumes a bounded full
read; ACL unreadability records a restrictive exact fact while ordinary ambiguity remains
non-destructive.

Already-authenticated watch notifications are only acceleration hints. Exact channel and provider
resource bindings may wake one selected acquisition resource, but message numbers and resource
states cannot alter its cursor or establish content/deletion. Duplicate, late and missed hints
therefore degrade to the polling authority. The local representative gate processes 32 independent
credential subjects and 96 resources with content-free duration/RSS/page/byte/mutation telemetry,
zero model calls and zero ready routes. This proves bounded local composition, not Google quota,
public webhook, deployed-worker or production capacity behavior.

## 14. Replacement and cleanup lifecycle

### Added by this source

- one Google Calendar connector package, sanitized fixtures and scoped architecture tests;
- installation/subject/calendar/event/recurrence/ACL contracts;
- exact Calendar raw resources and deterministic coordination documents; and
- provider-free and later separately approved live qualification receipts.

### Modified

- the source capability registry only when each stage gains a real producer/consumer;
- source-specific release and operation matrices; and
- learning records after each completed boundary.

### Superseded

- donor or ad-hoc calendar assumptions are superseded as design references only; no donor code is
  ported or imported.

### Preserved

- `NormalizedEnvelopeV1`, Evidence canonicalization and trusted command derivation;
- shared S3/Kafka custody, acquisition state and coordinator;
- durable pending-grounding outcome and sole readiness writer;
- existing document projection, Object bridge, authorization, retrieval and Think batching;
- Gmail/Drive/Fireflies source occurrences and their independent access; and
- historical migrations, receipts and failed-run artifacts.

### Not added through CAL8

No credential, live provider access, model call, Think route or production worker is added. CAL2
adds only the raw Calendar topic to the source capability registry and disposable local topic
manifest. CAL6 adds the exact immutable/current lifecycle schema and tenant RLS; CAL7 adds one
already-locked RFC recurrence dependency but no persistence. CAL8 adds a provider-free governed
worker and authenticated-boundary wake contract but no public webhook, watch registration/renewal,
consumer service or deployed source role. Later temporary paths must name an owner, removal
evidence and exact cleanup gate when introduced.

## 15. Deliberately excluded from initial Calendar certification

- creating, updating, moving, responding to or deleting events/calendars/ACLs;
- Tasks, Contacts/People and appointment-scheduling products;
- free/busy-only records as canonical event Evidence;
- unbounded expansion of recurring events;
- proof that a scheduled meeting happened or an invitee attended;
- Person identity inferred from calendar names or email addresses;
- fetching Calendar attachment URLs or conference links;
- indexing conference access codes, dial-in PINs or hidden/private details;
- working-location/birthday ingestion without explicit privacy/product approval;
- tenant-wide visibility inferred from an administrator or delegated acquisition credential;
- canonical collapse of copies across subjects or calendars; and
- automatic route or Think activation.

## 16. Current official references

- [Calendar API overview](https://developers.google.com/workspace/calendar/api/guides/overview)
- [Calendar concepts](https://developers.google.com/workspace/calendar/api/concepts/events-calendars)
- [Events resource](https://developers.google.com/workspace/calendar/api/v3/reference/events)
- [Events list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list)
- [Recurring events](https://developers.google.com/workspace/calendar/api/guides/recurringevents)
- [Event types](https://developers.google.com/workspace/calendar/api/guides/event-types)
- [Calendar status events](https://developers.google.com/workspace/calendar/api/guides/calendar-status)
- [CalendarList list](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list)
- [ACL resource](https://developers.google.com/workspace/calendar/api/v3/reference/acl)
- [ACL list](https://developers.google.com/workspace/calendar/api/v3/reference/acl/list)
- [Incremental synchronization](https://developers.google.com/workspace/calendar/api/guides/sync)
- [Push notifications](https://developers.google.com/workspace/calendar/api/guides/push)
- [OAuth scopes](https://developers.google.com/workspace/calendar/api/auth)
- [Error handling](https://developers.google.com/workspace/calendar/api/guides/errors)

These facts were checked on 2026-10-29. CAL-live must re-check current documentation and the exact
approved Workspace rather than treating this plan as permanent provider truth.
