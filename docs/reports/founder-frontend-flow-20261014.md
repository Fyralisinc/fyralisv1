# Founder frontend flow — 2026-10-14

## Outcome

Refined the existing frontend around a continuous goal → position → next move → evidence → return
flow. The real Alpen read-only preview remains at http://127.0.0.1:5176/. No real-company content
was authored, no model was invoked and no company write/worker/pause change was made. Preview
identity remains the existing qualification principal with Simanta selected; this is not proof of
Simanta-specific production entitlements.

## Founder perspective and observed gaps

The founder needs to regain orientation quickly: which outcome matters, what changed, whether
intervention is needed, and whether the evidence merits trust. The old experience imposed work at
all four steps. Personal Home had only a retry button; company exploration scattered 40 goals over
12 coordinates and highlighted 39; a goal repeated missing information in four panels. During a
saved read it could prematurely claim that nothing had been assessed. Sources led with internal
metadata and modal keyboard handling could dismiss both a source and its parent.

The company catalog also changes card positions when each newly loaded page is re-sorted by date.
The refined view preserves server catalog order as pages append. Company record order is explicitly
separate from the personal view's saved priority order. No priority is inferred in React.

## Delivered behavior and affected paths

| Requirement | Changed boundary | Executed evidence |
| --- | --- | --- |
| Find a goal without learning another workspace | App → existing GoalHome cards; remove spatial rendering and pan/wheel controls | Actual Alpen company entry, incremental cards, roadmap search and opening |
| Recover from missing personalization | PersonalGoalHome → Company goals | Actual unprepared personal view → Explore company goals |
| Keep place and context | Mounted card view; selected Goal focus; shared dialog focus | Actual roadmap → original source → Escape returns to source trigger → Back restores search and card focus |
| Distinguish loading from missing data | GoalBrief loading/error/saved/absent branches | Actual loading displays a pending assessment read; completed missing view states absence once and offers original sources |
| Put useful intervention near position | GoalBrief renders next move before completion detail; decision reading is independent of Next freshness | Existing Atlas controlled fixture shows stale position then actionable decision; Review decision opens existing decision workspace |
| Inspect evidence without losing the parent | Source/finding/personal/Ask/Decision/utility focus handling | Controlled finding → source → Escape retains finding and focuses source button; mobile Ask focuses input and Escape returns to trigger |
| Recover from search and use existing assessments | GoalHome text and saved-assessment/pinned filters | Controlled empty search → show all → assessment filter yields three saved assessment cards |
| Read and operate on a narrow screen | Scoped card/brief/header styles and mobile Ask | Final controlled 390 px view: document width and scroll width both390; all three zoom controls visible |

Assessment generation controls are secondary disclosures. Goal titles remain bounded excerpts or
saved brief titles. Full original outcomes, source passages, historical dates and stale labels stay
available. Source metadata moves below the passage into a disclosure. Drafts from stale Next cannot
be prepared; viewing an existing decision does not itself commit it.

## Qualification

- Strict TypeScript and Vite production build pass on the changed runtime. Scoped formatting and
  whitespace checks pass. Existing fixture assessment IDs were aligned with its already-saved
  assessment records after the browser filter exposed their omission.
- Updated scoped regression assertions cover loading→saved, absent assessment→source, decision
  access without Next, personal fallback→company, search/zoom/focus return, and nested source Escape.
- Vitest default worker run stalled before reporting tests and was interrupted. One bounded
  thread-worker run also produced no completed tests within45seconds. Component assertions remain
  **unverified**; no unrelated infrastructure repair or backend suites were attempted.
- The development server also stalled rendering its dependency bundle. Controlled browser checks
  used the existing static esbuild fallback. An initial production static bundle omitted automatic
  JSX compilation and showed a blank page; rebuilding with JSX automatic corrected it. The final
  production build and rendered real-data page pass.
- Browser checks use actual read-only Alpen reads for browsing/missing assessment/source return;
  populated decision and layered finding behavior uses the existing explicitly labeled Rook
  fixture. These prove UI behavior, not new model understanding or production operation.

## Lifecycle

Removed now: fixed spatial slots/hash placement, panning, wheel zoom, spatial Attention-only filter,
permanent Waiting rail/collapse state, obsolete renderer styles and corresponding obsolete assertions.
Modified: App, GoalHome, GoalBrief, PersonalGoalHome, UI state, scoped styles, affected tests and three
fixture assessment identifiers. Added: one shared focus hook and this plan/report/proof set.

API producers, decoding, authorized reads, canonical staging/publication/recovery, schemas,
migrations, configuration and budgets are unchanged. Goal IDs, saved personal ranking, pin/Ask/
Decision commands, Goal history, sources and historical proof artifacts are preserved. The personal
expanded dialog still provides its saved relationship/priority explanation; it is not a new writer.
No temporary compatibility path was introduced.

## Remaining gaps revealed by use

1. Most real company cards still lack saved status and useful Next. Personal priorities remain
   unavailable. The founder still has to sift through granular implementation pursuits alongside
   company outcomes; the UI must eventually consume the core's relevant prioritized goals.
2. Company reads arrive slowly in20-record pages. Search is explicitly limited to loaded records
   until pagination completes. This pass does not establish acceptable full-company latency.
3. Personal and company detail still have different information structures. Current browsing
   state is retained during the session but is not encoded as a shareable Goal URL/browser history.
