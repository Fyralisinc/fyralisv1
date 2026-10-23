# Fyralis Learning: incremental synthesis, selective investigation

**Status:** Proposed target architecture and migration design. Not an implementation, live qualification, or claim of a verified optimal architecture.

**Basis:** `fyralis-learning-end-to-end-20261013.md`, especially its v50 operating baseline, information/authority boundaries, actual operating wave, and positive and negative experiments. The v54 six/twenty change is documented as a capacity candidate, not a completed new live wave. Older v46 measurements do not describe the current v50 operating path.

**Source SHA-256:** `25d835700424242f83965197e0e690516ad2702d4f5db5770d5887d45b607b4b`.

## 1. Decision

Reorient Learning from **organizing investigations** to **maintaining and discovering connected understanding**.

Normal work:

> Changed observed State + relevant prior understanding + useful comparison context → a supported change in understanding.

Escalated work:

> A consequential unresolved relationship → targeted acquisition and deeper investigation → an updated account.

Keep the strong researcher, the continuous native session, immutable Evidence, observed-versus-learned distinction, existing State and Inquiry stores, current access checks, and acknowledged idempotent publication.

Do not make every useful update first become a research seed that must complete a separately administered investigation. Do not make every uncertainty become an open inquiry. Do not make every useful inferred conclusion look like a repeated empirical generalization.

These are proposed changes in default behavior and publication expression. They are not assertions that v50 never performs incremental updates: it does, including the funding example. The proposal makes that behavior cheaper and first-class rather than incidental to a full question lifecycle.

## 2. The product objective

Assimilation establishes source-attributed observations, identities, Goals, and their histories. Learning should determine how those observations fit together, including implications not stated explicitly in any single record.

The valuable output is a relationship that changes an explanation, expectation, constraint, applicability judgment, or decision—or a grounded anomaly worth preserving for later exploration.

Examples from the guide:

- Code delivered is not necessarily a deployable integrated system.
- A reported agreement can remove one sequencing premise while leaving capital, pricing, and integration conditions unresolved.
- Blocks continuing to be produced does not establish that withdrawal intents reach the next layer.
- Local test success constrains an earlier pessimistic explanation without proving a wider operating regime safe.

A good result can be a narrow conclusion, an improved inquiry, a rejection of a mistaken premise, or a justified no-change review. It need not be a universal rule, an action item, or a new database row.

### Important distinctions

1. **Governed is not infallible.** An admitted observed State is an attributed interpretation with provenance, not stronger evidence than the source warrants.
2. **Higher-level does not mean broader scope.** A precise, single-episode dependency can be more valuable than a vague cross-company generalization.
3. **Uncertainty is not automatically work.** An unresolved statement and a worthwhile research commitment are different.
4. **Processing is not understanding.** Advancing a cursor acknowledges work coverage, not exhaustive discovery.
5. **Saving is not reuse.** A result must be discoverable with correct scope and support to reduce future work.
6. **Efficiency is longitudinal.** Research plus later correction and reuse is the relevant economic unit, not only the first pass.

## 3. What the source demonstrates

### Current operating path

The guide's completed v50 path uses one continuous conversation, State-first acquisition, prior assessed support, and a focused briefing generated from retrieval intents in the existing selection call. It already has durable pending work, fair maintenance/discovery selection, exact State versions, original-source fallback, Inquiry resumption, and idempotent recovery. [Guide §§2–6]

The four-pass wave processed a 256-transition frontier interval and produced 14 working accounts, ten Inquiry effects and four qualified declines. There were no learned-State publications. This is not evidence of zero useful Learning. The funding account really revised a dated premise. [Guide §§8,12]

### Accounting

Reported wave inputs:

- Fresh input: 625,757 tokens.
- Cached input: 12,731,008 tokens.
- Output: 55,442 tokens, including any reasoning counted in output.
- Native time: 1,995.30 seconds.
- Native tool requests: 159.
- History reads: 54; explicit material reads: 25; original-source page reads: one.

Derived means across the wave, not per-account telemetry:

