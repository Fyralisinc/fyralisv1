# Six founder priorities — implementation and qualification — 2026-10-29

## Current position

All six implementation areas from the [founder audit](founder-friction-audit-20261028.md) have
changes on the existing `codex/company-harness-20261023` branch. Existing dirty work is the
starting implementation; the 1,611-file baseline and Git head/status were preserved at
`/tmp/fyralis-six-priorities-20261029-01/baseline` before this work.

All three controlled workflows have completed through the actual app: corrected supplier teaching
and consented reuse, the original F-77 release job after R3/reviewer correction, and source-based
Word/PDF/Markdown onboarding followed by an explicit one-off finish. Native currentness, authority,
correction and exact downloaded bytes have separate receipts. Final resource disposition is
recorded below. This qualifies the bounded provider-free mechanics, not live semantic quality,
genuine employee adoption, a real release approval or production reliability.

The implementation follows [the scoped plan](../plans/founder-six-priorities-20261029.md).
Semantic responses remain controlled. The app uses ordinary authenticated HTTP, CSRF, native
Work/authoring/Goal/Question services and actual local tools. No company API or physical model
call is part of this qualification. Synthetic passing R3 evidence and named participants are
controlled examples, not a real Alpen test, employee response, approval or external delivery.

## Requirement → affected paths → delivered behavior

| Priority | Reused boundary and affected paths | Added or changed | Retired default behavior |
| --- | --- | --- | --- |
| 1. One recognizable job | Native Work IDs/origins/read/control; `execution/service.py`, `product/work.py`, `api/work.ts`, `GoalWorkLaunch`, `App`, `state/ui`, contextual `product/ask.py` and `product/conversation.py` | Goal-filtered listing before bounded pagination; existing jobs independent of current Next; opaque selected identity in navigation; current-authorized job context for Ask; explicit new-case choice | Next-only job visibility, selection loss on Home return, company-only Ask from selected Work, unlabelled duplicate cases |
| 2. Result first | Current native ToolResult artifact references, resource roles, selected completion checks; `workPresentation.ts`, `WorkReceipt`, `WorkHub`, shared Work styles | Named current outputs and declared verification first; selected-job files; source/input and created-output roles; compact case/revision labels; expandable plan/activity/history | Recursive arbitrary artifact promotion, output discovery inside raw tool JSON, full plan/operations before the result |
| 3. Truthful freshness recovery | Existing Goal Gap and explicit history reader; `app/goal_gaps.py`, `GoalAssessmentHistory`, `GoalBrief`, `GoalHome` | Unavailable differs from never assessed; explicit assessment recovery near status; historical disclosure reauthorizes saved sources under current access and marks the record historical | “No assessment saved” for an unavailable current receipt; refresh hidden in Sources; disappearance of operational job controls |
| 4. Compact Home and responsive hierarchy | Explicit Goal/request grouping and existing tokens; `HomeGoalCard`, `PersonalGoalHome`, Home CSS, App/header CSS | One dominant native request/intervention per card; counted related-items disclosure; readable metadata; compact responsive header and queue | Repeated default action prose/primary buttons; oversized first card; desktop utilities simply wrapping across phone rows |
| 5. Conversational teaching | Append-only authoring revision/CAS, native trial, qualification, consent, Learning/binding; `WorkflowReview` and teaching CSS | Correction/answer submits then advances to revised review in one UI action; concise current plan; current phase copy; result before future-use consent; explicit one-off finish; authorized example loading/filter/preview | Extra Create plan click after correction, repeated method/plan boundaries, “Cancel teaching” as the only successful one-off ending, empty example catalog before Work context load |
| 6. Local truthful feedback | Existing local tool invocation, artifact upload and comparison reads; `WorkHub`, native work context, `product/work.py` | Action-specific errors/pending state; mutation feedback survives polling; loading distinct from empty; installation availability controls comparison affordance | Offscreen shared mutation error erased by list success; false “Your work 0” while loading; impossible unconfigured comparison input |

These paths extend one existing execution and knowledge architecture. No new workflow engine,
knowledge catalog, database schema/migration, dependency, company connection, paid allowance,
automatic Goal refresh or scheduler is introduced. Existing API contracts gain only the optional
selection/filter/availability fields needed by these boundaries. Existing consumers without
those fields retain their prior defaults; no temporary dual-write or alternate authorization
path is introduced.

