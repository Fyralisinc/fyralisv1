# Selective State: deeper producer-to-consumer audit

## Conclusion

The prior explanation, "selective retrieval exists but assimilation does not consistently use it,"
was incomplete. Reusing that mechanism without repairing its downstream assumptions would preserve
an actual correctness defect. The system sometimes confuses permission to update an Object with
proof that its complete State has been loaded.

This read-only investigation follows the actual selective producer through merging, prepared reuse,
final routing, admission and delivery. It adds executable counterexamples rather than inferring
reliability from component existence or final output size. It changes no runtime or policy.

## 1. A partial discovery result is reused as a complete direct read

Actual affected functions:

1. `PostgresObjectLocalStateStore._pack_lexical_rows` creates a selected-entry target but does not
   set its `write_scope`; `ObjectLocalStateTarget` defaults to `direct`.
2. `runtime._merge_state_discovery` preserves a newly encountered target as supplied.
3. `_load_prepared_state_targets` treats `direct` and `affected_existing` targets as complete,
   despite its own comment that discovery-only partial targets need loading on promotion.
4. `advance_identity_context` calls this machinery when a Search/lookup adds direct roots.

Executed production-function counterexample:

| Boundary | Full membership IDs | Loaded entry bodies | Result |
| --- | ---: | ---: | --- |
| Complete fixture | 2 | 2 | Both entries available |
| Actual lexical pack with one-entry budget | 2 | 1 | Target says `direct` |
| Merge, then prepared promotion | 2 | 1 | Owner is not requested from the store |
| Fresh direct load of the same owner | 2 | 2 | Both entries returned |

Fresh and reused reads disagree. The store is an explicit in-process double; the packing, merge
and prepared-loading functions are actual production code. Database authorization, publication
and an occurrence in Alpen were not executed or established by this probe.

The deeper mistake is using **write scope as a completeness marker**. Those are separate facts.
The existing complete membership list and partial body representation make the distinction visible;
the reuse predicate does not honor it.

This matters beyond retrieval. `admission.bind_object_states` preserves full membership but builds
duplicate dimension/statement maps from loaded bodies. The writer independently reloads prior
State and checks duplicate dimensions, so missing context can cause a late rejection. It does not
independently repeat admission's duplicate-statement check. It is unsafe to replace whole-State
loading with partial bodies while leaving these consumers unchanged. Untouched knowledge is not
proven deleted by this counterexample; it is missing from the reasoning/admission view.

The existing scope-extension fixtures load a newly found owner with seven entries, with no prior
truncated discovery target. They prove useful reuse behavior but do not combine the actual partial
producer with later promotion. This is the specific test blind spot, rather than a generic absence
of enough tests.

Receipt: `artifacts/assimilation-dependency-boundaries-20261028/selective-state-boundary-result-root.json`.
The preserved `b01` receipt has an incorrect decorated-function source-file attribution; `b02` and
the independent root rerun correct it with `inspect.unwrap`. Earlier evidence is retained.

## 2. The intermediate selectors can discard the final selector's preferred fact

Synthetic constant-data SQL uses the current ordering, followed by actual eligibility, packing,
merge and final routing helpers. The universe has 21 genuinely reference-linked nonseed owners,
matching the large-graph branch, and 56 seed owner IDs.

- With 1,025 unrelated seeded entries, the 1,024-row SQL shortlist excludes a relevant nonseed
  entry. The complete-pool final router selects that entry through lexical and relationship
  matches; SQL → packing → merge removes its opportunity to do so.
- With only 33 eligible rows, SQL retains the relevant entry but the intermediate 32-entry pack
  removes it. The final router again cannot select its preferred candidate.
- The late-authorization witness models denied support occupying the raw shortlist, with an
  independently authorized matching entry beyond it. The eligibility/packing helpers return no
  targets, `selection_truncated=False` and no omissions. The author-facing assimilation contract
  has no corresponding State-discovery coverage field; the turn's State truncation field is
  propagated for question mode only.

These are bounded-recall and coverage defects/limitations, not evidence of a security bypass or
an observed Alpen omission. Explicit reads and protected correction/synthesized roots can rescue
particular cases. The SQL is an equivalent constant-data ordering query rather than the entire
production table query; source authorization is modeled by the supplied visible-entry map.

The initial `01` visibility fixture shared one Evidence ID between the hidden prefix and the
claimed visible target. That was insufficient to demonstrate a consistent permission scenario.
The corrected witness uses distinct private/public support and an explicit independently visible
target. Version `02` failed before database access because its SQL-binding check compared a
lowercased string with mixed-case needles. Version `03` fixes that diagnostic check, preserves its
failure receipt and passes. This is why model-free synthetic witnesses still need independent review.

The earlier numerical ranks are not forwarded into the final selector. Exact intermediate parity
can therefore preserve a policy that blocks the later policy's discovery. A single candidate union
must retain independent source attribution, fairness and authority; it must not mean pooling votes
or bypassing protected reads. No such runtime change was made here.