- Aggregate input per account: approximately 954,055 tokens.
- Native time per account: approximately 142.5 seconds.
- Tool requests per account: approximately 11.36.
- History and material reads together: 49.7% of tool requests, not of model inference time.

The source's frozen 50/5/250 comparison proxy totals 108.80339. This is not a current price or invoice.

### What worked and what did not

- Prior-assessment reuse showed a bounded positive result.
- State-first focused briefing showed a strong combined positive result on one fixed case, then useful autonomous operating behavior without a matched savings estimate.
- Six selected questions in a continuous pass outperformed four-plus-two sessions on one bounded comparison.
- Aggressive compaction reduced active context but increased tools and elapsed time; its full cost was substantially worse than terminal-only accounting suggested.
- Independent per-question research plus integration was not a semantically equivalent cheaper replacement.
- Complete State upfront was not automatically better; which complete records were supplied mattered.
- Compact effect and combined submission experiments did not qualify the whole candidate. A combined path the model did not use cannot receive savings credit.

These results favor reuse of semantic work and preservation of useful continuity. They do not establish a universal optimum. [Guide §13]

## 4. Alternatives considered

| Architecture | Main attraction | Main weakness for Fyralis | Decision |
|---|---|---|---|
| Remove Learning; answer only when asked | No background research cost | Misses unsolicited discoveries; recurring questions may repeat research | Keep as a fair comparator, not the product default |
| Put all inference into Assimilation | One source read; early hypotheses | Enlarges synchronous intake and couples local interpretation to open-ended cross-company research | Share mechanical outputs; do not move deep research into intake |
| Periodically reread everything | Simple global instruction; wide context | Repeated full-corpus cost, scaling, scope/permission and chronology complexity | Small-corpus comparator only |
| Full hierarchy of rolling summaries | Cheap coarse navigation | More lossy representations and maintenance; important exceptions can disappear | No mandatory new hierarchy |
| Global causal graph and automated propagation | Explicit relations; potential reuse | Company mechanisms are uncertain and changing; relationship extraction becomes a new project | Keep ordinary support dependencies and natural-language understanding |
| Independent specialist agents | Parallelism and smaller local context | Cold rereads, integration cost, shared-premise errors; failed current experiments | Not the default; later only for genuinely independent expensive work |
| Fresh context or compaction after every step | Bounds raw active history | Loses cache reuse, adds summarization/reacquisition; no reliability guarantee | Reject as default |
| Continuous state-first incremental synthesis | Reuses intake and earlier interpretation; preserves opportunistic research | Needs explicit delta semantics, selective context, accessible memory | Recommended |

The strongest alternative is a capable direct agent with the same data tools and allowed persistence. Fyralis must beat that baseline through reliability and useful amortized understanding, not by giving the baseline worse access or denying it notes.

## 5. The target algorithm

Conceptually:

```text
1. Claim a bounded set of new observations and existing maintenance obligations.
2. Load the relevant prior account(s), their assessed support, and useful current comparisons.
3. Ask what materially changes in the company's understanding.
4. Record updates that the delivered material already warrants.
5. Investigate only the worthwhile unresolved information needs.
6. Record the resulting scoped account and intended effect.
7. Acknowledge processed work; retain incomplete research and future needs distinctly.
```

One native session can execute several related updates and investigations. Do not restart the model after every tool. Do not make an integration agent rewrite everything at the end.

### Where this changes v50

v50's selected-seed protocol normally requires selection → preparation → research → explanation → effect for each selected question. The new path allows the initial synthesis to provide either:

- a complete supported update;
- a required no-change review;
- a new or resumed investigation with a specific next information need;
- no durable new understanding.

The host creates internal work/receipt identities for complete updates without forcing a ceremonial model-authored research seed and preparation turn first.

A minimal implementation is an extension of the existing selection/action contract, not a separate summarizer or classifier. Mandatory maintenance remains explicit and cannot disappear. Source frontier acknowledgment remains independent of whether every research question is settled.

### An update is allowed only with adequate visible context

A direct update requires complete cited observations, the actual target and version if revising, applicable prior support, and owner authority. If new identity or target resolution exposes unseen context, hydrate it and let the model reconsider before publication.

