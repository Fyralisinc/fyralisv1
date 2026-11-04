# Changing-company-story qualification — 2026-09-05

## Scope and frozen inputs

The user authorized this qualification in one shot and explicitly deferred Object registry work.
Implementation is isolated in `codex/changing-company-story`, starting from main `0cf25683`.
The live baseline starts from `6507457a9b2d36527c8342403660a01cfa797a7d`:

- runtime digest: `9751e9b437637b4959efc4201363b2f7ca4e17a4fd5bb286eec0aca29170a2c4`;
- corpus digest: `ae58d76167a6e1c67ad55c81162bd797ac46beac9581532dca969915ba931516`;
- 161 native records: 160 normal members in eight actual width-20 batches and one native revision
  drained through Reconciliation immediately before batch six;
- six known review Projects, a Vendor, a Customer and an author, plus the existing trusted CompanyYear
  fallback; five synthetic native source profiles and public/leadership access;
- twelve questions; Q3, Q6-history and Q7-discovery explicitly start with the supported minimum
  256-character bootstrap budget, so their answers must discover and cite additional Evidence;
- one `gpt-5.6-sol` medium live attempt, 180-second physical-call timeout, zero transport retries and
  a shared maximum of 128 calls. Normal runtime repair limits remain in force.

Runtime receives native records and question prompts; private oracle files are not supplied. Some native records themselves contain analytical commentary, as qualified below. Private checkpoint
meaning is frozen in `benchmarks/changing_company_story_v1/expectations.json`. Provider transport
runs in a separate temporary directory with tools disabled. Exact prompts, provider schemas, raw
responses, typed results, progress, database dump and State/checkpoint exports are preserved.

## Implemented prerequisite

A real PostgreSQL probe uses the existing direct-State Learning fixture to learn one belief, then
opens an Investigation for a missing later comparison while retaining the active belief. On base
0cf25683 the question turn has no uncertainty field. On the replacement it receives the inquiry in
both the typed turn and actual rendered provider input, without mutation handles. Question replay is
call-free and the Investigation row is byte-equivalent before/after the question.

The new reader selects bounded, currently open and visible inquiries using Object overlap or at
least two query/resolution terms. It respects the Evidence cutoff and hides restricted, unrelated,
future-cutoff and resolved inquiries. It does not activate, expire, revise or settle anything.
Question prompt v48 treats inquiries as noncanonical uncertainty, not Evidence or established
counterfacts. The existing journal JSON column freezes the read; there is no DDL or migration.

This repairs a demonstrated read omission. It does not prove perfect inquiry relevance, complete
historical frontier reconstruction, automatic belief revision, or that a live model always explains
uncertainty correctly.

## Provider-free qualification

Exact-commit receipt:
`artifacts/evaluation/changing-company-story-v1/provider-free-20260905T215150Z/receipt.json`.

- All 161 records completed, with eight complete twenty-member normal batches.
- 28 State versions persisted in the scripted control, including observed State and synthesized
  Learning lifecycle writes. The control made 42 logical calls and zero external provider calls.
- All twelve questions answered with released citations and exact call-free question replay.
- All three historical probes cited Evidence newly discovered by actual Search.
- Re-composition at each batch boundary and final execution replay completed without extra calls.
- The mechanical evaluator passes and rejects calibrated private leaks, unsupported factual
  segments and ritual Search that merely reuses initial Evidence.
- 126 focused tests pass, including Investigation lifecycle, question release, contract snapshots
  and crash-after-semantic-outcome recovery. Ruff passes; strict mypy passes for six changed
  core/provider modules.

The scripted control is deliberately not a semantic oracle. It exercises review-State and Learning
plumbing but does not implement all vendor/customer interpretation or the complete uncertainty
story. Those meanings require the live baseline and separate rubric adjudication. The direct-State
uncertainty probe is also separate from source-to-State qualification.

The repository architecture checker still reports its two unchanged baseline violations:
`semantic_loop/state_entry_routing.py` imports `retrieval.fusion`, and
`evaluation/scientific_learning_world_model.py` imports `semantic_loop.learning`. This work introduces
neither violation. No complete-suite pass is claimed.

## Preserved preflight failures and attribution

1. The first fixture omitted the leadership compartment from its worker's declared source access.
   Ingestion correctly refused restricted binding. Fixed fixture authorization; access policy and
   Object code were unchanged.
2. Counting native records as normal batch members produced a nineteen-member batch, and an initial
   checker expected `completed` instead of the real status `complete`. Inspected durable membership,
   added one normal receipt and separately drained the revision. No batching runtime changed.
3. Initial Search calls only reused already-visible support. The mechanical adjudicator rejected
   that as discovery proof. Explicit cold-history questions now test actual newly issued basis.
4. A scripted comparison Search requested two Projects in a single conjunctive need and found no
   shared record. Split the control's two named Projects into the existing two-need Search API;
   production Retrieval and live prompt behavior were unchanged.

