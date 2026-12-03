# Fyralis learning from people: end-to-end implementation plan

Date: 2026-11-09. Status: shared text implementation in isolated candidate; no live activation.
[Implemented behavior, native receipts and open qualification](../reports/learning-from-people-20261109.md).
P1-P5/P7 native text paths are implemented; G1Q/P8 model, employee and deployment qualification
remain unverified. P6 adaptations were not selected for this text workflow.
Baseline: `codex/pilot-understand-ask-20261109` at `ae2281306215f63fe6c274b6ef5c2bc850fd8264`.
This is the source baseline verified during the preceding architecture review and planning pass.
Source references below use the clean pinned review worktree, not its separately modified sibling.
This is the implementation sequence for the [consolidated architecture review](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/manufacturing-readiness-consolidated-review-20261109.md).
It supersedes the earlier broad milestone sequence and calendar estimate in the
[manufacturing readiness inventory](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/manufacturing-readiness-20261109.md).

Scope correction — 2026-11-09: the user confirmed that this capability applies to Alpen Labs and
other digital companies as well as manufacturers. This plan now defines the shared Fyralis core.
Alpen is the preferred first validation context, subject to suitable evidence and participation;
manufacturing is a subsequent application. Sector-specific sources, vocabulary, voice, offline
capture and field devices are adaptations selected by demonstrated need, not prerequisites for
the general capability. The existing source-review worktree name is historical, not a scope limit.

## 1. Outcome and initial scope

Make this complete loop useful and recoverable:

**Company evidence → existing Learning investigates → a useful question reaches the right person →
their answer is saved → native intake and Learning reconsider the inquiry → another employee can
use the revised understanding → later observations correct or strengthen it.**

Use one company, one consequential recurring situation, an existing source route and a small named
roster for the first release. An Alpen-style release delay is an illustrative first case: a recorded
delay anchors a question that reveals an undocumented testing dependency. This is a hypothetical
fixture, not a claim about an actual Alpen incident. Include voluntary observations and discovery
of effective practices, decision rationale and informal coordination, not only incidents or tasks.

The first release includes general human questions, attention controls, text capture, existing source
anchors, shared understanding, individual access and recovery. Reuse existing Objects, Evidence,
State and Learning. Voice, offline media capture, OCR and new industry connectors become required
only for deployments whose selected workflow needs them. They do not block an otherwise complete
digital-company text workflow. External execution retains its existing separate authority.

| Shared core | Company- or workflow-specific adaptation |
| --- | --- |
| Discover useful unknowns and select relevant people | Sources, vocabulary, identities and responsibility context |
| Ask thoughtfully; accept voluntary reports and corrections | Contact windows, languages and preferred communication channel |
| Preserve evidence, process replies and update understanding | Voice, media, offline capture or a missing source adapter when needed |
| Share authorized understanding and learn from later outcomes | Concrete business decisions and value measures for that company |

An answered question and a resolved inquiry are different. A person's report and a verified
explanation are different. A saved report, a processed report and a useful change in understanding
must remain distinguishable in both code and UI.

Inquiry quality is a core product requirement. The successful exchange must uncover worthwhile
knowledge, improve the company's explanation or identify a useful next investigation or improvement
direction. Generating a valid question, collecting a reply or closing an inquiry is insufficient.

## 2. Design decisions to implement

1. **One semantic owner:** keep the existing canonical Investigation and its current
   working_state/next_needed. A human question is a way to obtain evidence for that investigation.
2. **One human evidence path:** preserve the existing immutable report writer, identity admission,
   Assimilation and Learning. Capability requests become specialized callers of the generalized path.
3. **Save first, reason later:** submission commits Evidence and its processing linkage before
   replying to the browser. No inference runs in the save transaction.
4. **Distinct authorities:** an employee may submit a report without owning model allowance or
   authorizing execution. Processing uses an explicitly granted worker identity and budget.
5. **A small interaction layer:** persist delivery, snooze, referral and reply linkage; do not
   duplicate inquiry conclusions or company State there.
6. **One initial delivery surface:** the authenticated web app, usable on desktop and phone, with existing session and source
   reading. External messaging is an optional subsequent adapter after the native flow works.
7. **Company knowledge stays evidence-based:** use existing Objects/aliases/State, with selected
   source mappings and company vocabulary. Preserve exact identifiers, revisions and event times;
   keep measurement units/intervals where the source contains them.
8. **Sparse input must still work:** a single reply must receive targeted review without waiting for
   the ordinary five-batch Learning cadence. Voluntary reports also need a bounded due trigger.
9. **No blanket permission widening:** prepare the initial questions inside an authorized team visibility
   scope. A question derived from broader private input needs separately validated recipient-scoped
   preparation, not merely hidden citations.
10. **Quality across the whole exchange:** improve inquiry selection, human-question wording and
    answer interpretation together. Edit the active prompts where needed and independently evaluate
    the resulting answers and directions. Reuse existing Learning rather than adding a separate
    research or critic service merely to score its questions.

These are proposed choices for this implementation, not changes to existing runtime policy.

## 3. Ownership and delivery order

