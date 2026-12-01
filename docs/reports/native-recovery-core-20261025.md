# Native recovery core: implementation and provider-disabled proof

2026-10-25 UTC. Working source on `codex/alpen-harness-live-loop-20261024`, HEAD 3bdd37ce
(the identity-integration records/receipts commit; source base 5935357a). Other-chat committed
records and this checkout's existing work are preserved. The frozen Alpen runtime is not
promoted or resumed.
This implements the [repair plan](../plans/native-recovery-core-20261025.md) following the
[captured failure investigation](alpen-native-recovery-investigation-20261025.md).
The [qualification manifest](../../artifacts/native-recovery-core-20261025/qualification.json)
binds exact final source/test/document hashes, proof results, HEAD and working diff; the changes
remain in the shared checkout rather than committing other work implicitly.

## Requirement and resulting behavior

An admitted interaction must be able to correct an expected mechanical mistake and finish
through native publication and durable replay within its finite resources. Strict rejection
alone does not satisfy that requirement. Meaning, issued scope, exact source custody,
authorization, independent review, atomic publication and before-contact accounting remain
enforced.

Atomic authors now use the existing `StateReviewSession` stage/amend/read interaction before
their process exits. The substantive correction author uses that same interaction, restricted
to the host-selected edits. A short canonical preview invokes the same native admission code
as publication, then rolls back. It does not keep a transaction open during reasoning or commit
identity before State/Goals. A receipt binds the staged candidate; final publication still
requires independent semantic review of that exact candidate and the native concurrency fence.

This removes the demonstrated need for another author process solely to correct a locator,
State/Goal owner or newly exposed existing context. It does not remove substantive semantic
revision or independent review contacts. With Goals enabled, clean author/review needs at least
two contacts; one substantive revision and re-review needs at least four. These are lower bounds,
not a guarantee that every proposal succeeds at that allowance. No historical allowance is raised.

## Affected paths and executed gates

All provider invocations in this qualification are injected scripted transports. Tests use the
real MCP SDK, native application composition and disposable synthetic PostgreSQL fixtures where
the changed boundary requires them. They do not make a real model or company API call.

| Requirement | Existing producers and consumers changed | Executed proof and limit |
| --- | --- | --- |
| Express every selected Goal omission without changing siblings | Participation packet/schema/feedback; native target schema/apply; correction payload; canonical Goal admission | `native-correction.xml` passes the actual-SDK three-Goal correction/publication and fresh forbidden-provider replay, including lost terminal acknowledgment. Wrong ownership receives explicit correction; an unselected sibling amendment is rejected and removed within the same correction invocation. Lifecycle fields and explicit Goal handles replace inference from prose; invalidated/superseded appends remain rejected. |
| Resolve the captured source representation mistake without inventing evidence | Shared delivered-quote resolver; Goal/identity/Person review and participation consumers | Captured 28-pair/11-connection submission passes current native SDK admission with only three first-letter restorations. Exact delivered text is returned; wrong-source, unread or changed wording remains invalid. |
| Leave room to submit and correct within a finite review | Goal/identity session budgets; native MCP transport budget; structured citation feedback | `review-proof.xml` passes actual-SDK source-limit refusal, all invalid quote paths returned together, explicit correction and acknowledgment in the same 16-operation interaction. Case-normalized exact originals pass native publication and fresh replay. Session and transport both reserve two controls. |
| Correct mechanically before author termination and preserve atomicity | SharedIdentityBatchRunner; CodexCliProvider author/correction; StateReviewSession; compact native identity wire; typed native tools; canonical preview/publication and saved recovery | `atomic-wiring.xml` passes actual CLI clean/locator/State-owner/Goal-owner correction and publication in two injected contacts, then zero-contact replay. A changed registry stops before independent review at one injected contact. `native-correction.xml` covers late identity-dependent context and the substantive correction author; `native-wire.xml` covers distinctness/default preservation. No alternate writer or long reasoning transaction is added. |
| Admit only a feasible requested contact profile | Shared minimum-contact helper; CLI inspect/preflight; trial runner before-contact check | Trial/preparation checks pass: impossible profiles refuse before dispatch, original charges remain, and the obsolete read-only live qualification producer rejects before database/output/provider work. |
| Keep an advisory review failure separate from independently eligible Learning | Current `learn` command; existing GoalGapWorker and BackgroundLearningWorker wiring | `atomic-wiring.xml` preserves the held failed review while the five-batch-eligible native Learning job publishes through the actual CLI; restart does not retry the review or duplicate publication. Existing fault/shared-boundary controls still pass. |
| Retain authorized failure context and exact holds | GoalReviewService; existing material/result/failure fields; held-command readback | `review-proof.xml` passes failure/restart, authorization revocation/restoration, exact original publication/replay and explicit fresh correction. `diagnostics-cardinality.xml` proves the captured 29 initial + 14 acquired = 43 source-mapping shape survives failure/restart and hold, while a new corrected command publishes without altering the failed receipt. No original Alpen failure row is backfilled. |

