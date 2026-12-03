# Manufacturing readiness: review of the latest consolidation

Date: 2026-11-09. Status: source-grounded recommendation; no implementation or activation.

Follow-on delivery specification:
[learning-from-people implementation plan](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/learning-from-people-implementation-20261109.md).
The source findings below remain the baseline; the linked plan supplies the ordered implementation
and acceptance gates.

Scope correction — 2026-11-09: the user confirmed this as a general company-understanding capability.
Alpen Labs and other digital companies need the same human-evidence loop. The manufacturing examples
below preserve the original review context; they do not make plant sources, voice, offline capture
or steel/cement qualification prerequisites for the shared core. The linked plan now governs scope.

## Conclusion

Keep Fyralis's existing company-understanding core. Make asking a person a normal way for that core
to obtain missing evidence, alongside searching connected sources. Package the result as a brief,
useful exchange around actual plant work, followed by a visible improvement in understanding.

The smallest complete product loop is:

> A record suggests something worth understanding → Fyralis checks what it already knows → asks a
> relevant person one useful question → preserves their explanation → revises or qualifies its
> understanding → makes that knowledge available in the next decision or handover.

This should also discover unrecorded workarounds and practices, not only explain anomalies.
A useful result may be a newly understood dependency or operating constraint, without creating a
task or Goal.

## Baseline and scope of review

The newest local consolidated commit is `ae2281306215f63fe6c274b6ef5c2bc850fd8264` on
`codex/pilot-understand-ask-20261109`, “Consolidate founder Understand and Ask with native source
onboarding.” Its source was inspected in a clean detached review worktree at
`/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1`.

The published `codex/fyralis-consolidated-20261030` remote was independently checked and remains at
`e7dc98d87b37048462c2af7e44db008d2f485460`. The local pilot commit descends from that baseline and
incorporates selected incoming work. The branch named “consolidated” in the original workspace is
older still; branch names alone would have selected the wrong baseline.

The active pilot worktree also had 17 tracked modified files. Those follow-ups include principal-bound
Evidence authorization, restored-access historical Ask reads, native document signal-type interpretation,
historical Learning inquiry authorization and preservation checks. They were inspected separately and are not treated as
committed or freshly qualified features. Establish their intended status with their existing owner
before implementation; do not reset or accidentally overwrite them.

This review follows current composition and the relevant source-to-human-to-understanding lifecycle,
not every connector implementation or every historical experiment. It reads code, contracts, tests,
plans and saved qualification reports. No application tests, model calls, provider connections,
company writes or database changes were performed. Historical reports below are prior evidence,
not newly executed proof.

The [consolidation report](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/docs/reports/pilot-understand-ask-consolidation-20261109.md:1)
is explicit: this is a locally qualified candidate; real source operation, company database upgrade,
model-enabled team Ask and customer deployment remain open. Newer founder Work integration is
human-deferred and is not implicitly resumed by this proposal.

## What the current system actually does end to end

