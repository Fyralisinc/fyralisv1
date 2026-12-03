# Prewritten pilot cases and parallel qualification — 2026-11-01

Latest finalcheck: candidate04/browser recovery and configured70koverflow mechanics executed; full livefactualgate fails unsupportedauthorrole. Original54requirements unchanged. [Proof and remaining limits](../reports/pilot-final-check-20261102.md).

Latest 2026-11-02: user waived cost; bounded live flow including native checkpoint recovery is complete. [Active proof and remaining edges](../../artifacts/pilot-case-reconciliation-20261102/table.md). Original requirements and historical failures below remain unchanged.

2026-11-02 reconciliation: [all 54 original cases with current-build proof and remaining gates](../../artifacts/pilot-case-reconciliation-20261102/table.md). Native46 covered; live budget qualification failed. Original planning requirements below remain historical and unchanged.

Original planning state: planning complete; no test execution, model call, database access/copy, app restart or
application change in this planning pass. The user requests cases before execution and deliberate
parallel testing. Stay on `codex/fyralis-consolidated-20261030`, preserve dirty work and current
hosts, keep new Alpen batches paused, no LLM reviewer or browser automation. Existing-data pilot
scope remains Ask/Goals, attributed source correction, recovery, settings and bounded automatic
Learning wiring. Learning algorithms and automatic Work are outside this test-authoring scope.

## Prepared artifacts and proof status

- [54 scenario cards](../../artifacts/pilot-parallel-qualification-20261101/case-cards.md): concrete
  fixture, steps, successful outcome, correction/recovery and exact current executable mapping.
- [Machine-readable cases](../../artifacts/pilot-parallel-qualification-20261101/test-cases.json):
  dependencies, owner, mutation scope, remaining authoring and live/manual gates.
- [Nine deduplicated native jobs](../../artifacts/pilot-parallel-qualification-20261101/jobs.json):
  exact argv/environment/receipt templates, currently56unique pytest node selectors.
- [AST target inventory](../../artifacts/pilot-parallel-qualification-20261101/test-target-inventory.json):
  every mapped current file/function exists; source/body hashes recorded. Parameter IDs still
  require provider-free collection under the qualified Python. This is not a pytest result.
- [Six prewritten semantic checks](../../artifacts/pilot-parallel-qualification-20261101/semantic-oracles.json):
  source IDs, required qualifications and forbidden claims, bound freshly before live calls.
- [Schedule, resource locks and budgets](../../artifacts/pilot-parallel-qualification-20261101/execution-plan.json)
  and [planning validation](../../artifacts/pilot-parallel-qualification-20261101/planning-validation.json).

Thirty-eight logical cases have current executable mappings. Seven proposed tests are not yet
implemented; one additional outcome-matrix case requires a documented contract decision first.
The remaining cases prepare retained-data evidence, timings, live behavior, release and manual
handoff. No readiness claim follows from54case cards or56selectors. Parametrized execution counts
will differ; a multi-checkpoint journey runs once and supplies several case receipts.

Requirement → affected path → case is the unit of coverage. Passing requires the declared useful
interaction, its relevant refusal/correction/recovery controls and an actual receipt, rather than
only a rejection, prompt assertion, import or test count. No attempt to enumerate every possible
input or unrelated product subsystem is claimed.

## Interaction coverage

These combinations target failures between components, rather than merely checking each component
alone. Case cards predeclare the specific witness and outcome; unsupported combinations stay gaps.

| Interaction | Cases / prewritten checks |
|---|---|
| Relevance × same owner × metadata/schema/support cost × fresh Search merge | ASK-01..06, NEW-05, NEW-08 |
| Original-only facts × inherited roles/authorship × dialogue and Goal scope | ASK-07, SCOPE-01, LIVE-01/02, O-AUTHOR/O-ROLE/O-COVERAGE |
| Goal currentness × new intake × stale acceptance × partial authority | GOAL-01..05, AUTH-03 |
| Source correction × commit/ACK loss × concurrent duplicate × cold replay | SRC-01..03, REC-01..05, AUTH-01 |
| Saved settings × active settings × pending jobs × cadence × tenant × restart | SET-01..04, AUTO-01..04, NEW-01..03 |
| Contact/tool limits × uncertain usage × process ownership × overlap | BUD-01/02, NEW-06; real overlap remains unqualified until proved |

