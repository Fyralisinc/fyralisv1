# Rook bounded demo completion — 2026-09-09

The supplied-identity run completed all 78 records through July 17 and all 13 checkpoint questions. The final cursor is operation20, next ordinal79. The driver completion receipt reports completed=true with no terminal failure. The cursor's completed_at remains null; operation completion and the receipt establish this bounded driver completion.

## Verified results

- 20 scheduled operations completed: seven ingestion checkpoints and 13 questions. All 13 question replays were call-free.
- Supplemental SEARCH01 completed one actual Evidence Search in two model calls, cited Replay recipe r3, and replayed without additional model or embedding calls.
- Total 82 recorded model-budget attempts: 81 external attempts plus one retained live-response replay. Total143 embedding attempts. Limits128/256 were respected.
- Learning outcomes:18 investigations,3 no-candidate outcomes,1 explicitly rejected new hypothesis. This run did not establish a successfully published learned belief.
- All34 original source artifact files still match their recorded SHA256 digests. Failed runs, attempts and database dumps are preserved.

## Failures and recovery

A clause-initial capitalization mismatch was fixed in Learning quote validation. A saved actual live response was revalidated against its exact original request, preserving its original bytes and accounting for the zero-external-call replay separately. One new Learning hypothesis repeatedly omitted required structured support; a demo-only wrapper recorded admission_rejected and published no unsupported conclusion. The July15 seven-record batch exhausted repair after an unresolved pronoun and then an unauthorized person attribution; an audited workflow retry succeeded without changing admission rules. Original failed attempt records remain intact.

## Proof boundaries

Completion is not a semantic-quality pass. The full answer-by-answer and State-evolution review is still outstanding. The13 standard questions used no Search. SEARCH01 did use Search, but its cited handle was already present in the initial prompt, so this does not prove that the answer depended on previously undiscovered Evidence. This was supplied-identity assimilation in variable batches, not automatic identity resolution or a complete two-month run. The recovery wrapper is demo-only and is not evidence of product-wide fault containment.

## Artifacts

Run directory: artifacts/evaluation/rook-v4-format-recovery-v1/live-1713e4281201

Final Search artifacts: search-check-answer.json, search-check-usage.json, search-check-checkpoint.dump. Standard QA outputs are in operation-*.json. Recovery provenance is in format-recovery-provenance.json and batch-retry-67bd3867-v1.json. No schemas, migrations, fixture identities, or source evidence were changed during monitoring. Nothing was deleted.
