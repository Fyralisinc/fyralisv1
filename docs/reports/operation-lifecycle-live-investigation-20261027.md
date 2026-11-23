# Live assimilation reference and State handoff investigation — 2026-10-27

Status: analysis complete for the two observed mechanical failures. No further runtime, test or
gate change during this investigation. Proposed corrections remain unimplemented. Evidence:
saved model/tool events, current and frozen source, guarded pure component probes and one bounded
read-only frozen replay. No new model/company call, canonical write or company copy.

Target: codex/alpen-harness-live-loop-20261024, HEAD3bdd37ceb5c26fdd11249e066818440daf4e87d3 plus
preserved working changes; the live candidate has a separately frozen708-file runtime.
This qualifies the earlier [implementation report](operation-lifecycle-core-repair-20261027.md).
Provider-free success did not establish successful live discovery, publication or repair incidence.

## Conclusion

These were avoidable host interaction defects alongside an ordinary model copying mistake.
Earlier stages discarded distinctions needed for the next decision:

- An unresolved Goal ID became an empty evidence basis. The reviewer was told to find evidence
  instead of correcting its ID.
- An explicitly requested, loaded Object with no budget-selected State became an absent owner
  in the model view. The model was not shown that lookup had made its original owner resolvable.

The implementation causes differ: reference-validation order and native schema wiring in one;
lookup intent, bounded selection and final projection in the other. Calling both merely “stage
disagreement” is insufficient. The exact lost information and bypassed path must be named.

The audit failure was also concrete. We checked chosen success/recovery cases, authority rejection,
fresh/reused parity and preservation of named assertions. We did not prove the required
producer/state combinations through the actual registered native schema and final model-visible
projection. Those passing checks were described too broadly. This investigation does not claim
every possible interaction is now covered.

## 1. Goal typo: exact failed chain

The issued audit Goal was goal:dd11105cf5ab5b5f70d98b54. The reviewer twice submitted
goal:dd11105cf5ab5f70d98b54, omitting b5 (saved events226 and236). Its context included41 issued
Goals and54 Evidence references. The correct Goal was issued; the typo was not. Role and pursuit
quotations were delivered and exact. Audit pursuit support belonged to the correctly issued Goal.

1. goal_participation_review.schema builds exact current Goal/Evidence enums.
2. Native review_core_goal_participation recursively removes enum from the registered MCP schema
   so later Search can issue additional references. The submit callback does not first validate
   against the refreshed exact schema.
3. feedback checks quotations, then calls current.get(goal, {}).get("basis_evidence", ()).
   The unresolved ID becomes an empty basis.
4. The basis check raises “Existing-Goal participation requires a delivered quotation from its
   issued basis ... read the relevant original ...”. Membership checking is later and unreachable.
   The selected-row/Goal consistency check also occurs after this dependent basis check.
5. Both submissions retain the typo. Review ends without an acknowledgement, preventing batch
   publication. Neither model call hits its deadline.

Rejecting the typo is correct; guessing a replacement ID would be wrong. The defect is the wrong
field, diagnosis and requested action. More reading cannot fix a missing b5. Returning the exact
schema alongside this misleading message is insufficient.

Current source: providers/goal_participation_review.py:292-419;
providers/codex_cli.py:728-858; providers/codex_search_mcp.py:585-610.
Saved earlier v12 already has the empty-basis fallback before membership; v13 retained it.
This specific failure is not a missing consolidation fix.

Evidence: [source and saved-event audit](../../artifacts/operation-lifecycle-implementation-20261027/reference-feedback-audit/report.md),
[exact reference events](../../artifacts/operation-lifecycle-implementation-20261027/reference-feedback-audit/saved-live-reference-events.json).

## 2. Testnet III: exact State chain

The earlier shorthand “no State-read path” was too broad. Testnet III existed, exact lookup did
enroll it, and State loaded. The failure was what the model could see afterward.

Object obj_60b8c75589479cec0e7cab8a379331c0 had State version261 with262 active entries.
The principal's public read scope was direct. The August27 original says the fullnode seems down
in mon-tn-iii-prod; its bindings name the speaker/channel, not the Testnet III project.
Related August27 facts already exist, but the exact original is not in an active entry's basis.

The initial model view issued Testnet III's token in its catalog/Goal context, but not among10
selected State owners. The author used that valid token for a qualified fullnode account.
resolve_initial_state saw an owner outside current State targets and entered the accepted-new-
Object fallback, falsely reporting “joint State requires an accepted new Object with empty State.”

The author followed the prompt and looked up Testnet III. Exact-name lookup already adds matching
existing Objects to bootstrap State roots and invalidates prepared context. The saved request
contains58 roots including this Object. A new identity assertion is not required merely to select
the existing Object for a read. Changed roots do not qualify for unchanged-context cache reuse.