| Stage | Current implementation and meaning | Manufacturing implication |
| --- | --- | --- |
| Connect and scope sources | The source administration runtime handles identity/credentials, resource selection, bounded canary, activation and health. Native source acquisition replaced source MCP. [Source composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/source_onboarding_runtime.py:126), [operator flow](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/docs/plans/fyralis-v1-source-onboarding-admin-v1.md:77). | Reuse onboarding and source custody. Do not build a second integration platform. A source catalog entry is not live site qualification. |
| Capture and normalize | Acquired pages retain raw custody and delivery position; normalizers emit typed records, controls or explicit unsupported outcomes. The canonical coordinator independently verifies current authority before Evidence admission. [Normalizer](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/raw_normalizer.py:107), [coordinator](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/ingestion/coordinator.py:68). | A plant adapter belongs at this boundary. It should preserve equipment IDs, event times, units, revisions and access; it should not independently write beliefs. Document sources also use the existing governed document projection path. |
| Establish identities and observed State | Evidence, Objects, retrieval, native identity/State processing and durable Assimilation are composed together. Original records and changing company understanding remain distinct. [Composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/compose.py:154), [Assimilation](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/workflows/ingest.py:440). | People, equipment and processes can use existing Objects and aliases. Start with the existing system/organization/other kinds and evidenced relationships; a manufacturing ontology rewrite is unnecessary. |
| Discover and investigate | Background Learning consumes completed Assimilation, forms useful hypotheses from State histories, searches, checks alternatives, maintains learned understanding and opens/reuses canonical investigations. Fair selection, inquiry capacity and no-progress controls already exist. [Worker](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/learning_worker.py:38), [Learning contracts](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:184), [fair work selection](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/learning_work.py:1). | Broad discovery already exists. Extend its evidence-acquisition choices and qualify its plant judgment. Internal inquiry limits do not yet manage how often an employee is interrupted. |
| Ask a person | A capability need can produce an exact missing-condition question and an evidence-grounded named recipient. The native schema, validator, context preparation and application service all depend on that capability need. [Validator](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:66), [issued schema](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_wire.py:348), [context](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:5451). | This is the central restriction to remove. A normal plant investigation should not need a fabricated capability request. Changing the prompt alone will not work. |
| Accept and learn from replies | The named person submits immutable attributed Evidence. Native intake processes it, then targeted Learning revisits the inquiry, including an answer that produces no new State. General company feedback already works without a Goal. [Inquiry answers](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/capability_inquiries.py:436), [general feedback](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_clarifications.py:72), [HTTP feedback](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/feedback.py:15). | Reuse this path. “Saved,” “processed,” and “changed our understanding” must remain distinct. Partial or contradictory replies must remain usable evidence. |
| Deliver understanding and follow-through | Home, Goals and contextual Ask expose authorized understanding and original sources. Native decisions, expectations and outcomes exist; outcome assessment can refresh dependent Goal assessments. [Product composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/goals.py:2762), [outcomes](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_outcomes.py:52). | Add a small employee interaction and useful result feedback. Use existing decision/outcome machinery where a real Goal exists; ordinary knowledge does not need one. |
| Operate and recover | Durable journals, publication receipts, source revisions, authorization checks and finite-budget controls already exist. The verified team launcher composes a NoModel runtime and disables new Ask; its release mode also rejects company writes. [Host](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/scripts/serve_company_preview.py:569). | Multi-person capture and processing require an explicit enabled release composition. This is implementation and deployment qualification, not a flag to remove. |

## The six changes

### 1. Generalize the existing human-question loop

**Current restriction:** ordinary Learning can open an investigation, but cannot emit a human
question. It only receives recipient candidates in the capability-specific path. The provider schema
and parser also reject human_question without capability_need. The application then authorizes and
processes answers using the capability provider and original Learning context.

**Smallest change:**

- Extract a shared human-question contract and coordinator from the existing capability-specific
  code. Keep capability assessment as an optional specialized caller. Preserve existing serialized
  receipts through explicitly versioned decoding; avoid a rename-only migration.
- Permit an ordinary Learning investigation to propose a human evidence request when it has a
  material unresolved question and issued basis. Keep one canonical Investigation as its semantic
  owner; the question is an evidence-acquisition step within it.
- Issue and revalidate eligible Person candidates on ordinary preparation and subsequent State
  reads, using the same grounded identity machinery. The nominated recipient can be a direct witness
  or practitioner; a historical role does not establish current availability.
- Separate human-question validation from capability-assessment validation. Update typed authoring,
  dynamic schemas, compact model context, parser/correction feedback, single and batched paths,
  native publication, public exports and historical replay together.
- Generalize submit/process-answer so an answer resumes its linked inquiry without a mandatory
  capability. Carry the original answer into review even when Assimilation makes no State change.
  Do not reopen a paused run or an unfinished batch automatically.

**Contract intent:** existing inquiry + exact basis/version + missing information + why useful +
question + supported recipient + current disclosure authority. Capability/request/Goal links are
optional context. Do not introduce a second company-memory or generic task engine.

Primary owners: [capability contracts](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:18),
[Learning](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py:368),
[wire schema/parser](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_wire.py:348),
[typed model material](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/providers/learning_material.py:262),
[application coordinator](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/capability_inquiries.py:82),
[human custody](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/human_goal_evidence.py:37) and
[composition](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/compose.py:578).

**Core gate before surrounding machinery:** a source-grounded ordinary investigation, with no
CapabilityNeed or Goal, nominates a person, accepts their answer, survives an incomplete answer and
explicit correction, and changes or correctly retains its conclusion through native interfaces.
A second run reuses the inquiry. Restart does not duplicate the answer or spend again.

### 2. Add judgment about when to involve a person

Use the existing Learning worker and inquiry backlog. Add a small human-interaction policy at
question issuance/delivery, not another autonomous research service.

