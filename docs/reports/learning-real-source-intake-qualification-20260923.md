# Real-source early-checkpoint audit and intake qualification — 2026-09-23

## Result

No retained completed real-company checkpoint met the intended two-wave Learning test's time boundary. A separate intake qualification using the same 13 early Alpen sources stopped during its first three-record native Assimilation call when the Codex CLI stream disconnected. It produced no completed batch or observed State. **No Learning call was made**, and no conclusion about autonomous insight or incremental Learning value follows from this attempt.

## Read-only checkpoint audit

The prior September 20 real-company discovery test preserved wave-one readbacks, but its single retained database later received wave-two Evidence. Eight early records had also missed intended admission. The saved exports are observations of an earlier state, not a complete live database on which current native Learning can run with future Evidence physically absent. The v114 Alpen qualification and continuation databases imported the full source prefix before processing; a date-filtered view of those databases would not be the frozen, physically separated wave-one condition. The newer September 23 test database contains exactly 13 early Evidence records and no later records, but its first Assimilation batch was unfinished after timeout. None was promoted to a valid early Learning checkpoint.

This audit is limited to the identified retained trial databases and receipt directories. It does not assert that no other company archive or backup exists anywhere.

## Separate intake attempt

The [protocol](../plans/fyralis-v1-learning-real-source-intake-qualification-20260923.md) reused the exact hashed 13-record early slice and frozen current runtime from the stopped two-wave test. It specified four ordinal chunks (3, 3, 3, 4), at most one 600-second provider call per chunk, and a stop on transport or recording failure. The new isolated database `fyralis_learning_intake_20260923_02` imported only those 13 original Evidence records. Preparation verified zero State and absence of later Evidence. It changed neither product code nor model instructions.

The first call submitted source ordinals 1–3. Its actual prompt was 54,590 bytes. The event journal contains 153 external events and 12 native MCP calls: three Object lookups, six identity-decision calls, two Searches and one investigation lookup. Three identity decisions were accepted and three rejected; the model had progressed through repair and Search. At 408.6 seconds the CLI emitted `turn.failed` with `stream disconnected before completion: Transport error: network error: error decoding response body`. The process exited with status 1 after 409.73 seconds. The provider result was not admitted, and the reported model token usage is unknown, not zero.

Database readback still showed 13 Evidence records, zero observed State and zero investigations. No completed Assimilation outcome or Learning pass exists. Chunks 2–4 were not run. There was no retry, source substitution, prompt tweak or batch-size tuning after the stream failure. The earlier seven-record timeout and this three-record transport failure are preserved as distinct incidents; neither identifies a Learning reasoning defect.

## Disposition

The intended real-company two-wave value test still lacks a valid early checkpoint. The immediate blocker is reliable completion of ordinary source intake on this slice. Identity repairs occurred, but the terminal failure in the second attempt is explicitly a transport disconnect; do not attribute it solely to identity rules or source count. The correct next operational step is a bounded transport/intake diagnosis or a demonstrably complete, time-correct source checkpoint. Do not claim that a post hoc State export, a contaminated final database, or a leading downstream answer tests autonomous Learning.

Private evidence bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-value-intake-20260923-02/`. Inspect `selection.json`, `freeze.json`, `prepare-result.json`, `wave1-assim1-call-1-request.json`, `wave1-assim1-call-1-process.json`, `wave1-assim1-events.jsonl`, `wave1-assim1-failure.json` and `usage.json`. The exact journal SHA-256 is `6463365d4dd5272e88f7d860a1380dc60bce64b5ba9d390743807d5a86c3ca27`; source selection SHA-256 is `38255b9ce65036ec26567577817fd4d110de4cda1d041ae11120e0751fb14e09`.

Added plan/report/private receipts and updated current/journey. Existing failed campaigns and the running Alpen pilot remain untouched. No active runtime, prompt, contract, schema, migration, configuration, test suite or compatibility path changed. The incomplete isolated databases and receipts remain for diagnosis; no historical evidence was deleted or superseded. Decisions/TODO/learnings have no new architecture, explicit deferral or proven reusable causal lesson to record. This qualification is closed at its declared stop.
