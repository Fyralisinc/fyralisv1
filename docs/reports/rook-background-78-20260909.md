# Rook 78-record checkpoint with independent Learning — 2026-09-09

The authorized checkpoint completed: **78 source records, 13 answered questions, seven completed
Assimilation batches, and one independent five-batch Learning pass.** No runtime code changes,
manual recovery, provider timeout, or terminal failure were required. The runtime fingerprint stayed
unchanged throughout. Main and the prior 18-record pilot remain untouched.

Worktree: `fyralis-rook-demo-stage`, branch `codex/rook-demo-known-identities`, runtime inherited
from merge `501871c6`. Run `live-0dbec93b9e9c`, database `fyralis_rook_downstream_7b686c20eb63`.
The previous pilot's frozen cutoff could not be extended in place, so this is a fresh chronological
78-record run, not a rewrite or continuation of its immutable receipts.

## Runtime and costs

| Measure | Result |
| --- | --- |
| Source coverage | 78 Evidence records through July 17; automatic identity resolution bypassed using fixed bindings |
| Assimilation batches | Seven completed batches, containing 77 members total; one source took reconciliation rather than a batch-member route |
| State | 41 active observed entries, 70 entry versions |
| Mandatory model calls | 26: seven initial Assimilation, four Assimilation repairs, one reconciliation plus one repair, 13 QA |
| Independent Learning | Nine model calls: one discovery and two calls per each of four hypotheses |
| Combined model calls | 35 |
| Embedding requests | 81 mandatory + 10 Learning = 91 |
| QA replay | All 13 call-free |
| Runtime fingerprint | Unchanged |
| Timing | Approximately 34.1 minutes from first to last mandatory provider event; Learning spanned 7.6 minutes within that interval |

Budgets were 100 mandatory model/160 embedding requests and 40 Learning model/64 embedding requests.
No cap was exhausted. These are request counts, not token or monetary costs. The zero Learning calls
in the ingestion receipt refers only to that process; the separate worker's nine calls must be
included in overall cost.

The first four batches each needed one scoped repair for target naming or Evidence-to-owner
binding. Reconciliation also repaired two temporal-regression attempts. All five repair calls
settled within the normal workflow. They remain reliability/cost findings, not reasons to classify
the run as failed or hide the original outputs.

## Actual concurrent Learning behavior

The worker waited until exactly five batches had completed. Its persisted job froze Evidence
watermark 67 and observed-State sequence 57, with the existing Rook Systems fallback Object. It
began at 18:07:11 UTC and finished its final model call at 18:14:48 UTC. Assimilation continued
through the sixth and seventh batches while Learning was active. The worker then reported not_due:
the two remaining batches did not trigger a tail flush or another pass.

One discovery generated four hypotheses. Each performed one State-history Search. All four finished
as open Investigations because the frozen evidence did not settle their questions. No learned State
was published. Three hypotheses concern overlapping explanations/measurement needs around Loom's
hot-key tail behavior; the fourth concerns reproducible handoffs across Relay, Quarry and Anchor.
This is conservative treatment of uncertainty, but it also exposes possible redundancy in discovery.

This run proves live independent scheduling, frozen job creation, Search execution and Investigation
completion. It does not prove learned-belief quality, company-owned learned publication, or live
rejection of stale learned publication: none was attempted. The database-backed concurrency tests
from the merge provide separate evidence for the latter mechanisms. Concurrent call overlap is
observed; there was no controlled sequential comparison establishing a speedup percentage.

## Semantic review

The main conclusions of all 13 answers agree with the reviewed sources. This is manual review of a
small checkpoint, not an exhaustive quality score or a guarantee of complete answer coverage.

- Q001–Q003 preserve conditional Juniper delivery, distinct responsibilities, the two separate
  Alexes, and the lack of a complete deletion commitment.
- Q004–Q006 preserve the experimental correction: 41% was an invalid comparison, corrected
  balanced replay is 7% with ±6 percentage-point variation, variation is not a confidence interval,
  and pausing the claim does not cancel Loom.
- Q007 separates accepting a test handoff from passing recovery acceptance.
- Q008 preserves the JF-9 92% hot-key workload, fixed/adaptive p99 of 310/740 ms, non-production
  scope, and uncertainty about the causal explanation.
- Q009a keeps acceptance of the ownership handoff on July 15 distinct from effectiveness July 16.
- Q008a treats switching as one hypothesis; it does not attribute the entire tail to switching.
- Q009 keeps Evan's delivery role, Priya's review/pairing role, Farah's research leadership, and the
  unconfirmed August 7 proposal. Its wording groups cancellation, epoch and callback diagnosis as
  current work; that is broader than the more careful persisted distinction between the original
  proposed scope and later specifically reported activity. Do not count this as strict proof that
  the deferred scope/modality problem is solved.
- Q010 does not promote Mei's bounded QRY-32 assignment into ownership of Quarry's entire roadmap.
- Q011 preserves isolated replay duplication after the stale-ack/epoch failure and does not claim
  customer production data loss.

Deletion State remains unresolved rather than disappearing or inventing a duration. Tidal State
progresses from the SDK pagination defect, through the wrong-version validation attempt, to a
successful pinned check; published release remains separate and forthcoming.

The written-staffing-change policy that was withdrawn in the 18-record pilot is retained in this
run's State. This shows variability in representation, not a new code repair. Because the policy
was present this time, this run is not a controlled test of QA recovering it when missing from State.
All 13 QA answers used bootstrap context and made zero Search calls; the four actual Search calls
belonged to Learning. Do not call this full source-to-recovery QA qualification.

The final Anchor State preserves proposed cancellation/epoch scope and the proposed August 7 end
bound, later confirmed delivery ownership, Priya's continuing reviewer role, current callback
work, and Leo's limited trace help. However, it still stores those independently changing facts in
one compound question. The structural vulnerability remains even though this sampled update retained
more meaning than the earlier failure. The user's deferral remains in force.

## Artifacts, preservation and scope

Mandatory source receipts, prompts/responses, embeddings, cursor, replay checks, final receipt and
PostgreSQL dump: `artifacts/evaluation/rook-downstream-v1/live-0dbec93b9e9c/`.
Worker harness, separate prompts/responses, frozen job/result, final State snapshot, aggregate counts
and hashes: `artifacts/evaluation/rook-background-78-v1/`.

Added only this bounded run's artifacts and documentation. No contracts, source code, migrations,
configuration defaults, tests or old artifacts were modified, retired or deleted. The worker harness
is evaluation-only and exited after the run; no watcher remains active. Previous integration tests
were not rerun because runtime bytes did not change. Journey and TODO record the completed gate;
no new architectural decision or engineering repair was made, so decisions/learnings need no new entry.
The full 238-record/two-month run remains unstarted.
