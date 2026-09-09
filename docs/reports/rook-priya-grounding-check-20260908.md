# Provider-free grounding check — 2026-09-08

Both a supplied-author binding gap and incomplete repair diagnostics caused the failed live run.
The stored original sources and recorded State calls reproduce the failure in disposable PostgreSQL
fixtures, using real retrieval, parsing, admission and persistence. No runtime/source changes or
live provider/embedding calls. Original run/database remain unchanged.

S104 has native author U05 and an Anchor binding, but no Priya person binding usable by entry
admission. The proposed Recovery offset terminology entry attributes the message to Priya.
The other Anchor addition initially lacked an owner binding. Admission prechecks missing owners
across additions and immediately raises, before language/person checks; consequently the first
repair scope named add_1 but did not report add_2's unauthorized attribution. The repair corrected
add_1 and preserved add_2, as its frozen-neighbor contract required. The remaining person error
then exhausted the single repair allowance. Whole-response atomic admission committed no State.

Two controls pass:
1. Original recorded State proposal plus recorded repair: semantic_repair_exhausted, unauthorized
   person reported on revalidation, zero persisted State.
2. Same two responses, with only Priya attribution replaced by source/author wording in the
   terminology addition in both proposals: completed_with_writes,11 persisted additions.
   The company-rule withdrawal stays explicit. This diagnostic counterfactual is not a proposal to
   remove authors from production State; it isolates the authority issue from engineering content.

Fixture normalizes opaque handles to canonical names and source record IDs, then remaps them to
issued handles. The original independent open_investigation call is preserved in the recorded fixture
but excluded from this State-only test; this is not full-run replay or Learning qualification.
Initial harness mistakes (native item key versus fixture record ID, unconfigured investigation path)
were corrected; intermediate failing outputs retained. Final test receipts are under
artifacts/evaluation/rook-priya-grounding-v1; test and fixture under tests/semantic_loop.

Recommended smallest repair: supply reviewed author bindings where the source establishes them,
and collect independent ADD grounding failures before issuing a repair scope so all invalid additions
are editable on the first repair. Preserve frozen valid neighbors and atomic writes; do not merely
increase repair attempts. Those runtime/fixture changes are not implemented by this diagnostic task.

Lifecycle: added two diagnostic tests, normalized recorded fixture and report/receipts; updated
journey and TODO. No runtime/contract/schema/migration/config changes, no cleanup, no new design
decision. Existing learnings cover binding completeness and sequential diagnostics.