Current Goal/Question coverage, ordinary native source/grant checks, principal changes, Work
CAS, original command identities, budgets and human pauses are preserved. Explicit history is
orientation, never current progress or launch authority. A selected URL identity is a hint:
Ask re-reads it under current authority before inference and before exposing saved prose or work.
An explicit current user instruction is still required to control a job; quotes and hypothetical
instructions do not gain authority from the selection.

## Core proof already executed

### Native and component gates

The listed cohorts are scoped checks of changed boundaries; some overlap. Their counts are not
summed into a reliability claim. Final successful logs are preserved alongside earlier failure evidence.

| Gate | Executed result and what it proves | Evidence or exact target |
| --- | --- | --- |
| App continuity/context | Final 22 passing UI checks for Goal launch/discovery, Work navigation, selected-work context, saved answer/work recovery and foreground ownership | `root-final-ui-tests.json` (earlier 21-case receipt retained) |
| Result projection | 20 passing targeted checks for current created files, native role classification, declared verification, case identity and WorkReceipt control/recovery | `/tmp/fyralis-six-priorities-20261029-01/target-output-tests.json` |
| Teaching | 30 WorkflowReview tests pass; the five WorkContinuity checks also pass in the continuity cohort | `teaching-final-ui-tests.json`, `root-final-ui-tests.json`; earlier failed logs are preserved separately |
| Work UI | 39 scoped Work/result/feedback checks and 18 subsequent case/check refinements pass; cohorts overlap | `fyralis-work-results-feedback-tests.json`, `fyralis-work-results-case-checks.json` |
| Home/history UI | Five focused files passed 40 checks; the subsequently added independent-next assertion passed in the two-case HomeQueue file. Five existing positive HomeAttention cases passed; its one preserved baseline mismatch is described below | `HomeQueue`, `GoalAssessmentHistory`, `HomeRefinement`, `GoalHome`, `GoalBrief`, selected `HomeAttention` tests |
| Historical read authority | New native SQL case passes: new Evidence leaves current Gap unavailable; explicit stale history is readable; reader denial and an uncited original's access revocation block it; restoration returns the same record with no extra provider turn | `tests/product/test_production_style_goals.py::test_explicit_gap_history_preserves_current_gate_and_complete_read_authority` |
| Contextual Ask | Final 16 passing context/saved cases with actual SQL Work custody and controlled answering/journal fakes | `final-context-native-tests.log`; `tests/product/test_work_context_ask.py`, `tests/product/test_workflow_saved_ask.py` |
| Native saved/list and HTTP boundaries | Saved Ask recovery, three saved/list cases, five Work HTTP cases and twenty Goal HTTP/state-issued-intervention cases pass | `tests/product/test_workflow_saved_ask.py`, `tests/execution/test_saved_work_read.py`, `tests/execution/test_http.py`, `tests/app/test_goal_gap_http.py`, `tests/product/test_state_issued_goal_interventions.py` |
| Document preview | 13 native tests pass: DOCX/PDF content/paging, exact download, current denial/restoration, malformed-format feedback and explicit corrected-revision recovery | `document-preview-final-receipt.json`, `document-preview-native-final-tests.log` |
| Demonstration reads | Two native tests pass, including one fresh visibility batch, exact custody, source revocation/restoration and missing-source rejection | `tests/execution/test_demonstrations.py`; `teaching-visibility-batch-comparison.json` |
| Frontend build | Final build and exact served asset bytes pass; native-only repairs have separately matched saved-readback proof | `/tmp/fyralis-six-priorities-20261029-01/frontend-build.json` |

The contextual Ask cases prove that native waiting status overrides a client's quoted completed
status without executing Work. Missing/source-denied selection blocks answer generation; saved
denial followed by restoration returns the same job without generation. An explicit “Stop it”
controls the selected job; quoted/conditional text does not. A model cannot redirect a selected
reference to a sibling job. Revocation while waiting for inference capacity prevents generation
when capacity becomes available. These are product/native custody mechanics, not live semantic
interpretation or complete signed-answer quality qualification.

The native historical-reader change is restricted to explicit `history()`. Ordinary `_get()`
keeps current coverage rejection; a historical receipt cannot restore current Next or execute
an earlier recommendation. No old assessment, source or signature is rewritten.

### Actual app journeys observed

