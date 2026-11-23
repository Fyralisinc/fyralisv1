# Fyralis: 50 founder journeys

Audit started November 10 and concluded November 11, 2026, America/Los_Angeles.

**50 distinct journeys completed. 14 retained findings: 3 High, 10 Medium, 1 Low. No product changes made.**

**Formal UX Audit verdict: Incomplete.** The requested founder walkthrough is complete, but this is not an exhaustive technical certification. Native Web Vitals, native automated accessibility, assistive technology, physical phone keyboards, full second-user/lifecycle testing and production operation remain unqualified. The three High findings also prevent a clean release recommendation. No Critical product defect was established in the observed paths. Controlled fault injection is reported separately from native failures.

Persona: overloaded Founder/CEO, comfortable with business software, interrupted frequently, with no assumed knowledge of Fyralis internals. The job is to understand the company, identify bottlenecks and move work forward without rebuilding a mental map from Slack, email, Jira and documents. The founder initiates consequential work; Fyralis explains and recommends. The moods exercised include rushed, anxious, skeptical, frustrated, curious, tired, decisive and distracted.

Questions skipped: the founder, core job and audit scope were already explicit. Mood-based role play is an expert-review method, not evidence from a human usability study.

## What the founder experiences

Fyralis's best moments already feel useful: a relevant Home item opens the exact blocker; a Goal keeps its landscape while the selected requirement changes; Ask accepts a rough thought in place and continues in one conversation. Several interruption and retry paths preserve exact writing. The visual restraint of the expanded Goal is worth preserving.

The remaining weakness is how much responsibility the founder carries when something is unavailable, changes or fails. They must decide whether a question was saved, find a way to finish a stranded correction, interpret internal evidence terminology, or reconstruct priorities from a catalog. Those moments demand the attention the product promises to give back.

The next iteration should prioritize dependable custody and orientation before additional surfaces or decoration.

## Top five, in implementation order

1. **F01 — Tell the truth about whether Ask received or saved a question.** Contradictory assurances directly undermine trust. A local recovery identifier is not a server receipt.
2. **F02 — Keep correction recovery reachable after a Goal changes.** Retaining the words is necessary; the founder must also be able to finish the authorized update.
3. **F03 — Diagnose and remove the observed saved-reading delays.** Native company reads took 31–40 seconds during concurrent audit reads. Profile the exact work before choosing an optimization.
4. **F04 — Give Home one useful, honestly scoped fallback.** When personal priorities are unavailable, existing saved company advice should be directly reachable rather than making the founder rank catalog records.
5. **F05 — Make evidence recognizable at the claim being checked.** Keep the single disclosure and truthful limitations; remove the need to decode processing terminology and choose among ambiguous documents.

This order balances impact with a concrete next change. F03 requires a bounded diagnosis before a committable backend patch can be named. Stop in Ask (F06) is the next relatively small agency improvement. Durable non-Ask drafts (F07) need a deliberate private persistence lifecycle.

## Scope, evidence and preservation

- **Native saved Alpen:** frozen r10 at `http://127.0.0.1:5294`, database `fyralis_ask_threads_alpen_20261110`, OID `643360055`. Home, Goals, expanded Goals, saved Ask, evidence, history and return paths were read through actual interfaces. No native Send, company Save, decision, model call, Work, Learning or source sync was performed.
- **Scripted interaction workspace:** owned loopback port 5297, the same current frontend and `createPreviewApi()`, with API interception and no fallthrough to Alpen. All Send/Save/decision, offline, conflict, viewer, empty and high-volume tests used this workspace. Its successful effects are frontend mechanics, not native mutation or model-semantic proof.
- **Independent reviews:** A performed an unanchored native design walkthrough; B examined source consumers, selected native rendered scenes and focused existing tests. A fresh third reviewer pruned the draft: **16 drafted → 14 retained, 2 generic dropped, 0 duplicates**. [A](artifacts/founder-50-20261110/review-a/assessment-a.md), [B](artifacts/founder-50-20261110/review-b/assessment-b.md), [pruning](artifacts/founder-50-20261110/prune-review.md).
- **Interaction proof:** [50-entry manifest](artifacts/founder-50-20261110/interactions.json), screenshots and accessibility-tree snapshots per journey. Main walkthrough span46.5 minutes, median entry gap46.353 seconds, 107 screenshots across root/reviewer/matrix evidence. These are not 50 variants of the same prompt.
- **Preservation:** read-only final database comparison confirms exact row hashes for all 634 saved requests, 5 private threads and 5 turns, including persisted thread writing. Authorization, held requests, allowance and usage file hashes are unchanged. Existing usage remains1 user call / 76,646 input tokens, no unknown/in-flight calls; audit calls 0. Original open user writing/tab was not manipulated. [Proof](artifacts/founder-50-20261110/preservation-after.json).
- **Cleanup:** owned audit tabs closed, viewport reset, owned 5297 server stopped after exact process verification. Native 5294 host retained. No database created or retired. Existing dirty work and original checkout were not restored, committed, merged or deployed. [Receipt](artifacts/founder-50-20261110/cleanup.json).

Source pointers below refer to the audited pilot worktree. Twelve selected frontend source/style files match frozen r10 byte for byte; this is not a fresh whole-release inventory check. [Selected equality](artifacts/founder-50-20261110/review-b/source-native-match.json).

## Findings

### F01 · High · Ask makes contradictory saved-state claims

**Layer:** Feedback. **Surface/persona:** Ask conversation, desktop, offline/interrupted founder. Candidate M4. J38/J44, scripted network faults plus current source.

1. Start a new contextual question, make the scripted API unavailable and send.
2. Read the failure message and draft-save status; check for a saved reply, restore connectivity and explicitly retry.