4. Read-only preview generation/commitment requests remain unavailable through existing host policy.
   No inference or commitment was triggered during this audit.
5. Automated component assertions, full accessibility qualification, semantic quality and deployed
   operation remain unproved. These are limitations, not a claim of frontend completion.

## Records

Updated current.md and journey.md with this frontend position, appended a navigation decision, and
appended the current frontend plan's supersession note. No TODO deferral was agreed. No separate
learning entry was needed: the existing founder/source and mechanical-versus-semantic lessons apply,
with their frontend regressions now represented in scoped assertions and browser checks.

## Full interaction and founder-empathy audit — 2026-10-14

### Scope and judgment

The user asks to go through every possible interaction and evaluate how the product makes a
context-overloaded founder feel. This pass exercises the available interaction families, checks
their alternative/empty/recovery states where existing data permits, and inventories the remaining
branches in source. It does not exercise every Goal record, network failure permutation or actual
production entitlement. Emotional effects below are expert-review hypotheses grounded in observed
behavior, not findings from interviews or a user study.

**The current product is easier to browse than before, but still asks the founder to be its
analyst and project manager.** It provides records and investigation tools more reliably than it
provides orientation, a justified intervention and a dependable handoff. The founder's work ends
when responsibility is clear and the next expected update is known; our interactions mostly end
when a record is opened or changed.

Actual Alpen browsing used the existing read-only preview on port 5176, with the qualification
principal and Simanta selected. Actions used the existing clearly labeled fictional Rook fixture
in a temporary static bundle on port 5177. No new company facts, personal relationships or mock
recommendations were invented. No actual message, company write, model call, assessment job,
allowance change or paused-run resumption occurred. A benign test string was copied while checking
the draft control; it was not sent. Fixture tabs were closed and their server stopped after use;
the actual Alpen tab remains at Your goals. This audit changes documentation only.

### Interaction coverage

L = actual Alpen saved reads; D = existing fictional fixture; S = source review only.

| Interaction family | Executed path or inspected branch | Result for the founder |
| --- | --- | --- |
| Entry and session | L: session loading → personal Home. D: unavailable session → Retry; failed Sign out. S: secret entry, rejected secret and 401 reset. | Loading and failure have explicit language. Preview login is operator-oriented; a real founder sign-in experience is not established by this audit. |
| Personal Home | L: incomplete connections → Explore company goals; return to Your goals. S: Check again, populated saved priorities, relevance explanation and relationship sources. | Honest incompleteness, but the main promise is unavailable and the founder must now search. Populated personalization could not be browser-tested with the existing records/fixture. |
| Company discovery | L: incremental pages, search for audit, unmatched search and Show all recovery, assessment filter, empty pinned filter, Show more 8→16. D: grouped/all, descendant expansion. | Cards are legible; recovering from a search is straightforward. Catalog order and loaded-only search cannot tell this founder what matters most. |
| Card zoom | L: 80%, 140%, reset 100%, disabled limits. D: 120% reveals sources, changes and findings. | Controls work; important discovery is unexpectedly coupled to visual zoom. A founder may never discover those capabilities at default size. |
| Open and return | L: funding and audit goals, pending→absent/saved, full-goal disclosure, Back retaining filter/search. D: root→supporting goal→Atlas, reload while focused. | Session return preserves place. Related-goal exploration lacks a clear breadcrumb; reload loses the selected goal and browsing state. URL does not identify a goal. |
| Goal position | L: unknown funding position; one saved audit assessment and its age. D: stale Atlas assessment. S: error/retry, closed/superseded and connected-State branches. | Position-first structure helps. “Current” stored versions and older source knowledge need clearer separation. Unknown is not proof of blockage or safety. |
| Completion conditions and blockers | L: audit conditions and unresolved verification. D: stale conditions → Why this status → source; blocker evidence. | Conditions explain what remains. No direct, named, contextual intervention follows from the blocker. |
| Sources and layered navigation | L/D: original source, metadata, close/Escape; D: finding→source→Escape preserves finding and restores source-trigger focus. S: access/error branch. | This is a strong trust-building interaction. Long passages still require the founder to locate the part supporting the claim. |
| History and goal record | L: funding trajectory expanded and measured. D: baseline/current State, work evolution and its sources, latest related update, dates/standing/capabilities. S: version-history and outcome-contract branches. | The secondary layout is available, but raw history can overwhelm the entire investigation. Internal terms such as State, Gap and Next add interpretation work. |
| Recommendation and draft | L: saved audit recommendation → Prepare draft → edit benign test text → Copy → close. D: stale proposal and secondary Open question → Cancel/Confirm; update assessment control. S: goal/action recommendation variants and generation failure states. | A generic reconciliation assignment is not a ready-to-send unblock. The primary and secondary stale-action affordances disagree; backend acceptance was not tested. |
| Waiting list | L: zero → empty message. D: positive list → Open → decision. S: loading/error. | Entry is direct, but “Nothing needs your input right now” overstates what incomplete coverage can establish. |
| Decision | D: both options inspected; choose → Cancel; choose → Confirm; Waiting count falls. | Confirmation truthfully limits the effect to recording. Afterward there is no handoff receipt or clear next expected update. |
| Pinning | D: Ask propose pin → Confirm; direct Pin changes to Unpin; Back→Pinned finds Atlas. L: empty pinned recovery. S: mutation error. | Saving a goal works. Direct pin is buried in secondary detail; Ask adds a proposal/confirmation journey to a simple reversible action. |
| Routes | L: empty list. D: inspect → Accept → Cancel; Reject → Confirm; after fixture reload Accept → Confirm shows ACCEPTED. | The control records a route's status; it does not provide the comparison promised by “Choose route.” |
| Delegation | L: empty authority list. D: accept/revoke confirmations and resulting states. S: error branches. | “Delegate” opens authority administration, not a way to hand this work to someone. The fixture's identifier-based person label makes the mismatch worse. |
| Notifications | L: growing badge and 515 rendered records at one observation; read contents without marking company records. D: Mark read → READ and count 0. S: empty/error branches. | The user can clear a badge, but cannot directly open the affected goal from this list. Large historical summaries become an unbounded reading obligation. |
| Ask | L: keyboard/mobile open and close only. D: supported and unsupported question, citations, follow-up, attention list→goal, focus navigation→Open Goal, pin proposal, “What changed?” response. S: refresh-Next proposal and request failure. | The unsupported fixture question fails honestly. “What changed?” renders a summary/date without an investigation link; shortcuts emphasize operating the tool more than relieving founder uncertainty. No live-answer quality claim follows. |
| Connected findings | D: multi-source finding, evidence timeline, caveat/test/counterfactual, source nesting, Challenge this view. | This most clearly demonstrates the intended synthesis experience, but is illustrative. Challenge opens Ask and goal focus together; observed focus lands on the goal rather than the input. |
| Keyboard and narrow layout | L/D: ⌘K, Tab navigation, Escape nesting, source return; live mobile Ask focus/return. L: measured 491 px viewport, no horizontal overflow. | Common source navigation is sound. Cancel/commit in several dialogs leaves focus on the page body. A 390 px override did not take effect in this pass, so 390 px is not newly qualified here. |

