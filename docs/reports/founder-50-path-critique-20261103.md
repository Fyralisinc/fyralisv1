# Fyralis: a founder should leave with less to carry

2026-11-03. A Jobs-inspired product critique after 50 native interaction paths.

The job is to turn fragmented company reality into a small number of consequential moves, help the founder complete them, and remember everything needed for the next interruption. A founder should leave knowing what moved, who owns what remains, and what can safely leave their mind. More records read, questions answered, and intentions recorded are intermediate results.

Persona: a competent, overloaded founder between meetings, unwilling to manage another system. Laptop and phone-width use, interrupted writing, corrections, first use, restricted access and uncertainty were included. This is an expert walkthrough, not a study measuring actual founders' emotions or cognitive load. Statements about how it feels are design judgments grounded in the recorded interactions.

**Product judgment: calmer and more trustworthy, but still too much coordination work for the founder.** The best loops preserve a thought, show evidence and return cleanly. The weakest loops expose uncertainty or record intention, then leave the founder to decide what matters, locate the right person, carry a message elsewhere and remember to check back. That gap will not be fixed by another set of rounded cards.

**50-path review: complete. Full UX Audit certification: Incomplete.** This custom review did not run every pane combination, the full eleven-scenario battery, physical-device keyboards or production/model qualification. The observed saved-company initial LCP also exceeds the skill's 4-second budget. Nothing here claims a clean production pass. The complete path manifest and before/after evidence are below; unsuccessful and guarded paths are explicitly labeled.

## The five changes I would make first

Ranked by impact and reasonable implementation ease; these are recommendations, not changes made in this review.

1. **F02 — Put the business consequence beside the action.** Existing goal context can help the founder choose without inventing a score or a new ranking engine; this improves the recurring central decision.
2. **F03 — Make the handoff deliberate and legible.** Start with the correct request, founder review and an accurate owner/tracking state; this directly improves the gap between understanding work and getting it done.
3. **F01 — Give disconnected Home a reachable next step.** A state-specific setup route or named owner handoff can restore access to the product's personal value proposition.
4. **F14 — Open evidence at the support for the claim.** Reusing issued excerpts and useful titles reduces the reading required to trust an action.
5. **F09 — Identify the current question and its scope.** Clear turn identity is a bounded change that reduces the chance of interpreting a previous answer in the wrong context.

**F25, waiting for useful content, is the strongest challenger.** Its impact is measured locally; the size of the implementation is not yet established. It deserves a separate focused investigation rather than an assumed cosmetic fix.

## What earns its place

Home as a list of goals, with Decisions inside it, gives the product one starting point. Search and return preserve the founder's place, including a remote match beyond the first twenty records (09, 41). A short goal statement is enough to capture work, and editing preserves the old statement (11, 12). Decisions have explicit review and confirmation boundaries (02). Evidence can be opened from a completed check and closed without losing that check (16). Cmd+K, Escape and draft retention make repeated Ask use efficient (35, 38). Browsing while a reply is pending and recovering an accepted-but-lost response both work in the bounded authoring harness (36, 37). Sign-out guards protect unfinished writing (04).

Keep those properties. The critique below asks for less coordination and clearer consequences, while preserving requests, drafts, evidence, consent and authority.

## Findings

Each reproduction references the numbered path appendix. Code locations identify likely presentation owners, not a proved backend cause. A mission gap is not an implementation bug, and an honest disclosure of a limitation is worth preserving.

### F01 — Home can announce a need without delivering personal relevance

**Impact: high.** In the actual saved Alpen workspace, Home says “Your personal goals aren't connected yet.” Expanding its explanation offers “Check personal connections”; it does not explain who establishes those connections or provide a setup route. The zero-goal workspace similarly sends me to find a goal before offering capture in the catalog. “Needs your attention” is the same heading for setup and actionable work.

Reproduce: 40, 42, 46. Evidence: [real Home](artifacts/founder-50-path-critique-20261103/46-before.png), [loaded fallback](artifacts/founder-50-path-critique-20261103/46-after.txt), [empty state](artifacts/founder-50-path-critique-20261103/40-before.png). Likely owner: `PersonalGoalHome.tsx:342–365` and `GoalHome.tsx`.

**Smallest possible patch:** use a setup-specific heading and one next action. Link an existing connection/setup flow if available; otherwise identify the responsible person and give the founder an explicit handoff. For an empty catalog, offer Add a goal directly. Do not imply an unavailable setup capability exists.

### F02 — Quiet rows still leave the founder to reconstruct importance

**Impact: high.** The attention list presents Acme renewal, validation scheduling and Atlas in equally weighted rows. The request is readable, but its leverage is not: why this first, what waits on it, and whether someone else can handle it. In detail, “Why this matters to you” is below the completion checks. Traversing Atlas → trials → annual revenue requires three goal views. The real catalog also mixes fundraising with narrow ERPC, SSZ and fee implementation proposals; those can be valid goals, but equal presentation makes the founder reconstruct the business agenda.

