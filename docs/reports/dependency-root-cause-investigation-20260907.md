# Dependency failure: investigation of the actual model input — 2026-09-07

## Finding and correction

The earlier diagnosis confused runtime context with the actual model input. It said Assimilation
received both the original policy and ownership transfer. **The saved physical prompt proves it
received only the ownership transfer.** The policy was present in the runtime request, then excluded
by its model-Evidence allowlist. The provider serialized that allowlist correctly.

The core mechanism is two losses in sequence: formation compressed a general responsibility rule
into its current instance, and correction withheld the original rule because the entry's owner was
classified as a direct write target. Write scope is incorrectly acting as a proxy for which old
Evidence is needed to understand a change. QA subsequently treated the resulting incorrect State
as the current answer, despite receiving the original policy itself.

This supersedes the Assimilation localization in `dependency-live-embeddings-20260907.md` and the
associated journey/learning note. The 5/6 semantic score, call counts and failed State remain valid.
No runtime or prompt was changed; no provider or database call was made during this investigation.

## Evidence and method

Run: `artifacts/evaluation/dependency-live-embeddings-v1/live-20260907T045938Z`.
Verified every original manifest hash and reproduced **all 19 physical prompt files byte-for-byte**
from their saved typed requests using the current provider renderer. Compared runtime context,
model-Evidence allowlist, actual `record_catalog`, State payloads, output calls and persisted State.

Executable offline audit and result:
`artifacts/evaluation/dependency-live-embeddings-v1/investigation-20260907/{audit.py,audit.json}`.
The audit also runs the existing State-context and Evidence-selection functions twice with identical
source records and predecessor State, changing only Team North's write-scope classification. This
is an input-projection experiment; no model output is generated and no write authority is changed
in any real run. It is not a suggested workaround or live proof of a fix.

## 1. Formation loses the policy's applicability to future owners

Physical call11 includes the complete source:

> Whichever team owns Birch Service is responsible for Release Checklist.

It saves these two answers under Team North:

- Team North owns Birch Service under the approved ownership policy.
- Team North is responsible for Release Checklist because Team North owns Birch Service.

Birch Service gets an active-status entry. Release Checklist has no entry. The universal ownership
rule is not separately represented or explicitly retained in a stable relational statement.

The saved explanation is useful but weaker than the original rule. A current assignment made
because North owns the service does not necessarily say every future owner automatically inherits
it. Two policies can produce that same current summary: responsibility always follows ownership,
or North was assigned because it was the owner and future transfers need separate decisions.
The original source disambiguates them; the compressed answer does not do so explicitly.

Thus formation has retained the present answer more reliably than the rule needed to recompute it.
This does not require a new graph or schema to express: the existing natural-language State can
represent the explicit policy. The failure is what was selected and preserved.

The prompt says to preserve explicit policies (`prompts.py:264`) and apply known consequences
(`prompts.py:158`). It also stresses one predicate per owner (`prompts.py:119`) and says not to infer
general rules (`prompts.py:270`). Those last instructions can encourage instance-focused storage,
but the first distinguishes explicit policies from learned generalizations. **The exact instruction
that caused the formation choice is unproven.** Claiming a specific phrase caused it would need a
controlled live prompt comparison.

## 2. The correction path excludes the original policy

The transfer record explicitly mentions Birch Service, Team North and Team South. They become direct
State targets (`runtime.py:2087`, `_object_state_target_ids`). Both existing State owners—Birch
Service and Team North—therefore have `write_scope=direct`.

The causal code chain is:

1. `_object_local_state_contexts` (`runtime.py:2468`) exposes observed predecessor supporting Evidence
   handles during Assimilation only for `affected_existing` and `referenced_close_only`. For direct
   targets, it emits an empty tuple—even if the source is already in access-checked runtime context.
2. `_turn_request` (`runtime.py:808`) derives its required recall handles from those fields. Empty
   supporting handles mean the original policy is not marked required.
3. `_initial_model_evidence_handles` (`runtime.py:2574`) admits the trigger, explicit previous source
   revision, reconciliation basis and required handles. This new ownership decision is a separate
   source item, not a source revision with `previous_evidence_handle`. The initial policy is omitted.
4. `_compact_record_catalog` (`codex_cli.py:1460`) filters raw context Evidence against that allowlist.
   Consequently physical call12 contains only the transfer. The Release Checklist Object descriptor
   is also filtered out, though its name remains inside the saved State statement.

This is not random retrieval ranking, a token-budget eviction, an inaccessible source, or an
embedding miss. The runtime has both records and reports no retrieval truncation. A deterministic
scope condition discards the policy at the model boundary. The latest embedding path does not
bypass this gate: finding State candidates does not make their Evidence model-visible. Its current
State hydration path also does not automatically hydrate each current entry's complete basis
(`runtime.py:1802`); historical/neighboring sources are handled separately.

## 3. Why the other cases passed, and the decisive offline control