The host must not silently fill a missing review with `unchanged`, infer meaning from source counts, or publish a target the model did not actually inspect.

## 6. The Assimilation-to-Learning contract

Reuse what Assimilation already knows, without adding another compulsory model call or source summary.

For changed logical State entries, expose:

- exact entry and version identities;
- before and after full admitted text when a revision exists;
- source/report times and any explicitly represented effective scope;
- changed or newly inherited supporting Evidence identities;
- grounded Object/Goal references;
- additions, corrections, supersessions or retractions as recorded effects;
- the admitted origin/standing rather than presenting every observation as independently verified truth.

The host can construct this from accepted effects and version history. If a relevant field does not exist today, do not invent its value.

Do not ask Assimilation to generate a second `Learning summary` of the same source. Do not require it to predict every future insight or assign a score to every possible anomaly.

### Reuse has a precise boundary

Learning may rely on the exact observed statement as an attributed observation. It still reasons about relevance, applicability, contradictions, causality, and relation to other observations.

Escalate to original Evidence for an ambiguous term, missing relationship, suspicious compression, conflicting attribution, quantitative ambiguity, or historical definition needed to distinguish explanations.

A State-only system can be blind to what Assimilation did not retain. Retain limited exploratory access to raw Evidence and cross-subject discovery. This is an exploration policy, not a requirement to reverify every observed statement.

## 7. Prior understanding plus changes, not a reconstruction of the entire topic

For a resumed target, prepare four blocks:

1. **Current account:** full relevant qualified explanation and its current version/status.
2. **Assessed support:** exact prior observation versions required to interpret its premises and boundaries.
3. **New or corrected material:** the complete changed observations and relevant newly found comparisons.
4. **Open questions:** existing next-needed evidence and why it matters, where available.

Do not include all prior Search rationales or obsolete drafts by default. Do not replace source authority with the prior account.

### Funding example

Previous account:

> A firmer Ledger agreement was a stated sequencing condition. BTC settlement float, USDC fronting, lender capital, and yield-product liquidity remain distinct.

New observation:

> A September 16 source reports a signed Bitcoin-backed borrowing deal.

Permitted update:

> The reported agreement changes the earlier signing condition for that arrangement. It does not establish integration delivery, accepted capital, subsidy economics, or that the separate yield product's liquidity need is satisfied.

Potential research:

> Which arrangement did the signed agreement cover, and what capital was actually committed?

The model should not re-investigate all wallet, custody, signing, and liquidation architecture merely to make the first update. It also must not treat matching partner names as proof of matching agreements.

The guide shows useful funding revision already. The performance hypothesis is that a direct supported update route reduces the protocol and reacquisition surrounding such changes. It is not a newly discovered ability of v50. [Guide §8]

## 8. Discovery must remain genuinely open

Incremental does not mean only revise known beliefs. That would preserve existing blind spots.

Keep the existing fair mix of:

- mandatory support maintenance;
- resumption when an existing inquiry can advance;
- fresh subject opportunities and unexplained contrasts;
- bounded exploratory reconsideration of older material.

Do not require immediate Goal impact to admit a worthwhile anomaly. Do not require a model to invent a question for every changed source. A small opportunity can remain in the existing pending work or qualified account without becoming an active research commitment.

### Routing

Use existing support links for exact dependency changes. Use focus Objects, relationships and inquiry questions/next-needed text to nominate potentially affected accounts when a new independent source arrives.

Support invalidation alone is insufficient: a genuinely new counterexample may have no existing edge to the belief it challenges. Conversely, an Object match alone does not require reopening every account on that Object.

Ranking nominates; the model decides relevance. Current permissions, temporal cutoffs and durable fairness remain host responsibilities.

### Coalescing and waiting

Related changes may be collected before research, but preserve all meaningful intermediate transitions—not only the newest value. Waiting to coalesce is a latency cost and belongs in source-to-understanding measurement.

Keep deep research asynchronous to Assimilation. Important maintenance can take priority without blocking capture or ordinary source processing.

## 9. Read what is needed without taking on accidental completion debt

