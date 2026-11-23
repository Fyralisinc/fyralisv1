# Why the Learning/Goal qualification gate missed the live failures

This is a read-only investigation of the current failed qualification and its preceding native
gate. No application fix, model call, database write, allowance change or paused-run continuation
was performed during the investigation. New files are diagnostic artifacts and this analysis.
The new live qualification itself made one earlier contact, stopped after 400.40 seconds and
retains an unknown-input charge. That charge is not zeroed or reused. Cold replay was interrupted
at the user's request; this report does not claim that the latest run passed it.

## Conclusion

The preventable failure is in composed input construction and its tests. The native Goal path
has no single enforced rule that all legal read transitions produce a bounded, complete model
view. Different decisions independently control discovery limits, State selection, compaction,
the final packet limit and delivered-state tracking. Their local limits do not compose.

The tests proved selected components and scripts, but not every actual request producer through
the complete read/Search/phase-transition path at scale. The strongest scale fixture explicitly
chose the branch containing the fix. Scripted integration drivers also used private typed turns
to decide their actions, which can conceal defects in what the model actually receives.

Calling that collection of checks an extensive system hardening audit overstated its coverage.
The latest packet failure was deterministic and reproducible without another model call. A
passing preservation manifest, generated-schema snapshot and union of successful test runs did
not establish that the composed operation was ready for another paid qualification.

## Executed evidence

Evidence is under `artifacts/alpen-learning-handoff-live-20261030-01/`:

- `packet-active-search-investigation.json` and `packet-active-search-bodies.json`: reconstructed
  the frozen Next request and active Search using the saved receipt. Initial turn digest exactly
  matches the original attempt (`33213705...4888a`); recomputed Search request/result must match
  the saved receipt. The native packet grows from 91,390 to 337,087 characters, against 100,000.
  The working State grows from 6 to 163 entries across 29 Objects. The State field alone is
  269,457 characters. There are zero selected-facet IDs. The probe used server-enforced read-only
  PostgreSQL plus the existing SQL write guard: 328 statements, no row locks or provider calls.
  Only the already-matching Search journal write was replaced by a validating read-only witness.
- `packet-active-retry-investigation.json`: after the failed construction, a second native read
  returns an 18,698-character `pending` response with empty context/catalog deltas and no schema.
  This reproduces advanced delivery state after a response that never passed the output guard.
- The original `packet-investigation.json` was a weaker reconstruction: it restored Search
  evidence but omitted active State expansion, producing 117,900 characters and only 6 entries.
  It reproduces a failure but understates the original path. The active-search reconstruction
  above supersedes its quantitative explanation; the older receipt remains evidence.
- `codec-investigation.json`: a valid current State context constructed with Python tuples
  cannot decode its equivalent strict JSON arrays. A strict control without a before-validator
  accepts the arrays; adding a pass-through before-validator reproduces the tuple errors.
  This is a separate public/saved-turn decoding problem, not the live packet abort's cause.
- The private original `calls/events.jsonl` records the exhausted-Search response, the exact
  rejected/corrected Goal submissions and the host abort. `call-0001-request.json` confirms
  that the contradictory null-budget instruction was actually delivered.
- `investigation-runtime-preservation.json`: all 1,668 executable candidate hashes still match
  the qualified candidate. This failure is not explained by a missing merge between the tested
  and paid runtime. Frozen runtime hashes are verified by the diagnostic adapters.

The successful latest Learning publication contains three capability versions, with explicit
vendor/proposal limits and no outstanding support review in their returned views. Its research
submission is accepted on the first attempt. Goal Gap publishes after one citation correction;
Next fails before publication. These successes do not make the entire conversation rejection-free.

## 1. The Next packet has four independent policies instead of one bounded model view

The actual Next producer in `app/goal_next.py` makes a non-product Question with one Search round.
Its generated question asks for the next useful commitment and does not ask for original-source
verification. That is a normal active producer, not malformed input.

The relevant policy chain is:

1. `semantic_loop/runtime.py::_read_initial_object_state` gives Goal questions a small initial
   State search: 12 Objects, 32 entries and 16,000 statement characters.
2. `runtime.py::_search` uses ordinary non-product Question discovery after Search. **Each query**
   can admit 128 Objects, 256 entries and 100,000 State characters. The two actual questions merge
   their discoveries. The initial small envelope is not reapplied to the accumulated model view.
3. `_object_local_state_contexts` applies the ranked detailed-entry packing branch to non-Question
   modes. This Question path exposes the expanded current entries. The Next request also has no
   product-selected entry IDs. Search candidates therefore become model State bodies.
4. `runtime.py::_turn_request` supplies a whole-input limit only for product questions. Next's
   `max_input_characters` is None, while the native Goal renderer independently assumes 100,000.
