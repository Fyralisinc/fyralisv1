# Localized capability State: implementation plan

Status: backend implemented on `codex/localized-capability-state`, 2026-09-16, with focused
provider-free qualification. See [implementation and proof](../reports/localized-capability-state-20260916.md).
The user's implementation instruction superseded the proposed parallel work and broad test gate:
work was sequential, reused existing paths, and ran focused checks only. Live semantic qualification,
its provider fail-fast prerequisite, scale measurement and deployment remain unqualified; no paid
campaign or company-database migration was performed.

Reviewed baseline: local `main`, `74d7f813353dd4153ada627fec93d01930f8cdad`. Recheck HEAD, dirty files, composition and contracts when implementation begins. Preserve the existing uncommitted learning records, Goal pilot artifacts, fresh-Neon artifacts and cloud runbook. The downloaded proposal is design input, not an instruction to execute its rollout.

## 1. Result to deliver

Fyralis should answer: **“Which existing subjects have evidence of being able to produce this change, under what conditions, and what currently limits using that ability?”**

The complete first release covers original source ingestion, observed State, learned capability assessment, versioned persistence, authorized discovery, original-Evidence verification, advisory answering, correction, history and replay. It works for an explicitly created Goal as well as a normal question. A UI is not required.

Keep the implementation inside existing Objects, State, Scientific Learning, Retrieval and question answering. Goal Gap remains a diagnostic explanation of the distance to a desired outcome. Capability advisory is a separate ordinary question that may reference that Goal; it does not revise the gap into a plan or grant authority to execute work.

The first release excludes automatic assignment/execution, generated subgoals, outbound messages, a company-wide people-scoring system, a capability graph, a new worker, a new evidence authority, and bulk historical inference. These exclusions are scope decisions, not partially implemented compatibility paths.

## 2. Decisions to freeze before implementation

### Representation and ownership

Use the existing specific State question as identity. For example:

```json
{
  "dimension": "How reliably can Alice deliver SAML integrations for enterprise pilots?",
  "statement": "Alice has repeatedly delivered SAML integrations for established identity providers; evidence is limited for custom-provider migrations.",
  "formation_mode": "synthesized",
  "capability": {
    "strength": "strong",
    "confidence": "medium"
  }
}
```

This is an illustrative projection, not a complete mutation: the real entry still needs its existing owner, identity, exact Evidence/State basis, Learning receipt and version fields.

- Add only `capability: CapabilityAssessment | None`, containing `strength = weak | moderate | strong` and `confidence = low | medium | high`.
- Payload presence is the discriminator. Do not set every entry's `dimension` to `capability`; dimensions identify specific questions and already participate in duplicate checks.
- Do not initially add `change`, `scope`, `owner`, `evidence_summary`, timestamps or provenance inside the payload. The question, statement and existing envelope already express them. A future search projection requires a demonstrated consumer need.
- Preserve scope and necessary conditions in the statement. Ordinals do not replace the explanation, evidence or counterexamples.
- The owner is the existing subject whose contribution supports the claim. Participation, job title and co-mention do not establish capability. Do not infer team capability by summing person ratings, or create relationship Objects just to host ratings.

### Observation and inference have different writers

**Only synthesized State admitted through Scientific Learning receives Fyralis's machine-rated capability assessment in V1.**

Assimilation continues to record attributed claims and observed accomplishments: “Mara says Alice can implement SAML,” or “Alice delivered the integration.” Those remain useful, discoverable, unassessed leads. They do not become a system-assigned rating by attaching `confidence="low"`.

Learning can infer a reusable scoped ability from observations. Preserve its current grounding, falsification, ownership and publication checks: new, retained or strengthened claims require at least two assessed grounding cases, and the assessment requires a real falsification test. Distinct documents or Objects do not automatically mean independent cases. The existing minimum is necessary, not sufficient, for a strong conclusion.