The visual hierarchy has improved, but large type now highlights a multi-clause account of uncertainty in the real funding goal. Names, dates and caveats still have to be mentally assembled. A check count is useful evidence of coverage; it does not tell the founder how close the business outcome is or which check matters most. No false “25% complete” claim was observed.

Reproduce: 01, 15, 33, 47. Evidence: [Home](artifacts/founder-50-path-critique-20261103/01-before.png), [business connection](artifacts/founder-50-path-critique-20261103/15-company-outcome.png), [real goal](artifacts/founder-50-path-critique-20261103/47-after.png). Likely owners: `HomeGoalCard.tsx`, `PersonalGoalHome.tsx`, `GoalBrief.tsx`, `GoalConnections.tsx:41`, `GoalHome.tsx`.

**Smallest possible patch:** surface one existing business consequence beside the primary request, and move the existing “why it matters” connection nearer the overview. Give the overview a short position, the consequential unresolved issue and the next responsible actor; put the chronology in detail. Preserve unknowns. Use existing hierarchy to distinguish business outcomes from supporting proposals; do not invent urgency, effort, ownership or a priority score.

### F03 — The founder remains the courier after Fyralis has explained the job

**Impact: high; mission gap, plus a concrete draft mismatch.** Reviewing Acme commitments ends at drafting a request for material. Atlas staffing ends at Copy follow-up, with an honest notice that delivery and replies are not tracked. Worse, the generated staffing request asks for a document even though the source describes an allocation choice. Optional recommendations require Explore → Review → Adopt → Confirm, and adoption explicitly records intention without doing the work.

The disclosure is correct. The product outcome is incomplete: I still choose a recipient, repair the request, move it to another channel and remember to follow up. Recording adoption should never silently authorize execution.

Reproduce: 01, 22, 45. Evidence: [copy handoff](artifacts/founder-50-path-critique-20261103/22-private-handoff.txt), [copy result](artifacts/founder-50-path-critique-20261103/22-private-handoff.png), [adoption boundary](artifacts/founder-50-path-critique-20261103/45-after.txt). Likely owners: `GoalFollowUp.tsx`, `GoalBrief.tsx:519–739`, `GoalWorkLaunch.tsx`.

**Smallest possible patch:** first generate the correct kind of request for the known need and show its intended recipient/owner only when established. Keep founder review and explicit confirmation. Show “prepared privately,” “shared by you; replies untracked,” or an actual owned handoff according to evidence. Completing delivery/reply integration is a separately scoped capability, not a copy change or authority implied by this audit.

### F06 — The same obstacle occupies too many representations

**Impact: medium.** Atlas has top-level status counts, a separate certification decision card, a blocked “Certification route chosen” row and a separate staffing request tied to rollback. The decision and check are related but presented as another thing to parse. On the phone, several versions of this information consume the screen before the rest of the goal is visible.

Reproduce: 16, 33. Evidence: [phone decision area](artifacts/founder-50-path-critique-20261103/33-phone-decision.png), [goal structure](artifacts/founder-50-path-critique-20261103/16-before.txt). Likely owners: `GoalBrief.tsx`, `GoalInterventionDetails.tsx`, `GoalVisuals.tsx`.

**Smallest possible patch:** make the issued certification decision the action within its existing completion-check row, with the blocked reason and result together. Keep the independent staffing request independent. Counts can remain navigation, but should not become another competing narrative. No request or check should be dropped to simplify the view.

### F08 — Context survives, but the place I was reading does not always survive

**Impact: medium.** A small Explain request changes the whole work surface into an Ask answer. Asking about an original passage correctly attaches that passage, but returning restores the goal rather than the open source. The saved-answer strip is useful recovery, yet remains across unrelated pages until dismissed.

Reproduce: 17–19, 24. Evidence: [source-scoped Ask](artifacts/founder-50-path-critique-20261103/19-before.txt), [return](artifacts/founder-50-path-critique-20261103/19-after.png). Likely owner: Ask origin/scope and source state in `App.tsx`.

**Smallest possible patch:** retain an explicit origin for the answer: goal, open source, relevant disclosure and scroll position. Back should restore that origin. An inline explanation may be worth designing later; preserving place does not require that larger redesign.

### F09 — The newest answer can wear the previous question's identity

**Impact: medium.** After a follow-up from the contextual “Where things stand” explanation, the answer heading remains “Where things stand.” Company-wide and goal-specific turns also appear together under Earlier messages, without equally clear scope on every turn. The canned answer does not establish whether the model understood the follow-up; the heading and history structure are directly observable.

Reproduce: 17, 18, 23. Evidence: [latest heading and history](artifacts/founder-50-path-critique-20261103/18-before.txt), [mixed conversation](artifacts/founder-50-path-critique-20261103/23-after.txt). Likely owner: `App.tsx:2879` and contextual explanation metadata.

**Smallest possible patch:** identify the latest question above its answer and label historical turns with their recorded company/goal/source scope. Clear explanation-title overrides when a normal follow-up is submitted. Retain every turn and draft.

### F11 — Unfinished writing is preserved better than it is rediscovered

**Impact: medium.** Closing the Ask composer preserves a multiline draft, but its closed bar looks like a blank new entry. Unsent goal edits have a direct Resume action; unsent follow-up messages offer View current goal, after which I must locate the request again.

