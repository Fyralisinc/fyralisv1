# Goal callback/source repair — 2026-10-30

Implemented on the existing consolidated branch, preserving concurrent work. The existing
capability authorization memo now covers complete synchronous Goal read segments. Source lookup
selects identity candidates before applying full permissions, returns already-authorized IDs,
and resolves saved pages once per exact locator per fresh batch. No new cache framework, registry,
service, public contract, schema, migration, index, model allowance or company integration.

## Requirement → affected paths → change

**Requirement:** preserve the complete observed input closure, including uncited observations,
while avoiding repeated historical acquisition inside one unchanged host operation. Current
permissions, Goal/State/related-Goal/version/coverage/inquiry checks remain. A model wait, canonical
save or failed tentative boundary must not carry an authorization grant into later work.

| Existing owner | Change | Checks retained |
| --- | --- | --- |
| `QuestionAnsweringService.authorization_boundary` | Small adapter to the existing capability reader boundary; no new memo/store. | Existing nested-failure clearing, fresh next operation and optional-reader behavior. |
| `answer_steps` release tail; `reauthorize` | Group release/complete-receipt authorization in one synchronous scope after the model outcome. | Principal, receipt/digest, full uncited input, source descriptors, Goal history/names/warnings and current coverage. |
| `GoalNextService.prepare` | Group current Gap verification before snapshot freezing; group catalog/source reads separately. | End the scope before snapshot registration; preserve expected Goal/Gap, standing, authority and fresh preparation. |
| `compute_steps` | Separate scopes on each side of the model yield. Return the already-validated Goal from `reauthorize` instead of reading the Gap again. | No memo at the yield; fresh post-model Goal/Gap/State/related-Goal/inquiry checks. |
| `GoalNextService.read` | Share unchanged provenance across its nested current reads; historical fallback uses a separate cleared scope. | Standalone fresh authority, full historical custody and currentness/State/change checks. |
| `_exact_source_reads` | MATERIALIZED locator/alias/document identity candidates before full visibility/type predicates. | Permissions before ambiguity/exposure, independent source instances, bare-key ambiguity, citing-content Search, document/section/revision/entitlement/comment semantics. |
| `_resolve_source_read` | Use the ordered canonical IDs the exact resolver already authorized. | Same source-scope digest, ordered/deduplicated full membership; no second hash-to-ID corpus scan. |
| `reauthorize_source_pages`; Learning source authorization | Resolve each exact locator once in a fresh local batch, then check every saved slice and full page comparison. | Snapshot, total membership, page order/offset/body metadata, complete reads and current withdrawal detection. |

`GoalReasoningSession.accept`, canonical Gap/Next writers, version fences and atomic saves retain
their owners. No boundary surrounds a whole conversation, model wait or writer. The mandatory
**post-save public read remains**: a test withdraws support after `finish` commits and proves that
read must reject. Returning a pre-save result instead would lose that check, so it was not done.

Source batches group exact locator spellings. Different aliases can still resolve independently.
Cheap candidate metadata scans remain; expensive document permission work is limited to matching
candidates. An index/migration was unnecessary for the evidenced improvement on unchanged data.

## Native execution proof

The new named gate is `make test-goal-callback-source-work`. Its executed proof is split into the
12-case core Make invocation (`final-gate.log`,55.65s) and the added existing combined-MCP target's
two variants (`mcp-gate.xml`,24.71s), rather than claiming a single14-case Make run. The static
gate passes before both affected partitions; final current-worktree status is recorded below.
Matching component source tests and earlier native results are retained, not
summed into an inflated distinct-test total.

- **Two persisted Learning cycles:** the second has its actual earlier capability and Goal
  feedback pointing specifically to the first completed Learning run. Both read a shared
  two-page original and publish through the existing writers.