Do not promote an observed entry to synthesized ownership in place. Current Learning rejects an observed predecessor and ordinary Assimilation cannot maintain synthesized State. An attributed claim and an empirical assessment may coexist only when they answer genuinely different questions; cosmetic paraphrases must not evade duplicate admission.

Strength means supported effectiveness/reliability within the stated scope. Confidence means certainty in that assessment given evidence quality, independence, recency and contrary observations. Neither is a numeric probability. Strong/low is possible only for an admitted, narrowly scoped assessment with explicit residual uncertainty; it cannot bypass the grounding gate. A failure does not automatically mean weak, and low confidence does not mean weak.

### Ability and present usability

Keep current assignment, workload, permission, resources and dependencies in their existing State questions. Evaluate them when answering a specific request.

An available calendar slot does not prove ability; an unavailable person does not lose ability. Conversely, loss of an essential team member, process or tool may invalidate a collective capability if it changes the capability's actual conditions. That change needs a supported Learning revision, not a blanket “availability never affects capability” rule.

There is no required numeric rank. Prefer evidence-supported fit to the requested change and explain tradeoffs. Never multiply semantic relevance by arbitrary ordinal encodings. Unknown, omitted and unassessed candidates must not be scored as weak.

## 3. State lifecycle contract

| Transition | Capability behavior | Authority |
|---|---|---|
| ADD | Complete scoped statement and both ordinals; existing support closure and Learning receipt. | Learning. |
| REVISE | Complete replacement statement and assessment. A strength-only or confidence-only change creates a new version. | Learning; same owner, question and writer boundary. |
| KEEP / unchanged | Preserve the entire version. “No change” must include assessment equality. | Existing Learning no-change result; ordinary Assimilation cannot KEEP-review synthesized entries. |
| SUPPORT | Cannot change ratings or statement. New observed support reaches Learning through existing observations and maintenance. | Preserve the current prohibition on ordinary SUPPORT of synthesized State. |
| CLOSE | Existing retracted/no-longer-current dispositions as applicable; preserve the old payload in history and exclude it from active capability discovery. | Learning. |

New ordinary State omits the payload. A capability REVISE must supply the complete non-null assessment; omission must neither erase ratings nor silently copy them onto changed meaning. To withdraw a mistaken capability interpretation, close/retract it through Learning rather than silently converting it into an untyped observation. Closure records retain historical access to the preceding assessment.

Narrowing an answer can remain a revision if the question still means the same thing. A materially different subject or independently variable ability requires a different question. Keep current immutability of owner, formation mode and question on a version chain.

Full replacement support for synthesized revisions remains mandatory. Every assessed observation used to support, qualify or challenge the conclusion remains in the authorized publication closure; retaining a rating must not retain obsolete support by accident.

## 4. Phase 0 — freeze the baseline and remove known proof blockers

1. Record the actual implementation checkout, commit, dirty files, current prompt/wire versions, migration inventory and test database target. Use an isolated implementation worktree if needed; do not mix this work with the existing local/cloud pilots.
2. Read the current Learning and Goal records and verify the selected runtime. Existing independent Learning cadence remains once per five completed batches; do not silently activate the experimental continuous native path.
3. Preserve a small ordinary-State/Goal/QA control through ingestion, actual Search, a new-source correction and replay. Reuse existing qualification infrastructure and scripted model responses.
4. Add a regression for API-created human Evidence first discovered through native Search, then passed through context refresh and State review, plus the stale-draft recovery failure. Confirm the fixes at the selected bytes rather than inheriting historical test counts. Run the actual qualification harness once with scripted responses, including its SQL assertions, checkpoint resume and cumulative accounting.
5. Before paid qualification, make the first classified host-owned missing-metadata failure terminate the native conversation before another model continuation. Returning an MCP error or ordinary rejected submission is insufficient: both previously caused retries. Use a narrow typed fatal failure at the native Search/review boundary; do not treat every ValueError as fatal or make model-correctable output errors non-repairable. Do not redesign the provider stack.

