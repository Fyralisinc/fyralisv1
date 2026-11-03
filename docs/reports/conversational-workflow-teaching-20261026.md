# Conversational workflow teaching — implementation and qualification

## Scope and current evidence

Implemented on `codex/company-harness-20261023`, preserving the actual dirty checkout rather
than replacing it with HEAD. The authorized change implements the
[five-part teaching plan](../plans/conversational-workflow-teaching-20261026.md): an employee
requests a result, reviews a short proposed method, adds nuances, approves a bounded trial,
and explicitly chooses whether a qualified method should be available for future cases.
Company APIs stay disconnected. Canonical capabilities, native Learning, preparation, Work,
tool authority and artifact custody remain the existing system boundaries.

The three local app workflows completed through the ordinary app and native tools. Separately,
**13 actual authoring/selection model contacts** qualified the executable core and production
coordinator. Browser semantic decisions were authored; real-model Work inference, real company
delivery and production reliability are not established. Final read-only continuation preserves
eight complete native table hashes, and all named owned qualification databases/checkouts and
finite app hosts are retired. Original company hosts and data are preserved.

## What is reused, added, changed and retired

| Boundary | Implementation and lifecycle |
| --- | --- |
| Company meaning | Reuse the canonical capability store, native State and targeted scientific Learning. Add `app/workflow_learning.py`, a deterministic projection of the exact reviewed draft and actual trial into those native tools. Its targeted source frontier leaves ordinary Learning checkpoints and human-paused campaigns unchanged. No second company facts store or model-written assertion of standing policy. |
| Executable core | Add `execution/workflow_authoring.py`: Outcome, Context, Method, Checks, Limits, immutable digest, concise review, rule coverage and compilation. Add a strictly typed `DraftBoundStep` and `WorkflowTrialPreparationContext`; preserve canonical codecs and exact prior bytes. Factor the existing schema checks into `execution/preparation_validation.py` and reuse them for both kinds of method. |
| Durable authoring | Add `app/workflow_authoring_store.py`, the coordinator in `app/workflow_authoring.py`, and forward migration `tool_execution/009_workflow_authoring_events.sql`. One append-only operational journal stores native source/review/approval and stage custody. It is not a second reusable-method catalog. Add manifest and generated public-contract snapshot changes; retain historical migrations. |
| Execution | Reuse the common preparation builder, immutable WorkRequest, saved plan, runner, handoffs, dispatcher, action journal, finite worker, native waits, Stop and currentness. Drafts do not receive fabricated capability IDs. Completed canonical publication and exact binding activation are separate recoverable stages. |
| Model and conversation | Add `providers/workflow_authoring.py`, a proposal-only structured lane using current discovered schemas, original examples and compiler feedback. Add closed, verbatim workflow intents to the existing Ask wire and native conversation receipt. Selection is semantic; one unrelated candidate is not assumed applicable. Denial does not become permission to draft a workaround. |
| Authority and ordinary hosting | Extend explicit reviewed `LocalWorkConfig` / CompanyWorkInstallation policy, normal preview composition and shared model-call ledger. Author/use/promote are separate native rights. Constructor creates no grants or calls. Unconfigured installations remain unavailable. Exact activated templates can be materialized under a second employee's own grants and source disclosure, with operator-local binding versions. |
| Independent qualification | Add `app/workflow_qualification.py`: configured, independent source labels are checked against actual completed native cases and complete current output bytes. Empty/missing labels leave the trial saved and prevent activation. The qualification adapter does not infer its own expected answers. |
| Document tools | Add normal `document.verify_handoff` with complete source extraction, exact formats, native confirmed owner, lineage and currentness. Reuse existing extraction/rendering/artifact readers. Add `read_source_custody` so verification does not recursively authorize its own result through `read_saved`. This establishes exact source preservation, not arbitrary paraphrase equivalence. |
| Product/API | Add authenticated `GET /workflows/authoring/{id}` and POST commands through existing session/CSRF handling. Reads never advance work. Same-command recovery, revision/digest conflicts, source denial and internal faults remain distinct. Ask stores only references and cheap custody inside its finalizer; model/publication work runs outside that transaction. |
| Saved Ask | Issue v3 receipts using canonical sorted answer JSON so nested case values survive PostgreSQL JSONB ordering. Preserve missing-version v1 decoding and exact original v1/v2 signatures. A failed historical prose signature can expose only separately current-authorized native Work/workflow references; old prose, citations and claimed effects stay hidden. Internal faults remain errors. All eight Ask response producers project the original current user message separately from internal reading context. No historical rows or signatures are rewritten. |
| UX | Add inline `WorkflowReview` and native API types using current visual tokens, WorkReceipt, Files and source readers. Show a short review with optional five parts, text/file examples, this-case/future-method scope, exact trial, progress and explicit reuse. Save the Ask bookmark for workflow-only replies. Only a fresh explicit submission advances once; saved reads/resume do not. Fence session changes after the planning await. |
| Replacement and cleanup | Retire Start/Stop recording as the default teaching entry; use “Describe the work.” Retain native capture/import as an advanced attributed source adapter with its meaningful upload/retry/access/session tests. The new qualification host has no private `learn` control and production imports no test helper. Historical fixture teaching helpers and receipts remain explicitly mechanical evidence. Existing WorkTemplate/Request/Goal/Alpen compatibility paths have separate cleanup gates and are preserved. |
| Configuration/operation | No company integrations, credentials, account configuration, standing scheduler or existing allowance is changed. New qualification hosts are finite and local. Temporary owned databases/checkouts require exact retirement receipts; original hosts and human pauses are preserved. |

