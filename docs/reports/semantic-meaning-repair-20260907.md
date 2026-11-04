# Semantic meaning repair: implementation and live qualification

The Learning changes improved the observed behavior, and the checkpoint continuation completed.
Temporal coherence is **not qualified**: five January entries still retain an undated “no later
review episode had been measured” clause beside February outcomes. A correct historical reading
is possible, but the stored wording does not make that reading explicit. These are five unresolved
scope ambiguities, not five independently proven false business facts.

Implementation is isolated on `codex/semantic-meaning-repair`, based on `298a2c36`. Runtime commits:
`1293b1d9`, `d892aedf`, `da36daa9`, `8564dd49`, `185d2a69`. Final runtime digest:
`95c6dfe790cbb417f5b961e4a1c34774e0ebf6d43c7f0c286b24fe733eaa09b5`.
Current contracts: Scientific Learning v16 / prompt v19, shadow-learning-v4 admission, general
State prompt v59, State-only prompt v60. State-operation protocol remains unchanged.

## What changed

Learning now explicitly identifies its comparison unit, assessed business cases, exact supporting
State clauses, new contribution, and an issued semantic owner. Object histories remain context,
not a count of independent events. Current Scientific writes derive their basis from these
assessments and pass through existing authority, snapshot, provenance and State-write checks.
Source-lineage metadata and current related learned State are supplied to the model; candidate
owners and related State refresh after Search. The configured company is an eligible candidate.

New positive claims need adequate assessed grounding and a falsification test. A single supported
counterexample can retire a belief; two observations can live in one State version. Neutral cases
whose decisive facts remain unresolved can appear as context without contributing support or case
count. Assessment is model judgment, not a trusted statistical-independence certificate.

Both supported old/current-policy and revised-policy compositions receive shared temporal guidance.
Historical prompts, migrations and receipts remain preserved. No reviewer, episode registry, global
causal graph or new embedding system was introduced. Existing State embeddings were used live.

## Live outcome

Final run: `artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint6-recovery-20260907T180312Z`.
Retained database: `fyralis_meaning_recovery_2fd7719920ec`.
Completion/provenance audit: `artifacts/evaluation/semantic-meaning-repair-qualification-v1/completion-audit.json`.

- All 161 records completed: eight 20-signal assimilation batches plus the correction.
- All 13 questions answered; all question replays and the final execution replay were call-free.
- This continues the original checkpoint4: the first 80 records and five answer receipts are
  inherited. It is not a fresh all-161-record run under one new runtime.
- The continuation chain used 33 physical LLM calls and 101 embedding calls. It inherits 19 original
  prefix LLM calls. An abandoned partial-batch branch added three LLM calls and one embedding call,
  preserved separately and excluded from width20 qualification. Fifty earlier proposal/packet probes
  are additional experimental work, not part of those continuation counts.
- Real Evidence Search occurred in QA calls7 and22; State-history Search occurred in Learning
  calls4,14 and27. Generous context and guided known-entity binding limit retrieval/generalization claims.
- Final State contains 16 observed entries and three synthesized beliefs. Saved checkpoint8 matches
  current database readback. The original database still matches its original final checkpoint;
  all415 original manifest files and all290 final manifest files matched their hashes.

## Semantic findings

| Decision | Evidence and result |
|---|---|
| One event through multiple Objects | Calls4–5 identify customer/vendor/project histories as one January29 rescheduling occurrence. One-case communication ordering remains an Investigation. |
| Correction propagates to Learning | Calls9–11 correct AAAAAA from3 to5days, qualify its January absence clause as of January8, and revise the six-project comparison using5/4/5 versus0/0/0. The v4 receipt records six assessed cases. |
| New relational understanding | Call20 compares three matched January/February project pairs, not three Objects or six allegedly independent events; it creates a bounded company-owned belief with three assessed cases. |
| Complementary comparison | Repaired call31 creates the company-owned assigned-project comparison, also three matched cases. Final QA correctly explains the January difference and February equality without causal extrapolation. |
| Operational duplication | Call26 declines to learn the already represented single deployment failure/conditional-gate conclusion. No duplicate acceptance belief is added. |
| Visibility and uncertainty | The internal report and public publication history remain distinct. The absent January public condition is not inferred from a separate internal record; calls15/28 preserve an Investigation. |
| Dependency propagation | Call24 updates Project AAAAAA, Customer Orbit and Vendor Lyra for the completed February14 release, preserving historical context and limiting resolution to that release. |
| Temporal coherence | Calls18/24 KEEP five January entries and incorrectly describe their cutoff as explicit in the explanation. Only AAAAAA's stored text actually contains the explicit January8 cutoff. This gate fails. |

