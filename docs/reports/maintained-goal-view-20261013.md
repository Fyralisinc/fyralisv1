# Maintained Goal assessments and Next — 2026-10-13

## Delivered runtime behavior

The existing independent Goal worker now prepares Next from saved current assessments under
separate worker/Next authorizers. It uses the existing resolver, source admission, immutable frozen
requests and durable receipts. It also finds assessments published before a process stop; it does
not require another assessment just to prepare Next. Saved views remain principal/policy scoped.
Pending or interrupted successful answer publication recovers the original command. A completed
journal containing a terminal failure is not a successful answer and cannot enter that recovery
path. Failed or indeterminate provider work never gets a new automatic command or allowance.

The existing operator's `refresh-gaps --watch` maintains assessment and Next together. `learn` now
drains configured Goal work before independent research; research eligibility does not gate it and
a Next failure stops the poll before spending on research. Trusted `--goal-id` selection restricts
assessment bootstrap, pending execution and Next. It preserves the broad worker's existing cursor
and all owner permissions. Read access and a Goal selector confer no spending or intent authority.
Explicit source/Goal review retains its separate configured owner scope.

No background process starts from ingestion or browser reads. Ingestion, existing pauses and
default-denied library composition remain independent. The prepared view is supplied through the
existing product API; no frontend reconstruction, authored company prose or model-on-read fallback
is introduced.

## Failures found and repaired

1. Strict contracts need JSON decoding for stored JSONB lists/timestamps. The first new selector
   used Python-mode validation and failed before resolution. Use the existing JSON decoding pattern;
   preserve the first failed gate.
2. Delayed historical events invalidated an assessment that already included those producer
   transactions. Change delivery now checks the latest assessment's frozen transaction snapshot
   under the existing routing lock. It acknowledges covered events without invalidating; genuinely
   later or formerly uncommitted transactions still invalidate. Private visibility, rollback,
   bounded fanout and late lower-ID delivery remain tested. Event counts are not model-call counts.
3. A journal's `completed` status may contain a failed outcome. Next recovery now requires an
   `answered` disposition and an actual answer object. No failed recommendation is released.
4. Live host configuration exposed an existing production wiring error: Gap used the question
   protocol while Next and Outcome inherited the state-writing ingestion protocol. Native preflight
   correctly rejected Next with `inline_search_scope_mismatch` before transport. All three services
   now share the existing normalized question configuration, preserving explicit configured
   overrides and the ingestion profile itself. The state-only scope guard is preserved.
5. The first live harness compared complete product projections whose read snapshots can differ.
   Its assertion failed after saving the useful assessment and recording the preflight failure.
   Verify stable Goal/assessment/Next content and no-call reads instead. Preserve that harness,
   runtime, failure and closed two-call ledger.

One fixture initially lacked Goal graph read authority; only its fixture grant was corrected.
No production permission was loosened. The citation correction fixture permits exactly one
injected repair, without altering production repair budgets.

## Executed proof

The final affected selection passes **62 provider-free checks**, including actual PostgreSQL,
Goal review/source retrieval, canonical State connection/correction, native QA, worker → Next →
saved product read, HTTP/acceptance boundaries, publication interruption, exact replay, failures,
indeterminate results, principal/owner denial, selected pending-work isolation and operator order.
The live-profile repair adds a successful composed Gap → Next → explicit expectation acceptance →
Outcome evaluation → feedback → Next workflow under the actual inline-ingestion host profile,
using injected model responses and no model transport. This is an additional distinct provider-free
check; the repeated baseline worker check is not counted again.

Scoped typing passes five affected runtime files, including the final configuration normalization.
Owned Ruff checks pass. No frontend/public shape or
schema changed, so no new TypeScript, build or broad Vitest claim is made. Tests use the same
previously checksum-verified frozen migration bundle because no migration changed. Preserve failed
core gates alongside [final native checks](artifacts/maintained-goal-view-20261013/final-native-checks.xml).

## Bounded live run

The user explicitly authorizes at most **six fresh physical calls**, only for the audit Goal in
the existing preview database (OID 517453042). The original Alpen database and paused checkpoint
remain untouched. Current affected source is frozen and verified before dispatch; both complete
original audit passages reach the first native/rendered model request before inference.

The first two calls publish a current v9 assessment with a complete 331-character position:

> As of the September 15 report, human-audit publication remained in progress: the August 31
> engineering update said findings were ticketed and most high tickets addressed, while Robin was
> requesting fixes. Completion of remaining fixes, auditor reviews, risk dispositions and publication
> is not established by the retrieved reports.

Six assessed conditions retain satisfied ticketing and uncertainty about complete remediation,
lower-severity triage, accepted-risk disposition, auditor review and publication. The sources are
historical and the bounded search is truncated; this is not present-day or comprehensive company
knowledge. The Goal's intent and State histories have exact unchanged digests.