| Tranche | Deliverable | Depends on | Primary owner |
| --- | --- | --- | --- |
| P0 | Pinned candidate, source/participant inventory and first fixture | Existing review | Implementation lead + participating team |
| P1 | General human inquiry core through native intake and reassessment | P0 | Semantic/backend |
| P1Q | Inquiry quality, active prompt changes and answer-value qualification | P0 cases; P1 native contract for complete proof | Learning + independent company reviewer |
| P2 | Durable interaction state and attention policy | P1 core gate | Backend |
| P3 | Reliable asynchronous report-to-Learning processing | P1; P2 for issued reply events | Backend/runtime |
| P4 | Enabled team composition and complete text experience | P2–P3 | Runtime + frontend |
| P5 | Selected company source through current native custody | P0 inventory; P1 for final loop | Integration |
| P6 | Optional reviewed voice/media and offline recovery where needed | P4 text gate; evidenced capture need | Frontend + backend |
| P7 | Useful understanding, coordination and outcome feedback | P3–P5; no P6 dependency | Product + semantic/backend |
| P8 | Held-out semantic, real-user and deployment qualification | P1–P5, P1Q and P7; P6 only if selected | Implementation lead + participating team |

The source mapping in P5 can advance while P1–P4 are being built. It must not introduce a second
Evidence writer. P7's product copy and reading expectations can be designed early; its saved outputs
must come from completed native results.

The core delivery sequence is P0 → P1 → P2/P3 → P4, with P5 source work alongside it, then P7/P8.
P1Q begins with P0's cases and follows the native P1 implementation. Interface/worker development
may proceed alongside it. Complete G1Q before expanding to direct employee questioning, then
validate actual answer value and burden with people in P8. Mechanical success does not prove quality.
P6 is a conditional branch. A team that can contribute through text and existing sources can
complete P8 without recording audio, implementing offline media storage or adding a plant connector.

Do not assign a delivery date before P1 exposes the actual core changes and P0 identifies the
company's sources, languages, devices and hosting constraints. Calendar estimates from the older,
broader plan do not describe this corrected scope.

## 4. P0 — Settle the baseline and define the first real workflow

### Work

- Inventory the consolidated commit plus the existing owner's dirty changes. The earlier review
  found pending source authorization, document signal interpretation, historical Ask/inquiry reads
  and preservation updates. Retain or exclude each deliberately; do not reset the worktree.
- Create the implementation branch from the selected revision, with the normal codex/ prefix.
  Map incoming behavior and assertions if those follow-ups are integrated. Run the required
  consolidation preservation gate on that integration; no unrelated cleanup audit.
- Select the first company situation and original source. For Alpen, begin with a suitable release,
  engineering coordination or decision-context case in already available records. Identify who
  knows the missing context and who needs the result. Do not assume any illustrative incident occurred.
- Obtain a source sample and a small set of past situations for later authorized qualification.
  Until available, use a clearly synthetic fixture for mechanical development.
- Record language, device, timezone/working hours, connectivity and identity/access scopes.
  Identify a relevant practitioner and a colleague who needs the knowledge as distinct authenticated
  users; do not treat a manager or ticket owner as the default expert without supporting evidence.
- Record baseline effort: how the team currently reconstructs context, explains decisions or
  coordinates work. Agree what a useful improvement would look like.
- Choose the smallest required adaptations. Existing sources and text are the starting assumption;
  add voice, offline support or industry-specific mapping only for an evidenced workflow need.
- Treat Alpen's existing human pauses and closed allowances as unchanged. Using Alpen as a validation
  context does not authorize contact, new inference or continuation of any prior run.

### Gate G0

One frozen candidate, one complete synthetic case, a list of actual company dependencies and an
explicit list of unverified production assumptions. Existing pauses and allowances remain untouched.
Missing participant/source access does not block the provider-free core; it blocks claims of live usefulness.

## 5. P1 — Generalize the human inquiry core

### Existing code to change

| Boundary | Current owner | Planned change |
| --- | --- | --- |
| Typed question and recipient semantics | [capability inquiries](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:18) | Extract a reusable human-question type/validator; retain capability assessment as its own contract. |
| Preparation, reads, publication and replay | [scientific Learning](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:368) | Issue recipients outside capability_need; bind a proposed question to its admitted inquiry; carry raw reply context into targeted reconsideration. |
| Model-facing authoring and correction | [Learning wire](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_wire.py:348), [typed material](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_material.py:262), [native provider](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/codex_cli.py:1) | Update conditional schema, decoder, instructions and all current single/batched context builders together. Preserve historical decoding. |
| Question read, answer custody and review | [capability coordinator](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/capability_inquiries.py:82) | Extract shared behavior into a proposed HumanInquiryService; make capability requests delegate to it. |
| Human source attribution | [report writer](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/human_goal_evidence.py:37), [signal catalog resolver](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/evidence/signal_types.py:57), [signal definitions](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/evidence/signal_types.md:1) | Add a distinct generic inquiry-answer kind with attributed-report semantics; retain the original source kinds and payloads. |
| Active composition/callers | [composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/compose.py:578), [capability request caller](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/capability_requests.py:825) | Compose one shared service and preserve request-specific assessment behavior. |