**Observed:** one screen says “Your question is saved” and “Writing hasn’t saved.” Failed history loading can also show an empty-conversation welcome despite existing messages. A no-result saved-reply check leaves the founder without a clear outcome. Exact writing remains in memory; explicit retry succeeds after restoration. No native data loss is claimed.

**Expected:** distinguish writing held here, server acceptance, durable draft save and unknown outcome. Offer one safe explicit next action.

**Evidence:** [offline](artifacts/founder-50-20261110/44-offline.png), [state](artifacts/founder-50-20261110/44.txt), [no-result check](artifacts/founder-50-20261110/38-check-result.png). Root console samples were empty; these were intentionally injected failures.

**Suspected boundary:** `web/src/api/client.ts:641` creates a pending identifier before POST; `web/src/app/AskConversation.tsx:940` uses its presence to assert saved state.

**Smallest patch:** base saved wording on an actual admission/draft receipt, with neutral unknown-outcome copy for a local identifier. After a same-ID read finds no request, state that result and expose the permitted explicit retry. Failed history must remain a failure state rather than an empty welcome.

**Acceptance:** offline before admission; accepted-but-disconnected; same-ID authorized recovery; no-result outcome; exact-text retry; no duplicate issuance; owner/session and finite allowance boundaries. Native lifecycle proof is still required before shipping this fix.

### F02 · High · A Goal revision strands an unfinished correction

**Layer:** Interaction. **Surface/persona:** expanded Goal/update form, desktop, interrupted founder. Candidate H4. J31, scripted 409 with a newly unassessed Goal.

1. Edit a requirement update against the current Goal version.
2. Receive a version conflict whose latest Goal no longer has a current assessment.

**Observed:** the refreshed requirement and form disappear. The words survive in Unsent writing, with Copy/View current Goal/Discard, but the offered explicit correction controls are no longer reachable. Completion is blocked; text is not lost.

**Expected:** keep the unfinished task and a permitted completion route available even if its old requirement no longer exists.

**Evidence:** [stranded recovery](artifacts/founder-50-20261110/31.png), [state](artifacts/founder-50-20261110/31.txt). **Suspected boundary:** requirement mounting in `web/src/app/GoalBrief.tsx:939`; recovery controls inside `web/src/app/RequirementUpdate.tsx:249`.

**Smallest patch:** render stale-writing recovery outside the current-check dependency. Preserve original context, let the founder review the latest Goal, then explicitly submit a current-version Goal update where the native contract permits it. Never silently attach the words to a retired condition or treat the old assessment as current.

**Acceptance:** reproduce this unassessed-version transition through actual native feedback/version interfaces, then complete the allowed correction with exact text and attribution. Retain the compatible-current-check correction test, permission denial, replay and pending custody. The existing compatible-check fixture alone does not cover this producer.

### F03 · High · Company reading consumes the founder's attention window

**Layer:** Architecture/Feedback. **Surface/persona:** native Home/Goals/company updates, desktop, rushed founder. Candidate H2. J15–16 and host timing evidence.

1. Traverse native company context, catalog and updates while the independent reviewer is also reading.
2. Observe the loading state and correlate completed requests with host timing receipts.

**Observed:** `/api/company/context`31.314s, `/api/company/cards`39.569s and `/api/goals`39.416s; other cards reads8.692s/8.346s. “Reading company updates” remained until completion. These are actual local native waits **with concurrent audit reads**, not isolated cold/warm, single-user, production or Web Vitals benchmarks.

**Expected:** saved orientation should become useful within the founder's short available window without sacrificing current authorization or factual cutoffs.

**Evidence:** [exact timings](artifacts/founder-50-20261110/native-slow-reads.json), [updates](artifacts/founder-50-20261110/15.png). All 603 completed native requests in the main interval were GET 200; streaming/uncompleted requests are outside that inventory.

**Suspected investigation boundary:** `src/fyralis/product/goals.py:2527` and `:2531` dispatch company reads; cards client at `web/src/api/client.ts:456`. Endpoint duration does not identify the dominant internal operation.

**Smallest next change:** profile one affected complete operation with this saved dataset; optimize its measured dominant work. Do not introduce an unproven cache from endpoint timing alone. Compare exact fresh/reused results and current authority under isolated and matching concurrent reads.

**Acceptance:** same dataset, cutoff and principal; equivalent results; fresh permission checks; failed-transaction behavior where affected; bounded work counts; before/after complete-operation latency. No optimization or latency improvement was made in this audit.

### F04 · Medium · Home's unavailable-priorities fallback does not orient me

**Layer:** Architecture/Interaction. **Surface/persona:** native Home, desktop, depleted founder. Candidate H1. J01–03/12 and independent A.

1. Open Home where personal priorities are unavailable.
2. Expand saved company context or browse company goals; separately inspect the saved company-priorities discussion.

**Observed:** Home's fallback is a mixed catalog of engineering, documentation and funding records. Useful bounded company advice already exists in saved Ask, several interactions away. Home help also recommends pinning while pinning is disabled in this session. The absence of personal data is honestly disclosed; this is a fallback gap, not proof the personal-priority engine is broken.

**Expected:** offer one useful company-scoped starting point without inventing personal ownership or ranking catalog order.

**Evidence:** [Home](artifacts/founder-50-20261110/01.png), [saved context](artifacts/founder-50-20261110/review-a/12-home-saved-context.jpg), [saved advice](artifacts/founder-50-20261110/review-a/11-company-priority-top.jpg). **Location:** `web/src/app/PersonalGoalHome.tsx:391`, `:432`, `:440`.

