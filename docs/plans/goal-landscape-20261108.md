Method: dual-agent (A: `/root/goal_landscape_design_review` · B: `/root/goal_landscape_evidence_review`).

# Expanded Goal: understand the landscape, then act

2026-11-08. Audit and proposed implementation plan. **No product implementation is authorized or
performed by this document.** The founder requested deep analysis and the best plan forward.

The main problem is that the page still makes the founder assemble the landscape. It presents
position, checks, work, requests and evidence, but leaves too much interpretation between them.
The next iteration should make the understanding visible before asking the founder to explore.

## Evidence and judgment boundary

The two reviewers worked independently. Assessment A completed before the parent read Assessment B's
detector findings. Both inspected current working source and bounded saved data. A also inspected
the authored mixed-state Acme scenario. B read four saved Goal Focus records and inspected older
desktop/phone captures strictly as historical baselines. The parent independently traced native
brief generation, frontend consumers and arrival behavior. The eight pinned source files remained
unchanged during this audit: [fingerprints](../reports/artifacts/goal-landscape-audit-20261108/source-inspected.json).

- [Independent design review](../reports/artifacts/goal-landscape-audit-20261108/assessment-a.md).
- [Independent detector/data/contract review](../reports/artifacts/goal-landscape-audit-20261108/assessment-b.md).
- [Saved sample metadata](../reports/artifacts/goal-landscape-audit-20261108/data-sample-summary.json).
- [Native producer/consumer evidence](../reports/artifacts/goal-landscape-audit-20261108/source-evidence.json).