Unexecuted production branches remain explicit: successful real login/logout, populated personal
priority/relevance, real assessment generation/recovery, real commitment persistence, action/child
goal Next variants, every access/network failure and full assistive-technology qualification. Source
inspection establishes available controls and wiring, not successful operation of those branches.
No application tests/build were rerun for this documentation-only audit. The temporary existing
fixture bundle rendered successfully; it is not production qualification.

### Highest-impact findings

#### 1. The first screen cannot answer “Am I missing something important?”

Simanta sees “Your goal connections are incomplete” under a promise of priorities, progress and
next moves. Exploring company records is a useful escape hatch, but it transfers discovery back
to him. The completed catalog displayed 1,516 recorded goals; that is not a count of 1,516 active
strategic goals. Most visible records have no assessment; the assessment filter yields one goal.
Company record order is correctly labeled, but is not a substitute for relevance and priority.

Likely feeling: **“The system has collected more work for me to understand.”** The remedy must
consume source-supported relevance, priority and saved assessment coverage. Manually linking
Simanta or inventing a browser-side ranking would conceal the core gap the user already rejected.

At the same time, Waiting 0 says “Nothing needs your input right now.” With incomplete personal
connections, this is not a supported company-wide all-clear. Show the scope of verified waiting
requests simply, and distinguish missing knowledge from a verified absence of requests. Do not
turn that uncertainty into another alarming badge.

#### 2. Seeking understanding can make overload dramatically worse

Opening the real funding goal's trajectory rendered 1,132,317 characters, approximately 169,499
whitespace-delimited words, with seven source buttons. The content spans many company subjects;
it is not a concise explanation of movement toward that funding goal. This is an observed UI
payload, not a semantic adjudication of every included statement.

Likely feeling: **“I asked for clarity and got a book I must interpret.”** Collapsing it by default
helps the first screen but does not fix the investigation. The goal needs a short, dated account
of relevant change, its supported implication and any uncertainty, with exact evidence available
on demand. Goal-scoped relevance must be verified at the projection boundary; truncation alone
would merely make an incoherent account shorter.

#### 3. Notifications create obligation without a useful next step

The unread badge grew as catalog pages loaded. At one observation 515 articles were rendered;
many read as long desired-state records. Their available action is Mark read, without a direct
goal-opening action. The interface does not sufficiently distinguish newly important change,
historical ingestion and something requiring this person's involvement.

Likely feeling: **“I am already hundreds of items behind.”** A growing unread count is not a
founder command center. Present meaningful changes in the context of the affected goal and why
the founder should care. Group repeated evidence of the same issue, explain the consequence and
provide a relevant next step. Marking a notification read must never stand in for resolving work.

#### 4. “Your next move” can assign the CEO another investigation

The real audit brief asks the user to reconcile report epics, fixes, accepted risk, auditor review
and publication status before choosing work. Prepare draft largely reproduces the recommendation,
rationale and intended effect. It has no verified recipient or specific small request. The goal
also presents verification gaps without showing an actionable person-to-person handoff.

Likely feeling: **“I now own the coordination work too.”** Relevant to the founder does not mean
the founder should execute every task. A brief should make clear whether their unique decision is
needed, whether a small optional intervention could help, or whether the team already owns the
next step. Use actual evidence for the person, blocker and urgency; missing ownership must remain
visible rather than being silently assigned to the CEO.

