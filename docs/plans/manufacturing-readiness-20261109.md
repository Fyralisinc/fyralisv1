# Fyralis manufacturing adaptation: historical readiness inventory

Date: November 9, 2026. Status: proposed plan, not implementation or deployment authorization.
Audience: Fyralis product and engineering owners and a participating steel or cement plant.

Scope correction — 2026-11-09: learning from people is a general Fyralis capability, including for
Alpen Labs and other digital companies. This document retains the manufacturing-specific readiness
inventory for a future selected plant deployment. Its voice, offline, plant-integration and
steel/cement expansion milestones are not prerequisites for completing the shared core.

Implementation sequence: follow the
[learning-from-people implementation plan](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/learning-from-people-implementation-20261109.md).
It turns the consolidated-system review into ordered code changes, contracts, worker/API behavior,
recovery cases and executable acceptance gates. This older document remains a readiness inventory;
its original milestone numbering and timeline are not the current implementation sequence. The
remaining plant-specific scope and milestones below are historical planning context, not the
definition of the general capability's first release.

Baseline correction, later on November 9: the latest local consolidation is
`codex/pilot-understand-ask-20261109` at `ae2281306215f63fe6c274b6ef5c2bc850fd8264`,
not the older working checkout used below. The
[consolidated-system review](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/manufacturing-readiness-consolidated-review-20261109.md)
supersedes this document's starting-gap assessment, build sequence and tentative effort estimate.
Native source onboarding/custody and structured document/sheet paths already exist. Broad discovery,
general text feedback and outcome primitives also exist. Focus the first implementation on the
shared human-inquiry core, employee interaction, selected plant anchors and enabled team composition.
The milestone detail below remains a proposed inventory of later acceptance concerns, not a mandate
to build every subsystem before proving the useful core. Newer Work consolidation remains
human-deferred. Neither document authorizes implementation, model calls, contact or deployment.

The product objective is to use available records as anchors for discovering consequential
knowledge held by people, maintain an attributed and correctable company understanding, and help
authorized people use that understanding in operating decisions. The first complete loop is:

**Plant evidence → useful unknown → appropriate person → explanation or correction → updated
understanding → decision or follow-through → observed result.**

Readiness means this loop is useful and dependable for a named plant, process, workforce, language,
source set, and deployment. Readiness for a second production route requires its own qualification.
Support for both steel and cement is the final expansion milestone; one site's success does not
establish readiness for every manufacturing plant.

The first product supports understanding, investigation, handover and human-initiated work.
Equipment control, protective systems, and engineering approval remain with their established
owners. A reported discussion is not a decision by an authorized person; a saved decision is not
proof of execution; a completed task is not proof of improved plant performance.

## Starting position and evidence

The current working branch is `codex/company-harness-20261023`, with substantial existing dirty
work. The review for this plan was read-only until this document was added. No application tests,
model calls, company writes, database copies, deployment or plant contact were performed.

| Existing foundation | Verified source or prior proof | Consequence for the plan |
| --- | --- | --- |
| Request-specific question, recipient, answer and reassessment loop | `src/fyralis/app/capability_inquiries.py`; [native loop proof](../reports/capability-inquiry-loop-20261023.md) | Reuse native inquiries, human Evidence, ordinary intake and Learning. The current human-question contract requires a capability need. |
| General human updates and corrections | `src/fyralis/app/goal_clarifications.py`; `src/fyralis/product/conversation.py` | An employee can already provide company-level text without a Goal. Reuse exact-message attribution and processing. |
| Ordinary inquiry admission and history | `src/fyralis/app/goal_gap_inquiries.py`; `src/fyralis/semantic_loop/scientific_learning.py` | Broader discovery should extend the existing inquiry lifecycle, rather than create an independent research store. |
| Questions and replies in the product | `web/src/app/CapabilityRequests.tsx`; `src/fyralis/app/capability_request_http.py` | The Requests interface proves a bounded interaction. It is not yet the field knowledge-capture experience. |
| Gap-gathering Work and learning from its original evidence | `src/fyralis/app/capability_request_work.py` | Reuse exact recipient/context binding, scoped Work, and original-evidence reassessment where installed. |
| Named-person selection and evidence-sensitive follow-up | [archived Alpen model proof](../reports/capability-inquiry-alpen-live-20261023.md) | One curated live-model case supports feasibility. No employee was contacted; a held original substituted for a fresh response. Question burden and latency remain open. |
| Simulated messaging, correction and restart | [actual-app Slack/Jira proof](../reports/slack-jira-app-qualification-20261107.md) | Messaging primitives exist. Real employee channels and a complete manufacturing conversation remain unqualified. |
| Individual access and versioned releases | [release/access proof](../reports/unified-release-individual-access-20261106.md) | The qualified team artifact disables models and writes. A model-enabled team release is a distinct required implementation and qualification boundary. |
| Transcript and demonstration inputs | `src/fyralis/connectors/offline_company.py`; `src/fyralis/app/demonstrations.py` | Transcript import and attributed teaching are useful. Native field audio recording, transcription review and durable offline capture were not established. |

