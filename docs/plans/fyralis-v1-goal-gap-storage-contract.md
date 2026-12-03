# Goal gap storage contract

Design frozen for the approved Goal gap plan, 2026-09-16. This document does not
authorize schemas or runtime changes before the parent plan's semantic gate G1.

## Placement and identity

`answering/goal_gap_types.py` owns storage contracts;
`answering/goal_gap_store.py` owns `PostgresGoalGapStore`. This follows the existing
dependency order and permits importing the released QA types without introducing
a `semantic_loop -> answering` dependency. The application owns refresh policy,
provider execution, release authorization and public views.

The root ID is a deterministic hash of tenant, exact Goal version ID and role
`goal_gap`. The view ID additionally includes the authenticated principal ID and
the digest of its complete canonical PrincipalContext (including policy version).
A root has no separate table. A new Goal version has a new root. Historical
versions whose old record says active are not current roots.

## Types and interface

All persistent contracts use the existing immutable `Contract` and canonical JSON
serialization. Public exceptions are `GoalGapConflict` and `GoalGapLeaseLost`.

- `GapView`: tenant ID, view ID, root ID, Goal ID/version ID, principal ID, principal
  digest, latest assessment ID, requested/completed generation, next due time,
  creation/update times. Worker lease fields are internal, not public freshness.
- `GapRefresh`: tenant ID, refresh ID, canonical refresh ID, command ID, view/root
  IDs, Goal ID/version ID, status, optional frozen request, optional assessment ID,
  safe failure code, creation/update times. Status is pending, running, completed,
  obsolete, failed or indeterminate. Alias rows resolve execution fields through
  their canonical row.
- `GapLease`: view ID, canonical refresh ID, owner token, lease generation,
  captured requested generation, prior assessment ID, lease expiry.
- `GapFrozenRequest`: typed `QuestionRequest`, expected Goal version ID,
  assessment time, prior assessment ID, captured generation, exact prompt/schema/
  runtime version map. Its canonical digest is saved with the payload.
- `GapAssessment`: tenant ID, assessment ID, view/root IDs, Goal ID/version ID,
  canonical refresh ID, question run ID, captured generation, prior assessment ID,
  assessment time, typed `ReleasedQuestionAnswer`, text revision ID, outcome
  (published or obsolete), next due time, creation time.
- `GapWatch`: kind and canonical key; kinds cover Goal, Object, Evidence, source,
  State entry and Investigation. Watches are refresh dependencies, never Evidence.
- `GapHistoryPage`: assessments and optional opaque/internal continuation key.

The store constructor is `PostgresGoalGapStore(connect, *, clock=None,
lease_duration=timedelta(minutes=15))`. Connection borrowing follows the existing
Object/declaration pattern so a router can share its transaction with the store.

```python
ensure_view(principal, goal: GoalVersion) -> GapView
enqueue(principal, goal: GoalVersion, command_id: str) -> GapRefresh
get_by_command(principal, command_id: str) -> GapRefresh | None
get_view(principal, goal_version_id: str) -> GapView | None
get_refresh(principal, refresh_id: str) -> GapRefresh | None
get_assessment(principal, assessment_id: str) -> GapAssessment | None
pending(principal, limit: int = 16) -> tuple[GapRefresh, ...]
claim(principal, refresh_id: str) -> GapLease | None
renew(principal, lease: GapLease) -> GapLease
freeze(principal, lease: GapLease, request: GapFrozenRequest) -> GapRefresh
publish(principal, lease: GapLease, released: ReleasedQuestionAnswer,
        *, watches: tuple[GapWatch, ...], text_revision_id: str | None = None,
        next_due_at: datetime | None = None) -> GapAssessment
fail(principal, lease: GapLease, *, code: str,
     indeterminate: bool = False) -> GapRefresh
history(principal, goal_id: str, *, before_assessment_id: str | None = None,
        limit: int = 32) -> GapHistoryPage
invalidate(principal, *, view_ids: tuple[str, ...]) -> int
```

Storage reads are trusted internal reads scoped to the exact principal identity;
they are not a successful public release. The application calls QA's
`reauthorize(principal, receipt)` before returning any cached answer or historical
payload. The application also checks current Goal access. A policy change does
not silently reuse a view under its previous authorization fingerprint.

## Migration 046: four records

1. `goal_gap_views`: primary key tenant/view ID; unique tenant/root/principal
   digest; foreign key to exact Goal version; current assessment pointer;
   generation counters; due time; lease owner/generation/expiry; active refresh
   ID. Index principal/due work and Goal version. Counter constraints require
   nonnegative completed <= requested.
2. `goal_gap_refreshes`: primary key tenant/refresh ID; unique tenant/principal ID/
   command ID; foreign keys to view and canonical refresh; saved request/digest,
   status, assessment pointer, failure code and timestamps. A partial pending index
   includes only canonical execution rows. Alias rows are durable command receipts.
3. `goal_gap_assessments`: primary key tenant/assessment ID; unique tenant/
   canonical refresh ID; foreign keys to view, canonical refresh and existing QA
   semantic run; released payload, frozen request digest, provenance, text revision
   reference, generation and outcome. History index uses tenant/view/time/ID.
   No separate text table: unchanged text may reference a prior assessment while
   retaining newly released provenance in the new assessment.
