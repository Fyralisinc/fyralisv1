# Stopped Alpen run: root-cause investigation — 2026-10-28

## What happened, and what did not

The real-model batch1240 attempt lasted994.207 seconds (16m34s) from dispatch to the user's
interruption, excluding copy/document-import preparation. Four contacts started. The last reviewer
was interrupted; this was not a600-second timeout or a completed four-contact verdict. The fresh
allowance is closed, with zero calls in flight and one interrupted contact's input usage unknown.
No new canonical State or Goal versions were published; none of the30 reassessment routes published.
The draft/corrections survive. Database batch status remains `running` under the existing unfinished-
attempt cancellation policy (shared_identity_batch.py1225–1229); it is not proof of a live worker.
No worker, model, replay or original Alpen continuation was started during this investigation.

| Observed partition | Seconds | Meaning |
|---|---:|---|
| Before first model contact |61.104|Included in outside-contact time below |
| Outside contacts |97.104|Host/driver/preparation intervals |
| Tool-window union inside contacts |277.996|Observed native tool windows; about1s resolution |
| Total observed non-model windows |375.100|Outside contacts + tool windows, not CPU time |
| Contacts outside tool windows |619.106|Model + transport/wait; not pure server inference time |
| Complete attempt |994.207|The two preceding total categories partition this interval |

Contacts: author499.238s, first reviewer144.691s, correcting author113.983s, interrupted last
reviewer139.190s. The first rejected native submission cost1.004s. The two accepted author
amendments cost49.337s/48.081s, and the correcting author's accepted stage49.253s.

Evidence: `artifacts/alpen-live-review-impact-investigation-20261028/latency/timing.json` and
`stopped-state.json`. Original run/frozen/old budgets/pauses were not modified. The stopped owned
copy remains diagnostic custody; no resumption or fresh allowance is authorized by this report.

## 1. Current Goal navigation is consuming the retired archive

The first review saw61 Goals:30 active and31 invalidated. Its packet explicitly said
`goal_catalog_complete=false`. It nevertheless demanded a new active VK activation-design Goal,
reasoning that no issued equivalent appeared. That was one of FOUR findings; the other three
concerned audit participants. The correcting author accepted both changes mechanically. No final
review or publication established that the new Goal was correct.

An existing active Goal, `goal:e3089909aa3de8832889e73eacb3ce6f`, was outside that view. It seeks
EE verification-key/rules switching at a shared chain-derived boundary. Its original STR-3995
and Alpen Upgrade Strategy support explicitly link the EXACT VK(Predicate) architecture document
that informed the new requested Goal. This is a source connection, not merely shared wording.
Later originals report bounded delivered changes, making chronology important too.

This does not prove the new design Goal must be a duplicate: a distinct design decision can be
an independent pursuit. It proves that absence from the partial packet did not establish a
necessary ADD, and a known relevant counterpart should have been compared first.

The concrete producer/consumer defects are:

- `GoalLookupCall`/native schema expose owner, Objects, Goal, cursor and limit, but not the
  existing store's status/query filters. `lookup_goal_page`104–117 omits those arguments.
- Current lookup pages all latest heads, including invalidated/superseded extraction records,
  in opaque Goal-ID order. The relevant candidate is rank380/417 for alpen-ee,181/209 for OL,
 1397/1581 for company scope. Max32/page makes those12,6 and44 pages. Preserving history was
  correct; using it as ordinary current-comparison navigation was not.
- Actual author lookups selected two people (one Goal) and Testnet III (32 Goals, incomplete).
  No EE lookup occurred. The latter page contributed31 invalidated records.
- The reviewer has Search/read_evidence/submit but no `lookup_goals`, although its guidance asks
  for targeted Goal lookup. Both shared Search rounds had already been consumed.
- `feedback()`446–452 verifies trigger support for a missing new Goal, not a resolved relevant-
  candidate comparison. Trigger membership is not proof of current intent or absence of a Goal.

A decisive existing-API witness uses the actual live principal, saved snapshot and publication
watermark5675 on the frozen runtime with server read-only access and exact OID. Existing
`PostgresGoalStore.load_page(owner=AlpenLabs, status=active, query="verification key", limit=32)`
returns exactly that one relevant Goal in0.1534s, access-complete and without a continuation.
The storage/query capability already exists. The native model interface fails to expose/use it.
See `goals/authorized-current-goal-query.json`, actual lookup receipts, archive ranks and original-
source custody under the investigation directory.