**Gate G0:** the deterministic control passes; host input defects are distinguished from model output defects; databases and receipts are isolated. The prior internal pilot's unfinished live follow-up remains explicitly unqualified until a new run proves it. It does not justify an automatic live rerun now.

## 5. Phase 1 — prove the smallest executable capability core

Do this before a production migration, capability index or background mechanism.

Create one small frozen evaluation fixture with original source records, expected attribution/scope, explicit unknowns and separate evaluator-only expectations. Use existing test/evaluation machinery; do not build a benchmark framework.

Cover these semantic groups:

| Case | Required interpretation |
|---|---|
| Self-report or manager endorsement | Attributed observed lead; no machine-rated ability by assertion alone. |
| Role/title only, or incidental participation | No empirical capability assessment. |
| One successful occurrence, described by several sources | One occurrence; no manufactured independent cases. |
| Repeated successful contributions in distinct cases | Candidate for a scoped Learning assessment, subject to falsification. |
| Mixed successes/failures or a narrow success condition | Qualified scope and justified strength/confidence; no blanket conclusion. |
| Strong evidence for weak performance | Weak strength can have high confidence. |
| Similar work in a different domain | Do not silently transfer scope. |
| Person success versus team success | Attribute the actual supported contribution and owner. |
| Busy person; unavailable resource; loss of a critical team member | Separate temporary usability from a genuine change in collective ability. |
| Hidden, revoked, stale or corrected support | No unauthorized or obsolete claim in the released answer. |
| No result or truncated candidate selection | Unknown/not assessed, not company-wide incapability. |
| A useful candidate absent from initial context | Discover it through the actual runtime search path. |

First run the existing prose-only State path through State discovery, original-Evidence Search and released QA. In a test-only comparison, add the two ordinals and exercise the intended machine consumer: preserving and displaying consistent assessments through revision, discovery and answer context. Measure whether structured values improve that behavior over prose without losing scope or uncertainty.

**Gate G1:** executable, provider-free controls prove attribution, authority and lifecycle expectations; an identified consumer benefits from two stable machine-readable ordinals. If that need is not demonstrated, retain the prose advisory core and defer persistent metadata. Scripted outputs prove mechanics and executable policy, not live-model inference quality; that remains a later gate.

Freeze the small payload, invalid cases, omission semantics and expected outputs at this point. Do not expand the schema during parallel implementation without bringing the change back through this contract gate.

## 6. Phase 2 — extend the contracts and existing Learning writer

After G1, add the payload to the existing State mutation/version model and the specific projections that carry it. Keep the type beside the State contracts unless a concrete import cycle requires a small shared module.

Implement together:

1. Enum and shape validation, `extra="forbid"` behavior consistent with current contracts, synthesized-only admission, and complete-replacement revision rules.
2. Learning output/proposal and strict provider wire schema support. Share the same shape across the supported standalone/native serialization paths; do not activate a new runtime path.
3. Learning trajectory/current-target context propagation so maintenance sees the previous rating and can compare it with new observations. Keep both observed evidence and synthesized conclusions epistemically labeled.
4. Existing Learning meaning assessment, counterexample review, source closure, owner and predecessor checks. No second “capability assessor” model call solely for classification.
5. Equality, no-change, mutation and effect comparisons that include the payload wherever capability-bearing output is admitted. Audit equal-statement shortcuts so a rating-only change cannot disappear.
6. Ordinary Assimilation prompts and review contexts that can read the assessment as Learning-owned orientation while continuing to write only observed State. Reject attempted capability ratings or maintenance from the wrong writer.

Do not add the field to every provider-writable schema indiscriminately. Ordinary reconciliation needs readable context and authority protections; its output must not acquire Learning write authority.

**Gate G2:** focused provider-contract, admission and Learning tests cover positive and rejected mutations, ordinary-State compatibility, no-change equality, rating-only revisions and authority isolation. A model submission that lacks original support cannot make itself valid with plausible ordinals.

## 7. Phase 3 — persist inside existing versioned State