- **Correction and publication:** each native Goal flow receives an intentionally unissued
  citation, returns real correction feedback, accepts the explicit corrected response and
  publishes Gap/Next. The separate actual MCP/SDK combined flow proves registered-tool reads,
  correction, capability/Learning/Gap/immediate Next and cold recovery, including withdrawal/
  restoration. No paid provider transport is launched.
- **Work bound:** completed Next read checks exactly two unique publication bases and two source
  scopes (one at each pinned snapshot). Disabling the new boundary still returns the same good
  answer but performs six basis checks and trips the bound. The fixture fails on repeated work,
  not just output mismatch or rejected publication.
- **Fresh authority:** no memo at the model yield or actual canonical `finish`; withdrawal during
  the model wait rejects, restoration completes the same saved computation. Withdrawal after
  save rejects fresh readback; restoring it recovers the completed Next without inference.
  An observed source absent from Goal citations also blocks later public reads when withdrawn.
- **Source scope and knowledge:** candidate-only SQL visibility, no reverse-handle discovery,
  full25-record membership, unchanged page bodies, hidden-source ambiguity, alias/block/section,
  revision and entitlement controls pass. Revoke→reject→restore→same-page success is explicit.
- **Conflicts, rollback and recovery:** retained current/historical fallback, stale Goal/Gap and
  cross-principal controls, same-text/new-assessment staleness, native capability withdrawal/
  atomic rollback, tentative memo clearing and interrupted Next-journal recovery pass.
- **Fresh-process cold replay:** both completed Learning passes and Next match exactly;143 table
  scopes unchanged,912 read/control SQL, two required frontier row locks, zero providers/writes.
  This uses the existing ReplayCursor contract, which permits locks but rejects SQL writes;
  synthetic cold replay is not presented as a server READ ONLY transaction. All retained-head
  performance/preservation probes are server READ ONLY.

Additional executed source suite:24 cases, including unchanged native source-identity correction/
publication/cold assertions. The two new Goal-boundary cases and three affected earlier release/
revocation/journal cases pass. These overlap the named gate. Scoped Ruff and mypy over the four
modified runtime modules pass. Two focused preservation-checker mutation tests pass. No unrelated
frontend, broad paid qualification or whole repository suite is claimed.

## Saved-data performance and exact parity

Serially profile the same retained head/OID604097669 with server-enforced read-only connections,
write-rejecting native cursors and forbidden providers/subprocesses. Baseline uses frozen04;
candidate imports current source. Runtime hashes are stable during profiles. Both Next read and
full pre/post-model computation return the exact saved native result/receipt digests.

| Native read-side operation | Baseline | Candidate | SQL before → after |
| --- | ---: | ---: | ---: |
| One feedback authorization |9.674s|3.747s|1,273→1,240|
| Completed Next read |29.230s|6.073s|4,152→1,587|
| Next computation, both sides of saved model yield |56.437s|10.470s|8,359→3,034|
| Computation before model yield |28.012s|4.605s|included above|
| Computation after saved answer |28.425s|5.865s|included above|

A completed Next read now traverses four unique existing Alpen publication bases and resolves
five actual source scopes once, versus12 bases/27 resolutions before. The synthetic two-cycle
fixture has two bases/two snapshot-scoped resolutions; these are different workloads.

The five real locator SQL plans fall from545–682ms to7–134ms. Candidate metadata may still scan
26,351 rows, but its materialized result has1 or7 rows before document visibility is checked.
Body/page scope, ordered IDs and final native outputs remain exact. Source-page checks fall from
nine resolutions to five per feedback boundary; returning authorized IDs removes the redundant
reverse-handle pass.

These are provider-free **read-side components**, not a live116s/76s callback replay. They exclude
canonical Gap watch/change routing/save and do not prove the complete operation under45s. Tiny
fixture timings are not used as scale proof. Existing-data native profiles establish the actual
improvement above without modifying Alpen or paying for another run.

## Failures found and corrections preserved