Proposed new module owners are `/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/human_inquiries.py` and
`/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/human_inquiries.py`. These names describe future files, not existing modules.

### Core contract

Reuse the current human-question fields: question, condition/missing information, recipient Object,
routing explanation and quoted responsibility/participation evidence. Extend only where the native
core proves a missing field. The host binds the canonical inquiry, frozen input and originating run.
The model never manufactures an inquiry identifier, recipient login, permission or processing grant.

The generic answer command contains a client retry key, issued question reference, exact response
text and optional correction reference. Actor and tenant come from the authenticated session.
Capability/Goal references are optional context, not prerequisites.

For a new native contract version, update the installed readers/writers and any version-allowlist
migration required by current tables. This narrowly required version migration is distinct from
building the later interaction tables. Do not edit old migration bytes.

### Behavior to implement

1. Ordinary Learning searches the available evidence before proposing a person question.
2. Recipient preparation works on the initial context and on later State/search expansion.
3. The proposal is validated and admitted using existing inquiry reuse and capacity rules.
4. A named recipient can read only currently authorized question context.
5. Their answer enters immutable Evidence using the existing command conflict/idempotence behavior.
6. The original native identity/Assimilation path processes it.
7. Targeted Learning reads the answer itself and the current inquiry. It can resolve, revise,
   retain uncertainty or ask a smaller follow-up. No-State-change answers must not disappear.
8. Capability-request callers continue to reassess the exact current requested capability.

A resolved or superseded question must not erase a late factual contribution. Preserve the old
question reference; if the user still has reporting authority, save the answer as an attributed late
report and review its relevance without automatically reopening the inquiry. If reporting access is
gone, refuse disclosure/submission and keep the user's local draft for a permitted return.

### Gate G1 — Before inbox/voice/persistence expansion

Extend the existing [native capability loop fixture](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/capabilities/test_inquiry_loop.py:754)
with an ordinary investigation that has no CapabilityNeed and no Goal.

Prove the successful flow, an incomplete answer, a rejected premise, an answer with no State delta,
an explicitly corrected recipient/model request within its allowed correction budget, and a
corrected human report. Prove same-inquiry reuse, versioned prior capability behavior and cold replay.
Wrong actor/foreign input/missing allowance controls remain, but rejection-only tests do not close G1.

No new human interaction queue, elaborate UI or media subsystem is implemented before this passes.

### P1Q — Generate valuable inquiries, answers and directions

Evaluate three distinct judgments: **what is worth understanding; what to ask next; what the answer
changes**. The employee should receive the next useful question, not the whole research brief.

The reviewed baseline already prioritizes consequential unknowns, grounded discovery, competing
explanations and useful inquiry resumption. Preserve these strengths. The
[prior Alpen inquiry report](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/docs/reports/capability-inquiry-alpen-live-20261023.md:101)
also records a long, compound first question and unqualified employee burden. Include that failure
family in the evaluation; existing instructions do not establish optimal question quality.

#### Prompt changes and their actual owners

| Judgment | Required improvement | Existing owner |
| --- | --- | --- |
| Select an inquiry | Compare worthwhile gaps; identify the belief, expectation, decision or unexplained observation that different answers could change. Preserve exploratory value when immediate payoff is unknown. | [discovery instructions](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:8723), [inquiry policy](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/prompts.py:26) |
| Select the evidence step | Decide whether a source read, someone's experience, a future observation or an experiment would help most. Retrieval failure does not establish that only a person knows. | [Learning selection guidance](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:8882) and current native effect policy |
| Ask the person | Use a supported observation, a qualified premise, a relevant person and one primary answerable question. Invite correction and unexpected explanations; avoid leading or compound questionnaires. | [native human-question guidance](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_wire.py:454), generalized by P1 |
| Interpret and continue | Identify what the reply supports, contradicts or leaves unknown. Revise the account and remaining need; choose a useful follow-up, observation, improvement hypothesis or justified stop. | [native effect instructions](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_wire.py:826), inquiry working_state/next_needed and targeted reply review |

Trace the selected renderer and actual delivered request before editing. The native pass assembles
discovery/effect instructions in
[the provider](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/codex_cli.py:5549).
Editing a similarly named legacy prompt can miss that path. Keep active single/batched renderers,
schemas and validators aligned; version intentional prompt changes and preserve historical requests.
Do not repin or resume paused Alpen runs. Changing prose alone cannot bypass the capability-only
schema restriction that P1 removes.

Use existing why_useful, reason, question, routing_reason, working_state, next_needed and resolution
fields for concise explanations. Add a typed field only for an evidenced consumer need; do not
require a large self-grading form. Host checks enforce references, permission and contact limits;
they cannot guarantee insight. Avoid fixed question/alternative quotas, mandatory immediate ROI and
invented numeric value scores.

#### Question-writing requirements

- Anchor in a supported observation without asserting its cause. Let the person reject the premise.
- Ask the smallest question whose answer could change the explanation or next step. Request firsthand
  experience, an example, a decision criterion, constraint or exception when relevant, not all at once.
