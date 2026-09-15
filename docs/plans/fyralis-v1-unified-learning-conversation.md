# Proposal: one continuous conversation for a Learning pass

Current delivery update, 2026-09-13: native selection also returns the first question's prepared
context, removing its separate tool handoff. Later preparation remains on demand after publication.
See `fyralis-v1-learning-selection-preparation.md` for current behavior and bounded proof. Original
proposal and execution history below are preserved.

Original proposal status: not then implemented or approved for execution. Prepared September 11,
2026, from `codex/unified-identity-assimilation` at `2e99c878`. Scientific Learning, its assessment
and background worker match the inspected local main `a20340c4`; the current Learning contract is
`scientific-learning-v18`, prompt `scientific-learning-prompt-v25`. At proposal time this review changed only this
document; runtime implementation and experiments are recorded in the execution updates below.

Execution update — September 11: user authorized execution. Work is isolated on
`codex/unified-learning-conversation`, preserving the preceding proposal as the design record.
The first assessment-only core and corrected matched live screen are complete.
The functional gate passed; latency/token usage regressed. See `artifacts/unified-learning-g0/report.md`. Frozen scope, budgets,
proof boundary and replacement inventory: `artifacts/unified-learning-g0/rubric.md`.
No worker/storage expansion or default activation has occurred.

Submission repair update — September 11: the investigation found shape errors bypassing the
Learning handler and missing MCP error diagnostics. The authorized repair shares the compact wire
schema, counts format corrections and preserves error details. See
`artifacts/unified-learning-g0/submission-repair/report.md` for fresh results. Historical timing
findings above were confounded by repeated failed tool calls; adoption gates are unchanged.

## 1. Recommendation

Use one bounded model conversation for one background Learning pass. Inside it the model chooses
useful questions, obtains their authorized history, searches for missing comparisons or contrary
cases, and submits grounded decisions. Trusted code retains scheduling, access, budgets, references,
publication and recovery. Finish that pass and start a fresh conversation for a later frontier.

Unify discovery, testing, Search follow-up and eligible correction inside this conversation. Keep
Assimilation and Learning as independent workers, using the same conversation mechanism with different
domain tools. Learning examines relationships across observations; Assimilation maintains observations
from incoming sources. Sharing a transport does not require combining their schedules or authority.

A continuous conversation still involves model inference after tool results. It is not one inference,
not necessarily fewer tokens, and not an indefinitely growing chat covering the entire company.

## 2. What actually exists

### Scheduling and discovery

`BackgroundLearningWorker.run_once` runs separately from ingestion. It becomes due after at least
five newly completed assimilation units, including singleton jobs and batches without double counting.
It freezes qualifying membership, an observed-State watermark, a Retrieval snapshot, principal/access
scope and configured company owner. A worker lock prevents competing Learning passes without blocking
ordinary assimilation. Fewer than five trailing units do not trigger an implicit flush.

`run_frontier_once` then makes a discovery call over a bounded frontier of observed State versions
(up to 64 total, including up to 16 carryover entries), active learned beliefs and resumable inquiries.
It can select up to four questions. The legacy field is named `hypothesis`, but current guidance asks
for an open, bounded question grounded in observations, rather than a premature empirical conclusion.

Maintenance has priority: changes to recorded support produce required challenges to the exact learned
belief. Genuine progress on a recorded inquiry comes next. Novel discovery may include at most one
focused person/project/customer question; customer status must come from State, not organization kind.
The system no longer requires the model to account for every unselected frontier entry. Code supplies
bounded carryover. These current behaviors supersede older descriptions of mandatory coverage and
one Object equaling one empirical case.

### Investigation and Search

For each selected question, `run_next_seed` independently loads its history. It starts from cited State
versions, challenged-belief support, focus Objects and grounded neighboring Objects. Histories are
containers grouped by Object; at most 12 are issued. Selection examines a bounded neighborhood,
limits entries per owner, and eventually projects at most eight versions per Object history, favoring
different dimensions before older versions. Truncation is signaled.

