# Inquiry update handoff

Date: 2026-10-09. Implemented in the active checkout; provider-free successful interaction,
bounded correction, publication, recovery and replay are qualified. Live model recovery and
production operation have not been exercised by this change. No additional paid calls occurred.

## Confirmed failure and correction to the earlier explanation

The saved candidate later intake initially exposed zero activated inquiries. A zero-provider-call
reconstruction applied its actual saved identity proposal inside complete rollback. The resulting
final context contained two activated inquiries and enabled continue/resolve/reject operations.
Automatic matching therefore did run and selected the relevant STR-4332 inquiry after bindings
were established. The native coordinator checked newly exposed State and Goals, but omitted the
equivalent inquiry review handoff. It parsed the model's guessed reference against valid references
the model had never received. Previous generic feedback named neither row nor token.

The earlier report's "no activated inquiries" describes delivered initial requests, not the
post-identity final context. A missed matching rule is not the demonstrated cause of this case.
The [aggregate trace](../../artifacts/inquiry-update-handoff-20261009/final-context-trace.json)
preserves that distinction. No model motive or universal cause of reference fabrication is claimed.

## Requirement -> affected paths -> executed proof

- Deliver newly activated inquiry context before accepting decisions: native atomic publication
  now includes new inquiries and final allowed operations in `new_context_requires_review`,
  retaining reviewed references across bounded correction/recovery. Full correction is used when
  inquiry context or lookup is needed; the existing row-only reviewer cannot perform that lookup.
  The identity-activation test starts without an inquiry reference, receives it after bindings,
  publishes inquiry progress with State/Goals, then replays without another invocation.
- Permit useful updates when automatic selection misses an inquiry: the existing batch lookup
  accepts `select_investigation_id`, issued trigger `evidence_handles`, and `reason`. Runtime/store
  checks load an open visible inquiry at the frozen cutoff, return its full working context and
  exact run-scoped handle, and keep the existing combined activation maximum. Selection receipts
  use existing shared recovery JSON and the resulting context uses the existing semantic journal.
  Actual local MCP HTTP corrects a bad Evidence handle, selects an automatically missed inquiry,
  and publishes its progress alongside identity, observed State, Goals and routes.
- Correct an expected invalid reference: parser feedback names its exact decision row, field and
  token, explains how to select/load a valid inquiry, and includes final issued context. The
  existing three-attempt allowance corrects `ih_invented` and publishes supported sibling writes.
  Assessment coverage references receive the same precise instruction; guesses are never mapped
  into authority by changing a prefix.
- Preserve authority and durability: unknown, hidden, closed, post-cutoff and over-budget
  selections fail; ordinary novelty lookup remains reuse-only. Exact duplicate selection is
  idempotent. Publication interruption rolls back progress/State/Goals and resumes the saved
  proposal without another scripted invocation. Revoked inquiry access blocks both recovery and
  receipt-only batch replay; both existing replay entry points now reauthorize frozen inquiries.

188 distinct tests pass over batch native/staged publication, MCP, inquiry activation/store,
schemas/prompt delivery, correction and workflow lifecycle. The added core file contains13 cases.
Changed-file Ruff and public contract snapshot checks pass. See
[validation](../../artifacts/inquiry-update-handoff-20261009/validation.json).

## Saved Alpen proposal proof and limits

Replayed the candidate's actual captured later proposal under scripted correction. The new review
handoff returned two references; the script changed only
`/response/investigation_decisions/0/investigation`, choosing the returned STR-4332 reference.
The actual remaining model-authored identity/State/Goal/progress content passed admission and
publication. The target temporarily contained10 State versions,5 Goal versions,1 progressed
inquiry and10 published routes; replay required zero additional invocations. The outer transaction
then rolled back everything. Full before/after fingerprints match across118 database tables.
See the [saved-case proof](../../artifacts/inquiry-update-handoff-20261009/saved-case-proof.json).

This reconstruction has two explicit diagnostic overrides: ownership renewal uses no separate
connection because the outer transaction hides its temporary lease, and the offline runtime
accepts the frozen v143 prompt marker. Those overrides exist only in the private script, not
production code. Current-v144 ownership, publication, reference admission and MCP boundaries are
tested separately without those overrides. Scripted recovery proves executable feasibility;
it does not show a live model will perform the same correction reliably.

Private scripts, full preservation fingerprints, failed test receipts and scoped implementation
diff: `/Users/rachinkalakheti/fyralis-company-trial-alpen/inquiry-update-handoff-20261009-01`.
Historical live bundles and both failed qualification databases remain intact. The canonical
Alpen database, source worker, inquiry backlog and paused runs were not continued or mutated.

## Replacement and cleanup

Added a trusted optional selection receipt and `model_selection` activation route; modified the
existing activation/request/recovery/native prompt/MCP/parser/replay paths and public snapshot.
Native prompt provenance advances143 ->144; wire protocol56 remains. Scientific Learning stays v37. No migration,
new table, external endpoint, configuration switch, dependency, queue or worker was introduced.
Removed the inquiry omission in newly exposed context review, generic inquiry-reference feedback,
and the Goal-only assumption in batch receipt replay authorization. Ordinary reuse-only lookup and
automatic matching remain useful distinct operations, with no second publication path.

Current, journey, decision and reusable lesson records are updated. TODO has no meaningful change:
no cleanup was explicitly postponed and this implementation does not close the separate canonical
backlog/capacity work. Repository-wide architecture/format/type status is reported in the validation
receipt; the complete repository gate is not claimed. The21 architecture import findings are all
present in the frozen baseline. Isolated-cache scoped typing reports the same seven baseline
errors, and the two existing unformatted source files were preserved. Live semantic selection quality, live
correction reliability and production operation remain separate unqualified gates.