Each failed receipt and database dump is preserved. None was rewritten into a passing result.

## Live baseline

Run directory: `artifacts/evaluation/changing-company-story-v1/live-20260905T215316Z/`.
Database: `fyralis_changing_story_3ed909102766`.

The single live baseline completed all 161 records, eight width-20 batches and twelve questions.
All question replays and the final execution replay were call-free; source bytes stayed invariant.
It used 72 successful physical calls, including two semantic repairs and zero transport retries.
Learning consumed 45 calls: seven discovery calls and 38 hypothesis calls. Nineteen tested
hypotheses ended in seventeen Investigations and two no-candidate results; none proposed a learned
belief for admission. The final model contains 79 observed State versions, zero synthesized versions
and seventeen open Investigations. The Learning and integrated semantic gates **failed**.

Operational answers mostly worked: outage dependencies, compartment separation, native correction
with original history, late-arriving old evidence, and final delivery were handled correctly.
Separate assistant adjudication records ten passes, one pass with a caveat, and one partial answer.
Q2 omitted two persisted durations. Its combined two-Project Search returned no records; the same
frozen snapshot and budget with separate needs recovers both. This zero-provider diagnosis is
preserved in `q2-search-diagnosis-v1.json` and its reproducible v2, generated by
`scripts/diagnose_changing_company_story_search.py` using read-only database transactions.
Q3 gave correct original durations and citations but skipped Search. That alone fails the strict
mechanical discovery gate; it is a proof failure, not an incorrect factual answer. Q6-history and
Q7-discovery did use and cite newly discovered Evidence.

There is a concrete context-completeness problem to investigate before larger runs. The second
Assimilation call receives 24 of 26 active entries, omitting two earlier ownership entries; its actual
provider prompt also lacks the original review-register records. Q2 initially receives only two
Projects' eight entries. Learning subsequently requests comparison facts that already exist in
stored State. These observations locate a gap between persisted knowledge and supplied/retrieved
case context; they do not establish that increasing a budget alone fixes Learning. Nor does the
count of seventeen open inquiries imply every inquiry should have been settled.

The fixture also limits the positive pattern claim: batch seven explicitly says the assigned-owner
comparison has not arrived, and batch eight explicitly says the January difference did not recur
and does not establish causation. Correct later answers therefore demonstrate grounded reading of
these reports, not independent discovery or belief revision. The immutable semantic-adjudication-v1
is preserved; `semantic-adjudication-v2.json` adds this qualification. There was no initial learned
belief in the live run, so later target revision was not exercised at all.

## Narrow post-baseline repair and next gate

Question prompt v49 tells the model to separate independent comparison needs and inspect Evidence
for original-record requests. The runtime now requires Search for original record/source/report/ticket
wording using the existing question Search gate. State-only prompt v50 and Learning policies remain
unchanged. Two added runtime cases prove this routing while ordinary current-state questions retain
their existing path. All 128 focused tests, Ruff and strict mypy for six changed core/provider files
pass. This repair is provider-free qualified only; no additional live call followed the baseline.
The first post-repair test failure (missing `re` import) is preserved alongside the corrected run.

The next smallest core gate is to assemble the complete six-Project comparison cases through existing
State/Evidence reads, including unchanged ownership covariates; settle an inquiry requesting facts
already held; and admit a justified learned belief. Only after that should a later cohort test its
revision, with analytical conclusions removed from the sources. Transfer and larger live runs remain
deferred because this development-story gate failed. No registry, schema or new subsystem is needed
to diagnose that core behavior.

## Lifecycle accounting

Added: the versioned story, generator, bounded runner, mechanical adjudicator, two focused test
modules, plan, report and immutable new receipts. Modified: the minimal uncertainty read/typed
context/provider projection, question prompt/default, optional-field digest handling and active
contract/tests. Superseded: silent omission of unresolved inquiry from question context. Removed:
no historical code or artifacts. Preserved: existing Assimilation activation/settlement, Evidence and
State writers, Learning policies, registry/binding, schedulers, DDL/migrations and production selectors.
No temporary compatibility flag or alternate production architecture was introduced. Main and its
original artifacts remain untouched. Journey, decisions, learnings and TODO records were updated for
actual implementation, lessons and the explicit Object/scale deferrals.

## Final verification and cleanup

Commit `ef99cea1` passes a fresh provider-free run at
`artifacts/evaluation/changing-company-story-v1/provider-free-20260905T224646Z/receipt.json`:
161 records, eight width-20 batches, 42 logical calls, zero physical provider calls, all mechanical
checks and replay passed. This does not extend live qualification beyond baseline `6507457a`.
Nine task-owned rehearsal databases were removed after dump SHA-256 and `pg_restore --list`
verification and an active-connection check. Every dump and receipt is preserved, with the later
lifecycle action in `rehearsal-cleanup-20260905.json`. The live database remains available for
inspection. Original main remains at `0cf25683`, with its original untracked artifacts untouched.