**Current rendered UX audit: Incomplete.** Both reviewers' browser inventories returned `Local
browser use is disabled in Work settings`. There is no new screenshot, live interaction, console,
network, axe, geometry, phone, performance or founder-comprehension verdict. Static source and
saved data support the findings below; their effects on comprehension are hypotheses to validate.
No application tests, UI/backend changes, company commands, model calls, paused continuations,
database copies, deployments or existing-tab resets occurred.

## What the founder must understand

The primary user is an overloaded Founder/CEO who does not want to reconstruct a company map from
Slack, email, Jira and other fragmented sources. Their default preference is explain and recommend;
they initiate work. Industry, company stage and size remain open. The current Goal-centered
navigation is useful incumbent structure, not an irreversible product constraint.

The page should answer these questions through one coherent reading path:

1. What outcome are we pursuing, including material scope and constraints?
2. What is actually established, and how current or limited is that understanding?
3. What remains unfinished, blocked or unverified?
4. Does something specifically need me, and what would my action help move forward?

Desired feeling: recognition on arrival, confidence about known facts, relief about one's actual
part, and control at action time. The emotional sequence is a design hypothesis, not observed
research. The page must also respect a founder who has nothing to do here: uncertainty is not an
assignment, and an optional draft should not become manufactured busywork.

This applies [recognition over recall](https://www.nngroup.com/articles/recognition-and-recall/):
keep relevant context recognizable rather than asking the founder to reconstruct it. The important
split in [progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) is between
everyday understanding and specialized depth. Hiding essential orientation is the wrong split.
[W3C cognitive accessibility guidance](https://www.w3.org/TR/coga-usable/#avoid-too-much-content)
also supports highlighting important content and avoiding unnecessary text and choices. These are
design principles, not proof of a specific layout or a universal four-item working-memory limit.

## What should stay

- Prominent outcome and the existing Instrument Sans/forest/neutral identity.
- Honest unknown, historical, proposed and unavailable states.
- One focused check joining its situation, exact personal request and explicitly linked work.
- The private follow-up at the end of its reading, aligned with the text.
- One contextual Ask dock, original-source reading, explicit initiation and confirmation.
- Exact Goal/version/assessment/request identities, mounted panels, drafts and return paths.

The direction is specific to Fyralis. Replacing it with a generic task dashboard would discard
useful distinctions between an evidenced opportunity, an assignment, work underway and completion.

## Four priorities

### F1 — P1: The landscape still requires reconstruction

**Evidence:** `GoalBrief.tsx:465,1626,1772`; `GoalReadingPoints.tsx:12`;
`goal-effortless.css:681`. Verified in source and saved payloads, not current rendering.

The position is a narrative, now sentence-segmented into points. The working area reveals one
selected check. Phone CSS hides the status-count navigation and initially folds the complete check
map. Sentence segmentation improves rhythm but does not distinguish established observations,
remaining requirements and unresolved verification. Default selection is a reading choice, not
evidence of priority.

**Consequence:** the founder must read, classify, remember and switch views before understanding
the whole. This inference burden matters more than the raw number of buttons. The examined docs
case has two checks; Acme has three. No >4-choice failure was established in those cases.

**Smallest direction:** keep a compact, meaningful check overview visible on both sizes, opening
the existing focused detail. Preserve the brief as the whole-goal understanding, including known
partial progress. Do not classify sentences by punctuation/keywords or equate unknown checks with
zero work. Prove whether existing brief/condition content is sufficient before adding semantic fields.

Rules: `rule/structure-before-containers`, `rule/preserve-mental-model`,
`rule/smallest-intervention`. Follow-on: Impeccable shape/layout/distill.

### F2 — P1: Trust, time and original scope need clearer separation

**Evidence:** `GoalBrief.tsx:1356,1439`; `GoalConversation.tsx:255`; `model.ts:116`.
Verified in source and a saved answer; actual user misunderstanding is untested.

The assessment date is in the closed assessment disclosure after the working content. A material
native `answer.coverage_statement` says semantic processing and search coverage are incomplete,
but the declared frontend GapRead answer contains only segments and the assessment renderer does
not display that limitation. Native `current` freshness is not proof of recent, complete knowledge.
Original goal wording can also contain historical uncertainty that a later assessment has changed.

**Smallest direction:** place the existing assessment date beside the current picture; retain
original scope as original scope. Carry native coverage through the declared typed consumer and
retain its full original. Before introducing a compact coverage badge, establish an authoritative
meaning for it: presence of a coverage statement alone does not mean coverage is incomplete, and
keyword matching must not manufacture a confidence classification. Prototype a concise, faithfully
qualified expression against the actual saved case. Full evidence/reasoning belongs at the current
picture's edge, rather than requiring traversal of unrelated working sections.

Rules: `rule/cover-reachable-states`, `rule/name-object-scope-consequence`. Follow-on:
Product Design spec and Impeccable clarify/harden.

### F3 — P1: Review can expose adoption while hiding its explanation

**Evidence:** `GoalBrief.tsx:702,787,833`; Acme scenario. Verified conditional source path;
not reproduced by live clicking during this audit.

The resting proposal is truncated at160 characters. Its rationale/full draft requires no waiting
decisions **and no personal interventions**. Adoption requires no waiting decision but does not
exclude personal interventions. Thus a personal-request Goal can expose adoption while withholding
the rationale and potentially the full proposal. Native authority is not bypassed; informed review
is incomplete.

**Smallest fix:** every recommendation review reveals the complete native proposal, rationale and
consequence. Optional sharing/draft controls can remain independently conditional. Preserve proposal
digest, version, freshness, owner-choice, acceptance, permission, confirmation and receipt guards.

First future executable gate: reproduce this exact fixture combination through GoalBrief/App,
read the complete recommendation, cancel with focus restored and zero issuance, then explicitly
confirm one correctly scoped operation. Also retain stale/mismatched rejection. No new generator.

Rules: `rule/name-object-scope-consequence`, `rule/irreversible-action-safeguard`,
`rule/one-primary-action`. Follow-on: Impeccable harden.

### F4 — P2: Existing relationships and resolution routes are underused

**Evidence:** `semantic_loop/goal_next.py:87,113`; `web/src/model.ts:129`;
`goalStructure.ts:115`; `GoalBrief.tsx:198,253`. Verified native contracts and saved examples.

Some native Action and supporting-Goal recommendations already provide `target_condition_ids`;
the simplified frontend recommendation type omits them. One saved historical suggestion has those
links. This corrects the blanket statement in earlier plans that recommendations have no native
condition binding. Questions and older stored shapes may have no binding, and should remain unbound.

Separately, the assessment can contain specific confirmation suggestions for other people. The
personal component correctly filters them out of the viewer's action controls, but ordinary reading
then loses useful information about how the uncertainty could be resolved.

**Smallest direction:** carry already-issued optional links through the actual typed consumer and
show their relationship only for the matching Goal/version/assessment and valid condition IDs.
Keep historical links qualified. Show nonpersonal intervention suggestions quietly in relevant
detail, using authorized person-name resolution. A suggested person is not an accountable owner,
an assignment, a commitment, available capacity or proof that work is underway. Never expose
another person's personal reply/issuance controls to the viewer.

Rules: `rule/name-object-scope-consequence`, `rule/one-primary-action`,
`rule/smallest-intervention`. Follow-on: Product Design spec and Impeccable clarify.

## What the saved data permits

Four bounded saved Focus examples contrast documentation, ERPC, financing and bridge coordination.
They are a convenience sample, not a population estimate or fresh verification of company reality.

| Observation | Design implication |
|---|---|
| All13 conditions are unknown; coverage is unknown. | No zero-progress claim, failed-phase coloring or completion percentage. |
| The docs brief records historical T3 publication and T2 dropdown addition. | Known partial progress must survive the unknown overall state. |
| No sampled Focus has workstreams or graph relationships. | Do not fill a visual map with invented ownership, dependencies or activity. |
| The coordination Goal has a historical, unaccepted suggestion linked to three checks. | Show supported relationships while retaining historical/unadopted standing. |
| Docs asks about retention through teardown/post-sunset cleanup; the original Goal says until sunset. | Investigate scope meaning; the renderer must not silently broaden success criteria. |
| The preview does not advertise operational Work or capability requests. | This preview cannot qualify those execution experiences. Advertised legacy booleans also do not override its no-send boundary. |

The current native brief producer already asks for a concise outcome, an evidenced whole-goal
position, dates, partial progress and honest remaining uncertainty (`goal_gap_wire.py:23–51`).
Another formatting instruction alone is not a semantic-quality guarantee. Its declared fields
should be used and reviewed before adding a separate summary subsystem.

## Proposed composition and component responsibilities

| Element | Purpose and treatment |
|---|---|
| Goal title | Recognition. Preserve concise native outcome naming and Proposed standing. |
| Outcome/description | State the actual target and material constraints. Suppress exact duplication; do not hide important qualifications simply because they occur after the first sentence. |
| Original scope & criteria | Definition and recorded intent, immediately available beside the outcome. Distinguish old qualifications from present understanding. |
| Current picture | One concise, source-backed whole-goal account of known progress, remaining gate and uncertainty. No repeated long recap elsewhere at rest. |
| Date and material limits | Help the founder judge trust before acting. Assessment time and source-event time remain different facts. |
| Compact check overview | Meaningful labels + actual state + exact request/reply markers. Visible on phone and desktop; selection opens current detail. No implied sequence or priority from native array order. |
| Your involvement | Actual pending request(s), not a task manufactured for every unknown. Preserve every independent request, including goal-wide decisions without a condition binding. |
| Selected check | Explanation, native personal input, explicitly connected work and relevant action together. Preserve the end-of-reading private follow-up. |
| Other people's suggestions | Quiet source-backed resolution routes, when available and identity-readable; never assignments or impersonation. |
| Recommendation | Full proposal/rationale at review. Link to checks only through actual native targets. Label unbound suggestions as goal-wide and keep adoption deliberate. |
| Recorded work | Existing typed links and statuses; completion remains independently assessed. Distinct work blockers remain visible. |
| Full assessment/evidence | Supporting verification beside the current picture. Keep full original, dates, citations, coverage, source access and independent conversation reading. Proposed visible label: Evidence & reasoning. |
| Goal record/history/other tools | Supporting depth. Keep real utility capabilities with clear purposes and existing guards. |
| Ask | One contextual dock. Explain beyond the overview, retain exact scope/private writing, and return to the originating place. Basic orientation must not require a new Ask call. |

The intended composition is one overview and one working surface. Use spacing, type and meaningful
state marks before new containers. Preserve the liked desktop split view as the starting prototype;
do not add four equal-sized status cards, decorative metrics, fake timelines or a chat-first page.

**Placement decision:** original scope stays with the outcome; evidence/reasoning stays with the
current picture. Both occur early in the reading sequence but answer different questions. Moving
the assessment button beside Scope & criteria alone would still leave the landscape unsynthesized.

## Entry and state behavior

| Context | Expected experience |
|---|---|
| Catalog/direct Goal entry | Give orientation first; make the relevant working detail easy to reach. |
| Explicit Home attention target | Preserve exact request selection/focus. Carry enough compact Goal context to understand the request without forcing an overview detour. Intentional scrolling is not itself a defect. |
| Return from source/Ask | Restore the actual origin, selection, scroll/focus and writing. Do not restart orientation or reopen an obsolete request. |
| Personal input pending | Show the exact request and why it matters; other requests stay independently reachable. |
| Reply/choice saved, assessment older | Acknowledge the user's completed contribution and distinguish it from reassessed Goal progress. |
| No personal request | Say so calmly. Show actual work or a warranted optional suggestion where available; do not imply that nothing is happening. |
| All checks unknown | Show the unresolved verification and retain established historical observations. |
| Stale, historical, unavailable or unassessed | Qualify the understanding before interpreting it; no false current map. Offer only permitted, explicit reads/updates. |
| Met checks, open Goal | Preserve the distinction from achieved/closed and the useful return path. |
| Closed/consolidated | Historical view, actual closure reason and recorded destination. |
| Loading/failed/permission limited | Keep admitted matching context and writing; name what is missing and provide appropriate recovery. |

## Ordered implementation plan

### 1. Establish the content and comprehension gate

Use saved docs and ERPC for hard unknown-heavy cases; use Acme/Atlas fixtures for mixed progress,
personal requests, recommendations and work. Identify outcome, known progress, unresolved condition,
personal involvement and material limits from the source. Resolve or explicitly expose the docs
sunset/teardown ambiguity. Do not silently edit saved Goal/assessment text.

Create one source-pinned, read-only composition prototype before rewriting production UI. A brief
uncoached look should let a founder describe the outcome, one established fact, the principal
unresolved requirement and whether a request is theirs. A 5–10 second exposure is a proposed testing
method, not an executed result or universal scientific threshold. Check for false conclusions too.

### 2. Correct concrete review and consumer-contract gaps

Use focused failing regressions for complete recommendation review and coverage visibility. Map the
native fields through their declared frontend contracts; preserve optional historical shapes. Add
the existing Action/Goal condition targets and prove valid same-scope linkage, missing/foreign targets
and historical qualification. Do not add a new schema, graph, worker or summary service merely for
layout. The approved task here is planning; executable work requires a follow-on instruction.

### 3. Implement one coherent overview using the proven composition

Keep current identity, native check IDs/order and focused detail. Replace parallel orientation
representations with the compact complete overview. Move evidence/reasoning beside the current
picture, keep scope beside outcome, and expose real request/work relationships. Preserve Draft
follow-up after its explanation and the sole Ask. Critical meaning must survive phone collapse.

If native brief/condition text fails the comprehension gate, name the exact missing semantic
distinction first. Prove a small source-backed representation against the hard cases before adding
runtime fields or persistence. Do not parse arbitrary prose into business judgments. Any live
generation/reassessment needs separate authority and a passing source-bound gate; this audit grants
no model spend or resumption.

### 4. Verify the affected journey and preservation boundaries

Reuse actual GoalBrief/App/native API fixtures. Verify Home → exact request → full review → explicit
correction/success → original source → contextual Ask/follow-up → original Goal/draft return. Include
the supported end-of-reading private draft and recommendation cancel/confirm flow. Prove no issuance
before confirmation, the exact accepted scope, and no permission/version/history bypass.

Cover0/1/8 checks, multiple requests, long definitions/labels, all-unknown, no-request, absent brief,
inferred intent, stale/after-decision, unavailable, met/open, closed, failed and read-only states.
No invented priority, ownership, dependency, coverage completeness or completion percentage.

When browser access is available, inspect actual saved desktop/phone renders, keyboard flow, zoom,
focus, real footer clearance, overflow and source/Ask/draft return. Use an honest interaction manifest.
Only affected application tests and TS/build are appropriate; no unrelated suite for reassurance.
Mechanical tests, source inspection and AI review do not establish founder comprehension.

### 5. Validate comprehension, then polish

Compare current and candidate on the same underlying data. Ask what outcome is pursued, what is
known, what remains, whether anything needs the viewer and what the visible action will do. A
successful click is insufficient if the founder misreads old evidence or feels obliged to do work
that is not requested. Validate interrupt/return confidence as well. Refine type/spacing/motion only
after the information model succeeds. Finish the affected surface with Impeccable polish and a
fresh scoped critique, preserving the distinction between local usability and production operation.

## Source-provisional heuristic assessment

All ten apply to this operating surface. This is a diagnostic score of source-visible affordances;
it is not a rendered UX score, confidence percentage, founder research result or release verdict.

| Heuristic | /4 | Main basis |
|---|---:|---|
| Visibility of status | 2 | Date/coverage recede; loading and saved-reply states exist. |
| Match with real-world work | 2 | Domain units still require founder translation. |
| User control and freedom | 3 | Human initiation, cancel, writing and return paths. |
| Consistency | 3 | Shared patterns, with a review-content conditional mismatch. |
| Error prevention | 3 | Native guards remain; informed review can be incomplete. |
| Recognition over recall | 2 | Whole-goal understanding still bridges hidden detail. |
| Efficiency | 3 | Exact arrivals and contextual paths; current keyboard behavior untested. |
| Minimalist design | 2 | Restraint in source, but repeated orientation work. Visuals unverified. |
| Error recovery | 3 | Specific recovery paths in source, not rerun here. |
| Contextual help | 3 | Explain and sources enrich understanding in context. |
| **Total** | **26/40** | Source-provisional, not a ship verdict. |

Persona red flags: the overloaded founder interprets before orienting; a first-timer can confuse
original criteria with current state; a distracted phone user must reopen the whole check map.
These are source-supported design risks, not observed participant behavior. Draft continuity is a
strength. No current occlusion, touch, focus-loss or performance defect is asserted without rendering.

## Alternatives considered

| Alternative | Decision |
|---|---|
| Move the assessment button beside criteria | Insufficient alone: proximity cannot synthesize understanding. |
| Expand the full assessment at the top | Preserves depth but makes the normal path text-heavy. |
| Add a dependency graph/timeline/completion percentage | Unsupported by these condition contracts and sampled data. |
| Compact truthful overview + current focused working detail | Recommended: immediate orientation while preserving useful incumbent behavior. |

## Proposed lifecycle and scope

Add or modify only the verified composition and typed consumer mappings needed by the approved
prototype. Retire the displaced orientation duplicates and obsolete selectors at implementation,
with explicit producer/consumer mapping. Preserve original records/history/evidence, requests,
private draft/receipt keys, native authority, human pauses, budgets, saved returns and unrelated
dirty work. Historical artifacts remain evidence.

No current implementation, migration, configuration, service, deployment, paid provider, DB or
connector change is made by this plan. No temporary dual architecture is proposed. If a later
semantic contract is necessary, its affected producers/consumers, compatibility owner, proof and
cleanup gate must be specified before implementation. No unagreed TODO or deferral is added.
Current/journey/learnings records are unchanged because no runtime implementation has occurred.
The decisions record now captures the founder's two accepted prototype choices below; the audit
snapshot remains an unchanged historical record of the proposal.

## Founder-confirmed prototype decisions — 2026-11-08

1. Keep the current desktop split view and add the compact overview. Preserve a visible phone
   landscape and exact working context; do not replace this with an inline-outline redesign.
2. Show another person's supported confirmation suggestion quietly in the relevant check detail.
   It remains a suggestion, with authorized identity resolution and personal action restrictions;
   it does not create ownership, an assignment or permission to act as that person.

These answers settle the prototype direction. The founder's priorities—cognitive load, immediate
understanding, human initiation and preservation—determine the implementation order above. They do
not change the plan's audit-only execution boundary or authorize paid/company activity.