Separate two facts:

- The delivered record or passage is complete and authorized for its declared scope.
- The entire broader source/history has been inspected.

The normal operation should read exact selected State versions or a bounded explicitly scoped history interval. Full Object-history or source-family scans remain possible, but are not the default meaning of opening a record.

### Proposed policy change

Permit an exploratory history read to stop with explicit incomplete coverage. Do not require draining every page merely because the researcher opened the first one.

The account must not claim the unseen scope was fully inspected or conclude absence from incomplete retrieval. Cited State versions must still be complete; relevant source context and qualification must remain accessible.

An explicitly declared exhaustive scan used to justify an exhaustive conclusion retains a full completion obligation. Budget exhaustion leaves that claim unestablished. Outstanding mandatory maintenance cannot be discharged by relabeling it partial research.

This changes the current selected-scope completion policy. It is not an invisible optimization or permission to hide omitted data. Its semantic risk requires a separate gate, including later contradictory pages and attractive early false answers.

### Acquisition breadth

Keep explicit discovery breadth and multiple retrieval questions. Remove Search ordinal as the automatic reason to enlarge the result universe in a candidate. Continuation, new questions, and deliberate expansion have different meanings.

Prior focused/expanded experiments did not qualify. This proposal does not revive their exact configuration as a proven fix. First demonstrate the intended query/scope behavior and counterexample recovery, then measure the adaptive session.

A batch of twenty retrieval intents should have an explicit accounted total result envelope; one tool request is not evidence of small acquisition work. Deduplicate overlapping results before delivery while preserving matched purposes and scope limitations.

## 10. A small model-facing interface

The conceptual interface has three verbs:

### `read`

Get exact already-addressable material: observed versions, current account, selected historical scope, original Evidence, or a candidate's full meaning. Return intact selected records, support references and explicit coverage.

### `search`

Find material answering information needs. Default to admitted State and relevant prior accounts; use original Evidence where requested or necessary. Return useful complete matches within the chosen envelope plus additional candidate references. Do not silently return a larger scope because this is a later Search.

### `record`

Save a qualified account and propose the relevant effect(s), or explicitly checkpoint unfinished work. The host handles reference conversion, current authority, target concurrency, durable acknowledgement and effects.

The internal readers can remain specialized. Renaming nine tools into three alone saves little; the objective is to remove mandatory prepare/readiness/quote-copying/second-output exchanges that deliver no new semantic information.

Some direct reads can execute concurrently when independent. Do not batch away adaptive steps where one answer determines the next question.

## 11. One meaningful account, not several administrative retellings

A compact illustrative proposal:

```json
{
  "target": "issued-existing-account-or-new",
  "expected_version": "issued-version-when-revising",
  "account": "Complete qualified explanation of the current understanding.",
  "basis": ["S41", "S88", "S103"],
  "effect": "update_inquiry",
  "next_needed": "The agreement's scope and the accepted lender-capital terms."
}
```

This is conceptual, not a deployed schema. Real variants require their meaningful owner, case or lifecycle fields.

The host can derive fixed target owner, source metadata, canonical IDs, execution identifiers, previous assessed support and ordinary receipts. The model must select relevant support, new versus prior applicability, semantic target, scope, and warranted effect.

Use operation-specific shapes. An inquiry need not carry a positive-claim template with every grounding flag set false. A no-change review need not reproduce the account. A learned claim still needs whatever substantive warrant its policy requires.

### Exact support without repeated copying

Default to exact State-version handles whose full text was delivered. Where a clause matters, allow the model to select a host-issued passage or identify a short clause, and let the host resolve its exact location.

A real quote proves textual provenance, not entailment. Removing redundant quote copying does not remove the model's responsibility to cite the right observation or the host's responsibility to preserve exact support.

Do not require the entire explanation once in `account`, again in `contribution`, and again in a publication reason. Preserve distinctions that those fields uniquely express; remove repetition rather than all rationale.

### Durable semantics

The combined `record` path must save the account before applying effects. Correctable effect errors leave the semantic work recoverable. Account-only checkpoints remain possible. The final acknowledgment binds exact bytes, source context and intended effect; effects remain idempotent.