Proof artifacts are under
[`artifacts/native-recovery-core-20261025`](../../artifacts/native-recovery-core-20261025/).
The gate receipts are `atomic-wiring.xml` (119 passed), `native-correction.xml` (28),
`review-proof.xml` (79), `diagnostics-cardinality.xml` (1), `trial-compat.xml` (9) and
`native-wire.xml` (10). After the compact-wire change, `final-native-cli.xml` repeats one actual
native CLI locator correction/publication/replay case successfully. These suites overlap; no
aggregate reliability claim follows from their counts. Each is selected for a changed producer,
contract, consumer or actual wiring boundary.

### Qualification corrections and retained failures

Initial native SDK runs exposed strict JSON decoding/tool-schema integration requirements;
the current tools inline their JSON Schema references and preserve strict DTO validation.
Intermediate review/correction fixtures also retained old version/error-shape assumptions; the
fixtures now assert the current typed rejection rather than weakening admission. Their initial
failed receipts remain `review-proof-initial-failure.xml` and
`native-correction-initial-failure.xml`.

The broader affected-boundary run recorded 83 passing checks and two compact identity-wire
failures in `native-boundaries.xml`, retained exactly. New staging exercises that producer:
expansion omitted the canonical `distinct_from` default and the compact create schema could not
express an explicit distinctness list. The narrow repair preserves explicit supplied values,
defaults to an empty list only when absent, and passes all eight original wire checks plus two
new supplied-value/malformed-value controls in `native-wire.xml`. The other 83 boundaries are not
rerun without an affected dependency. `native-boundaries-initial-failure.xml` also preserves the
original failure artifact. This is not presented as an all-green full-repository suite.

Scoped Ruff and whitespace checks pass. `typecheck.json` records 22 current versus 23 baseline
errors with zero new errors at the changed scope; preexisting repository type errors are not
silently called a clean typecheck. No unrelated type/test infrastructure repair is included.

### Captured Alpen source admission

[`replay_saved_review.py`](../../artifacts/native-recovery-core-20261025/replay_saved_review.py)
extracts the original saved review packet and native delivered responses without executing old
runtime database readers. It injects the captured decisions through the current MCP SDK and
review admission. Original search arguments were not retained, so source results are reconstructed
from the saved closure; this is not fresh autonomous discovery or a new search execution.

The [receipt](../../artifacts/native-recovery-core-20261025/replay_saved_review.json) records
four searches, ten reads and one source-budget refusal, with 15 admitted tool operations. All
28 pair decisions and 11 connections survive. Only `/pairs/20/support/1/quote`,
`/connections/7/support/1/quote` and `/connections/8/support/1/quote` change, to their exact
delivered initial capitalization. It makes zero new provider/company calls or database writes.
Canonical publication of a corrected review is a separate synthetic native gate, not an effect
of this archive reconstruction.

## Preservation

