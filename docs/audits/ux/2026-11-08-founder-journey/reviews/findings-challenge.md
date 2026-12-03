# Independent finding challenge

Audit quality pass 2, 2026-11-08. Reviewer: product-model scope owner, independently reading
state-findings, adversarial-findings, accessibility-findings, current source, audit harnesses and
the parent's recorded browser evidence. No browser was controlled by this reviewer and no
application code, data, permissions or model state changed. This is an adjudication record for
the parent audit, not an additional list of defects to add to the count.

The source walkthrough and runtime characterization are useful evidence, but neither a passing
characterization test nor an automated impact label establishes user severity. A finding survives
only when its present mechanism, reachable user consequence and proof boundary are identifiable.

## Disposition summary

| Candidate | Disposition | Calibrated severity / proof |
| --- | --- | --- |
| ST-01 failed logout clears recovery and stops events | Retain; narrow wording to client pointers/subscription. | P1; controlled actual client, simulated DELETE 503, source confirms mounted-app consequence. Native data deletion, duplicate effects and production reconnect not proved. |
| ST-02 teaching/Request writing lost on same-person auth recovery | Retain. | P1 for unsent text loss across the promised recovery transition; exact teaching narration and attributed note characterized. Broader untested fields are inventory only. |
| Unranked ST-03 workflow correction key/resume | Keep as a hypothesis, not a ranked confirmed defect. | Source supports an epoch/key mismatch; no exact reauthentication→resume sequence or lost-text proof. |
| ST-04 unavailable Work/Requests deep links | Retain. | P2; current React + native saved-read session, blank main content after settling. Global Home recovery exists. |
| ST-05 workflow 422 detail dropped | Retain. | P2; native producer/shared decoder mismatch and controlled client result; full native correction→success remains unexecuted. |
| AQ-F01 late Request A source under B | Retain; qualify minimal request fixture. | P1 trust/cross-record evidence error; JSDOM and parent E15–E17 current browser corroboration, simulated HTTP. Not a native association/write/access bypass. |
| AQ-F02 denied reread keeps cached Request/source/controls | Retain; qualify fixture and authority claim. | P1 stale denied presentation/action affordance; controlled React and E18–E19 browser corroboration. Not proof of new unauthorized delivery or executable native bypass. |
| AQ-09 duplicated assessment | Retain once under the parent's browser finding. | P2; exact saved native Focus + component and N09 browser. Rendering normalization root, not duplicate model content. |
| A11Y-S01 faint 9px method correction/scope labels | **Withdraw for its named consumers.** | Current higher-specificity CSS already restores ink/14px/normal text. A stale declaration-only analysis is not a current source finding. |
| A11Y-S02 pending-save focus escapes modal | Retain. | P1 bounded keyboard interaction defect; source + parent's direct CUA observation; S20 preserves pending state and S21 positive completion. Persist direct focus probe alongside artifacts if available. |
| A11Y-S03 source/Decision failure announcement | Retain as source-only. | P2; no explicit alert/live region or focus transfer on initial async error. Actual screen-reader silence is not yet measured. |
| A11Y-S04 Draft follow-up label/name mismatch | Retain; **downgrade from P1 to P2** absent speech-task failure. | Native DOM + axe + source establish mismatch; automated `serious` is not a measured inability to activate. |

## One definite false positive: A11Y-S01

The review correctly identifies `.ask-result-content label` at
[app.css:563](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/design/app.css:563), but
stops its named consumer analysis before the current override:

```css
.workflow-review .workflow-correction label,
.workflow-review .workflow-save label,
.workflow-review .workflow-correction legend {
  color: var(--ink);
  font-size: 14px;
  letter-spacing: normal;
  text-transform: none;
}
```

[workflow-review.css:287](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/design/workflow-review.css:287)
is present in the current working source and loaded by
[WorkflowReview.tsx:14](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:14).
The specific label selector has specificity `(0,2,1)` versus `(0,1,1)` for the broad Ask rule;
it wins independently of import order. It covers the correction textarea label, case/future
radio labels, example labels within correction and future-use scope label named by S01.

