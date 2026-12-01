# Goal conversation threads — 2026-11-10

2026-11-10 follow-through: approved compose-first entry is implemented and running as frozen r4
on the same5294 Alpen copy/interactive allowance. See [entry proof and lifecycle](../reports/ask-compose-20261110.md).
Normal Ask expands in place before valid Send; saved history remains direct. Earlier statements
below about original-demo cutover remain historical scope, not a claim that this entry is unshipped.

Status: approved implementation is complete through the provider-free native and desktop/phone
milestone in the isolated pilot candidate. The separately approved four-session real-Alpen
check is now complete (454,522 input tokens, zero unknown/in-flight). Final saved-reading r3
passes cold recovery; three-reply reopening still takes about8.5s. **Cutover, fast reopening and
production qualification remain open.** Actual proof, deliberate compatibility and limits are recorded in
[the implementation report](../reports/ask-conversation-threads-20261110.md). No
original-demo upgrade, original-data mutation or old allowance/pause changes were made. The fresh
approved four-session allowance is settled and closed. A subsequent explicit approval now enables
a separate normal interactive Ask allowance of10sessions/1Minput/10MB on the existing r3 copy;
Work/Learning/source sync stay off and old allowances remain untouched.

Human requirement: “for every goal, we should store a history of conversation threads too so
that they can revisit them if they want to.” The sections below preserve the design rationale
and planned gates. Proposed/unexecuted wording describes the original planning state; the report
is authoritative for what was actually executed. No claim of exhaustive or production reliability.

## Founder experience

Every Goal has one quiet Conversations entry, secondary to its current situation and next action.
It opens saved, distinct threads in the same Ask surface. Each row has a recognizable subject
(initially a bounded literal first-question preview) and last activity; no naming work or extra
model call is required. Most recently active threads come first, with bounded pagination.

Opening a thread restores its chronological messages, associated evidence and Goal context and
lets the founder continue in that thread. Follow-ups append in place. New conversation starts a
separate empty thread without replacing, merging or clearing existing conversations or writing.
Closing Ask, opening a source, visiting a Goal and returning preserve the thread and reading place.
There is one composer, not separate history, explanation and follow-up chat implementations.

Threads remain attached to the stable Goal across Goal revisions and closure. Each message
retains the actual Goal version and answer date it used; an old answer is never presented as a
fresh assessment. Conversation access retains the current native principal/Goal/source rules;
association with a company Goal does not itself grant sharing or access to another person's chat.
Company-wide questions retain their own scope until explicitly associated with a Goal.

## Existing capability and affected paths

- App.tsx / GoalConversation.tsx: global latest-answer rendering, local earlier replies, separate
  Goal composer and activation/discovery gate. These must converge on one conversation behavior;
  preserve current source/Goal returns, pending requests, focus and private drafts.
- useProductData.ts / api/client.ts: request production, scope, pending-owner guards, opaque reply
  bookmarks, same-ID recovery and Goal-history fetch. Keep request IDs for replay/idempotence;
  distinguish conversation identity and message membership from the existing conversation_id reply ID.
- product/ask.py / answering/types.py / answering/product_requests.py: authenticated request issuance,
  per-request journal, saved authorized reads and Goal/version history discovery. Existing history
  returns completed IDs in a scope; it does not establish which replies form one thread.
- Existing native store/migration and session/source authorization are the persistence/security
  boundaries to inventory before implementation. Reuse existing services where sufficient. Decide
  the smallest typed thread/membership extension only after a native failing lifecycle regression.

## Preservation and replacement

Add durable thread identity/membership and authorized thread discovery/read behavior only as needed
by the native core gate. Replace latest-reply-as-page behavior with chronological thread rendering;
supersede accidental independent conversation paths only after their existing assertions map to
retained behavior. Do not remove existing reply receipts, bookmarks, history, pending recovery,
access checks or source links. No replacement migration, cache or client quote can grant authority.

Retain every older request and saved answer. If reliable native thread links are absent, expose
that answer as an older saved answer, with explicit continuation into a linked thread. Do not
infer that unrelated replies belong together from matching prose, similar timestamps or one Goal.

