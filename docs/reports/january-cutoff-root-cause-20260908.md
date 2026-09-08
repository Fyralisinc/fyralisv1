# January cutoff omission: source-to-State investigation

Date: 2026-09-08. Investigation checkout: `codex/knowledge-preservation`, HEAD `cb017922`.

The preservation candidate omitted the January 8 reporting boundary while forming its very first
State proposal, even though the complete source was visible. It retained the review outcome and
discarded the source's separate claim about what had been recorded by the reporting boundary.
The runtime admitted that incomplete selection, counted the source as contributed, and subsequently
required review of the selected entries rather than coverage of the source's distinct useful meanings.

This is a demonstrated formation-and-coverage failure. It is not evidence that a stored cutoff was
later overwritten. The new policy improved some selections but did not establish reliable selection
of historical knowledge boundaries. Describing that implementation as having solved this requirement
would be incorrect.

## Scope and evidence

This investigation used preserved provider inputs and proposed operations, four-stage State
checkpoints, current code compared with the live implementation, and read-only PostgreSQL receipts.
It made no new provider calls, applied no State effects, and changed no runtime source or schema.

Full trajectories ran on frozen source digest
`ec50fecb2f77b59c944a696c162a18a481cb2bd6ea0cd8b0610330c7b67b0a7d`.
Their preservation policy was implemented at `6643fd03`. The later identity-exposure repair at
`cb017922` did not change that policy or the State admission implementation tested here. The later
final-runtime identity digest is not substituted for the original trajectory's provenance.

Preserved streams under `artifacts/evaluation/practical-company-story-v1/`:

| Stream | Directory | Assimilation physical calls |
|---|---|---|
| Candidate | `live-revised-20260908T160010172633Z` | 1, 6, 26, 48 |
| Revised baseline | `live-revised-baseline-20260908T160010241608Z` | 1, 7, 21 |
| Baseline final-stage continuation | `live-meaning-checkpoint3-20260908T162513Z` | 4 |

All 683 entries across their three saved manifests were verified against the saved SHA256 values.
The baseline required a continuation for separate runtime failures; it is not an uninterrupted run.
These are single stochastic trajectories per policy, not a general success-rate estimate.

Reproducible diagnostic artifacts are under
`artifacts/evaluation/knowledge-preservation-v1/january-cutoff-investigation-20260908/`:

- `trace_cutoff.py` and `trace.json`: exact relevant Evidence, issued State, proposals, checkpoints,
  context budgets, prompt hashes, manifest verification, and candidate terminal outcomes.
- `admission_probe.py` and `admission-probe.json`: constructed alternatives passed to the trusted
  binder using original issued handles, real Evidence/Object readers, and the first State snapshot.

## What the source actually says

The original source, `knowledge-11`, says:

> Kestrel Review's January review took five days with no owner assigned at entry. As of the January 8 report, no later review had been recorded.

There are two independently useful meanings:

1. The January review's reported duration and ownership at entry.
2. The January 8 report's stated coverage: no later review had been recorded as of that report.

The second is not simply a date attached to the first. It answers a different question: what did
that report establish about later reviews at its reporting boundary? It does not prove that a later
review never happened, that no other source knew about one, or that Fyralis itself had received this
information on January 8. The fixture's native source timestamps are in September 2026; January 8
appears in the source's historical business content. No year should be invented for that report.

Storing an expiration date of January 8 on the five-day review result would also be wrong: the
historical duration does not cease being true at the reporting cutoff. An attributed, source-scoped
statement can preserve the missing meaning without that mistake.

The source was presented as `wiki.page_with_block_children.children`, with an `attributed_report`
capability ceiling and no quality flags. That permitted attributed preservation of both meanings.

## Where the meaning was lost

Candidate physical call 1 proposed exactly:

```text
ADD: January review outcome
Kestrel Review's January review took five days and had no owner assigned at entry.
epistemic_form: attributed_report
```

The baseline's first call proposed the identical dimension and statement. Both cited the original
source. Persistence added the expected `Attributed report:` prefix; it did not remove a cutoff from
the proposal. The candidate's January entry remained version 1 in all four stages.

Candidate identities for reproducibility:

```text
Evidence: ev_e3abc9da1e804694e491d05e103437d7
Object: obj_48fbd09200468dac3041141f37e53904
Entry: olste_f0187222fecce138f55e8d1fa76dde72
Entry version: olstev_3eb6dedfe8d70ecd7e0f85fea896cca0
First semantic run: assimilation-batch:7123f17abb9b73eb72c9dde1c3da6662:1
```

First-call observations exclude several previously relevant failure mechanisms:

- All 20 trigger sources were in context and exposed to the model, including both January sentences.
- Bootstrap did not truncate this first batch. The full prompt had 51,181 characters; the bootstrap
  character budget was 100,000. That budget measures bootstrap content, not total provider prompt size.
