# Saved Goal assessment readability repair — 2026-10-31

The saved Goal bug is fixed at the existing read owner. Processing/inquiry changes trigger complete
historical reauthorization for every assessment, then return its unchanged content as **stale**.
Supporting questions or replies are no longer an eligibility requirement. Actual source/identity/
Goal authorization failure still makes the content unavailable. Strict current Question release,
publication and fresh Next admission remain unchanged.

Stayed on `codex/fyralis-consolidated-20261030`; no branch/merge/commit or company copy. This task
changed no Learning implementation, used no LLM reviewer/provider, and started no Alpen batch.
The original Alpen progress record is byte-identical. Concurrent source work is preserved.

## Requirement → affected paths → executed proof

| Requirement | Existing owner / consumer | Proof |
| --- | --- | --- |
| New processing information must not erase authorized saved context | Question coverage → GoalGapService._get → Product Goal focus/cards/history | Six original synthetic Goals: original reader returns unavailable; repaired reader returns stale on the same persisted records. Exact assessment ID, text, answer, brief, conditions and assessment time preserved |
| No disclosure without full current authority | Existing reauthorize(...require_current_coverage=False), Goal authorization and source/input closure | Native uncited-input withdrawal hides the entire assessment/history; restoration recovers the exact stale view with zero authoring. Existing private input/document, inquiry and feedback controls pass |
| Historical content must not grant current execution | GoalNext prepare/read/accept guards; product focus latest_next | Stale assessment rejects Next preparation with needs_gap_refresh; product projections do not expose a current Next. Existing stale/cross-principal acceptance and private-uncited replay controls pass |
| Correction must complete the intended interaction | Native Gap refresh → Question/Search/release/store → fresh GoalNext preparation | Explicit reassessment completes with a new assessment ID/current view and successful Next preparation. Existing corrected certificate State flow refreshes its condition from satisfied to unsatisfied while retaining historical text |
| Saved recovery must survive a process boundary | Existing immutable GoalGapStore/Question receipt readers | Fresh process services use server-enforced READ ONLY for both old and fixed reader comparison and history; no author/provider invoked |

Issuance/storage/decoding stay with the existing Question receipts and GoalGapStore. Current reads,
history, ProductGoal focus/cards/Home/review, selected-Goal Ask orientation and GoalNext all share
the existing GoalGapService owner. No alternate reader, release approval, background refresh or
projection of stale content as current was added. Personal Home still requires current assessed
involvement; this fix does not invent personal priorities or change relevance policy.

## Minimal implementation and incoming behavior

Only this task's production change is `GoalGapService._get`: merge the two existing currentness
exception handlers; delete the inquiry/reply eligibility branch and its unnecessary reads. Retain
the full historical authorization call, stale marker and outer unavailable-on-failure path. Do not
catch an authorization failure as success or modify Question's strict release semantics.

Retire the strict XFAIL on the previously failing diagnostic and retain/extend its assertion with
uncited withdrawal/restoration and explicit refresh success. Three existing synthetic-product
assertions and one corrected-State interaction previously expected unavailable solely from new
processing; they now expect stale/retained payload. All source withdrawal controls and actual
fresh reassessment assertions remain. No guarantee/assertion target was removed. Existing
consolidation manifest does not pin these changed targets; its obligations are preserved.

During this task another chat independently changed the earlier prior-source collection inside
the same `goal_gaps.py` file, plus Learning/provider/retrieval/inquiry code. That separate change is
preserved and is not claimed as this repair. The captured before-reader is the exact initial file
hash; comparison swaps only its `_get` method in memory, without restoring source files.

No schema/migration, wire/public contract shape, configuration, dependency, worker, UI or stored
assessment migration. No temporary flag, compatibility architecture, new cache or truth store.
Removed now: the conditional historical-read restriction and the diagnostic expected failure.
Preserved: original failures/receipts, strict writer/currentness/authority gates, existing history
and all concurrent work. No cleanup was deferred.

## Same-data proof and its limits

The prior disposable database had already been retired under the retention rule. Rebuilt one
empty synthetic fixture using the same existing authored scene; verified exact original source
text, source IDs, Goal IDs, People and project IDs against preserved prior metadata. No company
data or database clone. Repeated the same native explicit F-77 hold decision and the same human
Goal declaration through the session/CSRF product boundary.

On that single database, the exact original `_get` returns unavailable for all six Goals; the
repaired `_get` returns stale and preserves each exact saved payload. The product focus HTTP
adapter returns 200/stale for all six and no current Next. Cold read services enforce READ ONLY.
New fixture assessment/run identities differ from the retired prior database; this is exact
input parity plus a same-database before/after comparison, not reopening a deleted database or
claiming byte-identical regenerated run receipts.

Across proof writes and old/new reads, full-row digests remain equal for Goal assessments,
Learning passes/jobs, capability versions/publications, Work and actions. Only the explicit human
choice/declaration and their ordinary custody/route records change. The owned host's Work polling
stays paused; serving runtimes have no Learning loop/worker; outbound guard records zero external
attempts and physical provider calls. Authored fixture setup is not Learning or live-model proof.

One proof-script check initially assumed the newest history row came first under equal frozen
timestamps. It was corrected to require exact assessment membership; ordering is not part of this
repair. Native command replay preserved the original decision/declaration without duplicate effects.

The loaded host correctly blocks writes after concurrent candidate-source drift. The comparison
therefore uses separately composed current native services and their ordinary session/CSRF API,
not a disabled host guard. Browser confirmation was attempted but local browser use is disabled
in Work settings; no browser settings were changed. No new browser or frontend qualification is
claimed. Existing stale rendering/source controls are unchanged.

## Executed checks and remaining qualification limits

- First consolidation check passed before the affected gate. A later check is blocked by
  concurrent Learning/provider/retrieval/inquiry witness/assertion changes, including a missing
  expected assertion in the native Learning source-identity test. This task did not update those
  pins, erase their work or claim a final whole-checkout consolidation pass.
- Core, corrected State, shared inquiry/history, review authorization, cold grounded Gap,
  stale/cross-principal Next, private-uncited Next and product human-feedback cohort:
  **13 passed in 72.45 s**.
- Existing rich-product history authorization and six-Goal late-source reassessment/origin
  preservation checks: **2 passed in 307.79 s**. Their scripted setup and six refreshes are not a
  latency qualification or a fast-path claim. Total relevant executed tests: **15 passed**.
- Original six-case same-data comparison: **6/6 original unavailable → fixed stale**, exact saved
  payloads, source/Goal parity, full protected-row digests unchanged and cold READ ONLY.
- Scoped Ruff/format and one-source mypy pass. Scoped diff/whitespace checks pass.

This proves native custody, correct stale read behavior, full authorization controls and scripted
successful reassessment. No live semantic quality, production readiness, broad failure incidence,
company-scale latency or relevance-selectivity improvement is claimed. Historical readability
does not assert that an older interpretation remains true after a correction.

## Lifecycle and evidence

Owned rebuilt fixture `fyralis_teaching_app_8c89c02a8045`, OID 606970382, was stopped and retired
after compact receipt capture, exact OID/zero-client checks and ordinary DROP/final absence. No
owned database is retained. Free space at retirement was 51,641,110,528 bytes. Retirement receipt
and original Alpen hold hash are in
`artifacts/goal-saved-assessment-repair-20261031/` with the six-case proof. Private source/status/
failed-attempt/script receipts remain under
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/goal-saved-assessment-repair-20261031-01`.

Current/Journey/Decisions/Learnings record the resolved behavior and its proof limits. The earlier
product report and failure artifacts remain historical evidence; no TODO deferral was invented.