## Executed core and native proof

The pure compiler and semantic-value G0 passed before the authoring migration was created.
The fresh G0 allowance closed after **five actual authoring contacts**; its unused allowance
was canceled. Actual supplier model output exposed misleading tool metadata: the table operation
preserves all rows rather than creating a filtered exceptions-only file. The metadata and
regression assertion now state that full audit semantics explicitly. The correction uses
`accepted_quantity`, marks only past-due outstanding lines, and preserves missing-date unknowns.
An independent seven-row actual-output oracle covers accepted versus delivered, future due dates,
missing dates, completion, due-time equality/timezone and delivered-but-unaccepted stock.
An unfamiliar repository composition also passed actual model proposal plus native execution and
independent exact-commit/check/packet review. Work decisions in these G0 runs were authored;
they are not evidence of actual Work-model execution.

Native gates additionally prove:

- Invalid pointer and weakened-check feedback, explicit correction, exact draft admission and
  successful real local execution through the existing engine; no pre-review effects.
- Source/tool denial, exact grant restoration and successful retry of the same admitted command.
- Stale review rejection with no work; same command/different intent conflict; read-only and
  fresh-host replay with no inference or reexecution.
- A publication loss after canonical meaning but before binding, followed by fresh-host recovery
  of the same canonical version without another Learning batch or inference.
- A use-only second employee's exact local binding version 2 when the teacher has version 1;
  denial of a required source, restored disclosure, then new-wording/fresh-input successful use.
- This-case correction completes a separate trial but cannot replace the saved method. A
  future-method correction from an ordinary reused frame resolves the original reviewed basis
  and publishes version 2 under the same canonical method ID. Prior work remains readable.
- Original targeted Learning checkpoints, distinct native knowledge/action principals and
  ordinary absent-policy behavior remain bounded.
- Full document content beyond an 8,000-character preview, including its final clause; a wrong
  owner, missing format/lineage, superseded input and source denial cannot pass. Exact native
  owner/source restoration then completes successfully without result-authorization recursion.
- An exhausted compiler-repair allowance preserves the rejected receipt and makes no further
  contact or Work. Other native tests separately prove successful correction within allowance.

## Actual app and semantic tier