The model should explain: what is unknown; what understanding or decision the answer could change;
why available records do not answer it; why this person might know. It may ask about unrecorded
workarounds and effective practices as well as losses. Treat these as judgments to evaluate, not
claims guaranteed by a numerical “value score.”

The host enforces current access, one outstanding request for the same inquiry/recipient,
a small configured per-person allowance, appropriate contact windows, snooze/decline and no
automatic repeat after an uninformative answer. Reevaluate relevance before a delayed question is
delivered. A referral nominates another person; it does not transfer access automatically.

Keep inquiry meaning in the existing investigation. Add only the durable interaction state needed
for issuance, recipient, question revision, delivery/reply linkage, next eligible time and disposition.
Use a unique issuance identity and an additive migration once the core gate passes. Internal research
capacity, model spending and human attention are separate limits.

Begin with operator-reviewed question selection and one normal check-in window. The exact limits
are plant preferences to establish in the pilot, not universal constants. Urgent safety notification
is outside this ordinary questioning channel.

Also support voluntary observations and occasional anchored walkthroughs, using existing feedback
and [demonstration custody](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/demonstrations.py:99). The current structured teaching
contract expects artifacts and steps; do not force a brief spoken update into that heavier form.
If a process has no digital trace, a person's initial description can become the first evidence
anchor, with attribution preserved.

**Gate:** meaningful unknowns lead to useful questions; an answer already in the sources, duplicate,
resolved issue, declined question, exceeded allowance or unsupported recipient does not produce
another interruption. An approved referral or later new evidence can legitimately reopen contact.
Actual question quality and burden require real people, beyond deterministic gates.

### 3. Give employees one fast capture and reply flow

Reuse the existing authenticated feedback endpoint for spontaneous text and the generalized inquiry
service for requested replies. Provide a phone-friendly question card or deep link containing:
the question, a brief “why this matters,” permitted source context, and answer / do not know /
wrong person / later. Add “share something” for voluntary observations.

Capture must acknowledge durable saving before reasoning completes. The employee should see
“saved; processing pending” while budgets, outages or pauses delay processing. Later show what
changed, what remains uncertain, or that their report did not support the initial suspicion.
Reusing the read-only preview's disabled flags would not supply this behavior.

Add only optional context that materially helps: equipment/process, event time or shift,
who directly observed it, and original attachment or recording. Distinguish the submitter from a
quoted speaker, and event time from submission time. Preserve “the operator reports X” until the
evidence supports a stronger conclusion.

For voice, first prove the same loop using typed text or the phone's dictation. Then implement
explicit short recording/upload → transcript review/correction → attributed Evidence. Preserve the
original media and extraction lineage; never silently turn an uncertain transcription into a
confirmed measurement. Add offline draft/upload recovery for the actual site's connectivity.

Existing Fireflies meeting transcripts are useful inputs; they do not provide this complete field
workflow. Telegram can represent voice media, but its current media-to-document extractor only
selects supported text/PDF content and returns unsupported for audio. The frontend search found no
native recording implementation. Photos/OCR need their own extraction and correction gate if the
selected plant workflow requires them; receipt of an image does not prove understanding it.

Primary owners: [feedback HTTP](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/feedback.py:15),
[human report service](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_clarifications.py:108),
[shared attribution](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/human_goal_evidence.py:37),
[current request UI](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/web/src/app/CapabilityRequests.tsx:312),
[conversation](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/web/src/app/GoalConversation.tsx:238) and
[media extraction boundary](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/connectors/telegram_media.py:272).

**Gate:** two distinct employees can receive only permitted context, save, correct and reread their
own contributions after restart. Repeated submission is idempotent. A model outage or pause does not
lose the captured report. Voice/poor-network behavior is proved on intended devices separately.

### 4. Supply the few plant anchors that make questions valuable

The consolidation already includes Google Workspace documents/sheets, conversations, transcripts,
Grafana alerts/annotations and other native sources. Connect the sources a selected plant actually
uses. Do not make a broad ERP/MES/historian integration program a prerequisite for the first loop.

Start with one reliable production/downtime or quality record, one maintenance/operating record,
and enough responsibility/shift context to find an appropriate person. Where the source is a sheet
already supported, qualify that route. Where only CSV/XLSX exports exist, add a bounded importer
through the current custody and Evidence boundary. Existing local table-reading tools are useful
parsing components, not automatically a durable plant ingestion pipeline.