A guarded replay through the frozen runtime completed in22.309s with two read-only connections,
zero model calls and zero writes. It did not call session.turn, save recovery, admit or publish.

| Boundary | Observed outcome |
| --- | --- |
| Exact lookup/root enrollment | Testnet III present among58 saved roots |
| Canonical load | Version261;262 entries; direct scope |
| Selection baseline |22 protected entries cost12,205 characters against8,000 nominal budget |
| Retained-context reroute |31 entries cost17,960 against13,755 including retention credit |
| Testnet III selection | All262 omitted for budget; zero target entries hard-required |
| Relevance | An alert entry has August27 relationship rank3 and lexical rank2, still budget-rejected |
| Canonical reconciliation | Owner retained with zero selected beliefs |
| Native author projection | Owner omitted because selected current_beliefs is empty |
| Original unchanged row after lookup | Pure owner resolution succeeds and preserves the complete row |

This is not failed hydration, nonexistent State, absent lexical matches or a proven cache defect.
Protected Search/correction material may exceed the nominal selection budget by design.
Exact Object lookup adds candidates but does not preserve its intentional subject as a separately
prioritized State-read signal. Selection has no room; final projection turns absent details into
an absent owner. Actually empty State and nonempty-but-unselected State reach the same empty view.

The author received no useful State/owner delta and deleted the fullnode row. Deletion was not
mechanically required after lookup. We cannot establish its private reason for choosing deletion.
Raw Evidence remains, related older facts remain, and the batch never published. This demonstrates
failure to preserve/complete this proposed account, not deletion of canonical source knowledge.
Owner resolution alone does not prove full admission, conflict handling or publication.

The ordinary parser already has a precise catalog-reference-versus-State-target diagnostic from
September21. It survives, but this joint pre-resolution guard shadows it. Existing Search can
expose State; the author had used both Search rounds. Exact lookup was still available and loaded
the Object. read_evidence/section reads access sources, and read_state_draft recovers proposed rows;
neither is a general canonical State reader.

Current source: app/shared_identity_batch.py:3070-3201,3336-3402;
semantic_loop/runtime.py:4451-4594,4702-4715; semantic_loop/state_entry_routing.py:100-246;
semantic_loop/belief_reconciliation.py:694-734,1262-1309;
providers/codex_cli.py:1572-1664,4742-4772,7215-7224.

Evidence: [detailed owner analysis](../../artifacts/operation-lifecycle-implementation-20261027/publication/catalog-owner-readonly-root-cause.md),
[frozen replay](../../artifacts/operation-lifecycle-implementation-20261027/publication/catalog-owner-routing-readonly.json),
[guarded replay script](../../artifacts/operation-lifecycle-implementation-20261027/publication/catalog-owner-routing-readonly.py),
[compact replay inputs](../../artifacts/operation-lifecycle-implementation-20261027/publication/catalog-owner-routing-inputs.json).

## 3. Why extensive checks missed these combinations

| What was actually covered | Missing combination / false inference |
| --- | --- |
| Exact review schemas, valid handles, invalid/missing quotes | Valid exact quotes plus a mistyped Goal through the enum-stripped native callback |
| Goal selection and basis checks separately | GoalB on GoalA's row with valid B basis; consistency must precede dependent semantics |
| Native correction/publication/replay | Invented owner corrected to an already-loaded owner, or identity-selected widening |
| Root invalidation, fresh/reused parity, recovery roots | Catalog-only nonempty owner, exact lookup, zero selected details, hidden readiness |
| Bounded selection and protected-entry preservation | An explicit lookup must remain actionable after protected entries exhaust global budget |
| Assertion preservation and consolidation gate | A correct older diagnostic can survive yet become unreachable behind another guard |
| Successful scripted correction | Author independently retaining the rejected supported row rather than deleting it |

The full-flow witness starts with Project Lantern already in owner context and repairs
unissued_owner. Another positive witness selects next(owner ... if owner.beliefs), excluding the
observed zero-detail case. Root-change parity proves invalidation, not useful lookup delivery.
Atomic invalid-owner repair uses a newly created local Object. These are meaningful positive
checks for their cases, not proof that every owner producer behaves the same way.

The [September21 report](conversation-admission-repair-20260921.md) already documented the
catalog/State scope distinction, but its successful correction moved the fact onto an already-
issued owner. We did not carry that lesson into the newer joint guard/lookup/projection witness.
Consolidation fingerprints protect named source/assertions; some old diagnostic files map to
selected current files rather than assertion-by-assertion route equivalence. Their stated limited
claims do not support a universal audit claim.

The deeper test-oracle problem: fixtures commonly choose their handles and available State using
the same assumptions as the implementation. A “full flow” then proves those assumptions internally
consistent. It does not independently prove that a legitimate product action can find its route.