The [browser qualification receipt](artifacts/conversational-workflow-teaching-20261026/app/qualification-through-host06.json)
records the journey across finite hosts 02–06; the final host07 readback is linked below. These hosts use normal
`ProductGoalBrowserHttpApp`, installation, authoring coordinator and Work APIs, with authored
Ask/authoring/selection/Work decisions and actual local effects. The fixture business clock is
explicitly controlled; these are synthetic Alpen cases, not current company records or answers
from real employees. Physical model contacts and external attempts in this browser tier are zero.

| App workflow | Executed interaction and independent result | Boundary |
| --- | --- | --- |
| Supplier teaching, correction and reuse | Ask opens a proposal with no saved supplier method. A plain correction switches to `accepted_quantity`, past-due exception flags and a full audit table. A stale-tab Run is fenced; the current review executes four native tools. Exact future scope plus a second independent case qualifies native Learning/publication. Teacher and use-only recipient later use fresh seven-row inputs and different wording without authoring a new method. | The [actual-byte audit](artifacts/conversational-workflow-teaching-20261026/app/independent-native-byte-review.json) matches every fixed label, including future/unknown dates, completed lines, due-time/timezone equality and delivered-but-unaccepted stock. Recipient grant denial/restoration completes the same Work without repeating its write. |
| Onboarding | Missing owner/source produces a question. The employee selects the exact DOCX example and supplies controlled owner “Ana”; six native operations produce Word, PDF and Markdown. | All 13 original clauses survive in all three actual outputs; native verification checks owner, formats, full content, lineage and currentness. This proves source preservation, not arbitrary document paraphrase or real owner acceptance. |
| Existing release compatibility | The original saved release method encounters wrong R2 tests and a missing reviewer. Normal app upload supplies R3 revision 2; an explicit reviewer reply resumes the same Work. Plan 2 produces packet revision 2, ready/current R3, with exact corrected-test lineage and unchanged source commit/diff. | The [release audit](artifacts/conversational-workflow-teaching-20261026/app/independent-release-byte-review.json) preserves nine historical/current results and invalidated old commands. This deliberately retains the existing authored release verifier; generic repository semantics are qualified separately in S2. |

The [grant recovery receipt](artifacts/conversational-workflow-teaching-20261026/app/grant-denial-restore.json)
proves both containment and completion after exact restoration. Stop also cancels a queued fresh
case with zero tool effects. The [download receipt](artifacts/conversational-workflow-teaching-20261026/app/authenticated-download-proof.json)
records five ordinary authenticated HTTP deliveries with exact native-byte hashes. Chrome source
download was observed; generated-file Chrome download events timed out, so that particular browser
event is not claimed even though the generated HTTP deliveries returned 200 with matching bytes.

### A1–A18 coverage

