# Score once, reuse the raw view, remove a discarded history read

Implemented the smallest first read-work simplification in three existing source files. No new
cache, invalidation mechanism, persistence layer, feature flag, migration or provider is added.
The same real Alpen read/stage trajectory improves106.422→90.607 seconds (14.86%) with all43
parity checks exact. This remains above45 seconds and excludes actual Alpen publication/inference.

## Requirement and changed paths

The user chose fewer passes through the existing pipeline, then authorized parallel work. The
[plan](../plans/assimilation-read-work-simplification-20261028.md) preserves exact source/State/Goal
meaning, current rights, correction, atomic publication and durable replay. Existing Alpen runs
remain paused; company APIs/model transports, frozen candidates and original budgets/data stay
unchanged. Later dense lexical ranking and global freshness algorithms are outside this first step.

1. `semantic_loop/state_entry_routing.py` separates the existing scorer from its existing packer.
   Baseline and retained-entry allocations consume one operation-local score value. Tokenization,
   support sets, semantic positions and pathway ranks no longer repeat for a different budget.
   Public `route_active_state_entries` keeps the same signature, validation and complete receipts.
2. `semantic_loop/runtime.py` computes one full authorized State projection within an
   `_identity_turn` call and passes it forward through retention bookkeeping. It uses one score
   for baseline/retained packing. This view never crosses a source, rights, metadata, snapshot,
   transaction or native-operation boundary; existing preparation checks still govern those.
3. `semantic_loop/object_states.py::load_history` removes v2 current-head entry hydration that
   was immediately discarded. The same `_state_record` integrity envelope, current version/effect
   check and legacy source visibility remain. Returned historical candidates still authorize
   their bounded union once, with the same time/order/visibility rules. Empty history needs no
   entry hydration.

The private scored value is a local function result, not a keyed cache. The public routing wrapper
and ordinary preparation remain the only active paths; there is no transitional alternative to
retire. The actual writer and current-read freshness algorithm are unchanged.

## Why raw projection matters

Retention changes only which already shown entry handles remain addressable. The packer credits
retained entries outside the normal baseline by exactly their count/character cost, so retaining
the just-shown entries cannot grow the selected set. Router receipt ordering/reasons may change;
the model view instead renders that set in the unchanged canonical target/entry order.

Independent review caught a necessary qualification: a pending repair compacts its returned
owners/history. Reusing that compacted output would drop a frozen sibling's original Evidence
needed for diagnostic attribution. The implementation prepares the full raw projection before
the rendering loop and preserves it for each render. A new test compares the complete request
and repair turn with the original loop and demonstrates the incorrect compacted handoff loses
the diagnostic original. The optimization is local, with no cross-operation authority reuse.

## Executed proof

- Public router: all25 focused tests pass. The previous16 semantic tests remain; new tests count
  actual tokenization/rank fusion, repack several budgets without rescoring, retain correction
  requirements, reject invalid scope and complete an explicit corrected pack. A128-case regression
  checks retention selection sets. An additional2,000 generated cases matched the frozen router's
  complete JSON and selection-set fixed point during development.
- Runtime/authority/history:69 unique affected nodes pass across prepared identity, shared reuse,
  created identity, scope extension, native recovery, repair projection, pure routing and history.
  They cover successful corrections/publication/replay plus fresh metadata, source revocation and
  restoration, same-count changes, stale snapshots, rollback, bounded history and corrupt-head
  rejection/restoration.
- Final retention/selective-read/semantic-discovery checks add24 passing nodes after integration.
  Alongside the69 affected nodes and8 native nodes,101 unique affected tests pass with no
  unresolved failures/errors/skips. Failed stale-witness receipts remain preserved.
- Actual native gate: all8 modes/mutations pass, with real provider/MCP/batch machinery and recorded
  model choices. Normal30-source/3,121-entry operation publishes and cold-replays in14.501 seconds
  with4,824 SQL. Each identity turn has one primary scoring pass. This is a synthetic provider-free
  result, not a real-Alpen or live-model timing claim.
- Failure sensitivity: disabling advancement still publishes/replays but the existing work gate
  rejects it. Repeating equivalent pure scoring also publishes/replays and the strengthened gate
  rejects its two primary scores. A successful outcome alone cannot hide repeated work.