Append one forward migration, using the next available migration identifier at implementation time. Add a nullable typed JSONB payload to `semantic_runs.object_local_state_entry_versions`, with database checks for supported shape/values and formation mode where practical. Reuse the existing active-version projection and transactions.

- Extend the existing insert/hydration, current/history reads, effect construction and Learning publication paths.
- Include present capability metadata in new version/effect/mutation digests and serialized contexts.
- Preserve historical bytes: absent payload must serialize exactly as before wherever old hashes or saved request identity depend on it. SQL NULL must not become a newly emitted JSON `null` in legacy digest inputs.
- Preserve exact retries, predecessor conflict checks, atomic support publication and crash recovery. A transaction must not leave a rated active entry without its complete provenance.
- Add no capability table, duplicated current-capability projection, broad text-classification migration or eager backfill.
- Keep old migrations and receipts immutable. New payload-bearing outputs use new versioned prompt/wire manifests; old saved runs retain their original interpretation.

**Gate G3:** fresh migration and existing-database upgrade tests pass; current/history round trips preserve ratings; pre-feature digest fixtures remain unchanged; rating-only revisions have new digests; exact replay creates no duplicate entry; failures roll back without partial publication.

## 8. Phase 4 — discovery and current-condition assessment

Extend the existing QUESTION initialization and `PostgresObjectLocalStateStore.search` projections. Do not perform an application-level pre-search that injects an untracked candidate summary.

The read sequence is:

1. Authenticate a normal question about a concrete change, optionally selecting an existing Goal through the current request contract.
2. Freeze the existing access scope and retrieval snapshot.
3. Discover specific capability questions and relevant unassessed observations on existing Objects, including candidates not pre-issued in the prompt.
4. Carry exact State entry/version identity, assessment, scope and complete source pointers through authorized context. Include omissions and truncation.
5. Read relevant current State for the candidate's availability, necessary resources, dependencies and authority. Retrieve contrary or limiting observations when relevant.
6. Use actual Search over original Evidence to verify the proposed contribution and support the released factual claims.

Use existing relevance selection first. Avoid multiplying relevance, strength and confidence into a fabricated utility number. A candidate may be a strong scoped fit but currently blocked; a reported lead may merit investigation without receiving a numeric score.

Do not present Learned State itself as an original citation. Carry the Learning/support closure into answer release; factual support resolves through original Evidence, and the text identifies the ability judgment as an inference with its limits. Confidence metadata is part of that derived judgment, not an independently observed fact.

**Gate G4:** real discovery finds the withheld candidate; irrelevant/role-only and unauthorized candidates do not become established abilities; all input dependencies are tracked; truncation and absent information survive into the answer. No-match and unavailable-top-results cases remain unknown rather than “no one can do this.”

## 9. Phase 5 — usable advisory through existing QA

Use `QuestionAnsweringService.ask_with_receipt` and the existing `GroundedAnswer` segments, citations and coverage. That application service is the V1 backend interface; the current Goal HTTP host mounts Goal routes, not a general ask endpoint. A future UI can invoke the service through its authenticated backend. If a standalone HTTP advisory endpoint becomes a delivery requirement, add only a thin adapter with server-owned principal and inference-spending authorization; it delegates to the same service and gets no separate ranking or persistence logic. Do not count an in-process service proof as an HTTP endpoint proof.

A useful answer should distinguish:

- **Assessed capability:** subject, relevant change/scope, strength/confidence, supporting and limiting observations.
- **Unassessed lead:** attributed claim or accomplishment worth inspecting, visibly separated from a learned rating.
- **Current usability:** usable under the checked conditions, blocked by a specific cited condition, unknown, or not assessed.
- **Coverage:** the evidence horizon, unresolved prerequisites and candidate/search omissions that limit the conclusion.

These are answer semantics, not new State status enums or a new durable advisory object. Avoid a second output schema until a concrete UI/API consumer needs machine-readable candidate lists.