| Gate | Actual browser evidence | Additional native/component proof and remaining boundary |
| --- | --- | --- |
| A1 applicability | Different wording selects the shared supplier method for teacher and recipient; an unrelated saved release does not substitute for supplier. | Ambiguous-pair selection is native/component tier. Real-model no-applicable selection is separately charged in S1/S2. |
| A2 missing method | Ordinary Ask creates a proposal before Work exists. | Native policy distinguishes genuine missing meaning from denied scope. |
| A3 review | Short outcome/actions/limits and source selection are visible. | Exhaustive keyboard/five-part disclosure combinations are scoped UI tests, not browser enumeration. |
| A4 teaching/correction | Text corrects quantity/date rules; this-case versus future scope is explicit; selected DOCX and uploaded release revision enter native custody. | Teaching upload retry and additional malformed passage cases are UI/native tier. |
| A5 actionable mistakes | Browser corrects employee business nuance. | Wrong pointer/weakened checks correct and complete natively; actual repository-model source error corrects and completes in S2. No pointer was deliberately typed into the browser. |
| A6 stale review | Second-tab Run conflicts and issues no duplicate Work; current review runs. | Additional unsent-text and actor/session races are UI/native tier. |
| A7 trial | Corrected supplier trial completes four real local operations and original completion checks. | Independent fixed-label byte audit is separate from generated summaries. |
| A8 waits/Stop | Owner/reviewer questions accept exact controlled replies; queued-case Stop has zero tool effects. | Already-dispatched cancellation semantics retain existing native controls. |
| A9 save/reuse | Explicit future scope plus independent second case publishes native meaning/binding; fresh cases reuse it without new authoring. | Actual authoring-model cohorts stop at verified save review; browser publication decisions are authored. |
| A10 revisions | No future-method version-2 browser claim. | Native tests prove case-only nonpublication, future refinement under the same canonical ID and readable prior Work. |
| A11 recovery | Finite host continuations retain exact authoring/Work/binding IDs; saved reloads preserve affected native table counts. | Individual promotion-crash checkpoints and exact same-command recovery are native integration tier; final full-table hash readback is recorded below. |
| A12 authority | Exact recipient tool revocation hides Work/tools and adds no action; exact restore and explicit continuation complete the same Work. | Source-role changes, actor switches and policy ceilings have native/UI gates. |
| A13 composition | Supplier and six-operation onboarding use the same coordinator/runner; all three document formats preserve complete source clauses. | Arbitrary computation or unsupported transformations do not become executable from prose. |
| A14 compatibility | Original release wait/upload/reviewer correction completes the same Work. | Goal/Request origin parity is scoped native/API proof. |
| A15 scope | Denied operator sees no private tools/files/Work/method; outbound negative control is blocked. | Unsupported rules/checks and missing promotion rights are native compiler/service gates. |
| A16 normal hosting | Normal app/preview installation uses the production coordinator, with no private `learn` mutation. | Explicit configured/unconfigured `ReviewedCompanyWork` composition, zero constructor effects and fresh-host read pass natively; this is not production deployment. |
| A17 UX/files | Desktop review, progress, upload, source view and saved return plus 390×844 mobile capture; native/HTTP file hashes match. | Generated Chrome download events and broad usability/latency are unqualified. |
| A18 company reuse | Use-only recipient owns fresh inputs/grants/local binding; another scope is denied; restored recipient grant completes the original case. | Source-disclosure recovery and materialization remain separately native-tested. |

### Separately charged S1/S2 semantic proof

The [production semantic summary](artifacts/conversational-workflow-teaching-20261026/production-semantic-summary.json)
and retained per-contact ledgers distinguish actual authoring inference from authored execution
decisions. Source snapshots remain in their original local bundles; compact requests, responses,
feedback, outputs and closure receipts are preserved in this report's artifacts.

| Cohort | Actual contacts | Outcome and preserved failure |
| --- | ---: | --- |
| G0 core | 5 of 6; closed, unused 1 canceled | Pure draft/compiler before durable authoring: supplier semantics and unfamiliar repository composition pass native execution and independent output review. The model's filtered-CSV overclaim is preserved, corrected after native feedback and explicit scope clarification. |
| Production 01 | 2; closed | Selection and initial proposal preserved. A post-freeze authorization-check move changed source while contact 2 ran; the source guard stopped later dispatch. The source diff, exact receipts and canceled remainder remain intact. |
| Production 02 / S1 | 3; closed | Production coordinator rejects the unrelated saved method, derives a supplier draft and incorporates accepted/past-due nuance. Held-out files are uploaded after initial capture; actual authoring requests prove their rows/labels were never disclosed. The four-tool trial completes. An oracle-script envelope error occurs after completion; exact retained native bytes are independently rechecked without regeneration. |
| Production 03 / S2 | 3; closed | Unfamiliar local checkout → fixed AST/JSON/whitespace checks → packet → exact readback. The actual model first cites the draft ID as a source; native feedback rejects it and one bounded correction completes the four-tool workflow and exact-commit/packet oracle. |

