# Fyralis: product purpose, current experience, and redesign brief

**Prepared:** November 6, 2026  
**Audience:** an independent product designer or reviewer with strong UI/UX judgment  
**Primary user:** Founder/CEO  
**Assignment:** rethink the complete product experience, including its organizing model and navigation. Preserve useful capabilities, user work, and the meaning of consequential actions.  
**Status:** a discovery and redesign brief, **not an approved design or endorsement of the current interface**.

The founder has repeatedly rejected recent UI iterations. Functional checks and an AI visual review did not establish that those designs were understandable, useful, or desirable. Treat the implementation as evidence of available behavior and current problems. Do not treat its page structure, terminology, or visual system as a requirement to preserve.

This report is self-contained. Repository references at the end let an engineering reviewer verify details. The optional companion images show fictional demonstration data; they are examples of the current, rejected experience, not visual targets. No customer records, credentials, or source conversations are included.

**Reading guide:** start with [the product job](#1-what-we-are-trying-to-achieve), [confirmed user evidence](#2-what-is-confirmed-and-what-remains-unknown), and [the redesign journey](#6-the-journey-the-redesign-needs-to-solve). Use [the current view inventory](#4-what-pages-and-views-exist-right-now) and [backend capabilities](#8-backend-capabilities-available-to-build-on) as reference. The [reviewer assignment](#13-what-to-ask-the-reviewer-to-produce) and [research questions](#15-questions-still-worth-investigating) define the next work.

## 1. What we are trying to achieve

### The founder's actual job

The founder described the problem directly:

> I would not want to juggle through my slack, email, jira, etc. to create a mental map of what's happening in the company, then use that map to understand what bottlenecks/blockers exist, and what i need to do. I am already overloaded cognitively as a founder, it needs to be the most powerful and easiest place for me to get my work done.

The desired product outcome is:

**Fyralis assembles an evidence-grounded understanding of the company so the founder can understand what is happening, recognize the constraints that matter, and make a useful contribution without repeatedly rebuilding context.**

The founder should spend attention on judgment and action. The product should absorb the work of finding, connecting, remembering, explaining, and restoring context.

This ambition is broader than the current goal directory. A complete company picture includes work that has no formal goal, emerging risks, conflicting accounts, missing information, people and dependencies, recent changes, and decisions whose effects are still unfolding.

### The value loop

1. Bring scattered company evidence into a coherent, appropriately current understanding.
2. Explain material developments, bottlenecks, dependencies, and uncertainty.
3. Distinguish what needs the founder from what is already being handled, merely unknown, or outside their responsibility.
4. Recommend a useful next contribution with enough context to judge it.
5. Let the founder initiate the appropriate work or decision.
6. Preserve the relationship between the contribution, subsequent work, evidence, and the business outcome.
7. Make the next visit easier because context and unfinished work have been retained.

**Default agency, explicitly confirmed by the founder:** “Explain and recommend; I initiate the work.” The product should not treat observation, a suggestion, an inferred goal, or quoted source text as consent to execute work or communicate with others.

The founder says their next action “could be anything.” Design for varied founder work rather than a fixed menu of three favored action types. This does not mean the backend can safely execute arbitrary work; supported actions still depend on available methods, tools, permissions, and qualification.

### A useful test of the product

After using Fyralis, the founder should have a better grasp of the company, less unresolved mental bookkeeping, and a clearer or completed contribution. A page that merely concentrates more reports, tasks, or AI prose in one place does not achieve that outcome.

## 2. What is confirmed, and what remains unknown

These are owner statements and observed feedback from this development conversation, not a representative user-research study.

| Topic | Confirmed evidence | Consequence for the redesign |
|---|---|---|
| Primary user | Founder/CEO. | Design the first experience around company-wide orientation and founder judgment. Other roles can follow deliberately. |
| Starting condition | The founder is already cognitively overloaded. | Every interpretation, navigation choice, repeated question, and recovery step has a meaningful cost. |
| Context sources | Context is “everywhere,” including the examples Slack, email, and Jira. | A tool-by-tool inbox cannot be the whole product model. Cross-source understanding and incomplete coverage both matter. |
| Main pain | Reconstructing a company mental map, identifying bottlenecks, then figuring out personal action. | The product needs to help with the relationships between facts, constraints, people, and action—not just retrieve facts. |
| Initiative | Explain and recommend; the founder initiates work. | Make guidance, preparation, initiation, commitment, and external effects understandable. Avoid silently crossing those boundaries. |
| Action variety | The next action “could be anything.” | Do not assume every problem ends in a message, approval, or task. The system needs a coherent way to handle varied contributions and honest capability limits. |
| Information architecture | The reviewer may challenge navigation and the goal-centered structure. | Goals are an available domain object, not a mandatory top-level organizing model for the redesign. |
| Industry, stage, size | The founder explicitly delegates exploration to the reviewer. | Do not quietly assume an early-stage SaaS company or use the fictional enterprise-launch demo as the target market definition. |
| Reference products | No preferred reference product was supplied. | The reviewer should establish a visual and interaction direction rather than require the founder to provide one. |
| Information density | The founder wants a visual, interactive, minimally text-heavy experience. | Make relationships and actions easier to recognize. Do not remove essential meaning merely to reduce word count. |
| Meaning and depth | The goal description became too unimportant in a previous iteration. | Preserve a clear understanding of the objective; “minimal” cannot mean context-free. |
| Help | Duplicate Ask paths and repeated visible F/Explain buttons were distracting. | Help should be cohesive and contextual, with appropriate keyboard and touch access. |
| Interruption | Preserve requests, drafts, and existing work throughout. | Recovery is part of the primary experience, not an advanced convenience. |
| Emotional outcome | Feel understood, respected, energized, and empowered. | Deliver relief through accurate context, useful agency, continuity, and progress. Reassuring copy alone is insufficient. |

Still unvalidated: task frequency, company segment, primary device mix, typical data completeness, the founder's tolerance for different kinds of uncertainty, adoption willingness, and which experience would create sustained value. The reviewer should explore these rather than present assumptions as findings.

## 3. The experience we want the user to have

| Moment | What the founder is trying to resolve | Desired feeling | Observable product behavior |
|---|---|---|---|
| First arrival | “Can this help me get a grip?” | Relief and recognition. | Show meaningful company context and a manageable entry. Do not require a long prompt or immediate taxonomy lesson. |
| Orientation | “What is happening, and what changed?” | Grounded and oriented. | Connect relevant developments across sources; distinguish current understanding from historical information. |
| Diagnosis | “What is holding things back, and why?” | Clarity. | Make the constraint, its consequence, connected work, and important unknowns intelligible together. |
| Prioritization | “Does this deserve my attention? Why me?” | Respected. | Distinguish actual personal requests and authority from general relevance, missing information, and other people's work. |
| Investigation | “Can I trust this? What am I missing?” | Confidence with an accurate sense of uncertainty. | Allow concise explanations and direct source inspection without forcing the user to read every original first. |
| Contribution | “What useful thing can I do?” | Capable and in control. | Offer a clear, scoped contribution where justified. Explain whether it saves information, records a choice, prepares work, or causes an external effect. |
| Initiating work | “Help me accomplish this.” | Leverage with agency. | Carry known context forward, ask only for necessary missing information, and make boundaries and review points understandable. |
| Waiting and delivery | “What happened after I contributed?” | Reassured and unburdened. | Show the real resulting state, what is being handled, what still needs input, and what is not yet established. |
| Interruption and return | “Where was I?” | Continuity. | Restore the subject, reading position or selected item, private writing, and relevant status. |
| Leaving | “Can I put this down now?” | More energized, with less to hold in memory. | Make the completion of the founder's contribution legible, including any genuine remaining responsibility or uncertainty. |

The product must earn these feelings. It should not imply “everything is fine” because there are no recorded requests, celebrate an unverified outcome, or present activity as business progress.

## 4. What pages and views exist right now

The web app currently has **four main navigation destinations**, two of which are permission-dependent. Many other experiences are drawers, overlays, disclosures, or contextual modes rather than independent pages.

Query strings below describe current routing, not a proposed URL design. Local preview URLs work only on the owner's machine and are not remotely shareable deployments.

### 4.1 Main destinations

| Current destination | Current entry | Purpose and contents | Availability / important distinction |
|---|---|---|---|
| **Home** | `/`, optionally `?home=decisions` | “Needs your attention”: a bounded list of goals with recorded reasons and personal requests; All/Decisions filtering, additional items, other goals, coverage or connection qualifications, and requests that cannot be joined to an available goal. | The latest implementation is goal-centered. The reviewer is explicitly allowed to replace that organizing model. A missing assessment is not automatically a founder obligation. |
| **Company goals** | `?view=company` | Searchable, progressively loaded goal directory; pins and filters, previews, native assessment/check status, open goal, and authorized goal creation. | Broader company discovery differs from personal attention. Extracted/proposed goals can exist without a current assessment or an explicit decision to pursue them. |
| **Work** | `?view=work`, optionally `&work=…` | Saved execution cases, status filtering, selected work, waits, results, controls, files, available tools, teaching capture, and optional improvement comparison. | Appears when Work is enabled for the session. It concerns bounded executable cases and their results, not all observed company activity. |
| **Work requests** | `?view=requests` | Provider-oriented request lifecycle: choose a provider/capability, define and review terms, assess readiness, commit to delivery, report cumulative delivery, accept results, handle exceptions, add evidence, and reassess. | Separately permission-dependent. This is a fulfillment/agreement system, not the Home list of requests for the founder's attention. |

### 4.2 Contextual views and supporting surfaces

| View / surface | How it is reached today | What it does |
|---|---|---|
| **Expanded goal** | Select a goal from Home, directory, updates, related goals, or an answer; `goal=…` retains the selected goal. | Shows outcome/scope, situation, personal contribution, completion checks, explicitly linked work, recommendations, assessment/source depth, and original records. Returns to the originating main context. |
| **Ask entry** | A bottom dock, keyboard shortcut, contextual explanation, or source-reading action. | Takes a question or explicit instruction, with current company/goal/work/source context where appropriate. It should not require users to understand its internal routing modes. |
| **Ask result / conversation** | Send a question, open a contextual explanation, or open a saved answer; saved-answer entry uses `ask=…`. | Cited response, earlier messages, follow-up writing, related goal links, supported structured results, and actual receipts for reported information or prepared/started work. |
| **Goal reading conversation** | Goal assessment reading and the cohesive Ask dock. | Expands real saved assessment material and supports goal-scoped discussion. Internally it has its own goal/version-scoped writing and conversation state. |
| **Company updates** | Top action, or More on compact layouts; `panel=updates`. | Company developments, recorded changes, original sources, affected goals, investigation/Ask, pagination, and read markers. A development is not automatically proof of goal progress. |
| **Decision workspace** | A recorded decision request reached from Home/goal context. | Loads current options, rationale, constraints and sources; reviews a choice, explicitly records it, handles version conflicts, and returns a receipt. Recording a choice does not itself notify the team or update every assessment. |
| **Request review / follow-up** | A goal's exact personal request or optional follow-up from an open check. | Shows the requested contribution and its evidence; can support a factual reply, investigation, or private editable message. Copying a draft does not send it. |
| **Original source** | A citation, condition, request, work record, or update. | Authorized original content, source search, matching passages, exact text and metadata, and contextual Ask. Returning from Ask restores source reading context. |
| **Unsent writing** | Conditional top-bar / More entry. | Finds unfinished goal, conversation, workflow, or work-related writing and resumes the original subject and form. It is recovery, not another task inbox. |
| **Goal editor** | Add goal in the directory or goal options, when authorized. | Creates an explicitly declared outcome or revises an existing version. This changes goal intent, rather than reporting progress. |
| **Clarifications and feedback** | Relevant goal questions or conversational update/correction. | Records a person's factual report, correction, or suggestion as evidence for processing. Saved feedback does not guarantee immediate incorporation into the company picture. |
| **Outcome expectations and observations** | Supporting goal detail. | Reads defined outcome expectations and measurements; supports authorized observations and explicit evaluation. Work completion, measured effect, and goal achievement remain distinct. |
| **Goal record and deeper context** | Goal record/source disclosures. | Full goal intent and source references, deeper company State/context, historical records, inquiries, and additional native commands. Some commands recur in deeper records and the oriented presentation. |
| **Routes / scenarios** | “Routes for this goal” in deep goal context. | Reviews alternative supporting routes, related comparisons, and authorized accept/reject transitions. Not currently a primary navigation destination. |
| **Delegated authority** | “Authority for this goal” in deep goal context. | Reads and manages supported delegation/authority transitions under the actual role and scope. Not a general people-management page. |
| **Goal-related execution** | Work controls inside a goal when enabled. | Finds existing jobs before starting another, reads receipts, and can explicitly launch a supported executable recommendation. No executable method means no arbitrary execution. |
| **Workflow / method review** | A conversational work/teaching path in Ask. | Selects or drafts a method, requests missing input, reviews a trial, shows trial results, and supports explicit saving of a reusable method when qualified. |
| **Teaching capture** | Advanced Work disclosure. | Captures a narrated walkthrough, selected artifacts, steps, omissions and the meaning of the demonstration. Observed practice and preference are different from company policy. |
| **Files / artifact reading** | Work, work results, and method review. | Uploads, lists, previews and downloads versioned artifacts under authorized workspace/resource scope. |
| **Tools and improvement views** | Advanced Work areas, where configured. | Lists/invokes installed typed tools; inspects configured saved improvement comparisons. These are power-user/operational surfaces, not necessarily appropriate CEO defaults. |
| **Account / access / recovery** | Account/More, entry/login, or an expired session. | Session identity and sign-out, with protection for unfinished writing. The current access model is operator/session-oriented. |

### 4.3 Important absent or incomplete experiences

- There is no clear first-class company-wide mental-map destination in the main navigation. Company understanding is distributed across Home, goals, updates, Ask, and deeper records.
- There are no dedicated primary people, customer, or other company-object workspaces in the inspected app. Underlying company-object data should not be mistaken for those finished experiences.
- The main app does not present a complete polished self-service journey for connecting all company sources, mapping the CEO's identity, explaining coverage, and reaching first useful understanding. Backend onboarding/configuration code is not equivalent to that UX.
- “Context everywhere” is the desired scope. It is not the current integration coverage. Dedicated source intake exists for selected systems; email, meetings, calendars and CRM cannot be assumed available.
- There is no established, uniformly durable cross-device private draft experience. Current private-writing continuity is chiefly within the authenticated app lifetime.
- Some visible capabilities depend on host configuration and roles. A saved-data demo hides or blocks work that exists in the current source tree.
- No current page arrangement or visual style has the founder's acceptance as the desired final experience.

## 5. How the current product takes users through a journey

The dominant implemented path is:

**Home → goal needing attention → relevant condition or decision → review / explanation / source → contribute or initiate supported work → return with context retained.**

Other entries include goal search, company updates, a saved answer, a work case, and contextual source reading.

```mermaid
flowchart TD
    H[Home: recorded personal attention] --> G[Expanded goal]
    C[Company goals: search and browse] --> G
    U[Company updates] --> G
    U --> A[Ask and follow-up]
    G --> D[Decision or exact request review]
    G --> A
    G --> S[Original sources]
    A --> S
    S --> A
    G --> W[User-initiated bounded work]
    R[Work requests: terms and delivery] --> W
    A --> W
    W --> O[Results and observations]
    O --> G
    P[Unsent writing recovery] --> A
    P --> D
    P --> W
```

This describes existing paths, not a recommended redesign. It reveals a product tension: a founder seeking an integrated company picture is often asked to enter through a particular goal, request, update, or question.

### The current expanded goal, specifically

Its latest structure is:

1. Goal title and prominent literal outcome; original remaining scope under an explicit disclosure.
2. Recorded personal relevance or relationship to a parent goal, when available.
3. Actual situation, status, freshness, involvement, and any newly recorded decision.
4. Native completion selector and one focused condition.
5. That condition's situation, explicitly connected work status, full work/source/coverage depth, and exact personal request.
6. Unmatched recorded work and genuinely available goal-wide recommendations, at their true scope.
7. Authorized operational Work, when enabled.
8. Full assessment, provenance, original goal records, historical/deeper context and relationships.
9. One contextual Ask dock.

The separate “Explore next steps for this goal” and “Work toward this goal” sections were merged into the completion region. **The founder still rejected the result.** The reviewer should assess whether the fundamental composition, language, and organizing unit serve the job—not simply polish this outline again.

## 6. The journey the redesign needs to solve

The following are experience requirements, not a wireframe or a fixed page count.

### A. Get a reliable grip on the company

- **Trigger:** opening Fyralis between meetings, after time away, or when something feels off.
- **Desired outcome:** understand the relevant company situation and the few developments or constraints worth attention.
- **Product's burden:** connect scattered evidence and explain material relationships, dates, uncertainty, and coverage.
- **Founder’s burden:** recognize what matters and choose where to engage—not reconstruct a map from a collection of reports.
- **Failure:** a wall of goals, a feed of disconnected changes, an empty personal queue presented as company reassurance, or a blank prompt expecting the founder to know the right question.

### B. Understand a bottleneck in context

- **Trigger:** a highlighted constraint, a question, or a concern the founder brings.
- **Desired outcome:** understand what is constrained, what consequence it has, why it is happening, what is already underway, and what useful intervention is possible.
- **Needed depth:** quick orientation first; original evidence, conflicting accounts, and deeper reasoning available without losing place.
- **Failure:** forcing the founder to connect “what remains,” “work underway,” and “next steps” across separate conceptual destinations.

### C. Make the founder's contribution

- **Trigger:** a justified request or an action the founder chooses to initiate.
- **Desired outcome:** contribute judgment, information, approval, a tradeoff, communication, a plan, or another supported action with the right context already present.
- **Important distinction:** being relevant to a goal does not mean being its owner or the person who should act. A missing fact is not automatically a founder task.
- **Failure:** generic “Review details,” unexplained ownership, repeated entry of known information, unclear consequence, or an unnecessary trip into the source tool to perform a contribution Fyralis could safely support.

### D. Ask naturally and continue thinking

- **Trigger:** “Why?”, “What changed?”, “What am I missing?”, or a more complex company-specific question.
- **Desired outcome:** an understandable, appropriately concise answer with the relevant subject and uncertainty intact; follow-up without restating context.
- **Product's burden:** retain the correct company/goal/work/source subject; keep the user's own words distinct from quoted context; make any proposed or actual effect clear.
- **Failure:** a generic chat box, a second competing Ask route, an unannounced scope change, an answer that loses the original question, or an overload of citations before the answer is understood.

### E. Initiate and follow through on varied work

- **Trigger:** the founder explicitly asks Fyralis to help accomplish something.
- **Desired outcome:** supported work is prepared with known context and necessary missing input, then proceeds within its real scope. The founder can understand waits, correct a mistake, inspect outputs, and know what remains theirs.
- **Capability limit:** the system must explain when an available method/tool cannot accomplish the request. A graceful, useful unsupported state is preferable to pretending arbitrary work is supported.
- **Failure:** learning internal concepts such as provider IDs or execution grants to perform an ordinary task, a job that looks completed without a usable result, or a suggestion that silently starts work.

### F. Correct the company picture

- **Trigger:** the founder knows a claim is out of date, incomplete, or wrong.
- **Desired outcome:** supply the correction in context; see what was saved and whether the understanding/assessment has actually changed.
- **Failure:** ambiguous “Done,” discarding the original evidence, or showing a reported correction as independently confirmed progress.

### G. Leave and return without mental reconstruction

- **Trigger:** interruption, another issue, source inspection, navigation, or a pending result.
- **Desired outcome:** return to the same subject, private draft and relevant action, with changes since departure communicated appropriately.
- **Failure:** resetting selection, opening a stale request as current, losing private writing, silently replaying a consequential command, or forcing another search for the same context.

### H. Get value before the company picture is complete

- **Trigger:** onboarding, missing integrations, incomplete identity mapping, older evidence, or partial assessments.
- **Desired outcome:** useful bounded understanding with honest coverage and a practical next step.
- **Failure:** a false all-clear, a useless empty screen, or requiring complete setup before any meaningful value is available.

## 7. What “understood and respected” means in the interface

| User reality | Translation into product behavior | What to avoid |
|---|---|---|
| Context is fragmented. | Carry relevant evidence and relationships into the current task. | A new destination for each backend subsystem. |
| Attention is limited. | Establish a clear reading order and a manageable number of meaningful decisions. | A dashboard whose every item has equal weight. |
| The founder has company knowledge already. | Use known context and accept concise corrections. | Repeated onboarding questions or forms that ask for information already available. |
| The founder still needs the objective. | Make the purpose and desired outcome understandable. | Hiding meaning behind generic status, counters, or tiny “read more” labels. |
| Some issues do not need the founder. | Explain actual responsibility, existing handling and the basis for a personal request. | Turning all uncertainty or risk into founder work. |
| Decisions have consequences. | Make scope and effect clear before commitment; maintain real authority checks. | Treating reading, drafting, recording, sending and executing as interchangeable. |
| The company picture can be incomplete. | State material unknowns and freshness where they affect judgment. | False certainty or repetitive legalistic disclaimers on every sentence. |
| Source verification is occasionally necessary. | Make original evidence available at the point of doubt, with a reliable return. | Making the founder audit a transcript before understanding the conclusion. |
| Work is interrupted. | Preserve writing and context, and distinguish private drafts from saved records. | Silent data loss or unjustified “saved forever” promises. |
| Text itself can be burdensome. | Use strong hierarchy and useful visual relationships; make details interactive. | Decorative charts, giant graphs, arbitrary progress percentages, or hiding essential content to achieve a shorter page. |
| Confidence must be earned. | Show accurate effects and usable results. | Congratulatory copy, anthropomorphic reassurance, or claims of understanding unsupported by behavior. |

### How those needs are translated in the product today

| Need | Current implementation response | What is not yet established |
|---|---|---|
| Reduce opening overload | Bounded Home entries, filtering and progressive reveal. | That a goal/request list is the right company-orientation experience. |
| Connect fragmented context | Company State/context, goal relationships, work links, updates, cited Ask and original sources. | A coherent, sufficiently complete company picture that the CEO can grasp without assembling those views. |
| Make personal responsibility clear | Explicit waiting-on-you decisions and person-linked interventions with reasons and intended effects. | Complete responsibility coverage or universally reliable prioritization. |
| Preserve the meaning of the objective | Prominent literal outcome, remaining scope, saved situation and native completion checks. | That the current visual hierarchy and composition feel intuitive; the founder rejected them. |
| Offer powerful help | Ask can explain, recommend, accept contextual feedback and enter supported work/teaching paths. | That the varied action space is discoverable and consistently easy, or that unfamiliar work is broadly executable. |
| Keep agency | Native scope/authority checks, explicit decision review and user-triggered work paths. | A fully reviewed product-wide interpretation of the newly confirmed explain/recommend default. |
| Survive interruption | App-lifetime private drafts, request identity, saved receipts, selected-check memory and return handling. | Cross-device or indefinite private draft persistence. |
| Provide help without clutter | One Goal Ask entry and contextual Explain controls, including hover/focus behavior. | That the current button vocabulary, placement or discoverability meets the founder's taste and comprehension standard. |
| Feel fast | Progressive reads, direct selected-goal loading, saved-answer entry and targeted read optimizations. | Production performance across datasets, permissions and generated work; or whether speed alone makes the experience easier. |

The current responses show intent and useful mechanics. They should not be presented to the reviewer as evidence that the underlying user need has been satisfied.

## 8. Backend capabilities available to build on

### How to read this inventory

“Implemented” means a source-level service/contract or adapter exists in the inspected checkout. It does **not** mean every deployment has it configured, that the current saved-data demo enables it, or that general live behavior is qualified.

The current local review preview reads saved authorized company data and blocks new sends. A separate synthetic preview demonstrates interaction with fictional data. Neither should be mistaken for the full current runtime's capabilities or production readiness.

### 8.1 Company understanding and evidence

| Capability | Existing backend support | Product experience it could support | Limits the designer must know |
|---|---|---|---|
| **Source intake** | Slack, Jira and Notion discovery/intake paths; controlled source selection and imports; document/link processing infrastructure and preserved provider/source identity. | Bring relevant company context together rather than ask the founder to search each tool. | Connection, permission, selection, format and coverage limits apply. A polished universal connection/onboarding UX is not already present. |
| **Original evidence and provenance** | Preserved source content, authorized evidence reading, source metadata and citations. | Verify a claim, inspect a source, understand when/where something was said, and return without losing context. | A stored source is not automatically current truth; current access must still be honored. |
| **Identity and company objects** | Governed company objects and identity resolution connect records about the same subjects. | Connect a person, project, customer or other company subject across scattered records. | Identity can be ambiguous or incomplete. This is not proof that every entity is correctly resolved. |
| **Company State and history** | Structured derived understanding associated with company objects, versioned context and changes over time. | A company situation view, meaningful changes, related facts and temporal context. | State is derived interpretation, not independent source authority. A universal up-to-date company model is not established. |
| **Learning and open questions** | Scientific-learning and inquiry infrastructure for identifying/testing useful unknowns, capability-related questions and feedback/reassessment paths. | Explain what is still unknown and what answer could improve the picture; avoid hiding material uncertainty. | Learning is not unlimited omniscience or automatic outreach. Worker operation, scope and budgets remain host-controlled. |
| **Authorized retrieval and answering** | Native retrieval, temporal/context preparation, company/goal/work-aware answering, cited saved answers and scoped conversation receipts. | Ask company-specific questions, follow a line of thought, and inspect support. | Answer quality, completeness and recency depend on evidence and the qualified runtime. A visible citation alone does not prove the answer is adequate. |

**Integration gap:** in the inspected connector tree, dedicated source adapters were identified for Slack, Jira and Notion. Dedicated Gmail/Outlook, calendar, meeting, CRM and Linear intake were not established by this review. A governed MCP bridge exists for configured operations; that does not mean those sources are connected or their history is ingested today.

### 8.2 Goals, attention, judgment and outcomes

| Capability | Existing backend support | Product experience it could support | Limits the designer must know |
|---|---|---|---|
| **Goals and lifecycle** | Explicitly declared and automatically extracted/proposed goals, versions, source references, revisions and closure/consolidation information. | Explain intended outcomes and how intent changes over time. | Extracted intent is not necessarily adopted strategy or current priority. An open goal does not prove active pursuit. |
| **Progress / gap assessment** | Goal-specific saved position, completion conditions, blocked/unsatisfied/satisfied/unknown states, evidence, freshness, supporting inquiries and personal interventions. | Explain where an outcome stands, what constrains it and what input may help. | Unknown is not zero progress; a reported reply does not satisfy a check automatically. Coverage is not universal. |
| **Goal relationships and routes** | Typed parent/supporting goal relations, scenario routes and comparisons. | Show meaningful dependencies or alternatives when real relationships are recorded. | These do not constitute a complete causal map of the company. Do not invent arrows or dependencies from visual convenience. |
| **Personal relevance and attention** | Person-linked goal projection, relationships, saved personal assessments/priorities/interventions, explicit waiting-on-you decisions, and pins. | Distinguish personal contribution from company context; explain why an issue needs the founder. | Depends on identity, source coverage and current assessments. A pin is a personal preference, not inferred business urgency. |
| **Next recommendations** | Saved recommendations that can be an action, factual/owner-choice question, or supporting goal; explicit acceptance paths and resulting receipts. | Offer a useful next contribution without requiring the founder to invent the next question. | Suggestions are not assignments or consent. Current recommendation contracts do not supply a completion-condition binding for arbitrary placement beside a check. |
| **Observed work and completion coverage** | Workstream summaries/status/evolution; explicit target-condition IDs and coverage links. | Bring what is underway beside the constraint it actually serves. | Observed company work is distinct from executable Fyralis jobs. Status and coverage do not prove business success. |
| **Decisions and authority** | Current decision options, constraints, authority bindings, versioned commit, scope checks and conflict handling; delegation transitions. | Make informed choices and show what the choice does and does not authorize. | Recording a decision is not automatically a message, approval of every downstream action, or changed goal progress. |
| **Feedback, clarification and correction** | Human reports, updates, corrections and admitted factual replies can become evidence for processing. | Correct the picture in place and avoid repeated questioning. | Saving a report and assimilating/reassessing it are separate states. |
| **Outcomes and observations** | Outcome expectations, observed evidence and explicit evaluation. | Distinguish planned work, delivered work and whether the intended business effect occurred. | Completed work, accepted delivery, met checks and achieved goals remain different facts. |
| **Updates and live invalidation** | Material/State/goal changes, read markers, authorized paging and event invalidation. | Show relevant developments and keep a viewed situation fresh. | New activity is not necessarily meaningful progress. Event invalidation is not proof of real-time source completeness. |

### 8.3 User-initiated work and reusable competence

| Capability | Existing backend support | Product experience it could support | Limits the designer must know |
|---|---|---|---|
| **Bounded Work execution** | Preparation, typed inputs, scope and checks; queued/running/waiting/needs-attention/completed/failed/cancelled cases; controls for reply, steer, resume, cancel and reconcile. | “Help me accomplish this,” with visible waits, correctable failures and usable results. | Requires configured tools/methods, permissions, execution conditions and budgets. A plan or recommendation does not grant those. |
| **Conversational initiation and control** | Current-message interpretation can prepare supported work, open method authoring, record feedback, or control referenced work under native checks. | Natural initiation without reconstructing context in a new form. | Quoted/source text must not become an instruction. Preparation may need clarification or be unavailable. Current behavior must be reconciled with the founder's explain/recommend default. |
| **Provider capabilities and work requests** | Capability catalog/readiness, request terms, commitments, delivery reports, acceptance, exceptions, evidence and reassessment. | Obtain a bounded result from an appropriate provider and understand whether the promised result arrived. | Strong operational lifecycle, but its current quantity/unit/provider forms are not automatically the right CEO-facing experience. |
| **Artifacts and practical tools** | Authorized upload/list/preview/download and versioned references; workspace/repository operations, table reading/aggregation/reconciliation and document rendering/extraction adapters. | Review or produce a useful file, reconcile a report, prepare a handoff, gather supporting material. | Supported formats and installed bindings vary. Do not present every possible file or arbitrary transformation as supported. |
| **External operations** | Governed Slack person/channel/DM operations and Jira search/create/link adapters; configured MCP operation binding. | Potentially perform a contextual communication or tool action after explicit user initiation and adequate scope/review. | Adapter existence is not installation, current account authorization, general reliability, or permission to send. Existing Copy draft UI is still manual copying. |
| **Workflow/method teaching** | Draft/review/trial/verification/save/promotion/reuse states, example artifacts, source meaning and scoped case-versus-method correction. | Explain how work should be done, try it on a case, and explicitly save a method for later use. | A captured walkthrough is not automatically a policy or a proven reusable skill. Method authoring is not generally qualified for unfamiliar composition. |
| **Recovery and evidence of effects** | Command identities, version/basis checks, saved receipts and native reconciliation for supported operations. | Resume the same work and avoid duplicate effects after uncertainty or interruption. | Never infer that a timed-out external action did not occur; some cases require reconciliation. Private draft recovery is a separate mechanism. |

### A concrete current capability gap

A November 6 native qualification report records a failing prerequisite for **new unfamiliar method composition**: selected existing-method references were not carried into new-method authoring, and a workflow draft rejected a child-component reference supported by the canonical capability type. The live cases did not start.

Therefore, the reviewer may explore an experience for “help me with varied company work,” but must not base the design promise on the assumption that arbitrary unfamiliar work can already be composed, executed, verified and safely reused. Local tool-step authoring, canonical composition support, native workflow wiring and general live competence are separate levels of capability.

### What this backend does not force the UI to expose

The interface does not need separate destinations called Evidence, State, Learning, Goals, Inquiries, Capabilities, Workflows, Expectations and Authority merely because those services exist.

Preserve their meaningful differences where they affect user judgment or consequences. The designer can unite them in a coherent experience using the user's language. For example, one bottleneck view could combine a State-derived situation, source evidence, a goal relationship, observed work and an explicit decision without teaching the CEO five backend nouns.

A redesigned company-wide orientation may need a new authorized projection or ranking/selection behavior. Existing backend concepts make that plausible; they do not prove that the complete required projection or semantic quality already exists. Call out new backend requirements rather than camouflage them with authored frontend content.

## 9. Foundational distinctions that should survive redesign

These are truth and consequence boundaries, not a prescription for separate cards or pages.

| Distinction | Why it matters to the founder |
|---|---|
| Source evidence vs derived understanding | They need to know the basis of a conclusion and be able to challenge it. |
| Current vs historical vs unassessed | They must not act on a reassuring stale picture or mistake absence of knowledge for failure. |
| Declared vs inferred/proposed goal | Inferred intent must not masquerade as an adopted commitment. |
| Company concern vs personal obligation | The founder should not inherit every issue simply because they are CEO. |
| Recommendation vs assignment | A suggested contribution is not automatically somebody's responsibility. |
| Private draft vs recorded company information | Writing something must not silently make it shared company knowledge. |
| Recorded choice vs external handoff | Saving a decision does not prove that the relevant person was told or that work began. |
| User instruction vs quoted context | Source material and previous prose are not fresh consent. |
| Work completed vs business result achieved | An output can be complete while the underlying objective remains unmet. |
| Present in code vs available in this session | Unconfigured tools and missing permission cannot become attractive but ineffective buttons. |

An experience may combine these in one flow, including a clear compound action where supported. It must communicate the real effect and retain the necessary review, authorization, error and recovery behavior.

## 10. Continuity and privacy: what actually exists

- Private goal, conversation, recommendation and related writing primarily lives in an authenticated app-lifetime provider. It is deliberately not a general browser database of company text.
- Navigation and many component remounts can retain writing and selection under their original actor, goal/version, assessment, request or conversation identity.
- Reload/sign-out protection and Unsent writing reduce accidental loss. They are not a promise of cross-device or indefinite draft durability.
- Pending operation/Ask identifiers use recovery mechanisms distinct from private draft text. A saved operation pointer does not mean every unsent word is durable.
- Saved answers and work receipts can be read/resumed through their native identity, subject to current access and state. A pending read can have different continuation semantics from a completed saved answer.
- Revoked or failed authorized reads must not expose cached material as if it were current and permitted.

The reviewer should decide what continuity a CEO should reasonably expect. If the desired experience requires durable drafts or cross-device continuity, identify that as a product/backend requirement rather than simply writing “saved” in the interface.

## 11. Why recent designs have failed

These findings combine direct founder feedback with verified current structure. They are starting points for redesign research, not a claim that every cause has been proven.

1. **The organizing model has been accepted too early.** A request to understand the company kept turning into improvements to a goal-centric application. The founder now explicitly authorizes challenging that model.
2. **The user still has to perform synthesis.** Facts, remaining conditions, suggested actions and work can be individually accurate while leaving the founder to connect them.
3. **Reducing clutter has sometimes hidden meaning.** Demoting the goal description or situation can lower apparent density while making the page harder to understand.
4. **Backend distinctions have accumulated as interface distinctions.** Work, Work requests, next steps, routes, outcomes and teaching may each have valid contracts but do not automatically deserve separate conceptual burdens for the CEO.
5. **Visual polish has been evaluated too locally.** Typography, focus and a clean component do not settle the quality of the complete first impression or the transition into action.
6. **Help has competed with the work.** Duplicate Ask routes, abrupt overlays and repeated F marks introduced cost where help was meant to remove it.
7. **Generic controls conceal the job.** “Review details” and similar wording can make the founder inspect a surface just to discover the task or consequence.
8. **Power can look like configuration.** Rich execution and teaching functionality risks presenting schemas, resources, procedures and status machinery before a user has a useful outcome.
9. **Truthful uncertainty still needs good design.** Repeating unknown states and qualifications everywhere can feel like a report dump; suppressing them can create false confidence.
10. **Internal verification has been overinterpreted.** Passing tests, clean accessibility scans, good local timings and an agent's visual approval did not establish the founder's comprehension or acceptance.

Do not solve this list by deleting capabilities indiscriminately, creating another “unified dashboard,” or adding a chat box over the same fragmented architecture. Establish a strong experience model and demonstrate it with realistic content and interaction.

## 12. What the reviewer may change—and what must remain trustworthy

### Free to challenge

- The home-page concept and the goal-centered structure.
- Page count, naming, grouping, navigation and hierarchy.
- Whether concerns, decisions, initiatives, company understanding, goals or another model best organize the founder's work.
- The relationship between overview, investigation, conversation and action.
- How and where Ask appears, subject to the need for a coherent contextual experience rather than competing indistinguishable entry points.
- Current composition, typography, density, visual language and disclosure strategy. There is no accepted visual reference to imitate.
- Which execution, provider and teaching details belong in the founder's normal flow, in contextual depth, or in a separate operational role.

### Preserve or explicitly account for

- The founder initiates work; explain/recommend is the default.
- Useful capabilities and existing stored work, requests, drafts and source relationships.
- Honest distinction of facts, interpretation, uncertainty, freshness, responsibility and actual effects.
- Current access and authority checks, consequential review/confirmation where needed, and safe continuation/correction.
- Every independent request identity, including requests that cannot be joined to a visible goal.
- Context and writing through investigation, source reading, conversation, navigation and return.
- Keyboard completion, touch access, readable density, responsive layouts and unobstructed focus.

Preservation is about value, data and behavior. It does not require preserving today's sections or making every old control equally prominent.

## 13. What to ask the reviewer to produce

1. **An experience thesis:** the product's central job, its organizing model and the exact burden it removes from the founder.
2. **A proposed information architecture:** what exists, what merges, what disappears, what becomes contextual, and why. Explicitly distinguish user-facing objects from backend implementation objects.
3. **Two or three materially different whole-product concepts:** use realistic, clearly fictional data with both signal and messiness. Show a complete opening and an important working state, not just a beautiful empty shell.
4. **One selected direction carried through a clickable journey:** company orientation → meaningful bottleneck → understanding → founder contribution → result/next state → interruption and return. Include Ask and original-source inspection as part of that same experience.
5. **A visual direction:** typography, hierarchy, spacing, density, color semantics, interaction treatment and motion appropriate to an overloaded CEO. Establish a quality bar the founder can judge concretely.
6. **A state and trust specification:** incomplete context, no personal requests, a real blocker, several requests, stale/conflicting evidence, pending work, failed action, correction, missing permission and unsupported work.
7. **A capability map:** which parts use existing backend behavior, which need new projections or contracts, and which remain speculative until qualified.
8. **A preservation/migration account:** retain existing work and meaning through the redesign, including source/request identity and unfinished writing.

Do not begin by optimizing the current page in place. Get agreement on a coherent visual and interaction direction before extensive implementation. Ask for feedback on concrete designs; do not require the founder to invent CSS choices or provide a favorite competitor.

## 14. How to judge whether the redesign works

### Comprehension and usefulness

- Without coaching, can the founder explain what the product is showing and why it matters?
- Can they understand a bottleneck without opening several independent reports or asking the first obvious contextual questions?
- Can they tell why something needs them, what is already being handled, and what remains unknown?
- Can they understand the expected consequence of the offered action before taking it?
- Can they make a useful contribution without reconstructing source context or retyping known information?
- Does the experience support varied founder work without promising unavailable capability?
- Can they stop and later resume without reconstructing their thought?
- Do they leave with less to hold in memory and a more accurate picture of the company?

### Suggested measurement, to establish with users

Measure time to an accurate situation explanation, time to first useful contribution, avoidable tool switches, repeated information entry, navigation/decision points, correction success, interruption recovery, inappropriate alerts and missed material constraints. Pair these with participant reports of mental effort, confidence, agency and willingness to return.

Do not manufacture numerical success targets without a baseline. Click count, word count, time on site, completed jobs or test counts alone do not establish founder value.

### Necessary functional checks

Keep a proportional executable gate for each changed flow: actual successful use, explicit correction where applicable, access and consequence boundaries, preservation and recovery. Verify the rendered result on realistic desktop/phone layouts, not only DOM presence. Applicable interaction standards include Product Design's `rule/smallest-intervention`, `rule/one-primary-action`, `rule/preserve-mental-model`, `rule/preserve-user-input`, `rule/name-object-scope-consequence`, and `rule/cover-reachable-states`. These constrain behavior and trust; they do not select a visual style or information architecture.

Prior local saved-read observations were around one second for selected initial reads, and recent scoped desktop/phone scans were clean. Those are dated local observations, not production SLOs or proof that the product is now understandable. Recent first-read repairs and older 8–14-second delays should inform the design's loading and continuity requirements without substituting for current measurement.

## 15. Questions still worth investigating

The founder has answered the strategic questions above. Do not repeatedly ask for a preferred reference product, limit actions to a shortlist, or treat company segment selection as already settled. The following are research and design questions for the reviewer and product team.

### Highest priority: understand the founder's real work

1. In a recent consequential company situation, which pieces of context did the founder assemble, in what order, and what finally changed their understanding?
2. Which missing relationship—not merely missing fact—caused the most effort or a wrong decision?
3. How do founders distinguish an issue that needs their judgment from one their team can handle? What evidence of ownership and authority is actually available?
4. What would make a company picture feel sufficiently trustworthy to act on without checking every source?
5. Which company stages, sizes and operating environments have the strongest initial need and enough source coverage to deliver this value? The reviewer is asked to explore this.
6. What is the smallest meaningful first-use value moment before setup and evidence coverage are complete?

### Information architecture and presentation

7. What organizing model best supports company understanding and contribution: situations, constraints, outcomes, questions, goals, or another model?
8. What belongs in the opening view, and what should appear only when the founder engages with a particular situation?
9. Which relationships benefit from a visual representation, and which are clearer as concise language or a focused interaction? When would a graph become another cognitive burden?
10. How can material uncertainty and freshness be legible without becoming repetitive reading work?
11. How should the interface distinguish “no action requested” from “insufficient understanding to know whether action is needed”?
12. How should Ask blend with direct manipulation and guided action so users do not have to choose an internal mode?

### Contribution, authority and closure

13. What evidence and context should be ready when the founder chooses to initiate a contribution of any kind?
14. Which contributions can be completed inside Fyralis now, and where does an honest handoff to another tool or person remain necessary?
15. How can a combined action remain easy while making recording, sending, committing and executing understandable?
16. After a choice or report is saved, what should the founder see while the company picture has not yet been reassessed?
17. What tells the founder their part is finished, and what unresolved responsibility must remain visible?
18. How should unsupported or insufficiently qualified work still end usefully, without a dead end or an invented result?

### Continuity, onboarding and validation

19. What should persist across short interruptions, refresh, sign-out and devices? What privacy/storage tradeoffs does that require?
20. What should happen when access changes or a saved request is superseded while a draft is open?
21. What company-source coverage, identity mapping and permissions need to be visible or configurable, and by whom?
22. Which capabilities belong to the CEO's normal flow versus an operator, administrator or domain specialist?
23. What device/accessibility contexts should be primary for the first segment, including between-meeting use and soft-keyboard behavior?
24. Which realistic tasks and participants will validate comprehension and reduced mental effort before the design is called successful?

## 16. Evidence and implementation pointers

The report was assembled from the founder's latest answers, current source, and dated existing records. It did not trigger model calls, company actions, data migrations, paused workers or application tests. This is documentation work. The working tree contains substantial preexisting changes; HEAD alone is not the complete implementation snapshot.

**Inspected checkout:** `codex/company-harness-20261023`, HEAD `48b73198f638170cd516170805cf8aa2ed9c3643` plus working changes, November 6, 2026.

| Area | Repository evidence |
|---|---|
| Product intent and existing design | `web/PRODUCT.md`, `web/DESIGN.md`; the latest founder statements in this report supersede treating goal-centered navigation as a constraint. |
| Routing, available views and contextual layers | `web/src/state/ui.ts`, `web/src/app/App.tsx` |
| Home and goal directory | `web/src/app/PersonalGoalHome.tsx`, `HomeGoalCard.tsx`, `homeAttention.ts`, `GoalHome.tsx` |
| Expanded goal and original scope | `web/src/app/GoalBrief.tsx`, `GoalRecordedWork.tsx`, `GoalConnections.tsx`, `goalPresentation.ts` |
| Ask, source reading, feedback and recovery | `web/src/app/GoalConversation.tsx`, `SourceReading.tsx`, `GoalFeedback.tsx`, `GoalDrafts.tsx`, `DraftRecovery.tsx`; `web/src/api/client.ts` |
| Work, requests, teaching and files | `web/src/app/WorkHub.tsx`, `WorkReceipt.tsx`, `GoalWorkLaunch.tsx`, `CapabilityRequests.tsx`, `WorkflowReview.tsx`; `web/src/api/work.ts`, `capabilityRequests.ts`, `workflows.ts` |
| Product read contracts, routes and session availability | `src/fyralis/product/goals.py`, `availability.py`, `session.py`, `ask.py`, `conversation.py`, `work.py`, `workflow_authoring.py`, `artifacts.py`, `demonstrations.py` |
| Goal assessment, next, personal context and judgment | `src/fyralis/app/goal_gaps.py`, `goal_next.py`, `person_goals.py`, `goal_outcomes.py`, `decisions.py`, `delegations.py`, `scenarios.py` |
| Company understanding and answering | `src/fyralis/objects/`, `semantic_loop/object_states.py`, `semantic_loop/scientific_learning.py`, `retrieval/`, `answering/` |
| Intake and configured operation adapters | `src/fyralis/app/source_onboarding.py`, `company_sources.py`; `src/fyralis/connectors/slack/`, `jira/`, `notion/`, `documents.py`, `operations/` |
| Native execution and recovery | `src/fyralis/execution/service.py`, `contracts.py`, `preparation_contracts.py`, `runner.py`, `store.py`, `workflow_authoring.py`; `src/fyralis/tools/` |
| Dated UX/journey evidence | `docs/reports/goal-unified-journey-20261106.md`, `goal-working-view-20261105.md`, `first-read-latency-20261104.md`, `product-purpose-map-20261102.md` |
| Current unfamiliar-composition gap | `docs/reports/unfamiliar-company-work-real-model-20261106.md` |

### Optional current-state images

These show **fictional data in the implementation the founder rejected**. They document existing reading/action structure, not the desired taste level or a mandatory goal-centered concept. The brief remains usable without them.

![Current goal opening with fictional company data](fyralis-product-experience-review-20261106-assets/current-goal-desktop.png)

![Current check, linked work and exact request with fictional data](fyralis-product-experience-review-20261106-assets/current-linked-work-desktop.png)

![Current phone request experience with fictional data](fyralis-product-experience-review-20261106-assets/current-linked-work-phone.png)

## 17. The reviewer's central challenge

Propose a product in which the CEO can stop rebuilding a company picture from scattered tools, understand the constraints that matter, and make a useful contribution with minimal mental reconstruction.

Preserve the power and truth of the underlying systems. Establish the simplest coherent experience that makes that power usable. Demonstrate it with realistic information and a complete journey before extensive implementation.
