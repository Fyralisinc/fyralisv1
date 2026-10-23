# Why the material-first run missed Turnkey and Morpho Midnight

Read-only audit, 2026-09-25. This examines the completed, isolated `gpt-6-sol`
pair in [the gate report](material-first-identity-gpt6-gate-20260924.md) and
[its frozen manifest](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260924-material-first/manifest-gpt6.json).
No model call, runtime, database, or paused production run was changed for this
audit.

## Finding

The candidate saw the relevant source text and even looked up both names. The
loss occurred when it selected its **material agenda**: it recorded Alpen-owned
State from each of the four Turnkey meeting sections, but no Turnkey-owned or
Morpho-owned item and no Goal. It later submitted no new-Object decision for
either name. Identity accepted that narrower submission, and the final State
coverage check could only test the items the model had declared. The run thus
completed structurally while omitting the external organizations and native
Earn pursuit.

This identifies the failure path. It does not reveal the model's private reason
for choosing those items or isolate prompt wording from ordinary variation in
one paired run.

## Trace through the first batch

1. **Source present.** S1–S4 in both saved `call-001-request.json` files contain
   the same four meeting-section texts as the frozen starting database. S1
   discusses Morpho Midnight deploying on Alpen and a possible Turnkey recipe;
   S3 contains Michael Lewellen's planned native Earn product, possible later
   Alpen inclusion, and explicit non-promise. S4 describes Turnkey's enduring
   API business. The S1–S4 source contents were compared byte for byte; they
   were not missing or truncated in the candidate request.
2. **First selection.** The candidate's first `material_batch_result` contains
   14 active intents, all `state`. Each of S1–S4 has one intent with
   `owner_label: "Alpen Labs"`: Alpen's Bitcoin-backed borrowing/cookbook
   opportunity, privacy concern, partner concern about Turnkey's TEE, and
   Alpen's rollup architecture. It has no Turnkey or Morpho owner and no `goal`
   item. The later material repair changes unrelated Jira owner labels, not
   S1–S4. The wire permits up to 64 intents and both `state` and `goal`; batch
   two demonstrates multiple intents for a single source.
3. **Lookup happened.** The candidate's first-batch
   `workflow_assimilation.shared_identity_sessions.lookups_json` contains
   `S1: ["Alpen Labs", "Turnkey", "Morpho Midnight", ...]`; S2 and S4 also
   include Turnkey. `prepare_material` automatically looks up declared owner
   labels, which at S1–S4 were only Alpen Labs. The extra Turnkey/Morpho lookup
   therefore came from the model's later identity work. Recognition and lookup
   did not become a creation proposal. Neither name existed in the zero-batch
   Object registry, so an existing-Object match could not resolve them.
4. **Identity accepted the omission.** The candidate's sole first-batch
   `identity_batch_result` is `accepted`, with zero new S1–S3 bindings and one
   S4 binding to preexisting Alpen. It reports no unresolved S1–S4 mention.
   The completed candidate registry contains neither Turnkey nor Morpho
   Midnight; its only newly created Object is `bitcoin-fullnode`. In contrast,
   the matched control created Morpho Midnight and Turnkey from the same frozen
   batch. Candidate creation was not rejected by the identity service; it was
   not submitted for these names.
5. **Final check inherited the omission.** The candidate staged Alpen State
   mentioning a possible cookbook and partner TEE concern, but no Turnkey or
   Morpho Object State, no durable native Earn State, and zero Goal versions.
   The coverage function loops over `status["active"]`, the model's declared
   intents. It checks citation and owner coverage for those items; its own
   docstring says it cannot decide whether the initial agenda was complete or
   true. An omitted Turnkey/Morpho/Earn item therefore creates no coverage
   error.

The control produced a Turnkey Object, Morpho Midnight Object, relevant
Turnkey State, and one recipe-related Goal. It also represented the native
Earn plan only as State, so **both** arms missed the planned Earn Goal. The
candidate missed more: the underlying external identities and Earn State.

## What this rules out

| Proposed explanation | Audit result |
| --- | --- |
| The model did not receive the meeting text | Ruled out by the saved first requests and source comparison. |
| The model never noticed or searched the names | Ruled out as stated: the first-batch lookup ledger records Turnkey and Morpho Midnight. |
| They were already available as exact Object candidates | False: neither Object existed in the frozen starting registry. A missing hit was expected. |
| The host could not create them | The matched control created both through the trusted identity service. |
| The candidate was limited to one intent per source or had no Goal type | False in the schema and observed second-batch use. |
| The host rejected a Turnkey/Morpho creation | No such candidate rejection appears; its first identity apply was accepted without those creations. |

## Causal interpretation and next proof

The material-first contract asks the model to name material owners before
identity resolution and then resolve only those owners. The candidate chose
Alpen-centered excerpts from mixed-speaker meeting sections. Its manual lookup
shows that this was **not** simple name blindness; it failed to promote those
names into material subjects and durable identity decisions. Because the host
validated only the model's selected list, it could not recover omitted source
meaning. The precise contribution of prompt wording versus model variability
is unmeasured.

The smallest useful next gate is a frozen, independent check of source
material **before** identity and State coverage: test whether a reviewer can
recover the enduring Turnkey/Morpho subjects and tentative Earn/recipe pursuits
from S1–S4 without being shown the candidate's agenda. Compare that against
the current candidate on the same sources/model conditions, including
additional matched repetitions and call cost. Do not promote another
self-reported agenda guard merely because every declared item was persisted.

## Evidence pointers

- Saved first requests and review events:
  `qualification-20260924-material-first/{control,candidate}/two-gpt6-*.calls/call-001-{request.json,review.jsonl}`.
- Candidate first-batch identity session:
  `fyralis_identity_material_candidate_20260924_02`, batch
  `41f850cb3e80f72d3449fad64abb13a9`, `lookups_json`.
- Starting and completed registries:
  `fyralis_alpen_fallback_preflight_20260924_01`,
  `fyralis_identity_material_control_20260924_02`, and
  `fyralis_identity_material_candidate_20260924_02`.
- Frozen candidate code:
  `candidate/runtime/src/fyralis/providers/codex_cli.py` material-first prompt
  near line 647 and coverage function near line 4318;
  `candidate/runtime/src/fyralis/app/shared_identity_batch.py` material
  preparation near line 1027;
  `candidate/runtime/src/fyralis/providers/identity_batch.py` material-intent
  schema near line 82.