For measured records, preserve stable equipment and batch/heat identifiers, source revision,
timezone, measurement interval, units and denominator. Calculate summaries with deterministic code
and retain their source range. A Grafana connector is not a general process-historian integration.
Feed selected events and useful summaries into Learning rather than every raw sensor sample.

Use ordinary Objects, State and source descriptors for plant vocabulary and relationships.
Manufacturing examples and test cases should teach relevant distinctions; no separate steel brain
or cement database is needed. Qualify route-specific meaning before generalizing across plants.

Illustrative questions, to validate with the plant:

- Cement: “The log records a stoppage on kiln 2. What happened immediately beforehand, and what
  allowed the restart?” The log anchors a question; it does not establish the cause.
- Steel: “The shift record shows a longer delay between these heats. Was this a planned change,
  an equipment issue, or something the record missed?” An operator can reject every suggestion.

**Gate:** real sample export → current normalized record → correct equipment/episode identity →
observed State → useful question. Corrected records replace their earlier current meaning without
duplicating events. Units, shift boundaries and access changes survive the full route.

### 5. Return useful understanding and connect it to outcomes

Keep the established Home/Goals/contextual Ask surface. Add the employee's answer and its consequence
to the relevant inquiry and operational context. Offer a short handover or incident explanation that
answers: what happened, what we currently think explains it, what is uncertain, and what changed
after somebody contributed.

Preserve separate statuses for a reported explanation, corroborated evidence, a decision, execution
and an observed result. An operator report can be highly useful without being a proven general
causal rule. Cross-shift repetition and counterexamples should refine its scope.

Use the existing decisions and Goal expectations/outcome services when there is an actual adopted
Goal. Otherwise keep the incident, explanation and later operational observations in existing
Evidence/State/inquiry history. Do not invent a Goal simply to save an ordinary fact.

The first value loop can finish with a person making a better decision or handover. Automated
external follow-through can use retained Work capabilities only after its own requested scope is
settled; newer Work consolidation remains deferred.

**Gate:** later Ask/handover can explain the revised understanding with original sources; a later
contradiction corrects it; access revocation removes the affected disclosure. Show a plant reviewer
how the information changed a real decision, not merely that more records were produced.

### 6. Compose a genuinely usable team release

Build an explicit enabled team composition on the verified release/session foundations. Separate
permission to submit a report from permission to run models or execute work. Employee submission
should not require the employee to own the Learning allowance; a separately authorized bounded worker
processes admitted evidence.

Wire the complete deployed path: selected sources → Evidence/document projection → identity and
Assimilation → Learning → human-question presentation → submitted answer → targeted review →
updated product reading. The current pilot automation loop explicitly does not dispatch intake;
enabling its Learning polling alone cannot close that path.

Preserve current identity and full input-authorization checks. Today's capability handoff requires
matching compartment sets and access to every influential input. Start with questions prepared within
the employee's permitted plant scope. If broader management research must generate a narrower
employee question, independently prepare and validate that question from recipient-readable inputs.
Do not merely hide citations or drop the complete-input check.

Use the existing release lock, migration manifest, per-user policies, source-health and durable
workflow recovery. Execute actual migration/restore, source permission withdrawal/restoration,
restart, finite-budget settlement and deployment checks for the selected environment. Configure only
the sources and workers needed for the first plant, without introducing a parallel platform.

Primary owners: [team launcher](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/scripts/serve_company_preview.py:664),
[host grants](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/goal_host.py:24),
[sessions](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/product/session.py:1),
[existing automation](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/pilot_worker.py:1) and
[question disclosure](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/src/fyralis/app/capability_inquiries.py:246).

**Gate:** the exact installed release completes the two-person loop with source intake and bounded
processing, then recovers after host loss without duplicates, authority widening or reopened pauses.
Provider-free, live-model, deployed-source and actual employee usefulness remain separate results.

## Build order and the first decisive acceptance case

Before the first implementation, settle the candidate revision and the existing owner's uncommitted
source/authorization follow-ups. Retain and rerun their affected native proof before treating the
chosen build as the enabled team baseline. This review did not execute those fixes or qualify them.

1. **Core:** generalize the existing inquiry and reply path, with one ordinary plant example and no
   new CapabilityNeed or Goal. Reuse the native test harness before building inbox infrastructure.