- Choose a relevant witness or practitioner; do not default to a manager or ask anyone to speculate.
- Use available records where useful and avoid questions already answered. Include discovery of
  successful practices and opportunities, not only problems or existing work requests.
- Adapt follow-ups to the actual reply, including “I don't know,” referral, contradiction or surprise.
  Stop or wait when another question is not worth the person's effort; retain the unresolved need.

Hypothetical Alpen-style example: a completion record precedes release. “Why was testing blocking
release, and how should we fix this?” assumes a cause and asks too much. A better first question is:
“The issue was marked complete before the release. What still needed to happen before it could ship?”
An answer about an undocumented compatibility check can motivate a focused question about how that
requirement is communicated. Making the dependency visible earlier is then a possible improvement
to evaluate, not an automatically established solution or authorized action.

#### Gate G1Q — Prove answer value, not question volume

1. Separate information available at inquiry time from later answers/outcomes. Prepare development
   and held-out cases covering valuable unknowns, effective practices, misleading premises,
   already-answered questions, uncertain responsibility, conflicting accounts and incomplete replies.
2. Verify actual prompt rendering and the native contract mechanically. Then compare baseline and
   candidate under matched sources, model settings and budgets in a separately authorized run.
   Each system chooses its inquiry, recipient and follow-up; do not supply the desired result.
3. Use an independent reviewer to assess groundedness, significance or explanatory potential,
   recipient fit, answerability, neutrality and effort. Assess missed valuable inquiries as well as
   needless questions; writing style alone does not establish value.
4. Continue through realistic replies and native reconsideration. Do not fabricate a perfect answer
   for whichever question was generated. Authored or simulated replies prove controlled cases;
   real employee proof must establish actual answerability, effort and useful knowledge gained.
5. Inspect the downstream account and direction: a relevant constraint discovered, assumption
   corrected, events connected, testable improvement identified, or justified conclusion that no
   action is warranted. Require source support and explicit remaining uncertainty. Counts of
   questions, replies and closed inquiries are secondary measures.
6. Define case expectations and pilot thresholds before inspecting candidate results. Promote a
   prompt change only when matched evidence supports better useful outcomes without unacceptable
   burden, missed opportunities or regressions. A tie or inconclusive result is not improvement.

Reuse current inquiry-selectivity and native Learning harnesses; add the missing human-question and
reply-to-direction cases. Keep evaluation expectations outside model context. Prompt-string tests
and valid typed output prove delivery/mechanics, not semantic quality. Prompt releases remain
versioned engineering changes; autonomous runtime prompt rewriting is outside this plan.

## 6. P2 — Persist the minimum interaction state and enforce attention limits

### Storage and contract

After G1, add one forward migration under the existing semantic_runs schema:

- `human_requests`: a projection keyed by host-issued request ID, linked to canonical inquiry and
  originating Learning result; recipient, immutable question/input revision references, current
  interaction state, next eligible time and revision for conditional updates.
- `human_request_events`: append-only command receipts for issuance, answer linkage, snooze,
  decline, referral and disposition. Store command ID and payload digest; exact replay returns
  the same result, changed payload conflicts. Answer text remains in Evidence, referenced by ID.

These two tables own interaction and delivery history only. Existing jobs, journals and inquiry/State
records own processing and semantic outcomes. A unique issuance identity prevents replay from
creating another request; a transactionally enforced open-request constraint prevents simultaneous
duplicates for the same inquiry/recipient in the same tenant and access context.

Do not store a second copy of source bodies or a mutable “true answer” in either table.

### State behavior

| Event | Interaction result | Semantic result |
| --- | --- | --- |
| Question issued and admitted by policy | Available to its named person | Inquiry remains open |
| Person snoozes | Next eligible time changes | No truth claim |
| Person declines | No repeated automatic prompt for that request | Inquiry remains unresolved |
| Person says “I do not know” | Reply saved; same question is not automatically repeated | Missing knowledge remains explicit |
| Person names someone else | Referral saved for review | New recipient requires fresh eligibility/access checks |
| Answer saved | Answered, processing pending | No automatic resolution |
| Partial answer processed | Old answer retained; a distinct useful follow-up may be issued | Inquiry can remain open with a revised remaining need |
| Inquiry closes or input is withdrawn | Pending request becomes obsolete/unavailable | Historical authorized receipts remain |
| Report corrected | New Evidence links to old report | Native processing revises dependent understanding |

A newer question does not rewrite the exact question someone previously answered.

### Attention policy

Let Learning explain usefulness; let code enforce contact limits. The policy checks:

- The question is still unresolved and not answerable from already available evidence.
- It concerns a named operational uncertainty or practice worth understanding.
- A grounded candidate is eligible and can receive the complete question basis.
- No equivalent active request already exists.
- The configured per-person allowance and contact window permit presentation/notification.
- A prior decline, snooze or no-progress answer has been respected.
- A newer record has not made the question obsolete.

Start with one outstanding question per person, a small team-configured daily allowance and an
agreed check-in window as proposed pilot defaults. The participating team may choose different values.
Apply the same limit to follow-ups. Do not fake a precise financial value score.

