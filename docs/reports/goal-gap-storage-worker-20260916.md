# Goal gap storage and worker verification

The isolated Goal gap candidate adds scoped released-assessment storage and an
independent bounded refresh worker. No existing company database was migrated and
no provider call was made by this workstream. The parent Goal gap report owns the
semantic, integrated-model and final whole-candidate qualification.

## Implementation and preservation

`answering/goal_gap_types.py` and `answering/goal_gap_store.py` hold deterministic
GoalVersion roots, principal/policy-scoped views, durable coalesced command receipts,
immutable released assessments and reverse dependency watches. The application
must reauthorize the full released QA receipt before exposing cached prose or
history. Storage getters are internal receipts, not a public authorization boundary.

Exact command retry preserves its original GoalVersion and frozen question. Aliased
commands share one execution. A short database-time lease fences each execution;
expired owners cannot publish. Publication and pointer/watch changes commit together
only for the current active Goal head and captured view predecessor/generation.
Obsolete successful work stays in history without clearing newer pending work.
Failed refreshes require explicit recovery; indeterminate execution is not repeated
automatically. Semantic equality is not inferred in SQL: unchanged segment text can
reuse a text revision while recording a new assessment and provenance.

`app/goal_gap_worker.py` supplies default-denied automatic execution, indexed change
dispatch, authorized delivery, bounded current-head bootstrap and due-time scheduling.
Per-Goal refresh authorization remains separate and mandatory. A durable enumeration
cursor advances past denied Goals so an inaccessible prefix cannot starve later
permitted work. Timer and source changes use the same generation/refresh path.
Ordinary reads and source ingestion do not invoke the worker's model calls.

Migrations added by this workstream are `semantic_runs/046_goal_gap_assessments.sql`,
`semantic_runs/047_goal_gap_change_delivery.sql`,
`workflow_assimilation/006_gap_processing_changes.sql` and
`workflow_reconciliation/003_gap_processing_changes.sql`. Parent-owned migration 048
adds inquiry admission receipts. The complete candidate bundle has 90 migrations;
the populated 85-migration Goal baseline upgrades without changing its Goal record.
All earlier migration bytes and historical receipts remain preserved.

## Change coverage

The queue is a consumer projection of canonical mutations, not a new fact authority.
Earlier Python components do not import Goal gap policy. Transactional SQL triggers
record exact pending changes; routing never acknowledges the existing Evidence or
Object outbox on behalf of its owning consumer.

| Producer | Relevant mutation and visibility |
| --- | --- |
| Evidence items | Original append, source lineage watch, original Evidence access |
| Evidence/document route outboxes | Route publication; distinct from semantic completion |
| Document head/entitlement transitions | Revision and access change, original section access |
| Object outbox/binding decisions | New/corrected bindings, original and contextual binding support |
| Object aliases/source references | Exact alias/reference support; unrelated private aliases do not suppress public changes |
| Object merges/identity invalidations | Canonical identity change and current correction support |
| State effects/entry versions | Observed or synthesized State publication, complete support and exact State access scope |
| State support edges | Corroboration without a new State version |
| Goal versions/dispositions | Desired-target lifecycle and authorized rejected processing |
| Investigations/seed support | Progress/lifecycle/support; an inquiry created by the current assessment does not dirty itself |
| Assimilation jobs/batches/members | Actual processing coverage transitions, including completion with no State change; per-Evidence batch visibility |
| Reconciliation scopes/targets/admissions | Actual coverage and settlement transitions |

Reverse watches begin with Goal owner/grounded Objects and original Goal support,
before the first assessment. Successful publication additionally watches the complete
consulted input closure and source/document lineage. Dispatch finds candidate views
through exact watch keys, pages high fan-out, and persists independent per-view
deliveries. Delivery checks current source, identity and scope access before marking
stale. Hidden changes are acknowledged internally without changing public freshness.

## Verification

The final focused command passed 35 tests:

```text
PYTHONPATH=src:. /Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/.venv/bin/pytest \
  tests/goals/test_goal_gap_store.py tests/goals/test_goal_gap_worker.py \
  tests/db/test_migrations.py tests/workflows/test_workflow_coverage.py \
  -q --disable-warnings --maxfail=1
```