NEW-08 specifically catches a newly found material facet being discarded because old candidate
order survives a later Search merge. The scenario is prewritten; no runtime failure is claimed
before executing it. It shares the Ask test owner with NEW-05, avoiding a file-write race.

## Cases to finish before candidate freeze

| Case | Missing executable proof | Owner / scope |
|---|---|---|
| NEW-01 | Saved cadence3/12 drives actual worker at N-1/N and subsequent prefixes after restart | Automation test owner; fake model, empty fixture |
| NEW-02 | TenantB cannot count/claim TenantA batches/jobs, even with colliding operator labels | Same automation owner/file |
| NEW-03 | Outcome matrix prevents unintended new dispatch on failure, budget/settings hold, uncertain usage or pending publication | Same owner; pure fake loop; settle contract first |
| NEW-04 | Public Goal/Ask/source routes deny foreign tenant, then own-tenant and correct-purpose interaction succeeds | Authorization test owner; empty two-tenant fixture |
| NEW-05 | Irreducible metadata/schema overflow makes0contacts; explicit narrower native request then completes | Ask transport test owner |
| NEW-06 | Two fake CLI invocations preserve ordinals/receipts/physical cap and unknown-usage hold | Budget test owner; optional prerequisite for parallel live dispatch |
| NEW-07 | Full correction/reassessment/recovery journey traverses actual CLI JSON/schema/decoder and native tools | Journey transport test owner; scripted actor reads emitted wire only |
| NEW-08 | New targeted Search facet retains relevance through merge and later overflow | Same Ask transport owner as NEW-05; controlled native fixture |

NEW-06 is unnecessary for the default single-live-workflow schedule; it cannot block a supervised
pilot merely because overlapping live inference is not qualified. If its author starts, that
file must be released before freeze. NEW-01/02/03 gate automatic Learning; NEW-04/05/07/08 gate the
supervised Ask/Goals candidate. Proposed test names in the manifest are clearly unimplemented,
not ready selectors or passing stubs. Register them only after real assertion/fixture authoring.

The concrete NEW-03 ambiguity is not yet a reproduced bug: the settings runbook says pending
publication holds automatic work, while `PilotAutomationLoop.run_once` permits
`publication_pending`. Decide whether admitted publication can settle and when new inference must
hold; assert the distinction. Do not change runtime or silently rewrite the expected result to
match one observed implementation. The latest Learning owner must confirm compatibility before
its live qualification; no active Learning worker or stopped Learning head is resumed here.

## Execution waves and safe parallelism

```mermaid
flowchart TD
    A[Prewritten cases and source checks] --> B[Parallel test authoring with separate file owners]
    B --> C[Immutable candidate and one preflight]
    C --> D[Native database job queue: two slots]
    C --> E[Pure settings and transport jobs: two slots]
    C --> F[Read-only source and live-scenario preparation]
    D --> G[Quiet same-data performance window]
    E --> G
    F --> G
    G --> H[Bounded real CLI sequence: one company writer]
    H --> I[Cold replay, custody and one pilot handoff]
```

1. **Prepare/author:** five nonoverlapping file owners can work concurrently; all automation
   edits have one owner. Root alone changes shared inventories/gates. No source editing during
   the frozen execution cohort. Learning implementation remains untouched.
2. **Freeze/preflight once:** bind all current dirty runtime/test files, static assets, CLI,
   private active profile, principal, data OID and snapshot. Run consolidation/contract and
   provider-free collect-only once. Verify exact named nodes and proposed parameter selection.
   Protect original/target tables, paused progress and old ledgers before dispatch.
