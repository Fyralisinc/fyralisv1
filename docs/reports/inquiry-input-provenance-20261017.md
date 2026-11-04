# Supporting Inquiry admission and complete input access — 2026-10-17

## Result and proof boundary

Implemented the shared backend repair. An Inquiry's research seed/focus now stays small while its
complete authorization dependencies are retained separately. Native publication, lookup, activation,
cached/historical reads, recovery, Learning intake and company views enforce those dependencies.

**Alpen's exact saved insurance proposal passes actual native admission, storage, read, lookup and
idempotent replay:5 research sources/3 focus Objects, retaining1,023 original inputs/183 Objects.**
This proof ran inside one forced-rollback transaction in the existing isolated copy. Checked data
and schema return to their prior state. Zero new model calls, durable company-row writes, full
database copies or paused-run continuations. The running previews and old rejection receipts remain
unchanged; this report does not claim schema deployment or visible supporting questions on5188.

## Requirement and root cause

A valid bounded supporting question must have an admission path even when the originating assessment
read much more company context. Every potentially influential input, including uncited sources,
Objects and retained connection/Next inputs, must remain authorized after publication and restart.

The September16 policy intentionally used complete input Evidence as Investigation seed and every
input Object as focus. More than8 inputs therefore rejected the group. Raising that guard would
also leave the real183-Object focus incompatible with the8-Object activation record. Preserve the
small semantic contract and represent authorization provenance separately.

| Meaning | Current representation |
| --- | --- |
| Research starting point and activation focus | The proposal's issued `basis_evidence` and `focus_objects`; existing bounds remain |
| Complete input access dependencies | Host-bound `input_evidence_ids` and `input_object_ids`, derived from the existing released receipt and retained Next inputs |
| Original complete context | The existing Question receipt; no new understanding record or inferred company fact |

## Affected producers, consumers and wiring

| Boundary | Implementation and existing paths |
| --- | --- |
| Original input closure | `QuestionReleaseReceipt.evidence_ids/object_ids` and `app/goal_feedback.py:release_inputs` now include already-declared connection inputs. Original Question authorization checked them; flattening previously omitted them |
| Shared binding/admission | `app/goal_gap_inquiries.py:_inquiry_openings/admit_inquiry_proposals`; both Gap publication and Next acceptance retain their existing outer transaction, permission and origin receipts |
| Native opening/storage | `InvestigationOpenEffect` gains optional host-bound input fields; `PostgresInvestigationStore.apply_effects` validates all current/frozen inputs and derives access from the complete Evidence set |
| Publication identity/reuse | Existing effect digest, canonical ordinal admission, novelty/reuse and capacity guards remain. Full dependencies participate in new effect identity; no new canonical writer |
| Read and recovery | Native activation, Question reads, lookup, historical receipt reauthorization, saved activation recovery, reuse, decisions and supersession all use complete input access. Question read receipts include the complete dependency union |
| Semantic selection | Lineage matching and focus ranking continue to use only actual seed/focus and subsequent State. Authorization-only inputs do not widen research activation |
| Learning | Direct discovery/resumable-intake SQL now uses the shared full-input visibility helper. Existing saved Learning resumption already calls the native inquiry authorizer and inherits its full checks |
| Company view | Raw Inquiry projection now requires all input/seed/State sources and input Objects to be visible before exposing text |
| Change delivery | The existing Inquiry change projection includes complete source/Object dependencies so event/watch visibility uses the same basis |
| Schema/contracts | Forward migration091 adds two default-empty array columns and versions the existing projection function. The one changed public contract schema is `InvestigationOpenEffect`; no model wire, HTTP/UI field, budget, permission or worker change |

The global raw-SQL search found the native store, Learning intake and company view. These are all
updated. Existing normal/Learning opening producers preserve their semantic contracts and empty
authorization defaults. Their source/state/focus rules remain valid without an originating Goal
Question receipt.

## Executed native checks

- Original unissued basis receives actionable internal binding feedback; its corrected proposal
  completes the actual native opening. Public unauthorized/group rejection stays generic.
- A genuinely large native Question State closure, declared connection inputs and separate retained
  Next inputs survive binding, persistence and read receipts. One seed/one focus remains separate
  from more than8 source/Object dependencies. Native change projection includes those dependencies.
- Source-compartment, named-document and identity-source revocation hide the Inquiry from native
  reads/lookup and company views, block cached/historical/activation recovery and reject opening
  replay. Restore completes the same native Inquiry reads and replay. Authorization-only lineage
  does not activate the Inquiry; a relevant new source does, with one focus Object.