Receipts: `artifacts/assimilation-dependency-boundaries-20261028/seed-priority-starvation-03.py`,
its JSON receipt and the independent root rerun `seed-priority-starvation-root-final.json`. Only
server-enforced read-only SQL over constants in the maintenance database is used; no company
database is queried or modified.

## 3. Selecting one current entry does not bound support-history work

`_visible_entry_records_at_snapshot` does request particular entry IDs. That part of selective
loading is real. However `_active_entry_rows(include_content=True)` also loads their EXTEND ancestry
through `_support_ancestors(include_content=True)`, selecting full historical record fields.
`_entry_support_closure` needs lineage/scope/dimension and support/grounding metadata, not all those
historical statements, capabilities and display fields.

The 64-Evidence bound limits distinct support IDs, not revision depth. Executed closure-valid chains
at depths 1, 10, 100 and 1,000 all contain one distinct Evidence ID and pass. Compact lineage metadata
produces the same support result. Unchanged statement/participant revisions are rejected elsewhere;
changed supported wording can retain the same Evidence, so distinct support count still does not
bound accumulated history. These synthetic chains were not published.

This proves an unbounded work dimension in the current read shape, not its current contribution to
Alpen's latency. Do not add a destructive history cap or discard proof. The existing support-only
projection is the first justified reuse point; any further normalization needs measured history
shape and preservation proof.

## 4. Reuse and delivery remain broader than the actual change

The independent pure-function probe establishes:

| Change | Same complete routing receipt? | Work repeated |
| --- | --- | --- |
| Reverse identical candidate membership | Yes | Signal tokenization and scoring |
| Change only `entry.effective_at` | Yes | Five tokenizations and signal scoring |
| Add one belief to an Object | Delivery remains correct | Re-emits both old and new beliefs |

The latter witness retransmits 5,700 unchanged answer characters for one short addition, within
the ordinary text allowance. `ReconciliationDelta` computes record/field deltas, but a changed
`current_beliefs` list is replaced wholesale. This is a delivery-efficiency gap, not a claim that
every tool repeats all State or that this explains the host-time target by itself.

The scorer compares candidate tuples and complete entry records for pure-feature reuse. Runtime
uses both entry-ID and entry-version-ID ordering recipes; representation-only changes can therefore
miss reuse. Current authority and presentation metadata must still refresh; their equality is not
the same dependency as text-token equality. These witnesses prove unnecessary computation, not
another semantic omission beyond the known global name mask.

Receipt: `artifacts/assimilation-dependency-boundaries-20261028/view-dependency-result-final.json`.

## What was examined without establishing another defect

Signals are ordinarily sorted by ID; required/retained handles are sets; no-match candidates do
not consume detail slots. Genuine new matches changing bounded competition are expected. No
separate semantic-loss defect was proven there.

History anchoring pools all trigger text for each owner and prefix-truncates at 8,000 characters.
A long early source can displace later text. This is an explicit heuristic requiring a stated
historical-recall expectation, not a newly proven violation. Do not claim every concern is a bug.

## Why this is deeper than the preceding audit

The relevant checks are now about the meaning of each boundary, not whether a named feature exists:

- Does a partial producer's actual output satisfy a consumer's completeness assumption?
- Can a preselector discard a candidate that the actual final policy prefers?
- Does an empty read mean absent knowledge, or insufficient visible recall?
- Does an output/support cap bound the work that the operation performs?
- Does a canonical metadata change require recomputing immutable text features?
- Does the advertised delta avoid retransmitting an unchanged entry inside a changed Object?

Prior tests often constructed the consumer's expected input directly. They proved its behavior on
that assumed input but missed what the real upstream producer emits. Existing-output parity also
preserved the old global name mask and intermediate selection policies. These are concrete oracle
and composition blind spots. More tests of the same shape would not close them.

## Correction order and proof still required

1. Repair completeness on the actual lexical producer → merge → promotion boundary. Preserve current
   visibility; do not infer broader write permission from the repair. Prove fresh/reused exactness,
   explicit read counts, hidden-sibling preservation and duplicate conflict handling.
2. Correct global name masking, then retire redundant candidate selection only with recall,
   source-fairness, correction/protected-entry and explicit coverage controls. An empty partial
   read must not masquerade as complete absence.
3. Separate compact membership/conflict/support metadata from selected/touched full bodies across
   admission and the writer. Retain full capability and predecessor validation where required.
4. Reuse pure features by their actual inputs and tighten belief delivery using existing deltas;
   preserve current authorization, transaction invalidation and old receipt compatibility.
5. Verify these exact mixed paths through the native boundary, correction, publication and cold
   recovery, then measure the complete actual-data operation. Synthetic witnesses do not qualify
   first-attempt model behavior, a production error rate or a sub-45-second result.

No runtime repair, migration, configuration change, paid call, company API call, company database
write, new database copy or paused-run resumption occurred. Added only diagnostic scripts/receipts
and records. Existing failed receipts and the previous partial implementation remain. Both owned
Alpen proof copies were already retired; no new database consumer remains. Decisions/TODO are not
changed into an adoption/deferral claim. The last complete saved-choice host result remains 77.892
seconds; this audit does not attribute every second or establish a universal bug-free boundary.
