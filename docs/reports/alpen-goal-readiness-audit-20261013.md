# Alpen goal readiness audit — 2026-10-13

**The company knowledge exists, but the original Alpen database has no prepared Goal assessments
or Next recommendations.** The recent preview contains only the explicit qualification results.
This audit uses PostgreSQL read-only transactions and code inspection, with zero model calls,
company writes, migrations, worker activation or paused-run resumption.

## What is already present

The original database `fyralis_alpen_20261001_cont241` (OID 504007530) contains 1,529 Goal heads
and 7,922 State versions. Its current active Goals comprise 154 declared and 1,351 inferred
pursuits; inferred pursuits do not automatically grant intent or Next authority.

The audit example is already understood in saved State. Entry
`olstev_b9a9f62d4aeb98c5ed7b64c9a6fa1b2d` preserves August ticketing, most high findings addressed,
remaining severity priorities, duplicate Jira epics and unresolved complete remediation. Entry
`olstev_4acb2c43e5b8ee7c3826afe33b235ab9` preserves September 15 Jira/risk tracking and the
fixes → auditor review → publication sequence, explicitly without establishing completion.
Both retain their original Evidence references. The audit Goal's desired outcome also contains
dated progress observations. These records are not an authoritative completed-condition assessment
or an adopted action. They demonstrate that the earlier company processing had already extracted
useful information; the frontend is missing its maintained Goal-level delivery.

## Actual coverage

| Persisted component | Original Alpen | Current preview copy |
| --- | ---: | ---: |
| Goal heads | 1,529 | 1,529 |
| State versions | 7,922 | 7,922 |
| Goal assessment views | 0 | 1 |
| Saved Goal assessments | 0 | 2 |
| Assessment worker scopes | 0 | 0 |
| Next results | 0 | 1 failed; none released |
| Learning jobs / passes | 0 / 0 | 0 / 0 |
| New Goal review/connection tables | absent | present, with zero reviews/connections |

All 165,513 recorded Goal change events remain undispatched in both databases; no deliveries exist.
These are accumulated change events, not 165,513 required model calls. Without established views and
watches, an event is not a pending assessment for every Goal. Zero assessment views, refreshes and
worker scopes in the original database establish no durable assessment-worker progress there;
they do not prove no worker ever failed before producing a receipt.

The original has 1,007 completed Assimilation batches and one stored `running` checkpoint. At the
connection check, only this audit's connection was attached to it. A persisted `running` status is
not proof of an active process and is not authorization to resume it. The preview deliberately
inherits that historical checkpoint and does not continue it.

See exact [original receipt](artifacts/alpen-goal-readiness-audit-20261013/original.json),
[preview receipt](artifacts/alpen-goal-readiness-audit-20261013/preview.json), and
[read-only SQL](artifacts/alpen-goal-readiness-audit-20261013/readiness.sql).

## Where the handoff stops

1. **Assimilation and Goal assessment are separate consumers.** The company trial controller
   (`src/fyralis/app/source_trial.py`, live composition around line 2128) configures identity and
   Search/State/Goal publication, then drains its selected Assimilation batches. It supplies no
   Goal assessment/worker authorization, Scientific Learning model or Goal reviewer, and never
   invokes their workers. `compose_runtime` constructs optional services but starts no daemon.
   Its assessment/worker authorizers default to `None`.

2. **The assessment worker exists but needs explicit operational wiring.**
   `GoalGapWorker.run_once` routes changes, bootstraps unassessed authorized Goal versions and
   invokes the durable assessment service. `scripts/run_current.py refresh-gaps --watch` supplies
   an independent polling path. Its `learn` path drains assessments only when Goal review is
   explicitly configured. The database receipts show that none of this has populated the original
   company's Goal views. The browser host is deliberately read-only with a `NoModel` adapter;
   it cannot perform this maintenance.

3. **Next is not maintained by the assessment worker.** That worker calls `run_refresh` and
   stops after assessment publication. `GoalNextService.resolve` separately freezes the exact
   current Goal/assessment, computes and stores a recommendation. The explicit
   `refresh_goal_brief` command sequences assessment then Next. The HTTP and Ask paths require an
   explicit command; they are not an autonomous background Next maintenance path. Automatic Next
   scheduling was explicitly outside the original Next delivery plan.

4. **The original database is also behind the new connection capability.** It lacks
   `semantic_runs/089_goal_reconciliation.sql` and its Goal review/connection tables. The preview
   has that migration, but its tables are empty. Source-backed discovery of previously unlinked
   developments has therefore not been activated on these company copies. Existing assessment
   storage predates this migration; its absence does not explain away the older assessment
   worker's zero progress.

5. **Reads use saved results correctly.** `ProductGoalService.focus` reads the scoped saved Gap,
   latest pinned Next and State trajectory. `GoalGapService.get` exposes unassessed when no released
   assessment exists. Neither starts inference. Views are principal/policy scoped, so another
   reader's prepared paragraph cannot be reused by bypassing access checks.

## What the product needs next

Reuse the existing understanding and its original support. Establish an authorized, independently
running assessment consumer for the founder's actual Goals, then maintain a version-pinned Next
after relevant successful assessments. Reads should deliver the latest saved view with clear
freshness and failure states. New information should trigger bounded backend maintenance. The
existing Next resolver, admission, durable receipts and explicit action acceptance remain the
core; a background invocation must not execute its recommendation or adopt an inferred Goal.

That requires operational activation of existing assessment machinery plus missing automatic Next
wiring. It is not achieved by enabling a model in the browser host or rerunning ingestion.
Activation/spending and any original database migration remain outside this read-only audit.
Before a future change, account for an authorized principal/owner scope, current migration/runtime
provenance, independent budget, recovery and maintenance receipts. Prove actual saved reads after
source changes; existing isolated tests alone do not establish company operation.

## Requirement → affected paths → executed proof → remaining gap

- Requirement: a founder arrives to a prepared and maintained Goal view.
- Paths: company trial composition/publication; change routing; Goal review; assessment worker and
  CLI; Gap/Next storage and native resolvers; explicit brief refresh; authorized product reads.
- Proof executed: exact read-only counts on both identified databases; original State/Evidence
  reference review; migration-presence checks; composition, worker, CLI and read-path inspection.
- Remaining: operational maintenance is absent on the audited original; automatic Next invocation
  is not implemented in the inspected worker; final live Next quality remains unqualified.
  No new successful execution, semantic completeness or production reliability is claimed.

Lifecycle: add only this report, reproducible SQL and two read-only receipts; update current/journey
and the reusable lesson. No runtime, frontend, contract, schema, migration, configuration, test or
historical artifact is modified or retired. No new architectural decision or explicit postponement
agreement occurred, so decisions/TODO need no new entry. Existing data, receipts, allowances and
human pauses are preserved.