The hypothesis model receives those histories, owner candidates, existing synthesized State and any
original inquiry question/resolution need. It returns `search`, `no_candidate`, `investigation`, or
`learned_belief`.

If it returns `search`, the model session ends. Trusted code runs one to three questions through
`PostgresObjectLocalStateStore.search`, loads observed histories from the returned entries, merges the
context and refreshes eligible owners/current synthesized entries. A second model session interprets
that result. The active contract permits **one Search round per question**, not arbitrary repeated
Search. Raw Evidence is not supplied by this Learning Search path.

`run_seed_batch` currently loops over `run_next_seed`. The provider still has a batched hypothesis API,
but that compatibility transport is not the active worker's model execution path.

### Assessment, repairs and writing

There is no separately invoked semantic-review LLM in the normal current Learning path. The hypothesis
model supplies `LearningMeaningAssessment`; deterministic code checks it and constructs the State
transition. The older Learning classes are reused for admission/transition construction, not called as
an additional model judge by this path.

The assessment identifies comparison units, actual cases, exact observed clauses, grounding,
falsification/counterexamples, what understanding is added, scope and a suitable owner. Histories and
legacy episode IDs do not themselves count as independent cases. Current code rejects repeated
identical grounding observations and checks minimum declared support; it cannot certify that the
model's case separation or causal interpretation is substantively correct.

New empirical claims need at least two assessed grounding cases and a falsification test. A contrary
case can justify retirement; targeted lifecycle work must preserve the target and owner. A configured
company fallback may own a bounded cross-project comparison without turning it into a company-wide
rule. Learned State remains synthesized orientation, not new independent observed support.

Eligible reference or missing-inquiry-basis errors may invoke one separately journaled repair call.
Reference repair can change only issued invalid reference fields; it cannot rewrite the claim.
Unsupported substantive conclusions are not automatically sent to a new reviewer until accepted.

The real State writer checks current publication conditions, persists an idempotent transition and
retains original Evidence lineage. A changed observed context can reject a stale publication.
Completed seed/frontier replay does not call the model again. An unacknowledged inflight model call
is indeterminate, distinct from a settled retryable transport failure.

### Calls and bottlenecks

With four ordinary questions, a pass uses one discovery session plus four hypothesis sessions: five
sessions before any Search follow-ups or repairs. Four Search follow-ups make nine; eligible repairs
or retries add more within existing runtime bounds. These are provider sessions, not a count of the
provider's internal inference requests.

The bottlenecks are at different levels:

| Level | Current constraint | Effect of one conversation |
| --- | --- | --- |
| Attention | Discovery initially sees a frontier, not every person's/project's complete history | Can inspect before committing its limited question capacity; cannot invent absent observations |
| Handoff | Testing receives a compact seed and independently loaded context | Retains the original frontier, earlier tool results and explicit working interpretation |
| Inquiry depth | One Search round, then a separate finalizing model call | Makes Search intermediate; additional rounds require an explicit separately tested budget change |
| Retrieval | Bounded neighborhood, 12 history containers, eight projected versions each | No automatic improvement; missing/truncated material needs a useful retrieval operation |
| Judgment | Selecting useful comparisons, preserving qualifications and resisting overclaiming | May improve continuity; can also reinforce an early mistaken explanation |
| Admission | Exact references, eligible basis/owner, target lifecycle and freshness | Preserve these protections and expose precise correctable failures to the active conversation |
| Recovery | Discovery, seed, Search and repair receipts are separately journaled | Needs an ordered session/tool journal linking the existing durable effects |

A concrete recovery issue is already visible in `_execute_search`: it executes retrieval and only
then compares/inserts the Search receipt. Interrupted replay can therefore rerun selection before
checking that the result digest agrees. Native Learning should restore the exact accepted result
membership first, with current authorization checks, rather than reranking and hoping for equality.
The native Evidence-Search replay payload cannot simply be reused unchanged for State histories.

## 3. Proposed conversation and tools

