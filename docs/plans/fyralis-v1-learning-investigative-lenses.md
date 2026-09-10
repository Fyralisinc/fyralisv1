# Action plan: investigative lenses for autonomous Learning

Date: September 9, 2026  
Status: Eight-call discovery screen completed; candidate not adopted. Exact v22 baseline restored.

## 1. Goal

Help Learning consistently discover useful, supported understanding of the company: its people,
projects, dependencies, decisions and recurring problems. Give it a small set of investigative
lenses to guide attention while preserving its ability to discover unexpected patterns.

Success means better insight quality and less wasted investigation within the same model-call
budget. More hypotheses, longer answers or more persisted beliefs alone do not establish success.

The core reasoning sequence remains:

> Inspect concrete observations → identify a useful connection → retrieve relevant cases and
> exceptions → derive a properly scoped conclusion → persist it or identify a consequential unknown.

## 2. Relationship to the existing Learning repair

The main task is already working on evidence-first discovery/testing and failed-investigation
recovery in the separate `fyralis-main-optional-keep` checkout. Its discovery prompt, inspected
read-only while preparing this plan, already directs the model toward answerable relationships
and away from unsupported population-wide claims.

Do not duplicate or overwrite that work. Before implementing this plan:

1. Coordinate with the task owning the Learning repair and identify its completed baseline.
2. Verify the exact checkout, commit, working diff, prompt version and proof status.
3. Preserve that baseline and its receipts.
4. Apply the lens guide as a separately reviewable change on top of it.

The comparison must isolate the effect of lenses: evidence-first Learning without the guide versus
the same system with the guide. Comparing against the older hypothesis-first system would confound
the two changes.

Relevant historical evidence:

- [Rook semantic evaluation](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/review.md)
- [Learning focus and failure analysis](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/learning-focus.md)
- [Existing background Learning plan](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/plans/fyralis-v1-background-learning.md)

These are provenance references, not evidence that the pending implementation is complete.

## 3. The initial lenses

| Lens | Useful questions | Required caution |
| --- | --- | --- |
| People and expertise | Who contributes which knowledge? How are their responsibilities and contributions changing? | Title, visibility and message volume do not establish expertise or performance. |
| Dependencies and bottlenecks | What repeatedly waits on a person, team, decision or external party? Is another path available? | A shared contributor is not automatically a bottleneck. Look for actual waiting, consequences and substitutes. |
| Coordination and handoffs | Where is context lost? What lets work move successfully between participants? | Distinguish a runnable test from a successful test, and receiving responsibility from being mentioned. |
| Project evolution | How have scope, goals, ownership and assumptions changed? What explains the changes? | Preserve earlier intent, effective dates and uncertainty; do not replace history with the final status. |
| Decisions and tradeoffs | Why was an approach chosen? What constraint shaped it? Does that constraint still hold? | Recover the decision's own rationale rather than substituting plausible neighboring facts. |
| Commitments and outcomes | What was promised, what happened, and what explains the difference? | Separate proposals, accepted commitments, delivery, operational readiness and customer acceptance. |
| Recurring problems and effective practices | What recurs? Which responses helped, under what conditions and with which exceptions? | Repeated descriptions of one occurrence are not repeated cases. Association does not establish causality. |
| Risks and unresolved questions | Which consequential uncertainties persist? What new information changes them? | Do not reopen a question merely because its topic appears again. |
| Cross-project connections | Which knowledge, technology, constraint or customer need connects separate workstreams? | A shared name or source is insufficient; explain the actual relationship. |
| Conflicting understanding | Where do accounts disagree? Is it a real disagreement, stale information or different scope? | Check chronology and context before declaring a contradiction or attributing a motive. |

Always allow another consequential pattern outside these lenses. The list is an attention guide,
not an exhaustive ontology, mandatory checklist or catalog of State-entry types.

## 4. Phase A — add the smallest prompt change

Add one compact guide to the existing discovery prompt. Suggested instruction:

> Examine the changed observations using whichever lenses are relevant: people and expertise;
> dependencies and bottlenecks; coordination and handoffs; project evolution; decisions and
> tradeoffs; commitments and outcomes; recurring problems and effective practices; risks and
> unresolved questions; cross-project connections; conflicting understanding. Other consequential
> patterns are welcome. Select only the few questions justified by these observations. Do not
> generate one question per lens. Prefer questions that can add supported understanding from the
> available history. In why_useful, explain the concrete connection and the uncertainty or decision
> it could clarify. Skip copied status, unchanged gaps and cosmetic reformulations.