Production partitions share the immutable **8-contact aggregate ceiling**; closed ledgers were
not reopened. Combined with G0, the change used **13 actual contacts**, all in authoring/selection.
Production used one of two permitted compiler/source repairs. Paid Ask, Work, Learning, identity,
embedding and company-API contacts in these cohorts are zero. Both production workflows use six
generic authored Work decisions; this establishes actual authoring/correction/composition followed
by real local tools, not actual Work-model competence, standing policy or measured business value.

### Saved Ask repair and final presentation

Actual app reload exposed an older order-sensitive answer digest: PostgreSQL JSONB reordered
nested `work_values`, so completed conversational rows could fail their signature read. New v3
issuance uses the same sorted compact JSON representation for both hash sites. The
[native digest receipt](artifacts/conversational-workflow-teaching-20261026/answer-release-digest.json)
records release → real JSONB roundtrip → successful saved read, changed-value rejection and exact
restoration with no additional inference. Versions 1/2 still require their original digest;
missing-version v1 decoding and v2/v3 strict current coverage remain intact. No historical answer
or signature is normalized or rewritten.

An old signature failure can reveal only a separately authorized current native operational
receipt. Its previous prose, citations and claimed report/action text are hidden; absent native
authority retains the error, and internal faults are not disguised as absence. Host06's
[fresh v3 read](artifacts/conversational-workflow-teaching-20261026/app/fresh-v3-roundtrip-host06.json)
keeps its visible answer intact. Its
[legacy operational return](artifacts/conversational-workflow-teaching-20261026/app/legacy-native-read-no-effects-host06.json)
leaves seven affected table counts unchanged. The
[current-message projection check](artifacts/conversational-workflow-teaching-20261026/final-query-projection-check.json)
inventories all six fresh and two saved response producers. Four focused ASGI tests exercise
saved valid, historical operational recovery, fault and absent-receipt paths; they do not
exercise every fresh branch. Internal reading context remains in reasoning custody, while the
visible query uses the original employee message.

Final host07 then opens both an old recovered bookmark and a new v3 bookmark in Chrome. Both
show their original clean title and complete current Work; v3 also preserves the authenticated
reply. The [complete readback proof](artifacts/conversational-workflow-teaching-20261026/app/final-readonly-no-effects.json)
compares canonical hashes of eight whole native tables, including Evidence, before host
construction and after the browser reads: all are identical. The worker is disabled and
Ask/selection/authoring/Work/model/external call counts stay zero. The
[visible proof](artifacts/conversational-workflow-teaching-20261026/app/final-visible-readonly-proof.json)
records the served `index-Btxm_DgQ.js` / `index-DAIB7Trj.css` assets and no console errors.
The later [terminal reused-method badge fix](artifacts/conversational-workflow-teaching-20261026/final-terminal-badge-check.json)
passes 20 focused UI tests and the production build (`index-XBqMgZLe.js`, same CSS). This is
component/build proof only: the retained browser captures precede that presentation-only fix
and still show its old badge. No browser result is transferred to the newer JavaScript.

Selected browser captures: [initial proposal](artifacts/conversational-workflow-teaching-20261026/app/01-proposed-method.jpg),
[corrected review](artifacts/conversational-workflow-teaching-20261026/app/02-corrected-plan.jpg),
[reusable method](artifacts/conversational-workflow-teaching-20261026/app/07-method-reusable.jpg),
[owner clarification](artifacts/conversational-workflow-teaching-20261026/app/06-onboarding-clarification.jpg),
[mobile Work](artifacts/conversational-workflow-teaching-20261026/app/12-mobile-reuse.jpg),
[corrected release result](artifacts/conversational-workflow-teaching-20261026/app/22-release-complete.jpg),
[old bookmark recovered without old prose](artifacts/conversational-workflow-teaching-20261026/app/23-final-old-recovered-clean-title.jpg),
[new v3 bookmark](artifacts/conversational-workflow-teaching-20261026/app/24-final-v3-clean-title-complete.jpg).