The initial message contains the existing frontier, maintenance targets, resumable inquiries,
subject candidates, current synthesized orientation, explicit company fallback, temporal/access
scope, budgets and current scientific guidance. Do not preload the whole company or attach raw
Evidence to every observed State entry.

Use three narrow domain tools:

| Tool | Model supplies | Trusted code does and returns |
| --- | --- | --- |
| `prepare_learning_question` | Bounded question/why useful and issued frontier references; optional exact challenge or resumption identity | Derives allowed focus, creates/reuses the existing seed receipt, loads authorized histories and returns the question ID, eligible owners, active learned State, truncation and remaining budget |
| `search_state_history` | Issued question ID and concrete questions | Runs the current State/history retrieval under frozen scope; journals exact returned versions, refreshes that question's context and returns genuinely new material plus coverage limits |
| `submit_learning_result` | Issued question ID and the current final assessment/proposal contract | Validates and normalizes, applies the existing admission/writer or Investigation operation, and returns an accepted receipt or a precise rejection with no invented success |

The final ordinary model response ends the pass and briefly accounts for accepted receipts and
unfinished work. It is not a second authority for writes and does not contain a replacement company
State dump. The coordinator verifies completion against its own receipts.

Typical flow:

```text
Five completed assimilation units → freeze one Learning pass
    ↓
One model conversation reads changed State and required maintenance
    ↓
Prepare a useful question → receive its actual history and authorized owners
    ↓
Inspect cases → Search for a decisive comparison/counterexample if needed
    ↓
Submit a bounded conclusion, precise Investigation, or no useful new conclusion
    ↓
Receive acceptance or scoped error → correct if eligible, within budget
    ↓
Select the next useful question with prior inspected context still available
    ↓
End the pass; retain accepted effects and explicit unfinished work
```

Preparation is a working question/seed, not a persistent empirical Investigation. Only a submitted
`investigation` outcome creates or continues that existing Investigation record. Rewording a new
working question before any accepted effect is allowed; silently replacing the population or target
of an existing inquiry/challenge is not.

Keep a single active question initially. Complete or explicitly leave it pending before moving on.
This reduces overlapping submissions and keeps the current sequential sibling-write protections.
The whole conversation can retain context across questions, while a result's references and ownership
must come from that question's trusted issued context. Earlier learned conclusions can suppress
redundant work; they cannot become fresh independent observations for a later conclusion.

## 4. Example of the intended improvement

Illustrative example, not a claim that these exact events occurred in the retained Rook data:

The frontier reports that Luis temporarily helped two projects and Priya became a technical reviewer.
The model prepares: "How did Luis's recovery responsibilities change, and where did his technical
involvement differ from delivery ownership?"

The history tool reveals a project-owned pairing arrangement with an end date, a later assignment,
and a separate project where Luis advised without becoming its owner. The model notices that "Luis
became responsible for all recovery delivery" is too broad. It searches for the actual handoff and a
case where ownership stayed elsewhere. It can then narrow its answer, preserve the pairing end date,
and state which transition remains unresolved.

It submits only the supported relationship, under Luis if it concerns his role or under the configured
company owner if it is a bounded cross-project comparison. It does not assign employee performance,
intent, or bottleneck status from message volume. If the apparent finding merely repeats observed
roles, it returns no useful new conclusion rather than manufacturing a learned insight.

The advantage is a continuous investigation that can adjust to what it finds. Receiving a longer
context alone does not guarantee an informative employee model.

## 5. Validation without brittle interpretation rules

Keep hard checks for access/cutoffs, actually issued references, exact supporting clauses, correct
lifecycle targets, output shape, duplicate effects and publication freshness. Keep current empirical
assessment and scoped reference-repair semantics for the first candidate.

Do not add required sentences, one finding per category, mandatory Search when context already
suffices, compulsory KEEP for every entry, fixed causal phrasing or a second always-on reviewer LLM.
Let the model decide which questions matter and whether a result adds understanding. Current code
already normalizes some target/dimension/routing metadata; preserve that trusted derivation.

Rejected submission feedback must distinguish:

- A repairable reference problem: identify the exact field and issued alternatives, preserving all
  other accepted/frozen content. Return the existing narrow repair scope.
- Missing observed inquiry support: supply the existing eligible inquiry-basis correction scope.
- Insufficient or contrary support: do not relabel this a formatting error. The model can inspect more
  permitted context or choose a supported narrower/unresolved outcome where current semantics permit.
- Stale publication/access change: stop that write and preserve a pending/rejected receipt. Do not
  silently switch to current data midway through a frozen investigation.
- A transport interruption: recover the journaled stage; do not invent a semantic no-candidate result.

A faulty optional result must not erase accepted sibling results or force a whole-pass rewrite.
Required belief maintenance that remains unresolved must remain visibly pending. Completing a model
conversation is not sufficient to claim that required challenges were handled.

## 6. State-first retrieval and context limits

Keep observed State/history as the Learning substrate. Reuse the actual `ObjectLocalStateStore.search`
selection and existing access-aware history loading initially. The first implementation should not
introduce a second search engine, new embeddings, broad raw-Evidence ingestion, or a new episode graph.

Expose `context_truncated`, retrieved version IDs and budget limits clearly. Do not claim that the
absence of a fact in a selected eight-version history proves that it never happened. Native Search
is useful only if it can expose material beyond the initial packet; measure that explicitly.

If paired cases show that older decisive versions cannot be reached, the smallest later retrieval
change is targeted history expansion by an issued Object/question and time interval. It should expose
which versions were returned/omitted rather than silently replacing the case with another recent
summary. This is a separate evidenced retrieval change, not a hidden part of the transport experiment.

Do not bulk-attach original Evidence. A later narrow exact-source inspection tool is justified only
if an observed State ambiguity demonstrably prevents a correct judgment. That would require an
explicit new Learning support contract: today's assessment references observed State clauses.

## 7. Session, persistence and recovery

Reuse background job, frontier/checkpoint, seed, attempt, Search, Investigation and State transition
receipts. Add only the linkage/ordered tool receipts needed for the new session after its executable
core proves value. Preserve historical schemas and failed-run evidence with forward migrations.

A proposed session receipt links a fixed worker job and contract/prompt identity to ordered accepted
question preparations, Search results, rejected submissions and accepted effects. Its identity and
retry generations are assigned by code. Tool calls must be bound to the configured tenant/principal,
not user-supplied tool arguments. Exclude identity registration and general file/network tools.

Search receipts need exact State-version membership and digests plus enough selector/coverage metadata
to restore the tool result. Rehydrate through current authorization checks. Store canonical references,
not another raw-Evidence copy. A tool-result digest alone is not sufficient replay material.

Write submissions need a trusted idempotency identity and proposal digest. A repeated accepted
submission returns its receipt; a changed payload cannot overwrite it. Journal accepted admission and
pending transition before applying effects, then use the existing idempotent writer. A crash between
write and acknowledgement must recover that result rather than publish a duplicate.

A process restart may need a new provider conversation reconstructed from accepted explicit context,
Search receipts and pending work. Do not promise recovery of private model reasoning or depend on an
opaque provider thread remaining resumable. A known completed receipt can replay without a provider;
an interrupted unsaved deliberation may require new inference, recorded as a new attempt.

Keep the original frozen observed frontier/Evidence scope. Same-pass synthesized writes are explicit
orientation additions, consistent with current sibling handling; they do not refreeze all company
observations. Apply current freshness checks at publication and allow a later Learning pass to handle
newly arrived observations. Never hold an ingestion transaction across model reasoning.

Retain the distinction between frontier processed, questions selected, accepted learned result,
completed worker job and pending maintenance. Do not advance a cursor or mark success merely because
a question tool was invoked. Existing bounded carryover and queued-seed responsibilities need explicit
preservation when discovery becomes incremental.

## 8. Budgets and evaluation

Initially keep the five-batch cadence, four-question maximum, current history limits, assessed-support
requirements, at most one focused novel subject question and current eligible-repair bounds. Compare
with the latest v25 prompt semantics on identical frozen data and model settings.