Passive inbox availability, an unread marker and an interruption are different events. Count
notifications once at issuance/delivery; reopening the screen or retrying a GET is not a new contact.

### Gate G2

Concurrent issuances do not duplicate requests; repeated control actions replay safely; stale
actions receive actionable feedback. Snooze/decline/referral survive restart. Existing answers,
available sources or a resolved inquiry suppress unnecessary contact. A valid corrected referral
can complete the successful flow with the new eligible person.

## 7. P3 — Close the asynchronous processing loop

### Processing path

```text
authenticated submission
    → commit original Evidence + answer-link receipt atomically
    → return saved/processing-pending
    → claim the existing held native intake route
    → complete identity and Assimilation
    → run targeted inquiry review using the saved answer
    → persist native outcome
    → expose authorized result to the employee and other permitted readers
```

General observations use the existing
[feedback endpoint](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/feedback.py:15) and
[feedback command](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_clarifications.py:72).
Add optional subject/event-time/correction metadata only where needed; exact text remains intact.
A report about another person's statement must retain the submitter and the quoted speaker separately.

### Concrete worker changes

- Make the processing obligation durable in the same transaction as answer custody/linkage.
  Derive a stable native review command from tenant, answer Evidence ID and original inquiry context.
- Discover unfinished replies from durable linkage plus native completion receipts. Reuse current
  lease/advisory-lock and batch ownership mechanisms; do not create a second general job framework.
- The native pipeline owns its stage. Never enqueue both an independent Assimilation consumer and
  a competing ad hoc processor for the same held route.
- A worker carries the original authorized processing scope and rechecks current grants before
  dispatch. The employee identity remains report attribution, not a substituted Learning principal.
- Reuse completed intake when retrying review. Reuse completed review when rebuilding presentation.
  A failure after persistence but before HTTP acknowledgement must not lose work.
- Keep failures, exhausted budgets, human pauses and explicit recovery states visible. Retry only
  where existing workflow semantics permit it; a new answer is not permission to resume an old run.
- Give linked answers targeted review without waiting for the default five completed batches.
  For a voluntary report, use a bounded due trigger on the existing Learning work/frontier so sparse
  company activity does not leave it waiting indefinitely. Preserve unrelated checkpoints and fair maintenance work.
- Keep “saved,” “awaiting permitted processing,” “needs recovery,” “processed without change” and
  “understanding updated” distinct. Never return a success explanation before the native result exists.

Relevant owners are [the native runner](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/shared_identity_batch.py:874),
[Learning worker](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/learning_worker.py:38),
[current automation](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/pilot_worker.py:1) and the extracted shared inquiry service.
The current automation explicitly does not dispatch intake; this boundary needs actual wiring.

### Gate G3

Inject interruption at each durable handoff: after answer save, after intake completion, after
review publication and before result presentation. Restart and complete successfully without
duplicate Evidence or duplicate completed model work. Preserve blocked/paused jobs. Show that one
answer and one voluntary report are processed when no further company records arrive.

Measure full operation cost/latency for the changed path at the agreed history size. A short output
or a tiny fixture is not a performance proof; unrelated optimization is outside this tranche.

## 8. P4 — Ship the smallest team text experience

### Backend/API

Reuse existing session protection, current actor lookup and JSON/command handling. Proposed native
routes:

| Route | Behavior |
| --- | --- |
| GET /human-questions | Current authorized user's available requests; bounded pagination; no model call |
| GET /human-questions/{id} | Exact issued question, permitted basis and current interaction state |
| POST /human-questions/{id}/replies | Typed answer/correction; return durable Evidence receipt immediately |
| POST /human-questions/{id}/actions | Typed snooze, decline or referral with command ID and expected revision |
| GET /human-reports/{evidence_id}/status | Authorized durable processing state and completed-result reference |
| POST /ask/feedback | Reuse existing route for voluntary observations; no fabricated inquiry or Goal |

Path names are proposed; use the current router conventions when implementing them. No read handler
spends model allowance. Authorization is recomputed on reads, writes and recovered sessions.

Add the new HTTP adapter at the product/app boundary. Reuse the
[current request UI](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/web/src/app/CapabilityRequests.tsx:312),
[Ask conversation](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/web/src/app/GoalConversation.tsx:238) and
[product mounting](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/goals.py:2762) where behavior matches; do not duplicate the
whole Requests feature. A proposed HumanQuestions component can live at
`/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/web/src/app/HumanQuestions.tsx`.

### Employee journey

1. Open a question from Home or a stable authenticated deep link.
2. Read one question, a brief reason and an optional authorized source.
3. Answer, say “I don't know,” nominate a colleague, defer or decline.
4. Receive an immediate saved receipt and keep a readable copy.
5. Return later to the actual result: changed understanding, remaining uncertainty or no change.
6. Correct a previous answer without deleting its history.
7. Use “Share something” for an observation that Fyralis did not ask about.

Keep text drafts across source inspection, navigation, network failure and session refresh. Keep them
isolated by user/tenant; a pending report cannot be submitted under the next person who logs in.
An expired session requires reauthentication before retry, followed by current permission checks.
These ordinary text-recovery requirements do not imply a full offline media subsystem.

