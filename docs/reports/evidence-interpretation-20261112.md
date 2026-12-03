# Use general knowledge to interpret; use company evidence to establish facts

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`; baseline `b70ff88a`.

## Requirement and affected paths

The prior fix embedded named metric-unit definitions in shared prompts. The underlying requirement
is broader: Fyralis can use ordinary language, standard terminology and arithmetic without asking
employees to confirm them. Company facts, local definitions, causes, decisions, commitments and
outcomes still require company evidence. General knowledge can suggest provisional explanations;
it cannot turn them into company observations. Preserve source wording, attribution, scope and
uncertainty. Clarify genuinely ambiguous meanings only when consequential and worthwhile.

A focused rendered compact-belief regression failed before the change because this general rule
was absent. [Failure](artifacts/evidence-interpretation-20261112/before.json).

- **Modified:** existing shared source-claim guidance consumed by State/intake/repair, Learning
  discovery and hypotheses, native inquiries and Ask; native source-support guidance uses the same
  distinction. Removed the reconciliation renderer's conflicting blanket outside-knowledge ban.
  Ordinary reconciliation still permits no tools; inline reconciliation still permits only private
  `search_memory`. No tool or access authority expands.
- **Superseded/removed:** named unit definitions in core guidance and current prompt pins. Answer
  v90, State-only v128, inline State v150, Learning prompt v81 and native author v11 identify this
  policy. Protocols and Scientific Learning runtime v51 are unchanged. Unit-specific examples stay
  in tests and historical evidence.
- **Added:** digital milliseconds/ms correction case, general policy assertions across all 17
  supported renderers, and explicit ordinary/private-search prompt-scope checks. The affected
  positive search fixture used an obsolete direct-terminal shortcut; baseline reproduced the
  existing source-assessment rejection. Updated that fixture to stage and assess the same newly
  issued evidence through actual native tools before finalizing; retained fabrication rejection
  and original evidence/search-count assertions.
  [Baseline fixture failure](artifacts/evidence-interpretation-20261112/search-fixture-before.json).
- **Preserved:** originals, old model output/receipts, source membership, publication and correction
  controls, budgets, closed allowances and human pauses. Completed v10 author receipts remain
  authorized historical reads; unfinished v10 authoring holds before provider dispatch. Existing
  v4-v9 readers remain. Historical decoding is deliberate retention, not a temporary second writer.
  No new schema, migration, service, dependency, flag, queue, configuration or UI. Public API
  snapshot differences are solely the default Answer prompt-version label. No cleanup is deferred.

## Executed proof and limits

**58 focused provider-free checks pass with identical before/after source closure:**

1. All 17 actual render paths carry the general interpretation/evidence distinction. Named unit
   definitions are absent from core guides; existing source precision and inquiry rules remain.
2. Original tonne/metric-tonne/metric-ton/bare-ton cases plus milliseconds/ms traverse native
   staging, unsupported assessment, explicit draft correction, stale-assessment rejection, typed
   finalization and checkpoint restoration. Bare tons remains unresolved until explicit source
   confirmation. Reported differences preserve unseen-original and unknown-outcome qualifications;
   equivalent terminology does not manufacture another inquiry. These are authored cases, not
   autonomous semantic judgments.
3. Actual private native search issues fresh evidence, stages and assesses it, and completes; a
   fabricated evidence reference still fails. Ordinary/private-search scope remains unchanged.
4. Native source assessment, publication, human reply/correction, cited reading and cold replay
   pass. Completed/pending v10 receipts prove historical reading versus the pre-provider hold.

[Source-bound focused commands/results](artifacts/evidence-interpretation-20261112/focused-proof.json).
Contracts, architecture, scoped typing and lint pass.
[Static results](artifacts/evidence-interpretation-20261112/static-checks.json).
`make consolidation-check` passes; changed input hashes and reviewed version-only witness pins
were refreshed, preserving guarantee IDs, original assertions and prior parameter cases.
[Preservation mapping](artifacts/evidence-interpretation-20261112/reviewed-mapping.json).

This establishes rendered policy and authored native workflow behavior. **Fresh autonomous model
behavior and production operation remain unqualified.** No model calls ran. Prior full-dispatch
proofs are stale for these sources; this focused receipt cannot authorize dispatch. A later model
run requires fresh complete source-bound admission and separate spending authority. Existing test
fixtures retire their owned databases; no study/company copy is retained. The two previously
recorded unrelated baseline runtime-catalog/full-module-typing failures were not rerun or repaired:
[prior baseline evidence](artifacts/unit-equivalence-20261112/preexisting-checks.json).

Records: current position, dated journey, behavioral decision and a reusable prompt lesson updated.
No TODO status changes or postponed cleanup. Verification stops at the focused passing gate.