Unifying a pass does not justify retaining a single short-call timeout for all its work. Set and record
an explicit total pass deadline/output budget for both arms, alongside tool limits. Charge timeouts,
retries, tool-response input and cached input accurately. Provider sessions and underlying inference
requests must be reported separately where the provider supplies both; otherwise label unavailable
measurements honestly.

The first comparison retains one Search round per question. Later, test reallocating a fixed total
Search budget across questions so one valuable inquiry can follow a second dependency. Do not change
session continuity, retrieval ranking and exploration allowance simultaneously and attribute any win
to continuity.

Use two experiments:

1. **Matched-question mechanism test.** Freeze the same selected questions and data. Compare separate
   hypothesis/Search/repair calls against a continuing conversation with real State Search and trusted
   submission. This isolates the conversation boundary.
2. **Autonomous-pass test.** Both arms start from the same frontier without prescribed questions or
   expected conclusions. Compare current discovery plus separate seeds with the proposed unified pass.
   This tests question selection, cross-question context and overall usefulness.

Include an employee trajectory split across project-owned State; a cross-project comparison using the
company fallback; two sources describing one occurrence; a genuine contrary case; a truncated older
history; an already represented finding; a changed versus unchanged Investigation; a targeted belief
revision/retirement; and a supported no-new-conclusion control. Include a repair and publication crash
case in provider-free recovery qualification. Use independent database clones and untuned company
material as well as known Rook failures. Alternate arm order and repeat promising/ambiguous pairs.

Measure useful, distinct, supported added understanding; preservation of qualifiers and time scope;
wrong ownership/unsupported causality; question redundancy; appropriate uncertainty and correction;
actual use of newly discovered State in the assessment; publication/replay reliability; and total
elapsed time, tokens, cache usage and retry cost. No quota of learned beliefs and no credit merely for
calling Search. A sourced correct answer that does not use the new learned result is not evidence
that Learning improved QA.

Retained evidence motivates this caution: the focused worker published three entries and QA used one,
but no Learning Search ran and the control answered correctly too. The later company-fallback repair
performed State Search, but its final basis used only original history. The eight-call lens screen
found no clear incremental discovery improvement. None establishes a unified-session benefit.

## 9. Implementation sequence and gates

1. Freeze the latest baseline, inspect actual rendered Learning prompt bytes, and retain representative
   requests/outputs and a scenario rubric. The identity/assimilation G1 coordinator remains unfinished;
   this Learning proposal does not imply it has been completed or depend on its identity mutations.
2. Prove the smallest executable Learning core: one question in one real model conversation, actual
   State-history Search, exact issued references, submission feedback and one trusted outcome. Use
   minimal callback seams and existing admission. Prove a result depends on discovered material and
   a no-new-conclusion control declines appropriately. Do not start with new scheduling/storage layers.
3. Once that gate passes, extract narrow prepare/search/submit public methods from the Scientific
   Learning runtime. Current seed methods and the native path must share them; do not maintain copied
   validators or invoke private persistence helpers from MCP callbacks.
4. Replace native discovery-to-seed handoffs with question preparation inside one bounded pass. Keep
   maintenance priorities and sibling publication semantics. Add the minimal durable session linkage,
   exact Search replay, idempotent submission and fault tests. These are required before a worker pilot.
5. Run the matched-question and autonomous-pass comparisons, then the real five-batch worker on a
   bounded Rook clone with publication, interruption/restart, later correction and ordinary QA use.
6. Adopt only after repeatable semantic or efficiency benefit without material quality/reliability
   regression. Otherwise keep the simpler baseline and remove experimental activation. No main merge
   or full-company run follows automatically from saving this plan.

## 10. Replacement and cleanup inventory