Historical proof is reused only with a documented mapping to unchanged source and assertions.
Current source presence does not establish fresh qualification or deployed availability.

## Milestones and dependencies

| Milestone | Deliverable | Dependency | Accountable owner |
| --- | --- | --- | --- |
| M0 Plant and value definition | Named process, participants, source access, incident cases and success criteria | Plant partner | Product lead and plant sponsor |
| M1 Executable knowledge-discovery core | One complete non-capability-specific text inquiry and correction flow | M0 | Backend lead |
| M2 Useful discovery and attention management | Grounded question selection, recipient nomination and bounded employee interaction | M1 | Learning lead and plant reviewer |
| M3 Employee experience | Accepted concepts and complete text-based user journeys | M0 research; M1–M2 contracts | Product designer and frontend lead |
| M4 Field capture | Reviewed voice, photos where needed, and recoverable capture on actual devices | M3 text journey passes | Frontend/mobile and backend owners |
| M5 Plant evidence and domain grounding | Reliable anchors and correct steel/cement identities and measurements for the selected route | M0; expand after M1 | Integration lead and plant engineer |
| M6 Decisions and measured follow-through | Explicit decisions, approved handoffs and outcome observations | M1–M3 and necessary M5 sources | Backend and plant operations owners |
| M7 Operable release | Model-enabled individual access, recovery, monitoring and support | Source-bound M1 gate; final M3–M6 build | Platform/security lead |
| M8 Real plant qualification | Useful complete loops with actual employees under bounded authority | M2–M7 | Product lead and plant sponsor |
| M9 Repeatable steel and cement rollout | Second-route qualification and repeatable onboarding/support | M8 | Product, domain and platform owners |

Source/access inventory and deployment design can proceed alongside core work. Independent delivery
owners may work in parallel after their contracts and proof boundaries are settled. Do not parallelize
changes to the same native writer or duplicate semantic investigation.

## M0 Choose the first plant and define useful outcomes

Select one accessible plant and one recurring situation where missing context changes a decision.
Choose the partner by access to knowledgeable employees and evidence, not industry label alone.
Recruit a second partner in the other industry for later transfer qualification.

Resolve these inputs with the partner before committing to the implementation scope:

- Country, operating languages, devices, connectivity and permitted recording locations.
- Steel route: integrated production, melting/casting, rolling/finishing, or another named scope.
- Cement route: integrated clinker/cement or grinding/blending-only, with the actual owned stages.
- Named sponsor, product user, relevant operators/supervisors, maintenance, quality and IT contacts.
- One initial decision family and a baseline: reconstruction time, repeat questions, missed handoffs,
  decision delay, or an operating loss the plant can actually measure.
- Source inventory and access: paper records, spreadsheets, production reports, maintenance and
  laboratory records, relevant messages, historian exports, and what exists only in conversation.
- Who may report, correct, view, request clarification, record a decision, or initiate work.
- Approved deployment and data-processing arrangements, retention, deletion and export requirements.

