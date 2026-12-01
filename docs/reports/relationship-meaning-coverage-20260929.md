# Relationship meaning coverage — 2026-09-29

## Scope and evidence

Work is on `codex/relationship-meaning-coverage`, created from the existing
experimental prompt-revamp checkout. That checkout already had substantial
uncommitted work, which this branch retains; the candidate is still a working
tree change, not a standalone clean commit. This qualification uses private frozen
Alpen source bundles; the repository contains source IDs, hashes and the
qualification reader, but no copied private source text. The full v159 worker,
database and heartbeat remain paused. See the [plan](../plans/fyralis-v1-relationship-meaning-coverage-20260929.md)
and [case manifest](../../artifacts/relationship-meaning-coverage-20260929/cases.json).

## First loss boundary

- Batch 38 Evidence `ev_81602e97d22e3cfc32e4f786f3ac4e06` contains David's
  attributed account of a prospective Swan distributor call ending early and
  his explanation of the discussion. The exact source is in the rendered
  native request. The saved first proposal contains no Swan State or Goal,
  and the published result does not retain that material outcome.
- Batch 28 Evidence `ev_93182b3ad39cbc5d7e5bd85bf990399e` contains the
  stated stable-swap requirement and conditional Fluid dependency. The exact
  source is in the request; neither saved proposal contains that dependency.
- Batch 40 Evidence `ev_6a3d791fc2399e422eb647ab299ad998` is a control.
  Its saved final proposal does retain the documentation dependency before a
  Testnet announcement, the distinct IP-allowlist obstacle, and the possible
  CLI/prover concern without asserting a proven failure.

The observed failures occur at semantic selection before State admission.
Increasing a State entry's participant count would not make these omitted
claims appear. Existing State already supports an owner plus grounded and
contextual participants and Evidence basis, so this change needs no relation
table or migration.

## Focused diagnostic

The read-only [diagnostic](../../artifacts/relationship-meaning-coverage-20260929/review_saved_proposal.py)
gave one original source and its saved proposal to GPT-6 Sol/high, asking for
material source-stated relationships that the proposal omitted. One call each
on Swan, stable swaps and the Testnet control found the two known omissions.
The control's main dependency was marked covered, but the reviewer also
flagged several extra details whose durability is debatable. This is evidence
that focused source comparison can detect the omission; it does not establish
that an automatic second reviewer should be added to production. The three
private request, response, event and usage receipts are under
`/Users/rachinkalakheti/fyralis-company-trial-alpen/relationship-coverage-20260929/`.

## Candidate and live development screen

The candidate adds one internal, source-by-source relationship coverage check
to the existing native assimilation policy. It asks the model to compare each
source with its final State/Goal answers for participants, direction,
outcome/dependency, reason, attribution and uncertainty. It does not add an
output inventory, model stage, schema, relation type, migration or second
truth store. The existing policy and admission rules remain active.

An isolated clone of the v159 37-batch prefix ran original batch 38 with the
candidate prompt, GPT-6 Sol/high and ten frozen route events. The rendered
first request contains both the prompt addition and the Swan source. The first
proposal contained the complete attributed Swan explanation, including the
shortened call, David's account of the meeting leadership and Morpho focus,
and his view of EVM/Bitcoin-bridge resistance. It proposed 11 State answers,
four Goals and three new Objects. A bare, uniquely created local Object ID in
the Swan State owner caused `joint_response_invalid` before publication; the
proposal also contained bare local participant references. The second **full** model call
published all ten routes but combined Fold, Swan and Unchained into a shorter
answer that omitted David's meeting-leadership explanation. Thus the live
two-call result fails the frozen Swan meaning gate despite mentioning Swan.
The failed semantic result is preserved at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/relationship-batch38-20260929-01/`.
It made two physical calls, reported 1,146,162 input and 17,844 output tokens,
and took 523.25 seconds end to end. Both calls were full batch proposals; the
older v26 batch-38 result used a smaller second local review. Other active
runtime files also changed after the older v26 screen, so its 410.91-second
result is context, not a matched estimate of this prompt's effect or cost.

## Narrow repair preservation

The binding code now accepts a bare local Object ID in a joint proposal only
when accepted identity decisions created exactly one Object with that local ID.
An already issued Object handle still wins; duplicated or invented local IDs
remain invalid. This maps State ownership and contextual participants to the
accepted Object without inferring their semantic relationship. No authority
rule, database schema, migration, configuration flag, response schema or
additional model call changed. The accepted local-reference behavior is
broadened only for a unique, accepted creation. The bounded repair path remains
for genuinely ambiguous or invalid references.

The eight focused binding tests pass, including unique and ambiguous local ID
cases. The Goal reconciliation and identity-binding correction suites also
pass across the shared binder's older consumers; scoped Ruff passes. A
provider-free replay of the exact saved first proposal and its saved tool
requests against a third fresh v159 prefix clone
published the ten routes with **zero model calls**, 11 State versions, four
Goal versions and three new Objects. The private receipt and clone are at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/relationship-first-replay-20260929-03/`.
Two earlier replay clones stopped in the replay harness while decoding saved
Search and Goal lookup arguments; their failed receipts are preserved. The
successful replay did not repeat two read-only Evidence navigation calls
because their trigger sources were already in the frozen batch.

The replay's Swan State (`olste_e296f7a3934fd8e3a80cbbf44af8246d`)
preserves the full attributed explanation, cites the original Evidence, and
has Swan as its grounded owner with David and Morpho as contextual Objects.
Authorized State retrieval returned that active entry when seeded with Swan
and also found Swan's owner when seeded with David. Kirk remains in the answer
text but has no indexed Object participant link in this proposal.

## Proof boundary and lifecycle

This establishes a working small slice for the Swan relationship: the model
proposed the required meaning, the host admitted the unchanged first proposal
after an unambiguous reference normalization, and State retrieval exposed it.
It is not a matched prompt-only comparison, a transfer result for the
stable-swap omission, a full source-first review of every batch-38 decision, a
later-correction test, or proof about the paused full run or production.
The available local full-run clones jump from a 25-batch prefix to 30 batches;
there is no clean 27-batch prefix for an isolated single-batch-28 transfer
screen. That screen would need a separately reconstructed frozen prefix.
Publication counts alone were not used as the meaning gate. Further promotion
requires those semantic and cost checks; the existing v159 worker stays paused.

Added: this plan, report, frozen case manifest, diagnostic and isolated
qualification/replay readers. Modified: the native semantic policy, the
initial-State local-Object binder, and focused tests. Superseded: a full model
repair solely for one accepted, unambiguous bare local ID. Retired/deleted:
none. Preserved: historical migrations and failed receipts, the v159 run,
authorization, identity/State/Goal authority, atomic publication and the
existing repair path. No new schema, migration, config or background work is
introduced; the accepted local-reference behavior changes as described above.
The consumer scan found the accepted `local_to_object_ids` producer in shared
identity sessions and `resolve_initial_state` consumers in the native batch
runner and the older provider staging paths. They share the same unique-only
binder; no second normalizer or dual-read path was added. The native policy is
loaded by the provider's joint request builder. The response writer,
persistence readers, Retrieval, evaluation adapters and public snapshots keep
their existing contracts; only the saved replay readers are new. Current and
journey records carry the experimental status; the decision and learning records
capture the unique-ID
boundary and semantic regression during full repair. No TODO status changed
because no cleanup was deliberately postponed by this branch.