- Complete saved Question inputs include the Inquiry's full dependencies. Preserve the existing
  whole-Question snapshot fence after a document-entitlement version changes: the Inquiry recovers
  after access restoration, while a fresh explicit Question completes under the new entitlement
  version. The implementation does not bypass that fence to make a cached Question pass.
- Actual Gap publication/replay, interrupted publication rollback/recovery, sibling-group rollback,
  Next retained-scope acceptance/concurrent replay and existing-Inquiry reuse pass.
- Native activation routes, lifecycle/continuation, lookup/reuse/supersession, private continuation
  and old Inquiry-supported cached answer checks pass through the changed native store.
- Learning discovery and resumable intake hide public-labelled questions whose only hidden input
  is a private source or Object. Existing bounded Learning correction → publication → replay passes.
- Forward upgrade on an existing legacy row restores the two empty defaults, keeps its Inquiry
  read receipt equal and replays the original opening. Serialized legacy effects omit the new
  default-empty fields and retain their exact digest input shape.

Passed receipts: `complete-inputs.xml`, `reader-closure.xml`, `learning-inputs.xml`, plus unaffected
store/publication cases in `scoped-native.xml`. That earlier receipt retains one legacy-fixture
failure subsequently corrected and passed in the later receipts. Initial fixture failures are
preserved: the ordinary discovery fixture had only2 actual inputs; the meaningful large-case gate
now forms12 original State sources through the native writer. Dataclass/JSON/normalization fixture
mistakes and the preserved entitlement-version fence are recorded in the earlier failed logs.
The current136-migration registry applies and replays successfully in `migration-registry.xml`.

Selected-module mypy, Ruff, scoped architecture imports, public-contract snapshot and whitespace
checks pass. No unrelated application suites, frontend build, Vitest or browser check was run.
Controlled providers qualify mechanics; they establish no new live-model semantic quality.

## Actual retained Alpen proof

Target is the existing isolated database `fyralis_alpen_feedback_20261017_01`, checked OID525972573.
Original database is read-only throughout. Assessment is
`gga_757db3de8efefcbe2a368075e73964c1fde3c940`; its exact existing question and proposal are used.

The bounded transaction executes migration091, binds the unchanged5-source/3-focus proposal,
passes native novelty/access/capacity checks, writes canonical Investigation/ordinal admission,
reads the same question with all1,023/183 dependencies, finds it through native lookup, reauthorizes
its historical receipt and returns the same canonical ID on replay. No original source, new founder
response, decision, State or Goal is invented or rewritten.

The transaction always rolls back. Before/after fingerprints cover original/isolated Goal and State
roots, Investigation rows/seeds/opening admissions, Gap assessments/admissions and presence of the
new schema columns. Ask file and closed allowance hashes match. PostgreSQL sequence counters are
outside those fingerprints and may advance during a rolled-back write; no sequence is reset.

Evidence: [real native transaction](../../artifacts/inquiry-input-provenance-20261017-01/alpen-native-transaction.json),
[real preservation result](../../artifacts/inquiry-input-provenance-20261017-01/alpen-release-proof.json),
[full bound opening](../../artifacts/inquiry-input-provenance-20261017-01/alpen-bound-opening.json).

## Lifecycle and remaining limits

Added one forward migration, two optional/default-empty native fields, a pure binding helper, scoped
native regression cases and proof records. Modified existing input flattening, native shared reads,
two direct readers, change projection and the one contract snapshot. Removed the active full-input-
as-seed and full-input-as-focus mapping. No source, failed receipt, migration, worker, configuration,
preview or company record was deleted or retired.

Default-empty fields preserve immutable old rows/effect/read receipts and legitimate ordinary
opening producers; this is intentional ongoing schema behavior, not a temporary alternate writer.
No new cleanup flag or deferred subsystem is introduced. The prior receipt-version compatibility
cleanup remains unchanged. Current/journey, decision, reusable learning and this plan/report are
updated; TODO needs no new meaningful change because no additional feature deferral was agreed.

Deployment remains separate: apply the qualified forward migration before publishing this runtime.
Existing rejected Gap admissions stay immutable and have not been backfilled or retried permanently.
The read-only preview therefore keeps its existing visible results. No automatic research/assessment
operator or held campaign is started. Broad agenda coverage, Learning-runtime integration, existing
semantic omissions, latency, shared blockers and durable handoff are outside this fix's proof.