Explain the capture purpose and audience to participants. Set practical rules for recording others
and for private versus shared notes. Employee ranking and covert recording are outside this product
scope; useful participation depends on employees understanding how their contributions are used.

Reconstruct three to five recent incidents with the people involved. Preserve information available
at each moment separately from later explanations. Include one successful intervention and one case
where the available evidence did not support a conclusion. Observe an existing handover or production
review and identify the moments where a short contextual question would help.

**Gate M0:** named participants agree that a missing explanation matters, identify who can supply
it, and agree on a useful result. Access, baseline measurement and pilot authority are concrete.
If the problem is already understood and primarily lacks physical capacity or budget, choose another
use case rather than assuming more information will solve it.

## M1 Prove the smallest executable core

First freeze the selected source, contracts and proof inputs without overwriting concurrent work.
Inventory existing producers, typed consumers, composition, issuance, persistence and recovery for
the affected inquiry and human-report paths. Inspect existing fixture APIs and transaction scopes
with a cheap smoke check before running the native fixture.

The focused starting regression is a consequential question grounded in a plant record that has no
pre-existing capability or Work request. Establish exactly where the current native human-question
path cannot represent or route it; do not fabricate a capability to make it pass.

Reuse the generic native Investigation and extend the smallest owning contract needed to:

1. Bind a question to its original evidence, applicable time, subject, significance and resolution
   need without requiring a work order or capability.
2. Nominate a canonical person with a reason supported by the available context, or leave the
   recipient unresolved. An approved roster can bootstrap who knows what; it does not grant data
   access. A person can confirm their role or redirect the question.
3. Issue and read the question through current source/identity authorization.
4. Accept an authenticated answer, preserve exact content and attribution, and make any uncertain
   speaker or subject identity explicit.
5. Process that answer through ordinary identity/Assimilation, then reassess the same inquiry.
6. Preserve an incomplete answer, a follow-up, disagreement, source correction and original history.
7. Recover the same logical operation after a lost response or restart without duplicate reports,
   questions, external effects, or new spending outside its allowance.

Treat direct observation, someone's recollection, a quotation of another person, a suspicion,
reported practice, a proposal and an authorized decision as different meanings. A supervisor
transcribing an operator's words is the recorder; the operator is a reported speaker, not an
impersonated authenticated respondent. Preserve both when supported.

The current capability-question disclosure checks full influencing context and matching access
compartments. Use a legitimate shared scope for the first case. If the real workflow requires a
narrower disclosure to another role, identify and prove that exact disclosure boundary separately;
recipient nomination must never grant access or silently weaken the existing source checks.

First execute the native lifecycle with controlled providers. Use the actual issued interfaces and
ordinary intake, not direct State mutation. After this core passes, qualify model judgment on held-out
cases under separately authorized finite allowance and a passing source/configuration-bound gate.

**Gate M1:** original evidence → useful issued question → permitted employee answer → explicit
correction → native intake → revised understanding → follow-up/settlement → authorized downstream
read succeeds. Include wrong-person, stale-question, revoked-source and interrupted-intake cases
with permitted correction and successful continuation. No new scheduler, general knowledge store,
audio pipeline or reporting layer is needed before this gate.

## M2 Discover useful unknowns and protect employee attention

Extend existing Learning discovery to nominate human inquiries from a new record, a material human
update, disagreement, repeated incident, unexplained improvement, or an outdated assumption.
A measured anomaly is optional; a volunteered observation can itself be the anchor.

Every candidate must preserve:

- Its evidence and what is already known.
- The exact uncertainty and what a useful answer could change.
- A defensible recipient or an explicit unresolved routing need.
- Why this is new or materially different from an existing inquiry.
- Why asking now is useful, or why it should wait.

Models judge meaning, relevance, applicability and the next question. Deterministic code owns current
access, issuance, delivery state, exact retries, rate limits and pauses. Reuse native inquiry matching
for semantic overlap; do not pretend string matching establishes that two questions mean the same
thing or assign uncalibrated numerical confidence as a substitute for judgment.