The [read-only preservation receipt](../../artifacts/native-recovery-core-20261025/preservation-after.json)
matches the pre-repair baseline for all 22 checked table row sets, including every current column,
and all 10,071 frozen bundle files. No file was added, removed or changed under the frozen root.
All 14 separately retained original pause/accounting files match. The full 1.46 MB per-file
baseline is retained outside the bundle at
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/native-recovery-core-20261025/preservation-before.full.json`,
SHA256 `f57b3731d8767dcdf4f9d7584e61c3ea52aaa2936745cd2c5422988dc379e3f7`.
The repository keeps a compact baseline/reference and the executable read-only comparison.

Database `fyralis_alpen_integrated_20261024_02` remains OID 564737031. Frozen v7 retains 695
manifested files and selected v8-identity retains 701. V8 remains `held_at_batch1240`, with
1,239 completed batches and zero remaining batch 1240 contacts. Company bindings remain empty.
No worker, model, embedding provider or company API is started; no data, budget, pause or ledger
is reset. Tests create only their ordinary disposable synthetic fixtures; no full Alpen copy is
created. Original failed bundles and their evidence remain unchanged.
Final catalog inspection finds no `fyralis_test_*` database; fixture cleanup uses exact OID,
active-client and final-absence guards. That inspection performs no further drops. Available
space is 28,429,619,200 bytes (26.48 GiB). The existing Alpen database remains the held run's
current consumer, rather than a newly owned proof copy.

## Replacement and cleanup accounting

Added: one narrow source-local delivered-quote resolver; typed staging wiring and regression
fixtures for the affected paths; compact qualification receipts and this report. The source-local
resolver accepts exact text or a provable one-character initial-case variant and returns the
actual delivered wording. It does not add fuzzy, whitespace, punctuation or cross-source matching.

Modified: existing atomic author and correction methods, the single native admission/publication
path, participation context/patches, review budgets/feedback, failed-review custody, CLI maintenance
composition and contact preflight. Compact identity expansion now supplies the canonical empty
`distinct_from` only when omitted, and permits an explicit create-only distinctness list to reach
the existing source-selector/trigger-support/namesake checks. Explicit malformed input is preserved
for canonical rejection. New saved native staging uses `shared-identity-batch-v32-native-staging`
and `atomic-joint-v2`; participation is `core-goal-participation-v10-bounded-goal-appends`.

Superseded in active native dispatch: post-process mechanical validation as the sole correction
point; one append slot for several omitted Goals; source exploration consuming all completion
space; raw-only rejection of the captured case variant; and advisory review failure suppressing
independent scientific Learning. Multiple gaps on one Goal form one revised row; different Goals
can all be included in the bounded selected append set. Unrelated rows cannot be rewritten.

Retired now: the read-only Goal-selection script's stale direct live proposal dispatch, which
could not provide canonical writable preview. It remains a zero-contact preparation tool and
fails `--live` before database access. Current native author/correction production paths use staging.

Deliberately retained: historical singular `goal_append` feedback decoding, prior saved atomic
contracts, test-only historical codec adapters, immutable failed bundles, completed receipts,
migrations and the existing outer bounded exceptional recovery path. That outer path remains
necessary for changed context and substantive independent-review feedback; it is not the routine
mechanical author retry. No second identity, State, Goal, capability, execution or Learning system
is introduced. No schema/migration, public capability/Request contract, frontend, company binding,
runtime selection or default allowance is changed.

Compatibility owner: native provider/application maintainer. Remove the historical decoders only
after every retained saved-command dependency is inventoried and its native restart/replay gate
proves the codec unnecessary. Do not rewrite old receipts to remove that evidence. The retained
compatibility cleanup and the existing stopped-run handoff are recorded in `docs/learnings/todo.md`.

## Remaining gates

The source repair does not restart the frozen Alpen attempt, reinterpret its saved v7 proposal,
increase its exhausted allowance or clear its maintenance hold. The existing main-run operator
must arrange an explicit versioned saved-contract/allowance handoff before inference. The current
v8 selection remains exact; these source changes are not deployed into its immutable closure.

Real-model semantic quality, autonomous completion on new Alpen batches, the actual first
scientific Learning/capability publication, repair incidence, latency/cost and sustained production
operation remain unverified. Native scripted publication and replay qualify the demonstrated
mechanics, not those later outcomes. No claim of universally repair-free generation is made.

## Records

`docs/learnings/current.md` and `journey.md` record the implemented position and dated proof.
`learnings.md` records the reusable cross-layer staging/budget lesson. `decisions.md` records the
chosen canonical preview, source scope and honest stage accounting. `todo.md` records the exact
historical-codec removal owner/gate and preserves the existing stopped-run handoff. Earlier
investigation entries and other-chat committed identity records remain intact. The repair plan
is retained as the original ordered gate specification; this report is the implementation result.