Reading history starts no model calls and resumes no paused or failed work. Explicit continuation
uses current native authorization and existing finite admission rules. Client-provided transcript
text and previous assistant claims remain context, not company evidence or action authority.
Unsent writing stays distinct from submitted messages and is preserved separately per thread;
this specification does not claim existing RAM-only draft text survives a browser reload.

## Smallest implementation acceptance gate

Before edits, reproduce two conversations under one Goal and the missing durable grouping/recovery.
Prove the core through native production, persistence, cold reads and explicit continuation using
provider-free fixtures. Then exercise the integrated App entry, not only a mounted GoalConversation.

1. Start two threads under the same Goal; submit two turns each. Cold composition restores two
   separate threads and their correct ordered messages. Continue either without mixing messages.
2. Repeating an issued request creates no duplicate turn; a late response for thread A cannot
   replace thread B or clear B's writing. Pending, failed and stopped turns remain distinguishable;
   opening them does not dispatch or resume inference. Permitted retry preserves exact request custody.
3. Return through Goal -> thread -> source -> Goal -> thread, then reload and reopen a saved link.
   Full submitted history and scope restore; switching threads preserves unsent writing and focus.
4. A Goal revision/closure retains prior thread discovery with version/date qualification. Foreign
   Goal/parent/principal membership is denied before dispatch; source withdrawal hides unauthorized
   content, and permitted restoration recovers the same records through the native saved reader.
5. Old answer URLs still reopen. Every superseded implementation/assertion has a retained mapping;
   typed wire consumers validate final emitted data. Thread pagination and malformed cursors are covered.

The design rules are rule/preserve-user-input, rule/cover-reachable-states,
rule/name-object-scope-consequence and rule/smallest-intervention (Product Design).
No live-model, deployment or original-data write authority follows from a passing local gate.
Work remains explicitly deferred.

## Proposed experience — founder thinking through one piece of work

This section is a design proposal, not an approved visual implementation or a claim of validated
usability. It follows the human request to work through the founder's experience from first message
to continuation and leaving. The accepted thread-preservation requirements above remain intact.

**Product promise:** bring an unfinished thought; Fyralis carries relevant company context and the
conversation so the founder can reach a useful understanding, decision or prepared next step with
less effort. A satisfying conversation can end with a clear answer or with permission to wait.
More messages, longer sessions and automatic action are not success measures.

### One surface, three persistent regions

- A quiet header identifies the Goal or company context and provides return, Conversations and
  New conversation. The current topic stays recognizable; every answer does not become a new page
  title. Goal scope is the topic, not an instruction to ignore relevant authorized company context.
- One chronological transcript contains the founder's original messages, answers and in-place
  evidence disclosure. Earlier turns remain readable. Tables or short lists appear when they help
  the question; answers do not all become reports with the same headings.
- One composer stays at the bottom, in reserved space. Opening Ask expands the existing entry
  within the app; typing can begin immediately. Sending gives the conversation the primary reading
  area, with stable Goal context and an exact return. Avoid compressing the current split Goal into
  a third narrow pane. On phone the same conversation fills the available view above the keyboard.

The proposed layout favors one readable working area over simultaneous full Goal and chat panes.
This is a design judgment to test with the founder, not an established usability result. No new
permanent sidebar, mode selector, memory dashboard or conversation-completion form is proposed.
Rules: rule/smallest-intervention, rule/structure-before-containers,
rule/preserve-mental-model, rule/inline-before-modal.

### Emotional and interaction contract