Reproduce: 03, 12, 35, 38. Evidence: [indirect recovery](artifacts/founder-50-path-critique-20261103/03-after.txt), [direct goal-edit recovery](artifacts/founder-50-path-critique-20261103/12-after.txt), [phone draft](artifacts/founder-50-path-critique-20261103/35-after.png). Likely owners: `DraftRecovery.tsx`, `GoalDrafts.tsx`, `App.tsx` Ask launcher.

**Smallest possible patch:** show a quiet Draft indicator on the folded composer and resume the specific follow-up draft directly, using the same recovery standard as goal edits. Existing session and sign-out guards must remain intact.

### F12 — Saving a contribution does not always make its effective state obvious

**Impact: medium.** A factual correction is saved, but its receipt collapses; an outcome correction keeps both reports in history with little immediate explanation of which replaces which. Goal decisions and answers correctly leave the prior assessment labeled as earlier. Work information and revised terms often confirm only through a revision increment while retaining the filled form.

Reproduce: 02, 05–08, 29, 30. Evidence: [answer correction](artifacts/founder-50-path-critique-20261103/06-after.txt), [outcome replacement](artifacts/founder-50-path-critique-20261103/08-after.txt), [work save](artifacts/founder-50-path-critique-20261103/30-after.txt). Likely owners: `GoalFollowUp.tsx`, `GoalFeedback.tsx`, `GoalBrief.tsx`, `CapabilityRequests.tsx`.

**Smallest possible patch:** show one compact receipt stating the accepted contribution, any explicitly superseded report and the next processing/ownership state supported by the response. Keep old assessments visibly earlier. Do not change progress optimistically or claim reassessment happened: it is disabled in this preview and was not qualified live.

### F14 — Verification opens a document, then asks me to find the evidence

**Impact: medium.** The real mainnet check opens a screening-call transcript under the generic title “Document.” It begins with participants and greetings; the relevant launch statement is much farther down. The source is authorized and useful, but the interface hands the reading task back to the founder.

Reproduce: 16, 48. Evidence: [original transcript](artifacts/founder-50-path-critique-20261103/48-source.txt), [check context](artifacts/founder-50-path-critique-20261103/48-before.txt). Likely owners: `SourceReading.tsx`, source drawer in `App.tsx`, issued citation metadata.

**Smallest possible patch:** use the existing document title and show the issued supporting excerpt first, with full original text available. Anchor/highlight only when an authorized source span exists; do not manufacture an excerpt or silently alter exact original text.

### F15 — The change feed makes recency and relevance another research task

**Impact: medium.** Real updates repeat broad headings such as OL and show lengthy technical accounts. October recorded dates sit above descriptions of June/August events. The feed explains that these are recorded dates, but a founder must still read each paragraph to distinguish something that just happened from something recently assimilated. Synthetic Atlas also appears as both a goal update and a company-record update.

Reproduce: 20, 49. Evidence: [real update list](artifacts/founder-50-path-critique-20261103/49-feed.txt), [Atlas change](artifacts/founder-50-path-critique-20261103/20-before.txt). Likely owner: `GoalUpdates.tsx:252` and feed composition.

**Smallest possible patch:** display event date alongside recorded date where known, use a short change-specific title, and link existing goal consequence prominently. Group versions of the same update where identity is established. Do not imply that an old concern is current or manufacture a personal impact link.

### F16 — Delegation asks the founder to reconstruct a specification outside the goal

**Impact: high; mission gap.** Work and Work requests form separate destinations. New requests require a capability, outcome, quantity, exact unit, destination, specification, deadline and acceptance criteria without carrying the motivating goal into the form. Work also exposes installed-comparison identifiers and JSON arguments in advanced panels. “Describe the work” opened company-scoped Ask despite a selected work item.

Reproduce: 25, 28, 32. Evidence: [request form](artifacts/founder-50-path-critique-20261103/28-before.txt), [advanced work surfaces](artifacts/founder-50-path-critique-20261103/32-before.txt). Likely owners: `CapabilityRequests.tsx:368,1023`, `WorkHub.tsx:1146`, `GoalWorkLaunch.tsx`, Ask scope in `App.tsx`.

**Smallest possible patch:** carry the existing goal and known need into a prepared request; ask only for missing terms and require review before commitment. Keep the full terms editable. Move raw operations/comparison identifiers to an explicitly advanced operator surface. Merging runtime Work and request contracts is not required or authorized by a navigation recommendation.

### F17 — The result of completed work is hidden behind its execution machinery

**Impact: medium.** A waiting synthetic work item accepts a short reply and becomes completed. Its useful text result is under Activity and source receipts → artifact.write → View confirmed result. This is the payoff; it should not need forensic discovery. The empty Files inventory is intentionally empty in the fixture and does not prove production output loss.

Reproduce: 25, 26. Evidence: [completed work result](artifacts/founder-50-path-critique-20261103/26-after.txt). Likely owner: `WorkReceipt.tsx:474–529`.