“Delegate” currently manages existing authority grants. “Choose route” opens existing route status
records without a useful comparison of consequences. These names promise more immediate help
than the interactions provide. There is no nudge/assignment/delivery/follow-up journey in the
inspected frontend. Sending a useful nudge would require a verified recipient, the exact question,
recent contact/context, human review, truthful delivery status and a real follow-up mechanism.
This audit does not create or send one.

#### 5. Recording a decision does not let the founder put it down

In the fixture, confirming a decision closes the workspace and reduces Waiting 1→0. Confirmation
correctly says it does not notify a team or execute the work. After commitment the goal still
presents its previous stale position/question; there is no prominent receipt saying what was
recorded, who must act, whether anyone was notified or what to expect next.

Likely feeling: **“Did that work, and am I now responsible for chasing it?”** A saved choice needs
a visible, truthful receipt. Distinguish decision recorded, communication delivered and work
advanced. When delivery or follow-up is unavailable, say so clearly and provide the next concrete
step. Do not claim that Fyralis is watching for a reply until that mechanism actually exists.

The same missing conclusion affects route acceptance, pin proposals and other commits. Direct pin
at least visibly changes to Unpin; accepted routes visibly change status. Those mechanics are
useful, but do not constitute work completion or company understanding.

#### 6. Smaller inconsistencies make trust harder to maintain

- In stale Atlas, the main Prepare draft is disabled while the secondary Open question remains
  enabled for a Next described as “current for earlier assessment.” This is an observed frontend
  consistency gap. It does not prove that stale acceptance can bypass backend admission.
- A recently saved assessment can describe much older source knowledge. The live audit position
  itself mentions the earlier date, but “Current Gap” and processing dates can still imply greater
  present-day certainty than the evidence warrants.
- A parent card can expose a decision on supporting work while its opened parent brief does not
  surface that same decision. App filters brief waiting items by the exact goal. The useful
  connection should survive the card→detail boundary.
- Goals have no durable URL/history. Browser reload drops the current investigation. This was
  reproduced in the fixture and is explained by the shared ephemeral UI state; it is not evidence
  that real saved decisions are lost.
- Some Cancel/Confirm paths lose keyboard focus to the page body. Challenge this view can focus
  the underlying goal rather than the question. These add disorientation at moments of uncertainty.
- At default card zoom, source/change/finding entry points are hidden. Zoom should control density;
  understanding should not depend on discovering a magnification threshold.

### What is already helping

Preserve the simple goal cards and familiar words, the position→next move→conditions order,
explicit stale/unknown states, sources next to supported claims, disclosure of original records,
search recovery, retained in-session browse state and correctly layered source Escape/focus.
The illustrative connected finding demonstrates a valuable direction: disparate evidence becomes
a testable explanation with contrary evidence and practical consequences. It does not prove that
the live system produces those insights. Stronger founder value should build on these elements.

### The simplest target experience

Keep **goals** as the organizing unit. No new goal-versus-outcome taxonomy or large dashboard is
needed. The founder should be able to complete this short loop:

1. **Orient:** see a small, prioritized set of relevant goals, with the reason for attention and a
   plain explanation of coverage. Important unseen/unknown work must not be silently excluded.
2. **Understand:** open a goal and read one concise dated position: progress, what changed and
   what is preventing completion. Reveal deeper work/evidence only as needed.
3. **Choose involvement:** see the specific decision only they can make, a useful optional unblock,
   or who already owns the next step. Explain why an intervention would help and what remains
   uncertain. Do not present every company gap as their personal task.
4. **Act:** review a concrete decision or a contextual draft addressed to the verified person.
   Clearly separate preparing, recording and sending. Keep evidence adjacent and controls honest.
5. **Put it down:** receive a truthful summary of what happened, who owns the next step and when
   another update is expected. On return, show meaningful changes since the last review rather
   than asking them to reconstruct the entire context.

The emotional target is **grounded confidence and permission to focus**: “I understand what
matters, I know where I can help, and I know what is already being handled.” Avoid productivity
scores, unread-count pressure, fabricated reassurance and promises of monitoring without follow-up.
Empathy is appropriate responsibility and dependable closure, not softer copy around missing data.

Suggested order, not implemented or newly authorized: first make coverage and action claims
truthful; bound and scope goal history and notifications; carry the same intervention through
card→detail→decision; add a clear commitment receipt; preserve goal location; then deliver the
evidence-backed handoff/nudge/follow-up experience with its required backend capabilities. Core
relevance and assessment completeness remain prerequisites for the intended personal command
center, not something for the frontend to counterfeit.

### Requirement → affected paths → proof → gaps

- **Requirement:** the founder can understand relevant goal progress, make a justified intervention
  and stop holding the follow-up in their head.
- **Affected paths inventoried:** session; personal/company projections; pagination, ranking and
  assessment reads; GoalHome, GoalBrief and GoalConnections; source/history; Ask; Waiting/Decision;
  pin, route and authority transitions; notifications; dialog focus; ephemeral navigation. Existing
  commands remain the write boundaries. No producer, transport, authorization, schema, migration,
  publication/recovery, configuration, budget or runtime contract is changed by this audit.
- **Executed proof:** saved Alpen browsing and measurement, existing fixture interaction/confirmation
  paths, isolated unavailable-session/sign-out failure, keyboard/narrow-view inspection and source
  inventory as itemized above. No claim of successful real commitment, model quality or production
  readiness follows from those checks.