| Correction case | Original policy in runtime context | Original policy in physical prompt | Has an affected-existing entry |
|---|---|---|---|
| Relative deadline | Yes | Yes | Yes |
| Conditional blocker | Yes | Yes | Yes |
| Partial unblocking | Yes | Yes | Yes |
| Delegated responsibility | Yes | **No** | **No** |
| Dependency substitution | Yes | Yes | Yes |
| Fixed date control | Yes | Yes | Yes |

The passing cases' indirectly affected entries pull the original source into the model allowlist.
In this fixture, several facts share that source, so one affected entry can incidentally provide
policy context for other directly touched entries. That makes success depend on where State was
stored and which Objects happened to be mentioned together.

The offline role control holds the actual records and predecessor answers fixed:

- Team North classified `direct`: wire sources = change only; policy absent; three Object descriptors.
- Team North classified `affected_existing`: wire sources = initial + change; policy present;
  Release Checklist's descriptor is also present, for four descriptors.

The original direct result is reproduced exactly for the Evidence allowlist/catalog. This proves
the information boundary depends on write scope. The six-case correlation supports the diagnosis,
but does not alone prove a corrected live model will always apply the rule correctly.

The architectural defect is the coupling: **what an update may change is being used to decide what
it needs to understand.** More direct participation can produce less reasoning context.

## 4. Why uncertainty was saved, and why repair did nothing

Without the general policy, the model sees: North owns the service; North has checklist
responsibility because it owns the service; ownership transfers to South. It removes North's
responsibility but declines to establish South's. This is consistent with conservative scope
interpretation of the incomplete packet. It is not evidence that the model ignored a fully visible
universal rule during Assimilation.

The resulting paragraph is still false/incomplete relative to company Evidence: it says the new
responsibility is not established even though the original policy and transfer entail it.
`support_mode=extend` correctly retains the old policy's provenance in storage. **Preserving a
support ID does not mean the model read that source or the new statement follows from it.**

Admission checks issued identities, temporal/source authority, prior support, write scope and
operation structure (`admission.py:874` onwards). It does not independently prove this natural-
language implication. The response satisfies those checks and commits on its first call.

The new repair obligation only runs when a proposal enters repair (`runtime.py:3374`). Here there
was no rejected proposal, no dropped dependent REVISE, no exhausted repair allowance and no
partially committed sibling. Repair improvements cannot repair a semantic error that never enters
repair. Raising the repair limit would do nothing for this receipt.

## 5. QA is a separate propagation failure

Physical call13 really does contain both sources, including the universal policy. It also contains
the current State saying the new checklist owner is unresolved. Unlike call12, QA has no missing-
policy projection problem.

Its trusted instructions tell it to answer current questions from complete relevant State, cite all
State support, and avoid adding details absent from State (`prompts.py:361–367`). The answer repeats
the State uncertainty and cites the supporting records. Those records contain enough information
to derive the correct result, but citation coverage does not establish entailment.

This is observed State-error propagation under a State-first answering policy. That policy is a
strong contributor supported by the actual prompt; the model's internal causal reasoning is not
observable. It should not be described as an inability to retrieve the source. Nor does adding
another copy of the source prove it would override the wrong State.

## 6. Why earlier checks missed it

- The first postmortem inspected `request.context.visible_evidence`. That is a runtime pool, not the
  final provider input. The physical prompt was already saved but was not compared. This was an
  investigation error, now corrected with exact byte-level reproduction.
- The new dependency/repair test deliberately kept an explicit launch rule and involved a related
  owner not named in the new signal. That exercised the favorable affected-existing recall path.
  Scripted models inspected internal requests, without testing whether an explicit universal rule
  survives live formation and the final direct-target provider projection.
- State embedding tests verify candidate exposure and replay; that does not prove full supporting
  meaning survives the later Evidence allowlist and provider serialization.
- Existing compaction/QA tests prove allowed-handle filtering and citation transport, not that a
  filtered packet is sufficient to update every dependency or that cited State is semantically right.

The older bounded-context decision DEC-228 deliberately favored current State plus triggers to
avoid failures from hydrating large provenance sets. Later mutation authority was generalized in
DEC-277, and embeddings expanded discovery. The scope-dependent read selection survived. The
retained repository history is a source snapshot at this line, so the original rationale for this
exact conditional cannot be attributed more narrowly than those documented decisions.

## What the evidence warrants next

1. Separate selected-entry reasoning context from mutation scope. For materially affected entries,
   ensure needed policy/basis meaning reaches the **actual provider packet**, within existing access
   and explicit budgets, regardless of direct versus affected status. Do not change write scope as
   the fix, indiscriminately expose all raw Evidence, or add an embedding-similarity admission cutoff.
2. Preserve explicit operative rules, their applicability and current conclusions in State. Do not
   collapse a universal policy into only today's assignee. This concerns representing stated policy,
   not asking Assimilation to invent learned generalizations.
3. Validate the handoff at the physical prompt boundary: same dependency with different direct-name
   bindings, explicit policy versus one-off assignment, unrelated controls, independent source
   records, and a State/visible-Evidence disagreement in QA. Then repeat a bounded live gate.

No implementation or live retest has been performed in this investigation. The deterministic
visibility defect is established. Whether its smallest correction also fixes live formation and
QA behavior remains a testable question, not a completed proof.