### Team composition

The existing [team config](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/scripts/company_host_config.py:1) and
[verified launcher](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/scripts/serve_company_preview.py:569) intentionally enforce read-only mode.
Introduce an explicitly enabled composition while preserving that mode.

Define a server-owned employee reporting grant separate from company-goal declaration/decision
rights. Define separately scoped processing and Ask allowances. A shared worker process must not
imply a shared superuser Principal. Initial questions use an authorized team research scope that both
the worker and recipient are permitted to read.

Compose the web host, selected existing source runtime and bounded native processing runner as one
installed release. Prove the actual composition; do not infer runnable workers from a role catalog
or a Helm template. Bind only the roles/services needed by the chosen source.

### Gate G4

Two distinct employee sessions complete question → answer → processed result → colleague read.
A third unauthorized user cannot read the question or report. Withdrawal/restoration and restart
behave correctly. A disabled model does not block permitted report saving; it does block reasoning.
On phone and desktop, drafts, error recovery, source return and account switching work through the
actual HTTP boundary.

## 9. P5 — Use the selected company's evidence sources

Start this inventory/mapping after P0; final source-to-human proof uses G1–G4.

1. Reuse an already supported source containing the chosen company's records: issues, conversations,
   documents, meeting transcripts or sheets as appropriate. For an initial Alpen case, reuse suitable
   authorized existing context before adding integrations. Verify the selected source's actual status;
   connector presence alone does not establish current company ingestion.
2. Add an adapter only if a necessary source cannot use an existing route. A bounded CSV/XLSX importer
   is one manufacturing adaptation, not a requirement for the shared core. It must use existing raw
   custody and canonical admission; local file reading alone is not durable source integration.
3. Preserve source identity, revision and original file/record reference. For a pilot importer,
   use explicit source configuration plus stable row/event keys and a digest; exact retry is a replay.
4. Preserve stable company entity identifiers/aliases, revisions, event times, authors and access.
   Digital-company examples include repository, release, issue and project references. Plant examples
   add equipment, shift, batch/heat/lot, units and measurement intervals when relevant. A recorded
   status or time does not by itself establish why an event happened.
5. Validate the chosen source's types and required fields before admission. Return actionable
   correction feedback; a corrected import must succeed without duplicating accepted records.
6. Use current Objects and State for company relationships. Calculations and unit conversion belong
   in deterministic parsing/analysis with original ranges retained, not guessed by the model.
7. Admit selected records and useful summaries. Avoid adding broad source coverage before the first
   knowledge-discovery loop works. Process-historian integration is a separately evidenced plant need.

Relevant owners are [source composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/source_onboarding_runtime.py:126),
[normalization](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/raw_normalizer.py:107),
[canonical admission](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/ingestion/coordinator.py:68), the chosen source adapter and the
native signal catalog. A new adapter must also have current descriptor/authority mapping and
correction/revocation semantics.

### Gate G5

Original sample → normalized record → correct company/entity/episode identity → observed State →
ordinary Learning question → real native reply processing. Verify corrected source revisions,
duplicates, event/time boundaries, required source fields, unsupported records and current access. Actual
provider credentials, incremental delivery and revocation are separate live-source gates.

## 10. P6 — Optional voice, media and offline adaptations

Select this tranche only where P0 or real-user evaluation establishes a capture need. It can help
digital teams as well as plant workers. It is not on the default text release's critical path.
Use the successful text flow as the canonical submission path. If a selected deployment requires
voice/offline capture, its release must pass G6; otherwise record the unsupported mode clearly.

- Add explicit start/stop recording or audio upload in the existing employee composer.
- Store raw media in the current authorized artifact/custody system. Keep a stable upload ID and
  content digest so interrupted retries do not create unrelated captures.
- Run transcription as a bounded authorized job. Preserve original audio, language, extraction
  version and time spans; an automatic transcript is derived content.
- Let the employee review/correct and confirm the text before it is submitted as their report.
  Keep machine transcript, confirmed wording and later corrections distinguishable.
- Bind attachments and derived transcripts to the same tenant, actor and current access. A recording
  containing another person's speech does not authenticate that person.
- Recover interrupted uploads without silently sending partial audio. Expose pending/failed states;
  reuse the original upload and request identity after reauthentication.
- On a shared device, isolate pending captures by account and provide explicit discard. Agree
  retention/local-storage behavior for the actual device before enabling offline capture.
- If photography/scanned logs are essential to the selected source, add a separate OCR/extraction
  gate with the same original/correction discipline. Do not label an unsupported photo “processed.”

The current [Telegram media boundary](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/connectors/telegram_media.py:272) and existing
meeting transcripts do not implement this full recording/review/sync journey. Avoid creating a
separate “voice memory”; confirmed text and media provenance enter the same Evidence/intake loop.

### Gate G6 — Required only for a selected capture adaptation

An employee on the intended device records an explanation, corrects a wrong project or equipment name,
submits once across a dropped connection and sees it change the linked inquiry. Another permitted
employee can inspect the confirmed wording and accessible original. Test the actual noise/language
conditions; provider-free transcript fixtures prove mechanics only.