Smallest fix: carry existing status/query filters through typed native issuance, execution,
continuations, saved receipts and reauthorization; make current-intent searches retrieve current
relevant candidates first, with explicit historical reads still available. Give independent review
the existing scoped Goal lookup callback. Require a supported same-versus-distinct comparison
before turning absence from an incomplete view into a mandatory ADD. Unresolved comparison stays
an existing supported observation, not an invented new pursuit. No new retrieval system/store.

## 2. Initial author guidance is weaker than actual admission

The initial proposal adds two triage people to the existing audit Goal R20 without reading an
original from that Goal's prior basis. The mechanical rejection is accurate. This is not the
previous typo/citation-ledger issue: the two original reads occur AFTER the rejection, followed
by a successful targeted amendment that adds the pursuit basis and preserves the people.

Fresh author guidance says to read relevant supporting originals when scope is unclear and gives
broader preview-reading advice. Admission unconditionally requires an original-basis read before
ANY new Person link to an existing Goal. Correction guidance states that exact prerequisite;
the fresh204,485-character author prompt does not state it equivalently.

Thus a reasonable author interpretation can think the displayed Goal scope is clear and still
fail a hidden stronger precondition. Prompt, tool navigation and validator do not expose the
same operation contract at the same time. The error feedback works after failure; that does not
make the first interaction well-defined.

Smallest fix: issue the exact existing read prerequisite in the shared author/Goal-navigation
contract, where the Goal is selected, using the actual basis handles and read status. Use the same
rule in authoring/correction/review and keep the mechanical check. Use bounded relevant originals/
sections, not whole documents, and preserve explicit uncertainty if the original cannot be read.
A prompt improvement is not a guarantee against all model mistakes; positive first-submission
native proof is required alongside rejection/correction controls.

## 3. Historical completeness is being reconstructed after drafting

R20's prior version3 had no Person links. The author preserved the prior non-Person references
and added the two people in the incoming triage request. The reviewer then read all five old
Goal-basis originals and found six consequential older participants: the triage director, bridge
findings contact, strata-common assignee, a tentative rsp owner, Robin coordinating fix reviews/
publication, and the person recording risk acceptance/challenging publication claims. These are
real prior omissions; the author did not delete six existing links. The tentative owner must
remain tentative.

Both author and reviewer policies deliberately require historical involvement to be preserved.
`goal_participation_review.py50–53` explicitly prohibits demoting a genuine historical omission
just because its source is not a trigger or its Goal is closed. A test pins that requirement.
This is not a neutral guard bug that can be fixed by ignoring people or weakening that assertion.

The execution problem is that the author acquired two originals late to unblock a narrow read
prerequisite, while independent review became the first systematic collector of the broader Goal
basis. A nominal new-role update thereby became historical role reconstruction AFTER drafting.

Smallest fix under the current requirement: use the existing bounded relevant Goal-and-originals
view before BOTH drafting and reviewing, including original coverage and unlinked-source-person
navigation. First resolve which Goal is affected, then supply/read its relevant evidence and
fulfil that selected Goal's role obligation in the original author contact. Do not load every
Goal's history or infer importance from mere mention. Moving historical repair to maintenance
would be a separate product/policy decision; it is not silently proposed as the fix here.

Count distinctions matter: first amendment is a genuine native admission correction; second is
a valid voluntary refinement (12→13 beliefs, nine Object rows unchanged). Eleven unchanged same-
owner question bodies match exactly. Later a separate correcting-author/reviewer pair was needed
for the independent review's four findings. Those are not two identical repairs or nine amendments.

## 4. Changed scope restarts expensive whole-company preparation

Current and previous hot optimization files match;101 active provider/semantic/batch/CLI files
match the running frozen manifest and working source. This was not another dropped merge.
The existing repeated-read and source-only review optimizations must be retained.

One bounded reconstruction of the stopped final context, with exact owned OID/server read-only,
forbidden providers and fencing/recovery persistence disabled, measures:

- Cold context33.466s; identical unchanged request0.646s; exact turn hashes match.
-72 State owner targets/3,066 entries loaded,43 entries delivered,61 Goals,57 direct roots.
-1,044 SQL statements,23.750s SQL time; the largest lexical nomination query11.232s.
-225 recursive identity representative SQL calls;139 resolver calls come from the per-Goal
  visibility loop. Router4.507s; history selection2.755s.

The cache works for identical scope. But `advance_identity_context`883–889 returns no reusable
context when Search adds effective roots. Both actual Searches did so, causing broad preparation
again. The lexical SQL builds tenant-wide identity display-name/visibility/alias material and
active-State vectors before selecting a bounded shortlist. A43-entry result does not bound that
work. Useful discovery repeatedly changes the scope on which the whole-result memo depends.