The reported 2.6937:1 arithmetic is valid for the raw declared pair, but that pair is not the
resolved pair for these named labels. Withdraw the current P1 allegation and update the static
inventory's finding status; do not delete the original declaration from history or manufacture
a substitute violation. Other Ask descendants such as new generic preparation forms could be
inspected separately, but require a different named current consumer and resolved-style proof.

The parent and accessibility owner were notified. This challenge is based on the actual current
cascade, not on a memory that the issue was previously fixed.

## Why the state findings survive, with limits

### ST-01 — failed sign-out is a distinct partial client transition

[client.ts:531](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/client.ts:531)
increments the epoch, aborts streams and clears saved/pending Ask pointers before awaiting DELETE.
The ordinary 503 does not execute the successful logout reset/remount path in
[useProductData.ts:243](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/useProductData.ts:243).
The existing event subscriber captures the old epoch and requires it to match before scheduling
another poll. [client.ts:362](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/client.ts:362)
AQ-04 characterizes this exact partial failure, including the mock's one already-scheduled request.

Retain the root. Prefer "Failed sign-out clears Ask recovery pointers and stops event updates"
over a title implying server-side Ask deletion. Already-rendered answer data can still be in
memory; other query refresh triggers can still exist. The proof is that normal stored recovery
pointers and this event subscription are lost while the session is still usable, not that all
reading freezes forever or every native result disappears. Preserve epoch cancellation safeguards
when describing any later fix; success-only cleanup is not permission to release late foreign
responses.

### ST-02 — same-person recovery loss is not the accepted full-reload tradeoff

The approved plan says private text remains in the current app lifetime, explicitly distinguishes
full reload loss, and promises same-identity reauthentication recovery.
[unified-release-individual-access-20261106.md:188](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/unified-release-individual-access-20261106.md:188)
The shared provider survives the authentication gate, while Work teaching plain state and Request
DOM fields do not. The characterized narration and note are substantive unsent business input,
so this is a real affected-producer gap rather than a demand for new persistent storage.

Retain P1 for the exact loss cases. Do not infer that every field was tested, that saved native
records were deleted or that a different person's session should receive the writing. A failed
logout used in AQ-06 is deliberately a safe way to observe missing review without actually ending
the synthetic session; AQ-07/08 independently exercise reauthentication loss.

Unranked ST-03 is correctly held back. The epoch in
[WorkflowReview.tsx:116](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:116)
can change the writing key, but retained copy/recovery state is not equivalent to deleted text.
Do not count a possible direct-resume mismatch as a second confirmed data-loss defect.

### ST-04 — unsupported authorization is intentional; blank rendering is the issue

The current route parser accepts Work/Requests URLs; the feature component gates and hidden Home
container leave no main explanation under unavailable operations.
[ui.ts:3](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/state/ui.ts:3),
[App.tsx:2197](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:2197),
[App.tsx:2246](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:2246).
N19/N20 show the settled native-read scene. Retain P2 because Home remains reachable and neither
permission enforcement nor data storage is shown broken. A remedy must explain availability,
not turn unavailable pilot features on.

### ST-05 — error-schema mismatch is real but not all correction feedback is broken

The native adapter emits `detail` for 422 while shared `request()` reads only `message`/`issues`.
[workflow_authoring.py:65](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/workflow_authoring.py:65),
[client.ts:196](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/client.ts:196).
Actual native ValueError paths include stale example revisions and invalid named values;
[app/workflow_authoring.py:529](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/workflow_authoring.py:529)
then leads to the normal visible 400/422 error branch in
[WorkflowReview.tsx:463](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:463).
AQ-11 proves decoding loss through the actual shared client with a simulated native-shaped reply.

Retain P2 and the narrow producer/decoder description. Structured successful
`preparation_feedback` is a different, already working path. No native positive correction loop,
model understanding failure, server admission bypass or general conflict-recovery failure is
established by AQ-11.

