# Fyralis operating process understanding and approved operating programs

Date: 2026-10-15. Status: proposed system design and reviewer orientation.

Fyralis should learn how a company repeatedly makes decisions and coordinates work, maintain that understanding as the company changes, and eventually help the company improve those operating methods. The immediate extension is a maintained model of the company's operating processes. A later extension turns explicitly approved parts of that understanding into programs that can govern real decisions.

The recommendation is to extend the existing Evidence, Objects, State, Learning, Goals, authority, and outcome components. Prove that process understanding adds value before introducing a persistent process registry or an execution platform. The existing contracts provide useful foundations; the proposed operating process feature has not been implemented or qualified by this report.

## Why we are extending Fyralis

A system can know many facts about a company and still fail to explain how the company works. It might know about an audit, several engineering fixes, a release target, and a delayed report without connecting them into the procedure that turns a security finding into an accepted resolution.

That missing connection matters because a founder usually needs to understand a mechanism: which decisions are recurring, what determines them, who participates, what blocks progress, which exceptions occur, and how the results affect company goals. A list of tasks or a summary of conversations does not provide that explanation by itself.

For manufacturing, this becomes especially valuable. A company may repeatedly choose suppliers, accept incoming materials, schedule production, release finished goods, or extend customer credit. Improving one recurring decision procedure can affect many subsequent cases. To improve supplier selection, for example, Fyralis must first reconstruct how quotes, quality requirements, approvals, receipts, and production results currently influence the decision. It must then distinguish a suggested better method from an approved method and from evidence that the method actually improved results.

Alpen provides a concrete starting point because its audit and launch records contain stated constraints, coordination across teams, individual work items, and review steps. The same separation between a general process and individual cases applies in manufacturing. Success on Alpen would establish a software-company example; industrial quantities, physical measurements, and manufacturing integrations would require their own qualification.

For a reviewer, the central question is whether the extension produces a more accurate, reusable explanation of company operation and keeps that explanation current. A new diagram, database table, or well-written account is useful only insofar as it helps establish that behavior.

## The scope and the important terms

The original vision combines company understanding, policy design, approved execution, and improvement through outcomes. Those are connected stages with different requirements.

| Term | Meaning | Alpen example |
| --- | --- | --- |
| Evidence | A preserved original record, with source identity and provenance. Its contents can be incomplete or mistaken. | A Slack instruction or meeting transcript. |
| Observed State | Fyralis's maintained, source-grounded interpretation of what records establish, including attribution and scope. | A recorded instruction that critical and high findings should be addressed before public launch. |
| Case | One occurrence of work or decision-making within a process. | Handling a particular security finding. |
| Process model | Fyralis's maintained understanding of a recurring operating practice, including stated procedures, observed cases, exceptions, dependencies, and uncertainty. | How Alpen tracks, fixes, reviews, and disposes of audit findings. |
| Workflow | The sequencing and coordination of activities within a case. | Request a fix, arrange review, and prepare publication. |
| Decision rule | A condition used to choose or permit a course of action. | A defined review requirement before accepting a resolution. |
| Operating program | A versioned, explicitly approved contract governing a recurring class of decisions and actions. | A future approved procedure for handling an eligible class of findings. |
| Decision instance | A particular choice, its inputs, alternatives, actor, authority, and governing program version where applicable. | Whether a particular finding can be accepted as resolved. |
| Outcome | Evidence about execution, immediate effects, and the contribution to a broader objective. | Whether review occurred, whether the fix was accepted, and whether security readiness improved. |

A process model can contain descriptions of what people say should happen and what appears to happen in practice. Those meanings must remain distinguishable. A draft improvement adds a third meaning: what someone proposes should change. Approval establishes a fourth fact: which specified behavior an authorized party has adopted.

An operating program includes workflow, decision rules, scope, constraints, authority, permitted actions, exception handling, and expected outcomes. A process model can remain incomplete and useful. An executable program needs sufficient precision for its authorized scope; an unknown approval rule can prevent a particular action from proceeding.

| Implementation status | What it covers |
| --- | --- |
| Existing foundations in the inspected code | Evidence, identity, observed and synthesized State, Retrieval, Learning, Investigations, bounded scheduling, journals, Goals, human Decisions, authority, and Goal outcome contracts. Their existence does not establish production qualification. |
| Separate experimental implementation | Progressive company synthesis and direct update handling in the incremental synthesis checkout. Qualification and activation remain specific to its recorded runtime and receipts. |
| Proposed immediate behavior | Discovering and maintaining recurring process understanding, distinguishing cases from procedures, and proving appropriate reuse and revision. |
| Proposed only after the core gate | A stable process descriptor, lookup, and authorized projection where existing records prove insufficient. |
| Future program capability | Versioned program approval, external capabilities, durable business execution, reconciliation, and program-level outcome evaluation. |

## The architecture from evidence to improvement