For a selected Goal, the advisory may answer “Who might help close the integration gap?” using its exact desired outcome and authorized context. The existing diagnostic Goal-gap question continues to prohibit action recommendations and intent changes. Do not write the candidate list/ranking into the gap or create automatic work from it.

Read-time missing information can trigger normal bounded Evidence Search. It must not secretly start capability inference, write State or schedule a new worker. New source material follows ordinary ingestion; reusable conclusions arrive through the existing independently scheduled or explicitly invoked Learning path. Existing factual inquiry replies remain normal Evidence, not direct capability-rating writes.

Audit saved-answer reauthorization and freshness separately. Reauthorization must cover every model-visible dependency, including uncited State and its transitive original support. A historical receipt remains a historical assessment; a new request for current ability uses a new question run ID and the current State/Goal snapshot. Exact historical replay uses the saved snapshot and Goal publication pin; changed unpinned inputs under an old run ID remain a conflict. Do not add an automatically refreshed advisory cache in V1.

**Gate G5:** authenticated advisory works with an externally created Goal and through ordinary QA; it cites actual Evidence, distinguishes availability from ability, respects exact Goal selection and releases no hidden support. No Goal mutation, State write, task creation or outbound action occurs during advisory answering.

## 10. Phase 6 — prove the complete correction and recovery story

Build one representative provider-free integration scenario using the real composition root and an isolated PostgreSQL database:

1. An authenticated caller creates an explicit Goal using the existing declaration API; retain its original human Evidence and exact Goal version.
2. Ingest source-native records for independent successful contributions, one misleading role/participation lead, a scoped limitation and a current availability constraint. Start without manually pre-binding the interesting candidate in the QA context.
3. Run normal discovery/binding and observed State admission. Exercise the existing five-completed-batch Learning schedule with meaningful batches, not fabricated duplicate cases to reach a counter.
4. Let the existing Learning path search actual source material, assess independent cases and a falsification test, and publish the capability through the real writer.
5. Ask the Goal-linked advisory. Require actual State discovery plus Evidence Search, and verify that the capable-but-busy subject remains capable but is currently blocked or uncertain.
6. Ingest a new observation that changes availability only. A fresh advisory changes usability without rewriting capability strength by default.
7. Ingest a genuine counterexample or changed essential condition; run existing Learning maintenance. Verify narrowed scope, revised ratings or justified closure, including a rating-only revision case.
8. Correct original source material and separately revoke access to material seen by the prior answer. Assert stale/historical labeling and refusal of unauthorized cached release, including uncited dependencies.
9. Restart after a checkpoint and repeat exact requests. Verify no duplicate State versions, no duplicate Goal, deterministic replay and no provider calls where replay already has a complete result.
10. Inject the previously observed host-metadata fault. Verify early classified failure, retained failure evidence and safe recovery without model-repair churn.

**Gate G6:** all required transitions pass in the real non-model system; source discovery, actual Search, Learning admission, publication, answer release, correction and replay are exercised. A fixture with pre-resolved bindings, injected candidate context or zero Search is only a component/partial proof.

Run focused checks at changed boundaries. Under the user's 2026-09-16 implementation instruction,
do not run the proposed broad `make check`/full suite merely as a checklist. Report the exact
focused selection, static checks and untested boundaries. No earlier suite count qualifies this
candidate.

## 11. Phase 7 — bounded live qualification and measured scale

### Live semantic quality

Provider-free success is not evidence that the selected model infers capability accurately. Prepare a separate finite live campaign only after G0–G6.