Begin with an employee-opened or explicitly opted-in shift review. A proposed initial limit is up
to three concise questions per review, adjustable through the agreed pilot policy. Allow answering
more voluntarily. Provide answer, don't know, wrong person, later, already handled, and correct the
premise. A wrong recipient must be redirected through fresh issuance and access checks. An unknown
answer or silence must not become evidence that an event did not happen.

Do not create recurring outreach by default. If reminders or external messages are later enabled,
record a finite mandate, approved channel, recipient scope, timing, stop conditions and budget.
Snoozes, declined contact and human pauses survive restarts. Re-ask only for a changed basis, an
explicitly agreed follow-up, or a newly material unanswered condition. A late answer retains its
historical relevance and is reassessed against the current situation.

**Gate M2:** on unseen cases, a plant reviewer can identify the evidence, usefulness and appropriate
recipient for each surfaced question. Include cases where the correct action is to ask nobody.
Compare with ordinary unassisted records and generic status questions. Record unsupported premises,
unnecessary questions, missed opportunities, response effort and unresolved disagreements. Hard
controls block unapproved contact, limit overruns and privacy leaks; successful corrections still
reach a useful answer. Agree semantic acceptance criteria before viewing evaluation outputs.

## M3 Design and implement the employee experience

Before extensive frontend implementation, produce distinct concepts using the M0 incidents:

- A guided shift check-in that brings a few relevant questions together.
- A contextual plant notebook for volunteered observations and decisions during a walk.
- A shared situation view connecting facts, uncertainty, people, decisions and subsequent results.

Test comprehension and contribution with intended users. Select or combine concepts based on whether
users understand the situation and can contribute without reconstructing it. Recorded capabilities
and technical checks do not constitute design acceptance.

Implement the accepted journeys on the native M1–M2 boundaries. Reuse Ask, source reading, identity
and private-writing continuity where appropriate. A person must be able to start from a record or
from a new observation without first creating a Goal or a work order.

The experience must distinguish private draft, submitted report, processing, incorporated meaning,
unresolved conflict and external work. Provide original evidence, corrections, role-appropriate
visibility, resume after interruption, and an understandable return to the subject. Keep technical
Evidence/State/Inquiry terms behind the user-facing experience unless their distinction matters.

**Gate M3:** real users complete the selected text journey on their intended devices, including a
mistaken premise, redirection, correction, later return and authorized colleague read. Verify desktop
and required phone layouts, keyboard/screen-reader task completion, source return, stale-session
recovery and preservation of private writing. Fresh model interpretation and human comprehension
are separate evidence from scripted frontend success.

## M4 Add field capture only after text proves useful

Build explicit short voice-note capture with visible recording state and a text alternative.
Support the plant's actual languages and terminology, not every language at once. Test on actual
devices in permitted areas and representative noise; normal plant safety practices determine where
recording is appropriate. Do not depend on continuous background recording.

Retain the recording/reference and original-language transcript under the agreed policy. Keep
translation and later corrections distinguishable. Ask for confirmation of consequential ambiguous
asset IDs, numbers, units, negation, time or speaker identity. A polished summary is derived meaning;
it cannot replace the original report. Do not require manual approval of every harmless word.

Add photo/paper intake when M0 proves it necessary. Keep the original image, page/region provenance,
extracted values and explicit correction. A photograph of a handwritten schedule does not establish
that the schedule was followed. Reuse existing document processing where it fits.

If connectivity is unreliable, implement durable private capture and explicit sync state for that
environment. Bind local drafts to the exact tenant and person, handle shared devices and logout,
protect stored content, and preserve IDs across upload retries. A local save is not a server receipt;
upload is not automatically submission or semantic processing. Deletion/retention behavior must be
clear for originals and their derived records.

**Gate M4:** actual field-device capture → review/correction → submission → processing → colleague
read completes. Exercise noisy speech, local names, conflicting numbers, paper ambiguity, interrupted
upload, app restart, account switch and duplicate retry. No silent loss, wrong-person attribution or
unauthorized disclosure may appear in the acceptance cases. These are observed gates, not promises
of zero errors in every future recording.

