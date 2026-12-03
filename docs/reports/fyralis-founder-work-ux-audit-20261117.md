# Fyralis founder journey and Work UX audit

November 17, 2026 · Local product walkthrough

**The biggest problem is that too much of the coordination still belongs to the founder.** I can give Fyralis an assignment, steer it, approve an exact change, and reopen a verified result. At the points where I most need to trust that flow, I still have to infer what Fyralis agreed to deliver, what decision will unblock it, and what the output means for the company. The current-step layout makes the machinery easier to see. It rarely answers whether I can safely give my attention to something else.

**Audit coverage is incomplete.** The product findings below come from actual interactions with the real-data PR #19 pilot, a scripted native execution with fresh test data, and the authored Rook founder preview. The report distinguishes observations, design proposals, and coverage gaps. The [original PR #19 Work link](http://127.0.0.1:8792/?ask=product-ask%3Ad1185c22-dd6f-42ef-afda-39264ba47342&view=work&work=goal-pursuit%3A66e58593e390485de0a1f21494afa93191b3b70d4e01314d9a5e377732f99456) refers to the local pilot.

## The job the founder is hiring Fyralis to do

A founder enters with competing demands and incomplete information. A customer escalated, two people are waiting on a decision, and an engineering risk may or may not need founder attention. They may open the product between meetings, read one screen, and return hours later. What they want to get off their mind is the obligation to carry the context, remember who is waiting, and check whether progress happened. They still own judgments that affect their company.