- Freeze the candidate commit, prompt/wire versions, fixture hashes, model configuration and assertions before running.
- Write a concrete call schedule, enforceable physical-call/tool/time limits, and a token soft allowance with disclosed possible overshoot. Use deterministic traces to validate the schedule and accounting, not to predict native token consumption. Document any available hard spending control and obtain authorization for that specific campaign; this planning step supplies none.
- Start with a small semantic canary on the risky boundaries: claim versus demonstrated ability, independent cases, scope, contrary evidence and availability. Progress to the source-to-correction scenario only if it passes.
- Checkpoint ingestion, Learning, advisory and correction. Reuse completed deterministic work and exact replay after a failure; do not restart a campaign merely because a harness assertion was wrong.
- Maintain cumulative accounting across checkpoint resumes and continuations; stop starting new calls when an allowance is exhausted. Track physical processes, native tool failures, repairs, cached/uncached input and output separately, including failed calls. Native tool calls are not internal model-request counts; current receipts do not establish the latter. Report unavailable currency charges as unavailable rather than inventing a price.
- A token allowance checked only between physical processes is a soft target, not a hard cap. Enforce hard limits only where the chosen transport actually supports them; do not promise an intra-process token cap based on end-of-turn accounting.
- Stop on a host/harness defect, a violated authority/citation invariant or repeated identical non-repairable failure. Preserve the bundle, repair the smallest cause, re-run provider-free proof, then decide whether the remaining authorized campaign can resume.

**Gate G7:** the frozen model passes the bounded semantic and full source-to-recovery cases, with an immutable report of quality, reliability and cost. A failure remains a failure even if a later version repairs it. This gate establishes bounded qualification, not production operation.

### Scale and historical coverage

Begin with current bounds: QUESTION State discovery permits up to 128 Objects, 256 entries and 100,000 characters; optional vector discovery uses an exact authorized candidate scan capped at 4,096. These are observed implementation limits, not new service-level promises.

Measure representative tenant sizes up to those bounds and an over-limit case: database work, selected entries, truncation, latency, payload bytes, Search calls and model tokens. Include many entries on one Object and restricted candidates. Verify that capability metadata does not trigger unbounded history hydration or a full scan per candidate.

If the actual required workload exceeds the bound or measured latency target, document the failed gate and add the smallest authorized current-State candidate index/projection. It remains disposable derived discovery data keyed to exact State versions and access scope; it cannot become a second capability authority. Check authorization before release and avoid leaking hidden existence/counts. Do not implement this speculative index in the initial core.

Historical State remains readable without ratings. Initially, relevant existing histories enter the normal bounded Learning frontier/seed path when explicitly selected; no strings-to-ratings migration or query-side automatic backfill. Wider historical coverage is a separately measured, checkpointed workload with its own spending limit.

## 12. File map and parallel work

Inspect all producers and consumers before editing; these are verified starting locations, not a claim that every file must change:

| Boundary | Primary locations |
|---|---|
| State contracts, digests, SQL and hydration | `src/fyralis/semantic_loop/object_states.py`; a new `migrations/semantic_runs/` migration. |
| Learning input, assessment, output and publication | `semantic_loop/learning.py`, `learning_assessment.py`, `scientific_learning.py`, supported Learning runtime/pending paths. |
| Provider schemas and rendered contexts | `providers/learning_wire.py`, `learning_material.py`, `learning_handles.py`; State catalog/review projections. |
| Ordinary-writer isolation and equality | `semantic_loop/admission.py`, `question_review.py`, `belief_reconciliation.py`, `tools.py`. |
| State discovery and prompt input | `semantic_loop/state_discovery.py`, `object_states.py`, `runtime.py`. |
| Answer input closure and release | `src/fyralis/answering/service.py` and existing request/release contracts. |
| Composition and existing cadence | `src/fyralis/app/compose.py`, `learning_worker.py`; no capability worker. |
| Goal boundaries | `src/fyralis/app/goal_gaps.py`, Goal declarations and question selection; keep diagnostic behavior. |
| Known host-failure boundary | `src/fyralis/providers/codex_search_mcp.py` and focused native-tool tests. |
| Public snapshots and installed surface | `scripts/check_contract_snapshot.py`, exported contracts, package checks, CLI/API serializers. |
| Proof | Existing `tests/semantic_loop/`, `tests/providers/`, `tests/answering/`, `tests/app/`; one bounded capability fixture/qualification entry point using current infrastructure. |