## M5 Ground the selected plant in reliable evidence

Start with the smallest useful anchor set: for example, a production report, maintenance notes,
quality results and an approved contact/asset roster. Use reviewed file imports before building a
connector if they can prove the use case. A spreadsheet import still needs units, times, source
revision, provenance and correction handling.

Add only integrations required for the selected complete decision path. Where appropriate these
include ERP, maintenance management, laboratory systems, production/historian exports and dispatch.
Use a plant-approved read-only interface or export boundary. Keep high-frequency telemetry in its
own system and retrieve relevant windows or calculated features. Define reconciliation, identity,
revision/deletion, permissions, lag, backfill and unavailable-source behavior for each adapter.

Use the existing company Objects and State for an understandable plant map. Preserve canonical
plant/equipment/person/material identities and scoped aliases. Add typed quantities, units, lineage
or process references only where a current requirement demonstrates their need. Preserve event
time, report time, ingestion time, shift calendar and timezone. Never silently merge similarly
named machines, lots, heats, people or sites.

| Route-specific scope | Grounding and examples to qualify |
| --- | --- |
| Steel melting/casting | Heat and grade identity, material lots, process sequence, stage delays, quality results and yield boundaries relevant to the plant. |
| Steel rolling/finishing | Input billet/slab/coil identity, product specification, campaign context, interruptions, downgrade/rework and finished output. |
| Integrated cement | Raw materials/fuels, kiln/clinker context, mill/product conditions, laboratory results and storage/dispatch links. |
| Cement grinding/blending | Purchased clinker and other inputs, mill/product context, quality and silo/dispatch; do not invent a kiln operation. |

Compute measures with explicit definitions and deterministic tools. Compare comparable product
mixes and operating conditions. Keep clinker thermal consumption distinct from cement electrical
consumption; keep crude and saleable steel output boundaries distinct. Do not call a change in
product mix a demonstrated efficiency gain.

**Gate M5:** representative plant inputs reconcile against their originals; corrections update
dependent understanding without erasing history; stale/missing inputs remain visible; permission
withdrawal/restoration works; wrong-unit, duplicate-name and out-of-order cases receive actionable
correction and complete successfully. The plant engineer accepts the interpretation and measurement
boundaries. Export-based and live-feed readiness are reported separately.

## M6 Connect knowledge to decisions and results

Use existing Decisions, Requests, Work and outcome observations for explicit human contributions.
An inquiry may conclude with an explanation and no action. When action is useful, show the current
basis, proposed consequence, responsible person, required authority and unresolved conditions.

Initially support a small installed set such as preparing an investigation, recording an authorized
decision, drafting a handover, or initiating an approved maintenance request. A suggestion never
assigns work or sends a message by itself. Existing source text and recorded conversations cannot
grant execution rights. Recheck current facts before consequential effects.

Specify the expected outcome, evidence needed, observation window and confounders before judging
an intervention. Record whether a decision was communicated, accepted, executed and followed by the
expected result. A later report is attributed evidence, not independent measurement. Distinguish a
local incident lesson from a broadly established mechanism; preserve counterexamples and scope.

Outcome observations currently have explicit native scopes. Use a Goal outcome only where an
adopted Goal/expectation actually exists; otherwise retain bounded Work results and original
operational evidence. Do not invent a Goal or an achieved result to fit a convenient form.

**Gate M6:** a real bounded contribution passes through the native authorization, handoff, correction,
recovery and outcome boundaries. Stale basis and uncertain external effects are reconciled without
duplicate actions. A rejected or incomplete result remains visible; a successful corrected result
can finish. Business effect is reviewed separately from task completion and is not inferred from a
closed work item.

## M7 Build and qualify the operable release