| Surface | Proposed action | Preserved / cleanup condition |
| --- | --- | --- |
| Worker/composition | Select unified pass execution explicitly during qualification; same five-batch worker | Ingestion independence, principal/cutoffs, company fallback and existing defaults until adoption |
| Scientific runtime | Shared prepare/search/submit seams; selected native path stops launching separate discovery/hypothesis/repair sessions | Current assessments, normalization, target/owner rules and published-effect semantics |
| MCP/provider | Learning-specific three-tool binding over existing authenticated loopback/session mechanism | Share lifecycle/transport code only where it removes duplication; no generic plugin/agent framework |
| Retrieval | Same State-history backend initially; exact accepted-result restoration | Evidence MCP replay is a pattern, not a drop-in Learning implementation |
| Contracts/receipts | Explicit session/tool outcomes, prompt/protocol version, measured accounting and narrowly scoped forward migration after core gate | Historical contracts, failed receipts and replay readers |
| Repair | Eligible scoped feedback inside active conversation | No whole-result rewriting for a reference error; saved historical repair envelopes remain readable |
| Compatibility | Preserve standalone/non-native Learning and deliberate historical batch transport while consumers remain | Owner: Learning runtime/provider composition; remove obsolete active launches only after consumer inventory plus adoption gate |
| Tests/artifacts | Actual MCP + PostgreSQL paths, Search-dependent semantics, crash/replay, blinded where practical paired review | No changed gold answers or rewritten historical failed receipts |
| Documentation | Implementation updates only when work is authorized and performed | This document is a proposal; it does not mark existing TODOs complete |

No new Object kinds, employee score, persistent episode taxonomy, automatic identity discovery,
new background service, raw-Evidence embeddings or always-on reviewer is part of this design.

## 11. Code and evidence map

Line numbers refer to the inspected checkout. Paths identify the implementation, not deployment.

| Concern | Source |
| --- | --- |
| Independent scheduling and frozen job | `src/fyralis/app/learning_worker.py:40`, `:64`, `:168` |
| Current versions and contracts | `src/fyralis/semantic_loop/scientific_learning.py:89`, `:244`, `:287` |
| Discovery and separate seed loop | `src/fyralis/semantic_loop/scientific_learning.py:916`, `:955`, `:1076` |
| Frontier selection/maintenance | `src/fyralis/semantic_loop/scientific_learning.py:1090` |
| History/context and ownership | `src/fyralis/semantic_loop/scientific_learning.py:1810`, `:1869`, `:1991`, `:2072` |
| Repair, Search and merge | `src/fyralis/semantic_loop/scientific_learning.py:2410`, `:2446`, `:2579`, `:2690` |
| Final admission, lineage and publication | `src/fyralis/semantic_loop/scientific_learning.py:2724`, `:3059`, `:3161` |
| Deterministic meaning checks | `src/fyralis/semantic_loop/learning_assessment.py:74` |
| Current discovery/testing guidance | `src/fyralis/semantic_loop/scientific_learning.py:3412`, `:3489`, `:3506` |
| Separate provider sessions | `src/fyralis/providers/codex_cli.py:733`, `:752`, `:806` |
| Existing MCP transport and allowlist | `src/fyralis/providers/codex_search_mcp.py:106` |
| Real worker/QA proof and limits | `artifacts/evaluation/focused-learning-e2e-v1/report.md` |
| Company fallback repair/Search limit | `artifacts/evaluation/learning-company-fallback-v1/report.md` |
| Lens screen and employee attention | `artifacts/evaluation/learning-lenses-v1/report.md`, `artifacts/evaluation/employee-context-v1/report.md` |

## Implementation update — 2026-09-11 shared runtime operations

Preparation, Search expansion and submission are extracted into public trusted-host methods and
used by the ordinary runtime. 93 provider-free checks pass; actual PostgreSQL publication and
lost-write-acknowledgement recovery are covered. This completes the extraction portion, not native
whole-pass coordination or exact durable Search reconstruction. See
`artifacts/unified-learning-runtime-seams/report.md` for lifecycle, consumers and remaining gates.

## Implementation update — 2026-09-12 native single-question durable path