The user explicitly required sequential implementation without agents. One owner performs
contract/storage changes, Learning propagation, provider/discovery views and integration in order.
No delegation or parallel agent work is part of the approved execution.

Dependency order remains: executable contract → Learning/State persistence → discovery/QA →
focused source-to-correction proof. Larger semantic/scale campaigns remain separately bounded.

## 13. Lifecycle, cleanup and release accounting

| Category | Add/modify | Supersede/remove now | Preserve / explicit later work |
|---|---|---|---|
| Runtime | Existing State/Learning/QA projections and admission; narrow known host-error repair. | Any prototype-only duplicate classifier, search path or ratings side store before integration. | Goal diagnostic logic, original Evidence authority, existing workers/cadence. |
| Contracts | Optional two-ordinal State payload and necessary Learning wire version. | Current active schema/prompt snapshots superseded by one coherent new version. | Historical saved request/receipt interpretation; no old active writer alongside the new one. |
| Storage | One nullable column on immutable entry versions after G1. | No historical migrations deleted; no blanket destructive rollback. | Existing support/history/current pointers and old no-payload rows. |
| Discovery | Typed context propagation and measured bounded search. | No duplicate capability catalog or untracked pre-search summary. | An additional index only after a named workload/latency failure. |
| Configuration | No new capability flag by default; versioned normal invocation selection. | Test-only prototype selection removed from production imports. | If a deployment genuinely requires a temporary switch, name its owner and exact removal gate before adding it. |
| Tests/scripts | Extend existing suites, one focused fixture and reusable qualification entry point. | Temporary throwaway harness paths once their scenarios are incorporated. | Historical tests, prior failures and immutable receipts. |
| Artifacts | New versioned manifests, results and failed-run bundles. | No rewriting old qualification verdicts. | Prior Goal and Neon artifacts; report which candidate each result covers. |
| Documentation | This plan; implementation-time current position, dated journey, material decisions, meaningful lessons and explicit deferred items. | Active prose that wrongly implies generic capability dimensions, assimilation-owned ratings or automatic action authority. | Historical design prose labeled as historical; no empty checklist edits. |

Before implementation closeout, search the entire repository for every producer/consumer of the changed contracts: persistence readers/writers, Learning paths, native/staged/final provider output, review/amendment, workflow change routing, cached reads, CLI/API views, evaluation adapters, public snapshots and package exports. Specifically test that rating-only changes have normal version/change delivery semantics; no consumer may silently drop metadata and treat the versions as equal.

No broad runtime fallback is planned. Reverting presentation/selection does not justify reverting the database schema or deleting rated history. If a temporary compatibility path becomes necessary, record its implementation owner, exact retained behavior, proof required for removal and cleanup gate in the plan and `docs/learnings/todo.md` before shipping it.

At closeout, update `docs/learnings/current.md` and append `journey.md`; record the observed/synthesized and advisory/diagnostic choices in `decisions.md`; update `learnings.md` only for reusable findings; record explicitly deferred scope in `todo.md`. Report removals separately from preserved history and deferred work. Plan creation alone does not modify those records.

## 14. Completion criteria

The backend implementation is complete when one existing subject's scoped ability can be learned from actual admitted observations, persisted and discovered with original support, used in an authorized Goal-linked advisory, revised or withdrawn after new evidence, and recovered/replayed without duplicate writes or stale unauthorized release. Ordinary State/Goal behavior remains compatible, and the contract scan plus required repository checks pass.

Report four independent outcomes: **component checks**, **provider-free source-to-recovery integration**, **bounded live-model semantic qualification**, and **deployment/production operation**. Passing one does not imply the others. The initial delivery can be code-complete with live qualification pending; it must say so explicitly rather than labeling scripted outputs as model proof.

The first implementation milestone is deliberately small: a frozen source fixture demonstrating observed claims, a justified learned capability, a currently blocked capable subject, an authorized advisory and a correction. Only after that executable core works should persistence, wider discovery or operational rollout expand.
