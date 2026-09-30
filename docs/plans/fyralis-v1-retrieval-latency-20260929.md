# Alpen State and Search latency correction

## Evidence and executable gate

Saved batches 109–118 averaged 480.4 seconds. Search and Goal tools repeatedly
reconstructed State. Read-only reconstructions of batches 109 and 116 took
22.5 and 26.9 seconds and executed 8,811 and 10,643 SQL statements. Sixty saved
Search questions also inherited every visible Object (36–87 per question);
their all-Object intersection produced no candidates in all sixty cases.

The core gate is identical State projections on the same saved snapshots,
with fewer SQL statements and less wall time; no model calls are needed.
Search must preserve explicit filters and broad recall while only using
unambiguous names in the question for soft Object guidance. Synthetic retrieval
tests must prove that adding unrelated catalog Objects cannot change that
guidance. Model-answer quality and live batch latency remain separate claims.

## Lifecycle and scope

| Category | Change |
| --- | --- |
| State runtime | Replace per-owner/per-version entry hydration with grouped reads in the existing read transaction; stabilize retained entries by reprojecting one freshly authorized view. Preserve ordering, membership validation, support ancestry, current access checks, snapshot bounds and historical contracts. |
| Provider runtime | Parse Goal tool handles from the last issued view instead of reconstructing company State merely to translate handles. Execution and refreshed delivery still reauthorize. |
| Search compiler | Replace whole-catalog soft Object anchors with question-named unambiguous Objects. Advance the compiler version for new receipts; retain old receipts unchanged. |
| Public contracts / persistence schemas / migrations / configuration | Search snapshot compiler default advances to v8 (public schema snapshot updated); add a service preparation method returning the retained request and turn. No persisted shape changes, migrations, new knobs, caches, indexes, vectors or workers. |
| Tests and proof | Add grouped-read equivalence and query-count controls, catalog-invariance/ambiguity controls, provider refresh controls, and read-only saved-snapshot measurements. |
| Documentation | Update current position, journey, decision and reusable lesson; record measured proof and limits. |
| Removed | Per-owner/per-history duplicate hydration and arbitrary catalog-first Object guidance in the changed paths. |
| Preserved | All existing access/snapshot rules, broad lexical fallback, State graph discovery, late-context review, model/effort settings, historical migrations, failed bundles and receipts. |

Existing frozen v7 requests retain their original compiler behavior through an explicit version dispatch. Owner: Retrieval maintenance. Remove that small branch and v7 support only when no runnable workflow snapshot requires v7; historical receipts stay readable through canonical replay. New snapshots always choose v8. There is no feature flag or cross-call cache. Alpen V30 and its monitor stay paused. The original working checkout
has unrelated changes; implementation uses an isolated checkout at a7bf72cb.

The measured lexical SQL also builds the same text vector twice and materializes full Evidence rows. Test a narrow authorized ID/ordering/vector projection and reuse the vector for ranking, preserving candidate membership and rank. Keep it only if identical-result replay and timing support it.