**Smallest patch:** when a specific authorized saved company-priority discussion exists, offer “Read saved company priorities” with its company scope/date. Keep ordinary browsing and Ask. Make session-unavailable pin guidance accurate. Do not generate a new brief or silently rank goals.

**Acceptance:** saved-advice present/absent/inaccessible, date qualification, one-step opening, exact scope and return; no model dispatch, invented personal request or assumption that catalog order means importance.

### F05 · Medium · Checking evidence becomes another research task

**Layer:** Interaction/Feedback. **Surface/persona:** native Ask → How we know, desktop/375px, skeptical founder. Candidate M2. J19/21 and independent A.

1. Open the saved company-priorities answer and expand How we know.
2. Try to verify one recommendation among31 sources.

**Observed:** processing/watermark terminology leads the disclosure; repeated or anonymous source titles do not identify which document or priority to inspect. All sources remain reachable. This does not establish that an answer is wrong or lacks support.

**Expected:** understand a decision-relevant limitation and recognize the source for the claim being checked.

**Evidence:** [31-source list](artifacts/founder-50-20261110/review-a/10-priority-evidence-list.jpg), [technical caveat](artifacts/founder-50-20261110/19.png). **Location:** `web/src/app/CitedAnswer.tsx:249`; transcript consumer `web/src/app/AskConversation.tsx:1117`.

**Smallest patch:** lead with one plain-language limitation; retain technical diagnostics deeper in the same disclosure. Show available date, recognizable identity and reliably recorded claim association. Where association is absent, say so rather than synthesize it. Preserve every authorized source and existing full wording.

**Acceptance:** the31-source company answer and short Goal answer; unique summary/detail sources; authorization withdrawal; per-answer disclosure reset; exact original-source context and return.

### F06 · Medium · I cannot stop the current Ask response

**Layer:** Interaction. **Surface/persona:** pending Ask, desktop, founder changing direction. Candidate H3. J39, scripted slow response.

1. Send a question whose scripted response remains pending.
2. Try to stop that request without starting another task.

**Observed:** Send is disabled and there is no Stop action. The API and older surface have cancellation capability; the current conversation does not expose it. This is loss of agency, not an observed paid cancellation failure.

**Evidence:** [pending surface](artifacts/founder-50-20261110/39.png). **Location:** `web/src/app/AskConversation.tsx:1214`, `web/src/api/client.ts:708`.

**Smallest patch:** expose Stop for this conversation's own pending request, call the existing scoped native cancellation path, show its actual settled state and preserve writing/history. Leaving a page must not imply cancellation or restart.

**Acceptance:** native cancel success, permitted rejection, late completion, double activation, wrong owner/scope and reconnect. No new allowance or paused-run resumption follows from a passing test.

### F07 · Medium · Ending the session makes me export unfinished follow-ups

**Layer:** Architecture/Interaction. **Surface/persona:** Goal follow-up drafts/sign-out, desktop, exhausted founder. Candidate H5. J23/J42.

1. Edit a follow-up, visit another Goal and return.
2. Attempt sign-out; inspect unfinished-writing protection and choose Keep working.

**Observed:** navigation preserves the exact draft and sign-out is guarded. Non-Ask writing is private to the authenticated app lifetime; the founder must copy/save it before ending the session. No silent loss was observed.

**Evidence:** [navigation custody](artifacts/founder-50-20261110/23.png), [sign-out protection](artifacts/founder-50-20261110/42.png). **Location:** `web/src/app/GoalDrafts.tsx:24` explicitly avoids browser storage for company text.

**Smallest acceptable change:** extend an authorized private draft lifecycle to this specific writing type, with exact owner/context/version and acknowledgement of persistence. This is structural work, not a localStorage patch. Preserve the guard until durable recovery is proven.

**Acceptance:** save/cold reopen, conflict, failed save, session change, principal isolation, return path and exact text. Native durable non-Ask writing is not qualified here.

### F08 · Medium · A recorded decision and “No current route” need reconciliation

**Layer:** Feedback. **Surface/persona:** Goal decision → saved approach comparison, desktop, decisive founder. Candidate M1. J25/J27, scripted.

1. Record the bounded certification-route decision and read its success state.
2. Open the saved approach comparison after it has loaded.

**Observed:** a recorded route-choice decision coexists with “No current route.” The comparison does exist; decision recording and adopting an executable route have different authority. Their relationship is left to the founder to infer.

**Evidence:** [completed comparison](artifacts/founder-50-20261110/27-comparison-ready.png). **Location:** `web/src/app/App.tsx:4118` and its decision/route workspace consumers.

**Smallest patch:** explain, adjacent to adoption, that the recorded choice does not itself adopt this route, then name what adoption changes. Use actual linked records; preserve separate authority and confirmation controls.

**Acceptance:** decision recorded without route, existing route, proposed replacement and cancellation; truthful resulting state, no implied launch authorization or double effect.

### F09 · Medium · Opening a Goal source loses the claim I was checking

**Layer:** Interaction. **Surface/persona:** native Goal requirement → source, desktop, skeptical founder. Candidate M3. J07 and independent A.

1. Read the requirement about financing/mainnet and open its source.
2. Try to find the supporting statement and return.

**Observed:** the source starts at an interview greeting without “Claim being checked.” Manual Find works and return is available. Ask's source path already carries claim context; this specific Goal path does not.

**Evidence:** [reader](artifacts/founder-50-20261110/review-a/04-source-reader.jpg), [journey](artifacts/founder-50-20261110/07.txt). **Location:** `web/src/app/GoalBrief.tsx:574`, `web/src/app/SourceReading.tsx:33`, source wiring in `web/src/app/App.tsx:4400`.