| Moment | Intended feeling | Observable behavior |
| --- | --- | --- |
| Arrive | I do not have to reconstruct everything. | The relevant Goal is already named. Resume its active thread; distinct older threads remain in Conversations. A new context starts with an empty composer, without setup questions. |
| Type | I can say this imperfectly. | Accept rough thoughts, pasted context and short references. Do not require a template or method selection. Ask a specific clarification only when ambiguity would materially change the answer or consequence. |
| Send and wait | My thought is safe; this is progressing. | Display the exact message immediately with honest pending state, retaining custody until acceptance. Show only real progress. Preserve reading position and let the founder leave without an implicit retry or new dispatch. |
| Read | I understand what matters. | Lead with the answer to the actual question. Supply the minimum sufficient reason and any uncertainty that changes the decision. Offer evidence beside the supported claim. Avoid repeated Goal introductions and generic limitations panels. |
| Continue or correct | It is following my thinking. | Append in the same transcript. Carry established constraints, corrections and unresolved references; answer the new question without repeating the whole earlier response. Ask when a reference is genuinely ambiguous. |
| Prepare a next step | I know what will happen and I am in control. | When useful, place a concrete next step directly after its explanation. A draft is visibly a draft, not a sent message. Private conversation does not silently update company facts, complete a check or initiate Work. |
| Leave | This is enough for now; nothing will be lost. | No mandatory End, Save, rating or recap. Stop after a complete answer. State actual outcomes when consequential. Persist submitted history and private drafts separately; do not falsely show Saved before persistence succeeds. |
| Return later | I can pick up where I left off. | Restore the thread, reading place and its own writing. Keep old answers dated. An explicit new question about current status uses current permitted context; viewing history does not refresh it with a model call. |

Rules: rule/no-redundant-entry, rule/preserve-user-input, rule/loading-state-specific,
rule/cover-reachable-states, rule/name-object-scope-consequence, rule/one-primary-action.
Response brevity, conversational restraint and semantic continuity are proposed product/answer-quality
requirements; UI rules alone do not prove them.

### Recovery and small details that protect the experience

- Scrolling to older messages disables automatic scrolling to incoming text. A quiet new-reply
  affordance returns to the latest message. Reply arrival never steals keyboard focus.
- A failed answer stays beside its original question with an honest recovery action. Retry follows
  native request custody; it does not duplicate a completed turn. Stop is offered only with a real
  native cancellation contract; stopping and closing the view are distinct operations.
- Offline, session expiry, unavailable sources and model allowance exhaustion keep recoverable
  writing/history visible only within current access. Explain the specific obstacle and available
  next step. An inaccessible thread must not leak its title or saved content.
- A contextual Explain entry uses the same conversation behavior and preserves unsent writing.
  Opening a source, another thread or another Goal never replaces that writing. A different Goal
  cannot silently change the subject or authority of a thread already underway.
- Conversations lists the founder's accessible threads for the stable Goal. Recent recognizable
  subjects and last activity support retrieval; history is not an inbox with obligations or unread
  counts. New conversation is explicit; topic changes never silently split a thread.
- Controls remain discoverable by keyboard and touch. Opening focuses the composer; returning to
  the Goal restores its trigger. Support reduced motion, long messages and the phone keyboard.
  Reuse the current font, color and focus system; hierarchy comes from spacing and typography.

Rules: rule/error-states-recovery, rule/time-limit-adjustable, rule/accessible-name-required,
rule/keyboard-complete-flow, rule/preserve-mental-model, rule/cover-reachable-states.

### How to judge the proposal

Use one realistic interrupted conversation rather than disconnected prompt demonstrations: ask a
rough Goal question, inspect evidence, introduce a consequential constraint, ask a short follow-up,
prepare a draft, leave, reopen and continue. The founder should identify the answer and its material
uncertainty, avoid repeating the constraint, know whether anything was sent/changed, and resume
without reconstruction. Include one clarification/correction and one permitted failure recovery.
Run the native lifecycle gate above before browser qualification. Separately evaluate semantic
continuity with authorized model evidence: rendering a full transcript does not establish that the
model retains relevant commitments or distinguishes earlier assistant claims from evidence.

