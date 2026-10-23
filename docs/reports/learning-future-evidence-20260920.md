# Learning can retain questions for future evidence — 2026-09-20

Implemented `scientific-learning-v25` / `scientific-learning-prompt-v33` using the existing
Investigation lifecycle. A consequential question may now be selected even when its decisive
observations have not happened. Its question identity persists while working understanding and
next evidence needs develop. Evidence-grounded State remains authoritative.

## Changes and reasons

- Removed the discovery preference for questions answerable from existing history and the
  hypothesis instruction to consider a narrower answer first. Present answerability now guides
  the next evidence step. It does not establish the question's importance.
- Discovery considers the original inquiry, current working state and latest next-needed. Relevant
  partial or unexpected evidence can warrant resumption even when it does not supply the initial
  resolution signal. Mere topic overlap does not warrant another attempt.
- Investigation output retains observed partial understanding, alternatives and uncertainty in its
  existing reason, and the next discriminating evidence in its existing resolution test. Initial
  discovery context now includes the opening's saved materiality/reason until later working state
  exists. These are orientation, not proof or new observed State.
- Learning-created inquiries are exempt from the shared evidence-count inactivity expiry. The old
  behavior could expire a question after unrelated intake while it awaited future events. Origin
  is determined by the existing durable Learning seed; no new flag or schema is needed. Ordinary
  non-Learning inquiry expiry is unchanged. Previously expired rows are not reopened.
- Explicit settlement/rejection, authority checks, deduplication, capacity and progress safeguards
  remain. No unchanged-State polling loop was added. Search is for recoverable history and should
  not repeatedly request a future event known not to have occurred.

## Provider-free verification

142 focused tests passed: 41 lifecycle/inquiry/history tests and 101 shared Learning/provider/worker
checks. The extended lifecycle regression opens an inquiry, records a partial later outcome on the
same inquiry, updates working state and the next evidence need, then resolves after later outcomes.
It also checks replay and the old-snapshot boundary. Existing variants cover hidden inquiries,
local prior resolution and interruptions around settlement.

A new regression crosses the former expiry sequence boundary with unrelated Evidence and confirms
that the Learning inquiry stays open, does not activate on unrelated content, and creates no model
call when observed State is unchanged. Ordinary expiry tests continue to pass. Historical v24
accounting joins v22/v23 coverage; old unfinished contracts still reject execution under new prompts.

Ruff, formatting, architecture, public contracts, mypy (229 source files) and installed-package
validation passed. No public snapshot regeneration was necessary. These checks use deterministic
models and qualify mechanics; live semantic results are recorded separately below.

## Live semantic canary

A frozen v25 / prompt v33 runtime ran `gpt-5.6-sol`, medium, on a new isolated Meridian Cloud
fixture: 15 observed State versions arriving in three dated waves. Only a broad retention/staffing
Goal was supplied; no target question or answering stage. This was a targeted synthetic development
canary, not independent founder-value qualification. Database `fyralis_future_2fa3e7341c91` and all
requests/responses are preserved.

| Stage | Actual autonomous behavior |
| --- | --- |
| May: first-output timing improved; later use and renewal absent | Opened an inquiry asking whether faster initial output explains durable customer value. Preserved the missing future outcomes without spending Search calls on them. |
| Mid-June: interviews identify workflow and budget-owner obstacles, renewal still undecided | Resumed the same inquiry, recorded partial explanatory progress and refined the evidence needed next. Did not wait for the originally anticipated final outcome before learning from interviews. |
| End-June: renewal counts and departing-account reasons arrive | Resumed the same inquiry again; connected outcomes to workflow/sponsorship conditions and retained unresolved prior-loss and causal questions. Did not manufacture a causal effect from nonrandom cohorts. |

The principal inquiry is `inv_5195660e8d0bcf59ca9809e4512c3c23`: the stored original question identity
was unchanged and `progress_count` reached 2. Its original wording includes the then-current absence
of outcomes; later working state explicitly records the new outcomes. The current working state and
next-needed carry the updated understanding rather than treating that historical premise as current
observed truth.

A separate staffing-capacity question opened after three Searches for potentially existing operational
records. It stayed open and was not re-investigated during later waves that added no capacity evidence.
Thus the run produced two durable inquiries, two resumptions, and zero synthesized State findings.
The new partial understanding is stored as Investigation working state with assessed source basis;
it has not been published as an established learned State belief. Full inquiry settlement is covered
by the provider-free lifecycle test, not this live fixture.

All three passes completed with zero pending work rows, while both genuinely unresolved inquiries
remain open. Original observed State stayed unchanged and exact replays added zero model calls.
Checked fixture/runtime/result hashes, absence of evaluator sentinel in candidate prompts, and
absence of future-wave observations in discovery frontiers or assessed cases. No admission or provider
failure occurred. Ten provider calls, 165,722 input tokens, 14,514 output tokens; elapsed 339.5 seconds.
The prompts and fixture were not tuned or rerun after observing these outputs.

This proves the new behavior on one synthetic sequence. It does not establish population-level
question-selection quality, real-company founder surprise, source-to-State assimilation, production
operation, or universal detection of relevant evidence across unlinked Objects. Existing scoped
resumption routing, fair scheduling and context bounds remain.

## Lifecycle and cleanup

Added migration `063_learning_future_evidence.sql`, the expiry regression, plan and qualification
artifacts. Modified shared discovery/hypothesis prompts, initial inquiry orientation, existing
Investigation expiry, migration manifest, historical accounting and lifecycle tests. The standard
and native/batch provider paths consume the shared instructions; no parallel prompt path was added.

Removed now: the two present-answerability/narrower-answer-first preferences, decisive-signal-only
resumption wording, and evidence-count auto-expiry for Learning-created open inquiries.

Preserved deliberately: historical migrations and immutable success/failure receipts, expired rows,
v22/v23/v24 Search/retry interpretation, ordinary-inquiry expiry, existing fair scheduling and bounded
capacity, principal/Evidence authority, independent Learning cadence, advisory Goals and concurrent
Goal/UI changes. Remaining historical contract paths interpret evidence and reject incompatible work;
they are not a temporary dual runtime. No new schema shape, worker, ranker, feature flag, dependency,
configuration or product UI. No production database was migrated or deployment performed.

Current context, journey, decisions and reusable learnings are updated at closeout. TODO changes are
not required: there is no newly agreed deferral. This slice does not fix the separate stale-metric
qualification discovered in the previous unseen-company run.

## Artifacts

[Artifacts](../../artifacts/learning-future-evidence-20260920/) preserve pre-edit copies, a task-scoped
diff, test logs, verification metadata and the live run's isolated fixture/runtime/requests/responses.
The historical source database and earlier experiments were not modified.