No model ceremony should be required merely to recreate an identical account after an alias-only re-read. Genuinely new material or coverage that changes what the account may claim requires reconsideration.

The earlier combined-submit candidate was not a qualified universal win. The direct supported-update path is a broader default-task change; it must be evaluated separately from merely hiding the finish call.

## 12. Separate epistemic status from research-work status

These questions must not be conflated:

1. What can the company currently say with what scope and warrant?
2. What further investigation deserves resources?

Examples:

| Current understanding | Research implication |
|---|---|
| A scoped dependency is adequately supported for this episode | May be useful learned State without further work |
| The likely explanation has two live alternatives | Inquiry only if resolving them is consequential or explanatorily promising |
| A cause is unknown and no useful observation is accessible | Preserve the limit; do not repeatedly research unchanged material by default |
| A useful local question has been answered | Resolve that inquiry without inventing a general law |
| A previous account remains warranted | Record a maintenance result without rewriting it |

Use existing learned State and Inquiries. Do not create a third global semantic-memory store.

A unified reader may project current qualified understanding from those stores and eligible completed accounts in existing journals. Its response must expose origin/status, scope, support and the version that is actually current. A declined account is not promoted to truth by appearing in Search.

Do not index every intermediate rationale as a finding. New accounts that repeat existing meaning should remain ordinary execution history rather than crowding retrieval.

## 13. Rethink the universal positive-publication gate explicitly

The current two-case plus falsification policy is a policy for positive learned claims. It does not mechanically prove independence or entailment. Fourteen useful accounts with no learned-State writes is not itself a defect, but it demonstrates why learned-State count is an inadequate product measure.

Target policy:

- A scoped explanatory inference can be retained with its exact support and explicit limits, even when it concerns one episode.
- A repeated-pattern claim needs genuinely distinct relevant cases and appropriate contrary evidence.
- A causal or universal claim requires evidence appropriate to that strength, not merely two differently encoded observation sets.

For example, a source-reported controller-demand mechanism is not automatically a universal shutdown policy. Nor should it need a fabricated second case to remain usable as a bounded lesson.

This is a separate semantic policy migration, not part of a supposedly lossless prompt optimization. Retain the original gate while the direct-update mechanics are qualified. Evaluate the changed rule separately with false generalizations, one-episode mechanisms, duplicated events, missing source mappings and contradictory later observations.

### Raw-source support

Ultimately, a qualified inferred conclusion should be able to cite either an exact observed-State version or authorized original Evidence at its true origin. A source-only conclusion must remain learned/provisional; do not mint a fake observed-State reference.

The shared support validator must preserve source revisions, access, attribution, owner authority, counterevidence and currentness. If today's writer requires observed support, use the existing provisional account path until an explicit typed-support change is qualified. Do not force a second Assimilation model pass solely to produce a citation-shaped paraphrase.

This proposal changes current support expression. Its implementation may be more substantial than input compaction, so it follows—not precedes—the mechanical fast path.

## 14. Preserve safety without a research bureaucracy

Keep:

- fixed source snapshot and exact observation versions;
- current permissions at reads and publication;
- wrong-kind and unknown-reference rejection;
- explicit origin of observation, source report, inference, Goal and inquiry;
- current target and owner checks;
- exact read coverage where an exhaustive claim depends on it;
- source/target dependency tracking;
- acknowledgment before canonical effects;
- immutable historical outcomes;
- idempotent recovery;
- distinct budget-paused, publication-pending and indeterminate states.

Simplify:

- publication wrappers that restate host metadata;
- mandatory question creation for a directly supported update;
- separate preparation of information already supplied;
- full-scope drainage for ordinary exploratory reading;
- separate definition of equivalent source aliases;
- repeated per-question issuance of already delivered material when permissions are genuinely identical;
- self-generated findings used as new empirical corroboration.

### Cross-topic material

Conversation visibility and citation authority are distinct today. Where two topics really share tenant, principal, snapshot and applicable restrictions, the host may reauthorize and attach an already-complete record to a new result without another model read.