5. `providers/codex_cli.py::_goal_reasoning_tools.current` switches to selected source leads only
   when `requires_originals(question)` is true. It is false for the generated Next wording.
   `fit_source_leads` receives an empty list and performs no rendering or fitting at all.
6. The nominal fitting snapshot is not the final response. On exhaustion the builder adds
   `initial_originals_to_check_before_answer`, which is 13,443 characters here. Its fixed reserve
   for every extra field is only 8,192 characters. This is a second, independent budgeting hole.
7. The final assertion catches the oversized host output and aborts the conversation, after
   the model has already paid to perform the legal Search.

The deepest implementation error is treating candidate acquisition as permission to materialize
all those candidates in model input, then applying a separately inferred size rule at the end.
Question wording and a product feature flag are controlling resource guarantees that every
native Question requires. The existing State selection and packet-fitting machinery is present,
but is not consistently wired to this producer and transition.

Raising the limit or adding another cache would not resolve that ownership problem. One existing
Question projection must select a bounded working view after every acquisition, preserve the
larger authorized candidate pool for later reads, and budget the exact final native envelope.
Original permissions, required State dependencies, current versions, relevant comparisons and
material contrary information must remain checked. Omitted navigation must not become a claim of
absence or a deletion from canonical knowledge. A blind `selected_only=True` change is unsafe:
this actual Next request has zero selected IDs and would silently drop all State.

The opposite edge is already visible in the same live trace: initial Gap delivery emits
`source_leads: []`, reports six omitted candidates and removes `object_local_states`. Thus the
two branches can expose everything or no facet navigation depending on wording and an absent
selection. Canonical knowledge is not deleted, and the disclosure is present, but useful State
navigation preservation has not been proved. The test's manually supplied 20 IDs hid this gap.
Request nominations and the actual post-acquisition selected working set must not be conflated.

## 2. Exhausted Search is represented ambiguously

The latest Goal Search count goes 1 → omitted in `_provider_payload`, because Search is no longer
in `allowed_tools`. `ReconciliationDelta` correctly encodes removal as `replace: null`.
However, the shared Learning prompt explicitly says a null `remaining_search_rounds` means Search
shares the overall 128-tool allowance. The same conversation receives that instruction and the
Goal null value. Removing Search from `allowed_tools` supplies a contrary signal.

The model then asks for another Search and is rejected. This proves conflicting host guidance,
not which signal caused the model's decision. My earlier description of this as solely a model
mistake was too narrow. Keep Goal exhaustion explicit as zero, keep Learning's existing open-depth
meaning scoped to Learning, and test the merged model-visible view across Learning → Gap → Next.
The canonical allowance guard should remain. No additional searches need be authorized.

## 3. The citation correction is a different category

The intervention for Anne cites two original sections. One section, `h_fa348...`, was already
read and appears in the intervention basis but was omitted from the factual prose's citations.
The contract explicitly requires every intervention basis to occur in a factual segment.
That rule was present in the delivered guidance. Admission correctly rejects the inconsistency.
The next submission adds the missing citation to the first factual paragraph and preserves the
intervention and operational qualifications, including the 275 MB evaluation cost.

There is no evidence of a withheld source or missing identity in this incident. It is an authored
cross-field omission under the current contract. The data model makes the model maintain two
overlapping support lists. The feedback reports a general issue code instead of the exact
condition/intervention path and missing reference. Earlier component tests cover rejection but
do not complete this exact multi-source omission through native correction and publication.

Do not automatically attach an uncited source to arbitrary prose or drop the intervention to
make the guard pass. The simpler core design is to author a grounded fact once and derive its
public factual presentation. `answering/service.py` already projects structured Goal Outcome
fields into factual segments with their own citations. Reuse that pattern for explicitly
grounded Goal Gap fields: render the authored intervention reason with its own basis, retain
additional factual prose/qualifications, and perform admission against the actual compiled
factual output. This makes the duplicated citation bookkeeping host-derived. It does not add
sources to an unrelated claim or infer support from a mere mention.

Prove that small pure projection core before changing current contracts. Keep current admission
until the replacement establishes equivalent issued/read/source/Person controls and visible
factual grounding. Old released receipts remain byte-exact; a new rendering policy needs explicit
current provenance. Precise path/missing-reference correction remains necessary for genuine
invalid or unsupported proposals. No test can establish that an LLM will never misinterpret a
source; deterministic compilation can eliminate this representational inconsistency.

## 4. Failed packet construction advances delivery state

`current` updates the context delta, record catalog and schema/guidance delivery markers before
checking final size. The failure therefore leaves its session cache claiming that the large
context was supplied. A retry returns empty deltas even though the failed packet was never usable.
The live server aborts on the host defect, so this bad retry was not observed in the paid run.
The callback behavior is nevertheless reproduced without a model.