- **Remaining gaps:** personal relevance/ranking and widespread saved assessments; concise
  goal-relevant history; meaningful notifications; named, justified interventions; genuine
  delivery/handoff/follow-up; durable navigation; consistent stale-action affordances; the unexecuted
  branches listed in coverage. These are findings and proposals, not delivered fixes.

Lifecycle for this pass: append this audit and update current/journey; add no application code,
contracts, dependencies, schemas or tests; retire no runtime path; preserve all company records,
receipts, prior qualification and human holds. No decision or postponement is agreed, so decisions
and TODO need no status change. No new learnings entry is needed: existing source-versus-inference
and UI-versus-semantic-proof lessons apply. Temporary fixture server/tabs are removed; its local
static files remain under `/tmp/fyralis-ux-empathy-audit-20261014` as an inspection artifact.

## Implement the founder interaction fixes — 2026-10-14

The user authorizes fixing the audit findings. This changes the existing frontend and its read
wiring, not the company's saved facts. The production bundle is served by the existing real Alpen
preview at port 5176. Existing company data, qualification principal, command authority, model
allowances and human holds are preserved. No real company mutation, message or model call occurs.

### Requirement → affected paths → executed proof

| Requirement | Implementation and boundary | Executed proof |
| --- | --- | --- |
| Seeking context should reduce overload | Retire object-wide trajectory rendering, `useFocusContext` and the web client's full-context method. Goal detail reads only the saved brief and uses its explicit conditions/connections plus authorized sources. Remove duplicate conditions, work and Next panels; keep work evolution beside the main work summary. | Real funding detail renders about 150 words with secondary records open; the 1.13-million-character State text is absent. Source scan finds no remaining browser full-context producer/consumer or trajectory renderer. Strict type/build pass. Full backend context remains available to other consumers. |
| See the known position immediately | Main position and cards show established assessed-condition counts without presenting them as overall percentage completion. Show the latest goal-source date separately from assessment processing date; use saved brief title during pending focus when a matching authorized card is already available. | Actual audit shows one of six assessed conditions established, five needing verification, assessment dated October 13 and latest goal source September 15. Unknown conditions stay distinct from verified blockers. |
| Show useful known work without inventing personal priorities | Incomplete personal Home can expose recorded decision requests, server pins and up to three available company assessments. It retains an explicit incomplete-personal-view explanation; loading/error are not interpreted as an empty responsibility set. | Actual personal incomplete state and company saved assessment reads; existing fixture parent/decision checks. Populated source-supported personal ranking remains unavailable in Alpen and is not claimed fixed. |
| Keep the same intervention from card to detail | `goalDecisions` uses the same recorded goal family for GoalHome and App→GoalBrief. Pin and parent navigation are directly above the brief. | Existing fictional company goal card→parent brief→supporting Atlas decision works, even without a parent assessment. No new relevance link is inferred. |
| Let the founder review and record a choice, then understand its effect | Decision receipt uses the committed response's question, chosen option and related goals; it receives focus and offers a handoff draft to copy or related goal to open. Route/authority transitions also acknowledge their actual record change. | Fictional decision→Cancel returns focus→reopen→Confirm closes the dialog, reduces recorded requests and focuses a visible receipt. Recording is explicitly separate from team notification/work completion. No real backend commitment was executed. |
| Provide a concrete way to check on a blocker | GoalFollowUp drafts a dated question from an actual unresolved condition. Recipient is user-chosen, never inferred. Per-condition edits survive switching conditions and changing the recipient. Copying gives an explicit unsent receipt. | Controlled fictional form: copy disabled without recipient; choose recipient, edit, switch conditions and return recovers the edit; Copy succeeds with benign verification text. Same component consumes real audit conditions. No delivery or reply tracking is claimed. |
| Apply freshness consistently | Suggested-step review/commit requires current, matched goal and assessment versions and completed current Next. Move adoption into the main brief. Stale secondary refresh and Ask refresh shortcut are disabled/absent. Existing independent decision review remains available. | Stale Atlas can still open its authorized decision while suggestion/refresh controls are unavailable. Controlled current-assessment variant of the existing fictional fixture goes Cancel→correct→Confirm through the actual acceptance hook/cache and focuses its inquiry receipt. This is UI/hook proof, not real backend admission or model quality. |
| Updates should be finite and actionable | Replace unread counter and raw feed with Company updates: groups by goal, latest entry within a group, eight groups initially, Show more, bounded source text and Open goal. Preserve server order while pages append, preventing targets from moving during loading. Mark latest read retains its precise scope. | Real Alpen updates render eight articles, with bounded excerpts and direct navigation controls rather than hundreds of full summaries. Existing fixture mark-read behavior is retained. Initial review found date-sorting moved click targets during paging; final ordering removes that re-sort. |
| Do not lose the investigation | Goal/view navigation uses URL-backed Zustand actions and native popstate. Search/filter use replaceState, preserving fixture and unrelated query parameters. No private company state is persisted in local storage. | Existing fixture native Back restores Atlas search and card focus; goal reload keeps selection. Actual Alpen funding/audit URLs preserve goal IDs and assessment filter, and reload completes the saved read. |
| Keep controls discoverable and accurately named | Source/change/finding controls exist at default zoom. Choose route/Delegate become Route records/Authority records. Decisions 0 is described as no recorded requests in this view, not a company-wide all-clear. Ask no longer steals focus from its question when opened with a goal. | Default 100% fixture card→connected finding→Challenge focuses Ask input. Cancel returns to the available choice. Real zero-decision entry uses scoped language. No new record-administration behavior or permission grant is introduced. |