Extend the verified individual-access release deliberately. Its present no-model/no-write boundary
is a proven mode to preserve, not a guard to bypass. Implement a separately explicit enabled profile
with named users, current role/source grants, installed services, finite model budgets, processing
ownership and source-bound admission. Saved read-only operation remains useful during a pause.

Before any paid/live/external run, the runner itself must require a passing gate bound to the actual
runtime, model configuration, contracts, adapters, evaluation inputs and frontend where affected.
Missing, stale, foreign or failed proof blocks dispatch before spending. Passing proof never grants
allowance, authorizes contact or resumes paused work. Old Alpen pauses and closed ledgers remain.

Qualify these operating requirements for the selected deployment:

- Correct code/frontend/schema release, repeatable installation, explicit migrations, retained
  prior release and tested recovery. No edited historical migrations or automatic schema repair.
- Actual named identity, role changes and timely removal, source access and per-person drafts.
  A small pilot roster may suffice initially; introduce SSO only when operational/customer needs
  require it. Every enabled read, write, event, background job and recovered reply uses current scope.
- Hosting location and connectivity accepted by the plant, HTTPS, secret custody, restricted network
  access and separate application versus industrial-control permissions.
- Bounded processing queues, deadlines, no duplicate dispatch, explicit retry/recovery and budget
  reconciliation after a model, connector or process failure. Human pauses stay effective.
- Backups covering database, originals, artifacts and receipts, with an executed restore to an
  isolated target. Agree recovery point/time objectives with the plant and prove them. Release
  rollback must respect migration compatibility; it is not automatically a reversible schema step.
- Monitoring for source lag, stuck reports/inquiries, failed processing, uncertain effects, provider
  cost, storage pressure and authorization failures. Named support owner and incident response.
- Data export, retention/deletion and derived-record invalidation consistent with the plant's policy.
- Realistic population/history and concurrent employee use. Bound accumulated-history work, not only
  output size. Capture acknowledgement must not wait on the full Learning process.

Proposed performance targets to ratify in M0 are acknowledgement of a submitted text report within
two seconds at the 95th percentile on the agreed network, immediate visible pending state, and
simple text-based reassessment within one minute at the 95th percentile. Measure first, then either
meet the accepted budget or change the interaction explicitly. Voice length, reasoning depth and
offline recovery have separate budgets. No current source review establishes these timings.

**Gate M7:** the exact deployed candidate passes complete multi-person read/write/model flows,
restart, permission withdrawal/restoration, provider outage and finite-budget recovery, backup
restore, required browser/device journeys, and site-approved network checks. A source-bound local
test, Linux deployment, real HTTPS, field performance and production operation remain distinct
claims. Use NIST's OT guidance when designing the plant connection boundary; this plan itself does
not certify compliance with a security standard.

## M8 Qualify with actual employees and operating work

Run a bounded pilot with an agreed roster and process, starting in shadow mode. Capture the normal
workflow baseline before exposing recommendations. Keep a held-out set of incidents and a prospective
period so later information cannot be mistaken for an earlier discovery.

In shadow mode, review proposed questions and comparisons with the plant team. Progress to employee
check-ins, then approved follow-through only when the preceding evidence supports it. Each live
stage receives its own authority and finite allowance. Do not use the plan as permission to contact
people, connect accounts, migrate data, deploy or spend.

Measure the complete loop:

| Question | Measure and evidence |
| --- | --- |
| Does it discover worthwhile knowledge? | Relevant new facts/explanations, missed consequential unknowns, unsupported premises and domain review against original evidence. |
| Is it easy enough to use? | Employee response/correction effort, declined questions, repeat-question burden, field completion and voluntary continued use. |
| Does knowledge reach the right people? | Exact authorized reader, useful handover, cross-shift continuity and correct source interpretation. |
| Does it improve decisions? | Reconstruction and decision time, changed choices, resolved blockers and explicit user explanation of the contribution. |
| Does it improve operations? | Plant-agreed output, quality, energy, delay or dispatch measures with comparable boundaries and confounders recorded. |
| Is it economically sustainable? | Integration/support effort, model cost per useful completed loop, employee time and defensible business benefit. |

