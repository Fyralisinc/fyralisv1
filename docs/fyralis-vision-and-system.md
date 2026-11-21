# Fyralis — the vision and how the system works

*System and examples as of November 18, 2026.*

## The vision

Fyralis is being built so a company can understand its own work as it happens and use that understanding to make progress. A founder should be able to ask, “Are we ready to roll this out?” and learn what has been tested, whose decision is still open, what changed since the last review, and which original records support that reading. If the founder asks Fyralis to get the handover ready, they should be able to leave, return to the same assignment, approve the exact handover when needed, and see what reached the receiving team.

Today, the pieces of that answer often belong to different people and systems. A ticket says the implementation is done. A conversation explains why release acceptance is still pending. Someone on the team knows the next test window. A decision changed after the status report was written. Finding all four records is only the first step. Someone still has to work out how they fit together, preserve the distinctions, and revisit the conclusion when the situation changes. That repeated reconstruction is the work Fyralis aims to take off people's shoulders.

The longer-term ambition is organizational learning. An explanation contributed by one colleague should help the next person understand a similar situation. A surprising outcome should prompt a worthwhile investigation. A method that works across cases should become available for reuse, with its conditions and exceptions intact. An executive should see the few choices that actually need their judgment. The system earns that role by making its understanding traceable, its uncertainty visible, and its actions accountable to the people who hold authority. [Product purpose](../web/PRODUCT.md) · [Learning objectives](reports/learning-system-expert-review-20261011.md)

## How the pieces fit