### Qualification and corrections

- Final strict TypeScript and Vite production build pass. Scoped format/whitespace checks pass.
  The exact production JS/CSS are copied atomically into the existing preview's supported
  `/main.js` and `/main.css` paths; original preview files are retained in
  `/tmp/fyralis-founder-preview-before-20261014`.
- Added/updated regressions cover parent decisions, receipts, current positive adoption and stale
  rejection, edited follow-up recovery, grouped/bounded updates, URL restoration and brief-only
  API reads. Two bounded Vitest attempts (fork and thread workers) report no completed assertions
  and are terminated. Those automated interaction gates remain **unverified**; no unrelated test
  infrastructure repair or backend suite is undertaken.
- Browser actions use the existing fictional fixture. A temporary, clearly labeled component
  control changes only the fixture assessment's freshness to exercise current-step acceptance
  through the real hook and query cache. Its first bundle lacked JSX runtime resolution, then
  loaded two QueryClient contexts; explicit matching package resolution corrects both without
  changing product dependencies. It is not real-company evidence or an extra product mode.
- Browser use exposes fixture polling resetting an accepted step after 30 seconds and notification
  read resetting pins. Stop immutable-fixture polling and preserve current fixture cache state
  when marking read/accepting a step; real polling/invalidation is preserved. This improves the
  existing interactive fixture, not canonical persistence or production reliability.
- A utility acknowledgement initially failed TypeScript narrowing; simplify each existing
  scenario/delegation callback to its actual branch before the final successful type/build gate.
- The requested 390 px viewport override did not affect the in-app browser; this pass observes
  1280 px and does not claim 390 px qualification. Temporary override is reset. Narrow layout remains
  a specific unverified gate for these final changes; historical checks are not transferred.

### Cleanup, records and remaining limits

Added GoalFollowUp, GoalUpdates and targeted journey regression coverage. Modified existing
App/GoalBrief/GoalHome/PersonalGoalHome, goal-family matching, UI navigation, web API hooks/client,
affected styles and assertions. Removed now: raw company-State progress presentation and fetch
hook/client method, its renderer styles, duplicate Next/condition/work panels, unbounded
notifications/unread pressure and misleading administrative action labels. The temporary bounded
object-record component was removed after investigation showed it retained the underlying read
problem. No compatibility flag, second frontend, dependency, backend schema or migration is added.

Preserved: server relevance/ranking and canonical Goal/Gap/Next semantics, sources, original goal
text and history, backend full-context API/model/fixtures for other consumers, accepted-command
authority and receipts, model budgets, existing paused runs and prior proof. Global source search
finds no active browser use of the retired full-context path or old labels. Temporary action-test
tabs/server are cleaned up after verification; local controls/build files remain under `/tmp` as
inspection artifacts. The real preview remains open on its saved audit goal.

This is a functioning frontend improvement, not completion of the whole product promise.
Simanta's source-supported personal goal links/ranking and widespread goal assessments are still
absent. The frontend does not replace them with hardcoded people or synthetic priorities. Reliable
named ownership, message delivery and durable follow-up expectations are also not provided by the
current data/contracts; drafts ask for those facts and never claim monitoring or delivery. The
underlying audit recommendation remains a broad reconciliation task; changing its semantic quality
requires the separately qualified core, not rephrasing it into an invented commitment in React.

Catalog pagination and complete-search latency remain unqualified; this pass removes the unrelated
history read but does not change the existing 20-record pagination contract. The final production
view is captured at `/tmp/fyralis-founder-ux-proof-20261014/alpen-goal.jpg`. Controlled current-step
acceptance remains visible after the previous 30-second reset interval with immutable fixture
polling removed. No such fixture observation proves durable production persistence.

Updated current, journey, the relevant plan, navigation/presentation decision, reusable lesson and
web README. Existing TODO holds remain unchanged; no new postponement or model allowance was agreed.


## Keep digging: continuity under ordinary interruptions — 2026-10-14

Requirement: a founder can interrupt an investigation, return without reconstructing it, and still
act on an independently recorded decision while another read is slow. New observations/source
inventory: GoalFollowUp and recommendation text lived only in unmounted components; company pages
were published over a complete previous snapshot; company pagination ignored query cancellation;
GoalBrief's assessment pending/error return hid Waiting actions; Ask results covered subsequent
main views and used the newly selected goal as their context label. A directly opened goal could
be absent from an initial catalog prefix when returning to an assessed filter.

### Smallest affected paths and cleanup

- Add GoalDraftProvider/useGoalDraft inside authenticated App lifetime. Both existing draft editors
  use keys containing Goal ID/version, assessment ID and, for a recommendation, saved run ID.
  Retire their disposable per-component text state. Preserve drafts across ordinary navigation;
  clear them on reload/authenticated app unmount and do not silently reuse them on a new basis.
  Empty messages cannot be copied as successful drafts.