## 11. P7 — Return useful understanding and support decisions

- Project the latest authorized inquiry working_state/next_needed and native result into the
  existing Home/Goal/Ask experience. Show what the contribution changed and link the original.
- Use a short result shape: **what we learned; supporting reports/records; what remains uncertain;
  where it matters next**. Avoid producing an extra narrative merely because a report was saved.
- When an answer suggests improvement, distinguish the supported finding, possible intervention,
  remaining assumption and observation that would test it. Better understanding may justify a new
  investigation or no action; do not force every answer into a recommendation.
- Keep decision rationale, dependencies, effective practices and handovers anchored to the relevant
  people, projects, systems or events. Include opportunities discovered without a failure or work request.
  No new generic dashboard is required.
- A later contradiction should narrow or replace the current claim through existing State/Learning,
  while preserving the earlier report. Explain the changed scope to current readers.
- Where an adopted Goal exists, reuse decisions, expectations and
  [outcome assessment](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_outcomes.py:52). Link the action, expected observation
  and later source. Otherwise, keep the lesson and subsequent observations in ordinary State/inquiry
  history; do not manufacture a Goal to satisfy a UI.
- Keep any future external task/message execution in existing authorized Work paths. This plan does
  not resume the independently deferred Work consolidation.

### Gate G7

A second person understands a dependency, reconstructs a decision or coordinates work using the updated explanation and
sources. A later conflicting record corrects the answer. For a genuine intervention, the system
distinguishes a proposed action, accepted decision, reported execution and measured outcome.
A closed task alone is not evidence of operational improvement.

## 12. P8 — Qualify the actual release and company value

### Mechanical acceptance scenario

Use one authored mechanical scenario across all components, without a fabricated capability or Goal:

1. Admit an original company record and grounded responsibility/participant evidence.
2. Learning finds a material uncertainty and inspects available sources.
3. It issues a useful question to the relevant person; attention policy admits it.
4. The person reads permitted context and gives an answer that corrects the premise.
5. Saving completes before inference. Stop/restart the processing host.
6. Intake and targeted review reuse saved work and revise the remaining need.
7. A permitted follow-up obtains the missing detail.
8. Another employee asks about the situation and gets the revised, source-backed understanding.
9. A later contradiction or corrected source narrows the explanation.
10. Repeat submission, withdraw/restore permission and replay after restart without duplicate effects
    or reopened human pauses.

Use authored model outputs first. Then qualify autonomous selection and reasoning on held-out cases.
The model must not be supplied the intended missing fact, recipient and conclusion in that latter
qualification. Include “no question needed,” incorrect source premise, wrong historical owner,
conflicting accounts, successful workaround, and a consequential detail absent from digital records.

### Validation examples and scope

| Context | Illustrative anchor and missing knowledge | Proof required |
| --- | --- | --- |
| Alpen / digital company | A release or issue record prompts discovery of an undocumented dependency or decision rationale | Shared text core first, using synthetic cases before any separately authorized real-company run; the missing fact/person/conclusion are not supplied in autonomous qualification. |
| Another digital-company workflow | A routine successful handoff reveals an informal coordination practice | The same core discovers useful practices without requiring a failure, factory concept, capability request or Goal. |
| Steel or cement | A production or maintenance record prompts an explanation of a delay or workaround | Reuse the shared core; qualify the selected plant source/terminology and voice/offline adaptations only if needed. |

These are hypothetical case shapes, not observed customer facts. A later cross-context case should
exercise the same contracts without a new sector-specific research path or semantic store.

### Deployment acceptance

- Install one pinned source/frontend/schema artifact; confirm the configured workers are runnable.
- Rehearse migration and backup restore on the intended environment before upgrading company data.
- Prove named-user isolation, credential withdrawal/restoration and restricted source access.
- Prove budget exhaustion, provider outage, host restart and paused processing with report retention.
- Check actual HTTPS, original storage, source-delivery recovery and monitored queue age. Include
  media/offline recovery only when the deployment enables those modes.
- Measure the complete loop at agreed company data/history and concurrent-user volume. Include
  original reads, authorization, processing and persistence, not just model latency.
- Keep a support owner and recovery runbook. Alert on lost/stuck intake, unprocessed answers,
  repeated failed reviews, source lag and exhausted allowance.

A proposed online text-save target is p95 within two seconds at the agreed load, excluding audio
upload and reasoning. Set an explicit report-to-review target after measuring the existing native
loop on the selected workload; do not promise immediate analysis based on a fast save receipt.
Paused states are displayed as paused and are not misreported as meeting the processing target.

### User/value acceptance

In an initially reviewed pilot, measure question usefulness, answer effort, avoidable repeats,
new consequential knowledge, decision-context/coordination effort and the contribution to actual
decisions. Compare with the baseline captured in P0. Also record cost per useful completed loop.

Agree pass/hold criteria before the prospective pilot. Unauthorized disclosure, lost accepted
reports, uncontrolled repeated contact or broken pauses block progression. Persistently unhelpful
questions require a focused correction and requalification, not a larger unattended run.