**Smallest patch:** pass the selected literal claim and any recorded passage locator into the existing reader. Show that context and reveal the passage when reliable; retain the full original, manual Find and exact return.

**Acceptance:** Goal and Ask producers, absent locator, unauthorized/missing source, Escape/focus return, draft preservation; no invented quote or model summary in place of original text.

### F10 · Medium · Revisiting saved advice opens at the end, ready to write

**Layer:** Interaction. **Surface/persona:** native company history → long saved thread, desktop, returning founder. Candidate M6. Independent A.

1. Select an older company-priorities discussion from history for the first time.
2. Read its initial position without manually scrolling.

**Observed:** the original question is clipped above the view and the composer has focus. Scrolling up reveals it. This is a first-read problem; genuine prior reading-position restoration remains useful.

**Evidence:** [initial position](artifacts/founder-50-20261110/review-a/09-company-priority-transcript.jpg), [question at top](artifacts/founder-50-20261110/review-a/11-company-priority-top.jpg). **Location:** `web/src/app/AskConversation.tsx:608`, `:659`, `:681`.

**Smallest patch:** distinguish first history reading from continuation. Without an existing anchor, land on the selected exchange with a reading focus target; preserve genuine saved anchors and explicit compose shortcuts.

**Acceptance:** first opening, prior anchor, continued conversation, slow history, older-answer entry, keyboard focus and source return; no second transcript or lost writing.

### F11 · Medium · Source focus is clipped; new Ask misses its phone target styling

**Layer:** Visual/Interaction. **Surface/persona:** native Ask source return at desktop and375px, keyboard/one-handed founder. Candidate M7. J20–21 and independent B.

1. Open a source from Ask using the keyboard, then close it.
2. Inspect the focused source control and measure it at 375px.

**Observed:** focus returns correctly, but the left 2px ring / +4px offset extends beyond the transcript clipping edge. Original-source controls are 40px high. The latter misses the product's 44px phone design target;40px is not below WCAG's 24px minimum.

**Evidence:** [focus geometry](artifacts/founder-50-20261110/review-b/source-return-focus.png), [phone](artifacts/founder-50-20261110/21.png), B's paired JSON. **Location:** `web/src/design/ask-conversation.css:121`, `web/src/design/tokens.css:86`; 44px rules in `web/src/design/ask-reading.css:302` only target the older `.ask-result-content` consumer.

**Smallest patch:** give the current shared source consumer the intended phone targets and a visible safe focus inset/padding. Preserve both old and current consumers rather than fixing only one selector.

**Acceptance:** computed dimensions and full visible focus after source/Escape at desktop / 375 / 320; pointer and keyboard; no new overflow or concealed neighboring control. This finding is not an app-wide keyboard failure claim.

### F12 · Medium · Reading my update back exposes raw context metadata

**Layer:** Feedback. **Surface/persona:** saved requirement report → source reader, desktop, founder checking they were heard. Candidate M8. J30 scripted readback plus native writer inspection.

1. Save a literal requirement update in the scripted workspace.
2. Open its saved record and read the body.

**Observed:** the exact words survive, but the heading says “Source” and raw Goal/version/condition JSON appears in the body. The native writer appends the same quoted-context format; a native save/read was not performed in this audit.

**Evidence:** [readback](artifacts/founder-50-20261110/30.png). **Location:** `web/src/app/RequirementUpdate.tsx:42`, `src/fyralis/app/goal_clarifications.py:217`.

**Smallest patch:** present an attributed “Your update” with linked Goal/requirement and the literal message. Put immutable technical context in supporting detail without altering original evidence or misrepresenting it as verified company fact.

**Acceptance:** all human-report reader producers, exact original retrieval, attribution, quoted-context qualification, legacy reads, permission withdrawal and explicit pending-reassessment receipt.

### F13 · Medium · Supporting Goals require repeated opens to assemble the landscape

**Layer:** Interaction. **Surface/persona:** expanded Goal → related Goals, desktop, strategic founder. Candidate M9. J33, scripted relationship graph.

1. Trace a launch dependency into its parent revenue Goal.
2. Read the bottom supporting-goal list and return to a child.

**Observed:** named relationships and reversible navigation work, but the list omits available progress/blocker context. The founder opens each Goal to assemble the picture. This is not evidence of missing native relationships or weak company understanding.

**Evidence:** [actual supporting list](artifacts/founder-50-20261110/33-supporting-goals.png), [round trip](artifacts/founder-50-20261110/33.txt). **Location:** relationship composition in `web/src/app/App.tsx:1272`, rendering through its Goal/related-goal consumers.

**Smallest patch:** add a compact recorded situation/blocker cue beside existing supporting links where the authorized read already supplies it; qualify old/missing state. Do not introduce a second status model or infer completion from linkage.

**Acceptance:** parent/child round trip, stale/absent assessment, closed Goal, failed read and authority filtering; no fabricated relationship, blocking chain or progress.

### F14 · Low · Explain displays an internal instruction as my question

**Layer:** Delight/Feedback. **Surface/persona:** Goal Explain → Ask, desktop, curious founder. Candidate L1. J41, scripted.

1. Leave a company discussion with unfinished writing.
2. Use the Goal's Explain affordance.

**Observed:** the separate Goal conversation preserves other writing, but displays a long instruction such as “Explain this goal simply… Separate recorded facts from uncertainty” as though the founder typed it.

**Evidence:** [Explain](artifacts/founder-50-20261110/41.png). **Location:** `web/src/app/GoalBrief.tsx:1460` and the generated-question consumer.