1. Eagerly rebuilding every saved page after membership withdrawal could reach a stale later
   offset before the earlier page's changed total was rejected. The batch now yields pages to
   the existing comparison one at a time, rejecting the first changed page with the ordinary
   SemanticRunConflict feedback. Revoke/restore success is tested.
2. The old native-effect fixture submitted authored `capability_review.disposition=published`
   after an acknowledged write, although the current wire offers retained/not_supported. Only
   its serializer is corrected: omit that redundant authored receipt when capability_writes is
   already bound by the host. The canonical persisted receipt and every named source-identity
   assertion remain; the original failure/schema evidence is saved.
3. One separate existing maintenance test still expects an old citation-repair feedback code
   although its Next publishes successfully. It fails identically when all six changed Goal/QA
   methods are replaced by the exact frozen04 originals. The test is left unchanged and the
   baseline failure is retained. It is not part of a claimed all-suite pass. New native and MCP
   tests inject a real unissued citation and prove explicit correction instead.

## Consolidation and incoming work

Added a non-removable `goal-callback-and-source-work` obligation with full named test/setup/input
fingerprints and a same-answer work-failure counterfactual. All57 requirements present before this
change are retained. A separate chat concurrently adds selective State→original reads and its own
obligation; that work is preserved too, not attributed to this repair.

The static checker correctly notices changed full-file runtime inputs. Record explicit mappings
for the four modified owners and the native-effect helper; preserve all existing named assertion
bodies. Later incoming provider changes are compared to exact prior saved bytes: Goal/combined
Learning/MCP registration ASTs are unchanged, and the new EvidenceNavigation branch is conditional.
Both tested combined-MCP variants pass. A later recheck catches independent State-originals
provider/test edits in progress; they are preserved and their drift is recorded, not repinned by
this repair. The owner's subsequent record updates land before final closeout: the final global
static snapshot has zero errors, and our own obligation remains intact. The latest CLI change is
one State-original continuation instruction; Goal/combined Learning/MCP ASTs remain identical to
the prior runtime. This does not transfer execution qualification to that independent feature.
See concurrent-drift-observation.json and final-consolidation-check.json. No directory restoration,
blind hash refresh or deletion of failed evidence occurs. The independent State-original feature's broader qualification belongs
to its owner. See `runtime-input-review.json` and `incoming-provider-review.json`.

## Preservation, lifecycle and limits

No Alpen copy, migration, data writer, paid/model/company API/embedding call, worker/scheduler,
allowance increase or pause change. The retained head stays stopped at128/seven capability
versions; original source stays64. All143 retained-head table fingerprints are byte-equivalent
before/after, and15,702 protected frozen/accounting/pause/evidence files retain their hashes.
Original frozen runtimes and the unknown-usage hold are not edited or reset.

Only empty isolated synthetic fixture databases accept native writes. Existing fixtures check
exact OID/no clients before dropping, without force. Compact proof/failure receipts remain; final
recorded-target absence and current free-space checks are in `retirement-final.json`. The existing
Alpen head remains for its declared sequential pilot/diagnosis consumer; no new company copy or
backup is retained.

Removed now: repeated full provenance checks inside unchanged reader segments, one redundant
pre-model Gap read, per-page source membership discovery within a batch, and already-authorized
ID reverse lookup. Preserved deliberately: fresh model/write/post-save boundaries, complete
uncited authority, canonical admission/rollback/replay, public read freshness and all immutable
historical evidence. No dual architecture, compatibility flag or new cleanup service remains.

Current/Journey/Learnings and a material ownership decision are updated. TODO is unchanged because
the larger conversation split and live/production qualification remain pending; this repair does
not complete those broader tasks.

Unproved: real-model semantic quality or repair incidence, full live callback/complete45s timing,
exact Gap atomic routing/save cost, terminal2M accounting and production scheduling/reliability.
No paid rerun or continuation is authorized by these provider-free results.