## Request findings: valid UI failures, bounded fixture authority

AQ-F01's race does not depend on a native commitment: the unscoped source completion calls
`setSource` after selection has cleared the earlier value.
[CapabilityRequests.tsx:1174](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1174)
The browser recording [E17](../evidence/E17-late-source-on-B.dom.txt#L32) shows Request B's current
heading/terms and Request A's source locator/content under its details. Normal sequential source
close/switch is a positive control, not counterevidence against an overlapping response race.

AQ-F02 similarly has a current consumer root: `r` and `roles` use retained `detail.data`, while
the error is only additive. [CapabilityRequests.tsx:302](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:302)
The browser recording [E19](../evidence/E19-request-read-denied.dom.txt#L24) shows the failed-read
alert, cached Request B, its original source and Execute control simultaneously. Previously
authorized pixels remaining on screen are not a new server disclosure, but representing them as
current and leaving old action affordances enabled is a real frontend authority/currentness error.

**Fixture qualification:** The minimal records declare `in_progress` without an actual commitment;
the screen consequently says both "in progress" and "due Unknown — human confirmation required
before commitment." Do not report that contradiction as a production lifecycle defect, and do
not claim a native committed-request execution passed. The source race and failed-read rendering
operate independently of that missing commitment, so the invalid fixture field does not erase
their mechanically demonstrated UI mechanisms. A later repair gate must use an internally valid
native-shaped fixture and finish source/read restoration before making a broader lifecycle claim.

The captured Work-source and history setter siblings are plausible affected paths, not separately
runtime-confirmed findings. Count the unbound async-result root once; inventory all its actual
consumers for later scoped verification.

## Accessibility: evidence and severity challenge

### A11Y-S02

The source target query excludes disabled buttons but includes disabled inputs/textareas/selects.
[useDialogFocus.ts:18](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/useDialogFocus.ts:18)
Disabled fields can therefore become the trap's last boundary while Close is the only operable
target. This explains the parent's pending-save Tab result. The ordinary enabled-button tests
do not clear this state. S21 is valuable positive evidence that the authored save finishes and
the created Goal receives focus; it does not undo the pending-state escape.

Retain P1 as a bounded modal keyboard defect, not a universal keyboard lockout. The saved S20
DOM/JSON establishes the pending modal/disabled controls but does not itself store the direct
`activeElement=BODY`/`inDialog=false` probe reported by the parent. Preserve that direct CUA
observation with the final evidence so another reader can independently assess the exact focus
claim. Reverse traversal and failure/correction remain unexecuted until separately recorded.

### A11Y-S03

The initial source/Decision read errors really are plain paragraphs after a status-only loading
message and do not get explicit error focus.
[App.tsx:3304](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3304),
[App.tsx:4074](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:4074).
Retain P2 source evidence. Say "no explicit announcement semantics/focus transition" until a
screen reader is exercised, not "all screen readers are silent." Automatic axe coverage on a
successful Home scene does not examine this async state.

### A11Y-S04

Visible `Draft follow-up` differs from `Draft a follow-up for …`; current source and N10 establish
that discrepancy. Retain the label/name fix requirement, but downgrade P1 to P2 until the exact
speech-activation journey demonstrates likely task failure. Axe's `serious` impact is useful
standards evidence, not a product severity override. Keyboard users still have an operable button,
and the audit has not run a speech-control tool.

The separate raw Ask-dock node is correctly not auto-counted: its accessible name contains
"Ask Fyralis" and the Goal title, while the visible control includes supporting context/shortcut
text. Manual adjudication is necessary. Do not multiply a single automated rule into unqualified
defects or turn N02's zero violations into a whole-product pass.

## Product findings and new browser evidence: avoid inflation

- **PM-01 Home omission survives** with E01–E04 versus E02/E03. It is an attention aggregation
  omission, not evidence that every accessible Work wait is assigned to the current Person. Any
  later aggregation must preserve actual requester/recipient scope and human authority. E05/E06
  prove a fictional reply/return/result path; they do not prove native business effect or real
  company completion.
- **PM-02 should be P2 source-level hierarchy concern**, not a confirmed P1 missed obligation.
  Filtering non-current assessments is required conservative behavior, and the UI qualifies its
  view. The question is visibility of incomplete coverage. S13 positively preserves unrelated
  Atlas staffing after a Decision commit; no "Decision hides all work" claim survives.
- **PM-06 is a known recovery/privacy limitation, not a current implementation defect.** The
  product explicitly chooses memory-only writing and excludes full-reload recovery. Keep this
  as a product decision/expectation question unless a contradictory visible guarantee is proved.
  Do not merge it with ST-02's violated same-person reauthentication guarantee.
- **PM-07 is optionality ambiguity**, not false authority: a generic supporting inquiry can be
  offered without a personal intervention. Preserve the inquiry and distinguish optional help
  from a request to this Person; N09 does not establish a fabricated assignment.
- **PM-08's file instruction is a concrete P2.** E03's person-only question is followed by
  unconditional "Save the requested file…" before the answer. E06's successful fictional reply
  shows file upload is not mechanically required, so do not call it a submission blocker.
- **The empty-capability case remains source-only.** E10's filename says empty catalog, but its
  actual DOM has an available "Fictional packet method." It is not runtime proof of the empty
  catalog message or an empty-options defect.
- **Separate onboarding exists.** TrialOnboardingWebApp is an operator Slack/Notion OAuth and
  selection interface, independently launched by run_trial_onboarding.py. The founder React shell
  has no direct setup route/handoff; that narrower discoverability question survives. "No
  onboarding UI exists anywhere" does not.
- **S14/S15 dismissal suspicion is withdrawn.** The parent identified audit-overlay interference;
  S16 is the positive proper-dismissal control. No production receipt-dismissal defect survives.

## Count roots once

| Root / boundary | Findings or observations to consolidate | Keep separate |
| --- | --- | --- |
| Failed logout client transition | ST-01 + AQ-04 + later browser logout corroboration. | Same-person form draft ownership in ST-02. |
| Unregistered private writing producers | ST-02 + AQ-06/07/08. | Intentional full-reload memory limit; speculative workflow epoch-resume. |
| Unscoped Request async result | AQ-F01 and inventoried source/history siblings. | AQ-F02 denied cached-detail release is a different read-state root. |
| Denied Request consumer retains cached authority | AQ-F02 + E19. | No native access bypass claim. |
| Workflow error field mismatch | ST-05 + AQ-11. | Generic preparation form meaning PM-05; structured preparation feedback already works. |
| Assessment text normalization | AQ-09 + N09 duplicate paragraphs. | Optional generic inquiry PM-07 and preserved genuinely additional prose. |
| Modal operable-target enumeration | A11Y-S02 and any future verified disabled-field consumers. | Unannounced async result A11Y-S03. |
| Action label/name divergence | A11Y-S04 and any separately adjudicated equivalent controls. | Raw Ask-dock axe result until manually resolved. |
| Home attention contract excludes job waits | PM-01 + E01–E04. | Missing assessment coverage PM-02 has a different uncertainty/hierarchy mechanism. |

## Required closeout claims

The combined audit can accurately report current source defects, controlled React/client
characterizations, actual browser interactions with native saved reads and separately identified
synthetic HTTP/browser flows. It cannot call synthetic controls native mutations, authored replies
autonomous model behavior, a request fixture proof of actual commitment/delivery, or sampled
accessibility coverage complete WCAG conformance. Zero production-code edits is compatible with
substantial audit evidence; no application test rerun was needed for this adjudication text.

This pass withdraws one concrete false-positive mechanism, recommends one accessibility severity
downgrade and one product severity downgrade, separates an intentional memory tradeoff from data
loss, and preserves the real failure roots with their successful controls and remaining gates.