Make construction a preview of the existing delivery state. Adopt the updated state only after
the full response satisfies its contract. Existing explicit refresh handles genuinely lost
client context; it should not be needed to repair a failed local build. This needs no new cache.

## 5. Schema snapshots and typed fixtures miss a real codec behavior

`ObjectLocalStateContext` has a before-validator for historical `summary` input. In this runtime,
that validator also makes strict JSON arrays fail tuple validation for current `entries` and
`historical_states`. Python tuple construction passes. Generated JSON Schema still describes
arrays, and `check_contract_snapshot.py` only compares that schema with a checked-in snapshot.

The observed failure affects strict saved-turn/public contract decoding. Some evaluation scripts
already use `strict=False`; the investigation has not established that canonical database replay
uses this defective decoding path. Do not label all production replay broken. Add executable
current/historical JSON roundtrips at the affected seam, then repair the historical-field reader
using existing alias/codec machinery while keeping strict current inputs and duplicate-field
rejection. Do not relax the base Contract or apply `strict=False` broadly.

## 6. Two earlier gate failures remain unexplained

The cleanup test lost an immediate zero-client assertion after successful publication/cold proof;
the Goal test reported lease loss. Both later passed. Their original diagnostic state was not
captured before the temporary databases were retired. A later successful run cannot identify
the backend that existed at cleanup or which lease fence failed. Autovacuum, clock changes or
competing owners are possibilities, not established causes.

The tests need to capture backend PID/type/state and exact OID before retirement rejection, and
lease owner/generation/refresh ID/expiry/database time at fence rejection. Keep the rejection
controls; do not force disconnections, lengthen allowances or filter unknown clients to get green.
These are open reliability findings, not cleared defects. The next qualification decision must
not collapse failed-then-passed runs into a simple readiness claim.

## Why the previous audits missed these problems

1. **Coverage followed incidents rather than production variants and transitions.** The large
   fixture deliberately sets selected IDs, a 40,000-character limit and wording containing
   “using original sources.” It tests the compacted branch. It does not construct the actual Next
   producer, execute its legal Search and assert that the resulting response fits.
2. **Component limits were mistaken for a complete-operation bound.** Search result size,
   initial State size, lead count and a guessed overhead were tested separately. The emitted
   packet and the accumulated State after a sequence did not have an independent invariant.
3. **Scripted actors could see more than the real model.** The SDK driver calls
   `answer_model.deliberate(self.native_goal.turn.current_turn())`. It obtains the private typed
   turn and valid references rather than deriving every action from emitted MCP data. That is
   useful for store mechanics but cannot prove the delivered contract is sufficient/unambiguous.
4. **Many fixtures start with valid typed objects.** They bypass raw JSON readers, missing/zero/
   null distinctions, real defaults and independent multi-source support choices.
5. **Happy publication/replay and selected rejection tests left failure transitions open.** The
   delivery cache after failed construction and partial Learning/Gap success before Next failure
   were not covered by the same executed native sequence.
6. **The preservation gate was credited beyond its role.** Hashes, named assertions and existing
   test nodes prevent silent loss of earlier behavior. They do not prove that missing variants
   or invariants have tests. The contract snapshot checks API drift, not executable decoding.
7. **Successful rechecks diluted unresolved failures.** The 198-node union had successful proof
   for every node but no uninterrupted green run and two unexplained failures. Caveats were
   recorded, but proceeding to another paid test still left deterministic coverage gaps open.
8. **The live experiment did not test semantic reuse cleanly.** Discovery was oriented to two
   borrowing/distributor Goals and selected Turnkey research; the callback targeted the separate
   SRE Goal. This stresses shared mechanics but does not establish that the learned capabilities
   improve that Goal's Next decision. Eligibility alone was insufficient experimental design.

The prior fixes were not all ineffective: latest Learning publication and early handoff improved.
The inference from those fixes to a hardened composed system was the problem. Earlier incidents
already showed missing contracts, codec mismatch and omitted producer paths; the shared lesson
should have become transition-level executable tests before more live exploration.

## Replacement verification approach

The implementation/testing sequence and exact acceptance conditions are in
`docs/plans/learning-native-hardening-20261030.md`. Use existing pytest, native MCP tests, canonical
writers, journals, delivery deltas and saved traces. Do not add another reviewer, cache framework,
dependency registry, service or broad unrelated suite.

Live tests should evaluate semantic choices after the host contracts are demonstrated. They should
not be the first way to exercise a default request producer, discover a zero/null contradiction,
decode a saved context or serialize a legal Search result. Complete prevention of novel semantic
model errors is unproven; deterministic host-caused failures can be gated before inference.

This investigation covers the named Learning/capability/native Goal failure families and concrete
shared consumers examined above. It is not a claim to have verified every future company workflow,
every input sequence, production operation or the unresolved lease/cleanup causes.