**Smallest possible patch:** promote the existing confirmed current result and available artifact links above operation history when work completes. Keep invalidation and historical-result notices. An operation's successful status must not be promoted into an unproved business outcome.

### F18 — Ordinary work withdrawal uses an exception-recording verb

**Impact: low.** To cancel the owned synthetic request, I select Cancel request, enter a reason and press Record exception. The selected consequence is visible and cancellation is recorded; this is a language/presentation problem, not an observed authorization failure.

Reproduce: 31. Evidence: [cancellation](artifacts/founder-50-path-critique-20261103/31-after.txt). Likely owner: `CapabilityRequests.tsx:815`.

**Smallest possible patch:** name the button for the selected action, such as Cancel request or Request rework, while retaining its scope, reason and existing controls.

### F20 — A restricted user can be summoned to an action they cannot take

**Impact: medium.** The read-only scene advertises attention items; the goal opens a decision whose choices are both disabled. A saved-view banner explains that changes are unavailable, but the action has no eligible handoff or next step.

Reproduce: 39. Evidence: [restricted decision](artifacts/founder-50-path-critique-20261103/39-after.txt). Likely owners: `PersonalGoalHome.tsx`, `DecisionRequests.tsx` and operation capability composition.

**Smallest possible patch:** distinguish “For your awareness” from an executable personal request, and show the established decision owner or an available request-access route. Preserve the actual authorization boundary. This is a preview capability-state observation, not a production role-security qualification.

### F22 — Search briefly declares absence while the real search is still pending

**Impact: medium.** With 1,000 goals, searching goal 999 initially shows “No matches in the goals loaded so far” and manual-load guidance. Once the remote result settles, the correct goal appears, opens and returns with the query preserved. Search works; its transient feedback is misleading.

Reproduce: 41. Evidence: [recorded result and trace](artifacts/founder-50-path-critique-20261103/41-after.txt), [interaction/network manifest](artifacts/founder-50-path-critique-20261103/metrics-goal.json). Likely owner: `GoalHome.tsx:731` and query pending state.

**Smallest possible patch:** show a searching state until the query for the current text settles; then render the empty state for that result. Do not claim additional matching records merely because more records exist.

### F23 — All checks met has no deliberate finish to the founder's visit

**Impact: medium; mission gap.** The pipeline goal correctly reports all three saved checks met, without claiming that the goal itself is achieved. The surrounding page retains Path to completion and assistance machinery; there is no clear outcome-review or “nothing needed from you” conclusion to the visit.

Reproduce: 44. Evidence: [completed checks](artifacts/founder-50-path-critique-20261103/44-after.txt). Likely owner: `GoalBrief.tsx` completion presentation.

**Smallest possible patch:** give the all-checks-met state a quiet outcome-review/return-to-priorities affordance. Closing a goal requires the existing lifecycle authority and explicit action. Never equate check coverage with achieved or close automatically.

### F25 — The real saved workspace is too slow to become useful in this local session

**Impact: high; measured local qualification finding.** Initial LCP was 8,860 ms. `/api/company/personal-goals` took 8,575 ms; the first `/api/company/cards` took 8,081 ms. Later reads included `/api/company/context` at 11,006 ms and a cards read at 20,166 ms. Sampled input responsiveness was 48 ms. Smooth button response does not erase the wait to know what to do.

Reproduce: 46–49 in the current UI GET-only host against the retained local backend. Evidence: [metrics](artifacts/founder-50-path-critique-20261103/metrics-saved-company.json), [HTTP timings](artifacts/founder-50-path-critique-20261103/live-read-http.jsonl). Likely boundary: saved company read composition and underlying query/runtime, not a proved CSS or network cause.

**Smallest possible patch:** not yet established. Trace the personal-goals/cards/context reads and identify the blocking query/composition before changing it. A useful immediate presentation improvement is stable loading identity and honest pending state; it will not fix backend latency. These observations do not establish production latency or authorize model calls, copies or runtime-policy changes.

## The journey I would aim for

Home: a small set of goals that need this founder, each with one consequence and the precise contribution required. A founder should also be able to see what is already handled without opening another inbox.

Goal: a short current position, its critical unresolved issue, the responsible person and one next contribution. The decision/request and its blocking check should share one place. Supporting detail, chronology and evidence remain available without becoming the main reading task.

Ask: an extension of the current work, with an obvious current question, explicit scope, preserved origin and recoverable writing. Small explanations should not force the founder to remember which workspace they left.

After acting: show what was recorded or handed off, who owns what remains, and what will happen next where actually established. Let the founder return to priorities without retaining an invisible obligation. A prepared draft, reported delivery, accepted work, assessed progress and achieved goal are different states; preserve those distinctions while making their practical consequence clear.

The visual direction should be selective. Keep the restrained type, quiet palette and progressive disclosure. Use one strong action and short consequence rather than additional badges, cards and diagrams. In the real funding view, increasing the size of a paragraph makes its uncertainty louder without reducing the work of understanding it. Visual richness should encode relationship or state, not decorate a growing reading list.

## Proof and limits