**Smallest patch:** use a short action-derived visible label, retaining the exact generated instruction in request provenance through the existing display-text contract. Never heuristically rewrite a human's literal question.

**Acceptance:** generated explanation versus literal typed text; saved/cold reading; exact model input/provenance; Goal scope and other-thread writing preservation.

## What should remain

- **One thought stays in one conversation.** J34–40 show compose-before-Send, in-place follow-up, source context, new topic and exact multilingual writing recovery. Preserve this continuity.
- **Attention goes to a Goal's relevant work.** J22/J32 open the actual customer blocker or hiring decision. J49 removes a resolved personal request without falsely claiming the entire Goal is achieved.
- **The founder retains control.** J24 cancels a decision confirmation; J25 distinguishes recorded choice from launch authorization; J26 keeps a handoff's exact scope. No audit message was sent to another person.
- **Failure does not automatically erase thinking.** J29 retries exact writing; J43 restores Home after a failed read; J42 permits staying signed in with unfinished writing. Fix completion paths while retaining these controls.
- **Low visual competition.** The selected Goal check, literal description, dated situation and quiet supporting actions provide a stronger hierarchy than earlier competing sections. Avoid adding another dashboard layer to solve state or context defects.

## Technical and scenario scorecard

| Gate | Executed evidence | Limit/status |
| --- | --- | --- |
| Main console samples |50 journey entries, zero returned warnings/errors | Native IAB and scripted samples; not every possible state |
| Independent Chrome console |6 raw MetaMask extension warnings, no observed page warnings/errors | Raw warnings are not zero; no formal clean-console certification or invented product fix |
| Native network |603 completed GET 200 in the main interval | [Inventory](artifacts/founder-50-20261110/native-network-summary.json); no full HAR, pending/streaming coverage or mutations |
| Controlled faults |503,409, offline and no-result recovery exercised | Deliberately injected; not native server incidence |
| Layout |7 actual widths:1920,1440,1280,1024,768,375,320; Goal→source→inline Ask at each |21 matrix screenshots; no horizontal overflow in captured states; not every pane permutation |
| Automated accessibility |6 scripted scenes: Home, catalog, Goal, source, Ask, requirement form; zero axe violations | Each has incomplete color-contrast checks; manual/native/assistive verification remains. [Summary](artifacts/founder-50-20261110/axe-summary.json) |
| Performance |Owned scripted Home: LCP 408ms, CLS0.000033367, max observed event duration 80ms | Unthrottled sample; event duration is not full RUM INP. Native Web Vitals unmeasured; F03 remains |
| Source detector |6 exact markup scans, all exit0/empty findings | Source-only Impeccable detector; launcher failed before cached-engine fallback. Not visual/accessibility proof |
| Existing focused component checks |4 files / 11 checks pass, run by B | Named checks in B report; not whole-suite or native recovery qualification |
| Manifest plausibility |50 entries, median gap 46.353s,46.5 minute span,107 screenshots | Real interaction evidence; formal element/phase exhaustion remains incomplete |

The 11 scenario families were sampled as follows. These rows name evidence rather than claim complete coverage of every family.

| Scenario | Journeys/evidence | Boundary |
| --- | --- | --- |
| First-time founder |J01–03,45 | Native fallback plus scripted empty workspace |
| Interrupted workflow |J23,29,31,37,40,42,44 | Navigation/retry/conflict; no destructive real draft-loss experiment |
| Wrong-turn recovery |J13,33,37 | Search and parent/conversation return |
| Returning founder |J15–19,40 | Saved answers/history and changed context |
| Keyboard |J18,20, source Escape/focus evidence | Sampled controls; not every journey keyboard-only |
| Heavy data |J47 |500 additional scripted Goals; frontend-volume proof, not native scale |
| Consequential-action confidence |J24–29,34–39 | Scripted confirmation/cancel/save; no external sends, publish/pay or native effect |
| Restricted role |J46 | Frontend view-only flags, not native second-principal authorization proof |
| Lifecycle position |J45/46 plus populated native workspace | Empty/viewer/populated rendering, not full invitee onboarding lifecycle |
| Round-trip state |J13,23,25,32–40,49 | Scripted state changes and native read returns distinguished in manifest |
| Time-shaped data |Native dated assessments, old sources and saved history | No Day0/1/7/30 seed progression, cron or time-driven side effects qualified |

Stress coverage includes empty/saturated/long content, exact Unicode writing, slow/pending replies,409/503/offline and seven widths. J48 has no horizontal overflow, but a valid long description makes the situation begin 1557px below the top on 320px; retain this as a content-hierarchy watch item rather than an independently pruned finding. Initial invalid over 96-character brief-title setup was excluded and corrected before J48. No physical iOS keyboard, forced colors, print, complete RTL locale, upload battery, throttle-based3G or reduced-motion certification was completed. Work remains deferred and untested; this audit does not re-enable it.

## Smallest path forward

**Quick wins after scoped proof:** F14's visible generated label; F11's shared target/focus styles; F09's exact source context; F10's reading entry. F01's wording is small only after receipt states are distinguished correctly. None is implemented here.

**Structural/pilot work:** F01 native admission/recovery truth, F02 version-conflict completion, F03 measured read-path optimization, F04 unavailable-priority orientation, F05 claim-centered evidence, F06 scoped cancellation, F07 private durable non-Ask drafts. F08/F12/F13 can follow through their specific existing contracts. Do not solve these with a new navigation destination or a parallel persistence architecture.

**Advanced polish:** only after reliable completion, refine loading rhythm and small transitions. Re-test whether the founder can arrive, understand, act or leave without carrying an extra mental task. Calendar estimates would be speculative until F03 is profiled and F07's persistence scope is agreed.