The native provider now uses shared runtime operations through explicit run_next_seed_with_tools.
Migration 037 links exact issued context to the existing attempt, enabling acknowledged-submission
publication/recovery without another model call or Search reranking. Provider-free actual MCP tests
exercise discovered State in real publication and scoped reference correction. This completes shared
runtime integration for a single question, not step 4's whole-pass discovery/multiple questions or
step 5's live worker comparison. See artifacts/unified-learning-native-runtime/report.md.

## Implementation update — 2026-09-12 whole-pass orchestration

The explicit whole-pass path now covers discovery, multiple prepared questions, Search, correction
and independent publication within one provider conversation. Four concrete tools separate selection
from on-demand preparation; later questions can see accepted sibling findings. The same per-question
callbacks and repair/admission paths support both single-question and whole-pass execution. Migration
038 adds the durable pass marker; acknowledged results recover independently, while unacknowledged
reasoning remains pending/indeterminate. Provider-free MCP/PostgreSQL tests qualify this implementation.
Step 5 live paired comparison and actual worker/clone qualification, then adoption/cleanup, remain.
No current worker default changed. See artifacts/unified-learning-whole-pass/report.md.

## Execution update — 2026-09-12 Rook contract repair

The paired live experiment exposed shared author-authorization drift, loss of selected historical
versions and unsatisfiable mixed-error repair. These are now repaired with 109 distinct provider-free
regressions and exact saved-transition publication/replay on three fresh clones. The initial proposal's
eight-version description now means the neighborhood budget: selected/challenge versions survive
projection and previously issued versions survive the one Search expansion. Existing basis and
history-count bounds remain. Terminal native rejections use existing receipts without silently
settling required maintenance or uncertain writes. No new schema, migration, worker or default.
See artifacts/unified-learning-rook-repair/report.md. Fresh live Rook/Search-dependent and worker
qualification remain open; the original live failures have not been relabeled or overwritten.

## September 12 — Bounded quotation reassessment follow-up

Implemented one complete resubmission for unrepairable issued-source quotations in the shared native
submission handler. It consumes the existing semantic-correction allowance; exact source, owner,
target and admission checks remain mandatory. Narrow patches still freeze unrelated content.
No standalone contract/schema/default change. Lifecycle and 44-test provider-free proof are recorded
in artifacts/unified-learning-quote-reassessment/report.md; fresh live recovery remains unqualified.

## September 12 — Bounded worker pilot complete

The actual worker lifecycle now has one protected pass seam, standalone by default. A test-only
native adapter completed a Rook backlog pass over 26 real cloned receipts, two autonomous findings,
quote reassessment and lost-worker-ack recovery. Nine worker tests passed; no production adoption.
Downstream QA/correction and explicit selector/consumer cleanup remain required. Detailed lifecycle,
cost, staging and proof boundaries: artifacts/unified-learning-worker-pilot/report.md.

## September 12 — Preparation delivery refinement

Whole-pass preparation returns a full packet only on first use. Repeats are compact; the model can use
read_learning_material for exact issued observed entries or8000-character pages of the current packet.
Search returns changed context and metadata rather than repeated histories. Authoritative context,
one-Search/correction/tool budgets and default selector remain unchanged.99 provider-free tests and a
saved-Rook delivery assay pass; no live-interface quality or latency claim. Historical client truncation
cannot be reconstructed. See artifacts/unified-learning-preparation/report.md and lifecycle.md.

## September 12 — Structured material supersedes packet preparation and pagination

The preceding preparation refinement is historical and failed live qualification. Native tools now
return a typed index/inline target, scoped exact observed or synthesized reads, and same-shape Search
updates. No current packet pagination or question_prompt tool payload remains. Material is delivered
once in structuredContent; one question is settled before preparing the next to avoid combining several
full indexes in one display. This is still one model conversation per pass. See
fyralis-v1-learning-structured-material.md and artifacts/unified-learning-structured-material/report.md
for the failed v1 comparison, v2 coverage/client fixes, v3 wider gate and preserved proof boundaries.
Production selector and standalone cleanup remain separate from this experimental interface repair.