This is a founder-context hypothesis drawn from the product brief and interrupted walkthroughs. Its emotional claims need validation with founders using their own work. The product brief already commits Fyralis to reducing cognitive load, preserving unfinished work, and showing the next useful action. [Product brief](../../web/PRODUCT.md#fyralis)

| Moment | What I’m thinking | What Fyralis must let me feel and do |
| --- | --- | --- |
| Arrive | “Something might need me, and I don’t know what changed.” | Understood. See the changes that matter and why they matter to my company. See the coverage of that assessment. |
| Investigate | “Where did this come from, and is it still true?” | Oriented. Understand the claim and its age, inspect the original, and get back to the same place. |
| Delegate | “Can I stop carrying this in my head?” | Relieved. Say it in my own words, see what Fyralis took on, and know the next point at which my input could matter. |
| Leave and return | “Did it move while I was gone? Does it still need me?” | In control. One stable link opens what changed and who has the next move, even if the original run was interrupted. |
| Steer or pause | “I’ve changed my mind. What can I still affect?” | Heard. See what was saved, what has taken effect, and what is already underway or committed. |
| Decide | “What am I authorizing? Can I review it quickly and safely?” | Respected. See the actual consequence and evidence, with access to the precise effect, destination, and version. |
| Finish | “What do I know or have now? Is anything still my problem?” | Productive. Get the answer, result, and remaining obligation in view. Inspect exactly what was verified if I need to. |

At the product level, **Home should tell me where my judgment matters. Ask should help me understand and hand things over. The expanded Goal should tell me whether a company outcome is moving and why. Work should answer who owns the next move on an assignment and what outcome has been delivered.** Company Goals remains the place to browse and investigate. Each surface should show the same facts and link to the same assignment, with a different emphasis suited to why I arrived there.

## The five highest-impact findings

### 1. Delegation needs a moment when the founder can let go · P1

**Reproduce.** On the PR #19 workspace, open Work → **Start an assignment**. It opens the generic Ask composer, “Asking about your company,” and “Send to Fyralis.” I could type, leave, and recover the same unsent text. In the native test, I separately submitted “Complete this goal” from a Goal, followed **View work**, and saw “Assessing the goal” and “The plan will appear when it’s saved.” The product had admitted the assignment and given it a durable link. The first screen gave little help deciding whether I could walk away or what I would get back. [Start action](../../web/src/app/WorkHub.tsx#L941) · [Early Work state](../../web/src/app/WorkAssignment.tsx#L396)

**Design.** On admission, reflect the requested outcome in company language, state the scope Fyralis can act within, and explain the next checkpoint. Use one Ask input and ask a clarifying question only when the missing answer changes the result or permission. When investigation is necessary first, give the investigation an observable purpose. Example: “I’ll check the current PR and its required checks before preparing the brief. I’ll bring the exact brief back for approval before publishing it.” Acknowledge a request still awaiting admission as pending. Offer a durable link as soon as there is an assignment to reopen. Promise an alert only where delivery is supported.

**Gate.** Leave immediately after submitting, then return from Ask, Work, and the Goal. Each entry opens the same assignment and correctly explains whether it was accepted, what it owes, who moves next, and whether a plan is still being formed. Exercise ambiguous intent, missing authority, interrupted submission, and one repeat submission with the same command identity.

### 2. Exact approvals still make the founder translate the action · P1

**Reproduce.** In the isolated native Work awaiting approval, the current card said “Read policy or apply the admitted configuration.” The decision showed the configuration operation, field names, values, a field labeled instruction token, an identifier, and numbered sources. The UI had the exact proposed change. The founder still had to work out its practical effect. Cancel did return keyboard focus to “Approve change,” and confirmation committed once. In Rook, a changed decision blocked the old choice, offered **Refresh decision**, and let me review and save the new choice. [Exact data presentation](../../web/src/app/ExactDecisionReview.tsx#L128) · [Confirmation copy](../../web/src/app/App.tsx#L3670)

**Design.** The first sentence should name the decision in business language. Lead with what would change, for whom, in which system, and what happens after approval. Show prior values when witnessed, and make unknowns explicit. Give the founder the exact version and affected content in the same review, with technical fields under disclosure when they add evidentiary value. An approver should be able to return it with a reason when native transition support exists. When a decision has changed, show what changed, retain the approver’s context, and require an affirmative choice on the new version.

**Gate.** From Home, Work, or the Goal, the authorized reviewer can paraphrase the effect and scope before opening detailed evidence. A viewer can see who needs to act and cannot approve. Cancel restores focus, stale approval dispatches zero actions, refresh requires a fresh choice, and the approved version matches the version later verified. Check long decision content, keyboard review, blocked submission, and an already-recorded decision opened by a second reviewer.

### 3. Work reports evidence of completion before the business result · P1

**Reproduce.** On the original PR #19 assignment, I saw “Goal achieved,” that the brief was published and read back, and a download. The brief recommends holding the merge pending evidence; understanding that required opening the file. The evidence drawer included a generic “Ticket” and “Source dates not recorded.” The Completed summary also reused imperative step phrasing. The separate pilot receipt records a matching approved, published, and downloaded digest. This establishes that the brief was published as approved. The PR’s readiness and subsequent state are separate questions. [Completion rendering](../../web/src/app/WorkAssignment.tsx#L477) · [Pilot completion receipt](/private/tmp/fyralis-pr19-work.X3stgf/pr19-completion-proof.json)

**Design.** Replace the active card with a result card. In the pilot it would read “Review brief published” followed by “The approved brief recommends holding the merge until mergeability and required checks are visible for the reviewed head.” Then show **Open brief** and **How publication was verified**. Preserve the review timestamp and source revision near the recommendation so it cannot be mistaken for a fresh GitHub read. Put completed steps in past tense. Goal closure should say which Goal was satisfied. A publication success paired with an unsatisfied Goal needs two plain statements and a clear owner for the remaining outcome.

**Gate.** A returning founder can explain what changed, why it matters, and what remains without downloading the file. The same card distinguishes drafted, approved, published, verification pending, verified effect, and verified Goal where each distinction applies. Original evidence, exact file, and earlier runs remain reachable. A failed independent check must show the observed mismatch and keep closure open.

### 4. The Queued filter included an achieved assignment · P1

**Reproduce.** On the PR #19 workspace, go Home → Work → **Status** → **queued**. After loading settled, “Publish the verified PR #19 review brief · Goal achieved” was still in the list. Work passes the selected filter to its run query while rendering assignment rows from a separate unfiltered collection. This can make a user think finished work is still in the queue or overlook where an active assignment belongs. [Filtered run query](../../web/src/app/WorkHub.tsx#L493) · [Assignment row rendering](../../web/src/app/WorkHub.tsx#L1018)

**Design.** Fix this mechanically before broad visual changes. Define filters on the unit the person sees, the assignment. Start with “Needs you,” “In progress,” and “Finished” when there is a reliable owner and corresponding state. Keep paused, blocked, and waiting states legible on each row and accessible as needed. Make counts, filtering, order, pagination, and empty states agree on the same visible collection. A run retry should update that row rather than add a second current assignment.

**Gate.** Mix queued, blocked, achieved, and recovered work across pages and roles. Verify displayed rows and counts against the selected scope. Closing the current run should update the row after refresh, and earlier runs should be available from history.

### 5. Home names the problem, then sends the founder to find the action · P2

**Reproduce.** In Rook, the attention cards explained why Acme, Atlas, and another Goal mattered. They all used **Open goal**. From the Decisions filter I opened the Atlas Goal, found the decision in that Goal, opened the review, chose a route, and confirmed. A partial-coverage message sent me to **Review company goals**, without identifying the specific assessment to refresh in the message. The Rook update feed offered a useful narrower interaction. “Acme” filtered the feed to one result, and **Mark latest read** changed the update’s read state. [Home card action](../../web/src/app/HomeGoalCard.tsx#L80) · [Coverage treatment](../../web/src/app/PersonalGoalHome.tsx#L467)

**Design.** Show the decision or next move where the founder first discovers it. “Review Atlas certification route” should open that exact review; the Goal remains a secondary route to the full outcome. Give changes that need only awareness a lower visual priority. A coverage warning should say what is missing or stale and offer the smallest meaningful remedy the system can support. During an incomplete read, keep previously known important requests visible with their freshness.

**Gate.** Return after a simulated interruption with one new decision, one item waiting on someone else, one verified result, and one stale or inaccessible assessment. The founder can identify the action that belongs to them and reach its exact review in one choice. Known items remain distinguishable from unknown coverage.

## Steering, recovery, and visual interaction findings

| ID | Observed interaction | Change and specific acceptance |
| --- | --- | --- |
| F6 · P2 | The native test accepted “Record the fixed 100-case cohort in the retest plan.” Work said “Direction saved for this step. The plan will be reviewed before continuing.” The controller then revised the plan and finished. | Keep the truthful saved acknowledgement. Make **applied** a second visible checkpoint with the scope and concrete plan change. A later return should show whether the request is saved, applied, superseded, or needs input. Cover the race with a step already executing, without resending a possibly applied instruction. [Steering receipt](../../web/src/app/WorkReceipt.tsx#L448) |
| F7 · P2 | The narrow Rook decision showed three moderate axe rule violations for duplicate or indistinguishable banner and content-information landmarks. The scan targeted `.topbar` and `.ask-dock`. Home and the Goal views scanned clean in the tested states. | Give the foreground decision a coherent heading and landmark structure, and make the background unavailable in the intended modal state. Recheck with a screen reader, Tab and Shift+Tab, Escape, zoom, and focus restoration. [Page chrome](../../web/src/app/App.tsx#L1900) · [Ask dock](../../web/src/app/App.tsx#L3389) |
| F8 · Hypothesis | The Work landing page exposes collapsed **Teach Fyralis or import a walkthrough** and **Advanced tools & comparisons**. I expanded both. Their presence is observable; a task-completion cost is unmeasured. | Test placing infrequent teaching and diagnostic functions in a separate entry point, then see whether users still find them when they need them. [Work disclosures](../../web/src/app/WorkHub.tsx#L1292) |

**Preserve the good behavior.** The real pilot Work→Goal→Work route returned to the same assignment. The native test did that before completion as well. A Rook source opened over a Goal blocker and keyboard dismissal restored focus to the exact source control. The Goal search retained “Acme” on return. A private follow-up draft survived dismissal and same-tab reload, even though the visible copy advised copying it before refreshing or signing out. This supports a narrower promise about tested draft persistence. Durable behavior across accounts, devices, and lost access still needs separate proof.

**Design the information order before styling it.** At desktop width leave the assignment’s current card clearly dominant. Put the plain-language headline, next actor, reason, and one primary action in a block that can be read in one pass. Use Completed and Remaining as concise, expandable rows so someone can understand the full plan without reading every intermediate event. Use stable list and heading positions during loading. Give an approval or outcome a readable single column, with revision and exact payload accessible from that column. Keep small metadata out of the reading path. At narrow widths preserve the same priority, keep dismiss and submit easy to locate, and verify that an on-screen keyboard or Ask composer does not cover the action. Text and semantic states should carry the meaning even when color or fine visual detail is unavailable.

## Proposed interaction model

The useful unit for the UI is one durable assignment with an accountable next actor. Present it through three lenses. The active moment shows **who moves next and what they need**. The plan shows **completed work and the remaining route to the outcome**. History shows **prior decisions, revisions, attempts, and evidence**. Let the founder move among the three without leaving the assignment or losing a draft or scroll position. An automatic recovery advances the active view at the original URL, while an unresolved earlier effect or usage hold stays visible wherever it constrains action.

| Work condition | Highest-weight message and action | Supporting detail when expanded |
| --- | --- | --- |
| Request in transit or admitted | “Sending request” or “Fyralis has taken this on,” with the intended deliverable and the next meaningful checkpoint. Recover the submission if the outcome is uncertain. | Request text, scope, sources, and confirmation policy. |
| Investigating or acting | “Fyralis is checking mergeability and checks for this head.” Show the purpose and next checkpoint, plus allowed steer or pause. | Completed facts, planned steps, and open questions. |
| Needs requester input | “Which PR head should the brief cover?” Show the question directly, explain why it matters, and keep the paid or external consequence visible if applicable. | Prior attempts and source context. A valid reply returns to the same assignment and shows when it takes effect. |
| Needs reviewer | “Approve publishing this brief to Company Files.” Requester sees the named approver and next step. Approver sees the exact decision. A read-only collaborator can inspect authorized context. | Content, destination, version, seen facts, and confirmation history. External effects wait on the exact valid approval. |
| Waiting on another party or missing data | Explain who or what is expected, the last confirmed event, and what would allow progress. Offer only available, scoped actions. | Dependencies, coverage, deadlines and their provenance. An unknown ETA can remain unknown. |
| Steering or pause requested | Show which request was saved and whether execution has stopped or plan revision has taken effect. List any allowed work still settling. | Earlier plan, new plan, in-flight boundaries, and safe resume with fresh permission. |
| Result may have been applied | “The publish request was submitted. Fyralis is checking whether it landed.” Surface the appropriate readback path and hold duplicate writes. | Last durable step, current verification evidence, limits on recovery. |
| Verified result or couldn’t finish | Show the deliverable and consequence, or the best partial result, exact block, and next owner. | The independent check, Goal completion criteria, limitations, and prior attempts. |
| Empty, expired, or inaccessible link | Say which situation applies and what the viewer can do while preserving authorized context. | Previous material only when current access allows it. Scope and freshness stay legible. |

### The PR #19 screen sequence I would design

1. **Ask.** “Prepare an internal review brief for PR #19.” On admission, show what will be checked, where the brief can go, and that publishing needs the approver’s exact decision. The user can close Ask and reopen the assignment from Work or the Goal.
2. **Work in progress.** A compact line says “Checked the current PR head.” The dominant card says “Checking mergeability and required checks for this revision.” Remaining opens to “Draft brief → Get publishing approval → Publish and read back.” Steering stays available at the applicable step and returns a visible plan change once applied.
3. **Review.** “Approve publishing this PR #19 review brief to Company Files.” Beneath it show the recommendation, the body and reviewed head, and both the consequence and limit of approval. The approver can approve publication of the exact version. The founder can tell that the merge decision is still ahead.
4. **Return to the same link.** “Review brief published.” Show the hold-merge recommendation as of that revision, the verified readback, and **Open brief**. The Goal links to the same result. The header can say “Plan complete” for this assignment because publication and verification were the requested outcome. The release decision stays with its appropriate owner.

## Coverage and evidence

| Journey | Executed evidence | Still to prove |
| --- | --- | --- |
| Access and orient | Real pilot Home, Work and Goal navigation; Rook personal briefing, Decisions filter, company search, expanded Goal, and company updates search/read. | Fresh sign-in and first use, inviting an approver from another account, rescoped ownership, expired access, zero goals, and large or incomplete company coverage. The fixture “Fail personal read” control was exercised without establishing a visible failure-to-retry path. |
| Understand and delegate | Rook Ask question and authored response, source open and keyboard return, unsent draft reopen, native goal-scoped Ask → admitted Work. | Free-form delegate/answer ambiguity with the live model, unsupported scope, paused/offline submit, and retry across interrupted sessions. |
| Monitor and steer | Real Queued filter defect and saved-result link; native stable Work/list/Goal routing, active plan, accepted steer, revised plan; teaching disclosures inspected. | Better queue correctness at scale, new activity across actors, explicit pause/resume/cancel, simultaneous steers, and eventual application after network loss. |
| Decide and finish | Rook stale exact choice refreshed and committed; native exact approval with cancel/focus return, independent retest of 100 cases from 18 failures to zero, achieved Goal, persisted cold read. Real pilot previously used the actual approver and separately read back approved bytes; this audit reopened the completed assignment and Goal. | Real-model or production qualification, negative native role matrix in-browser, changed receipt after approval, uncertain real external effects, file access loss, and repeated recovery under constrained usage. |
| Keyboard, layout, diagnostics | Desktop interaction at 1280 CSS px. Actual 390 px Home, Company Goals, expanded Atlas Goal and decision in Rook diagnostics. Home/Goal/decision had no page-wide horizontal overflow in the checks. Zero returned warning/error console entries across four tabs. Axe 4.14.0 on the sampled Rook states; decision violations above. One local trace measured LCP 680 ms, accumulated layout-shift value 0.078 and nine interaction timing samples with a maximum of 48 ms. | Full layout and pane combinations, narrow Work and requester/approver UI, full keyboard and assistive technology pass, browser network trace, field INP or production performance. The local numbers are observations from an instrumented preview. |

### Interaction replay index

Times are Pacific on November 17. Browser snapshots and screenshots were observed during the walkthrough. The saved receipts are linked where available.

| Time | Route and action | Salient evidence |
| --- | --- | --- |
| 16:00–16:01 | PR #19 Home → Work → Status queued; Start an assignment; type, dismiss, reopen; select finished assignment. | Achieved item stayed in queued view after settlement; generic composer; unsent text returned. |
| 16:01–16:04 | Rook Company Goals → search Acme → blocker → source → Escape; follow-up draft → dismiss → reopen → reload. | Original opened; exact focus and query returned; sample draft text persisted in the tested session. |
| 16:02–16:05 | Native Goal → Ask → View work → Work list and Goal → same assignment → steer → exact approval → Cancel → approve. | Admitted assignment loaded early, steering was acknowledged, cancel returned focus, and approval proceeded on explicit confirmation. [Native progress](/private/tmp/fyralis-founder-ux-native.LyUJdg/native/progress.json) |
| 16:03–16:04 | PR #19 completed Work → Goal → Work. | Same assignment, verified publication result, evidence and history available. |
| 16:04–16:07 | Rook Decisions → Atlas → review; change version; submit old choice → Refresh decision → review and confirm. | Stale choice blocked; refreshed decision recorded one choice. The receipt said no message was sent. |
| 16:07–16:08 | Native original Work link; Rook Ask “What needs my attention?” | Verified result on original Work link and achieved Goal; Rook returned a scoped, authored attention answer. [Cold-read check](/private/tmp/fyralis-founder-ux-native.LyUJdg/native/cold-read.json) |
| Subsequent diagnostic pass | Rook Company Updates → search Acme → Mark latest read; narrow Home → Company Goals → Atlas → exact review; real Work disclosures. | Read state updated; duplicate landmark findings isolated to sampled decision state; advanced sections accessible. |

The test runner used a fresh empty-seeded native database, separate from the saved pilot. The owned database was retired after its achieved state and cold-read receipt were preserved. The local real-company pilot was read only during the audit. [Retirement receipt](/private/tmp/fyralis-founder-ux-native.LyUJdg/native/retired.json)

## Redesign sequence and acceptance

1. **Restore trust in the queue.** Reproduce and fix the assignment-level filter with mixed states and pagination. Keep stable links and role-scoped results. This is a bounded fix with a concrete failure.
2. **Design one assignment across the full journey.** Use PR #19 as the artifact-publication case and the native configuration change as a different kind of approval. Implement one readable handoff, high-priority current action, applied steering checkpoint, exact decision, and result. Reuse the same identity and authorized data across Ask, Work, expanded Goal, and Home. Native approval, effect verification, and Goal closure stay authoritative.
3. **Make Home and interruptions coherent.** Make the exact needed action reachable from the first alert. Exercise a conference-call-length interruption, a new version while reviewing, an unavailable source, and a recoverable worker stop. Include a skeptical first-time founder and a separate approver. Collect comprehension and time-to-action evidence before increasing the number of status cards or controls.

For the first usable pass, give people a real assignment from their own company and interrupt them once at each critical handoff. Before prompting, ask them to explain what Fyralis owes, whose turn it is, what the decision affects, and what was independently checked. Use a five-second glance as a design target for locating the next actor and action, and measure it. Ask what they believe will happen after they close the tab, and check the belief against what the system actually does. Measure how much context they had to recover, how often they needed help, and whether any important decision was taken from a stale or incomplete view. Those observations can establish whether the experience feels understood, respectful, and productive under real conditions.

I should be able to spend two minutes with Fyralis before my next meeting, know which company decision deserves my attention, and hand over a defined assignment with confidence. When I get back, I should recognize it immediately, see what changed and who moves next, and open exactly the evidence I need. When it finishes, I should be able to use the result and get on with the rest of my day.
