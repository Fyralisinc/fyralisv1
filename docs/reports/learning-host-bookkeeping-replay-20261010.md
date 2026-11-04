# Learning delivery bookkeeping and historical replay — 2026-10-10

Implemented the two authorized mechanical changes. The actual saved Alpen failure now replays
under current code in both isolated comparison targets: earlier and later Learning results
complete with zero attempted provider calls and exact preservation of all118 table roots per
target. This repairs historical retrieval; it does not establish better question selection,
fewer live reference mistakes or qualification of the entire335-batch/100-open checkpoint.

## Requirement and affected paths

Learning should not require the model to copy candidate IDs the host has already delivered.
Delivery bookkeeping must never establish semantic review, equivalence or support. The model
still chooses reuse or explains a distinct resolution need. Unknown/wrong-scope explicitly
supplied IDs remain visible to rejection and correction; the host never silently removes them.

Native `lookup_investigations` now saves question/resolution-bound delivered IDs in the existing
conversation JSON/digest. Submission unions this exact coverage with explicit references.
Partial pages and another question's lookup cannot fulfill the submitted question's coverage.
Starting a fresh lookup at offset0 replaces that query's old delivery coverage, so a candidate
that closed after delivery cannot strand correction with an obsolete host-supplied ID.
Canonical preflight and transactional publication independently repeat authorized lookup. The
ordinary single durable inquiry-review correction uses the exact candidates delivered in its
repair packet. Assimilation's existing complete-catalog helper uses the same small ID-union
operation. Prompts remove redundant manual copying on these covered paths; ordinary incomplete
Assimilation lookup retains its existing reference contract.

Completed results should remain readable after ordinary Goal revision while their frozen Goal,
Objects, Evidence and derived feedback dependencies remain readable today. `PostgresGoalStore`
adds an exact-version authorized read using its existing visibility function. `GoalLearningReader`
separates `authorize_completed` from current-version `authorize`, sharing feedback grants and
flat input authorization. Native whole-pass, standalone frontier and standalone/native seed
terminal reads use historical authorization. New research, budget-paused passes, continued
Search, acknowledged publication recovery and pending publication retain current-version checks.
Composition and the native worker already use this reader/loop, so no alternative runtime is added.

## Executed proof

- Actual MCP: submit a real unrelated inquiry ID, receive `needs_inquiry_review` without output
  acknowledgement, look up the exact candidates, remove the invalid explicit ID and submit an
  empty manual coverage list. Canonical publication completes in the same scripted session;
  fresh replay makes no additional provider attempt.
- Seven native cases cover wrong explicit IDs, another question's lookup, missing pages, missing
  semantic distinction despite complete delivery, explicit reuse, and a durable resource pause.
  The strengthened pause resumes at the next page and uses the first page's saved delivery;
  it need not recopy or redeliver the first page to establish mechanical coverage. A concurrent
  fixture closure receives rejection followed by fresh lookup and successful canonical opening;
  explicit invalid IDs remain rejected rather than being silently filtered.
- Standalone correction succeeds with no model-written coverage IDs, including interrupted
  repair preparation and acknowledged-publication restart. Frozen meaning and invalid-reference
  rejection remain covered by the existing repair gate.
- Composed native and standalone flows publish, revise a real Goal from v1 to v2, construct a
  fresh runtime and return exact completed results without model work or any application-table
  change. Old Goal currentness still fails. Same-principal source revocation, wrong principal,
  feedback-grant revocation and derived-feedback source revocation deny historical access.
  A paused pass still refuses stale-Goal continuation without a second model session.
- Saved Alpen pair04: the old currentness guard still reproduces the original PermissionError
  in both arms. The corrected whole-pass terminal route then returns early/later completed
  results in both targets; all118 table roots per target remain exact. Original failure reports,
  runtime copies, live requests and receipts are not overwritten.

Executed logs in [the versioned proof bundle](artifacts/learning-host-bookkeeping-replay-20261010/):
baseline32 pass; initial Goal/repair11 pass; core run39 pass with one erroneous test-double
assumption corrected; corrected Goal/bookkeeping12 pass; provider52 pass; recovery/worker/
Assimilation45 pass; final prompt/standalone31 pass; strengthened durable/semantic3 pass;
final bookkeeping/MCP/refresh8 pass.
These runs overlap. Counts describe the executed scopes, not independent reliability samples.
Ruff, contract snapshot, focused strict typing of six affected source files and scoped diff
checks pass. The configured type check reports11 errors
in three other code areas; architecture reports21 violations, also present when the frozen
pre-change runtime is checked against current rules. This is not a repository-wide green claim.

Retained failed harness attempts: wrong investigation-store keyword/receipt name, same-run
fixture exclusion, extra native wire fields, a fake authorizer that incorrectly denied completed
siblings inside a paused pass, strict Python-vs-JSON request decoding, a missing frozen checker
and a wrong checker function name. Repairs changed fixtures/auditing only, not admission or
allowances. Also retained the incomplete concurrent-closure fixture that hit a database constraint;
its corrected fixture supplies the existing closure fields. No live sampling or paid calls ran.

## Lifecycle and remaining gaps

Added a delivery record, shared small helper, exact historical Goal read/authorization and
focused tests/proof. Changed the existing native/standalone Learning routes, Assimilation helper,
model instructions and public request-schema snapshot. Empty new receipt fields are omitted,
preserving older journal digests; historical requests remain readable without a migration.
Removed manual coverage copying as a requirement on these delivered paths. Optional explicit
IDs remain checked under the existing wire field; this is no temporary compatibility path.
No schema, migration, configuration, dependency, budget, inquiry-capacity or worker change.
No subsystem, historical receipt, frozen runtime or failed-run bundle was deleted.

Current/journey record completion; decisions document host delivery versus semantic review and
completed history versus currentness; learnings record the shared boundary. TODO has no new
explicit deferral or changed cleanup status. Canonical Alpen, paused workers and live allowances
remain untouched. Frozen runtimes do not receive these changes automatically. Live failure
incidence, future-payoff rediscovery, trivial-question selection, semantic State-admission policy,
all processed batches and production operation remain separate unproved requirements.