3. **Run native queues:** up to4pytest processes initially:2native database/migration jobs and
   2pure jobs. Feed the next job as soon as a slot clears. A resource check may raise native
   database concurrency to3, recording actual load; this is not a measured optimum yet. Do not
   introduce xdist or run broad overlapping Make suites. One pytest process owns each lane;
   tests monkeypatch globals/environment and cannot safely be interleaved as test threads.
4. **Prepare evidence concurrently:** root may perform authorized SQL-read-only source/oracle
   checks while functional lanes run. These elapsed times are not performance baselines.
5. **Measure quietly:** after migrations and large custody hashes settle, measure retained-data
   host work, exact results, rights and work counts. Record other user activity; do not stop it
   to manufacture a clean timing. No latency result from the contended native window is accepted.
6. **Run real CLI cases:** root alone owns dispatch and company writes. LIVE-01 must have a
   deterministically prepared genuine overflow and an unread material facet before spending;
   the ordinary99,891fit is not that case. LIVE-02 follows its reviewed answer. LIVE-03 uses the
   existing source-backed operator correction and explicitly admits any needed reassessment.
   Current corrected data may correctly yield no-change; never invent employee facts or force a
   State change to make a transition test pass. NEW-07 supplies the controlled fresh transition.
7. **Close:** fresh read-only saved reads/providers forbidden, settled usage, exact permitted
   deltas/original pauses, fixture retirement and one current runbook/URL. Both old apps remain
   serving during qualification. Serving promotion is a distinct handoff action, not a side
   effect of running these tests.

Prepared existing-node queue (new gates are appended after implementation and validation):

| Job | Shared resource class | Unique node selectors | Scenario checkpoints |
|---|---|---:|---|
| `pure-ask` | pure | 5 | ASK-05, ASK-07, ASK-09, ASK-10 |
| `settings-pure` | pure | 11 | AUTH-02, BUD-01, SET-01, SET-02, SET-03, AUTO-04 |
| `ask-db` | native_db | 7 | ASK-01, ASK-02, ASK-03, ASK-04, ASK-06, ASK-08 |
| `goal-db` | native_db | 8 | GOAL-01, GOAL-02, GOAL-03, GOAL-04, GOAL-05 |
| `journey-db` | native_db | 8 | SCOPE-01, SRC-01, REC-01, AUTH-01, REC-02, SRC-02, SRC-03, REC-03, REC-04, REC-05 |
| `auth-db` | native_db | 3 | AUTH-03 |
| `caps-pure` | pure | 4 | BUD-02 |
| `startup-db` | native_db | 5 | SET-04, REL-01 |
| `automation-db` | native_db | 5 | AUTO-01, AUTO-02, AUTO-03 |

Every database-mutating test uses its own empty function-scoped database, never a full company
copy. Every process owns its tmp/settings/token/ledger/receipts and any child PID/ephemeral port.
`FYRALIS_GOAL_ASK_NATIVE_RECEIPTS` must be unique because the journey refuses to overwrite it.
Before launch, confirm exact fixture ownership receipts. Some current creators emit name/OID JSONL;
the global `tests/conftest.py` creator does not. Root must prepare a run-specific read-only fixture
observer or equivalent exact receipt; never infer ownership from names, age or a concurrent catalog
diff. Preserve existing fixture cleanup and final no-client/OID/absence checks. This is a small
qualification receipt hook, not a new runner or an unrelated test-infrastructure rewrite.

One Source correction journey covers SRC-01, REC-01, AUTH-01 and REC-02; execute that node once.
Repeated node selectors across scenario cards are deduplicated in the job list.

Real source ACL changes, operator corrections, Goal refreshes and settings/restarts on a shared
workspace cannot run as uncontrolled independent lanes. Failure injection is restricted to owned
fixtures; it never targets the current hosts, their ledgers or the original paused Alpen run.

## Semantic and budget criteria prepared before inference