The first loop maintains understanding. The second, later loop changes company behavior under explicit authority.

```mermaid
flowchart TD
    A[Company records and observations] --> B[Evidence]
    B --> C[Assimilation and governed identity]
    C --> D[Observed State and source grounded Goals]
    D --> E[Learning]
    B --> E
    R[Authorized Retrieval and Search] --> C
    R --> E
    E --> F[Learned State and Investigations]
    D --> G[Proposed process model view]
    F --> G
    G --> H[Answers and Goal assessments]
    G --> I[Future proposed operating program]
    I --> J[Explicit review and approval]
    J --> K[Future authorized execution]
    K --> L[External result and outcome observations]
    L --> B
```

Retrieval, admission, access control, version checks, journals, and recovery support these paths. They are software responsibilities that apply throughout the loops. The arrows show intended information flow, rather than claiming that every component shown is already wired for process models.

The original proposal's terms such as Company Physics and Working Graph describe product concepts. In the implementation discussed here, the relevant foundations are the actual Evidence, Object, State, Retrieval, Goal, Learning, and application contracts. A reviewer should evaluate those concrete boundaries rather than infer the existence of a separate physics engine or a complete company execution runtime.

## What each component is responsible for

| Component | Responsibility and output | Boundary |
| --- | --- | --- |
| Connectors and ingestion | Capture source records and supported revisions, preserve source metadata, and submit observations into the existing ingestion path. | Capturing a message does not verify the event it describes. Missing connector coverage is not evidence of inactivity. |
| Evidence | Preserve original source records, provenance, revision identity, and the basis used by downstream interpretations. | A source claim remains a claim at its established scope. |
| Objects and identity | Establish governed identities and source bindings for enduring company subjects. Preserve ambiguity and apply trusted identity mutations. | Similar names or shared participants do not prove identical subjects. Learning cannot bypass the Object registry to merge them. |
| Assimilation | Interpret new sources against relevant company context; update observed State, source-grounded Goals, and consequential inquiries through existing admission. | Preserve source-established meaning without inventing unobserved events, authority, or company-wide rules. Synthesized State remains outside its ordinary write authority. |
| State | Maintain versioned answers to useful company questions, with source support, ownership, scope, and history. Store observed and admitted synthesized entries with their distinct lineage. | State is derived understanding; previous State cannot independently corroborate itself. |
| Retrieval and Search | Return authorized candidate context, exact records, relevant history, and original sources when needed. | Ranking establishes neither semantic identity nor completeness. Empty or partial results cannot establish company-wide absence. |
| Learning | Connect observations across cases and time, identify processes and explanations, assess contrary evidence, revise learned understanding, and maintain worthwhile unresolved research. | Semantic judgments need evidence. A process description or proposed improvement supplies no action authority. |
| Investigations | Preserve a grounded unresolved question, its working understanding, useful evidence needs, and continuation context. | An inquiry is not an accepted positive conclusion or proof that the suspected issue exists. |
| Learning worker and pending work | Schedule bounded work from committed observations, maintain review obligations, and preserve work across interruptions and concurrent arrivals. | Queue completion is processing evidence; it does not establish complete company understanding. |
| Admission and canonical writers | Resolve issued references, enforce authority and applicable publication rules, check current versions, and commit accepted effects. | Structural validity cannot prove the interpretation is true. |
| Journals and recovery | Preserve exact attempts, accepted effects, and replay information so interrupted work can recover without silently recreating completed work. | A journaled draft is not a published claim. Internal replay does not guarantee a future external action happened exactly once. |
| Proposed process descriptor and view | Group relevant claims and cases under a stable process identity and assemble an authorized readable account. | It must not become an independently editable second copy of facts or an indirect route around admission. |
| Goals and Goal assessments | Maintain intended outcomes and assess the supported relationship between current conditions, gaps, and progress. | A process and a Goal have different identities. An accepted fix does not automatically complete a launch Goal. |
| Decisions and authority | Record bounded human choices and check the actor's applicable authority through trusted services. | Existing product-level decision and authority contracts are foundations, not a general grant to operate external systems. |
| Future operating runtime | Execute an approved program within its scope, route required approvals, record actions, and reconcile external results. | Execution requires its own contracts and proof. Model confidence and job titles cannot supply missing permission. |
| Outcomes and feedback | Compare expected execution and effects with original observations; inform future assessments and proposed revisions. | Completion, immediate benefit, and contribution to the company objective require separate evidence. |

The existing boundaries are visible in the [native Assimilation policy](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/native_joint_policy.py), [State contract](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/object_states.py), [Learning assessment](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py), [Decision contract](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/decisions.py), and [authority contract](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/authority.py).

## The boundary between Assimilation and Learning

Assimilation already performs interpretation. It may connect material within its issued batch, preserve a source-reported mechanism, reconcile an explicit correction, and record a documented general procedure. It should not be reduced to extracting isolated sentences or copying status fields.