Accepted stages also reconstruct the entire30-source identity prefix after rollback, despite
only two sources having nonempty new identity decisions, and rehearse complete State/Goal admission
for a Goal-only amendment. No accepted identity prefix survives those preview rollbacks (zero
identity_runs under the exact batch prefix). The safe 'lighter' revalidation still reloads full
prior State/Goal/history material. Counting it once does not make it cheap.

Limit: the saved49s stages have no internal phase timings. The read-only profile measures the
33.5s primitive, not a native rollback writer; it does NOT prove every49s stage spent exactly that
share in lexical nomination, nor that the fresh-empty fastpath failed. No writer was run to fill
that evidence gap.

Smallest fix: retain the existing preparation's raw candidate/metadata baseline, extend it for
new roots and rerank/reproject with current scope; do not merely retain the old selected output.
Use indexed/bounded nomination before expensive name/identity projection, preserving discovery
of related Objects that are not owners. Batch identity representatives through its existing tuple
API while calculating EACH Goal's authority from its OWN support subset. Reuse unchanged identity/
State preparation on Goal-only amendments, with fresh authority and final atomic writes. No new
persistent cache, parallel writer, authority shortcut or alternate source of truth.

## Why extensive audits missed this

The audited functions were real, but the evidence did not cover this interaction:

1. The composed full-flow fixture uses one trigger, roughly41 State entries, one NEW Goal, no
   actual Search and a scripted complete/no-gap reviewer. The real job uses30 mixed sources,
   thousands of State entries, growing roots, an existing broad audit Goal and dynamic review.
2. Goal-read tests explicitly script the original read before staging. Historical participation
   component tests prewrite the complete corrected people. They prove those paths can work;
   they do not expose an author's conditional instructions versus a mandatory validator.
3. Native catalog tests use small catalogs, not current pursuits buried behind invalidated
   extraction heads; review tests do not exercise the missing lookup actuator against that archive.
4. Work gates count cold preparations/previews/revalidations, not SQL/rows/identity-family work
   INSIDE them. A49s helper can satisfy the invocation bound.
5. The26–32s historical proof covered an acquired-original read sequence. Its report explicitly
   excluded the complete writer/batch and45s total target. Closing component repairs did not
   execute the remaining complete-operation requirement.

The audit error was accepting proxies as sufficient progress toward closure instead of requiring
their composition under actual data and navigation constraints. Earlier symptom fixes were retained,
but the expensive global invalidation, archive-facing native reader and hidden precondition remained
outside the tested job shape. More unrelated tests would not fix that evidence gap.

## Minimal implementation order and decisive gates

1. Fix Goal navigation/grounding first: expose existing filters and reviewer lookup; bind filtered
   cursors/receipts/authorization/recovery; resolve the saved hidden VK candidate before permitting
   a mandatory new Goal. Preserve deliberate historical lookup and existing source chronology.
2. Align the exact original-read prerequisite and selected-Goal participation material across
   author/corrector/reviewer. Preserve six supported roles and uncertainty; no dropped State or
   weakened historical-role guarantee to manufacture a first-attempt pass.
3. Fix expensive nomination and batch identity resolution; extend prepared discovery under added
   roots; instrument accepted preview subphases, then avoid unchanged identity/State rework.
4. Replace the workload proxy with the SAVED composed interaction. Keep a small archive-heavy
   fixture for quick failure, then one provider-free real-volume complete trajectory:30 sources,
  3,121 prior State scale, Search adding roots, two creations, Goal revision, correction, review,
   publication and cold replay. Measure queries/rows/work and the complete host-work bound,
   with exact fresh/reused outputs, rights withdrawal, real invalidation and rollback controls.
   Mutation tests must fail if broad recomputation or unqualified missing-Goal ADD is restored.
   Only after those gates pass should one fresh finite live test be authorized/dispatched.

Affected producers/consumers: GoalLookupCall/schema → native author/reviewer/corrector callbacks →
lookup/page filters/cursor binding → durable receipts/verification/recovery → semantic missing-Goal
feedback; source read prerequisites → Goal/basis navigation → author/preview/correction; prepared
context → Search/new roots → nomination/identity visibility → preview/final atomic publication.
Existing stores, source sections, StateReviewSession, GoalLookupReceipt, observations and canonical
writers suffice. No new service, Goal database, vector store, agent framework or larger allowance.

This is an investigation/proposal, not an implementation. No production source, schema, prompt,
policy, original data, frozen runtime or old budget/pause was changed; no model/API call was made.
The fourth review remains unverified and canonical publication/replay were unexecuted. Selective
candidate/current-account source review does not establish whole-batch semantic completeness;
`current-material-coverage.json` is explicitly a selected-read receipt, not an absence oracle.
Precise preview cost partition and the full45s host bound remain proof obligations.