The temporal failure is a mismatch between the model's interpreted answer and its chosen write:
it infers an earlier scope from the source/context, then acts as if that scope were already present
in State. KEEP persists the old bytes, so the explanation cannot repair the ambiguity. More context
and successful downstream answers did not close this gap. Fixed-packet explicit-history controls
passed both policy arms, but that does not establish successful qualification of ambiguous entries
in the evolving company story. Do not promote this branch as a full-coherence solution.

The 50 earlier probes comprise35 simplified proposals,12 full Assimilation packets and3 original
Learning packets. They are author-known controls, not blinded generalization proof. The first
private/public contrast omitted the public fact; its failed receipt is preserved and the retest
retained both facts. One missing-company-owner gold was overrestrictive because a service-relative
comparison could legitimately belong to an issued service. That mechanical failure remains
recorded as ambiguous gold; a separate control issuing only an incidental vendor declined to write.

## Recovery and proof boundaries

The continuation was assisted, not an uninterrupted autonomous pass:

1. Startup replay initially rejected completed v15 Learning results. Completed-only historical replay
   now requires the original request digest; unfinished old work is not reclaimed or reinterpreted.
2. Call15 correctly returned an unresolved comparison case with no empirical role. An overly strict
   validator rejected it. The validator was fixed, the exact saved response was revalidated, and
   the failure was preserved. Fresh call28 subsequently exercised the same shape successfully.
3. The harness forced one new signal when ingestion had already reached its checkpoint. That created
   a one-member batch. The executor now permits `max_records=0` for pending-work recovery, and the
   runner uses it. The extra branch remains preserved; a clone of its pre-extra-signal dump completed
   the legitimate six-batch boundary without ingesting anything new.
4. Call29 omitted the final character of an issued related-State ID. A blind retry repeated it.
   One evaluation-only repair with exact validation feedback produced a valid complete response;
   normal reference/admission/write checks then applied it. This manual recovery is explicit in
   the artifacts and does not establish an automatic production retry facility. Logical attempt
   counters omit the two external retry/repair calls; physical receipts are the cost authority.

No invalid identifier was silently accepted or auto-corrected. All original failed model bytes,
failed dumps, source manifests and recovery records are retained. The recovery scripts under the
qualification artifact directory are one-use, clone-specific evidence, not active runtime adapters.

## Verification and lifecycle

- 180 focused integration/provider/migration/replay tests passed during integration; subsequent
  targeted checks passed54, then49 after neutral-case repair. The final database-backed lifecycle
  test verifies a zero-record recovery leaves cursor and batch membership unchanged, then completes
  the remaining lifecycle and call-free replay. Its scripted falsification selection was corrected
  to use the observed histories being tested rather than assume a third history exists.
- Final type checks passed for Learning assessment, Scientific Learning and CompanyYear.
- The final full provider-free width20 rehearsal completed with zero provider/embedding calls and
  the same final runtime digest. The final live run reports source_unchanged=true.
- The historical broad suite is not green: missing historical artifact bundles and reproduced
  baseline failures are retained separately. A relevant missing manifest was copied from the
  original workspace for the final lifecycle test; no frozen benchmark gold was edited.
- An existing long line in CompanyYear remains a lint finding outside the changed lines.

Added: assessment contract, v4 admission semantics, migration031, frozen varied controls and
versioned adjudications. Modified: current Scientific schema/rendering/validation, State basis
cardinality, owner issuance, Search refresh, both prompt compositions, active assay adapters,
completed historical replay, and zero-record checkpoint recovery.

Removed from current Scientific ADD: shared-connector intersection as owner selection, automatic
fallback ownership, Object-history count as case proof, redundant model-supplied role arrays, and
universal two-State-reference minimum. No new tables, persistent episode IDs, flags or dual writes.

Preserved: historical migrations/receipts and decoding; the separately invoked fixed-cohort v2 API;
original and failed-run databases/dumps; frozen gold. Compatibility is owned by the semantic-loop
implementation: keep historical decoding while retained receipts require it; current Scientific
writes must never fall back to it. No temporary runtime feature flag or second new architecture.

Documentation: journey and reusable learnings updated; DEC295 remains the governing architectural
decision. No new explicit deferral was agreed, so todo.md is unchanged. The failed temporal gate and
manual-reference-recovery limitation are reported as qualification findings, not silently completed.

Cleanup: the clean temporary baseline worktree and four idle provider-free rehearsal databases
were removed after retaining their dumps and hashes. Both live investigation/recovery databases
and the original database remain available. `cleanup.json` records the exact disposed resources.
Generated proof bundles remain local and untracked; source, tests and documentation are committed.