Review with the primary agent against authorized originals; no second model reviewer. The checks
cover record date versus event date, exact author versus quoted actor, unsupported job role,
unresolved note/preprint relationship, reported versus verified completion and omitted coverage.
Named people require authorized identity support in the actual frozen input closure. Oracle facts
are not injected into the inference prompt as a gold answer.

The proposed LIVE-01/02/03 envelope is **one shared root-owned8physical-call /2Minput-token /
20MBinput ledger**, not separate per-case refills. Per-case contact maxima3/2/3sum to8; actual
Search/correction needs and measured usage may stop the cohort earlier. Old exhausted/completed
allowances remain exact. Standing user model authority does not authorize unknown-spend retries,
new batches, company copies or automatic activation. This planning pass allocates/spends no call.

LIVE-04 Learning receives no budget in this plan until the owner-compatible revision and cheap
gates address the earlier complete-operation2M/45s failures. Native fake-model cadence tests are
independent and can run without active Learning. No unchanged known-failing paid rerun is planned.

Before go/no-go, record the accepted Goal latency target. The historical215.5s/72.4shost
observation is a finding, not a target silently declared acceptable. A small live case set does
not establish a percentile/SLA or production reliability. Human app walkthrough remains an
explicit manual card; native/HTTP proof does not become browser/visual proof.

## Failure, reuse and lifecycle

Within a native job, stop at first failure and preserve the exact failing checkpoint. Independent
isolated jobs can finish useful diagnostics. An authorization leak, shared-data corruption or
unknown spend blocks future live/automatic dispatch globally. Preserve current admitted-operation
custody and running apps. Diagnose requirement/producers/consumers, repair minimally, freeze a new
candidate and rerun affected boundaries and concrete dependents. Do not restart the entire matrix
for reassurance. Historical passes are reusable only with matching runtime/fixture/profile/
authority/receipt bindings; mismatched builds are not cumulative launch proof.

Added now: this plan and seven specification/inventory artifacts. Modified: Current/Journey to
record preparation, explicitly not execution. No runtime contract/schema/migration/configuration,
application test implementation, frontend, worker, production data or current allowance change.
No old tests/guarantees/failed receipts/dirty work retired or deleted. There is no new runner,
queue, product framework, compatibility flag or temporary dual path. Generated argv is a runlist
template, not an automatically launched scheduler. Decisions/Learnings/TODO need no empty edit:
runtime choices and contract ambiguity remain unresolved; no new postponement agreement is made.

Proof of this planning change is JSON/AST/path/dependency/deduplication validation and scoped
whitespace review only. Required future outcomes remain not-run/preparation-required in every
case. Readiness is a case-level decision with exact remaining gaps, never a case-count claim.


## Execution update — acknowledged pending publication contract resolved

The user authorizes execution. Inspection of current decisions and actual native tests establishes
that the settings runbook was stale: acknowledged `publication_pending` preserves immutable
research while later due batches may proceed; it is not failure or an unacknowledged invocation.
Keep current code and both incoming pending-progress/recovery assertions. The status matrix must
continue completed/not_due/busy/running/publication_pending and hold failed/budget_paused/
settings_mismatch/unknown_usage. Explicit publication recovery reuses acknowledged reasoning;
no quota increase or new automatic retry is introduced. Correct the runbook, not the runtime.
Original planning inputs are retained in the private execution bundle. This resolves an incorrect
planning assumption by stronger existing requirements, rather than weakening a failed test.


## Execution closeout — 2026-11-01

The prewritten expectations above remain the original planning record. Execution used immutable
candidates and2nativeDB+2pure slots, with only affected checks rerun after evidenced repairs.
All native gaps now have passing executable proof; actual-model findings and correction are
separate, not rewritten as first-try success. Final130unique nativecases,78preservation
requirements,93fixture retirements and real app handoff are recorded in
[execution results](../../artifacts/pilot-parallel-qualification-20261101/execution-results.json)
and the [report](../reports/pilot-parallel-qualification-20261101.md). Learning owner acceptance,
known cost/latency limits and the excluded browser/manual boundary remain explicit.