External references support individual patterns, not a claim that this proposal is validated:
[Microsoft HAX on interaction memory](https://www.microsoft.com/en-us/haxtoolkit/guideline/remember-recent-interactions/)
and [Notion's documented page-context behavior](https://www.notion.com/help/notion-agent).
No application, data, schema, allowance or live-demo changes accompany this proposal.

## Detailed action plan

Status: implementation plan for review. This document does not start implementation, migrate data,
restart the live demo or authorize model calls. The first delivery is a complete, narrow Ask journey:
Goal -> thread -> follow-up -> source -> leave -> reopen -> continue. Home/company Ask uses the same
conversation implementation. Work remains deferred.

### Phase 1 — Establish the baseline and executable requirements

1. Record the candidate checkout/revision and scoped dirty-file hashes, the running demo's frozen
   source, current schema and consumers. Preserve unrelated dirty work. Read current allowance
   ledgers only if preparing live verification; historical remaining-session counts are not current
   spending authority.
2. Map all entry points: Home Ask, company Ask, Goal dock, contextual Explain, Goal history, saved
   answer links and interrupted-request recovery. For each record context, draft owner, pending
   request custody, return target and focus behavior.
3. Capture one failing integrated UI regression: a second question becomes the main answer surface
   and cold reopening cannot restore the actual thread. Capture one failing native lifecycle:
   two separate threads on one Goal, two messages each, restart, then continue either independently.
4. Inventory and map the assertions in existing tests before replacement. In particular preserve
   same-ID saved reads, exact request/body conflict checks, late-response custody, current-source
   authorization, session ownership, draft recovery and source/Goal return behavior. Assertions
   requiring folded earlier replies are intentionally superseded by visible ordered conversation;
   their preservation and scope assertions must survive.

Deliverable: focused baseline and requirement-to-path-to-test mapping. Exit: the failure is
reproducible and the intended replacement has a concrete successful-flow gate. No broad unrelated
test suite is required to begin. Rules: rule/preserve-mental-model, rule/preserve-user-input.

### Phase 2 — Validate the interaction before binding it to live data

Build a small interactive prototype using existing saved company content and clearly labeled
scripted continuation states. No new model calls. Preserve the established typography, forest-green
accent and neutral surfaces. Use a separate preview so the current demo and open writing survive.

Show these connected states, not isolated screenshots: Goal -> open composer -> first send ->
answer -> follow-up -> evidence disclosure -> older thread -> return to Goal. Include a long answer,
an unsent draft, a waiting reply and one recoverable error. The desktop and phone prototypes use the
same context/transcript/composer model. The first proposal gives chat one readable working area,
avoiding a third pane beside the already-split Goal.

Set the exact behavior of New conversation, close, return, history and contextual Explain. Explain
uses the same conversation path, visibly carries the selected passage and never overwrites existing
writing. A scope change must be explicit. Keep controls discoverable by touch/keyboard; motion is
brief and interruptible, with reduced-motion support. Do not add a prompt gallery or permanent
history sidebar merely to fill an empty state.

Deliverable: one desktop/phone walkthrough the founder can judge without an explanation. Exit:
the founder can locate the answer, continue, inspect its basis and return to the Goal. If the
composition is rejected, settle that specific issue before wiring the whole UI. This is a design
checkpoint, not repeated permission for routine implementation. Rules: rule/smallest-intervention,
rule/structure-before-containers, rule/keyboard-complete-flow, rule/inline-before-modal.

### Phase 3 — Implement the smallest durable conversation core

Separate the three identities that currently get conflated:

- Thread: the durable conversation, private to its authorized owner, with optional stable Goal
  association. Company conversations do not require a Goal.
- Turn/request: one exact submitted question and its existing native request ID, result, source
  references and pending/completed/failed/cancelled status. Reuse the existing request journal and
  saved readers; do not create another answer store.
- Draft: unsent writing with separate ownership and revision; it is never an issued request.

Extend the typed native contracts and storage only enough to establish thread membership and order,
authorized discovery, continuation and saved reads. Preserve the existing meaning of the wire
conversation_id (a reply/request identifier) for old consumers; introduce a clearly distinct thread
identifier. Record each turn's actual Goal version rather than binding the whole thread to a version.

Create the durable thread on first accepted submission; opening an empty composer must not litter
history. Bind membership and request acceptance atomically, or prove the equivalent recoverable
transaction boundary: replay cannot create an orphan/duplicate turn. A thread read may display
pending status but never dispatch work. Serialize submissions within a thread; the founder can keep
typing the next draft while a reply is pending. Preserve any existing company admission limits.

Keep old request URLs working. Where native historical membership is absent, expose the answer
as an older saved answer; explicit continuation may create a linked thread after authorization.
Never guess a conversation from timestamps or matching prose. Goal revision/completion must not
erase history. Current Goal/source/principal checks still apply to every read and continuation.

Deliverable: native thread creation, append, list, read and same-ID recovery through real product
interfaces. Exit: the two-thread cold-recovery gate passes, duplicate submissions remain singular,
foreign ownership is denied before dispatch, and Goal revision does not lose historical discovery.
Rules: rule/preserve-mental-model, rule/name-object-scope-consequence, rule/cover-reachable-states.

### Phase 4 — Make continuation use the conversation and improve the answer

The current browser helper includes only two clipped answered turns within 2,200 characters.
Replace reliance on that client quote for threaded continuation with server-resolved, authorized
thread context. The current user instruction, older user statements, assistant statements and
company evidence remain distinguishable. Earlier chat does not grant action authority or become
verified company fact.

Start with exact ordered conversation context for the bounded pilot, using existing native context
preparation and admission where possible. Define and measure the supported history envelope. The
context plan must handle an early constraint, a later correction, a reference to an older option and
an unrelated intervening exchange. Inspect the existing packing/retrieval interfaces before choosing
the smallest bounded solution for longer histories; do not introduce a standalone memory subsystem
or background summarization. Over-budget or inaccessible context must yield a specific recoverable
state instead of silently discarding a material constraint. Preserve the complete displayed history
even when model context is bounded, subject to current authorization.

Update the current Ask answer instructions to implement answer-first behavior, appropriate length,
delta-focused follow-ups, decision-relevant uncertainty, and a natural stop after a complete answer.
Use a list, comparison table or other existing supported representation when it clarifies the task.
Do not post-process away qualifications or truncate saved answer bodies to manufacture brevity.
Do not add a mandatory next-action card to every answer. Drafting text in chat stays distinct from
sending it or initiating Work.

Deliverable: typed context/response contracts plus a small answer-quality scenario set. Exit:
provider-free tests prove authorized correct context reaches the actual adapter, including correction
and oversized-history handling. Autonomous retention, relevance and brevity remain explicitly open
until the later authorized model gate. Rules: rule/no-redundant-entry,
rule/name-object-scope-consequence, rule/one-primary-action. Semantic answer quality is separately
evaluated; UI rule compliance is not its proof.

### Phase 5 — Preserve private writing through interruption

Current GoalDraftProvider intentionally keeps company text out of browser storage and retains it
only for the authenticated app lifetime. The proposed reload/restart guarantee therefore needs
private authenticated server persistence, not a new localStorage copy. Reuse a suitable existing
native private store if one exists; otherwise add the minimal draft record/API alongside this
feature. Store draft text/context separately from accepted requests and never submit it implicitly.

Scope drafts to the authenticated company/person and thread, or a private draft identifier before
the first message. Establish stable ownership separately from a changing policy revision while
rechecking current permissions; do not weaken the session-switch guard. Test the known policy-change
recovery incident with a fixture before allowing a demo cutover. Other-person access remains denied.

Save with revision checks so a stale tab cannot overwrite newer writing. Clear only the exact draft
revision accepted for submission; text typed while waiting belongs to the next revision. If a save
fails, retain the RAM copy and navigation protection, explain that it is unsaved, and offer recovery.
Do not claim offline writes have been persisted. Avoid empty thread records; substantial saved
pre-send writing may appear in Conversations as a private Draft so New conversation does not hide it.

Deliverable: same-person draft return/reload/re-authentication and conflict-safe submission. Exit:
thread switching, refresh, an expired session, a late response, two-tab conflict and save failure
preserve exact writing without cross-person exposure. Original protected RAM-only tabs remain
untouched until their contents have a verified recovery path. Rules: rule/preserve-user-input,
rule/time-limit-adjustable, rule/error-states-recovery, rule/cover-reachable-states.

### Phase 6 — Connect one conversation surface to all entry points

Replace the independent global and Goal conversation render/send paths with one shared behavior
backed by the native core. Reuse current answer/citation rendering and native recovery. Contextual
entry adapters may remain, but they must not implement their own thread, composer or pending logic.

- Append each question/reply in place; keep the thread's context and topic stable.
- Use one scrollable transcript and one composer. Follow incoming text only when already at the
  conversation end; otherwise offer a quiet new-reply control. Never steal focus on reply arrival.
- Keep generation status/error attached to its original question. Navigation and closing do not
  cancel or resume inference. Any Stop control must reflect the native cancellation result.
- Open supporting passages in context and restore the exact reading position on close. Preserve
  source names/links; clean existing source presentation without altering underlying evidence.
- Make Goal Conversations discoverable even when local memory is empty. List distinct accessible
  threads, recent first, with bounded paging and recognizable literal subjects; no extra naming call.
- Resume the last selected thread within its scope. A different Goal cannot silently re-scope the
  existing thread. New conversation preserves the old thread and its writing.
- Preserve old saved-answer links and browser back behavior. A route is a stable thread location;
  appending another message does not navigate to another screen.

Deliverable: working provider-free vertical slice through Home, Goal, Explain, history and old links.
Exit: the integrated App journey passes; testing GoalConversation in a wrapper alone is insufficient.
All accepted questions, drafts, current-source controls and existing return paths retain their proof.
Rules: rule/preserve-mental-model, rule/navigation-vs-action, rule/keyboard-complete-flow,
rule/preserve-user-input, rule/structure-before-containers.

### Phase 7 — Verify actual founder use, then retire replaced paths

Run affected native and frontend gates, TypeScript and the production build. Add tests only for
changed boundaries and concrete dependent paths. Map replaced assertions rather than deleting
coverage. Run the consolidation preservation gate when changing its named paths/assertions; do not
edit away its tripwires. Unrelated failures must be reported separately, not silently repaired as
part of this redesign.

| Scenario | Required successful outcome |
| --- | --- |
| Home -> company Ask | Context is company-wide; the first answer and follow-up stay together. |
| Goal -> Ask or Explain | Exact Goal/passage is clear; prior writing is retained; return restores the trigger. |
| Two threads on one Goal | New conversation separates topics; switching/reload preserves both transcripts and drafts. |
| Correction after several turns | The model's request includes the earlier constraint and its later correction; live evaluation verifies their meaning. |
| Source -> conversation | Authorized source opens; closing returns to the same message without losing the draft. |
| Pending reply -> another thread | Late completion updates its owning thread only and does not move focus or clear other writing. |
| Failure -> permitted retry | Original question survives; native retry completes once without duplicate submission or authority expansion. |
| Close/reload/restart | Submitted history and persisted draft return; viewing never triggers another model call. |
| Goal revision or completion | Existing threads remain discoverable with historical dates/versions. |
| Session or access changes | Same-person authorized recovery works; another person and withdrawn sources stay denied. |
| Long history / answer / offline | Bounded loading and honest context/save states; no silent material truncation or lost writing. |
| Phone / keyboard / reduced motion | Composer remains reachable, text readable, focus visible, controls named and return behavior coherent. |

Browser verification uses desktop, the founder's actual viewport, and narrow phone widths including
320px/390px; cover the open phone keyboard and long content. Exercise the primary flow by keyboard
and run scoped automated accessibility checks. Check console/network errors, layout shifts, reading
position and usable input latency. Proposed performance targets: input responds within 100ms under
normal local conditions; open/reopen uses a bounded initial page and makes no model request; no
application-caused content jump. Report measured first-content and answer latency separately rather
than making an unverified end-to-end speed promise. Retain work-count/page-size assertions so a long
history cannot cause full-catalog or per-message unbounded reads before first paint.

After provider-free and browser gates, prepare a bounded real-model scenario using permitted saved
Alpen context: rough question -> meaningful answer -> early constraint -> several follow-ups ->
explicit correction -> draft-only output -> reopen -> fresh continuation. Grade whether the answer
resolves the question, retains the constraint/correction, supports factual claims, expresses material
uncertainty, avoids unnecessary repetition and makes its actual outcome clear. Test a company-wide
entry separately if the model request path differs. Compare the same scenario with saved old behavior
where available; do not spend to regenerate an old baseline merely for a comparison.

Before any model contact the runner must enforce a passing source-bound gate and current explicit
allowance. Previous remaining-session counts are stale observations. If the existing grant cannot
authorize the new release/scenario, request the exact fresh bound at that point; no hidden retries,
allowance resets or Work activation. Report native, scripted browser, autonomous-model and production
claims separately. One successful run does not prove every long conversation reliable.

Cut over only after preservation checks pass and private writing/pending requests are accounted for.
Keep the current demo available during validation. Publish a new frozen candidate; do not modify a
running frozen release in place. An additive schema and old bookmark support preserve data; reverting
to an old UI is not an acceptable rollback if it strands newly created threads/drafts. Prove that any
rollback or recovery view can still read the new saved work before calling it safe.

Retire duplicate current global/Goal send/render paths, local-only thread membership and replaced
current callers of version-filtered history once the integrated gate passes. Search producers,
consumers, tests, preview hosts, adapters and documentation before retirement. The Ask implementation
owner removes any temporary frontend adapters in this phase after zero active current callers and
mapped replacement proof; permanent old bookmark reads are deliberate compatibility, not a second
conversation architecture. Preserve historical migrations, answers, receipts, failed runs and closed
ledgers. Update PRODUCT/DESIGN and current/journey records to the actual shipped behavior; decisions
records cover material choices, and todo records only explicit remaining deferrals.

### Affected paths and lifecycle inventory

| Area | Existing paths / proposed treatment |
| --- | --- |
| Entry and conversation UI | web/src/app/App.tsx, GoalConversation.tsx, useProductData.ts: unify behavior and keep scope/return adapters. |
| Answer, source and reading context | CitedAnswer.tsx, readingContext.ts, answerContext.ts: retain authorized rendering, replace browser-only continuity; never shorten stored answers. |
| Drafts | GoalDrafts.tsx, DraftRecovery.tsx, goalReplies.ts and session wiring: retain ownership protections, add proven private persistence. |
| Client and wire contracts | web/src/api/client.ts, web/src/model.ts; typed thread/draft APIs, legacy request IDs and guarded recovery. |
| Native issuance/context | src/fyralis/product/ask.py, product/conversation.py, answering/types.py and their actual preparation/adapter consumers. |
| Native persistence | answering/product_requests.py, existing schema/migration and authorized saved readers; minimal additive thread/draft data only after native core proof. |
| Session authority | product/session.py and actual identity/authorization composition; preserve fresh checks and same-person custody. |
| Visual system | Existing Ask CSS and shared tokens; no brand replacement or unrelated Home/Goal redesign. |
| Configuration/runtime | Bind the same conversation services into actual hosts/fixtures; preserve finite admission and Work/Learning deferrals. No new background worker or general memory service. |
| Data/migrations | Add versioned migrations only as proven necessary. Do not rewrite old migrations or infer historical thread membership. No original company-data mutation. |
| Verification | Reuse tests/product/test_goal_conversation_history.py, test_unified_ask.py, test_ask_http.py, test_ask_delivery_authority.py, test_browser_session.py and affected native store tests. |
| UI verification | Reuse GoalConversationRecovery.test.tsx, OrdinaryAskRecovery.test.tsx, AskConversationContext.test.tsx, ConversationPlacement.test.tsx, GoalDrafts.test.tsx, relevant Ask entry/dock/reading tests and client lifecycle tests; preserve meaningful assertions. |
| Proof/docs | Scoped lifecycle receipt, screenshots and concise outcome record; update the existing plan and release records rather than generating duplicate audits. |

Paths are relative to the pilot candidate; source inspection confirmed the named existing files
while preparing the original plan. See the implementation report for executed tests and remaining gates.

### Delivery order and completion standard

Sequence: baseline -> interaction prototype -> durable native thread -> real continuation context
-> private draft recovery -> integrated conversation/history -> scoped browser/model qualification
-> preservation-aware cutover and cleanup. No parallel implementation is assumed. The prototype
and minimal native regression keep both the experience and the engineering reviewable early.

The first complete milestone is one Goal with two durable threads, a meaningful follow-up, a source
detour, safe draft interruption and cold reopening through the actual App. Expand to the remaining
entry points using the same implementation; do not build another conversation system for each view.

Completion means the founder can bring a rough thought, understand the answer and its limits,
continue without re-explaining, know whether anything happened, and leave/return without losing work.
It also means no accepted request, older answer, protected draft, source check or existing admission
boundary was lost. Any unverified semantic, history-length, draft-migration or production behavior
is named explicitly. There is no production deployment in this plan.