- company/cards fetch → api.company → useCompany → all existing company consumers: forward query
  AbortSignal and check before publishing; initial read may stream, but a refresh keeps the prior
  snapshot until the complete replacement succeeds. Hide cached data after 401/403. Preserve the
  same frozen pagination, twenty-record batch, backend reader and command policies. Remove both
  obsolete focus-context invalidations; there is no remaining browser producer/consumer.
- Successful focus read → App's one last-opened reference → company cards: a labelled return link
  during incomplete initial pagination, only when the goal is missing from that prefix and the
  search/filter permits it. It is recent-navigation context, not membership or priority inference.
  A real-browser check caught an undefined-equals-undefined comparison clearing this reference on
  deselection; require actual focus data and add the exact full-App partial-catalog regression.
- Shared Waiting items → pending/failed/saved brief → existing decision callback: independent
  recorded decision access survives assessment errors and latency. Failed cached assessment text
  stays hidden. Recommendation review has one entry; full rationale, optional sharing and explicit
  confirmation stay inside. Historical recommendations may be read; freshness still gates copying
  the recommendation as a current proposal, adoption and generation. Acceptance receipts remain
  visible independently of the disclosure. Prioritize recorded requests if they arrive mid-review.
- Ask result resets on goal/main-view navigation; its context label follows response.goal_id.
  A new question no longer embeds the last answer in its composer. Company-update read failures
  have their own Retry rather than an empty success message; partial vs completed-refresh copy is
  based on the actual cursor.

No backend writer/schema/migration/configuration/dependency, model allowance or paused run changed.
No compatibility branch or new outcome/goal taxonomy. Preserve all source records and prior failed
receipts. New temporary controls are verification artifacts outside the repo, not product features.

### Executed proof and limits

- Strict TypeScript and production Vite build pass for the changed frontend. Scoped formatting and
  whitespace review accompany closeout.
- Existing fictional full App: edit recipient/message → leave through normal Back → reopen goal →
  recipient and exact edited message recovered. Fixture Ask → main-view navigation removes result.
- Controlled existing fictional Atlas focus: review → Open question → Cancel → retry → Confirm
  through useAcceptNext/cache yields the saved inquiry receipt and focuses it; no backend command.
- Controlled real useCompany hook: refresh announces pending with all seven prior fixture goals;
  cancel retains them; explicit retry publishes the complete replacement. A denied 403 refresh
  hides cached data; a permitted retry returns the completed view. This proves the hook mechanics
  with controlled transport, not backend authority qualification.
- Direct executable api.company check: second-page response races cancellation, only the first
  pre-cancel page publishes; a new signal permits a complete seven-goal retry. Fetch is mocked;
  the actual API client code is bundled and executed. Artifact:
  /tmp/fyralis-founder-continuity-check-20261014.ts and its .mjs result.
- Scoped Vitest attempt (client, company hook, founder journey, brief) again stalls before completed
  assertions; terminated at 45 seconds, log /tmp/fyralis-founder-continuity-vitest-20261014.log.
  Added regression assertions are executable source, not a claimed passing automated gate.
- Existing read-only Alpen preview uses the production build. Real saved focus/read/navigation
  checks are separate from the explicitly fictional action and controlled transport checks.
  No model calls, real command commitment or message delivery is used as UI proof. Mobile layout,
  live semantic coverage, backend assessment/relevance completeness and production remain unproved.

Current build: /tmp/fyralis-founder-continuity-build-20261014. Prior source preserved separately at
/tmp/fyralis-founder-continuity-before-20261014; prior served-asset backup remains intact. Ordinary
navigation recovery is the scope of session drafts; no durable follow-up/delivery is claimed.


Continuity browser closeout: a separate controlled full-App instance holds the catalog at six
existing fictional goals excluding Atlas. Direct Atlas focus→Back shows the labelled Last opened
link→reopens Atlas successfully. This verifies the corrected App capture/clear transition, not
only the card component. Actual Alpen focus→editable local test draft→Back→same goal→follow-up
restores the exact test recipient and message; no message is copied/sent and no company row is
written. Save the clean default real-goal screenshot at
/tmp/fyralis-founder-ux-proof-20261014/alpen-continuity.jpg (1280×720). Update current/journey,
plan/report/README, decisions and reusable learning; TODO needs no meaningful change because no
new deferral, continuation or remaining-work authorization was agreed. Removed now: obsolete
context invalidations, disposable draft text state and stale Ask-result rendering. Preserved:
historical receipts/backend contracts and previously held runs. No compatibility cleanup is left.


## Keep going: trustworthy actions and direct recovery — 2026-10-14

Requirement: know whether a click saved, recover an expected mistake without reconstructing the
workspace, inspect a decision's actual sources, and distinguish a successful detail read from a
failed read with old data still cached. Source review found pin feedback hidden under collapsed
history, first-attention-entry pin detection, pin cache updates deleting unrelated attention,
unscoped Next/accept feedback, rejection-only decision conflict handling, first-option Cancel
focus, absent decision basis-source controls, and failed reads still rendering cached details.

### Requirement → affected paths → replacement

- Pin UI/Ask confirmation → existing setGoalPinned API → company query/cache: select the saved
  pinned attention marker explicitly; put pending/error/success beside the initiating control.
  Preserve non-pin attention for the goal. Cancel an older frozen company read before updating the
  cache and requesting a fresh snapshot; keep ordinary cancellation semantics. No optimistic saved
  claim, new pin persistence contract or real company write is introduced.