- Fifty numbered paths have before/after screenshots and accessibility snapshots. The interaction manifest includes timestamps, actual clicks/typing, results and emotional/cognitive judgments. Guarded cancellation and a fixture-limited stop attempt are named, not counted as successful workflow completion.
- The isolated current-UI authoring host exercised synthetic decisions, corrections, drafts, goal edits, requests and acceptance. Work and lost-response scenes are explicit client-contract simulations, not actual provider execution.
- Actual company reads used a GET-only proxy: 71 recorded requests at closeout, all GET, zero forwarded writes and zero 5xx. No actual-company Ask was sent. Saved goal assessments and authorized original sources were read; fresh model understanding and general saved-Ask quality were not qualified.
- Five sampled axe scans (preflight Home, exercised Home, goal, Work and responsive session) reported no violations. Sampled nominal sessions recorded zero console errors/warnings and zero 5xx. The deliberately injected lost-response 503 and unsupported synthetic cancellation 501 are explicit fixture cases, not nominal pass claims.
- Synthetic initial LCP was 532 ms; Work 448 ms. The main synthetic session's maximum standard layout-shift window was approximately 0.071; its long-session sum of 0.153 is not official CLS. The saved-data adapter lacks individual shift entries, so its aggregate is not reported as official CLS. Sampled input metrics were 32–48 ms. These are local observations, not field Core Web Vitals.
- Phone-width interactions used a 375×812 viewport, not a physical phone or soft keyboard. No measured dock obstruction or inaccessible action was established, so the initial phone-space critique was dropped.
- Canned answer semantics, preview-disabled reassessment, goal-creation source inheritance, cancellation receipt behavior and frozen authority dates are qualification limits, not production findings.
- Ten preexisting source/design/state/preview files match their starting SHA-256 values: [preservation proof](artifacts/founder-50-path-critique-20261103/source-preservation.json). Existing dirty work and user tabs were preserved. No product code, schema, migration, policy, allowance, company data or pause was changed.
- Added only this review, its plan and evidence/harness artifacts. Owned temporary servers, generated browser bundles and review tabs are retired at closeout; existing application services remain. No application tests were run for this review-only task. No journey/current/decision/TODO record needed an implementation update.

Requirement → affected paths → executed proof → remaining gap: reduce founder coordination across Home, Goals, Ask and Work → the fifty paths below → native interaction, before/after evidence, runtime/axe/timing observations and preserved-source hashes → the prioritized changes above remain recommendations. No improvement in actual founders' cognitive load, completion rate or energy is claimed from this expert review alone.

## Independent self-critique

The UX Audit output-discipline pruning pass reviewed 25 candidate findings. Seventeen were retained, seven merged as duplicates and one dropped. F04 merged into F12; F05/F07/F13 into F02; F10 into F11; F21 into F01; F24 into F03. F19, phone dock/arrival scrolling, was dropped because space consumption and intentional deep-link scrolling alone did not establish a usability failure. The reviewer challenged silent execution, automatic reassessment, automatic goal closure and production extrapolation; those claims are excluded. The main reviewer verified evidence and retains responsibility for the published judgments.

## Hold this in your hands

Fyralis feels like a carefully made folder that knows a great deal about the company. I would trust it with an unfinished thought. I would use it to check why a goal is blocked. I would still keep a second list in my head: whom to contact, which message I copied, whether anyone replied, and when to come back. That second list is the distance between this product and something a founder would love. The opportunity is not to fill more space or expose more intelligence. It is to take custody of the work already understood, within the founder's authority, and make the handoff unmistakable. When I make a decision, I want one uncertainty gone. When I delegate, I want a responsible next owner. When nothing needs me, I want permission to leave. The product becomes premium when I can close it with a lighter mind.

## All fifty interaction paths

The manifest below is generated from the recorded paths. S = isolated synthetic current-UI data; R = actual saved-company GET-only reads. “Completed” describes the observed bounded path, not production qualification. Each path links its screenshot pair and detailed outcome snapshot; the full machine-readable [manifest](artifacts/founder-50-path-critique-20261103/paths.jsonl) retains intent, timestamps, URLs and friction.

