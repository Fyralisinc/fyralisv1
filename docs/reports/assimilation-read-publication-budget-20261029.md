# Read and publication accounting — 2026-10-29

Full Alpen qualifications are stopped until the native fail-fast gate passes and narrow
existing-data measurements support a credible complete-operation budget below45 seconds.
The last completed qualification published in68.390 seconds. This is an accounting of the
observed path, not a claim that every possible interaction has been audited.

## Observed complete operation

[Machine-readable accounting](../../artifacts/assimilation-selective-core-20261028/complete-operation-accounting-06.json)
balances the complete entry-to-completion measurement:

| Nonoverlapping boundary | Seconds |
| --- | ---: |
| Imports and pre-runner setup | 1.122 |
| Initial identity nomination | 5.606 |
| Initial bootstrap | 1.718 |
| Initial preparation | 11.579 |
| Native SDK calls, including the explicit named lookup | 34.873 |
| Atomic publication | 11.339 |
| Host handoff/bookkeeping residual, not precisely attributed | 2.153 |
| **Complete operation** | **68.390** |

Nested measurements must not be added to that table. Five bootstraps total10.297s;
20 identity-turn constructions total13.474s, of which13.050s is measured thread CPU;
11 State preparations total11.376s. SQL driver durations include client work and
are not an independent exclusive wall-time category. The remaining2.153s must not
be attributed to a particular function without further evidence.

## Information and check ownership

| Operation | New information requiring work | Existing usable material | Owning boundary and required checks |
| --- | --- | --- | --- |
| Initial exact identity nomination | Thirty trigger sources need source-written identities and affiliation hints. | Frozen source IDs, one authorized exact-name list, existing identity reader. | Identity reader owns source/name/alias visibility and registry cutoffs. The single3.699s visible-name SQL query is expensive; its cost is not evidence that its permission checks are redundant. |
| New Search | New questions require selection and authorization. | Checked preparation, previous Search results already in its execution state. | Retrieval owns new selection, current source authority and exact membership. Its raw authorized result can produce both exposure and replay receipt without resolving and loading it again. |
| Search handoff and later anchors | Only the new Search must extend the current need. | The Search result/exposure just acquired; all previous results in the existing preparation. | Same-transaction semantic advancement checks exact request, snapshot, replay members and coverage. Recovery reauthorizes the durable receipt; it does not reuse an old permission decision. |
| Exact original read | A newly requested original, or new content beyond an earlier excerpt. | Issued reference, exact-ID mapping, existing prepared originals. | Exact resolver checks handle/current visibility without reading bodies; acquisition reads missing originals once. Same checked revision and exact namespace permit pure handoff; namespace expansion still requires relevant binding projections. |
| Incremental State preparation | Changed source/read signals or new relevant owners. | Authorized candidate pool, full membership, selected records, lexical/history derivatives. | Existing final router owns relevance. Compact recall must still detect newly matching facts after canonical change. Candidate discovery alone must not materialize every owner. |
| Identity resolution | Proposed creations or source-binding changes. | Prepared source view and candidate pool. | Identity writer owns binding/registry decisions. Publication verifies actual per-source changes, refreshes affected signals and relevant State/Goal comparisons; removed grounding cannot take the additive reuse path. |
| Canonical admission | Explicit proposed changes against the current relevant view. | Exact authored content/version, prepared State/Goal/inquiry context. | Admission owns required read-only State, existing-Goal comparisons and proposal consistency. Unrelated extra context is not automatically a reason to reconsider an unchanged proposal. |
| Atomic save | Accepted effects and durable completion. | One admitted plan. | Existing writers own locked versions, membership, lineage, support and lifecycle. Effects, completion receipts and route acknowledgements remain in one transaction; rollback and cold replay remain required. |

## Evidenced chains being removed

Search previously performed selection/hydration, resolved its handles again to build a receipt,
then hydrated that receipt and exposed the same records again during preparation. Before a
later Search, it also rehydrated previous results merely to reconstruct anchors. The replacement
hands the authorized result through the existing prepared context once and retains independent
fresh replay authorization at the recovery boundary.

An original read previously hydrated the original, rebuilt the old request, exposed a joined
context to recover the same IDs, and acquired/hydrated the original again. Resolution now returns
authorized IDs without bodies; ordinary acquisition owns the body read and signal processing.
ID hints only narrow SQL candidates: all existing hash, cutoff and permission predicates remain.

Read retention caused a second turn render. Goal result loops rebuilt identical identity
projections. Publication attempted a scoped identity refresh and then reconstructed the complete
working view for an additive binding to an already known owner. Those repeats are removed;
exact fresh comparisons and the real incompatible-binding fallback remain.

## Acceptance and limits

Use the existing native fixture for a compact fail-fast acquisition→Search/read handoff→draft
correction→publication→cold replay gate. Work tripwires must fail at the duplicate read or broad
reconstruction itself, rather than wait for a wall-clock deadline. Include unchanged repeats,
unrelated context, relevant new State, conflict correction, support withdrawal/restoration and
transaction rollback. A rejection alone is insufficient.

Profile the expensive boundaries separately on the existing owned06 Alpen copy with PostgreSQL
read-only enforced, no model/provider transport and no publication. Current-snapshot attribution
must be labelled separately from exact replay of the earlier frozen snapshot. Small fixture times
do not qualify45 seconds. Do not launch a complete qualification while the measured budget fails
or important portions remain unmeasured; preserve any failed profile as evidence.

No new cache framework, dependency registry, reviewer, service, schema, model allowance or company
provider is introduced. Original Alpen, frozen runtimes, budgets and human pauses remain unchanged.
Final gate/profile results and any unproven requirements must be appended before closeout.


## Executed closeout

The final29-node native gate passes, including real handoff faults→rollback→explicit retry and
cold named-Object scope restoration. Three deliberately restored duplicate-work paths fail at
primitive work tripwires before publication. The two raw-original carrier rollback assertions also
pass. All51 incoming-behavior guarantees and13 architecture/contracts checks pass.

Final unprofiled existing-data acquisitions measure Search4.087s and Object lookup5.459s.
Lookup Evidence body loads fall from30/168/42 tozero; emitted Search-original reacquisition falls
tozero. Normal preparation is15.688s; the inherited diagnostic-only extra bootstrap is3.077s and
is explicitly excluded. The remaining25.912s diagnostic is still partial, using the current
snapshot on already-published06. It does not measure the rest of the saved sequence or current
publication, and therefore cannot justify a complete sub45s run. None was started.

A40-record prior-context exposure remains when Object namespace expansion changes binding
visibility. That fresh comparison remains authoritative; its full body projection is not yet
removed. Search ranking and initial nomination/history/corpus work also remain. The prior full
publication11.339s and host residual2.153s have no new complete-operation qualification. These
are named gaps, not a claim that the remaining system is duplication-free.

Current-source completed Alpen cold replay is0.774s, same batch/no model/no duplicate writes;
readback preserves prior knowledge/holds and saved14 State/8 head/3 Goal factual outputs. Original
four-database/97-scope and14,195-file protection checks pass. All completed owned copies are
retired after custody/OID/client checks; historical source and failed-run evidence remain.
See [the implementation/proof closeout](assimilation-selective-core-20261029.md).