Learning performs sustained synthesis and investigation across the available company record. Its additional job in this proposal is to recognize recurring processes, distinguish cases and variants, connect them to dependencies and goals, and maintain those explanations through later evidence.

The distinction is therefore about supported meaning and mutation responsibility, rather than a rule that all reasoning belongs to Learning. A source-stated operating rule belongs in observed State. A novel empirical claim about a recurring practice belongs in Learning's assessment and publication path. A process view can combine both without relabeling either.

For example, a meeting can directly establish that a team intends to request fixes, then obtain auditor reviews, then publish reports. Assimilation can preserve that sequence. Determining whether actual cases follow it, whether particular exceptions recur, or why review delays happen requires further reconstruction and potentially Learning.

### Whether Assimilation needs to change

No structural change is required for the first process-understanding experiment. The current native policy already requires preserving mechanisms, rationale, constraints, dependencies, attribution, conditions, and applicable time. It also distinguishes a proposal from acceptance, a requirement from fulfillment, and implementation from verification.

The practical gate is whether the relevant meaning actually survives into Alpen State. Compare original sources with the retained answers. If a record's fix-to-review dependency becomes only an answer such as “audit work is ongoing,” the first loss occurred in extraction. Address that evidenced loss in the affected Assimilation paths before treating downstream process synthesis as the remedy.

Original-source reads remain available to Learning, but repeatedly rediscovering an important omitted procedure is a reason to repair its upstream retention. A focused change should preserve the missing relationship and its qualifications through publication, later revision, and recovery. Adding another prompt instruction alone would not demonstrate the repair.

There is relevant precedent: the [relationship meaning coverage report](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/reports/relationship-meaning-coverage-20260929.md) documents source relationships omitted before State admission and a failed semantic qualification despite mechanically successful processing. This is why a reviewer must inspect retained meaning against original sources.

## What the process model should contain

The process model is a maintained explanation assembled from supported records. It should answer, where evidence permits:

- What recurring work or decision does this process cover, and what is outside its scope?
- What starts a case, and how can that case be identified across records and systems?
- What inputs, decisions, constraints, and dependencies matter?
- Which people or teams perform, review, coordinate, or approve each part, with what supporting evidence?
- What procedure is stated, what behavior has been observed, and which variants or exceptions exist?
- How do cases connect to goals and outcomes, and which important questions remain unresolved?

These are useful questions, not mandatory fields to fill with guesses. A company can have a partly documented process whose trigger or approver remains unknown.

The proposed persistent representation, if the core experiment justifies it, is a thin descriptor that references existing knowledge. Its conceptual contents are a host-established process identity, a name and scope, references to maintained claims and cases, and version/history information. It can reference existing Objects and Goals. A current view resolves the claims through authorized canonical readers; an historical view uses the versions that supported it at the time.

The descriptor needs to preserve the distinction between an exact version used as assessed support and a maintained entry whose current version may have changed. A support change can make a learned conclusion pending review rather than silently replacing its old premise with new text. A readable view should expose that condition.

This illustrative structure explains the relationships; it is not a proposed wire schema or migration:

```text
Process identity: Security finding resolution
Scope: Alpen human audit findings

Stated procedure: references to observed State answers
Observed cases: references to finding histories and their source records
Learned explanations: references to admitted synthesized State
Related objectives: references to supported Goals
Unresolved questions: references to grounded Investigations
History: descriptor versions and the exact supporting versions used
```

A descriptor must not smuggle new assertions into its labels or relationships. For example, linking a person as an approver, a Goal as dependent on the process, or a case as belonging to it makes a semantic claim. That relationship needs support, access checks, and the appropriate admission path. Name and scope are also fallible maintained interpretations.

Reuse existing maintained targets and governed Object identities where they fit. Do not create an Object for every workflow step or a new global ontology merely to draw a process. The exact identity and persistence mapping should be chosen after the executable core reveals what cannot be represented cleanly with existing records.

### Respect existing Learning publication rules

The current inspected Learning assessment requires assessed observed support, checks case separation, and requires at least two grounding cases for a new, retained, or strengthened positive learned claim, together with a falsification test. Different source IDs or Object IDs do not make independent cases. A source-stated rule is already observed knowledge, so copying it into synthesized State is not new Learning. Correction or retirement can have different evidence requirements.

The process view can reference an observed procedure without manufacturing a new empirical learned claim. A claim that the procedure repeatedly fails in practice must pass the applicable Learning policy. If a useful claim cannot pass, retain its narrower supported meaning or a grounded inquiry. This proposal does not authorize weakening those rules. See [the existing guidance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py).

## How Learning discovers and maintains processes

Learning needs both discovery and maintenance. Maintenance revisits known understanding when relevant evidence changes. Discovery finds a process, connection, exception, or contradiction that has not already been linked.

The intended pass follows the existing researcher and trusted-host separation:

1. **Claim bounded work.** The host selects committed observations and due reviews within the current authorized scope and budget. It preserves the frozen claim so later arrivals are not accidentally acknowledged.
2. **Deliver meaningful context.** Supply changed observations, relevant prior accounts, their exact assessed support, useful cases, and unresolved questions. Clearly distinguish missing, withheld, partial, and unavailable context where the boundary permits it.
3. **Find candidate processes.** Search names, subjects, relevant decisions, constraints, prior accounts, and case records. Retrieval supplies alternatives; Learning judges whether they describe the same process, a variant, a dependency, or unrelated work.
4. **Reconstruct cases.** Group records using supported case identity, such as an issue reference and explicit links. Keep multiple reports of one occurrence within the same case. Mark uncertain mappings rather than inventing joins.
5. **Determine the warranted change.** Reuse a process model, revise it, propose a new candidate, preserve a scoped exception, or leave a useful question open. A case update need not alter the general procedure.
6. **Acquire missing evidence selectively.** Read an original source, retrieve contrary cases, or continue an investigation when the missing information could change the judgment. A partial read must remain partial.
7. **Propose explicit effects.** Distinguish new supported understanding, revision, a required no-change review, and unresolved research. An internally plausible account is not yet a committed effect.
8. **Validate and correct.** The host checks issued references, access, ownership, target versions, support, and applicable publication rules. Correctable mistakes receive actionable feedback and bounded correction; changed semantic context returns to Learning for reconsideration.
9. **Publish through canonical writers.** Preserve exact accepted effects, lineage, and recovery information. Concurrent target changes cause refresh or conflict handling rather than a silent overwrite.
10. **Settle only completed work.** Preserve unreviewed obligations, investigations, pending publication, budget pauses, and new arrivals. Reuse the accepted current version in subsequent work.

The [incremental synthesis plan](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/fyralis-v1-learning-incremental-synthesis-20261013.md) already describes much of this direction for general company understanding. Process discovery should extend that Learning system rather than introduce another researcher, scheduler, or memory store by default.

## Alpen example from original records to a maintained model

### What the actual source records establish

Two inspected records provide a useful starting point. The descriptions below paraphrase the relevant parts rather than treating the entire source as a formal policy.

| Source | Relevant supported meaning | What remains unestablished |
| --- | --- | --- |
| S1, an engineering Slack message dated August 30, 2026 | Audit findings have been ticketed in Jira. Some security and engineering epics duplicate the same work and link to their counterparts. The message prioritizes critical and high findings before public launch and discusses lower-risk triage. | A complete case-by-case resolution history, a formal definition of “addressed,” and a universal approval policy. |
| S2, security remarks in a meeting record dated September 15, 2026 | Security findings tracking has been improved. Accepted-risk closures should be documented in Jira. For human audit reports, the speaker describes requesting team fixes, then auditor fix reviews, then publication. | Who may approve each risk acceptance, whether every case followed this sequence, and whether the described work is complete. |