2. **First usable slice:** add minimal durable question interaction state, text reply/general capture,
   and the team capture/worker composition. Bring in one actual sample source using an existing
   connector or bounded importer. Sources and host preparation can advance independently once the
   core contracts are stable.
3. **Field usefulness:** qualify real questions with the intended employees; add reviewed voice and
   required connectivity recovery to the same flow. Refine the question policy from observed burden
   and useful answers.
4. **Operational value:** use updated understanding in real handovers/decisions, collect outcome
   evidence and qualify the selected deployment. Expand to additional processes and the second
   steel/cement route only after this works.

The first acceptance story should demonstrate:
a downtime record enters native intake; Learning identifies a worthwhile unknown; a relevant person
receives an authorized question; their first answer corrects the question's premise but leaves an
important detail missing; a later answer supplies it; the inquiry and current understanding update;
another permitted employee can use the explanation; a later contradictory observation narrows it.
Restart midway, duplicate the submission and withdraw/restore an input permission in the native gate.

Reuse the [capability inquiry lifecycle test](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/capabilities/test_inquiry_loop.py:754),
[feedback correction tests](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/product/test_product_human_feedback.py:45),
[historical inquiry authorization coverage](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/semantic_loop/test_historical_inquiry_authorization.py:1),
[Learning policy coverage](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/semantic_loop/test_inquiry_policy_wiring.py:1) and
[outcome source flow](/Users/rachinkalakheti/.codex/worktrees/manufacturing-review-ae228130/fyralisv1/tests/goals/test_goal_outcome_source_flow.py:133).
Add only assertions required for the generalized lifecycle and its new delivery/capture boundary.

The source-bound preflight for any later live run must be in its runner and bind the actual candidate,
contracts and test inputs. It cannot grant spending authority or resume an existing pause.
A scripted plant example proves mechanics; autonomous held-out cases prove question/learning
quality; real employee use proves usability and usefulness. None substitutes for the others.

## Replacement and cleanup plan

| Category | Add or modify | Preserve or retire |
| --- | --- | --- |
| Semantic contracts | General human question and optional inquiry reply context; update all typed/native consumers and correction paths. | Preserve capability-specific assessment and old receipt decoding. Retire duplicate active question logic when its wrapper uses the shared path. |
| Persistence | Reuse Evidence, Objects, State, investigations and journals. Add only required human interaction state after the core passes. | Preserve immutable originals, historical migrations, reports and frozen receipts. No second knowledge database. |
| App/runtime | Shared question/reply coordinator, ordinary-Learning recipient issuance, bounded reply processing and explicit team composition. | Preserve read-only mode, authority, admission, spending and pauses. No automatic adoption of dirty follow-ups. |
| Product | Small employee question/capture view and useful result feedback; reviewed voice when its text core works. | Preserve accepted Home/Goals/Ask and user drafts. No separate plant dashboard program. |
| Sources/configuration | First plant source mapping and optional missing adapter; selected attention/host settings. | Reuse native source admin/custody and only needed workers. No source-MCP revival. |
| Tests/proof/docs | Extend actual native lifecycle and field proof; update contract snapshots and affected preservation mappings. | Retain substantive existing assertions and evidence. Historical proof is never silently relabelled current. |

A semantic-core owner should own extraction and retirement of the duplicated capability-only path.
Cleanup is complete when both ordinary and capability callers use the shared implementation and
their current correction, authorization and cold-replay checks pass. Historical readers remain
explicitly inert compatibility support until retained receipts no longer need them.

No runtime implementation, schema, feature flag, schedule or production configuration was added by
this review. Only this report and the earlier plan's baseline/scope correction were written. Global
journey/decision/TODO records were not changed: the proposal has not been adopted as an implementation
decision or a new agreed deferral.

## What this changes about the earlier plan

The earlier plan overestimated how much new source infrastructure was needed because it inspected
an older working checkout. Native source onboarding, structured document/sheet paths and substantial
source custody are now present in the consolidation. Broad discovery, general text feedback,
demonstration custody and outcome primitives also already exist.

The remaining work is chiefly **generalization, employee interaction, selected plant semantics and
a complete enabled team deployment**. A large new research engine, manufacturing ontology, universal
connector program or expanded Work platform is not the shortest route to the user's objective.
A calendar estimate should follow the first native core gate and actual plant/source/device inventory;
the older plan's broad staffing/timing estimate is not a validated estimate for this corrected scope.