- Three changed source files pass mypy; architecture/contracts pass. Whole-runtime Ruff reports
  the exact same8 pre-existing diagnostics as the retained frozen baseline, with zero introduced
  diagnostics. Other changed source/test files pass scoped Ruff. No unrelated lint repair occurs.

The first69-node run exposed two stale witnesses. One still required the removed writer rehearsal
before publication; it now requires exactly one publication and zero rehydration, retaining State/
Goal row and model-free replay assertions. The created-identity test moves its observation hook
from the public router to actual scoring and retains every new-metadata/relevance/fresh-result
comparison. Both corrected nodes pass; old files/failures and explicit mappings remain as evidence.

All41 prior consolidation guarantees and meaningful assertions are retained or explicitly mapped
to their stronger current equivalent. One42nd obligation protects single scoring, bounded history
reads and repair diagnostic evidence. Existing incoming-path dispositions are unchanged. The
current single-admission Make gate includes these concrete tests; no coverage is deleted to pass.

## Actual-data comparison

Fresh processes run the same recorded native trajectory sequentially on the stopped source.
Both use the frozen native batch-member order and exact recorded snapshot, with startup cProfile
disabled. The before process imports the retained714-file candidate; after imports current source.
The helper and all imported source files are fingerprinted before/after, and the three changed
source files plus helpers are retained as a compact delta rather than another complete runtime.

| Same recorded read/stage operation | Before | After |
| --- | ---: | ---: |
| Measured operation |106.422s|90.607s|
| Scoring passes |24|10|
| Candidate/signal pairs |2,887,547|1,131,667|
| Tokenized text characters |56,400,478|23,589,981|
| SQL executions |6,512|6,314|
| Connections |613|613|

All43 exact checks pass: the183004-byte initial prompt plus arguments, native wire references
and structured results for each of14 accepted tool calls. Both drafts settle. There are zero
model/company calls and no canonical writer invocation. This removes15.816 seconds (14.86%)
from that read/stage operation without changing what the model would receive or its recorded
decisions. It is not a measurement of complete real-model non-LLM work or actual Alpen commit.

The local benefit is larger than the total-operation benefit: startup identity-turn projection
falls2.977→0.640s, first lookup projection3.986→1.136s and second Search projection3.900→0.845s.
Dense lexical State discovery and repeated history/global freshness work remain expensive:
after-change initial State reading still takes15.992s, and history selection on the first lookup
still takes3.469s. Those unchanged costs explain why this minimal first step does not reach45s.
No inference cost/quality or physical lower-bound claim is made from one recorded trajectory.

See [all exact parity checks](../../artifacts/assimilation-read-work-simplification-20261028/runs/candidate-01/comparison.json)
and [combined proof](../../artifacts/assimilation-read-work-simplification-20261028/proof-summary.json).

## Lifecycle, custody and remaining limits

Added private pure helper/value definitions, primitive-work/fixed-point/repair regression checks,
one consolidation obligation, compact proof scripts/receipts and this plan/report. Modified only
the three source paths above plus affected tests, Make/consolidation wiring and meaningful records.
Removed duplicate scoring passes, repeated retention projection and discarded v2 head hydration.
Preserved all existing authority, writers, history formats, cold replay and failed evidence.

No schema, migration, contract snapshot, dependency, configuration, frontend, public API, background
job, compatibility path or independent database copy changes. Synthetic test fixtures use their
existing exact-owned-database cleanup; original Alpen data is never their target. Current/Journey/
Learning records are updated. Fresh protection checks preserve25 stopped-source table scopes,
3,370 older frozen files,714 candidate runtime files,742 compact artifacts (including saved usage/
allowance receipts) and14 original accounting files:4,126 unique files after overlap. The final
catalog contains no `fyralis_test_` fixture databases. No new full database copy needs retirement.
This is an internal exact-output computational change,
not a new product policy; Decisions need no new entry. No explicit future-work deferral is accepted,
so TODO remains unchanged.

The complete real-Alpen non-LLM45-second target and live-model quality are not established by these
component/synthetic checks. Further performance work must follow the measured remaining cost;
no new cache layer or semantic-output reduction is justified merely to claim a number.

Public receipts are in
[`artifacts/assimilation-read-work-simplification-20261028`](../../artifacts/assimilation-read-work-simplification-20261028/).