S1 is Evidence `ev_1f80e7458ab81792070151328bddc02a`, source locator `slack://alpen-export/C060N6GHHAL/1788082522.494829`. S2 is Evidence `ev_fbab56e1baf4e9351944d17a10e5b1b8`, source locator [Fortnightly Sync](https://app.fireflies.ai/view/01M1Z7RBC2V9VXHB1QADCJVNE8). The inspected source copies are in [supporting-sources.json](/Users/rachinkalakheti/fyralis-company-trial-alpen/goal-brief-live-20261013-01/supporting-sources.json).

The dates identify these records; they do not automatically establish when every described practice began. Neither source grants Fyralis authority to close a finding or approve a launch.

These records can seed a reconstruction of the stated procedure. Establishing actual recurring practice requires original case histories, such as finding updates and auditor responses. The invented case below explains the design; it cannot serve as semantic evaluation evidence.

### Ingestion and Assimilation

Ingestion preserves S1 and S2 as source records. The identity path resolves the necessary company subjects and references within its existing authority. Duplicate epics are a case-linking question; they should not automatically produce two independent findings or two independent examples of a practice.

Illustrative observed State answers would preserve these meanings:

| Label used in this example | Maintained meaning | Support |
| --- | --- | --- |
| O1 | The August 30 instruction prioritizes addressing critical and high findings before public launch. | S1 |
| O2 | Some engineering and security epics refer to duplicate, linked audit work; the source describes how the team might track it. | S1 |
| O3 | The September 15 security update describes team fixes followed by auditor review and human audit report publication. | S2 |
| O4 | The update calls for documenting accepted-risk closures in Jira; the approver is not established by these passages. | S2 |

O1 through O4 are explanatory labels, not claims that this report ran ingestion or found these exact saved State entries. An implementation experiment must inspect actual saved outputs and their support.

### Learning identifies a candidate process

Learning sees a possible recurring process: security finding resolution. It can organize the stated fix-and-review path while leaving accepted-risk disposition as a related branch whose approval details are unresolved.

The first readable account might say:

> Alpen's audit handling includes recording findings in Jira, arranging team remediation, obtaining auditor fix reviews for the described human audit work, and preparing report publication. A recorded instruction connects critical and high findings to public launch. Accepted-risk closures require documentation in the reported practice. The precise approvers and the meaning of “addressed” remain unresolved in this evidence.

This account is a reconstruction of stated procedure and its limits. It does not establish actual compliance rates or a company-wide causal explanation. The source-supported parts can be assembled directly from observed State. Any novel synthesized relationship must use the applicable Learning admission path.

Learning should consider release readiness as a related process, rather than automatically merging it with finding resolution. One process can supply a condition relevant to another while retaining its own cases, participants, and questions.

It may also ask whether split tracking makes review progress harder to follow. S1 motivates investigating that possibility, but does not prove a recurring delay mechanism. Treating duplicated epics as two failures would be an erroneous conclusion.

### A hypothetical case arrives

All events in this subsection are invented to explain the mechanics. `AUDIT-DEMO-17` is an illustrative case identifier, not an Alpen issue.

1. A record reports that the team implemented a fix for AUDIT-DEMO-17. Assimilation records the reported implementation and its scope. Auditor acceptance remains unresolved.
2. Another record says the auditor rejected the fix and requested retesting. Assimilation updates the same case where identity and scope are supported. Its earlier reported implementation remains part of the history.
3. Learning retrieves that case, the candidate process, and any affected learned claims. It recognizes a failed review within the existing path. The event does not, by itself, establish a changed general procedure or a company-wide failure rate.
4. If a readiness answer depended on this fix being accepted, the relevant assessment must reconsider that premise. A pending review should not continue to present verification as settled. The event alone does not establish that the entire launch is blocked or that all other findings are unresolved.
5. A later original record explicitly accepts the corrected fix. The case can now reflect acceptance at that supported scope. Report publication and overall launch readiness still require their own evidence.

The useful answer to a founder is specific: this finding's implementation was reported, its first review failed, and the corrected fix was later accepted. The process model explains why review evidence mattered and which wider questions depend on it.

### What would change the general model

Suppose a later, hypothetical approved procedure says a particular class of findings now requires an additional independent review. Assimilation should preserve that stated change, including its scope, authority evidence, and effective applicability where established. Learning should revise the affected process understanding while preserving older cases under their actual conditions.

Alternatively, several reconstructed cases may show an unrecorded exception pattern. Learning can investigate and, with adequate evidence, retain a qualified description of observed practice. Repetition of an informal shortcut does not make it an approved procedure. A source correction, a changed formal rule, an observed variant, and a failed case require different updates.

## From process understanding to an approved operating program

This is a later implementation stage. Its purpose is to make a defined class of company decisions follow an approved procedure and to observe the results.

### Designing the proposed program

A future Alpen draft could propose a procedure for assembling review evidence and presenting eligible finding-disposition decisions to the appropriate authorized person. Before execution, management would need to establish its exact scope and rules: which findings qualify, what counts as verification, who may accept risk, what evidence is required, and which actions Fyralis may perform.

The program contract would bind a specific version to its trigger, required inputs, decision rules, constraints, approval route, allowed capabilities, exception behavior, and outcome expectations. A missing required approval or ambiguous case should enter its specified human resolution path rather than trigger an invented default.

Learning can propose the program and explain its evidence. Trusted services establish approval and action authorization. A documented company procedure supplies descriptive evidence; deployment additionally needs the explicit permissions and operational agreement applicable to Fyralis.

### Testing and approving it

Historical replay can show how the draft treats past cases, where required inputs are unavailable, and where its recommendations differ from recorded choices. It cannot establish the outcome of an alternative decision that never occurred.

Observation mode can evaluate the program on new eligible cases while people continue making the decisions. Review should inspect missed cases, wrong case identities, unsupported recommendations, missing approvals, and exceptions as well as successful cases. A later limited pilot can place an explicitly agreed subset of decisions under the approved path.

Approval must identify the exact program version, authorized scope, relevant actors, and permitted capabilities. A subsequent Learning revision creates a new proposal; it must not silently modify the deployed version.

### Running one case

For an eligible hypothetical finding, the runtime would:

1. Bind the case to the approved program version and preserve the inputs used.
2. Resolve the required current evidence and evaluate specified conditions.
3. Produce a proposed decision or route the unresolved input to the authorized person.
4. Recheck actor, action, scope, current conditions, and any approval before the permitted effect.
5. Execute through a capability with explicit inputs, expected effects, and failure behavior.
6. Reconcile the external system and record what actually happened.
7. Feed resulting observations back into Evidence for interpretation and outcome assessment.

An existing Fyralis Decision receipt can record a bounded human choice, but extending it to carry program versions, case lineage, and new action scopes requires explicit design. Existing Goal-scoped authority bindings do not automatically authorize Jira writes or procurement actions.

The execution contract must distinguish an internal committed choice, a submitted external command, and a confirmed external result. If the external response is lost, recovery should inspect the known operation or external state using supported idempotency and reconciliation. Replaying a model response or database transaction cannot by itself ensure that a purchase order or issue update occurred exactly once.

### Measuring the result and proposing revisions

Record prospective expectations before evaluating an intervention. For an audit process, candidate measures might include time from a reported fix to a review decision, reopenings after purported resolution, the fraction of eligible cases actually handled through the program, and missing required evidence. Their operational definitions and denominators need to be agreed before a pilot.

Distinguish whether an action happened, whether it produced the immediate intended effect, and whether it helped the broader objective. Faster closure can reflect reduced review quality; fewer open findings can reflect changed intake. A reviewer should examine concurrent changes, case mix, incomplete observations, and the evidence supporting any causal claim.

The existing [Goal outcome contract](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/goal_outcomes.py) already distinguishes execution, immediate effect, and parent effect. Program-level comparisons, intervention attribution, and governed rollback would require further work. Learning uses these outcomes to propose a revised program; authority and deployment remain separate steps.

## How the example transfers to manufacturing

Supplier selection illustrates the same architecture with different evidence and decision requirements. This is a hypothetical application, not a description of an existing customer's policy.

| Alpen audit example | Manufacturing counterpart |
| --- | --- |
| Finding identity and linked audit records | Requisition, quote, purchase order, shipment, and material-lot identities with justified links. |
| Stated review procedure | Documented supplier qualification and purchasing approval procedure. |
| A reported fix awaiting acceptance | A delivered lot awaiting quality acceptance. |
| Auditor review evidence | Measured inspection results, accepted quantities, and relevant production observations. |
| A launch dependency | A supported relationship to production availability, acceptable output, or a cost objective. |
| An approved finding-handling program | An approved supplier-selection or material-acceptance program within a specified scope. |

Assimilation preserves what each quote, inspection, receipt, or employee report establishes. Learning reconstructs how actual purchasing cases were decided and investigates differences between the documented procedure and observed practice. A later approved program can govern a defined decision point and record the version used for each case.

Manufacturing adds requirements that Alpen does not exercise. Quantities need explicit units and material specifications; observations need the relevant lot, time, measurement context, and quality status. Numeric comparisons and hard constraints need validated calculations and specified handling for missing inputs. A forecast about yield remains distinct from measured yield, and invoice price remains distinct from realized cost for accepted output.

The first manufacturing pilot should establish an agreed decision point and a reliable observation path for its results. Wider factory coverage, direct machine control, and company-wide optimization are separate requirements. The ability to explain Alpen audit handling would not qualify those capabilities.

## How the system handles many processes

The scalable direction is incremental understanding with bounded retrieval. Each pass should consider relevant changed material and existing obligations, rather than requiring every process and every case in one model context.

Stable process identity prevents each new mention from becoming a new process. Stable case identity prevents multiple messages, meetings, and duplicate tickets about one occurrence from being counted as independent executions. Semantic comparison must still allow distinct variants, related processes, and unresolved mappings.

Existing pending-work machinery provides a useful base: it coalesces source-version sets, selects bounded work, reserves discovery opportunities alongside maintenance, and acknowledges only frozen claimed versions. Process review should use that machinery if its core gate establishes the need; it does not initially require another worker. See [selection](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_work.py), [pending work](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_pending.py), and [the worker](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/learning_worker.py).

Known links help maintenance, but they are insufficient for discovery. Learning also needs opportunities to examine new subjects, compare cases across departments, and find contrary evidence with different language. A system that only follows existing links can become internally consistent while missing important company changes.

No scale qualification is implied by these mechanisms. Current progressive company synthesis experiments use bounded authorized views; they do not demonstrate that arbitrary numbers of processes can be maintained accurately or cheaply. Required context must either fit, be explicitly acquired through the supported continuation path, or cause an honest unresolved result.

Access control applies to the whole process view, including its name, membership, relationships, claims, and their supporting input scope. A descriptor must not expose a private finding, relationship, or conclusion through a public title or summary. Evidence withdrawal and permission changes also affect which retained conclusions can be released.

## What to build first and what to defer

### First prove the semantic core

Build a bounded reconstruction experiment using frozen Alpen sources and the existing canonical data. It should produce an account of one recurring process, its source-supported rules, several reconstructed cases where available, related objectives, exceptions, and unanswered questions. Begin with ordinary records and a readable result; a new persistent descriptor is not a prerequisite.

Evaluate discovery separately from reconstruction. Asking the system to explain audit handling tests reconstruction under a supplied topic. Letting it choose a useful process from mixed company material tests discovery. Both are valuable, but they support different claims.

Hold back a relevant case, then introduce it later without supplying the desired conclusion. Check whether the system recognizes the process, retrieves relevant context, updates the correct case and claims, and retains the revised understanding for a subsequent question. Add an unlinked contradiction, a delayed old record, and a misleading apparent correction to test whether it revises at the right scope.

The core gate is semantic: a reviewer can reconstruct the account from original evidence; case identities and boundaries are justified; useful missing answers remain explicit; later evidence produces appropriate revisions; and unrelated knowledge survives. Compare against the existing Learning behavior and a capable direct model using matched source access and resources when that comparison is authorized. Count total acquisition and correction effort, not just final response size.

### Then add the smallest demonstrated support

If repeated reuse needs a stable descriptor, add only that identity/reference layer and its current authorized projection. First decide whether existing targets and Object identity are sufficient. Add a new table only for a concrete persistence requirement that existing records cannot satisfy cleanly.

If process-relevant facts are lost during Assimilation, repair the specific loss. If context exists but cannot be retrieved or retained, repair that affected boundary. If the model reads the right material and makes the wrong inference, evaluate the semantic remedy rather than adding storage to disguise it.

Only after the understanding gate should a separate program pilot define a governed decision class, capability, and operational approval path. A generic policy editor, multi-process optimization service, and broad action runtime remain later layers whose value has to be established by that pilot.

### Proposed lifecycle accounting

| Category | First reconstruction experiment | After its core gate | Deliberately preserved |
| --- | --- | --- | --- |
| Runtime and composition | Isolated bounded experiment using existing authorized readers and Learning boundaries. | Minimal qualified process lookup, reference handling, and update wiring if necessary. | Existing canonical writers, admission, budgets, human pauses, and worker ownership. |
| Semantic contracts | Clear expectations for process identity, case identity, evidence roles, and revision scope. | Version any required descriptor or effect contract. | Existing observed versus synthesized authority and publication rules. |
| Schemas and migrations | No process schema required. | Append only the migration justified by the chosen persistent representation. | Historical migrations and source records. |
| Configuration and workers | No new permanent worker or runtime selection. | Change existing wiring only where the demonstrated feature requires it. | Existing scheduled eligibility, scope, and resource controls. |
| Product views | Reviewer-readable account and source trail. | Authorized process view after semantic value is established. | Current Goal, source, and answer behavior. |
| Verification and artifacts | Frozen inputs, independent expectations, complete outputs, failures, and later-case receipts. | Native correction, authorization, concurrency, publication, and recovery checks for changed paths. | Prior failed bundles and qualification boundaries. |
| Documentation | This proposed architecture and review criteria. | Implementation plan and actual proof records for the selected change. | Historical decisions and meaningful deferrals. |
| Superseded paths and cleanup | None introduced by this report. | Replace superseded active producers and consumers in the same integration; name the owner and exact removal gate for any temporary compatibility path. | Historical decoders needed to read old receipts. |

This report changes documentation only. It adds no runtime, schema, configuration, worker, or product behavior and retires no existing contract. The suggested stages are sequencing recommendations, not a record that implementation or paid qualification has been authorized.

## How a reviewer should assess the extension

Start with the intended company question and the original evidence. Then follow one example through extraction, reconstruction, revision, and release. Inspect future execution only against its separately defined program contract.

| Review area | What successful behavior demonstrates | Warning sign |
| --- | --- | --- |
| Source retention | The saved observations preserve the material procedure, conditions, and attribution. | “Audit ongoing” replaces the fix-to-review dependency. |
| Process identity | A new case reuses the justified model; related work remains distinguishable. | Every mention creates a process, or all launch-related work becomes one process. |
| Case identity | Records of one occurrence are grouped with supported links. | A duplicated epic or repeated report is counted as another independent case. |
| Knowledge status | Stated procedure, observed practice, inferred explanation, proposal, and approval retain distinct meanings. | A reported intention becomes an executed step or an inferred practice becomes official policy. |
| Revision | New evidence updates the correct case, claim, or process scope. | One failed fix rewrites the entire company's procedure. |
| Discovery | Mixed material yields a useful process or unexpected connection without being given the answer. | A leading audit question is presented as autonomous process discovery. |
| Contrary evidence | A materially conflicting, previously unlinked record is considered. | The system only retrieves sources already attached to its preferred explanation. |
| Temporal meaning | Delayed records and effective applicability preserve justified current and historical answers. | The latest arrival overwrites a later-established event. |
| Admission and correction | A mistaken reference or stale version gets actionable feedback, explicit correction, and successful native completion. | Rejection-only tests are called reliable workflow proof. |
| Read authority | Current access and full relevant support scope govern the released view. | A summary reveals conclusions derived from now-inaccessible input. |
| Recovery | Accepted effects replay without duplicate publication and unsettled work remains recoverable. | A saved draft is treated as a committed update. |
| Execution authority | A specific approved version, actor, action, and case scope govern each effect. | Model certainty or a senior title is used as permission. |
| Outcome value | Observations distinguish execution, immediate effect, and wider benefit. | More closed tickets or a successful replay is treated as proven organizational improvement. |

Evaluate useful outputs, appropriate no-change results, ordinary misses, and unresolved questions. A system that refuses to invent an approver may be behaving correctly. Record what it missed rather than forcing every case into a positive learned conclusion.

Keep four proof levels separate:

| Level | What it can establish |
| --- | --- |
| Component mechanics | Specific validation, projection, or writer behavior for the tested inputs. |
| Provider-free integration | Scripted successful interaction, correction, persistence, access handling, and recovery across the tested boundaries. |
| Live semantic behavior | What a model actually discovered, retained, interpreted, or revised on the frozen examples under the recorded resources. |
| Production operation | Sustained behavior with real permissions, integrations, concurrency, changing records, business use, and measured outcomes. |

A closeout should map each requirement to the affected paths, the proof actually executed, and remaining gaps. Test counts, persisted prose, and one successful recovered batch do not substitute for that map.

## Current implementation position and inspection pointers

The main workspace inspected for this report is `codex/relationship-meaning-coverage`, HEAD `78e1045459685251a01344c5b675e7c66ec3793c`, with substantial existing uncommitted work. The source inventory describes the inspected working files, not a clean released build. The separate incremental synthesis checkout was inspected at HEAD `c2904897d308e56019d48083ba4186b726e28d5d`. Its current code and receipts must not be assumed to describe the main workspace or a deployed baseline.

| Area | Inspected implementation or record | Position relevant to this proposal |
| --- | --- | --- |
| Assimilation meaning | [Native policy](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/native_joint_policy.py), [ordinary State guidance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/prompts.py), [review session](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/state_review_session.py) | Existing source-grounded interpretation and preservation requirements; process-specific extraction adequacy needs direct evidence. |
| Identity | [Identity service](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/objects/identity_service.py), [Learning identity review](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/identity_review.py) | Existing governed identity and review boundaries; a proposed process descriptor does not bypass them. |
| State and history | [Object State](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/object_states.py), [history](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/state_history.py) | Existing stable entries, versions, source lineage, and observed versus synthesized separation. |
| Retrieval | [Retrieval API](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/retrieval/api.py), [PostgreSQL reader](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/retrieval/postgres.py) | Existing authorized context and source reads; semantic process matching and complete discovery remain distinct requirements. |
| Learning | [Scientific Learning](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/scientific_learning.py), [assessment](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py), [writer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning.py) | Existing research, assessment, and learned publication; the new process behavior remains proposed. |
| Progressive synthesis experiment | [Company synthesis](/Users/rachinkalakheti/.codex/worktrees/learning-incremental-synthesis/fyralisv1/src/fyralis/semantic_loop/company_synthesis.py), [exploration views](/Users/rachinkalakheti/.codex/worktrees/learning-incremental-synthesis/fyralisv1/src/fyralis/semantic_loop/company_exploration.py), [current position](/Users/rachinkalakheti/.codex/worktrees/learning-incremental-synthesis/fyralisv1/docs/learnings/current.md) | Separate experimental implementation supplies authorized company context, progressive reads, and update proposals. Those mechanisms do not establish autonomous process discovery or manufacturing readiness. |
| Scheduling and recovery | [Worker](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/learning_worker.py), [pending work](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/learning_pending.py), [journal](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/journal.py) | Existing foundations to reuse; process effects would need qualification through their actual changed boundaries. |
| Human choices | [Decision service](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/decisions.py), [authority bindings](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/authority.py) | Existing bounded product choices and authority; general external execution is additional work. |
| Outcomes | [Outcome semantics](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/goal_outcomes.py), [application receipts](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/goal_outcome_types.py) | Existing expectations and evidence-based effect judgments; program intervention measurement remains additional work. |
| Product direction | [Original supplied vision](</Users/rachinkalakheti/.codex/attachments/58aa0ae3-c581-4d9e-9737-9a9e6adc5784/Pasted text.txt>) | The motivation and long-term operating program objective, rather than an implementation inventory. |

The immediate review decision is whether a bounded process-understanding experiment is the right next step and whether its acceptance criteria are sufficient. Representation details, a generic action runtime, and program-level measurement should be resolved through their own evidenced requirements after that core gate.

## Detailed implementation plan

The [end-to-end implementation plan](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/fyralis-operating-program-library-end-to-end-20261015.md), added on October 15, incorporates the later discussion and both reviewer responses. It specifies the minimal Markdown draft library, discovery from an empty library, native Learning maintenance, source/authority boundaries, file and receipt recovery, longitudinal decision-value tests, and the gated transition to an approved operating change and execution pilot. Its inspected runtime identities are later planning observations; they do not retroactively change this report's inspection record or establish implementation.
