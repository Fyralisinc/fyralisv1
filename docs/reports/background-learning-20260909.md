# Background Learning implementation

Branch: `codex/background-learning-five-batches`, based on local main `4eded825`.
The separate Rook checkout, databases and historical receipts are preserved.

## Behavior

Production ingestion no longer invokes Scientific Learning. Application composition exposes
`learning_worker`; run its `run_once(principal)` from a separate process, or use
`scripts/run_background_learning.py --watch`. No task thread or model call is started by composition.

The first four completed Assimilation batches do not trigger Learning. The fifth makes work due.
A worker behind ingestion coalesces all completed batches available when it claims its next pass.
The next pass requires five additional completed batches. Unfinished/failed Assimilation batches do
not count, and fewer than five trailing batches are not implicitly flushed. The existing single-record path counts a completed job as a one-record batch; batch members
are excluded from that count to avoid duplication. The worker must use
the same tenant, principal ID, compartments and policy version as Assimilation.

A durable job records batch membership/count, observed-State sequence cutoff, Retrieval snapshot,
status and outcomes. A short observed-publication lock makes the captured sequence a committed
watermark. One advisory lock per tenant/access scope excludes duplicate workers without
holding an ingestion transaction over model calls. A restarted worker resumes its running job;
indeterminate model calls retain the existing failure behavior. Failed passes remain failed and
are not retried on every poll. New work can become due after another five batches.

Learning history reads and Search hydration respect the observed-State cutoff even if later
updates have the same timestamp. Publication takes short, ordered Object locks shared with other
State writers. A learned conclusion is rejected if observed State on its inspected Objects changed
after the cutoff. Unrelated ingestion can continue; existing ownership, Evidence, admission and
optimistic State-version checks remain in force. Rejected publications do not fabricate support.

Existing scientific bounds remain: up to 64 selected frontier transitions and four hypotheses per
pass, with bounded history/Search. Five batches is a scheduling cadence, not a promise that all
accumulated history fits in one model request. Scientific quality and sustained backlog throughput
need separate qualification.

## Running

Apply the current migration manifest to a new/authorized database using `scripts/migrate.py`.
Migration 034 adds only scheduling receipts; historical migrations are unchanged.
Set `FYRALIS_DATABASE_URL`, then run from this checkout with `PYTHONPATH=src:.`:

```
python scripts/run_background_learning.py --tenant TENANT --principal PRINCIPAL \
  --authorize-live --watch
```

Repeat `--compartment NAME` for the ingestion principal's compartments. Omit `--watch` for one
bounded scheduling pass. CLI results expose completed/failed jobs; `not_due` is not a Learning pass.
This implementation has not launched a live worker or modified an existing run database.

## Consumer and replacement accounting

- Removed all three inline Learning calls from CompanyYear (resume, regular drain, final drain),
  and its Learning-only requirement for an ingestion journal.
- Added composed worker, standalone CLI, migration and database tests.
- Added optional frozen observed-State cutoffs to trusted Learning requests and transitions;
  omitted defaults preserve historical request digests and stored response compatibility.
- Added shared short Object publication locks and scoped observed-State freshness checking.
- Updated current scenario-runner ingestion checkpoints to call the same five-batch worker through
  an explicit evaluation adapter. These tests intentionally wait at their requested checkpoints;
  they are not proof of concurrent background deployment.
- Preserved an explicitly named `run_learning_checkpoint` method for historical per-ordinal
  component/lifecycle qualification only. It has no production ingestion caller. This is a test
  protocol, not a runtime scheduling flag or second automatic worker.
- Historical models, prompts, semantic bounds, failed attempts, migrations and receipts remain.
  No broker, retry daemon, parallel hypothesis pool, identity changes or semantic prompt rewrite.

## Verification

- Final focused release suite: **101 passed**, one frozen historical preflight deselected.
- Frozen-history and publication suite: **3 passed**, including unchanged-context belief write,
  rejection after concurrent observed-State changes, and call-free replay.
- Migration and public-contract suite: **10 passed**; reviewed snapshot changes are limited to
  the two trusted Learning request contracts. All61 migrations apply and replay.
- Ruff passes across changed Python files; strict mypy passes the eight core/new CLI modules;
  CLI help and `git diff --check` pass. No live provider calls were made.
- Earlier broad regression scan:605 cases,594 passed and11 failed. One changed duck-typed test
  request needed the new optional cutoff default and now passes. Five failures reproduce on
  unchanged main (old search-budget expectation, historical repair counts, missing18k receipts,
  and two frozen material-claim cases). Five other cases require historical artifacts absent from
  this new checkout (v6 acceptance analysis, incident corpus, v2 corpus twice, frozen E100 preflight).
  These remain separate unqualified historical gates; their receipts were not regenerated.

Implementation records updated: journey, decisions and reusable learnings. `todo.md` is unchanged:
no new work was explicitly deferred, and the historical completed per-drain proof remains history.
The plan records the superseded runtime paths and preserved explicit test protocol.

Local immutable verification logs: `artifacts/evaluation/background-learning-five-batches-v1/`.
