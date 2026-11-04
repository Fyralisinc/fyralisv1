# Capability composition and bounded completion repair — 2026-10-23

Authorized: investigate the actual failed Alpen output and repair with providers disabled.
No model/embedding calls, live-run continuation, budget reuse or serving-data writes.
Start from tested e859e2f8 in a separate branch; preserve the newer dirty inquiry work untouched.

## Requirement and measured causes

- A supported reusable sub-capability can be represented separately and referenced by a macro.
  The live output had six inline steps but zero component references. The existing host already
  supports same-batch new:<key> references, but neither the model-visible schema nor tool docs
  explained that syntax or when to promote inline work into independently useful capabilities.
- A native pass must know its existing time allowance and reserve time for supported publication
  and settlement, without converting incomplete research into a finished finding. The 300-second
  run saved its 10,509-character account at221s, definitions at268s and episodes at280s; all13
  measured pass-tool callbacks took4.23s inside that interval. There was no countdown. Guidance
  said episodes should be separate, obscuring the already-supported create+episode operation.

## Lifecycle and affected paths before implementation

- Add model-visible descriptions for component references, batch order and initial episodes;
  generic granularity guidance and honest bounded completion guidance; ephemeral remaining-time
  hints on question selection and explanation responses, using the actual native session deadline.
- Modify capability/core actionable reference feedback, MCP publication documentation, Learning
  discovery/provider instructions, prompt provenance and scoped regression/evaluation checks.
- Supersede ambiguous 'separate episodes' instructions, hidden local-reference syntax and absence
  of deadline orientation. Do not change capability identity/composition semantics or scientific
  admission. No automatic hierarchy generation, quota, source inference or forced settlement.
- Preserve exact evidence, fresh authorization, question isolation, native budgets/deadline,
  correction counters, idempotent publication, checkpoint/recovery and all old JSON bytes. Leave
  source worktree, paused runs, old failed bundles, ledgers and frozen canaries unchanged.
- No schema/table/migration/configuration/worker/frontend changes. Existing delivery contracts
  remain canonical; clock hints are ephemeral, not stored research or evidence. No compatibility
  writer or new subsystem. Retire no historical data. Keep immutable public snapshot provenance.
- New versioned provider-disabled proof; old manifests stay frozen. Prompt version63 avoids the
  version62 reserved by the separate unfinished inquiry branch; current contract remainsv49
  because no durable request/result shape or admission behavior changes.

## Smallest proof

Use exact saved live programs and original packet. Author a supported decomposition of the hotfix
program, reusing its existing actions/support/limits, create micro records then the macro in one
native batch using explicit local references and initial episode. Prove mistaken reference ->
actionable correction -> publication, followed by ordinary inquiry settlement within the SAME
scripted native conversation. Inject a monotonic clock to prove actual remaining-time hints at
selection/publication preparation; do not sleep, increase limits or claim a live speedup.

Verify current source delivery, authorization, idempotence, later episode/definition/parent review,
Goal dependency and restart only through their existing affected scoped checks. Keep honest timeout
checkpoint controls. Own only empty isolated fixtures, preserve compact receipts then retire exact
OID/no-client ordinary DROP targets. No live autonomy/300-second success claim without fresh human
budget, which this task explicitly forbids.


## Executed status

Implemented promptv63 and existing-contract descriptions; no migration or durable-shape change.
115 affected checks pass with providers disabled; the strengthened native proof also advances the
clock between duplicate publications. Exact old output is retained as a fixture. All old declared
receipt hashes verified and owned empty databases retired. The first failed test assertion is
preserved with its cause (model-visible handles compared with canonical IDs). Strict mypy retains
eight baseline errors verified against e859. No new live wrapper dispatch or allowance was created.
See [complete evidence, affected boundaries and unproved live behavior](../reports/capability-composition-completion-20261023.md).