- The response produced 14 ADDs across 12 State update calls; no demonstrated operation-cap rejection
  prevented preserving another meaning.
- The batch used zero repairs and zero Search rounds. Three Search rounds remained available.
- State was initially empty, so there were zero required existing-entry review handles.
- There was no February source yet, so a later-event conflict cannot explain the initial omission.

The exact internal reason the model selected only one meaning is not observable from these receipts.
The omission itself and its position before admission and persistence are directly observable.

## Why the runtime considered this complete

`src/fyralis/semantic_loop/runtime.py`, `_trigger_accounting` at line 3984, classifies a trigger as
`CONTRIBUTED` when its Evidence ID appears in the contributed Evidence set. It does not determine
whether all materially distinct source meanings are represented. Here the duration/ownership entry
used the January source, and the terminal receipt classified that source as `contributed`.

This accounting label does not mean the implementation deliberately asserts semantic completeness.
The defect is that a successful run and contributed source provide no effective detection of this
specific missing meaning. No coverage failure was generated for repair.

Existing-entry review has a different domain. `_required_state_review_entry_handles` at line 2165
selects detailed observed entries from relevant issued State targets. The model must decide what to
do with those entries. A source meaning never given an entry has no handle in that review set.

Consequently, these statements can all hold at once:

- Every required stored entry was considered.
- The admitted operations used authorized sources and identities.
- The source contributed to a State write.
- A useful, explicit meaning from that source was never represented.

The architectural gap is between selecting company questions and maintaining answers to the selected
questions. Better maintenance cannot, by itself, recover a question omitted during selection.

## How later batches reinforced the omission

| Candidate stage / call | Full original cutoff sentence visible? | Result |
|---|---|---|
| 1 / 1 | Yes | ADD January duration/ownership; omit report coverage |
| 2 / 6 | Yes | KEEP January; ADD February outcome |
| 3 / 26 | No | KEEP January/February after audit; no new cutoff meaning |
| 4 / 48 | No | KEEP January/February; ADD March outcome |

At stage 2, the model explicitly justified keeping January because the separate February review did
not change January's five-day duration or missing owner. That reasoning is correct for the selected
entry but does not account for the other meaning still present in the original source.

At stage 3, the new audit source says:

> Kestrel Review's audit confirms the January five-day and February zero-day figures refer to two separate reviews. The January 8 report remains a historical snapshot.

This does **not** repeat the original assertion that no later review had been recorded. The previous
closeout's phrase "later explicit restatement" was too strong if read as a restatement of that entire
assertion. It is an explicit historical-report reference, whose full meaning requires its original
source or a faithful retained representation.

The candidate received the January entry as detailed, direct State, with `support_evidence_count=1`
but an empty `supporting_evidence_handles` list. Its original source was absent from the actual input.
Its KEEP reason described the "January five-day result" as the material historical snapshot. The
distinction between an outcome and a report's coverage was again not represented. The audit trigger
was classified `no_change`.

The baseline's stage 3 still included both the complete original source and the audit. Its KEEP
reason even mentioned the January 8 report, but it also failed to store the reporting-boundary claim.
The baseline continuation still had the original sentence. Thus improved retrieval alone is not a
sufficient explanation or demonstrated repair for this failure.

All four candidate Assimilation batches used zero repairs and zero Search rounds. This failure did
not arise from repair exhaustion or a repair deleting previously complete text.

## A secondary recovery weakness remains in context assembly

Candidate stages 2–4 each had a bootstrap retrieval budget of 10 results: 20 non-trigger candidates
offered, 10 selected, 10 omitted. Trigger visibility is separate. Raising the Search result allowance
does not remove this bootstrap top-10 setting in `src/fyralis/workflows/ingest.py:611`.

The source-hydration paths are also asymmetric. `_referenced_state_recall_evidence_ids` at
`runtime.py:2641` explicitly recalls full basis for `affected_existing` and `referenced_close_only`
targets. Kestrel was a `direct` target. Historical State discovery has additional basis hydration,
but showing a detailed current entry does not universally guarantee inclusion of its original basis.

In this run, the combination left the full January source out of candidate stages 3–4 while retaining
the incomplete State answer. It reduced recovery opportunity and deserves a separate correction or
qualification. It did not cause the stage-1 omission, and stage 2 already demonstrated a missed
recovery opportunity with the full source present. No controlled reranking ablation was run, so this
investigation does not assign a precise causal share to the result cap versus other ranking choices.

## The existing State contract can express the missing knowledge

A provider-free counterfactual passed three alternatives to the real trusted State binder:

| Constructed proposal | Admitted? |
|---|---|
| The actual incomplete outcome entry | Yes |
| An outcome statement also preserving the attributed January 8 reporting boundary | Yes |
| The actual outcome plus a separate attributed reporting-coverage entry | Yes |

The separate entry used this statement:

> Kestrel Review's January 8 report stated that no later review had been recorded as of that report.

The probe used the original issued Evidence/Object handles and first-run State snapshot, with real
readers under a diagnostic principal with the same tenant/source access. PostgreSQL sessions were
read-only, no effects were applied, and the State version row count remained 54 before and after.
The admission file was verified byte-identical to the live implementation at `6643fd03`.

This proves legal expressibility through the existing binder, not that the model would generate an
alternative, that every phrasing satisfies ideal question separation, or that the complete runtime
and downstream QA were replayed. No new schema, temporal columns, report Object, or persisted claim
ledger is demonstrated necessary to represent this case.

## Why the revised prompt did not close the gap

The revision did explicitly ask for more than current status. `prompts.py:101–119` calls for
historical knowledge, what was known at a relevant boundary, and multiple useful meanings in one
signal. Its failure cannot be explained as simply having no preservation instruction.

But the same selection pass still decides what counts as a "substantive" question or "relevant"
boundary. The unchanged policy also says one entry answers a stable material question, warns against
a dimension per event/source/timestamp, says State is not a report archive, and starts from existing
reconciled answers. Those instructions have reasonable purposes; together they leave ambiguity over
when report coverage itself deserves representation rather than being discarded as reporting detail.

The candidate gave dedicated guidance distinguishing an instructional example from the useful
practice established by its use. That aligns with its observed Alder improvement. It did not make an
equally explicit distinction between an event outcome and the source-scoped limits of reported
knowledge. The receipts are consistent with outcome-centered selection, but a controlled prompt
ablation would be required to attribute this omission to a particular phrase or instruction balance.

The deepest evidenced issue is that source-to-State compression has no effective coverage criterion
for this class of meaning. The model selects a subset of questions and then maintains valid answers
to that subset. It can lose an important question while keeping every chosen answer correct. More
temporal consistency checks over existing entries cannot detect that empty space automatically.

Raw Evidence still exists and can be searched. This is loss from the maintained world model, not
irreversible deletion of the source. State-history-based Learning and dependency review also lack a
stored cutoff to use as an initial unit of investigation; they are not a substitute for formation.

## What the validation established and missed

`tests/scripts/test_knowledge_preservation.py` verifies prompt isolation, selected policy text,
unchanged wire/QUESTION policy, fixture geometry, and separation of source data from the oracle.
Those are useful composition checks, not semantic proof that the model preserves the cutoff.

The frozen Kestrel case explicitly requires the January 8 cutoff in
`benchmarks/knowledge_preservation_v1/scenarios.json:155–166`. Its question metadata describes
outcomes and ownership, but that metadata was not provider input and must not be blamed for directing
the model. It does reveal that this case combines operational measurements with an epistemic boundary.

None of the four live questions in `questions.json` asks about Kestrel's reporting boundary. A good
QUESTION result could therefore coexist with this State omission. The saved-State audit did catch
the declared missing meaning, and the preservation gate correctly remained failed. That failure must
not be rewritten as success. The fixture has not yet demonstrated a wrong consequential answer about
January 8; it demonstrates loss of required meaning and leaves that downstream consequence untested.

The implementation broadened selection instructions. It did not implement reliable detection of
omitted source meanings. That is the substantive limit of the work, regardless of passing plumbing
checks or successful answers on other cases.

## Implications for the next repair, without implementing it here

The first proof should target formation: can the existing Assimilation pass distinguish event facts
from explicit source-scoped knowledge/coverage boundaries, and preserve each consequential meaning
without upgrading absence of records into absence of events? This needs unseen cases involving audit
coverage, incident confirmation, inventories, decision-time knowledge, and later or delayed evidence.

Measure what survives source-to-State transformation, separately from whether an Evidence ID was
used and whether existing entries were reviewed. Test after initial formation and after sequential
updates, and ask grounded as-of questions whose answers actually depend on the boundary. Include
controls where timestamps are incidental and no separate reporting-coverage fact is asserted.

A compact meaning-accounting step within the existing call is a possible intervention, not a proven
solution: a model can omit a meaning from its checklist too. The independent behavioral gate must
test for that. Do not assume another reviewer, a larger repair limit, more embeddings, or a persisted
ledger solves selection. Existing storage already admits the needed representation.

Separately, investigate direct-target basis visibility for recovery. Recalling original sources can
make correction possible, but the full-source failures here require a semantic selection repair too.

No implementation records were changed for this read-only diagnosis. Added files are this report and
the diagnostic scripts/outputs; original run manifests, databases, failed receipts, code, migrations,
and prompt versions are preserved.
