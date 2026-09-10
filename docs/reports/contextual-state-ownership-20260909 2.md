# Contextual State ownership — implementation and proof

Implemented on `codex/rook-demo-known-identities` in `fyralis-rook-demo-stage`. Normal State no
longer rejects an eligible owning Object solely because its name is absent from the answer, its
binding is absent from cited Evidence, or a direct target is absent from trigger bindings.

## Behavior and scope

The existing model chooses the owner using issued source/context. Shared instructions require
source-supported interpretation, qualified scope and preservation of a narrower participant-level
observation when the project connection is uncertain. This is a semantic responsibility, not an
assertion that any real citation entails any claim.

Admission and persistence both changed for normal ADD/REVISE/CLOSE and corroborating SUPPORT.
Direct targets retain their issued write authority; `affected_existing` targets retain their
existing-entry-only routing checks. Target selection itself is unchanged. The owner-name check,
owner-to-Evidence check, direct-trigger-owner check and obsolete shared binding-authority helper
were removed. No semantic judge, new repair path or extra model call was added.

Still enforced: issued Object and entry handles, permitted operations, real model-visible cited
Evidence, principal/document access, exact State predecessor and active membership, person identity
and source-author safeguards, retained-support visibility, source quality/temporal order, independent
corroboration, transaction/concurrency and replay. This is not removal of all grounding validation.
The separate synthesized-Learning write contract is unchanged.

Fingerprints: shared/general prompt v67 and protocol v33; State-only prompt v69 and protocol v50.
No database schema, migration, binding fixture, default selector or embedding design changed.
The original 78-record run and its database remain untouched. No live calls were made.

## Provider-free proof

The new test reads actual N003/S106 from the frozen Rook fixture and uses real fixed bindings,
Retrieval, SemanticLoop, trusted admission, PostgreSQL State storage and journal replay. A scripted
response reports Ilya's use of Ben's generator, attributed to Ilya, without repeating Cedar's name.
S106 is explicitly checked not to bind Cedar. Both eligible Cedar and Ben owner variants persist
in one call and replay without another call. Fabricated source handles in both variants reject
without writing State. This proves the removed mechanical gate; it is not a live-model semantic
judgment proving Cedar is the uniquely correct owner.

The recorded July15 Loom additions now pass with both the implicit v3 and explicit v4 source
versions. Existing person-attribution negative controls still reject when native author authority
is removed. Tests of local repair now use unresolved references rather than the retired owner-name
failure. Historical owner-diagnostic repair tests explicitly inject the retired error in a test-only
admission subclass; they do not restore the restriction to production.

Final validation: 78 admission/persistence/prompt tests and 22 runtime/historical compatibility
tests pass (100 distinct checks). Final test results are recorded in `artifacts/evaluation/contextual-state-ownership-v1/`.
Architecture, public contract snapshot, changed-file lint/format and type checks pass. The snapshot
change reflects version defaults; no new wire fields were added.

## Lifecycle and limits

Removed current owner-check producers, their duplicate persistence query for corroboration, and the
obsolete binding helper. Retained old diagnostic interpretation/recombination solely for frozen
historical repair receipts, with the semantic runtime as owner. Cleanup requires retirement of that
historical replay compatibility and archiving its tests. No dual runtime selector or temporary flag.

Updated journey, decision, engineering lesson and explicit compatibility/TODO records. Historical
reports/fixtures remain immutable. No full-company rerun or live quality claim. The expected benefit
is fewer needless rejections and more preserved contextual meaning; the material risk is incorrect
model attribution passing without the old binding proxy. Source-grounded semantic evaluation must
measure that tradeoff. The prior compound-question/scope-modality deferral and Learning-selection
limitations remain open.