## 4. Related defects reproduced without providers or database writes

Guarded pure probes use frozen production components and unchanged fixture producers.
They open no socket/database/model and write only a new analysis receipt.

| Counterexample | Actual feedback | Proof scope |
| --- | --- | --- |
| Valid GoalB on GoalA's row, valid B quotes | Missing-basis advice for A before row/Goal mismatch | Exact schema permits combination; production feedback rejects misleadingly |
| Unknown Evidence ID, quote exact in real source | Quote/read error obscures the unissued Evidence ID | Participation component and shared quote normalizer |
| All Person Goals accounted for plus unknown extra | Account for every issued Goal exactly once; missing=empty | In-memory public PersonGoalSession |

These are safe rejections, not demonstrated authority bypasses. The shared quote normalizer is
used by Goal/Identity/Person submissions before later binding; the probe proves its classification,
not live failure of every consumer. Full correction/publication of these new cases remains unproved.

Ordinary Goal lookup/admission, narrow Goal-append correction, Learning selected targets/inquiry
review and Goal Next binding check membership before dependent meaning. Those inspected paths do
not share the exact empty-Goal fallback. A blanket rewrite of every .get is unjustified.

Evidence: [guarded probes](../../artifacts/operation-lifecycle-investigation-20261027/meta-audit/probe_reference_feedback.py),
[exact results and source hashes](../../artifacts/operation-lifecycle-investigation-20261027/meta-audit/pure-component-probes.json),
[coverage index](../../artifacts/operation-lifecycle-investigation-20261027/meta-audit/evidence-index.json),
[assertion-level coverage matrix](../../artifacts/operation-lifecycle-investigation-20261027/meta-audit/coverage-matrix.md).

## 5. Smallest corrective direction — not implemented

1. Resolve current references and row consistency before interpreting evidence/basis. Use existing
   binding and field diagnostics; retain dynamic Search issuance and current correction bounds.
   Never substitute guessed IDs or treat unknown references as empty domain objects.
2. Make explicit lookup observably useful with existing lookup/routing/selection/delta machinery.
   Preserve known owner, loaded State, delivered details and writer readiness as distinct facts.
   Return a bounded relevant read/result or precise next read action when global context is full.
   Do not dump262 entries, raise all budgets or grant writer authority from a catalog token.
   Focused slice versus explicit deferred-read feedback remains an implementation choice.
3. Prove these exact native interactions through explicit correction, retained supported meaning,
   ordinary admission, publication and provider-forbidden cold replay. Preserve affected controls:
   unknown/private/revoked references, wrong basis, row mismatch, truly empty State, protected
   overflow, root changes, failed transaction and durable recovery.

A proposed account may become a new/updated fact, be shown redundant against existing knowledge,
or remain explicitly unresolved. Silently dropping it is not successful preservation. This is
an obligation for this proposed operation, not a verdict for every piece of evidence ever read.
No new engine, queue, role ontology, repair agent or admission relaxation is justified.

## 6. Preservation, proof boundaries and records

Two fresh model contacts completed;11 unused contacts are closed. First Learning and reserved
publication-review phases never started. The batch ended for absent acknowledged review, not a
600-second model timeout. Canonical publication and completed-command replay are unproven.
The fee request's pursuit connection and ambiguous identity remain separate semantic unknowns.

Fresh before/after checks confirm unchanged original and both paused DB scopes, old frozen/control
files and the additional1,484 protected files. Old immutable rows, copied review holds and run
history remain exact in the owned copy. All14 company execution tables are empty. APIs/embeddings
remain disabled. Frozen candidate bytes are unchanged. Compact source/model/tool/draft/routing
receipts are retained. After the last investigation consumer exited, owned copy OID588322844
was retired with exact-OID/zero-client/final-absence checks. Original source and both paused
databases remain. The retirement receipt records 30,381,572,096 bytes free afterward.

Requirement -> paths -> executed proof -> gap:

- Truthful correctable references -> native/terminal review, quote/accounting helpers, downstream
  correction -> saved trace + frozen pure probes -> no implemented fix/corrected live publication.
- Useful bounded State lookup -> issuance, exact enrollment, preparation, routing, projection,
  joint guard, recovery -> saved trace + read-only replay + unchanged-row owner resolution ->
  no implemented handoff repair or full admission/publication proof.
- Honest audit coverage -> actual producer/state/phase combinations and reachable guard precedence
  -> inspected witnesses/history + counterexamples -> proposed missing gates, no exhaustive claim.

Records: this report and truthful implementation/plan/current/journey status are updated. A
reusable audit lesson is recorded. No architecture decision or agreed feature deferral was made,
so Decision/TODO need no empty edit. No runtime/test/gate/migration/configuration change, historical
evidence deletion or frozen promotion occurred during investigation.