| Journey | Observed positive result | Qualification boundary |
| --- | --- | --- |
| Home, phone and related requests | Compact queue; one main action with other distinct requests available; measured desktop/phone improvement below | Full assistive technology and organic founder usability remain unmeasured |
| Goal continuity | Existing release job remains discoverable while assessment is unavailable; explicit historical disclosure shows old context; explicit Assess restores a current assessment and retains the same Work | Same original job completes at R3; Goal revision keeps its original scope visible (`W11`, `G10`) |
| Work navigation | Selected job and preview survive Home → Work return; named packet is available in the result/files view | Saved records reopened against the same owned DB; drift candidates remain preserved |
| Contextual Ask → original | Selected job question produces a cited controlled answer; exact original source opens | This does not qualify unconstrained live model understanding or latency |
| Decision review | Explicit supplier priority review/confirmation records the choice; queue changes two → one; no message sent | Genuine employee decision/delivery remains outside this controlled example |
| Supplier teaching | Plain accepted-quantity/past-due correction goes to revised review through one submit; reviewed local trial completes; future-scope edit guard remains explicit | Finite authored cases and independent fixed labels, not unrestricted learning |
| Qualification/save/reuse | Explicit future-use approval precedes independent qualification and saved method; teacher reuse completes; a use-only second employee completes fresh native Work and downloads a seven-row report | Reused inputs are the controlled qualification fixture; not unseen generalization |
| Release correction | Original job completes after versioned R3 input revision 2 and explicit Reviewer: Preparer reply; current packet is revision 2 | Actual browser download hash matches the R3 source; repository AST/JSON/whitespace checks pass. The passing company test input is authored. |
| Onboarding | Readable exact-revision DOCX preview and original download; one owner/source answer produces review; explicit trial creates all three verified formats; Keep this one-off ends teaching while preserving Work | Every browser-downloaded format independently retains all 13 clauses, original unknown-owner text and appended Confirmed owner: Ana. No reusable method is published. |
| Invalid argument/recovery and comparison | Scoped tests cover persistent local feedback and corrected native invocation; unconfigured installation no longer invites an impossible input | Actual invalid JSON feedback survives an independent Work refresh, then corrected artifact.list arguments complete through the same native form (`E01`–`E03`) |

Checkpoints are observations, not independent tests. Actual app evidence currently lives under
`/tmp/fyralis-six-priorities-20261029-01/browser`. Selected anchors:

- `H01`/`H02`/`H04`: compact desktop and phone Home.
- `G02`–`G09`: existing Goal Work, unavailable assessment, explicit historical read and recovery.
- `W02`–`W09`: selected Work/result/preview, navigation preservation, partial reply and R3 upload.
- `A02`/`A03`: contextual answer and cited original.
- `D01`–`D04`: decision review, recorded choice and subsequent freshness state.
- `T07`–`T20`: concise proposal, one-click correction, trial/result, scope guard, explicit save,
  qualification, teacher reuse and second-employee result-first completion.
- `O03`–`O11`: example selection, initial binary-preview defect, readable DOCX repair, one-submit revised review, three-format completion and explicit one-off finish.
- `T25`–`T27`: final-candidate fresh reuse and separately requested case cancellation.
- `E01`–`E03`: local invalid arguments, feedback retained through independent refresh and corrected native success.
- `V03`–`V10`: final phone, tablet and desktop Work/teaching layouts, keyboard focus and no-overflow measurements.

## Visual engineering evidence

The same six-goal scene showed the following observed geometry:

| Measurement | Earlier audit | Current observed candidate |
| --- | --- | --- |
| First desktop Home card | 461.48px high | 171.8px high |
| First phone Home card | 635.06px high | 305.59px high |
| Phone header | 159px high | 101px high |
| Phone page horizontal overflow | None observed | None observed |

The smaller first card comes from removing repeated default action content, retaining one
primary action and moving independent detail behind an explicit disclosure. It is not achieved
by hiding native requests or shrinking important copy. Selected-job outputs, source revisions,
current verification and next input/control are visually separated; raw operations remain
available as supporting evidence. Header utilities move into a secondary phone treatment.

These dimensions are rendered observations at the audit's viewport sizes, not measured founder
relief or a universal pixel budget. Final desktop (1280×720), tablet (800×1000) and phone (390×844) Work/teaching screenshots and geometry checks show no page horizontal overflow. The phone header is 101px. Keyboard navigation exposes a 2px dark-green outline with 4px offset. A rendered secondary-text sample is 11px rgb(98,110,102) on rgb(244,243,238); contrast is 4.80:1 in the compact receipt. Viewport overrides were reset. These checks are samples, not a full accessibility audit. No full accessibility
certification, motion study or statistical usability claim is made.

## Observed failures and corrective guardrails

