# 05 — Detailed findings

This register is the final adjudicated finding set. It consolidates independent reviews without counting their duplicate symptoms. Six High, fifteen Medium and one Low finding remain; none is rated Critical. Severity describes likely user consequence, while confidence describes evidence strength. Source-only comprehension claims are marked strongly inferred. The audit did not measure real founders’ feelings or task success.

The intended founder outcome is one reliable place to understand company constraints, see what actually needs them, initiate useful work and return after interruptions. Existing native authority and freshness distinctions remain requirements, not clutter to remove blindly. [Experience model](01-product-experience-model.md), [journeys](03-end-to-end-journey-maps.md), [coverage and limits](08-coverage-confidence-report.md).

| ID | Severity | Finding | Evidence mode |
| --- | --- | --- | --- |
| [UX-01](#ux-01) | High | Home leaves human Work waits outside the founder’s starting point | Confirmed: source boundary and current-UI fictional Work case. Native personal routing and contract wait runtime unverified. |
| [UX-02](#ux-02) | High | Same-person recovery and sign-out do not protect all private writing | Confirmed: current App browser and isolated component session sequences; no native company save or production identity withdrawal. |
| [UX-03](#ux-03) | High | A delayed original source can appear under a different Request | Confirmed: current App CUA and independent controlled component sequence. Native cross-process race untested. |
| [UX-04](#ux-04) | High | A denied Request reread leaves cached content and execution controls visible | Confirmed: simulated403 through current App in browser and component test; production revocation unqualified. |
| [UX-05](#ux-05) | High | Failed sign-out loses Ask recovery pointers and event continuity | Confirmed: actual client runtime with simulatedHTTP/fake timers and source trace. Real network/provider continuation untested. |
| [UX-06](#ux-06) | Medium | Unavailable Work and Requests deep links render a blank main view | Confirmed: current-source browser with native saved-read session; permission restoration untested. |
| [UX-07](#ux-07) | Medium | Retrying saved work incorrectly requires permission to create a new Ask | Confirmed: current App isolated component success/error comparison, simulatedHTTP; no production saved-work outage. |
| [UX-08](#ux-08) | Medium | Expanded assessment repeats the entire saved explanation | Confirmed: actual saved company text in browser and independent current component test. |
| [UX-09](#ux-09) | High | Keyboard focus escapes a Goal modal while saving | Confirmed: actual browser key interaction in isolated synthetic current App plus successful save; no real company mutation. |
| [UX-10](#ux-10) | Medium | Native correction guidance is discarded by the shared error decoder | Confirmed: actual shared decoder runtime; visible consumer source-traced. Native correction→success not executed. |
| [UX-11](#ux-11) | Medium | Initial source and Decision load errors lack announcement semantics | Strongly inferred user impact: current source-confirmed semantics omission; no screen-reader task proof. |
| [UX-12](#ux-12) | Medium | The visible follow-up command differs from its accessible name | Confirmed label/name discrepancy; supported speech-tool activation untested. |
| [UX-13](#ux-13) | Medium | Work and Work requests require the founder to choose an internal model | Strongly inferred usability failure from confirmed entry/model overlap; real-founder comprehension untested. |
| [UX-14](#ux-14) | Medium | Coverage uncertainty can sit behind a reassuring attention headline | Strongly inferred: current source-confirmed disclosure pattern; exact partial-coverage reading task not executed. |
| [UX-15](#ux-15) | Medium | Founder-facing prerequisite messages lack an actionable operator handoff | Strongly inferred: confirmed source-level missing shell handoff; actual launch wrapper and external support process unverified. |
| [UX-16](#ux-16) | Medium | Correction forms can require schema knowledge the founder was never given | Strongly inferred: source-confirmed model limitation; unfamiliar-founder completion and native corrected success untested. |
| [UX-17](#ux-17) | Medium | An unassigned factual inquiry can read like another obligation | Strongly inferred comprehension issue; exact native co-presence confirmed, no user study. |
| [UX-18](#ux-18) | Medium | A simple Work question is preceded by an unnecessary file task | Confirmed: current browser wording and text-only fictional completion, source explains generic placement. |
| [UX-19](#ux-19) | Medium | Saving a personal reply can move the reader to an unrelated completed check | Confirmed: actual synthetic save/retry/settlement and independent controlled transition variants. Native company report not mutated. |
| [UX-20](#ux-20) | Low | Optional operator setup returns to an unchecked form after a successful save | Confirmed native handler/service behavior with a replaced memory-only storage writer; browser native POST and real config files untested. |
| [UX-21](#ux-21) | Medium | The separate operator page omits language and a main landmark | Confirmed source omissions and isolated static-copy scan; actual speech/landmark task behavior unverified. |
| [UX-22](#ux-22) | Medium | Return to answer can leave the answer hidden behind Company updates | Confirmed: actual CUA sequence plus independent current App component test; response is authored fixture text, not live model. |

<a id="ux-01"></a>

## UX-01 — Home leaves human Work waits outside the founder’s starting point

**Severity:** High. **Review aliases:** PM-01.

**Abstraction level**

A conceptual model; B information architecture; C cross-feature journey

**Affected users and journeys**

Founder returning to discover what needs them; Work human-question and delivery-contract attention journeys.

**Location**

web/src/app/App.tsx:2252; web/src/app/PersonalGoalHome.tsx:454; web/src/app/WorkReceipt.tsx:187; web/src/model.ts:483,755; src/fyralis/app/decisions.py:231.

**Expected behavior**

A personal starting point should reveal authorized, genuinely routed input needs across supported work, or clearly delimit its attention coverage. Accessibility of a job alone is not personal assignment.

**Observed behavior**

Home consumes personal Goals and Decision waiting items. Two fictional Work records shown as waiting for human input are visible in Work, with a question and reply form, but absent from Home. Formal contract attention is also outside these Home inputs by source. The browser scene had a populated Goal agenda; an empty Goal agenda plus these waits was not exercised.

**Root cause / best-supported hypothesis**

Attention is modeled by selected domain producers, rather than a person-routed projection across obligations. Work and contract lifecycles have separate return points.

**User impact**

The founder must remember and poll subsystems to discover unfinished work. Missing an important answer is a plausible consequence, not an observed real-company incident.

**Reproduction steps**

1. Use the isolated extended fixture with its two human-question Work waits.
2. Open Home and inspect the attention agenda.
3. Open Work, select packet A and read “Who should review packet A?”.
4. Return Home; no entry for that wait is present.

**Evidence**

- [evidence/E01-home-with-work.dom.txt](evidence/E01-home-with-work.dom.txt)
- [evidence/E02-work-hub.dom.txt](evidence/E02-work-hub.dom.txt)
- [evidence/E03-waiting-work-detail.jpg](evidence/E03-waiting-work-detail.jpg)
- [evidence/E04-home-missing-work-attention.dom.txt](evidence/E04-home-missing-work-attention.dom.txt)
- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)

**Recommended remediation**

Define Home’s attention contract and project person-routed, authorized waits into a single entry, retaining the actual Decision, Work and contract response semantics.

**Tradeoffs and dependencies**

Requires reliable recipient/initiator routing. Do not assign all readable Work to the viewer, revive stale requests, merge authority objects, or resume work automatically. The initial browser fixture had a noncanonical Request actor; the Work/Home omission is corroborated by source and the corrected fixture, not native assignment proof.

**Confidence**

Confirmed: source boundary and current-UI fictional Work case. Native personal routing and contract wait runtime unverified.

**Verification strategy**

Given a genuinely routed Work wait, Decision and contract question, prove Home→exact question→explicit authorized answer→same-case receipt→Home update; include accessible-but-unassigned, stale, denied and incomplete-data controls.

<a id="ux-02"></a>

## UX-02 — Same-person recovery and sign-out do not protect all private writing

**Severity:** High. **Review aliases:** ST-02, AQ-06, AQ-07, AQ-08.

**Abstraction level**

C interruption; E state/persistence; H trust

**Affected users and journeys**

People drafting Work teaching narration or Request notes/terms during session expiry; teaching authors explicitly signing out.

**Location**

web/src/app/WorkHub.tsx:75–96; CapabilityRequests.tsx:35–59,80–116; App.tsx:130–145,229–296,1944–1950; GoalDrafts.tsx:24–45.

**Expected behavior**

The approved same-person in-memory recovery guarantee should cover comparable unsent writing. Explicit sign-out should account for substantive teaching text before discarding it.

**Observed behavior**

Teaching narration and an attributed Request note disappear after a simulated 401 and same-person sign-in, with no recovery entry. Nonempty teaching also allows immediate sign-out without the draft-discard review. Request internal switching has a working guard, but its boolean dirty flag does not restore values after authentication unmount.

**Root cause / best-supported hypothesis**

Text lives in component state or DOM fields outside the shared draft Map. Tracking unsaved=true is not ownership of the actual writing.

**User impact**

A founder must reconstruct details, attribution and wording after an ordinary interruption. Saved native records are not deleted; the affected artifact is unsent writing.

**Reproduction steps**

1. Type distinct teaching narration or a Request attributed note without sending.
2. Expire the synthetic session and sign in as the same canonical person.
3. Reopen the exact form; observe empty values and absent Unsent writing entry.
4. Separately type teaching narration and choose Sign out; no discard review appears.

**Evidence**

- [evidence/E21-request-note-before-expiry.dom.txt](evidence/E21-request-note-before-expiry.dom.txt)
- [evidence/E22-session-expired-with-note.dom.txt](evidence/E22-session-expired-with-note.dom.txt)
- [evidence/E24-request-note-lost.dom.txt](evidence/E24-request-note-lost.dom.txt)
- [evidence/E27-untracked-teaching-writing.dom.txt](evidence/E27-untracked-teaching-writing.dom.txt)
- [evidence/E29-teaching-empty-after-login.dom.txt](evidence/E29-teaching-empty-after-login.dom.txt)
- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [reviews/state-findings.md](reviews/state-findings.md)

**Recommended remediation**

Bring these actual writing producers into the existing identity-scoped draft custody, including sign-out accounting and exact form context.

**Tradeoffs and dependencies**

Preserve per-tenant/person isolation, different-person discard review and current object/version checks. Restoring tool arguments must never execute them. Full browser reload durability is an intentional separate limitation, withdrawn as a defect.

**Confidence**

Confirmed: current App browser and isolated component session sequences; no native company save or production identity withdrawal.

**Verification strategy**

For each affected producer prove same-person expiry→exact text restored→explicit permitted submission; different-person isolation, sign-out cancel/discard, navigation detours and stale-version correction. No automatic send.

<a id="ux-03"></a>

## UX-03 — A delayed original source can appear under a different Request

**Severity:** High. **Review aliases:** AQ-F01, AQ-01.

**Abstraction level**

E asynchronous state; G transition; H trust

**Affected users and journeys**

Request readers switching quickly between related contracts while evidence loads.

**Location**

web/src/app/CapabilityRequests.tsx: source/history state and selected Request handlers; see exact source anchors in reviews/adversarial-findings.md.

**Expected behavior**

Evidence shown under Request B must belong to B. A late A response must not overwrite the currently selected object’s reading context.

**Observed behavior**

With A’s original source held pending, selecting B and then releasing A displays Source A under the B heading. Normal source close→switch→open B is a successful control.

**Root cause / best-supported hypothesis**

Request-local asynchronous source state is released without correlating the response to the current Request selection.

**User impact**

The founder can attribute one request’s evidence to another and act on a wrong mental model. No actual decision or external action was executed.

**Reproduction steps**

1. Select Request A in the fictional extended fixture.
2. Delay A’s original-source read and open that source.
3. Switch to Request B.
4. Release the pending A read; observe B heading with A original source.

**Evidence**

- [evidence/E15-source-A-pending.dom.txt](evidence/E15-source-A-pending.dom.txt)
- [evidence/E16-request-B-before-source.dom.txt](evidence/E16-request-B-before-source.dom.txt)
- [evidence/E17-late-source-on-B.jpg](evidence/E17-late-source-on-B.jpg)
- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Bind every source/history response to the Request identity and read generation; clear or intentionally retain only identity-matched detail during selection changes.

**Tradeoffs and dependencies**

Preserve legitimate source reading, history and exact-opener return. The minimal fictional in_progress records omit commitments/deadlines; those omissions are not findings or proof of valid native contract creation.

**Confidence**

Confirmed: current App CUA and independent controlled component sequence. Native cross-process race untested.

**Verification strategy**

Prove A-pending→B→A resolves never releases A under B; then B’s own source succeeds, correct source identity remains visible, and denied/aborted reads do not revive old content.

<a id="ux-04"></a>

## UX-04 — A denied Request reread leaves cached content and execution controls visible

**Severity:** High. **Review aliases:** AQ-F02, AQ-02.

**Abstraction level**

E permission-dependent state; H trust/privacy

**Affected users and journeys**

Request users whose currently open object can no longer be read or whose detail access fails with403.

**Location**

web/src/app/CapabilityRequests.tsx: cached selected detail, refresh handler and execution rendering; exact anchors in adversarial review.

**Expected behavior**

A current denied reread should suppress previously cached private detail and action affordances until access is revalidated, while explaining recovery.

**Observed behavior**

After B’s detail/source is visible, refreshing with a simulated403 displays “Records could not load” and Retry while leaving B’s cached text/source and enabled Execute control. Restoring access and retrying succeeds. No Execute POST was attempted.

**Root cause / best-supported hypothesis**

The error path records the failed read without invalidating/suppressing the cached object and stale role-derived action surface.

**User impact**

The product simultaneously signals unreadable and actionable. It can retain content after a denial and invite an action whose authority has not been freshly established. This is not proof of a backend authorization bypass.

**Reproduction steps**

1. Read Request B and its original source.
2. Make the detail reread return403.
3. Refresh work and answers.
4. Observe the error alongside retained detail/source and Execute; restore access and Retry as the positive control.

**Evidence**

- [evidence/E18-current-source-B.jpg](evidence/E18-current-source-B.jpg)
- [evidence/E19-request-read-denied.jpg](evidence/E19-request-read-denied.jpg)
- [evidence/E20-request-access-restored.dom.txt](evidence/E20-request-access-restored.dom.txt)
- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Treat a denied current read as an unavailable-object presentation state; hide cached private reading/action content and preserve only safe draft/recovery context.

**Tradeoffs and dependencies**

Do not erase unsent notes as a side effect. Preserve the native denial, do not infer authority from a cached role, and distinguish transient failures from permission withdrawal. No native write bypass was tested.

**Confidence**

Confirmed: simulated403 through current App in browser and component test; production revocation unqualified.

**Verification strategy**

Current detail→denied reread→no stale text/actions→authorized restore→fresh read and normal explicit action, with no mutation while denied; prove draft isolation and no late response resurrection.

<a id="ux-05"></a>

## UX-05 — Failed sign-out loses Ask recovery pointers and event continuity

**Severity:** High. **Review aliases:** ST-01, AQ-04.

**Abstraction level**

C interrupted work; E lifecycle; H recovery

**Affected users and journeys**

Authenticated users signing out with saved or pending Ask work when DELETE session fails.

**Location**

web/src/api/client.ts:365–405,532–545; web/src/app/useProductData.ts:113–126,246–258; App.tsx:1944–1960.

**Expected behavior**

A failed sign-out must either suspend the workspace coherently or retain/recover same-session request identities and freshness subscription.

**Observed behavior**

Before DELETE succeeds, logout increments sessionEpoch, aborts streams and clears saved/global/scoped Ask recovery IDs. A503 leaves the session authenticated with those IDs removed and the old event subscription unable to continue reconnecting. Independent Focus/Work polling, focus refetch or manual reads may still work.

**Root cause / best-supported hypothesis**

Eager cleanup has no rollback/rebind on ordinary failure; the stable mounted event hook does not reinitialize for the changed epoch.

**User impact**

“Sign out failed” understates a loss of continuity. The founder may lose the normal route to still-existing work and continue with weaker event freshness. Native work deletion, permanent staleness and duplicate execution were not established.

**Reproduction steps**

1. In the isolated client test establish saved and pending Ask identities and an event subscription.
2. Return503 for DELETE /api/session while retaining authenticated GET /session.
3. Invoke logout.
4. Inspect lost recovery IDs and settled subscription behavior without issuing another Ask.

**Evidence**

- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [scripts/adversarial.audit.test.tsx](scripts/adversarial.audit.test.tsx)
- [reviews/state-findings.md](reviews/state-findings.md)

**Recommended remediation**

Make client logout success/failure transitions coherent: preserve recoverable identities until confirmed closure, or expose deliberate suspension and rebind after authenticated failure.

**Tradeoffs and dependencies**

Keep cross-account epoch fencing and stream cancellation; simply delaying all safeguards would introduce late-response leaks. No new durable draft system is required.

**Confidence**

Confirmed: actual client runtime with simulatedHTTP/fake timers and source trace. Real network/provider continuation untested.

**Verification strategy**

Fail pre-contact and uncertain-response logout; prove exact IDs recoverable, current-session subscription resumes after revalidation, cross-person late results remain blocked, and retry creates no new native work.

<a id="ux-06"></a>

## UX-06 — Unavailable Work and Requests deep links render a blank main view

**Severity:** Medium. **Review aliases:** ST-04.

**Abstraction level**

B navigation; C return; E availability

**Affected users and journeys**

Read-only users opening bookmarks, shared URLs or returning after operations become unavailable.

**Location**

web/src/state/ui.ts:3–18; web/src/app/App.tsx:2197–2252.

**Expected behavior**

An unavailable destination should explain its status and offer a meaningful return without reading or executing unauthorized work.

**Observed behavior**

After the real saved Alpen session settles, ?view=work and ?view=requests show the header/Ask but blank main content. Home remains globally reachable; there is no in-content reason or recovery.

**Root cause / best-supported hypothesis**

URL section state is accepted before availability is reconciled; feature content is omitted but the Home fallback is hidden.

**User impact**

A valid-looking bookmark appears broken. The founder must infer whether it is loading, empty, denied or unsupported.

**Reproduction steps**

1. Use the native saved-read session with Work/Requests operations absent.
2. Open ?view=work and allow session to settle.
3. Repeat for ?view=requests.
4. Observe blank main rather than a named unavailable state.

**Evidence**

- [evidence/N19-denied-work-deeplink.jpg](evidence/N19-denied-work-deeplink.jpg)
- [evidence/N20-denied-requests-deeplink.jpg](evidence/N20-denied-requests-deeplink.jpg)
- [reviews/state-findings.md](reviews/state-findings.md)

**Recommended remediation**

Resolve unavailable route state explicitly with accurate reason and a safe return destination.

**Tradeoffs and dependencies**

Do not turn URL object IDs into authority or silently redirect under an unchanged URL. Preserve browser back and private drafts.

**Confidence**

Confirmed: current-source browser with native saved-read session; permission restoration untested.

**Verification strategy**

Both direct URLs under absent/false/true operations, session loading and withdrawal; unavailable state has named main and usable return, authorized positive flows remain available.

<a id="ux-07"></a>

## UX-07 — Retrying saved work incorrectly requires permission to create a new Ask

**Severity:** Medium. **Review aliases:** AQ-F03, AQ-12.

**Abstraction level**

D recovery; E operation dependencies

**Affected users and journeys**

Read-only users retrieving an existing saved work receipt after a transient GET failure.

**Location**

web/src/app/App.tsx:2089–2090; saved Ask receipt read recovery in api/client.ts and useProductData.

**Expected behavior**

A permitted same-ID saved receipt GET should remain retryable independently of authority to issue a new Ask.

**Observed behavior**

With operation.ask=false, the automatic saved receipt GET fails503 and Retry saved work is disabled. A fresh mount with the same profile can GET the same completed receipt. The focused case makes exactly two GETs and zero POSTs.

**Root cause / best-supported hypothesis**

The read retry button reuses canAsk, a new-work capability gate, instead of the saved-read operation’s actual preconditions.

**User impact**

The founder encounters a dead recovery control for information they can lawfully read, potentially resorting to reload.

**Reproduction steps**

1. Mount current App with a saved Ask ID and ask=false.
2. Fail its first saved GET transiently.
3. Observe disabled Retry saved work.
4. Fresh-mount the same profile and saved ID; return successful receipt to prove read permission.

**Evidence**

- [evidence/saved-read-retry-vitest.log](evidence/saved-read-retry-vitest.log)
- [scripts/adversarial.audit.test.tsx](scripts/adversarial.audit.test.tsx)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Decouple read retry from new Ask issuance and retain exact saved identity and context.

**Tradeoffs and dependencies**

A retry must remain GET-only and revalidate session/read access; it must not silently start a replacement Ask or widen allowance.

**Confidence**

Confirmed: current App isolated component success/error comparison, simulatedHTTP; no production saved-work outage.

**Verification strategy**

Read-only transient failure→enabled exact-ID GET retry→receipt; denied read still withheld, no POST, no new allowance or paused-work continuation.

<a id="ux-08"></a>

## UX-08 — Expanded assessment repeats the entire saved explanation

**Severity:** Medium. **Review aliases:** AQ-09.

**Abstraction level**

F reading hierarchy; G disclosure; H cognitive load

**Affected users and journeys**

Goal readers seeking the fuller landscape and supporting assessment.

**Location**

web/src/app/GoalConversation.tsx:117–126,268–279; CitedAnswer assessment segments.

**Expected behavior**

Each saved explanation appears once; genuinely additional fallback content remains available.

**Observed behavior**

For the native saved docs Goal, opening Assessment & sources renders all three full paragraphs twice. The native text equals the segment join with one newline; the comparison uses two, so equivalent prose is treated as extra explanation.

**Root cause / best-supported hypothesis**

Presentation-level whitespace normalization compares two encodings as different content.

**User impact**

The expanded detail doubles reading effort and makes the founder wonder whether a distinct second judgment exists. This is a rendering defect, not evidence of model repetition.

**Reproduction steps**

1. Open the saved “Make Testnet III the default docs” native Goal.
2. Expand Assessment & sources.
3. Compare the three cited paragraphs with the additional explanation beneath them.

**Evidence**

- [evidence/N09-assessment.jpg](evidence/N09-assessment.jpg)
- [evidence/N09-assessment.dom.txt](evidence/N09-assessment.dom.txt)
- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Normalize equivalent representations before deciding fallback prose is additional; render the full explanation once.

**Tradeoffs and dependencies**

Do not delete genuinely distinct explanation or source citations. Avoid broad text summarization as a repair for a deterministic display defect.

**Confidence**

Confirmed: actual saved company text in browser and independent current component test.

**Verification strategy**

Exact saved Focus renders each segment once; a distinct fallback remains visible; citations and original-source return still work.

<a id="ux-09"></a>

## UX-09 — Keyboard focus escapes a Goal modal while saving

**Severity:** High. **Review aliases:** A11Y-S02.

**Abstraction level**

E pending state; G keyboard; H accessibility

**Affected users and journeys**

Keyboard users creating or revising a Goal on a slow response.

**Location**

web/src/app/useDialogFocus.ts:18–29,41–57; GoalFeedback.tsx:969–974,1017–1019,1045–1047,1064–1074.

**Expected behavior**

While aria-modal remains active, Tab stays within its operable controls; successful save transfers focus meaningfully.

**Observed behavior**

During a synthetic3000ms save, Close is enabled and the text/Save controls disabled. Tab from Close moves activeElement to BODY outside the still-mounted modal. The later synthetic201 succeeds and focuses the created Goal.

**Root cause / best-supported hypothesis**

The shared trap excludes disabled buttons but includes disabled fields as boundaries, disagreeing with actual tab order.

**User impact**

The keyboard layer no longer matches the visible modal, making pending progress/disposal unpredictable. Reverse traversal is source-derived risk, not separately executed.

**Reproduction steps**

1. Open Add goal in the synthetic fixture and enter a valid distinct draft.
2. Hold the save response for3000ms and click Save goal.
3. Focus Close, then press Tab while Saving is visible.
4. Observe BODY/inDialog=false; allow success and inspect the created Goal.

**Evidence**

- [evidence/S20-pending-goal-save-focus.jpg](evidence/S20-pending-goal-save-focus.jpg)
- [evidence/S20-focus-observation.json](evidence/S20-focus-observation.json)
- [evidence/S21-goal-created.dom.txt](evidence/S21-goal-created.dom.txt)
- [reviews/accessibility-findings.md](reviews/accessibility-findings.md)

**Recommended remediation**

Build trap boundaries from visible, currently operable targets, including disabled fields/fieldsets; wrap on Close or the dialog when it is the only available target.

**Tradeoffs and dependencies**

Shared helper consumers include source/decision/recovery dialogs; retain Escape, exact-opener restoration and explicit handoffs. Modal standards: https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/.

**Confidence**

Confirmed: actual browser key interaction in isolated synthetic current App plus successful save; no real company mutation.

**Verification strategy**

Pending forward/reverse traversal, failure→retained draft→correction→successful save, ordinary close/open and exact focus return across affected helper consumers.

<a id="ux-10"></a>

## UX-10 — Native correction guidance is discarded by the shared error decoder

**Severity:** Medium. **Review aliases:** ST-05, AQ-11.

**Abstraction level**

D validation; E producer/consumer contract; G feedback

**Affected users and journeys**

Method users/authors correcting selected inputs or examples after a400/422 rejection.

**Location**

src/fyralis/product/workflow_authoring.py:65–70; src/fyralis/app/workflow_authoring.py:529–552; web/src/api/client.ts:196–207; WorkflowReview.tsx:18–23,463–468.

**Expected behavior**

A rejected attempt should retain its text and expose the native public reason needed for an explicit valid correction.

**Observed behavior**

The producer sends {error:"workflow_needs_correction", detail:<specific guidance>}. The shared decoder reads message/issues only and emits an ApiError with the code as message. WorkflowReview displays it. Structured preparation_feedback and deliberate409 refresh handling are separate paths.

**Root cause / best-supported hypothesis**

Public error fields disagree across producer and consumer.

**User impact**

Safe rejection becomes a guessing loop. This proves lost guidance, not successful corrected execution or incorrect native admission.

**Reproduction steps**

1. Return the exact native-shaped422 with actionable detail in the isolated HTTP fixture.
2. Call the actual workflow command/shared request decoder.
3. Inspect the resulting ApiError shown by the source-traced WorkflowReview consumer.

**Evidence**

- [evidence/adversarial-vitest.log](evidence/adversarial-vitest.log)
- [scripts/adversarial.audit.test.tsx](scripts/adversarial.audit.test.tsx)
- [reviews/state-findings.md](reviews/state-findings.md)

**Recommended remediation**

Declare a shared public correction error contract and preserve concise, safe validation guidance through decoding and rendering.

**Tradeoffs and dependencies**

Do not expose arbitrary internal exceptions or auto-retry a rejected command. Preserve source/example revisions, authority denials and uncertain command identity.

**Confidence**

Confirmed: actual shared decoder runtime; visible consumer source-traced. Native correction→success not executed.

**Verification strategy**

Real native adapter422→decoder→visible reason→explicit corrected input→native success, with stale/denied controls and unchanged exact-command uncertainty behavior.

<a id="ux-11"></a>

## UX-11 — Initial source and Decision load errors lack announcement semantics

**Severity:** Medium. **Review aliases:** A11Y-S03.

**Abstraction level**

E asynchronous failure; G feedback; H accessibility

**Affected users and journeys**

Nonvisual users opening evidence or a Decision when the initial load fails.

**Location**

web/src/app/App.tsx:3304–3322,4074–4094; useDialogFocus.ts:30–34.

**Expected behavior**

A load outcome arriving after focus enters the dialog should be announced or deliberately focused, with recovery discoverable.

**Observed behavior**

Loading uses role=status. The newly inserted initial failure is a plain local-error paragraph without alert/live semantics or focus transfer. Explicit Retry completion does focus the panel; the omission is the initial result.

**Root cause / best-supported hypothesis**

The async error branch does not use the app’s established announced-result pattern.

**User impact**

A screen-reader user may hear loading but not its failed outcome and have to search for newly inserted recovery content. Actual assistive output was not exercised.

**Reproduction steps**

1. Defer then fail initial source or Decision loading in an isolated fixture.
2. Leave focus on Close.
3. Inspect the inserted error semantics/focus; then retry with an authorized success and close to the opener.

**Evidence**

- [reviews/accessibility-findings.md](reviews/accessibility-findings.md)
- [evidence/a11y-static-inventory.json](evidence/a11y-static-inventory.json)

**Recommended remediation**

Use one coherent alert/status or a deliberate meaningful error focus handoff, retaining truthful access-denial copy.

**Tradeoffs and dependencies**

Avoid duplicate announcements and unnecessary typing interruption. Relevant standard: https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html.

**Confidence**

Strongly inferred user impact: current source-confirmed semantics omission; no screen-reader task proof.

**Verification strategy**

Initial error→announced reason/recovery→authorized retry→correct reading→exact opener for both consumers, including manual supported screen reader and no double announcement.

<a id="ux-12"></a>

## UX-12 — The visible follow-up command differs from its accessible name

**Severity:** Medium. **Review aliases:** A11Y-S04.

**Abstraction level**

F command labeling; G speech/keyboard; H accessibility

**Affected users and journeys**

Goal readers using speech control or combining visual and spoken labels.

**Location**

web/src/app/GoalBrief.tsx:1103–1114.

**Expected behavior**

The accessible command contains the visible “Draft follow-up” unchanged, with any check context appended.

**Observed behavior**

Visible “Draft follow-up” becomes aria-label “Draft a follow-up for [condition]”; the visible phrase is absent as a contiguous command. N10 axe flags it. The raw Ask-dock and prototype brand flags remain unadjudicated, not additional confirmed defects.

**Root cause / best-supported hypothesis**

An explicit accessible-name override drifted from revised visible wording.

**User impact**

The visible command and exposed command differ. Speech task failure is plausible but untested; the action remains keyboard reachable. Final severity is Medium despite the specialist’s preliminary High/axe serious rating: recoverable local command friction is not equivalent to a demonstrated blocked journey.

**Reproduction steps**

1. Open native saved Goal and select its unmet check with the optional follow-up action.
2. Compare visible button text and computed accessible name in N10.
3. Inspect the matching current attribute/text source.

**Evidence**

- [evidence/N10-goal-accessibility.json](evidence/N10-goal-accessibility.json)
- [evidence/N10-goal-accessibility.dom.txt](evidence/N10-goal-accessibility.dom.txt)
- [reviews/accessibility-findings.md](reviews/accessibility-findings.md)
- [reviews/findings-challenge.md](reviews/findings-challenge.md)

**Recommended remediation**

Keep the visible phrase intact in the accessible name and append exact check context, or derive the name from visible text plus contextual description.

**Tradeoffs and dependencies**

Retain private/no-send wording and scope. Relevant criterion: https://www.w3.org/WAI/WCAG22/Understanding/label-in-name.html. Raw axe impact is not the product-severity scale.

**Confidence**

Confirmed label/name discrepancy; supported speech-tool activation untested.

**Verification strategy**

Exact label-in-name regression plus successful keyboard and speech activation into the intended private draft/check with a working return path.

<a id="ux-13"></a>

## UX-13 — Work and Work requests require the founder to choose an internal model

**Severity:** Medium. **Review aliases:** PM-03.

**Abstraction level**

A conceptual model; B naming/entry

**Affected users and journeys**

First-time or occasional users trying to get an outcome done with both operations available.

**Location**

web/src/app/App.tsx:1844; WorkHub.tsx:639,730; CapabilityRequests.tsx:350,735,1272.

**Expected behavior**

The user should choose a business intention and understand any commitment boundary before needing internal domain knowledge.

**Observed behavior**

Peer destinations Work and Work requests both use request language. Work leads to Ask/native jobs; Work requests leads to a Provider/Capability quantity-unit-destination-specification-acceptance contract. The native distinctions are real; the top-level nouns do not explain them.

**Root cause / best-supported hypothesis**

Domain lifecycles are exposed as near-synonymous navigation before their business purpose is clear.

**User impact**

Misrouting and uncertainty about where an Ask-created job will reappear are plausible. No participant study measured comprehension or wrong-path frequency.

**Reproduction steps**

1. In the extended fixture inspect both peer destinations and their initial calls to action.
2. Start New request and inspect terms review without committing.
3. Compare with Work’s Ask initiation and saved Work receipt.

**Evidence**

- [evidence/E02-work-hub.dom.txt](evidence/E02-work-hub.dom.txt)
- [evidence/E09-work-requests.dom.txt](evidence/E09-work-requests.dom.txt)
- [evidence/E12-request-review.dom.txt](evidence/E12-request-review.dom.txt)
- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)

**Recommended remediation**

Clarify entry intentions and shared work-creation language; preserve formal delivery commitment/acceptance as an explicit separate boundary.

**Tradeoffs and dependencies**

Do not merge backend objects just to shorten navigation. Validate language with outcome-only unfamiliar tasks before restructuring.

**Confidence**

Strongly inferred usability failure from confirmed entry/model overlap; real-founder comprehension untested.

**Verification strategy**

Unfamiliar founder selects the correct path for one-off preparation vs formal service delivery, recognizes consequence, recovers from a wrong entry and finds the resulting item later.

<a id="ux-14"></a>

## UX-14 — Coverage uncertainty can sit behind a reassuring attention headline

**Severity:** Medium. **Review aliases:** PM-02.

**Abstraction level**

A trust model; F hierarchy; H completeness

**Affected users and journeys**

Founder deciding whether anything still needs them when personal Goal assessment coverage is partial.

**Location**

web/src/app/homeAttention.ts:99; PersonalGoalHome.tsx:454,489,519,569.

**Expected behavior**

“No established requests” and “the system cannot establish complete attention coverage” should be distinguishable at the point of leaving.

**Observed behavior**

Non-current/mismatched/missing assessments are excluded from personal Goal action selection. The no-request headline can precede missing-assessment counts inside About this view/coverage disclosure. Separately, the injected completely unavailable personal read shows a clear “priorities unavailable” fallback in S27; that is positive counterevidence.

**Root cause / best-supported hypothesis**

Conservative action filtering is sound, but uncertainty presentation is weaker than the request-count claim in partially covered states.

**User impact**

The founder may need to audit the attention system’s coverage to judge whether a quiet view is meaningful. This is a visibility concern; no stale request should be revived.

**Reproduction steps**

1. Inspect the current selector and empty-state/coverage branches.
2. Use a partially assessed linked-Goal fixture with no current actions.
3. Compare headline prominence with missing-coverage explanation.
4. Contrast the already tested full-unavailable fallback S27 and recovery S29.

**Evidence**

- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)
- [evidence/S27-home-incomplete-settled.dom.txt](evidence/S27-home-incomplete-settled.dom.txt)
- [evidence/S29-home-read-recovered.dom.txt](evidence/S29-home-read-recovered.dom.txt)

**Recommended remediation**

Represent incomplete attention coverage alongside the count where the user decides whether to leave, with a useful saved-context path.

**Tradeoffs and dependencies**

Do not change freshness/authority filtering, launch assessments or imply missing data equals assigned work. S13 proves independent Atlas staffing survives Decision recording.

**Confidence**

Strongly inferred: current source-confirmed disclosure pattern; exact partial-coverage reading task not executed.

**Verification strategy**

Current→partially uncertain→permitted recovery communicates coverage without false all-clear or fabricated obligations; preserve independent current requests and full-unavailable honest fallback.

<a id="ux-15"></a>

## UX-15 — Founder-facing prerequisite messages lack an actionable operator handoff

**Severity:** Medium. **Review aliases:** PM-04.

**Abstraction level**

B cross-role architecture; C blocked entry; D recovery

**Affected users and journeys**

Founder encountering an empty capability catalog or an unavailable assessment-update operation.

**Location**

web/src/app/CapabilityRequests.tsx:1293; GoalBrief.tsx:1400; state/ui.ts:51; docs/runbooks/alpen-hosted-pilot-20261102.md:55,119.

**Expected behavior**

A blocked operation should identify a supported next human step or useful alternative without requiring operator vocabulary.

**Observed behavior**

Messages ask the user to ingest company records/run native Learning or contact an administrator for assessment updates. The founder shell has no ingestion/Learning administration/contact route. A separate trial onboarding web interface exists; its existence does not supply an in-app handoff.

**Root cause / best-supported hypothesis**

Operational prerequisites are documented for an operator but not translated into a reachable founder recovery contract.

**User impact**

The overloaded founder must discover who can help, what to request and when to return. An external pilot handoff may exist; it was not verified.

**Reproduction steps**

1. Inspect empty catalog and disabled assessment-update branches.
2. Cross-check all current section/utility destinations for a supported handoff.
3. Review separate operator onboarding/runbooks; do not infer self-service authority.

**Evidence**

- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)
- [01-product-experience-model.md](01-product-experience-model.md)
- [02-surface-interaction-inventory.md](02-surface-interaction-inventory.md)

**Recommended remediation**

Name the supported person/process, current limitation and safe alternative at each blocked entry.

**Tradeoffs and dependencies**

This does not authorize an admin product, self-service grants, source activation or models. E10 has one available fictional method and is explicitly not runtime proof of an empty catalog.

**Confidence**

Strongly inferred: confirmed source-level missing shell handoff; actual launch wrapper and external support process unverified.

**Verification strategy**

Blocked founder can identify the next permitted step and return after an operator resolves it; no grant escalation or paid call occurs merely by retrying.

<a id="ux-16"></a>

## UX-16 — Correction forms can require schema knowledge the founder was never given

**Severity:** Medium. **Review aliases:** PM-05.

**Abstraction level**

A abstraction; D correction workflow; F form meaning

**Affected users and journeys**

Method users correcting reference lists, typed values or examples after ordinary-language initiation.

**Location**

web/src/app/PreparationFields.tsx:3,63,112; src/fyralis/execution/preparation_contracts.py:155; PreparationFields.test.tsx:5.

**Expected behavior**

The correction boundary supplies the business meaning, authorized choices and valid format needed to complete the actual task.

**Observed behavior**

Labels are derived from schema keys, reference lists become one-value-per-line textareas, alternatives are comma-joined text, and frontend fields lack some backend reference-kind/bounds semantics. Existing tests prove serialization, not discoverability of a valid company reference.

**Root cause / best-supported hypothesis**

The native schema is treated as a sufficient user input model without a complete human-facing meaning/selection contract.

**User impact**

After asking naturally, a founder may need to translate business intent into internal identifiers and formats, then iterate on rejection. No live-model binding failure is alleged.

**Reproduction steps**

1. Inspect PreparationFields for an admitted company-reference list and bounded numeric slot.
2. Compare exposed labels/hints with native contract metadata.
3. Follow the typed correction path in existing focused tests; note missing comprehension/native-success proof.

**Evidence**

- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)
- [evidence/reused-adversarial-vitest.log](evidence/reused-adversarial-vitest.log)

**Recommended remediation**

Supply business labels, constraints and authorized reference context through the existing correction model; use typed controls where evidenced.

**Tradeoffs and dependencies**

Preserve native validation and locked values. Search/discovery may require a resolver contract; do not invent a second editor or unrestricted identifier picker.

**Confidence**

Strongly inferred: source-confirmed model limitation; unfamiliar-founder completion and native corrected success untested.

**Verification strategy**

Given only on-screen context, founder corrects actual required reference/bounded values and completes permitted native preparation; wrong/stale references remain actionable and safely rejected.

<a id="ux-17"></a>

## UX-17 — An unassigned factual inquiry can read like another obligation

**Severity:** Medium. **Review aliases:** PM-07.

**Abstraction level**

A responsibility model; F semantic hierarchy

**Affected users and journeys**

Goal readers who see “No request for you” and later encounter a general supporting question.

**Location**

web/src/app/GoalBrief.tsx:220; GoalFeedback.tsx:65,202,283; App.tsx:2652.

**Expected behavior**

Optional contribution to an open factual inquiry should be distinguishable from a source-backed request routed to this person.

**Observed behavior**

The native docs Goal says no personal request is recorded, then a lower supporting inquiry provides “Your answer”/“Save answer”; saved copy calls it “this request.” The inquiry is semantically distinct and not an attributed personal assignment.

**Root cause / best-supported hypothesis**

Shared request vocabulary and input framing blur a valid domain distinction.

**User impact**

The founder must decide whether this is a blocker they own or optional useful knowledge. Confusion is inferred; fabricated assignment or incorrect native authority is not established.

**Reproduction steps**

1. Open native docs Goal and read its personal-request summary.
2. Expand assessment/supporting context and find the general factual inquiry and answer form.
3. Compare its contribution framing with the explicitly optional check follow-up.

**Evidence**

- [evidence/N09-assessment.dom.txt](evidence/N09-assessment.dom.txt)
- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)

**Recommended remediation**

Label it as an open factual question with optional contribution; preserve exact inquiry, evidence and answer/reassessment semantics.

**Tradeoffs and dependencies**

Do not hide useful inquiry or promote it to personal obligation. Retain drafts and distinguish recording an answer from verified Goal progress.

**Confidence**

Strongly inferred comprehension issue; exact native co-presence confirmed, no user study.

**Verification strategy**

Unassigned inquiry, assigned intervention and Decision variants are recognizable; optional answer→saved receipt→still-unverified state remains truthful, drafts/return preserved.

<a id="ux-18"></a>

## UX-18 — A simple Work question is preceded by an unnecessary file task

**Severity:** Medium. **Review aliases:** PM-08.

**Abstraction level**

D action sequence; F hierarchy/copy

**Affected users and journeys**

Founder replying to a person-only Work question.

**Location**

web/src/app/WorkHub.tsx:588,623,766; WorkReceipt.tsx:133,203.

**Expected behavior**

Answering the actual question is primary; attachments are optional unless the current question requires a file.

**Observed behavior**

“Who should review packet A?” is preceded by Files for your reply, Upload original file and “Save the requested file here, then answer the question below.” A text-only authored response succeeds without upload.

**Root cause / best-supported hypothesis**

Generic upload support is mounted for every human-decision wait and framed as a requested prerequisite.

**User impact**

The user has to decide whether a hidden file requirement exists before giving a simple name. No real file or company Work was submitted.

**Reproduction steps**

1. Select fictional packet A waiting for the reviewer name.
2. Read the file panel before Your reply.
3. Navigate away/back with a draft, then submit the authored text-only reply.

**Evidence**

- [evidence/E03-waiting-work-detail.jpg](evidence/E03-waiting-work-detail.jpg)
- [evidence/E05-work-reply-resume.dom.txt](evidence/E05-work-reply-resume.dom.txt)
- [evidence/E06-work-reply-sent.dom.txt](evidence/E06-work-reply-sent.dom.txt)
- [reviews/product-critique-draft.md](reviews/product-critique-draft.md)

**Recommended remediation**

Make the human answer primary and attachments clearly optional except when the current question genuinely requests one.

**Tradeoffs and dependencies**

Preserve original-file upload, exact retry and upload-does-not-continue semantics. Do not infer actual native work completion from the authored fixture receipt.

**Confidence**

Confirmed: current browser wording and text-only fictional completion, source explains generic placement.

**Verification strategy**

Text-only and genuine-file questions both have obvious next action; authorized upload alone does not continue Work; explicit correct reply produces the exact same-case receipt.

<a id="ux-19"></a>

## UX-19 — Saving a personal reply can move the reader to an unrelated completed check

**Severity:** Medium. **Review aliases:** AQ-F04, AQ-13.

**Abstraction level**

C action→return; E implicit selection; G feedback

**Affected users and journeys**

Founder answering the automatically selected personal confirmation and checking what changed afterward.

**Location**

web/src/app/GoalBrief.tsx:199–216,318–324,529–531; goalStructure.ts:117–140.

**Expected behavior**

A freshness change may invalidate submission authority, but reading should stay on the same existing check after its reply is recorded.

**Observed behavior**

Birch time to first value is auto-selected. The answer save fails once with draft retained, explicit retry succeeds with Still unverified feedback, then the settled stale assessment closes the modal and selects satisfied Checklist adopted instead. Independent tests isolate only current→stale on the same goal/version/assessment/conditions; explicitly selecting Birch beforehand preserves it.

**Root cause / best-supported hypothesis**

Opening the check-specific flow does not pin the implicit selectedCheckId. When current personal interventions disappear on stale data, selection recomputes to the first condition.

**User impact**

The founder loses the question they just answered and must rediscover it. The jump can obscure the difference between recorded input and verified progress; no check was shown falsely completed.

**Reproduction steps**

1. Open the current synthetic onboarding Goal with auto-selected Birch.
2. Open Review confirmation and type an answer.
3. Fail first report, retry explicitly and observe Reply saved/Still unverified.
4. After freshness settlement inspect the selected Checklist; compare explicit Birch-selection control.

**Evidence**

- [evidence/S30-onboarding-goal.dom.txt](evidence/S30-onboarding-goal.dom.txt)
- [evidence/S32-confirmation-save-error.dom.txt](evidence/S32-confirmation-save-error.dom.txt)
- [evidence/S33-confirmation-save-recovered.dom.txt](evidence/S33-confirmation-save-recovered.dom.txt)
- [evidence/S34-settled-reply-context.jpg](evidence/S34-settled-reply-context.jpg)
- [evidence/goal-check-context-vitest.log](evidence/goal-check-context-vitest.log)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Establish reading selection when opening a check-specific flow and retain its identity through freshness-only changes while it exists.

**Tradeoffs and dependencies**

Do not retain obsolete submission authority or reopen historical confirmation. Removed check, changed assessment and Goal version need deliberate separate fallbacks.

**Confidence**

Confirmed: actual synthetic save/retry/settlement and independent controlled transition variants. Native company report not mutated.

**Verification strategy**

Auto-selected check→open→failure/correction→save→stale read retains that check and truthful recorded status; explicit-selection control, removed-condition fallback and historical guards remain valid.

<a id="ux-20"></a>

## UX-20 — Optional operator setup returns to an unchecked form after a successful save

**Severity:** Low. **Review aliases:** ONB-01.

**Abstraction level**

C completion; E readback; G feedback

**Affected users and journeys**

Consenting trial operator saving selected Slack/Notion disabled configurations once.

**Location**

src/fyralis/app/trial_onboarding_http.py:114–135,171–205; trial_onboarding.py:131–180; source_onboarding.py:129–171.

**Expected behavior**

A one-time save should visibly acknowledge exact selected scope, disabled state and next review/stop step.

**Observed behavior**

Real handler/service/builders with typed fictional discovery and a memory-only writer accept valid selection303 and produce exact enabled:false payloads. Redirected/revisited GET returns byte-identical pre-save HTML, all checkboxes unchecked, no completion cue. Empty resubmit400 leaves captured payloads intact; explicit original subset resubmit succeeds303.

**Root cause / best-supported hypothesis**

The handler discards save result and snapshot exposes discovery only. The native filesystem writer is intentionally write-once/idempotent, not an editable settings store.

**User impact**

Successful setup looks unsaved and can prompt confusing resubmission. This is not lost configuration, source activation or a requirement for mutable settings.

**Reproduction steps**

1. Run probe-onboarding-selection.py.
2. Inspect valid save303 and captured exact disabled payloads.
3. Compare before/after redirect HTML and checkbox states.
4. Observe empty rejection and explicit original-subset successful correction.

**Evidence**

- [evidence/onboarding-selection-probe.json](evidence/onboarding-selection-probe.json)
- [evidence/onboarding-selection-before.native.html](evidence/onboarding-selection-before.native.html)
- [evidence/onboarding-selection-after.native.html](evidence/onboarding-selection-after.native.html)
- [reviews/onboarding-findings.md](reviews/onboarding-findings.md)

**Recommended remediation**

Show a one-time completion receipt with selected resource summary, output filenames, disabled status and next review/stop action.

**Tradeoffs and dependencies**

Preserve discovered-resource allowlists, private references and different-bytes write rejection. Actual private filesystem persistence and OAuth are separate unexecuted gates.

**Confidence**

Confirmed native handler/service behavior with a replaced memory-only storage writer; browser native POST and real config files untested.

**Verification strategy**

Provider-free handler/service/store save→exact disabled receipt→revisit; invalid→actionable correction→success; identical idempotent retry and different-byte conflict preserving prior file.

<a id="ux-21"></a>

## UX-21 — The separate operator page omits language and a main landmark

**Severity:** Medium. **Review aliases:** A11Y-S05.

**Abstraction level**

F document semantics; H accessibility

**Affected users and journeys**

Trial operators using speech output or landmark navigation during resource selection; not the React founder Home.

**Location**

src/fyralis/app/trial_onboarding_http.py:171–205.

**Expected behavior**

The English setup document declares its language and identifies primary content semantically.

**Observed behavior**

Native formatter emits bare html and body headings/form without lang or main. The isolated native-format copy’s O03 scan reports html-has-lang serious1 node, landmark-one-main moderate1, region moderate10. It also lacks viewport metadata; physical phone failure is not established.

**Root cause / best-supported hypothesis**

The standalone minimal document shell omits these semantics independently of the React shell. The audit wrapper did not remove them.

**User impact**

Assistive speech lacks a declared default language and landmark navigation lacks a primary destination. Headings and labeled native checkboxes remain useful. Ten region nodes are not ten separate defects.

**Reproduction steps**

1. Render the native formatter with fictional resources.
2. Inspect original and wrapped HTML for root language and primary landmark.
3. Inspect O03 DOM/axe and native source.

**Evidence**

- [evidence/O03-onboarding-accessibility.json](evidence/O03-onboarding-accessibility.json)
- [evidence/O03-onboarding-accessibility.dom.txt](evidence/O03-onboarding-accessibility.dom.txt)
- [evidence/onboarding-preview.html](evidence/onboarding-preview.html)
- [reviews/accessibility-findings.md](reviews/accessibility-findings.md)

**Recommended remediation**

Declare actual document language and one primary main region; qualify narrow-screen behavior with standard viewport metadata if supported.

**Tradeoffs and dependencies**

Keep this optional operator flow distinct from founder signup/activation. Standard: https://www.w3.org/WAI/WCAG22/Understanding/language-of-page.html. No real OAuth or assistive device used.

**Confidence**

Confirmed source omissions and isolated static-copy scan; actual speech/landmark task behavior unverified.

**Verification strategy**

Native formatter emits valid language and one main, isolated scan no longer flags the omissions, then supported assistive navigation/pronunciation manual task check.

<a id="ux-22"></a>

## UX-22 — Return to answer can leave the answer hidden behind Company updates

**Severity:** Medium. **Review aliases:** NAV-01, AQ-14.

**Abstraction level**

B cross-feature navigation; C return; E independent view state

**Affected users and journeys**

Founder following a saved-answer detour through Home and Company updates before returning.

**Location**

web/src/app/App.tsx:2111–2121 (return handler),2876 (answer hiding),3522 onward (Updates utility).

**Expected behavior**

Return to answer should reveal the existing answer immediately and preserve its conversation, without requiring another navigation decision.

**Observed behavior**

After answer→Home→Company updates, clicking Return to answer removes the banner but leaves Company updates visible and panel=updates in the URL. Closing notifications then reveals the same answer. Direct fresh-answer→Updates has no Return banner; that simpler path is not the reproduction.

**Root cause / best-supported hypothesis**

The return handler clears exploringAnswer but leaves the independent notifications utility active, which still hides the answer surface.

**User impact**

The promised return produces no visible answer, requiring the founder to infer that another view must be closed. The answer itself is retained.

**Reproduction steps**

1. Produce an authored fixture answer and visit Home to establish exploration/saved-answer state.
2. Open Company updates.
3. Click Return to answer.
4. Observe missing banner and unchanged Updates; close notifications to reveal the existing answer.

**Evidence**

- [evidence/S43-ask-return.jpg](evidence/S43-ask-return.jpg)
- [evidence/S43-ask-return.dom.txt](evidence/S43-ask-return.dom.txt)
- [evidence/S44-answer-behind-updates.dom.txt](evidence/S44-answer-behind-updates.dom.txt)
- [evidence/updates-answer-return-vitest.log](evidence/updates-answer-return-vitest.log)
- [reviews/adversarial-findings.md](reviews/adversarial-findings.md)

**Recommended remediation**

Have the explicit return transition resolve conflicting utility state as well as exploration state, then focus the existing visible answer.

**Tradeoffs and dependencies**

Preserve source links, drafts, exact conversation and prior utility return path. Do not resubmit Ask or discard the answer as a navigation repair.

**Confidence**

Confirmed: actual CUA sequence plus independent current App component test; response is authored fixture text, not live model.

**Verification strategy**

Answer→Home→Updates→Return reveals/focuses same answer with no new POST; direct fresh-answer→Updates control, source detours and typed follow-up remain intact.

## Adjudication and exclusions

- A11Y-S01 withdrawn: existing higher-specificity CSS fixes the alleged label contrast.
- PM-06 full reload writing loss is an intentional disclosed limitation; no durable browser-storage requirement invented.
- ST-03 workflow epoch draft-key direct-resume mismatch remains unexecuted hypothesis.
- E10 includes one available method, not empty catalog.
- S14/S15 dismissal was intercepted by audit controls; S16 proves dismissal works.
- Native contract validity/deadlines are not inferred from minimal fixture records.
- Ask dock and prototype brand raw label/name flags need manual adjudication.
- No general Decision-erases-other-work allegation: S13 preserves independent Atlas staffing.

These are findings and repair acceptance proposals, not implemented changes. The decoder rejection test does not prove corrected native success; fictional completion does not prove external delivery; cached denial presentation does not prove backend bypass; fast local scenes do not establish production performance. The [independent challenge](reviews/findings-challenge.md) and [coverage report](08-coverage-confidence-report.md) retain the distinctions.
