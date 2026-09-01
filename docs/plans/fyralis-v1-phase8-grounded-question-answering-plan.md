# Fyralis v1 — Phase 8 Grounded Question Answering Plan

## Objective

Complete the provider-free I9 boundary: the same company question before and after a canonical
correction must return appropriately different, fully cited answers, expose unsettled reconciliation
coverage, and produce no Evidence, Object or Memory writes.

This phase reuses the accepted deterministic Retrieval algebra and Semantic Loop. It does not select
an LLM provider, activate embeddings, qualify semantic entailment, deploy a service or claim
production operation.

## Accepted boundary

```text
QuestionRequest
  -> read reconciliation coverage
  -> ANSWER Bootstrap under the caller's Principal and a frozen Retrieval snapshot
  -> Retrieval resolves visible question Objects and hydrates current/history/Evidence context
  -> read-only Semantic Loop (Search + Answer capabilities only)
  -> issued-handle validation and trusted handle-to-canonical-Evidence binding
  -> coverage stability check and same-snapshot access-policy recheck
  -> trusted renderer emits only typed segments, canonical Evidence receipts and coverage
  -> durable question-mode Run Journal terminal receipt
```

The model may author factual segment text and select issued Evidence handles. It cannot author the
released citation IDs or coverage statement. Deterministic validation proves issuance, visibility,
access closure and binding consistency; semantic entailment remains an evaluation question.

## Work packages

### P8.1 — Trusted terminal citation closure

- Bind every cited run-local Evidence handle to its canonical `EvidenceId` before the Semantic Loop
  writes the terminal outcome.
- Require the binding set to exactly equal the citations used by the typed answer segments.
- Persist those trusted bindings in the existing terminal Run Journal receipt, including replay.

### P8.2 — Public read-only question workflow

- Add `QuestionRequest`, `QuestionAnsweringService` and `GroundedAnswer` under
  `src/fyralis/answering/`.
- Bootstrap with `BootstrapMode.ANSWER`; Retrieval remains responsible for lexical/exact Object
  resolution under the same Principal and snapshot.
- Give the Semantic Loop exactly `SEARCH` and `ANSWER`, never `MEMORY_EDIT`.
- Default to at most two model turns and one Search round for this QA boundary.
- Permit exact replay when the caller supplies the returned frozen snapshot and run ID.

### P8.3 — Coverage and release validation

- Aggregate all currently unsettled reconciliation scopes into one trusted coverage input.
- Reject release if that coverage changes while the answer is being formed.
- Re-bootstrap against the same frozen snapshot immediately before release so changed access policy
  fails closed.
- Ignore model-authored coverage prose during release. Render reconciliation state, watermarks,
  truncation and omissions only from trusted Retrieval records.

### P8.4 — I9 proof

- Build one disposable PostgreSQL biography with an authoritative Atlas launch date.
- Ask the same question after initial assimilation, while the source correction is pending, and
  after reconciliation settles it.
- Require the initial answer to cite the old Evidence, the pending answer to expose incomplete
  coverage, and the corrected answer to cite the new Evidence and contain the new date.
- Snapshot canonical row counts around every question and require zero Evidence/Object/Memory
  mutation.
- Require three completed question-mode journal records and save a machine-readable receipt.

## Proof ladder

1. Focused answer contracts, service, Search-citation and journal replay tests.
2. `make i9`, which first re-runs I0-I8 and then the disposable I9 biography.
3. `make check`: formatting, lint, strict typing, I0-I9 and the full test suite.
4. Review the I9 receipt and the three semantic-topology assay receipts before updating closeout
   records.

## Explicit exclusions

- No real LLM call or provider selection.
- No live embedding transport or application activation.
- No hidden semantic-entailment validator or second judge model.
- No connector, deployment, production, latency-SLO or sealed-qualification claim.
- No implementation of deferred temporal JOINs or semantic keyword facets.

## Exit criteria

Phase 8 is complete only when the public service returns canonical citations, trusted qualified
coverage and byte-stable replay from a frozen snapshot; I9 proves pre/pending/post-correction
behavior with zero canonical writes; and the repository proof ladder is green.

## Implementation closeout — 2026-08-10

All four work packages and I9 are complete provider-free. The terminal outcome now persists exact
run-handle-to-`EvidenceId` bindings; `QuestionAnsweringService` owns read-only orchestration,
coverage stability and access recheck; the trusted renderer ignores model-authored coverage prose;
and the disposable I9 biography proves August 9 -> pending qualification -> August 16 with three
completed question journals and no canonical writes. This does not change the explicit exclusions
above.

## Original-scenario closeout — 2026-08-11

The narrower I9 closeout was audited against the complete revision-3 Phase 8 test inventory. Eight
provider-free regressions now explicitly cover current/historical/why questions, conflicting source
perspectives, complete visible basis, private corroboration isolation, prompt-injection-induced
Memory action rejection, unissued citation repair, trusted empty/truncated coverage and retrieval
failure before model execution. The only runtime repair adds renderer-owned no-visible-source
wording when both the frozen context and terminal citation set are empty.

Focused answering tests pass 10/10. `make check` passes Ruff format/lint, strict mypy,
architecture/contracts, I0-I9 and all 277 tests. Detailed evidence is in
`docs/learnings/phase8-provider-free-answering-closeout-20260811.md`. Phase 8 is therefore complete
provider-free against both I9 and the original scenario list; its real-model and production
exclusions remain unchanged.
