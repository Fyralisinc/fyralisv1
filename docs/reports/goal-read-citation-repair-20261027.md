# Goal original reads and canonical citations — 2026-10-27

Implemented on `codex/alpen-harness-live-loop-20261024` in the requests-harness-integration checkout,
base HEAD `3bdd37ceb5c26fdd11249e066818440daf4e87d3`. Existing dirty work is preserved; no commit,
branch change, runtime promotion or campaign resumption. This is provider-free qualification.

## Requirement and cause

An explicitly read, currently authorized issued Goal original must be citable with the same handle
through the canonical Goal writer, without Search. Recovery must preserve membership and recheck
current authority. Reading must not infer a participant, approve semantics, consume another trigger,
change an unselected sibling or increase an allowance.

The earlier audit reproduced all four generic Goal rejections using saved live receipts: their
only missing references were originals the model had already read. The reader returned text but
never acquired those sources into canonical request.evidence; Goal parsing correctly refused them.
The previous reader gate preloaded citation membership through a lookup fake and replaced canonical
admission with a recording lambda, so it did not test this boundary.

## Smallest shared repair and lifecycle

- Modified `_BatchSession.read_evidence_contents`: authorize an already issued reference, hydrate
  the frozen original, resolve its canonical membership through existing exposure, and acquire it
  into the existing additive-read context. Current reads, prepared-context advancement and recovery
  use the same membership. Sources already in canonical context are reauthorized without another
  acquisition/preparation.
- Extracted `_acquire_read_evidence` from the existing section-read implementation. Both section
  and original reads now share transactional recovery and Python-cache rollback. Retained historical
  `document_read_evidence_ids` / `document_read_evidence_handles` keys; there is no second ledger,
  schema migration, compatibility flag or raw-source cache.
- Connected the same reader to native selected correction, ordinary shared authoring and rebased
  read/recovery. Both selected-path and new-context correction formats restrict reads to affected
  sources and selected existing Goals' basis. Successful reads admit the same reference to the
  existing correction scope; the canonical parser/writer and sibling checks remain authoritative.
- Connected source-enabled independent review and recognized its `current_goals` basis references.
  Preserved its existing 32-call source-enabled surface and two-submission-only surface. No source,
  Search, correction, contact, token, byte or runtime allowance changed.
- Added one complete native-writer witness and gate requirement 25. All previous 24 requirements
  and their witness fingerprints are byte-for-byte unchanged. Updated the former weak selected
  correction test to start without the source and exercise the actual Goal decoder in both formats.
  Existing fake rebased/participation adapters now accept the real reader callback.

Superseded: the text-only read followed by a separate citation catalog, missing correction/recovery
reader wiring, and duplicated section acquisition code. Removed now: that duplicate acquisition
block. Preserved: all original authorization, identity fences, current-context review, independent
semantic judgment, exact writer admission, old records/contracts, failed evidence bundles, budgets
and human pauses. No frontend, provider binding, store, migration, configuration or canonical company
backfill. No temporary architecture or cleanup deferred. Current/Journey, Decision and reusable
Learning records changed; no agreed TODO changed.

## Executed proof

[Scoped execution receipt](../../artifacts/goal-read-citation-repair-20261027/scoped-proof.json),
[log](../../artifacts/goal-read-citation-repair-20261027/scoped-proof.log) and
[JUnit](../../artifacts/goal-read-citation-repair-20261027/scoped-proof.xml): **123 passed in 105.27s**.
The existing autouse live-Codex guard remained enabled. Every model decision was injected through
scripted transport; native MCP, coordinator, Goal decoding, staging and canonical writers were real.

| Requirement | Affected boundaries | Executed successful proof / denial |
| --- | --- | --- |
| Read the missing original and cite the same handle | Session reader, current request, native author, Goal parser/writer | Source absent initially; zero Search rounds; first native stage settles, review and atomic publication succeed |
| Correct with that original | Selected-path and new-context correctors, repair scope, canonical decoder | Both formats acquire an initially absent basis; real parser accepts it; native selected append publishes |
| Preserve useful knowledge | Correction scope, State and Goal writers, outbox | Attempted sibling rewrite rejected then explicitly restored; unknown compatibility/capacity State retained; both old Goal versions and untouched sibling remain; only trigger route publishes |
| Review original pursuit meaning | Existing source-enabled independent review | Reviewer reads old Goal basis with zero Search rounds, submits a quoted gap, correction and fresh review complete |
| Failed acquisition is atomic | Shared acquisition transaction and Python session | Injected preparation failure retains no acquired membership; subsequent explicit read and full publication succeed |
| Recover without relying on prior process state | Durable acquisition ledger, draft checkpoint, fresh app/provider | Interrupt after original acquisition or settled draft; reconstruct app/provider, rehydrate, read/revalidate saved candidate, publish and replay |
| Saved membership is not permission | Current document entitlement/snapshot | Revocation before cold recovery prevents provider dispatch and leaves all new canonical writes unpublished |
| Published replay is idempotent | Fresh app, batch receipt, Goal versions | Forbidden provider callbacks; replay completes without another provider call or Goal version |
| Prevent consolidation of a reader-only substitute | Existing manifest/checker/Makefile | New complete witness/setup/provider guard pinned; dropping the original-read call still fails after a fingerprint refresh |

Adjacent changed-boundary checks cover ordinary/rebased recovery, section continuation, source
navigation, original-delivery prerequisites, prior Goal/history lookup reads, rollback staging
composition, native draft compatibility and participation acquisition. No unrelated frontend work
or broad application suites were run.

Scoped Ruff and mypy pass; the 25-requirement consolidation check passes. Broader checks are **not
all green**: architecture reports 115 existing violations. A read-only before-source comparison
confirms the identical 115 path/message violations and no additions from this repair. The public
schema snapshot also differs for 37 existing contracts; no exported contract model or snapshot was
edited here (including unchanged semantic contract source bytes). These unrelated issues were
recorded rather than silently regenerated or expanded into this repair. See
[architecture comparison](../../artifacts/goal-read-citation-repair-20261027/architecture-comparison.json)
and [contract drift](../../artifacts/goal-read-citation-repair-20261027/contract-drift.json).

## Preservation and retirement

[Preservation receipt](../../artifacts/goal-read-citation-repair-20261027/preservation-after.json):
all six frozen snapshots and 4,366 protected runtime/control files match the task-start hashes.
Original Alpen's 22 tables, three review tables, 10,071 run files and 14 accounting controls match
both historical and fresh before/after read-only checks. The failed review and pending pointers
remain intact. The paused qualification's 25 table digests match before/after. Exact original and
paused database OIDs remain 564737031, 569990264 and 572062845. Company APIs and embeddings were not
called; original/paused databases had no writer opened by this task. No allowances were reopened,
charged, topped up or changed.

No full company database copies were created. Every synthetic test fixture checks its exact owned
OID and zero clients, uses ordinary DROP and verifies final absence. Final catalog contains no
`fyralis_test_*` databases. Available filesystem space at closeout: 23,225,790,464 bytes. Historical
failure bundles, compact receipts and protected companies remain available.

## Remaining limits

This proves the repaired interaction through actual native boundaries with scripted choices. It
does not establish a lower fresh-model repair rate, exhaustive participant discovery, Alpen-scale
latency or production reliability. Batch 1240 was not rerun with a model or published into Alpen;
Alpen remains paused at its prior progress. Canonical decoding still rejects genuinely unissued
references. The existing broader architecture/schema-snapshot backlog remains outside this change.