Do not globally collapse differing access scopes or let a remembered handle bypass authorization. Per-result exact basis remains explicit. This is a candidate consolidation of issuance mechanics, not permission for arbitrary cross-topic citations.

### New evidence does not automatically falsify an old claim

A changed supporting version marks affected understanding for review. It may narrow, contradict, supplement, or leave the meaning intact. The model decides which. Current access checks can restrict use independently of semantic falsity.

## 15. Economics: change the work distribution, not just token packaging

Let the cost over a time window be:

```text
frontier interpretation
+ straightforward updates
+ genuinely deep investigations
+ later reuse/correction
+ errors and recovery
+ required storage/validation/transport
```

The goal is to avoid paying deep-investigation overhead for every straightforward update and to avoid paying full rediscovery cost for every later correction.

If most work is genuinely novel difficult investigation, the fast path will help less. If most updates change one premise of an existing account, it can help substantially. The guide does not establish that workload distribution, so no percentage saving is promised.

### Continuous sessions

Keep the current continuous topology as the baseline. Related work may share already delivered material and setup. Six-in-one demonstrated a bounded benefit; do not force six unrelated questions or treat six as an optimum.

### Compaction

The compaction experiment actually reduced active context but increased total work and latency. Do not recommend it again as an untested obvious fix. Default provider behavior remains unless a separate measured policy earns adoption.

### Parallelism

Later parallelism can target demonstrably independent long tasks where latency is worth cold setup and integration. It is not a requirement for this design.

### Computational mining

When a question actually needs counts or comparisons over reliable structured values, deterministic aggregation may be more appropriate than reading hundreds of prose records. This is an optional capability, not a reason to prebuild a global feature warehouse. Do not count strings or documents as independent events without validated semantics.

## 16. Why this might fail

### Direct updates could become shallow

Require the existing target, complete cited observations and relevant known challenges to be present. Test simple-looking changes that actually alter environment, role, agreement scope or timing. Do not create a default `unchanged` for omitted work.

### State could conceal the decisive source relationship

Keep original Evidence and bounded exploratory scans; permit explicit source gaps, source-native links and historical-code questions. Do not let State-based absence prove source absence.

### Incremental routing could preserve existing blind spots

Maintain fresh subject opportunity and exploration outside existing accounts. A new independent contradiction may not touch old support IDs.

### Qualified publication could launder speculation

Keep explicit origin and scope. Provisional content must not become independent evidence for its own promotion. Evaluate unwarranted confidence separately from whether a record passed admission.

### Partial-read permission could hide counterevidence

Track coverage, prohibit unsupported exhaustive claims, test decisive later pages, and retain genuinely mandatory support review. Do not confuse openability with semantic adequacy.

### Account retrieval could increase context rather than reduce work

Return relevant current accounts, not all prior investigations. Measure reacquisition and downstream correction cost; do not infer usefulness from lookup success.

### Fewer tool names could conceal more backend work

Measure actual records, tokens, database work and model continuations. A single Search with twenty subquestions can be expensive.

### The model could spend every saving on more research

Use a documented job budget and observed progress, not only an enormous final timeout. Allow the model to stop with a useful bounded account. Budget stops remain honest interruptions, not proof that only future evidence can help.

## 17. Implementation ownership and removals

These paths come from the guide, not a source-matched patch in this review.

| Existing component | Proposed change | Explicit removal or invariant |
|---|---|---|
| Assimilation effects/State history | Expose exact version deltas and support | No new compulsory Learning-summary inference |
| `learning_worker.py`, pending/work modules | Reuse existing fair scheduling; account for logical job and coalesced versions | No competing scheduler; no lost maintenance |
| `scientific_learning.py` | Accept direct complete updates alongside research requests | No compulsory seed/preparation loop for already-supported updates |
| `learning_material.py` | Relevant prior account + exact changed support; scoped reads | No indiscriminate complete-briefing dump |
| Shared Retrieval and original readers | Explicit scope/continuation, canonical equivalent receipts | Remove Search-ordinal breadth dependency only in isolated candidate |
| `learning_handles.py` | Exact issued refs with host-managed reuse | No fuzzy identity or cross-scope permission bypass |
| `learning_wire.py`, provider tools | Operation-specific `record` contract | Remove duplicated account and irrelevant null/false publication fields |
| `learning_assessment.py` | Later claim-appropriate policy | No silent two-case relaxation in performance-only phase |
| `learning.py`, Inquiry store | Existing writers, expected versions, receipts | No second canonical account store or dual writer |
| Inquiry/account readers | Relevant qualified current-account projection | No journal-only useful account becoming undiscoverable by accident |
| Legacy adapters | Read old receipts; delegate active execution to one implementation | No permanently duplicated research engine |