Implementation rules:

- Keep one discovery call and the existing seed limit. Lens count does not increase the call budget.
- Preserve priority for material challenges to existing beliefs and justified inquiry resumptions.
- Reuse `hypothesis`, `why_useful`, source State references and focus Objects. No new response field
  or persisted lens label is necessary.
- Keep the guide generic. Do not embed Rook names, expected answers or fixture-specific examples.
- Use the existing testing, Search, assessment and State-writing paths. Do not create separate
  employee, project or bottleneck engines.
- Bump prompt identity and verify all actual provider/composition consumers use the new renderer.
- Initially leave admission rules, Search budgets, cadence and model settings unchanged.

**Deliverable:** a small prompt diff with an explicit consumer inventory. The output remains a
normal Learning question and supported conclusion or investigation, not a category report.

## 5. Phase B — freeze a paired evaluation

Prepare four bounded input packets before viewing candidate outputs:

1. **Employee trajectory:** contributions and handoffs across projects, including technical help
   that did not transfer ownership. Ask whether Learning discovers useful relationships without
   inferring productivity, motives or bottlenecks from visibility alone.
2. **Cross-project acceptance:** incomplete handoffs, successful corrections, genuine quota/code
   failures with complete inputs, and a change with no replay surface.
3. **Sparse and repetitive evidence:** a single successful occurrence described in multiple
   sources, an already represented fact and a related update that does not answer an open inquiry.
4. **Held-out company slice:** material not used to tune the guide, including useful connections
   outside the most prominent project and at least one pattern not neatly named by a lens.

Use source-derived State and histories. Label any separately constructed control fixtures as such;
they must not be presented as the live Rook run. Keep expected findings and scoring material out of
model inputs and searchable resources. Reference answers are not mandatory phrases or a closed list
of acceptable insights.

For each packet, compare:

| Arm | Behavior |
| --- | --- |
| Baseline | Completed evidence-first Learning repair, without investigative lenses |
| Candidate | Identical runtime and inputs, with the lens guide |

Freeze model, reasoning effort, input bytes, access/time cutoffs, seed selection order, Search
limits and provider-call allowance. Alternate which arm runs first. Give each arm independent
state so neither can see the other's discoveries or writes.

Suggested first-pass bound: four packets × two arms, one discovery call per packet/arm, and test
the first two emitted seeds in their original order. With two logical hypothesis calls per seed,
this is at most 40 logical calls. Record a separate physical-call cap of 48; timeout retries count
against it and must preserve the exact request. This is a planned ceiling, not authorization to
spend calls as part of saving this document.

This deliberately bounded assay does not test execution of every possible four-seed discovery.
If the guide passes, a later small integration check exercises the unchanged production seed cap.
Because a single comparison is noisy, repeat selected pairs before adopting a close result.

## 6. Phase C — judge quality and efficiency separately

Review outputs without arm labels where practical. For each distinct proposed insight, assess:

| Dimension | Review question |
| --- | --- |
| Support | Do the actual source-derived observations establish the claim? |
| Added understanding | Does it connect facts or explain something beyond existing State? |
| Usefulness | Would it help someone understand a responsibility, dependency, decision or unresolved issue? |
| Scope and exceptions | Does it preserve dates, participants, qualifications and contrary cases? |
| Investigation quality | If unresolved, is the missing observation specific and consequential? Is resumption justified by new information? |

Use 0 = absent/wrong, 1 = incomplete, 2 = adequate for applicable dimensions. Publish examples and
dimension-level results; do not hide a serious unsupported claim in an aggregate average.

Also report:

- distinct useful supported insights per ten physical model calls;
- redundant questions and unchanged-gap resumptions;
- appropriately declined claims and well-founded investigations;
- omissions of smaller workstreams or quieter employees where the packet contains relevant data;
- total calls, tokens, elapsed time, Search use and repair/retry counts;
- factual repetition mislabeled as learning;
- lens fixation: missed useful findings outside the named categories.

Do not require a learned write in every packet. The sparse-evidence control may appropriately
produce no candidate. Keep proposal quality separate from successful trusted admission and
persistence: a convincing sentence is not an admitted, durable learned result.

**Adoption gate:** the candidate shows a repeatable improvement in useful grounded discoveries or
reduction in wasted investigations within the same budget, preserves important qualifications and
does not introduce critical unsupported employee judgments, causal claims, access leaks or temporal
errors. A tie, highly variable result or improvement limited to a tuned Rook example is inconclusive.