1. **Serving source drift during parallel work.** Early finite app candidates loaded before all
   native/frontend edits settled. The qualification guard correctly refused continued execution
   when loaded source no longer matched the checkout. Preserve those receipts and use a matched
   reopen for remaining proof; do not remove the guard or silently reset the seeded work.
2. **Artifact role projection.** Native result references must be classified by issued resource
   roles. Destination and repository target outputs are deliverables; input/source reads are not.
   Arbitrary nested references and tool JSON booleans do not establish created files or verification.
3. **Historical and current authority.** A history read reauthorizes saved sources but remains
   stale. Current Gap/Next coverage must not be relaxed merely to preserve screen orientation.
4. **Native teaching-source authorization cost.** Repeated original references across demonstration
   steps caused repeated current visibility reads. The native reader now checks the unique source
   set in one fresh batch. No authorization survives the current read boundary.
5. **Malformed document preview.** The new known-format preview exposed uncaught PDF/XML
   parser failures and a parser KeyError misclassified as missing data. Specific pure-parser errors
   now produce actionable 422 after the authorized byte read. Exact original download and explicit
   corrected revision then succeed. Missing native identity and authority failures keep their controls.
6. **Expected mistakes must recover.** Tests retain invalidation, denial and stale-version controls
   and then prove explicit correction, rather than treating successful rejection as completion.
   Earlier failed logs remain evidence; they are not counted as successful final checks.

### Bounded read-cost observation

The same saved capability input and principal were profiled through read-only PostgreSQL connections
before and after the native demonstration visibility batch. The observed component used 191 → 47
connections and 2.074 → 0.241 seconds, with the same authorized result and zero external attempts.
The payload identity and before/after source details are preserved in
`/tmp/fyralis-six-priorities-20261029-01/teaching-visibility-batch-comparison.json`.

Background load differed, and this isolated the dominant saved demonstration-custody reader. It
is not an end-to-end reuse latency comparison, production-scale benchmark, stable speedup factor,
or evidence of a new authorization cache. Current source access, correction lineage and artifact
custody still need fresh checking on every operation.

## Preservation, cleanup and compatibility

Added: small current UI projections/helpers, optional Work filter/context/navigation fields,
authorized explicit history presentation and focused regression assertions. Modified: existing
Work/Ask/Goal/Home/teaching wiring and native demonstration-source visibility batching. Superseded
or removed from the default UI: repeated plans/tool logs before results, recursive untyped output
promotion, Next-only Work visibility, poll-cleared mutation feedback, false empty loading and the
extra correction-to-Create-plan stage. Unused Home action/check CSS is removed.

Preserved: original dirty code and records, existing canonical Work/Evidence/Goal/Next identities,
source access/coverage checks, exact native controls, historical signatures and receipts, actor
and permission boundaries, explicit future-use consent/qualification, budgets and human pauses.
No production company data, database table/migration, model allowance or company integration is
added or retired. Controlled test scenarios create their own synthetic native Evidence/State. The advanced demonstration import remains an attributed source adapter, not a parallel
workflow store. Full plans, original sources, operation history and controls remain reachable.

No temporary compatibility lane or indefinite dual-reader is created. Optional API fields preserve
existing embeddings. Broader company-harness powers, manual Goal lifecycle features and authentic
provider/employee operation are outside these six changes; this report does not imply their
completion. No new agreement to defer implementation is entered in TODO.

## Final end-to-end proof

The matched `*-final-05` hosts execute the same saved native databases and report source matches,
no worker errors, zero physical model calls and zero external attempts. Company still has four
original Work records: the release completes without an accidental duplicate. Its old R2 packet
and 3 invalidated operations remain historical; current completion uses R3 tests revision 2,
packet revision 2 and the explicit reviewer. Editing the Goal produces a new unassessed version
without changing that completed job's original scope.

The teaching DB has six completed records (primary trial, independent qualification, teacher reuse,
second-employee reuse, onboarding and a fresh final-candidate employee reuse), plus one explicitly
requested separate case cancelled through Stop. The onboarding authoring record ends cancelled
while its Work remains completed, with no consent or published capability. All three handoff
formats preserve the complete original source and append the confirmed owner. The two downloaded
reuse reports independently match all seven fixed row labels. These are known qualification inputs,
not unseen generalization. Original proof files remain under the recorded temporary root; selected
compact receipts and screenshots are retained beside this report.