Do not count every threatened order as revenue saved, available capacity as realized sales, or
overlapping energy/yield/throughput gains multiple times. Keep observed improvement distinct from
causal attribution. Independent plant review is required; the executing model cannot be the sole
judge of its output.

Pre-agree pilot pass/hold/stop criteria after baseline measurement and before the prospective run.
Include hard stops for unauthorized disclosure/contact, lost accepted records, broken pauses or
unreconciled effects, and a hold for persistently low usefulness or excessive employee burden. A
failed case should become a focused rerunnable regression before further rollout; it does not
authorize an open-ended tuning campaign.

**Gate M8:** the plant sponsor and affected employees accept the usefulness and operating burden,
the team demonstrates successful ordinary and corrected workflows across the selected situations,
support and unit economics are acceptable, and material unresolved defects have an explicit scope
restriction. This grants readiness only for the qualified plant scope.

## M9 Make deployment repeatable across steel and cement

Deploy to a second plant with a meaningfully different production route, preferably in the other
industry. Repeat the minimum route-specific source, question-quality, identity, field, authority and
value gates; reuse identical infrastructure proof with exact source mapping.

Package a versioned onboarding procedure, supported source adapters, plant vocabulary/identity
mapping, measurement definitions, employee training, support responsibilities and acceptance
packet. Customer-specific configuration must not fork the core engine. Evidence and learned
conclusions remain tenant-scoped; sharing a generic lesson or method requires an authorized,
reviewed basis without leaking another company's information.

Demonstrate that a new installation can be completed from the procedure without undocumented
founder intervention, manual database patching or new special-case runtime code. Track onboarding
effort, required source cleanup and support load before pricing a repeatable rollout.

**Gate M9:** both named steel and cement scopes have successful prospective employee loops, site
deployment/restore evidence, accepted value and a supportable onboarding path. Publish an explicit
supported matrix of routes, languages, devices, sources and actions. Any unsupported scope remains
unqualified rather than being covered by a universal manufacturing-readiness claim.

## Implementation lifecycle and proof inventory

| Category | Added or modified when justified | Superseded or retired | Preserved |
| --- | --- | --- | --- |
| Runtime | General human-inquiry binding, bounded attention/delivery, field ingestion and enabled-team composition | Capability-only prerequisite for general human discovery; duplicate active routing if replaced | Ordinary Learning, Assimilation, native inquiries, Work, explicit pauses and budgets |
| Contracts | Typed inquiry origin, recipient/answer/context and capture provenance at the owning boundaries | Unchecked projection fields or capability placeholders used to represent unrelated inquiries | Versioned historical receipts and current authorization semantics |
| Persistence/migrations | Only durable capture/delivery state demonstrably required after M1; forward migrations | No second knowledge store, duplicate inquiry table or indefinite dual writer | Original evidence, source revisions, failed-run bundles, historical migrations and accepted decisions |
| UI | Accepted check-in/notebook/situation journeys over existing APIs | Duplicate entry/form only after replacement passes all affected paths | Existing private drafts, saved IDs, sources, decisions, requests and return paths |
| Sources/config | Selected adapter mappings, named plant roster, explicit enabled deployment and finite contact policy | Ad hoc untracked field mappings and shared-user access where encountered | Source custody, entitlements, current read-only release and original company data |
| Tests/proof | Minimal reproductions, successful correction flows, held-out semantics, field and deployment evidence | Stale assumptions only with an explicit assertion-to-replacement mapping | Prior substantive regression guarantees and original proof artifacts |
| Documentation | Plan acceptance, meaningful current/journey entries and precise readiness matrix | Obsolete current instructions after verified replacement | Dated history; decisions only for accepted material choices; TODO only for agreed deferrals |

For temporary compatibility, the owning stage lead records the old consumer, removal evidence and
cleanup gate in the accepted implementation plan. Search active producers/consumers before closure.
No unowned compatibility flag or parallel architecture is proposed.

Existing relevant tests confirmed present during planning include:

- `tests/capabilities/test_inquiry_loop.py`
- `tests/capabilities/test_request_work.py`
- `tests/capabilities/test_request_work_events.py`
- `tests/goals/test_goal_clarifications.py`
- `tests/product/test_product_human_feedback.py`
- `tests/product/test_founder_feedback_loop.py`
- `tests/product/test_browser_session.py`
- `tests/product/test_company_release.py`
- `tests/execution/test_slack_jira_app_gate.py`

These are reuse candidates, not an instruction to run every suite at every stage. Select exact
nodes after inspecting their APIs and the affected boundary. Add an expected-success regression
with explicit correction for each newly introduced path; rejection alone proves containment.

The inspected Makefile does not contain `consolidation-check`. If incoming branches or snapshots
must be consolidated, inventory independent behavior and assertions, perform the required equivalent
checks, and carry the checker/manifest/wiring with their affected behavior. Missing gate wiring is
not a passing result. Do not initiate unrelated consolidation merely to execute this plan.

Proof databases and copies follow current repository retention rules. Record source/target and
reason for isolation, preserve compact receipts, retire completed owned copies after exact OID and
active-client checks, verify absence, and retain original evidence and pauses. Do not create a full
database copy merely for convenience.

## Staffing, sequencing and first actions

A practical staffed team has a product owner, a backend/Learning owner, a frontend/mobile owner,
an integration/platform owner, and access to a designer and independent domain reviewer. People may
hold multiple roles; the plant sponsor, operator/supervisor, maintenance/quality and IT counterparts
must have protected participation time. The executing implementer is not the only semantic reviewer.

Use an initial two-week planning window for partner work, source pinning, concept exploration and
the smallest core regression/proof. Re-estimate engineering after M0/M1 reveal the actual gaps.
With three to four dedicated engineering contributors, responsive plant partners and accessible
exports, a provisional allocation is:

| Work window | Intended result |
| --- | --- |
| Weeks 1–2 | M0 and first M1 proof; plant incidents, authority and baseline established |
| Weeks 3–6 | M1–M3 completed; text discovery/reply/correction experience accepted; minimal anchors |
| Weeks 7–10 | Necessary M4–M7 field capture, source integration, follow-through and enabled release gates |
| Weeks 11–14 | Bounded prospective M8 pilot and focused repair of observed failures |
| Weeks 15–20 | First production scope stabilized; M9 second-route qualification underway |

This is a proposed staffing and sequencing envelope, not a delivery promise or permission to skip
a gate. Full steel-and-cement readiness waits for M9; it may extend beyond this window. Plant access,
industrial integration, language/noise quality and sustained operational evidence can dominate the
calendar. A smaller team should reduce concurrent scope rather than compress qualification.

The first authorized implementation slice should be M1 with one M0 incident and text input: preserve
the current source, reproduce the generic-human-inquiry limitation, make the smallest change, and
prove the complete native correction/reassessment path without providers. The next live experiment
is only proposed after that source-bound gate and an explicit finite authorization.

No current/journey/decision/TODO implementation record changes are required for this planning-only
document. Accepted decisions, implementation outcomes and explicitly agreed deferrals are recorded
when those events occur.

## External grounding

- [NIST SP 800-82 Revision 3](https://csrc.nist.gov/pubs/sp/800/82/r3/final) addresses OT security
  alongside performance, reliability and safety. Its page also identifies Revision 4 as an initial
  public draft at the time of this plan. Use the applicable approved guidance during deployment;
  this reference is not a claim of certification.
- [Worldsteel benchmarking](https://worldsteel.org/data/benchmarking-systems/) supports comparing
  process yield, reliability and energy with explicit process boundaries and considering their
  interaction. It does not establish Fyralis's effectiveness or provide a pilot ROI estimate.
- [American Cement Association manufacturing overview](https://www.cement.org/cement-concrete/how-cement-is-made/)
  describes the linked material-preparation, manufacturing and quality-monitoring stages. The actual
  partner's owned stages, sources and constraints remain the authority for the product scope.