4. `goal_gap_watches`: primary key tenant/view/kind/key; reverse index tenant/kind/
   key/view. Successful current publication replaces watches atomically; owner and
   grounded Object watches are always retained for unforeseen relevant Evidence.

Current-pointer foreign keys may be deferred to permit atomic inserts. Every FK
includes tenant identity. No update path changes an assessment payload. Later
domain change receipts and independent delivery acknowledgment belong to the
targeted automatic-refresh gate, not this initial migration.

## Idempotency, coalescing and recovery

**2026-11-19 pursuit ownership.** The coalescing rule below applies to advisory
refreshes. A pursuit assessment command owns an independent execution, keyed by
its admission and exact phase command in the existing command namespace. The
view retains one publication lease. A live lease delays the fresh command, and
a later worker poll can claim it under its existing allowance. Replay from a
legacy command requires matching frozen pursuit ownership and either the exact
canonical command or an already completed release. See the
[current decision](../learnings/decisions.md#2026-11-19--give-each-pursuit-assessment-exact-execution-ownership).

The application looks up a command before freezing a fresh current Goal. The same
tenant/principal/command targeting the same Goal returns the original frozen
GoalVersion/request, including after the live head changes. Changing the Goal ID
under that key conflicts. Changed authorization scope fails closed.

Each caller command retains an inspectable refresh row. It aliases an existing
pending execution for the same view, or a running execution only if its captured
generation is still the requested generation. Aliases do not increment the
generation or cause another model call. A new canonical execution makes a clean
view dirty once; existing dirty work is reused. A change during synthesis remains
pending and cannot be absorbed into the older running request.

Claim uses database time, a random owner and a monotonically increasing lease
fence in one short transaction. Recovery preserves the once-frozen request and
ordinary QA run identity. Model calls run without SQL locks. Expired owners cannot
freeze, publish, fail or clear a replacement owner's lease. Renewal changes only
expiry, never request identity or captured generation.

Publication validates the released payload against its frozen QA request and exact
GoalVersion, then fences the live Goal head/status and view. Lock ordering must
match Goal publication before locking the view to avoid cross-writer deadlocks.
The immutable assessment and pointer/generation/watch update are one transaction.
If the Goal changed, the predecessor moved or a newer generation exists, the
released assessment can enter history as obsolete; it cannot become current or
clear newer work. Access-invalid output is never an assessment eligible for
release. Exact completed retry returns its assessment without QA execution.

Failure is a refresh receipt, not a released assessment. It keeps a previous
authorized answer only as stale history. Indeterminate provider execution stays
explicit and is not blindly resubmitted. Store code cannot infer semantic text
equality; the application supplies an authorized previous text revision only after
materiality admission, and the store verifies that reference belongs to this view.

The later router selects exact durable domain event IDs, finds candidate views
through the reverse index, filters authorized relevance, and increments view
generations and acknowledges its own delivery in the same transaction. No global
MAX(sequence) cursor and no event-by-every-Goal scans. `invalidate` is a trusted
post-authorization mutation, not an event visibility classifier.

## Focused PostgreSQL gate

Reuse the existing disposable database fixture and Goal store scenario. Tests cover:

1. Deterministic root/view identity, two principals, policy/compartment changes,
   cross-tenant reads, and one view per exact scope.
2. Command replay, changed Goal ID conflict, original request after Goal revision,
   two commands coalescing into one execution, and new dirty work during execution.
3. Exclusive claim, database-time lease expiry, stale owner rejection, renewal and
   recovery of the identical frozen request and QA run.
4. Atomic assessment/pointer/watches, fault before/after each write, same completed
   publication replay, and forbidden changed released payload under one refresh.
5. Goal revision, close and reopen racing publication; predecessor and generation
   drift; obsolete receipt preserved without changing the current pointer.
6. New assessment with unchanged text, provenance replacement, inaccessible
   uncited support at service release, and bounded scoped history pagination.
7. Immutable failure/indeterminate semantics, pending work preservation, exact
   event delivery retry with borrowed transaction rollback, and due work selection.
8. Migration from empty and the preserved Goal baseline. Structural EXPLAIN checks
   for indexed scope/history/watch lookup; no latency or production-scale claim.

Provider-free storage tests do not establish semantic quality. Existing migrations,
Goal/State APIs, ordinary QA behavior and previous proof receipts remain preserved.


## Implemented dynamic-watch refinement, 2026-09-16

`capture_change_snapshot() -> str` captures PostgreSQL transaction visibility before
Retrieval bootstrap; `GapFrozenRequest.change_snapshot` persists it. The application
passes it to `add_watches(principal, view_id, watches, *, change_snapshot=...)` before
publication. Newly inserted keys catch up retained changes invisible to the frozen
snapshot, with a 1,024 matching-change budget and a fail-closed overflow.

Registration/publication acquires Goal-publication then routing then view locks.
Dispatch and authorized delivery acquire routing before delivery/view rows. The
application drains only its selected view using `deliver(principal, limit=1024,
view_id=...)` and checks `has_pending_deliveries(principal, view_id)` before pointer
publication in the same transaction. This closes both late commit and already-dispatched
new dependency races without using an allocation watermark. No provider runs while
these locks are held. Catch-up uses read-committed isolation and retains source change
rows; deletion requires a later explicit retention design.