`handoff-and-release-download-oracles.json`, `second-employee-download-oracle.json`,
`final-reuse-download-oracle.json` and `oneoff-cancellation-native-receipt.json` separate byte checks
from UI observations. The initial handoff oracle incorrectly expected `Owner: Ana`; the native
requirement preserves original `Owner: unknown` and appends `Confirmed owner: Ana`. The oracle
was corrected to that declared preservation contract; product bytes were unchanged.

After saved contextual Ask recovery exposed the current job alongside an old question-time answer,
a final small recovery repair restores Work context only from the native selected-context marker
and labels the saved answer. Ordinary answers with newly created Work do not acquire that context.
The closing recovery/native/component receipts record that additional boundary separately. Final06
actual-app saved recovery restores Work context, labels historical prose, returns to the same selected
job, rejects the separate access scope, and reopens the employee and one-off results. Eleven native
core tables in each scene retain identical content hashes across the final saved reopen, with no
reexecution, physical model call or external attempt.

A final two-value Work CSS adjustment reduces desktop top/heading spacing after measurement found
the R3/reviewer line 26px below the first viewport. Final07 retains identical JavaScript bytes and all
eleven company core-table hashes. The line now ends at y=709.98 in a 720px viewport. Matched final07
served assets and source/counter receipts pass; phone (390px) and tablet (800px) show no horizontal
overflow. No additional runtime or interaction change accompanies that render-only adjustment.

Remaining qualification limits: controlled responses do not prove model inference, universal
workflow discovery or real company operation. No Slack/Jira/email action, actual employee answer,
release approval or unattended ongoing outcome is claimed. The existing unconfigured comparison
installation is truthfully unavailable; configured comparison success/error/denial is native HTTP
and component proof, not an invented configured browser scene. Genuine participants, API accounts,
current company evidence and explicit real-world approvals remain human setup/input.

## Resource lifecycle — closed

All four small databases created only for this task are retired through their native finite owners:

| Owned candidate | Database | Exact OID | Final state |
| --- | --- | --- | --- |
| Initial company seed | `fyralis_teaching_app_074322805f42` | 596467765 | Absent |
| Initial teaching seed | `fyralis_teaching_app_0f6c52a2991d` | 596467764 | Absent |
| Company proof seed | `fyralis_teaching_app_6cd0bb1d77a9` | 596474614 | Absent |
| Teaching proof seed | `fyralis_teaching_app_0652244569b8` | 596474613 | Absent |

Every thin `*-final*` host reused its seed's same database; none was a database copy. Each child
consumer stopped before its owner; temporary audit tabs are closed. Each owning process rechecked exact OID and zero active
clients immediately before DROP, confirmed absence, and retired its owned checkout. Two checkouts
were retired in total. Final catalog/client checks find none of these DBs/OIDs; no owned database
or active test-control token remains. All original run bundles and compact receipts remain.

Final observed Data-volume free space is 19453771776 bytes (about 18.12 GiB).
This is a final observation, not a claimed reclaim delta. No original human/canonical database was
copied, edited or retired; existing code, ledgers, human pauses and allowances stay preserved.
The repository's native pytest fixture separately retires its small owned SQL test databases with
exact identity/client checks. No scheduler or unattended cleanup is added.

Compact evidence is retained in [the hashed proof bundle](artifacts/founder-six-priorities-20261029-01/README.md),
including each retirement receipt and `final-resource-lifecycle.json`. Raw failed/successful bundles
remain under the recorded temporary root; original evidence is not replaced by the summary.

## Records and known existing mismatch

The plan, current-position and dated journey records link implementation, executed proof and final
resource accounting. Decision and learning records also capture typed saved-context recovery and
bounded document-preview correction. TODO is unchanged because no new implementation deferral
was agreed. The public API snapshot changes only the optional selected-Work Question contract; its
checker passes. The build passes with its existing large-chunk warning. Existing inherited Ask
E501 violations remain; no new line-length violation was introduced by the closing recovery repair.
Decision and learning records capture the material selected-identity/historical-read boundary and
fresh batched authorization lesson. Original dated records remain intact. No blanket restoration,
merge/cherry-pick or unrelated test-infrastructure repair is part of this work.

`HomeAttention.test.tsx`'s “loads company context only on request and limits current personal
actions to supported assessments” asserts no initial company-context read for an empty personal
core. The preserved baseline already auto-opens that context in its existing effect. That effect
is unchanged; exact comparison is in `home-existing-test-mismatch.json`. This known assertion
mismatch is preserved and excluded from the five positive HomeAttention checks, not changed to
manufacture a passing result. It is not a newly observed regression or a claim that its broader
semantic/UX policy has been resolved.