Coverage includes command/authorization isolation; concurrent coalescing; publication
replay; frozen-request conflicts; lease expiry and exact recovery; Goal revision/close
during synthesis; newer dirty generations; outer transaction rollback; unchanged text
with fresh provenance; scoped history; populated baseline upgrade; private source and
private alias noninterference; late lower-allocated change commits; atomic delivery
acknowledgment/invalidation; bounded fan-out; timer/idle call behavior; bootstrap
fairness; support-only State changes; processing completion without State writes;
already-dispatched newly discovered dependencies; transactions still active at the
assessment snapshot; and a newly granted document routing through its bound Object.
Ruff passed for owned source/tests. Mypy passed for the three new source modules.

The rejected polling design and chosen pending queue have actual PostgreSQL plans in
`artifacts/goal-gap-storage-20260916-01/`:

- `ack-antijoin-plan.json`: on 1,024 already acknowledged immutable IDs, an empty
  limited poll still scanned all 1,024 receipt and 1,024 acknowledgment rows.
- `pending-queue-plan.json`: with 1,024 dispatched historical changes and one pending
  change, discovery used `goal_gap_changes_pending_idx` and returned one pending row.

- `watch-catchup-plan.json`: with 16,384 retained old matching changes and 1,027
  recent changes, PostgreSQL chose `goal_gap_changes_since_idx`, skipped old history,
  examined 1,027 recent rows, filtered 1,024 unrelated rows and returned three matches.

These demonstrate pending lookup and retained-history pruning at the measured fixture
sizes, without forcing planner settings. A smaller mixed 2,051-row fixture chose a
sequential scan. Catch-up cost can depend on recent unrelated change volume and long
active transactions; the result budget does not bound every scanned row. These checks
do not establish production latency, total ingestion write cost or large-company scale.

Two initial implementation faults were caught and corrected before final verification:
concurrent view insertion could conflict on its secondary unique key, and generic
workflow trigger access to `OLD.status` failed for batch-member rows without that
column. The fixes preserve one scoped view and use JSON field extraction across the
explicitly enumerated producer shapes. A document-head field-name mistake was also
caught by parallel document-boundary tests and corrected to `current_revision_key`.

## Operational limits and review follow-up

The queue currently records canonical mutations even for tenants without active gap
views. A naive no-Goal/no-view guard can lose a producer that commits after the first
assessment snapshot; no unproved activation optimization was introduced. This adds
unmeasured write and storage overhead to covered producers. Operators must periodically
dispatch unmatched changes for housekeeping even when no assessment is requested.
Acknowledged change/delivery records currently remain retained; no automatic retention
or deletion policy is claimed. Nothing was deployed or automatically scheduled here.

Dynamic dependency registration now saves PostgreSQL's transaction visibility snapshot
before QA bootstrap. New watch keys catch up exact retained changes whose producing
transaction was not visible in that snapshot, including transactions active at freeze.
This is a visibility set, not a maximum allocated sequence. Registration and dispatch
share a short tenant routing lock; publication takes the existing Goal publication
lock first. Producers that are still uncommitted are delivered normally after their
commit; previously dispatched matching changes receive new exact per-view deliveries.

The application registers newly learned watches, drains authorized deliveries for the
selected view, and publishes in one transaction. A changed generation makes that answer
obsolete. Registration requires read-committed isolation, limits matching catch-up to
1,024 changes, and fails closed with a fresh-command requirement on overflow. The final
published inquiry links receive the same catch-up check. Retained change records are
therefore required until a governed retention policy can preserve frozen requests.

### Final02 parallel query-plan fixture repair

The parallel final02 shard exposed a nondeterministic physical-plan test assumption:
cluster-wide active transactions could leave newly inserted fixture history above the
captured xmin. The exact test passed alone. The fixture now explicitly models settled
historical projections below captured xmin; production SQL and real MVCC tests are
unchanged. The controlled EXPLAIN and both real catch-up cases passed (three focused
tests). Fresh evidence is under `artifacts/goal-gap-storage-20260916-02`; the final02
original failure and focused repair log remain separate receipts. This does not expand
the earlier cost claim to workloads with arbitrarily long active transactions.