## 18. Qualification without another indefinite campaign

### Phase A: source-matched contract audit

Use the exact v50 checkout and manifests. Inventory what is already implemented, which candidate branches remain inactive, and the actual protocol shape. Do not port a newer version number wholesale or audit v46 code as v50.

### Phase B: provider-free mechanics

Prove direct update→validation→acknowledgment→effect and required no-change maintenance. Preserve late context, multiple targets, unavailable source, stale target, permission revocation, account-only checkpoint and crash boundaries.

Use an independent small reference model of obligations and effects, not only the same mapper for expected and actual values.

### Phase C: direct-update behavioral comparison

First hold publication policy, retrieval breadth, provider topology, compaction settings and model fixed. Change only the ability to complete a supported update without a research lifecycle.

Include clear premise updates, misleading apparent corrections, new cross-company relationships, and cases that must escalate to original Evidence. Count native use of the fast path. If the model never uses it, there is no credited fast-path saving.

### Phase D: isolate the remaining changes

Evaluate acquisition scope, input/manual reduction, effect compression, partial-read policy and claim policy separately. Do not bundle compaction, source selection, shorter instructions and memory reload again.

### Phase E: longitudinal product comparison

Feed genuine subsequent evidence through ordinary Assimilation. Compare current v50, the qualified candidate, and a capable direct agent with equal source tools and allowed persistence.

Include:

- a new observation that changes one premise, not the whole account;
- an independent counterexample with no old-support edge;
- a first-pass raw-source mechanism missing from State;
- an unknown future outcome that should not become a repetitive task;
- a scoped question that is actually resolved;
- a mistaken learned claim that must be narrowed or retired;
- an unexpected useful connection not named in the prompt.

Evaluate original and updated accounts, not only a final answer cued with the missing mechanism.

### Metrics

Measure full-window priced usage with frozen rates, all-response telemetry where available, failed/housekeeping/compaction usage, native and source-to-understanding latency, added reads, protocol corrections, repeated investigation at unchanged scope, direct-update fraction and later reuse.

Separately grade support, inference strength, consequential distinctions, correct uncertainty, genuine discovery, later correction and usefulness to an informed reader. Account counts and cursor movement are not scores.

A predeclared material improvement target can be selected for the workload. This document does not invent a forecast or retrospectively alter prior failed gates. A few runs screen for defects; they do not establish a rare-error rate.

## 19. The smallest first change

**Allow the current researcher to commit a complete supported update directly from the delivered frontier and prior account, and to request further research only for the part it cannot yet establish.**

This has a clear causal prediction: already-supported premise updates will require fewer question-lifecycle interactions without acquiring less support or losing the option to investigate.

A companion implementation must ensure the latest existing account and relevant target context are really delivered. This is not an extra model call or global summary.

Do not begin with a new multi-agent topology, forced compaction, changing models, or weakening current grounding. Those are separate decisions that currently have weaker evidence than using the observations and understanding already paid for.

## 20. Final principle

> Assimilation gives Learning a maintained description of what the company has observed. Learning should spend its effort on the difference between those observations and the company's current understanding—not repeatedly reconstructing the observations or administering an investigation around every update.

The proposed target is **incremental synthesis with selective deep research**, not shallow summarization, automatic causal inference, or a fixed low-turn agent.

It is supported as a design direction by the guide's reuse/State-first successes. Its new fast path, scope policy and publication changes remain candidates requiring the explicit tests above.