Next then fails host-profile preflight with zero further transport. The first ledger closes **2/6**.
The explicit host correction reuses that assessment and stages a new immutable pending Next for
the real worker. A child ledger permits only the remaining **four** calls and deducts the parent's
bytes/tokens; it records and rechecks the closed parent ledger hash. No old frozen request or ledger
is edited. Its result and total usage are recorded in the final handoff below.

### Final live handoff

The corrected child completes Next in **two calls**, without regenerating the saved assessment.
Total usage is **four of the six authorized physical calls**; both ledgers are closed and the
parent ledger's hash remains unchanged. Combined reported usage is 313,103 input tokens and
8,423 output tokens. Two unused calls are not an open continuation allowance.

The saved, source-cited recommendation is:

> Reconcile the existing human-audit report epics with linked fixes, accepted-risk statements,
> auditor reviews and publication status.

It proposes checking existing report epics and their DRIs to establish a dated disposition and
remaining step. It preserves critical/high priority and distinguishes ticket closure from auditor
acceptance/publication. It does not itself complete fixes, reviews or publication, or adopt a
canonical existing task: the existing-work field is null. The Next result is `completed`/`ready`,
with no acceptance or execution.

The actual worker records assessment processed=0, Next processed=1, failures=0. A following poll
records zero assessment/Next processing and zero additional inference. Repeated saved product reads
also add zero calls. Goal and State history digests remain identical before and after both runs.
The initial two preserved failed Next attempts remain evidence; successful correction uses its own
immutable request. [Aggregate proof](artifacts/maintained-goal-view-20261013/proof.json) records the
63 distinct provider-free checks, scoped typing/Ruff, ledger accounting and integrity boundaries.

The actual read-only browser displays the new title and complete position, six conditions, and the
ready saved Next. Preserve [visible text](artifacts/maintained-goal-view-20261013/native-browser.txt),
[assessment screenshot](artifacts/maintained-goal-view-20261013/native-browser.png) and
[Next screenshot](artifacts/maintained-goal-view-20261013/native-browser-next.png). Its adapter raises
on inference. Catalog loading and the expanded read remain noticeably slow; this run establishes
saved-result delivery, not acceptable preview loading performance. During the pending read the
existing UI also shows “Not assessed yet”; that loading presentation is not corrected by this
backend maintenance change.

## Operating handoff

Use the existing operator against an identified, migration-compatible working company database,
with explicit principal, owner, Goal scope and a fresh authorized allowance. For a focused run:

```sh
PYTHONPATH=src:. python scripts/run_current.py refresh-gaps \
  --tenant "$FYRALIS_TENANT" --principal "$FYRALIS_PRINCIPAL" \
  --gap-owner-object-id "$FYRALIS_GOAL_OWNER" \
  --next-owner-object-id "$FYRALIS_GOAL_OWNER" \
  --goal-id "$FYRALIS_GOAL_ID" --max-gap-refreshes 1 \
  --authorize-live --max-calls "$FYRALIS_AUTHORIZED_CALLS" \
  --receipts "$FYRALIS_NEW_RECEIPT_DIRECTORY" --watch
```

The existing `FYRALIS_DATABASE_URL` selects that database. The watch shares one ledger, stops on
failure, and does not reset allowances. Automatic execution/acceptance is not enabled. Do not point
this handoff at original cont241 without separately resolving its missing reconciliation migration,
authorized owner/Goal selection, working runtime and spending/activation boundary. This request's
live authority covers only the identified preview copy and audit Goal.

## Requirement → paths → proof → gaps and lifecycle

- Requirement: source-backed company understanding supplies an already prepared founder view.
- Affected paths: Gap change delivery/storage/worker; Next selector/resolver/journal recovery;
  shared Goal question configuration including Outcome; operator loops; existing product reads.
- Proof: native source → State → connection → assessment → Next → saved read, explicit correction,
  publication recovery, no-call idle/read, actual host-profile interaction and bounded live results.
- Remaining: all-company prepared coverage, unattended operation and broad live Next usefulness are
  not established by a single Goal. Preview read latency and its pending-read presentation remain
  unresolved. Original cont241 is not activated or migrated. Stored progress
  and one successful recommendation do not establish goal achievement or action execution.

Added: bounded Next maintenance, trusted Goal selection, native/operator/profile gates, scoped
qualification harness and versioned proof artifacts. Modified: existing Gap storage/delivery/worker,
Next recovery, runtime composition and operator wiring. Superseded: explicit-request-only Next
preparation in configured maintenance scopes and status-only recovery. Preserved: explicit refresh,
all original sources/State/Goals, historical schema/contracts, frozen failures, prior ledgers,
authority, admission, budgets, human pauses, separate ingestion and explicit action acceptance.
No new schema/migration, daemon, scheduler, frontend API, library dependency, compatibility flag or
parallel writer is added. No historical evidence is retired/deleted. The same owned preview copy
remains governed by its existing archive/identity/no-client cleanup gate.

Current/journey/decisions/learnings are updated from these outcomes. No new explicit postponement
agreement occurred, so the cleanup TODO and other deferrals remain as recorded.