- Waiting/card/brief → decision read → explicit confirmation → versioned native commit → saved
  receipt: a conflict disables the stale confirmation and provides Refresh decision. Read refresh
  clears the previous choice; selecting a corrected option can complete with the new version.
  Cancel returns to the actual option, including the second option. A late successful command
  cannot close a different decision workspace. Committed reads state the saved choice explicitly.
- Decision basis_evidence_ids → existing authorized source API → layered source drawer: show every
  saved basis-source reference beside the request. No generated interpretation, invented ownership
  or source substitution. Retry source/decision in place, then return focus to the same panel.
- Personal/Waiting/focus/evidence/decision/outcome/route/authority useQuery consumers: one small
  successful-read projection gate hides cached detail on error, retaining the original query cache
  for recovery. The company's prior visible snapshot remains its intentional network-error exception
  and still hides on 401/403. Session behavior is preserved; refresh-command 401 now participates
  in the existing expired-session handling. Add Retry to missing error surfaces and avoid route/
  authority empty-success messages on failed reads. Show Waiting unavailable visibly in navigation.
- Goal/Next/accept reads and commands → main/secondary/Ask feedback: errors and progress labels
  refer to their own Goal IDs. Remove hidden duplicate errors. Cards no longer label/cite an
  assessment of a different Goal version, offer a current step on a closed/proposed goal, or place
  the recommendation before the goal title/known position.
- Shared useDialogFocus → source/decision nesting and retry: capture the connected parent panel if
  the original source control disappears after failed reads. Source/decision panel identity also
  keys focus ownership; retries cannot focus a newly opened different panel. Preserve Escape/Tab
  handling and ordinary return to the original control.

Added/modified: existing App, product hooks, cards and focus helper; targeted read-recovery and
state/continuity regression checks. Retired: first-entry pin detection, destructive attention
replacement, hidden duplicate mutation errors, failed cached-detail rendering, manual-reopen-only
conflict feedback and first-option-only Cancel return. No compatibility flag or dual architecture.
Preserve APIs, source facts, backend writer/admission/CSRF, schema/migrations/configuration,
dependencies, personal semantics/rank, all earlier artifacts and paused campaigns.

### Executed proof

All action tests below use the full current App and actual API client against controlled JSON
responses derived from the existing fictional Atlas fixture. The separate control banner labels
this explicitly. They do not establish real server authority, publication or model behavior.

1. Goal with both a Fyralis attention marker and a saved pin displays Unpin. First PUT fails;
   feedback appears beside the unchanged control. Retry succeeds; Pin removed is shown. Three
   pre-existing non-pin attention records remain. Repeat while an older company response is held,
   then release that old response after success: the pin remains removed and other records remain.
2. Choose an option → simulated 409 with a new decision version → stale confirmation disabled →
   Refresh decision → choose the different second option → Cancel focuses that exact second option →
   confirm again → API receives the new expected version and the corrected option → saved-choice
   receipt reports Wait for full certification. No real decision or message is written.
3. Open decision source → fail all eight detail reads while cached successes exist → zero failed
   cached details released, source content and decision options disappear, Waiting shows unavailable.
   Clear the controlled fault without refetching automatically → click the actual source Retry →
   source returns and its panel owns focus → close source while its original parent button is gone →
   parent decision panel owns focus → click its actual Retry → options return and focus stays there.
   Retry the remaining reads through the same query client; all eight become successful again.
4. Strict TypeScript, scoped Prettier and production Vite build pass. Added executable regression
   sources cover eight read gates/retry, native pin error/retry, pending frozen-read cancellation,
   explicit decision conflict/correction, layered focus recovery and version-mismatched card sources.
   Vitest's repeatedly stalled runner is not rerun or repaired here; the automated suite remains
   unverified. New assertions are not counted as passing tests.

Native control source/compiled assets: /tmp/fyralis-founder-ux-fixture-20261014/trust.tsx and trust.js.
Production build: /tmp/fyralis-founder-trust-build-20261014. Pre-change source baseline:
/tmp/fyralis-founder-trust-before-20261014. Existing read-only Alpen preview receives the production
assets only. Actual Alpen read/source browsing is separate from controlled mutation proof.

Remaining gaps: source-backed personal priorities/ownership and assessment coverage are unchanged.
Live model Next/accept multi-goal behavior, production operation, backend authority/reliability and
mobile layout are not qualified by these UI checks. No model calls, real mutations/messages,
allowance changes or human-held-run continuation. Current/journey/report/plan/README, material
read/command decision and reusable correction lesson updated; TODO unchanged because no new
postponement or resumption was agreed. No compatibility cleanup remains.


Final actual-read check: updated production App → existing Alpen personal fallback → saved audit
Goal → original August 30 engineering source → close → focus returns to Source 1 beside its claim.
No pin, decision or generation command is invoked against Alpen. Preserve the clean final screenshot
at /tmp/fyralis-founder-ux-proof-20261014/alpen-trust.jpg. Read-only preview remains available;
remove the controlled browser tab/server after proof, retaining its source/artifacts and earlier
receipts. Final executable changes pass strict TypeScript, Vite production build and scoped format/
whitespace review. The new regression sources are typechecked, not claimed executed by Vitest.