## Verification scope

Relevant checks cover the pure compiler, actual provider/wire contracts, native coordinator,
promotion/reuse/versions, qualification labels, document verifier, preparation codecs and
admission, Ask values, normal installation, Request work/events, saved origin/release behavior,
WorkflowReview, current Work/Files teaching controls, navigation/reload, session fences and
existing WorkReceipt/Goal launch consumers. The frontend production build and generated public
API snapshot check pass. A chunk-size warning remains a build warning, not an executed latency
or production-operation claim.

The [final preservation/lifecycle inventory](artifacts/conversational-workflow-teaching-20261026/final-preservation-lifecycle.json)
verifies all **1,921 original backup hashes**, zero missing files, **1,880 byte-identical** current
files and **41 mapped changed** baseline files. It inventories **35 additions** within the
original snapshot roots. All **702 original dirty-status paths** remain present; outside the
captured 1,921 files that is a presence check, not a complete content-preservation claim.
No original Python test case, frontend test title or nonempty historical record line was removed;
meaningful replacement assertions and supported advanced import are mapped explicitly in the
[short lifecycle review](artifacts/conversational-workflow-teaching-20261026/final-preservation-lifecycle.md).
The earlier 1,887/34 pre-close inventory remains preserved as an earlier stage. No merge,
cherry-pick, reset or whole-directory restoration was performed. This checkout
lacks `make consolidation-check`; absence is not a passing consolidation result, and no
consolidation occurred in this task.

Final runtime/client/build inventories do not constitute another actual-model or browser run.
Each cohort retains its captured source closure. The later Ask repair has native/ASGI/browser
readback proof; the final badge presentation has the separate component/build proof stated above.

## Remaining inputs, proof limits and cleanup

The system needs real employees to state decision-changing nuances, provide authoritative
examples/labels and confirm a bounded future-use scope. Tool and company access must exist under
reviewed native policy. Connecting company services, real Slack/Jira/email actions, standing
policy, independent human acceptance, measured adoption/improvement and production reliability
are not established by synthetic local trials. Unsupported tools/rules remain explicit gaps.
An unsettled physical model contact stays charged and held for receipt reconciliation; a reload
does not create a new allowance.

The five G0/production semantic databases are retired, with exact OID, zero-client and absent-catalog
receipts; generated repository Work checkouts are retired. The
[pre-app-close catalog recheck](artifacts/conversational-workflow-teaching-20261026/owned-retirement-recheck-before-app-close.json)
also confirms both completed early app databases absent. The
[final resource disposition](artifacts/conversational-workflow-teaching-20261026/p7-final-resource-disposition.json)
records the owner02 database `fyralis_teaching_app_7463982e6dcc`, exact OID `572330819`, zero
clients, ordinary owner cleanup and final absence. Its generated checkout is removed; all seven
finite browser hosts are stopped and their control-token files removed. Owner cleanup records
17,524,502,528 free bytes. The later
[root catalog/process recheck](artifacts/conversational-workflow-teaching-20261026/final-owned-resource-recheck.json)
confirms all eight named completed owned databases absent, all seven hosts gone, no retained
owned copies, and **17,538,285,568 free bytes**. It also confirms the original demo database's
OID `571171769` is unchanged. Original hosts on 5201/5202, original company data, closed
allowances and human pauses are preserved. No scheduler or integration connection was created.
The [original process readcheck](artifacts/conversational-workflow-teaching-20261026/original-demo-process-readcheck.json)
also finds the original 5201/5202 processes; it does not establish their availability or that they
serve this new runtime.

The [artifact manifest](artifacts/conversational-workflow-teaching-20261026/final-proof-manifest.json)
lists compact additions and hashes; existing failed cohorts and earlier manifests remain intact.
No credentials, bearer/control-token values, complete database or source-copy tree is added to
the report package.