If grounded conclusions are blocked by admission, preserve the exact rejected packet and diagnose
that separately. Do not loosen validation merely to improve the candidate's write count.

## 7. Phase D — verify persistence and answer use

After the semantic gate passes, run a small isolated integration check through the real Learning
worker and State writer. Use a clone or disposable fixture; preserve original Rook databases.

Verify that:

1. A supported insight is written under an appropriate existing Object and a stable question.
2. Replay does not repeat provider calls or create duplicate beliefs.
3. Relevant later observations challenge or revise that insight appropriately.
4. Merely related updates do not trigger repeated unresolved investigations.
5. A question-answering turn can retrieve and use the result with its qualifications and eligible
   original support; do not pre-inject the expected conclusion into that turn.
6. Failed-job recovery and in-flight/journaled-write protections from the baseline remain intact.

An answer may reach a correct conclusion from other Evidence without using the learned result.
Record that distinction rather than claiming that Learning improved the answer automatically.

## 8. Lifecycle and scope inventory

| Category | Planned treatment |
| --- | --- |
| Runtime | Modify discovery guidance only for the first experiment; reuse the existing test/Search/write pipeline. |
| Contracts | Keep the existing fields and types; update prompt identity and applicable snapshots. |
| Schemas and migrations | No changes. |
| Configuration | Keep model, cadence, limits and Search settings unchanged. No permanent feature flag. |
| Tests | Add meaningful discovery/semantic controls; run applicable existing worker, admission, replay and inquiry tests. Avoid tests that only assert prompt wording. |
| Evaluation artifacts | Add immutable packet hashes, requests, outputs, receipts and separate reviewer adjudications. Preserve failed and baseline results. |
| Superseded behavior | If adopted, replace the no-lens discovery renderer in the active path; retain baseline bytes only as historical evaluation evidence. |
| Preserved behavior | Evidence-first reasoning, source grounding, scoped conclusions, unknowns, independent worker cadence, publication safety and identity boundaries. |
| Temporary paths | Any A/B renderer belongs to the evaluation harness only. The implementer removes active experimental routing after adoption or rejection; saved artifacts remain. |
| Documentation | At implementation closeout update journey, record material decisions and reusable lessons, and record only explicitly agreed deferrals in todo. |

Not included in this change: a new graph database, persisted interaction/episode identities, a
universal employee score, new object categories, raw-Evidence embedding, additional agents, a new
background subsystem, or a larger full-company ingestion run.

## 9. Execution order

1. Finish and freeze the owning task's evidence-first Learning baseline.
2. Add the compact lens guide as a separate diff.
3. Freeze the four comparison packets and evaluation criteria.
4. Run the bounded A/B comparison and inspect both successes and misses.
5. Repeat ambiguous results; keep the baseline if benefit is not established.
6. If the semantic gate passes, prove writing, replay, later correction and answer use in isolation.
7. Adopt one active renderer and document exactly what is implemented, tested and still unproven.

Saving this plan modifies only this Markdown file. It does not modify the main task's runtime,
branch, tests, databases, approvals or active work.

## 2026-09-09 — Authorized execution refinements

Baseline is completed v22, not the prior hypothesis-first system. Frozen bytes, whole working diff,
packet hashes, lifecycle/consumer inventories and rubric are in artifacts/evaluation/learning-lenses-v1.
The optional guide adds a connection beyond one State entry requirement and explicitly protects
quieter work from visibility-based inference. No schema or admission changes.

Start with eight discovery calls before matched testing. Two packets use unchanged Rook State;
two use clearly labeled verbatim public-source projections from the existing changing-company-v2
synthetic fixture. These controls do not claim live assimilated State or external-company validation.
The mixed packet includes 19 Harbor entries alongside people, Anchor and Quarry. Evaluate unexpected
connections rather than demanding a pattern outside an effectively exhaustive lens taxonomy.
Freeze before outputs; no prompt tuning during the screen. Cap discovery at ten physical calls
including timeout retries. A tie/worse result retains the baseline without spending the downstream
budget. A promising screen still requires matched testing and later persistence/QA proof.

## Execution result

No clear incremental benefit in this bounded screen. Preserve v22; candidate patch and all eight
physical receipts remain in artifacts/evaluation/learning-lenses-v1. No hypothesis tests, Search,
persistence or QA ran. See report.md and adjudication-v1.json there for examples and limitations.
