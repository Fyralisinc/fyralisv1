# Main-branch cleanup — 2026-09-16

Baseline: `632e581c2141d91a2ac90f3c565f8da98cee560a`, local `main`. All changes remain
uncommitted. This report supersedes the earlier core-subset closeout. The exact original audit and
item-by-item implementation evidence are in the [56-item ledger](../plans/cleanup-checklist-20260916.md).
All 56 items are addressed. The final isolated-checkout `make check` passed, including all 1,890 current tests.

## Actual source reduction

| Source | Before | After | Net change |
| --- | ---: | ---: | ---: |
| All Python, including new files and relocated evaluation/tests | 296,305 | 286,696 | −9,609 |
| JavaScript, CSS and HTML | 95 | 2,522 | +2,427 |
| Migration SQL | 3,647 | 3,661 | +14 |
| **Total** | **300,047** | **292,879** | **−7,168** |

Counts use baseline Git blob bytes versus all existing tracked **and untracked new** source files.
Relocations are counted on both sides. Frontend expansion is readable formatting plus the small
HTTP module, not hidden from the total. Documentation, receipt JSON and archived SQL data dumps
are excluded. See [machine-readable counts](cleanup-source-count-20260916.json).
The 148.13 MiB evidence archive and numbered-document deduplication are not code savings.

## What changed

- **One current composition:** explicit inspect/shared-assimilation/Learning/status/resume command,
  resolved configuration receipts, deliberate standalone five-batch Learning selection, and a
  State-only write boundary. Proposition write selection now fails before connecting.
- **Retired execution:** legacy incremental Learning engine/provider call, legacy response envelope,
  old budgeting aliases/private transition forwarding, alternate migration-order acceptance,
  previous Scientific Learning contract execution, and dedicated obsolete runners/checks. The
  [retirement manifest](../archive/20260916/retired-runtime.json) records 19 removed paths; additional
  in-place definitions were removed from retained modules. No runtime compatibility shim replaces them.
- **Clear ownership:** evaluation/CompanyYear live outside the installed product; providers own
  process transport and budgets; semantic code owns review/admission; shared company reads are
  independent of Rook presentation. Provider capabilities have narrow typed interfaces.
- **Simpler implementation:** shared custody/JSON/Memory/outcome helpers; explicit finalization
  stages; named admission policies; one planner-scored context assembly path; deliberate API
  exports; shared test builders; grouped MCP registration.
- **Bounded work:** incremental Learning membership, bounded pending-work selection, batch State
  visibility/corroboration/ancestry and answer-release reads, reused validated grounding, and
  streamed optional vector discovery with an explicit authorized-candidate work bound.
- **Correctness and operations:** exact synthesized support union follows its bounded observed
  inputs; failed Learning recovery retains prior failures and refuses ambiguous boundaries;
  provider-aware leases cover configured calls/repairs; invocation usage separates wire bytes,
  actual reported tokens and physical attempts.
- **Reproducible maintenance:** installed-wheel migration checks, current/historical suite split,
  required PostgreSQL gate, checked-in CI, portable company/HTTP tests, formatted native-module
  frontend, script inventory and concise current-context documentation.

## Verification and limits

The final `make check` ran in an isolated snapshot containing only tracked and new repository
files, a fresh virtual environment and no ignored local artifacts or Git history. PostgreSQL test
databases are disposable. All static/package/frontend gates and 1,890 current tests passed (800.77 seconds for pytest).
See the [gate log](core-cleanup-gate-20260916.txt) and
[verification receipt](core-cleanup-verification-20260916.json). The first full sweep exposed an
old Search-response constructor, an old five-minute recovery assumption, a migration-count
assertion and a frozen prompt comparison requiring old Git history. The first sweep finished with
1,887 passed and four failures. Focused corrections pass; the historical comparison now lives in
its proper explicit suite and passes in the original repository. The corrected full gate then passed without failures.

Additional focused evidence includes 123 typed-provider/native-conversation checks, 95 runtime
finalization checks, 61 admission checks, 100 Retrieval checks, 33 parity checks, eight vector
State-discovery checks and the company/browser smoke checks. These overlap the current gate;
they are not presented as an inflated unique-test total. Historical collection succeeds, but the
optional historical execution suite still requires its immutable external bundles. Missing corpus
bundles now fail with an explicit restore diagnostic. No complete historical-suite pass is claimed.

The 80 original SQL migrations are byte-identical. Forward migrations 041 and 042 add only the
synthesized-support capacity repair and failed-Learning recovery history. Original/retained/cloud
databases were not migrated. Wheel verification checks all 82 SQL files against repository bytes.

All audit items are interpreted according to their original behavior boundaries:

- Automatic identity adoption for real accounts and continuous native Learning activation have
  named source-to-answer/quality gates; they are not silently activated by cleanup. Current held-
  Evidence shared assimilation and reviewed source-snapshot ingestion remain explicit selections.
- Memory ledgers, historical data readers and transactional primitives remain because persisted
  Evidence/Proposition retrieval and authorization still use them. They do not enable the retired
  Proposition write selection in the application.
- Optional vector discovery is an exact streamed scan, **not** an indexed/sublinear service. It
  refuses more than 4,096 authorized historical entries before embedding rather than pruning
  results. The normal operational command does not enable this optional path.
- Invocation allowances stop the next physical call. An in-flight inference can exceed the
  remainder; absent provider usage stays unknown. Measured MCP bytes include transport framing.
- Lease sizing includes processing margins; arbitrarily stalled databases can still outlive a
  lease. Existing owner/generation fences remain mandatory.
- No live-model quality, real-account capture, cloud deployment or production-operation proof is
  claimed. Recorded browser checks exercised the company view and disabled live-question state.

## Preserved and deliberately separate

Original migrations, failed-run receipts, historical Git state, retained databases, credentials and
unrelated work remain intact. Forty-five identical numbered documents were removed and two
distinct originals were archived with hashes. Seventeen bulk non-Python evidence artifacts have
verified external content-addressed storage and explicit restore tooling. No Python relocation or
archived data dump was counted as a reduction. The unrelated untracked
`docs/plans/fyralis-v1-learning-investigative-lenses 2.md` was left untouched.

The [behavior-change plan](../plans/cleanup-behavior-changes-20260916.md) owns automatic identity,
continuous Learning and semantic-ranking/prompt experiments. State-review regrouping remains its
previously explicit deferral. Cleanup does not create another implicit compatibility lifecycle.