For each fix, reproduce its single failing journey first, patch the affected producer/typed consumer and complete its successful authorized lifecycle. Re-walk that slice; do not rerun50 journeys merely for count confidence. No passing fixture authorizes paid calls, reopened pauses or allowance changes.

## Requirement → paths → proof → remaining gaps

**Requirement:** reduce reconstruction, preserve exact work and return control. **Affected paths inspected:** Home fallback/catalog; Goal requirement/decision/route/source/relationship; Ask entry/transcript/history/draft/admission/recovery; session protection and shared source styling. **Executed proof:**50actual interaction journeys, native saved reads and request timings, controlled successful/faulted frontend flows, six scripted axe scenes, seven-width matrix, independent reviews and exact preservation hashes. **Gaps:** the specific native correction/cancel/draft lifecycles proposed above, isolated bottleneck diagnosis, fresh model semantic quality, full role/onboarding/assistive/performance and production qualification.

No runtime, schema, migration, provider, prompt, allowance or policy was added, modified, retired or superseded. Added only audit harness/evidence/report and meaningful current-position/journey/lesson records. Decisions and TODO records need no change: no new product decision or explicit postponement was agreed. The original request is an audit, so implementation remains a next action rather than silently extending scope.

If Fyralis were an object on the founder's desk, its focused Goal view and continuous Ask would already be pleasant to pick up. It still sometimes asks them to hold loose pieces: whether something saved, how to finish after a change, which evidence matters. The premium experience comes when the product holds those pieces reliably, so the founder can put it down with a clearer mind and a finished next step.

## Fifty distinct journeys

Native means read-only saved Alpen; scripted means the owned intercepted workspace. The full manifest records actual actions, observations, URLs, screenshots, timestamps and console samples. Each row below links its captured state.