| # | Path | Data / observed result | Evidence |
|---|---|---|---|
| 01 | Home attention → blocker review → material request → Home | S · completed: Reached the exact blocker, prepared a private material request and returned to the unchanged Home item. | [Before](artifacts/founder-50-path-critique-20261103/01-before.png) · [After](artifacts/founder-50-path-critique-20261103/01-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/01-after.txt) |
| 02 | Home Decisions filter → corrected choice → receipt → Home | S · completed: Corrected and saved the Atlas route choice; it leaves Decisions while the independent hiring decision remains. | [Before](artifacts/founder-50-path-critique-20261103/02-before.png) · [After](artifacts/founder-50-path-critique-20261103/02-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/02-after.txt) |
| 03 | Recover private writing after leaving its goal | S · completed: The exact message is intact after reopening its review. | [Before](artifacts/founder-50-path-critique-20261103/03-before.png) · [After](artifacts/founder-50-path-critique-20261103/03-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/03-after.txt) |
| 04 | Unsent writing → attempted sign-out → safeguard → keep session | S · guarded-and-cancelled: Sign-out is intercepted with review/keep/discard choices; Keep working leaves the session and draft intact. | [Before](artifacts/founder-50-path-critique-20261103/04-before.png) · [After](artifacts/founder-50-path-critique-20261103/04-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/04-after.txt) |
| 05 | Home expanded queue → factual confirmation → save answer | S · completed: The factual answer is saved; the review closes and the goal becomes Earlier assessment until reassessed. | [Before](artifacts/founder-50-path-critique-20261103/05-before.png) · [After](artifacts/founder-50-path-critique-20261103/05-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/05-after.txt) |
| 06 | Correct a saved factual answer and inspect its receipt | S · completed: Corrected the saved date and opened the resulting source receipt. | [Before](artifacts/founder-50-path-critique-20261103/06-before.png) · [After](artifacts/founder-50-path-critique-20261103/06-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/06-after.txt) |
| 07 | Outcome evidence → report what happened → saved observation | S · completed: The observation is saved with a readable receipt; the page explicitly separates the report from assessment of its effect. | [Before](artifacts/founder-50-path-critique-20261103/07-before.png) · [After](artifacts/founder-50-path-critique-20261103/07-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/07-after.txt) |
| 08 | Outcome correction → select previous report → replace it | S · completed: Selected the prior observation and saved a replacement; both reports remain in history. | [Before](artifacts/founder-50-path-critique-20261103/08-before.png) · [After](artifacts/founder-50-path-critique-20261103/08-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/08-after.txt) |
| 09 | Company catalog search → empty result → clear → return from goal | S · completed: Empty search has a clear reset; opening Acme and returning keeps the search and its single result. | [Before](artifacts/founder-50-path-critique-20261103/09-before.png) · [After](artifacts/founder-50-path-critique-20261103/09-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/09-after.txt) |
| 10 | Pin from a goal → find in Pinned → unpin → empty collection | S · completed: Pinned goal is discoverable in its collection; unpinning restores the empty Pinned view. | [Before](artifacts/founder-50-path-critique-20261103/10-before.png) · [After](artifacts/founder-50-path-critique-20261103/10-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/10-after.txt) |
| 11 | Create a goal → inspect its first-use state | S · completed: Created an owned test goal using one outcome field; its unassessed state is explicit. | [Before](artifacts/founder-50-path-critique-20261103/11-before.png) · [After](artifacts/founder-50-path-critique-20261103/11-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/11-after.txt) |
| 12 | Revise a goal → interrupt → recover draft → save version | S · completed: Resumed the exact goal-edit draft, saved the revised statement, and found the prior statement in Goal history. | [Before](artifacts/founder-50-path-critique-20261103/12-before.png) · [After](artifacts/founder-50-path-critique-20261103/12-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/12-after.txt) |
| 13 | Goal → route scenarios → inspect an alternative | S · guarded-and-cancelled: Reached explicit acceptance review and cancelled it. | [Before](artifacts/founder-50-path-critique-20261103/13-before.png) · [After](artifacts/founder-50-path-critique-20261103/13-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/13-after.txt) |
| 14 | Goal → delegated authority → activation review | S · guarded-and-cancelled: Reviewed the grantor, recipient, goal, validity and acceptance safeguard; left the grant unchanged. | [Before](artifacts/founder-50-path-critique-20261103/14-before.png) · [After](artifacts/founder-50-path-critique-20261103/14-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/14-after.txt) |
| 15 | Related goal hierarchy → parent outcome → browser-back | S · completed: Traversed launch → enterprise conversion → company revenue, then returned with browser Back. | [Before](artifacts/founder-50-path-critique-20261103/15-before.png) · [After](artifacts/founder-50-path-critique-20261103/15-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/15-after.txt) |
| 16 | Goal evidence map → completed check → original evidence → return | S · completed: The completed-check count reveals Security approved, its source supports the claim, and Close source returns to the check. | [Before](artifacts/founder-50-path-critique-20261103/16-before.png) · [After](artifacts/founder-50-path-critique-20261103/16-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/16-after.txt) |
| 17 | Contextual Explain → preserved question → follow-up → Goal return | S · completed: The initial private question survived Explain, a contextual follow-up was submitted, and Back restored the goal. | [Before](artifacts/founder-50-path-critique-20261103/17-before.png) · [After](artifacts/founder-50-path-critique-20261103/17-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/17-after.txt) |
| 18 | Answer history → earlier question → cited original → answer | S · completed: Earlier messages expose the original question and its answer; the cited original opens and returns without losing the thread. | [Before](artifacts/founder-50-path-critique-20261103/18-before.png) · [After](artifacts/founder-50-path-critique-20261103/18-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/18-after.txt) |
| 19 | Source details → exact original → source-scoped Ask → return | S · completed: Exact text and timestamps are inspectable; Ask clearly attaches the excerpt and submits a source-scoped question, then returns to the goal. | [Before](artifacts/founder-50-path-critique-20261103/19-before.png) · [After](artifacts/founder-50-path-critique-20261103/19-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/19-after.txt) |
| 20 | Company updates → change → original source → goal | S · completed: An update can reveal its changed record, affected completion check, and linked goal. | [Before](artifacts/founder-50-path-critique-20261103/20-before.png) · [After](artifacts/founder-50-path-critique-20261103/20-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/20-after.txt) |
| 21 | Goal suggestion → review next step → private preparation | S · completed: Work toward this goal reveals a recorded rollback item and its evolution. It explicitly does not establish ownership or follow-up commitments. | [Before](artifacts/founder-50-path-critique-20261103/21-before.png) · [After](artifacts/founder-50-path-critique-20261103/21-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/21-after.txt) |
| 22 | Remaining check → next-step detail → prepare an action | S · completed: The request copied the staffing request and goal name correctly, and Done returned to the goal. The originally empty clipboard was restored. | [Before](artifacts/founder-50-path-critique-20261103/22-before.png) · [After](artifacts/founder-50-path-critique-20261103/22-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/22-after.txt) |
| 23 | Company-wide Ask → answer → source/context disclosure | S · completed: Home Ask uses company scope; the answer exposes source links and direct goal navigation. Earlier messages from goal-specific exchanges remain in the shared history. | [Before](artifacts/founder-50-path-critique-20261103/23-before.png) · [After](artifacts/founder-50-path-critique-20261103/23-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/23-after.txt) |
| 24 | Answer → linked goal → Return to answer | S · completed: The linked goal opens in Home context and Return to answer restores the answer. | [Before](artifacts/founder-50-path-critique-20261103/24-before.png) · [After](artifacts/founder-50-path-critique-20261103/24-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/24-after.txt) |
| 25 | Work inbox → waiting task → supply missing input → completed result | S · completed: A one-line reply moves the simulated task from waiting to completed. | [Before](artifacts/founder-50-path-critique-20261103/25-before.png) · [After](artifacts/founder-50-path-critique-20261103/25-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/25-after.txt) |
| 26 | Completed work → refresh files → open output → activity receipt | S · completed: The completed result is reachable under Activity and source receipts → View confirmed result. | [Before](artifacts/founder-50-path-critique-20261103/26-before.png) · [After](artifacts/founder-50-path-critique-20261103/26-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/26-after.txt) |
| 27 | Work requests → delivered request → evidence → accept delivery | S · completed: Three explicit checks and an acceptance note record the exact synthetic delivery as accepted; the actor and note are visible. | [Before](artifacts/founder-50-path-critique-20261103/27-before.png) · [After](artifacts/founder-50-path-critique-20261103/27-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/27-after.txt) |
| 28 | New work request → capability → delivery terms → create | S · completed: A request can be created from an evidenced capability with quantity, unit, destination, specification and acceptance criteria. | [Before](artifacts/founder-50-path-critique-20261103/28-before.png) · [After](artifacts/founder-50-path-critique-20261103/28-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/28-after.txt) |
| 29 | Existing request → revise scope → save revision | S · completed: The edited terms remain in the existing request and its revision increments to 2. | [Before](artifacts/founder-50-path-critique-20261103/29-before.png) · [After](artifacts/founder-50-path-critique-20261103/29-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/29-after.txt) |
| 30 | Add information to a work request → save a human report | S · completed: Saving attributed information increments the request revision, while retaining the filled form. | [Before](artifacts/founder-50-path-critique-20261103/30-before.png) · [After](artifacts/founder-50-path-critique-20261103/30-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/30-after.txt) |
| 31 | Request withdrawal → cancellation reason → recorded cancellation | S · completed: The request changes to cancelled and shows the supplied reason; active action controls disappear. | [Before](artifacts/founder-50-path-critique-20261103/31-before.png) · [After](artifacts/founder-50-path-critique-20261103/31-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/31-after.txt) |
| 32 | Work → available tools → teaching → measured improvements | S · completed: Teach Fyralis opens Ask, whose visible scope says your company even though a work item is selected. Other advanced panels expose an installed comparison identifier and an Arguments JSON field. | [Before](artifacts/founder-50-path-critique-20261103/32-before.png) · [After](artifacts/founder-50-path-critique-20261103/32-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/32-after.txt) |
| 33 | Phone Home → goal blocker → review → return | S · completed: Phone navigation brings the goal’s decision into view and opens the decision sheet; Close and Back return to Home. | [Before](artifacts/founder-50-path-critique-20261103/33-before.png) · [After](artifacts/founder-50-path-critique-20261103/33-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/33-after.txt) |
| 34 | Phone More → company updates → close → original page | S · completed: More reveals Company updates and Sign out; closing the updates workspace returns to Home. | [Before](artifacts/founder-50-path-critique-20261103/34-before.png) · [After](artifacts/founder-50-path-critique-20261103/34-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/34-after.txt) |
| 35 | Phone contextual Ask → multiline drafting → fold → resume | S · completed: The multiline draft survives folding and resumes in the same composer, although the folded bar gives no indication that writing is waiting. | [Before](artifacts/founder-50-path-critique-20261103/35-before.png) · [After](artifacts/founder-50-path-critique-20261103/35-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/35-after.txt) |
| 36 | Submit Ask → browse during response → return to completed answer | S · completed: Browsing to the goal catalog during a response exposes Return to answer; the completed answer can be reopened. | [Before](artifacts/founder-50-path-critique-20261103/36-before.png) · [After](artifacts/founder-50-path-critique-20261103/36-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/36-after.txt) |
| 37 | Follow-up accepted but response lost → recover saved answer | S · completed: The injected second response is lost after acceptance; the UI recovers the saved answer and offers Return to answer without requiring resubmission. | [Before](artifacts/founder-50-path-critique-20261103/37-before.png) · [After](artifacts/founder-50-path-critique-20261103/37-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/37-after.txt) |
| 38 | Keyboard shortcut → compose → Escape → reopen | S · completed: Cmd+K focuses the composer; typing and Escape fold it; Cmd+K restores the typed draft. | [Before](artifacts/founder-50-path-critique-20261103/38-before.png) · [After](artifacts/founder-50-path-critique-20261103/38-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/38-after.txt) |
| 39 | Read-only founder → attention goal → blocked action → recovery | S · completed: The saved-view banner explains changes are unavailable; a decision can be reviewed but both choices are disabled. | [Before](artifacts/founder-50-path-critique-20261103/39-before.png) · [After](artifacts/founder-50-path-critique-20261103/39-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/39-after.txt) |
| 40 | Empty Home → discover how to begin → goal capture | S · completed: Empty Home directs me to find a company goal; the empty catalog has Add goal and the goal editor opens. | [Before](artifacts/founder-50-path-critique-20261103/40-before.png) · [After](artifacts/founder-50-path-critique-20261103/40-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/40-after.txt) |
| 41 | Large catalog → status filter → search → goal → retained results | S · completed: Search resolves goal 999 beyond the first loaded page, opens it, and retains the search on return. | [Before](artifacts/founder-50-path-critique-20261103/41-before.png) · [After](artifacts/founder-50-path-critique-20261103/41-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/41-after.txt) |
| 42 | Disconnected personal Home → saved context → retry connections | S · completed-fallback: Home separates unavailable personal connections from saved company context, but the retry returns the same state. | [Before](artifacts/founder-50-path-critique-20261103/42-before.png) · [After](artifacts/founder-50-path-critique-20261103/42-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/42-after.txt) |
| 43 | Unassessed goal → independently issued decision → return | S · completed: The unassessed goal avoids invented checks; an independently issued decision can still be opened and read. No new choice was committed in this scene. | [Before](artifacts/founder-50-path-critique-20261103/43-before.png) · [After](artifacts/founder-50-path-critique-20261103/43-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/43-after.txt) |
| 44 | Catalog preview → completed goal → completion evidence | S · completed: Preview summarizes the achieved pipeline measure; detail clearly says all saved checks are met and reveals those checks on demand. | [Before](artifacts/founder-50-path-critique-20261103/44-before.png) · [After](artifacts/founder-50-path-critique-20261103/44-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/44-after.txt) |
| 45 | Optional next steps → recommendation → details → action | S · completed: The suggestion reveals a review, a shareable-message option, and an adoption confirmation that explicitly says work is not carried out. Cancel preserves the existing state. | [Before](artifacts/founder-50-path-critique-20261103/45-before.png) · [After](artifacts/founder-50-path-critique-20261103/45-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/45-after.txt) |
| 46 | Saved company Home → personal relevance explanation → catalog | R · completed: The real saved company is identified as Alpen Labs, but Home says personal goal connections have not been established and falls back to company browsing. | [Before](artifacts/founder-50-path-critique-20261103/46-before.png) · [After](artifacts/founder-50-path-critique-20261103/46-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/46-after.txt) |
| 47 | Real company catalog → search a business outcome → goal overview | R · completed: Searching funding opens the saved financing goal, with three explicitly unconfirmed checks and no invented request for the founder. | [Before](artifacts/founder-50-path-critique-20261103/47-before.png) · [After](artifacts/founder-50-path-critique-20261103/47-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/47-after.txt) |
| 48 | Real uncertain check → evidence → exact original → return | R · completed: The uncertain mainnet check opens an authorized screening-call transcript; the passage supports a reported launch and Series A pursuit. Close returns to the check. | [Before](artifacts/founder-50-path-critique-20261103/48-before.png) · [After](artifacts/founder-50-path-critique-20261103/48-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/48-after.txt) |
| 49 | Real company updates → filter → changed record → source | R · completed: The real updates feed opens saved operational records and their authorized original Slack messages. | [Before](artifacts/founder-50-path-critique-20261103/49-before.png) · [After](artifacts/founder-50-path-critique-20261103/49-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/49-after.txt) |
| 50 | Pending Ask → Stop this reply → observe outcome | S · attempted-fixture-boundary: Stop this reply was clicked while pending; the synthetic reply ultimately arrived. The preview cancellation endpoint returned unsupported 501, so actual cancellation reliability remains unqualified. | [Before](artifacts/founder-50-path-critique-20261103/50-before.png) · [After](artifacts/founder-50-path-critique-20261103/50-after.png) · [Outcome](artifacts/founder-50-path-critique-20261103/50-after.txt) |