Start with [one onboarding incident from Slack to a verified outcome](#one-onboarding-incident-from-slack-to-a-verified-outcome), or jump to [the State history example](#one-entry-over-time), [Learning](#learning-and-investigations), [Goals](#goals-decisions-and-outcomes), [Work](#work-and-execution), [Ask](#ask-fyralis-and-the-workspace), or [demonstrated results](#what-fyralis-has-demonstrated).

| Component | The question it answers | What it produces |
| --- | --- | --- |
| **Evidence and Objects** | What was actually recorded, where, and about whom or what? | Source revisions with access rules, stable entity identities, and links between them. |
| **Assimilation** | Given this new information, which parts of our current understanding change? | Source-grounded observations, revisions or corroboration. It can also identify a supported Goal or an unresolved question. |
| **State** | What is our current answer to a specific question about this person, project, system or company? | Versioned entries with original support, history and, for learned conclusions, the observations they depend on. |
| **Learning** | What explains these observations? What might we have missed or now need to reconsider? | Investigations, qualified conclusions, revisions, and evidence-backed accounts of how work gets done. |
| **Goals** | What outcome does someone want, where do things stand, and what could move it forward? | Versioned intent, an assessment of the gap, a proposed next step, and later an assessment of the outcome. |
| **Work** | What has Fyralis been asked and permitted to do, and did it succeed? | A durable assignment, executable jobs, decisions, action records, deliverables and verification. |
| **Ask Fyralis** | What does this mean for me, and how do I follow up? | Cited answers, attributed contributions, and links to the Goal, decision or assignment that owns the next interaction. |

```mermaid
flowchart TD
    Sources["Company records and people's reports"] --> Evidence["Evidence and Object identity"]
    Evidence --> Assimilation
    Assimilation --> Observed["Observed State"]
    Observed --> Learning
    Evidence --> Learning
    Learning --> Inquiry["Open inquiry"]
    Inquiry -->|New evidence or a reply| Learning
    Learning --> Learned["Learned State and capabilities"]
    Observed --> Ask["Ask Fyralis"]
    Learned --> Ask
    Evidence -->|Originals and citations| Ask
    Observed --> Gap["Goal assessment and Next"]
    Learned --> Gap
    Goal["Goal and its owner's intent"] --> Gap
    Gap -->|Accepted step| Work
    Ask -->|Authorized assignment| Work
    Work --> Result["Readback or outcome observation"]
    Result -->|Reassess| Gap
    Result -->|Admitted as new Evidence| Evidence
```

There are several entry points. Learning can investigate a puzzling pattern before anyone declares a Goal. Ask can answer a question without creating Work. Work can carry out a one-off request. A Goal pursuit uses the whole loop when it needs to discover what to do, act, and check whether the desired condition now holds.

## One onboarding incident from Slack to a verified outcome

> “I checked this morning’s acceptance run for accounts O001–O100. Eighteen failed. I think enterprise signups are still going to the old queue. Can someone check?”
>
> — Maya in `#onboarding`

The Slack message, State entries, Learning investigation and first Ask exchange below illustrate how the incident could reach a Goal. The second Ask instruction, approval, queue change and retest come from a recorded local run with synthetic accounts. [Browser journey](reports/goal-ask-browser-20261117.md)

1. **Evidence preserves what Maya said.** When the authorized Slack channel is imported, Fyralis stores the message revision with its author, timestamp, source link and access scope. A colleague with access can open the original later and see exactly where Maya moved from reporting a count to suggesting an explanation.

2. **Assimilation updates State.** Under the onboarding project, the entry answering “How many accounts failed the latest O001–O100 run?” starts at version 1 with “Maya reports 18 of 100 failed,” citing her message. When the acceptance report arrives, its independently measured 18/100 corroborates the count. The queue has its own entry answering “Where do enterprise signups go?” Reading the saved configuration establishes its current value, `legacy`. The team's routing instructions name `blue` as the intended queue. These records establish a configuration mismatch. Whether it explains the failures is still open.

3. **Learning turns the mismatch into a testable question.** It follows the count back to the cohort report and the route back to the configuration and instructions. The legacy route could explain the failures. An unrelated problem could also cause them even with the right queue. Learning keeps the inquiry open and records what would help settle it. After an approved routing change, rerun the same 100 cases and check which failures persist.

4. **Ask Fyralis explains the finding to the owner.** The owner asks, “What do we know about the 18 failures, and what would tell us whether routing matters?” A grounded answer can say, “The acceptance run confirms 18 failures. Enterprise signups currently go to `legacy`, while the approved instructions specify `blue`. A retest of O001–O100 after correcting the route would tell us whether this cohort still fails.” The owner can follow the citations to the measurement, configuration and instructions before deciding whether to act.

5. **The Goal defines success.** The owner declares “Reduce onboarding failures below 2% for fixed cohort O001–O100” and asks Fyralis, **“Complete this goal.”** Gap compares the baseline with that criterion. At most one of the 100 accounts may fail. Next selects a read-only investigation, which checks the current configuration and still measures 18/100. The Goal stays open. The next step is to correct the route.

6. **Work changes the queue, then verifies the outcome.** Bob, the authorized reviewer, approves the exact change of the enterprise queue to `blue`. Work applies it. A separate check reads the persisted configuration and exercises the same 100 onboarding cases. It returns **0 failures out of 100**. The decision record shows who approved the change, the configuration read shows what was saved, and the retest supplies the evidence that the Goal's threshold was met. Fyralis closes the Goal as achieved. The owner can reopen the saved Ask or Goal and see the result. [Recorded result](../artifacts/goal-ask-browser-20261117/result.json) · [Closed Goal and its evidence references](../artifacts/goal-ask-browser-20261117/model/final.json)

When that retest enters the illustrative State history, the same failure-count entry advances to version 2 with “0 of 100 failed on the post-change retest.” Version 1 still explains why the team acted. A later reader asking “Did we fix onboarding?” can recover both measurements and see that this cohort passed the retest after the routing change. Performance on future cohorts remains a separate question.

## From company records to Evidence

The supported local snapshot workflow can combine selected Slack conversations, Jira issues and comments, Notion pages, Fireflies transcript exports, and reviewed web documents. It captures and normalizes material within an authorized scope. A snapshot covers the sources and dates actually collected. Continuous synchronization, source deletions, and each employee's upstream permissions require their own connector support. The single-operator snapshot importer uses the operator's approved capture scope. [Company-source workflow](runbooks/company-sources-local-v1.md)

The first durable record is **Evidence**. A captured revision carries its content, tenant, source instance, native item and revision keys, original locator, access label, source timestamps and author when available, and a digest of its payload. Fyralis also records when it received the material. An edit can advance the current source revision and trigger reconciliation. Duplicate delivery, an older revision, a missing predecessor, and conflicting revisions have distinct outcomes. A late import therefore need not become the latest company position. Structured documents retain section and block information so a passage can be read in context. [Evidence contract](../src/fyralis/evidence/types.py) · [Document model](../src/fyralis/evidence/document_types.py)

An **Object** gives a person, organization, project, system, document or other subject a stable identity across records. A source-native account or issue reference can establish a precise match. Names and aliases help with discovery, while a contextual match can require other evidence. Two people can share a name. The person writing a status update can be reporting somebody else's work. Fyralis records how a mention was bound, can retain ambiguity, and keeps the history of corrections. That matters downstream because a mistaken identity can attach a belief, a Goal, or a request for judgment to the wrong person. [Object identity and binding contracts](../src/fyralis/objects/types.py)

## Assimilation and the structure of State

**Assimilation interprets what the available sources establish about their subjects.** It reads the incoming records alongside relevant existing State. It can look up identities, recover earlier observations, or search originals when a reference or change is unclear. The model proposes the meaning. The application checks that the referenced records were issued for this run, that the subject and operation are allowed, and that the versions and access rights still permit publication. Related identity, State, Goal and inquiry changes can be validated and committed together. A rejected proposal can receive targeted feedback for a bounded correction. [Assimilation guidance](../src/fyralis/semantic_loop/prompts.py) · [Publication and recovery checks](reports/assimilation-state-verification-20260929.md)

A **State entry** is a maintained answer to one material question about one Object. The question is called its *dimension*. “What is the rollout decision for this release?” is a dimension. “The owner has placed rollout on hold pending review” is an answer. “Who receives the handover?” deserves a separate entry because the receiving team can change while the hold stays in force. The subject owns the entry, and other participants can be referenced from it. This lets Ask or Learning recover the relevant answer without assembling a new summary of every message about the release.

| Part of a State entry | Why it matters |
| --- | --- |
| **Owner, dimension and stable entry ID** | Identify the subject and the question being maintained across updates. A company-level owner can hold a supported observation when a more specific subject has yet to be established, with the uncertainty intact. |
| **Statement, version ID and predecessor** | Preserve the exact answer used at a point in time and connect it to the earlier answer. Different readers can inspect what changed between two assessments. |
| **Lifecycle and time** | A continuous property can persist until revised. An episodic question can close with a reason. The record distinguishes when Fyralis wrote it from when the underlying change took effect, where the evidence establishes that time. |
| **Basis and corroboration** | The basis identifies the originals establishing the answer. Another original can corroborate an existing version. A revision can extend earlier support or replace it when the earlier source no longer supports the current statement. |
| **Formation and dependencies** | Observed State records source-grounded meaning. Synthesized State also refers to the specific observed State versions used by Learning and its publication receipt. These links make a later challenge to the conclusion traceable. |
| **Visibility and scope** | The tenant, authorized scope, source dependencies, and distinction between the directly grounded subjects and contextual references constrain what a person or model can use. |

In PostgreSQL, `semantic_runs.object_local_state_entry_versions` holds the versions. The object's State record identifies its active entry versions. Separate support edges can attach corroborating Evidence to an exact version without rewriting its statement. The system can recover an older answer after revision or closure. It can also flag a learned conclusion for support review when an underlying observation changes. [State record and writer](../src/fyralis/semantic_loop/object_states.py) · [Entry storage](../migrations/semantic_runs/009_object_state_entries.sql) · [Corroboration storage](../migrations/semantic_runs/014_state_semantic_compiler.sql)

### One entry over time

This illustrative history shows how the same release could appear in memory. The wording is explanatory.

| Incoming material | What happens to “What is the rollout decision?” |
| --- | --- |
| A planning note says the lead proposes a Friday rollout, subject to acceptance. | **Add.** The first answer records a proposal, the condition and its source. Approval is open. |
| The release owner puts rollout on hold pending review. | **Revise.** The same entry gets a new version. The planning note remains available to explain what people previously expected. |
| Minutes independently confirm the same hold. | **Support.** The minutes can corroborate the current version. The answer still says the rollout is on hold. |
| The owner clears the hold for staging only. | **Revise.** The new answer preserves the environment and the owner. Production still requires its own decision. |

Now suppose an engineer also reports that a local replay passed. That fact belongs under a testing or readiness question. Assimilation can preserve it alongside the production hold. If sources genuinely disagree about the same event, their attribution, dates and criteria matter. An unresolved disagreement can be the most accurate current answer. Routine acknowledgements can remain searchable in Evidence without becoming State. [State question, ownership and perspective rules](../src/fyralis/semantic_loop/prompts.py)

## Learning and investigations

**Learning works across observations and over time.** Assimilation can record that a team finished code on Monday and deployed on Thursday. Learning can ask what happened between the two, whether other releases show the same delay, and what evidence would distinguish a shared dependency from three unrelated incidents. Here, *learning* means revising company records that people and later runs can inspect. The durable result lives in the company's data.

1. **Choose a question.** A background pass receives a bounded set of changed observations, earlier conclusions needing review and relevant open inquiries. A consequential uncertainty can earn attention because an answer would change a decision. A surprising connection can also earn attention before anyone knows its business value.
2. **Investigate.** The model can follow Object histories, read original passages or complete source pages, examine related Goals, compare cases, and look for contrary evidence. Multiple messages about one incident can corroborate that incident. They still count as one incident when evaluating recurrence.
3. **Decide what the evidence warrants.** Learning can publish a scoped synthesis, revise or retire a previous belief, settle a local question, or keep an investigation open. A persistent **inquiry** holds the question, a provisional explanation, relevant evidence and the next observation that would discriminate between possibilities. Later evidence can advance that same inquiry, disprove its premise or resolve it. A pass can also finish with no new finding.
4. **Carry the result forward.** Subsequent Ask answers and Goal assessments can use an admitted conclusion and trace its basis. A later source can challenge an earlier finding. The system retains question progress and publication receipts so acknowledged work can be recovered within its original limits.

For example, in a real-model study of saved Alpen records, Learning investigated a missed deployment milestone. The records supported code delivery and exposed separate threads involving architecture sequencing, review throughput, and deployment setup. The investigation kept the causal link to the missed milestone uncertain. It yielded a provisional account with a clearer next evidence need. That pass published no synthesized State. This is a useful outcome for a reader deciding what the records can actually explain. [Scientific Learning](../src/fyralis/semantic_loop/scientific_learning.py) · [Recorded Alpen investigation](reports/learning-processed-alpen-20261009.md)

### Learning from people and from practice

Some knowledge never reaches a ticket. In the people-learning implementation, an investigation can check existing records first, identify a person with firsthand context, and ask a focused question. Their reply becomes attributed Evidence. Assimilation and targeted Learning can then revisit the same subject and inquiry. The colleague's account retains its scope, and a later reader can inspect what the colleague actually supplied.

In a synthetic release study with real models, the records showed that A-204 was marked complete on Monday and deployed on Thursday. Fyralis asked what work or waiting happened between those events. A simulated employee, given private notes, explained that code and unit tests were complete, but integration checks had to wait for a reserved partner test environment. The reply changed current State and a colleague's cited answer. Two earlier releases had similar gaps. Their causes remained open. A separate study on the same development branch carried voice, a photo and a PDF through intake and correction, preserving the distinction between a machine reading, a person's report of an original, and the original itself. These are bounded studies with simulated contributors. The report locations are listed under [Implementation and evidence](#implementation-and-evidence).

A **capability** records a bounded ability the evidence supports. Its *operating program* describes inputs, outputs, roles, steps, conditions, handoffs and known gaps. Individual **episodes** record occasions when the ability was exercised. A new episode can qualify the company's understanding without changing the reusable method. For example, a controlled reconstruction supported an ability to deliver an identifiable Alpen Testnet release. An observed hotfix outside the usual release branch narrowed when the method could be relied on. Mainnet readiness and complete product signoff remained separate questions. Using a method for real work requires a current installation, an authorized actor and a fresh assignment. [Capability model](../src/fyralis/semantic_loop/capabilities.py) · [Alpen capability example and proof scope](reports/learning-first-class-capabilities-20261022.md)

## Goals, decisions and outcomes

A **Goal** names a desired condition, its owner, its source and its version. “Reduce onboarding failures below 2% for accounts O001–O100” gives the system an outcome to assess. “Change the routing queue” is one possible intervention. A declared Goal records intent. An inferred Goal lets Fyralis surface a pursuit suggested by the evidence for review. Execution requires the appropriate authority. A Goal can have required or contributing child Goals and alternative routes, each with a rationale. A scenario can compare proposed route changes before someone accepts them. [Goal contract](../src/fyralis/semantic_loop/goals.py) · [Goal relationships and routes](../src/fyralis/semantic_loop/goal_graph.py) · [Scenarios](../src/fyralis/semantic_loop/scenarios.py)

| Stage | What Fyralis does |
| --- | --- |
| **Gap** | Compares the desired condition with current originals. It explains the current position, marks individual conditions satisfied, unsatisfied, blocked or unknown, and can identify who could clarify or change a condition. |
| **Next** | Proposes a factual question, an owner choice, an action, or a related Goal. It can also report insufficient context or no supported next step. A ready recommendation carries its rationale and evidence. Adoption and execution require their own checks. |
| **Pursuit** | On an authorized instruction, preserves the accepted Goal version, criteria and requester instruction. It coordinates assessment, selection, handoff to Work, observation and reassessment. One pursuit can need several jobs. |
| **Outcome** | Compares what happened with what was expected. The system can distinguish the completed action, its immediate effect, and its contribution to the parent Goal. A new measurement can establish achievement while the degree of causal credit remains uncertain. |

When a choice belongs to a person, Fyralis can create a **Decision** with an exact question, options and authorized decision maker. An accepted, scoped delegation can let another person exercise that authority within its limits. A reply explaining the situation, a decision choosing an option, and approval of a particular write each have a different effect. When assessing achievement, the closure path requires evidence of the outcome. A plan, an approved change, or a successful execution receipt on its own cannot supply the measurement. [Gap](../src/fyralis/semantic_loop/goal_gap.py) · [Next](../src/fyralis/semantic_loop/goal_next.py) · [Outcome assessment](../src/fyralis/semantic_loop/goal_outcomes.py) · [Goal closure](../src/fyralis/app/goal_pursuit_closure.py)

## Work and execution

**Work is where an instruction becomes an assignment a person can return to.** The assignment records what was requested, which Goal it belongs to where applicable, whose turn it is, and what would count as a result. The Work view brings the current step, blocking decision or verified deliverable to the front. The original link connects the person back to its jobs, decisions and earlier runs. [Assignment reader](../src/fyralis/product/work_assignments.py) · [Work interface and verified journeys](reports/fyralis-founder-work-redesign-20261117.md)

1. **Prepare.** Fyralis can select a reviewed method or author a one-off plan from the tools actually available. Preparation binds the outcome to concrete inputs, steps, resource IDs, permitted actions, handoffs, approval requirements and completion checks. For example, a Jira verification step must be able to read the relevant issue. A plan that can only read company files cannot verify a Jira comment.
2. **Execute within the agreement.** The runner records a versioned plan. Typed handoffs pass a result from one step into the next, such as the conversation ID returned when opening a Slack message. The dispatcher checks the active grant for the actual tool, account and resource. The worker tracks progress within its limits for time, tools and model usage.
3. **Wait and adapt.** Work can stop at an exact approval, wait for a reply, ask for missing information, or revise a plan after a changed instruction or source. A matching reply can wake the waiting assignment when the scoped worker and grants are installed. A human pause takes precedence. If the text to be published changes, the earlier approval cannot authorize the revised text.
4. **Verify and recover.** An action journal records an intended effect before dispatch. Where a connector supports reconciliation, an interrupted write can be checked against the destination before another write is considered. A separate readback can establish that the approved comment or file exists with the expected contents. An ambiguous effect remains unresolved until the system can establish what happened. The verified result returns to the assignment and, where relevant, to Goal reassessment. [Work contracts](../src/fyralis/execution/contracts.py) · [Work integration](reports/work-system-integration-20261111.md) · [Recorded Jira recovery cases](../artifacts/shared-effect-recovery-20261118/summary.json)

Work also supports **teaching a method**. A person can describe a result, correct a proposed method, review a bounded trial, and explicitly choose whether to save the qualified method for future use. A correction to one case can stay local. A future-method change gets its own reviewed version. Another person using it needs their own access and current inputs. Local workflows have exercised file and table handling, document production and scoped repository checks. A finite maintenance agreement can periodically recheck a supported condition. Adoption and measured improvement are tracked separately so that reuse alone does not count as business impact. [Workflow teaching](reports/conversational-workflow-teaching-20261026.md) · [Tools, maintenance and measurement](reports/company-harness-modular-20261024.md)

## Ask Fyralis and the workspace

Ask is the conversational entry into the same system. From Home, a person can ask a company-wide question. From a Goal or an open record, they can ask about what they are already reading. Ask starts with relevant, authorized State. For a comparison it may need several entries and their histories. For exact wording, disputed detail or an explicit source check, it can retrieve original passages. Released factual answers carry citations that a reader can open under their current access. Retrieval can use exact identifiers, wording, Objects, authors, time ranges, provenance and optional vector similarity. A search miss leaves open the possibility that the relevant record was outside the available sources or search scope. [Product Ask](../src/fyralis/product/ask.py) · [Answer release](../src/fyralis/answering/service.py) · [Retrieval paths](../src/fyralis/retrieval/algebra.py)

The conversation also accepts corrections, reports and instructions. “Staging passed this morning. What still blocks production?” can supply an attributed observation and ask a question in the same message. The human report has its own processing history. A saved answer can be reopened, a citation can lead to the underlying passage, and an explicit instruction can prepare Work or start an authorized Goal pursuit. Quoted text stays distinguishable from the user's own instruction. A proposed change to an existing assignment needs to reach its actual Work controls before the accepted instruction changes. [Conversation behavior](reports/unified-ask-conversation-20261022.md) · [Ask and Work recovery record](learnings/current.md)

The surrounding views answer different practical questions. **Home** brings forward Goals and decisions needing the person's attention. **Goals** lets them inspect the desired outcome, current position, conditions, related Goals and original sources. **Work** shows the active step, who needs to respond, and what was verified. **Work requests** support agreements between a requester and a provider, including terms, delivery and acceptance. **Updates, history and source views** let a reader inspect why a position changed. Saved drafts and authenticated reads keep an interrupted conversation tied to its person and context. [Workspace purpose map](reports/product-purpose-map-20261102.md) · [Work requests](../src/fyralis/app/capability_requests.py)

## What Fyralis has demonstrated

### Asking what is actually live

In a recorded Alpen browser run, a person asked about engineering ticket STR-3768. Ask combined State with the original ticket description and comment. It distinguished a three-host requirement, a reported two-host plan and a pending one-host proposal. Live results were still unverified. The reader could open both cited originals. In the same study, an insurance question with an unsupported premise elicited an answer that distinguished a proposed coverage tier from a policy actually in force. These were real-model answers over saved company material. [Questions, results and source checks](reports/ask-state-first-20261022.md)

### Preparing an incident handover from an empty workflow catalog

In a November 18 local replay of Alpen incident STR-4366, the Goal was to prepare the incident review. There was no prebuilt method. A real model authored a Slack plan to ask the incident owner where the handover should go and what the rollout decision was. The simulated owner identified the receiving queue and confirmed that rollout was on hold. Fyralis used the reply and a verified local replay to draft the Jira handover, corrected an invalid approval rule, and obtained simulated approval for the exact text. The simulated Jira service received one comment. A separate read returned that comment, and a fresh signed session reopened the original assignment with the Goal achieved. The achieved outcome was a verified handover. Production deployment still awaited its own decision. [Plans, reply, approved comment and independent readback](../artifacts/alpen-unbuilt-reply-20261118/live/result.json)

### Pursuing a measurable business outcome

A user opened a synthetic onboarding Goal in the actual local web app and typed “Complete this goal.” The fixed cohort contained 100 accounts, with 18 failures and a target below 2%. The model first investigated. The evidence still showed 18 failures, so the Goal stayed open. It then prepared a bounded routing change and waited for Bob's approval. After the approved change set the local queue to blue, a separate check ran against the same cohort and found zero failures. Reassessment closed the Goal, and both the saved Ask and the direct Goal link showed the result after reload. This exercised the browser, authenticated API, real model and local execution system with synthetic accounts. [Browser journey and durable readback](reports/goal-ask-browser-20261117.md)

### Delivering a review brief for a real pull request

In a local pilot on Fyralis's own pull request #19, the requested deliverable was a Markdown review brief. Its recommendation was to hold the merge at commit `d4933e0` until mergeability and required checks were visible. A human approved the brief. Work published the file, and independent readback confirmed that the approved, published and browser-downloaded copies had the same digest. The original assignment reopened with the verified result. The scope of that approval was publication of the brief. The merge decision stayed with the reviewer. [Local PR #19 pilot and publication proof](reports/fyralis-founder-work-redesign-20261117.md)

## Implementation and evidence

Fyralis is a Python modular monolith backed by PostgreSQL, with a React web client and workers for admitted background processing. The application composition root assembles the stores, adapters and services available in a particular host. The model interprets meaning, chooses research questions and proposes plans. Application code controls identity, access, version checks, publication, dispatch and receipts. The web client reads authorized projections of these records. This division lets a saved result be reopened and inspected independently of the model conversation that produced it. [Runtime composition](../src/fyralis/app/compose.py) · [Module dependency map](../architecture/dependencies.json)

| Implementation area | Responsibility |
| --- | --- |
| `foundation`, `connectors`, `ingestion`, `evidence` | Scope identities and access, acquire source observations, track delivery, retain revisions and originals, and route eligible changes. |
| `objects`, `memory`, `retrieval` | Ground entity references, store versioned evidence-backed Propositions used by supported memory paths, and find authorized context. The current State-only Assimilation path writes Object State entries directly. The Proposition store is a separate representation. |
| `semantic_loop`, `workflows`, `answering` | Own State admission, scientific Learning, inquiries, Goals and capabilities, coordinate intake and reconciliation, and release answers with checked citations. The Python `workflows` package here coordinates semantic intake. User-taught executable methods use the Work authoring path. |
| `tools`, `execution`, `providers` | Describe available operations, constrain tool effects, run and recover Work, and connect model transports with usage accounting. |
| `app`, `product`, `web` | Assemble services, expose authenticated operations, and present Home, Ask, Goals, Work and sources. The separate `fyralis_evaluation` package runs studies and fixtures. |

Three distinctions matter when interpreting what works today.

- **Accessible then and accessible now.** A frozen snapshot identifies the inputs behind a result. Current permissions still govern opening it or its originals. A local two-person release demonstrated distinct personal reads and withdrawal and restoration of source access. The breadth of a real deployment depends on its actual roster, connector entitlements, installations and grants. [Individual-access proof](reports/unified-release-individual-access-20261106.md)
- **Grounded and complete.** A citation can resolve correctly even when the answer omits something important. In a separate Product Ask comparison, the model received all ten selected State entries and recovered a later release direction. It still omitted a bulk-recovery prerequisite, a small-batch alternative and the explicit decision to pin dependencies by tags. Readers can inspect the originals, and preserving material qualifications through synthesis remains an open quality problem.
- **Executed locally and operating in a company.** The examples identify where real models, saved company sources, simulated employees or tool endpoints, actual browser interactions and independent checks were used. Together they show working product paths. Reliable discovery across an entire company, sustained operation against live accounts, and measured business benefit across teams remain broader qualification questions. [Current engineering record](learnings/current.md)

The people-learning, media and ten-entry Ask studies cited above were recorded on the separate `codex/multimodal-ingestion-20261111` development branch. At Git revision `1160d2b8`, their reports are `docs/reports/human-question-value-live-20261112.md`, `docs/reports/media-elicitation-finish-20261112.md`, and `docs/reports/qualified-findings-live-20261112.md`. The first traces a new fact from a person's answer into a colleague's understanding. The second traces a correction back to its original inputs. The third shows precisely where a relevant fact reached the model and disappeared from the final answer. Each is evidence for its own recorded configuration.