| # | Mode / founder mood | Job and observed result | Evidence |
| --- | --- | --- | --- |
| 01 | Native · Rushed, starting the day | **Know what needs me before opening Slack.** Home has no personal-priority queue; it says personal priorities aren’t available and offers Browse company goals, with saved company context collapsed. | [Scene](artifacts/founder-50-20261110/01.png) · [State](artifacts/founder-50-20261110/01.txt) |
| 02 | Native · Uncertain, first-time founder | **Understand why Home has no priorities.** The explanation describes recorded ownership/involvement and recommends pinning a goal; Check for updated priorities is offered. | [Scene](artifacts/founder-50-20261110/02.png) · [State](artifacts/founder-50-20261110/02.txt) |
| 03 | Native · Anxious, looking for a fallback | **Find useful company context when personal priorities are unavailable.** Saved company context requires an extra disclosure before showing company-wide context. | [Scene](artifacts/founder-50-20261110/03.png) · [State](artifacts/founder-50-20261110/03.txt) |
| 04 | Native · Rushed before an investor call | **Understand funding status and the immediate unresolved issue.** A dated summary states the funding milestone is unclear; the first requirement offers Update or correct and Draft follow-up. | [Scene](artifacts/founder-50-20261110/04.png) · [State](artifacts/founder-50-20261110/04.txt) |
| 05 | Native · Careful, aligning the goal | **Check what success actually means before acting.** Scope detail expands beneath the description. | [Scene](artifacts/founder-50-20261110/05.png) · [State](artifacts/founder-50-20261110/05.txt) |
| 06 | Native · Analytical, checking progress | **Understand financing work rather than mainnet readiness.** Selected detail changes within the same split view and preserves the goal landscape. | [Scene](artifacts/founder-50-20261110/06.png) · [State](artifacts/founder-50-20261110/06.txt) |
| 07 | Native · Skeptical, checking a claim | **Verify why financing is described as waiting for mainnet.** The source opens a long passage with no Claim being checked context; manual find highlights the matching line. | [Scene](artifacts/founder-50-20261110/07.png) · [State](artifacts/founder-50-20261110/07.txt) |
| 08 | Native · Helpful but short on time | **Prepare a precise financing clarification to another person.** The draft asks broadly for the latest and next step, and says copy before refresh/sign-out; no actual message is sent. | [Scene](artifacts/founder-50-20261110/08.png) · [State](artifacts/founder-50-20261110/08.txt) |
| 09 | Native · Returning, trying to simplify tomorrow | **Pin the goal as Home recommends.** Pin goal is disabled without an explanation at the control. | [Scene](artifacts/founder-50-20261110/09.png) · [State](artifacts/founder-50-20261110/09.txt) |
| 10 | Native · Cautious about responsibility | **Find who can approve or decide for this goal.** The workspace says no authority records are linked; it does not fabricate an approver. | [Scene](artifacts/founder-50-20261110/10.png) · [State](artifacts/founder-50-20261110/10.txt) |
| 11 | Native · Careful, evaluating confidence | **Understand the assessment basis and whether it can be refreshed.** Full reasoning and linked sources are preserved, but the only update help asks the person who gave access to help with setup. | [Scene](artifacts/founder-50-20261110/11.png) · [State](artifacts/founder-50-20261110/11.txt) |
| 12 | Native · Focused, deadline-driven | **Find the fundraising goal without scanning engineering details.** Search narrows the catalog and reflects the query in the URL. | [Scene](artifacts/founder-50-20261110/12.png) · [State](artifacts/founder-50-20261110/12.txt) |
| 13 | Native · Distracted, recovering from a wrong click | **Return from the wrong funding-related goal without rebuilding my search.** The original funding search remains in the input and URL after return. | [Scene](artifacts/founder-50-20261110/13.png) · [State](artifacts/founder-50-20261110/13.txt) |
| 14 | Native · Tired, wanting a small shortlist | **Return to a personal list instead of the full company backlog.** Pinned is an available filter even though pinning is disabled in this session. | [Scene](artifacts/founder-50-20261110/14.png) · [State](artifacts/founder-50-20261110/14.txt) |
| 15 | Native · Returning after meetings | **Find what changed about mainnet without rebuilding context.** Company updates provides a searchable feed and type filters. | [Scene](artifacts/founder-50-20261110/15.png) · [State](artifacts/founder-50-20261110/15.txt) |
| 16 | Native · Concerned about an operational risk | **Read the complete mainnet memory update and its scope.** The update names a technical entity and old reported metrics; the feed warns dates are when the account was recorded and goal links depend on assessments. | [Scene](artifacts/founder-50-20261110/16.png) · [State](artifacts/founder-50-20261110/16.txt) |
| 17 | Native · Returning, continuing an existing thought | **Revisit the saved funding discussion without asking again.** The saved discussion first shows Opening your conversation, then restores the original question, date and answer without a new model call. | [Scene](artifacts/founder-50-20261110/17.png) · [State](artifacts/founder-50-20261110/17.txt) |
| 18 | Native · Keyboard-driven, rushed | **Reach the follow-up composer without opening another conversation.** Command-K while the conversation was loading could not reach an input. After loading, the same shortcut focuses the existing composer without duplicating the transcript. | [Scene](artifacts/founder-50-20261110/18.png) · [State](artifacts/founder-50-20261110/18.txt) |
| 19 | Native · Skeptical, deciding whether to trust the answer | **Understand what the answer knows and what it might miss.** Coverage exposes canonical semantic processing, Evidence/semantic watermarks and deferred Search; all three sources remain available. | [Scene](artifacts/founder-50-20261110/19.png) · [State](artifacts/founder-50-20261110/19.txt) |
| 20 | Native · Keyboard-dependent, verifying a claim | **Inspect an original source and return to its evidence link.** Focus returns to the source button. Its left edge equals the transcript clipping edge; the 2px outline with 4px offset extends into the clipped area. Button height is40px. | [Scene](artifacts/founder-50-20261110/20.png) · [State](artifacts/founder-50-20261110/20.txt) |
| 21 | Native · Distracted, one-handed | **Read and inspect a saved answer on a phone-sized surface.** The answer and sources fit375px; original-source controls measure40px high. | [Scene](artifacts/founder-50-20261110/21.png) · [State](artifacts/founder-50-20261110/21.txt) |
| 22 | Scripted · Rushed, customer at risk | **Find the renewal issue that actually needs executive attention.** Home leads directly to the relevant blocked requirement and explains the customer consequence. | [Scene](artifacts/founder-50-20261110/22.png) · [State](artifacts/founder-50-20261110/22.txt) |
| 23 | Scripted · Interrupted mid-thought | **Resume an edited customer follow-up after visiting another goal.** The edited follow-up is recovered in the existing review workspace. | [Scene](artifacts/founder-50-20261110/23.png) · [State](artifacts/founder-50-20261110/23.txt) |
| 24 | Scripted · Cautious, facing a tradeoff | **Understand the launch decision before committing.** Options distinguish a route choice from launch authorization. Explicit confirmation can be cancelled without recording a decision. | [Scene](artifacts/founder-50-20261110/24.png) · [State](artifacts/founder-50-20261110/24.txt) |
| 25 | Scripted · Decisive, ready to unblock launch | **Record a bounded route choice and understand what changed.** The decision is recorded and qualified as awaiting a new assessment rather than approving launch. | [Scene](artifacts/founder-50-20261110/25.png) · [State](artifacts/founder-50-20261110/25.txt) |
| 26 | Scripted · Careful about authority | **Accept a narrowly scoped responsibility handoff.** The record shows accepted and retains named scope rather than implying general authority. | [Scene](artifacts/founder-50-20261110/26.png) · [State](artifacts/founder-50-20261110/26.txt) |
| 27 | Scripted · Evaluating alternatives | **Understand what adopting a saved approach changes.** The completed comparison shows Current/Proposed route detail. It says No current route alongside a separately recorded certification-route decision. | [Scene](artifacts/founder-50-20261110/27.png) · [State](artifacts/founder-50-20261110/27.txt) |
| 28 | Scripted · Certain, correcting the company’s context | **Add what I know without classifying the message.** The exact update is saved with one field and a receipt that progress has not yet been reassessed. | [Scene](artifacts/founder-50-20261110/28.png) · [State](artifacts/founder-50-20261110/28.txt) |
| 29 | Scripted · Frustrated by a failed save | **Retry a corrected report without rewriting it.** The error keeps the exact text and the explicit retry reaches Update saved. | [Scene](artifacts/founder-50-20261110/29.png) · [State](artifacts/founder-50-20261110/29.txt) |
| 30 | Scripted · Checking that I was heard | **Read back the correction I just supplied.** The source reader preserves the literal report and exposes its quoted context. | [Scene](artifacts/founder-50-20261110/30.png) · [State](artifacts/founder-50-20261110/30.txt) |
| 31 | Scripted · Interrupted by someone else’s edit | **Finish my correction after the goal version changes.** The refreshed goal has no current assessment, so its requirement/form disappears. The exact text survives only in Unsent writing. | [Scene](artifacts/founder-50-20261110/31.png) · [State](artifacts/founder-50-20261110/31.txt) |
| 32 | Scripted · Drained, needing only decisions | **Find the hiring approval without reviewing every project.** The filtered queue leads to the actual offer-ceiling decision and its reason. | [Scene](artifacts/founder-50-20261110/32.png) · [State](artifacts/founder-50-20261110/32.txt) |
| 33 | Scripted · Strategic, connecting work to outcomes | **Trace a launch dependency into revenue and return to the parent goal.** Relationship navigation is reversible and named, but supporting goals are a separate bottom list without their progress or blocker shown. | [Scene](artifacts/founder-50-20261110/33.png) · [State](artifacts/founder-50-20261110/33.txt) |
| 34 | Scripted · Overloaded, only fifteen minutes free | **Ask a rough prioritization question without learning an interface.** The same composer becomes one chronological conversation; the original question remains visible. | [Scene](artifacts/founder-50-20261110/34.png) · [State](artifacts/founder-50-20261110/34.txt) |
| 35 | Scripted · Cautious about automation | **Continue with a narrower constraint in the same conversation.** The follow-up appends below the original exchange with one composer and preserved questions. | [Scene](artifacts/founder-50-20261110/35.png) · [State](artifacts/founder-50-20261110/35.txt) |
| 36 | Scripted · Skeptical, mid-thought | **Ask about evidence without losing a question already being written.** The existing question remains and source context is attached to the same composer. | [Scene](artifacts/founder-50-20261110/36.png) · [State](artifacts/founder-50-20261110/36.txt) |
| 37 | Scripted · Interrupted, following a related goal | **Return from a goal to the same company conversation and unfinished question.** The two-turn company conversation and Unicode draft return with their source attachment. | [Scene](artifacts/founder-50-20261110/37.png) · [State](artifacts/founder-50-20261110/37.txt) |
| 38 | Scripted · Frustrated, wary of duplicate requests | **Recover the same contextual question after a connection failure.** The explicit resend completes in the same thread with all prior messages. Checking alone gives no explanation that no saved reply was found. | [Scene](artifacts/founder-50-20261110/38.png) · [State](artifacts/founder-50-20261110/38.txt) |
| 39 | Scripted · Changing my mind, needing control | **Stop an in-flight answer.** The active conversation has no Stop control; only the disabled Send button is available for the pending turn. | [Scene](artifacts/founder-50-20261110/39.png) · [State](artifacts/founder-50-20261110/39.txt) |
| 40 | Scripted · Switching topics quickly | **Start a separate topic without carrying source context or erasing the old draft.** A new topic is empty. History shows a Draft badge, and reopening the old thread restores the exact multilingual draft and five earlier turns. | [Scene](artifacts/founder-50-20261110/40.png) · [State](artifacts/founder-50-20261110/40.txt) |
| 41 | Scripted · Curious but already writing elsewhere | **Get an explanation without overwriting another discussion.** A separate Goal-scoped explanation opens; the company draft remains in its own history. The visible question is a long instruction-style prompt. | [Scene](artifacts/founder-50-20261110/41.png) · [State](artifacts/founder-50-20261110/41.txt) |
| 42 | Scripted · Exhausted, ending the day | **Leave safely without losing unfinished follow-ups.** The session presents an unfinished-writing protection flow instead of silently signing out. | [Scene](artifacts/founder-50-20261110/42.png) · [State](artifacts/founder-50-20261110/42.txt) |
| 43 | Scripted · Worried the app has forgotten my priorities | **Recover Home after a failed personal-priority read.** The failure is named, a manual retry restores the queue, and the remaining decision request stays available during the failure. | [Scene](artifacts/founder-50-20261110/43.png) · [State](artifacts/founder-50-20261110/43.txt) |
| 44 | Scripted · Offline and interrupted | **Know whether my new writing is actually protected.** The same screen says Your question is saved and Writing hasn’t saved, and shows an empty-conversation welcome despite failed history loading. Retry save later succeeds with exact text. | [Scene](artifacts/founder-50-20261110/44.png) · [State](artifacts/founder-50-20261110/44.txt) |
| 45 | Scripted · First day, unsure where to begin | **Understand an empty company workspace and find a legitimate starting action.** The empty state offers one-field goal creation with attribution and an explicit note that progress needs assessment; the save is exercised in the isolated workspace. | [Scene](artifacts/founder-50-20261110/45.png) · [State](artifacts/founder-50-20261110/45.txt) |
| 46 | Scripted · New collaborator with limited access | **Understand the decision without accidentally recording it.** The UI labels the decision as view-only and disables its consequential choices; evidence and explanation remain available. | [Scene](artifacts/founder-50-20261110/46.png) · [State](artifacts/founder-50-20261110/46.txt) |
| 47 | Scripted · Overloaded by a large backlog | **Find a specific customer cohort among more than500 goals and return to results.** The exact result is found and the query survives the round trip; list rendering remains bounded. | [Scene](artifacts/founder-50-20261110/47.png) · [State](artifacts/founder-50-20261110/47.txt) |
| 48 | Scripted · Distracted on a narrow phone | **Understand a long multilingual goal without losing the situation.** No horizontal overflow. The description is1026px high and the situation starts1557px below the viewport top; the displayed title is20 characters. | [Scene](artifacts/founder-50-20261110/48.png) · [State](artifacts/founder-50-20261110/48.txt) |
| 49 | Scripted · Relieved, wanting to move on | **See a resolved goal stop asking for attention.** The personal request leaves the attention list, and the goal does not falsely claim an explicit achieved state. | [Scene](artifacts/founder-50-20261110/49.png) · [State](artifacts/founder-50-20261110/49.txt) |
| 50 | Scripted · Moving between laptop, tablet and phone | **Keep the goal, evidence and Ask usable as available space changes.** All seven widths traverse the goal→source→Ask path with captured geometry and three screenshots per width. | [Scene](artifacts/founder-50-20261110/50.png) · [State](artifacts/founder-50-20261110/50.txt) |