Readiness is for the named company, sources, devices, languages and workflow. Alpen is the preferred
first validation context, not a claim of current authorization or readiness. Extend to another
company or workflow with the same core and new contextual evidence. Steel/cement readiness requires
its selected adaptations and site proof; it is not the completion condition for the general capability.

## 13. Executable proof and cleanup

### Scope of verification

The following existing harnesses are starting points, not a command to rerun all suites now:

| Changed behavior | Reusable proof owner |
| --- | --- |
| Native question, answer, correction and reassessment | [capability loop](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/capabilities/test_inquiry_loop.py:754) |
| Human report attribution, correction and returning session | [human feedback](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/product/test_product_human_feedback.py:45) |
| Inquiry current/historical authority | [historical inquiry authorization](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/semantic_loop/test_historical_inquiry_authorization.py:1) |
| Ordinary native Learning and bounded continuation | [native Learning](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/semantic_loop/test_native_learning_pass.py:1), [backlog recovery](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/app/test_learning_worker_backlog.py:1) |
| No starvation when adding a due trigger | [Learning work selection](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/semantic_loop/test_learning_work.py:1) |
| Release provenance and compatibility | [release tests](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/product/test_company_release.py:1) |
| Source-to-outcome feedback | [outcome flow](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/goals/test_goal_outcome_source_flow.py:133) |

Each tranche begins with its smallest failing native regression and finishes with the successful
corrected lifecycle plus relevant authorization/recovery controls. Add focused make targets for
the new core, interaction/worker and product flows only when their tests exist.

Changes to public native contracts require the current architecture/contract snapshot checks.
Consolidation changes require the preserved behavior mapping and consolidation gate.
Before any separately authorized paid Learning run, require the repository's current Learning
audit and a passing source-bound gate in that runner. Hashes alone are not proof; the runner must
validate a passing result for the actual source, contracts, configuration and test inputs.
Apply the same stale/missing-proof refusal before separately authorized transcription, source or
external-effect dispatch, using the gate for that affected runner. A passing gate is never a grant
of credentials, contact permission or spending authority.

Mechanical proof, model judgment, real source/device behavior and production operation must be
reported separately. Nothing in this plan grants model spend, contact, production migration,
deployment or permission to reopen a paused run.

### Replacement lifecycle

| Category | Add/modify | Preserve/retire |
| --- | --- | --- |
| Runtime | Shared HumanInquiryService, ordinary recipient issuance, processing composition and attention gate | Preserve current Learning/Assimilation; retire duplicate active capability-only question logic after delegation passes. |
| Contracts | General question/reply/control DTOs; typed native schema, parsing and material delivery | Preserve versioned historical readers and capability assessment. No unchecked fields appended after typed construction. |
| Schema | Required contract-version addition in P1; minimal interaction projection/events after G1 | Preserve all original migration bytes, Evidence, investigation and State schemas unless a proven boundary needs an additive change. |
| Configuration | Explicit team reporting/processing grants, bounded cadence/contact policy and selected source | Preserve read-only release, existing grants, budgets and pauses. No implicit enabled defaults. |
| Product | Small question/capture view and status/result return; voice/media only when selected | Preserve existing Home/Goals/Ask, capability Requests, drafts, source return and saved history. |
| Sources | Selected company sources; only evidenced missing adapters or capture extraction | Preserve native acquisition/custody and single canonical writer. |
| Proof/artifacts | Source-pinned native gates, semantic cases and deployment/user receipts; field proof when selected | Preserve failed runs and historical evidence; never relabel old proof as current. |
| Documentation | Meaningful current/journey changes during implementation; accepted decisions and explicit deferrals only | This planning pass does not alter current runtime status or create a new agreed deferral. |

Semantic/backend owns the extraction and cleanup. The cleanup gate is: ordinary and capability
callers both use the shared active path, source searches find no accidental obsolete writer, all
affected native correction/authorization/replay checks pass, and current contract snapshots agree.
Old immutable receipt readers remain explicitly historical, with their own retention/removal gate.

Before merging, inventory every affected producer, consumer, composition root, CLI, evaluation
adapter, script, public snapshot and test assertion. Do not remove tests merely because a file or
contract moved. No application implementation starts solely to satisfy planning paperwork.

## 14. First implementation assignment

Start with P1 and its P1Q prompt/case work: generalize the existing native human-inquiry loop and prove G1 on a synthetic
digital-company case with two distinct people, no CapabilityNeed and no Goal. Use an Alpen-style
release/dependency situation without claiming it is a real incident. Preserve the existing
capability-request loop and historical replay; keep industry-specific identifiers outside the shared contract.

The first deliverable is a small reviewable runtime/prompt change, a source-bound provider-free proof
bundle and the matched quality evaluation cases. G1Q semantic results remain separately unverified
until an authorized evaluation runs; mechanical success must not be labelled high-quality inquiry generation.
Only after that core works should the team add the interaction tables, asynchronous production
wiring, employee UI and useful result feedback in the order above. Voice, offline media and new
industry connectors remain optional adaptations unless the selected workflow requires them.
