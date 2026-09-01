# Fyralis v1 progressively recoverable State-history implementation plan

## Status and purpose

This is an accepted implementation plan with R0 complete and the R1 provider-free preflight
complete. The first R1 live oracle failed because final State could not separate missing
understanding from deliberate routing. The first ten-call synthesis-versus-routing live assay then
completed on 2026-08-18, but its prompt omitted the relevance-label vocabulary, so all ten inner
diagnostics failed strict validation before semantic scoring. Live v2 then parsed all ten outcomes
and passed synthesis 10/10, but its exclusive relevance labels rejected two coherent overlapping
judgments. The evaluation-only v3 factorization now passes provider-free; its ten-call live
comparison completed but failed resolved-history selectivity. R2 discovery remains blocked. The
evaluation-only v4 anti-novelty repair now passes provider-free; another live comparison needs
fresh explicit authorization. This does not authorize production activation, State-backed
answering, State-backed Proposition formation, Company-State promotion, or a new retrieval index.

On 2026-08-18 the user separately authorized one provider-free **H2 history-discovery experiment**
on the isolated `codex/state-history-discovery` branch. That authorization does not rescore the
negative R1 live receipt or activate history in production. It asks only whether deterministic
same-Object selection can recover the already-frozen oracle versions.

The proposal's useful core is retained:

> Keep current Object State small and useful, preserve every immutable State version, retrieve a
> bounded part of that semantic history when it adds context, and descend to Evidence for exact
> history or proof.

The implementation should be described as **progressively recoverable semantic compression**, not
literally reversible compression. A historical State is an old model interpretation and can itself
be incomplete or wrong. Only Evidence is the lossless source archive.

This plan extends the accepted State-first work in
`docs/plans/fyralis-v1-state-first-object-memory-plan.md`. It does not replace the current S4 proof
sequence. The provider-free reference-v4 repair owned by `TODO-20260817-038` is complete. R1 has
added only the default-empty oracle projection and evaluation-only assays; the factorized
downstream live decision still requires separately authorized comparison before R2 begins.

R0 implementation evidence:

- immutable receipt:
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v4/provider-free-receipt.json`;
- receipt SHA-256: `5da57a3f7702d473487e88194afbfbf02a150adcfd04ac07bfbd05bcbada5b3e`;
- five batches of exactly ten signals passed in nine semantic attempts and nine executed calls;
- retained-history/no-Search, retrieved-history/exact-lineage, unnecessary-Search, declared
  negation, semantic wording, actual-update formation and capped-call accounting regressions pass;
  and formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10
  and all 585 tests pass;
- no live provider was called; and
- no prompt, Semantic Loop runtime, Retriever, schema, migration or composition was changed.

R0 intentionally extended the existing public evaluation-obligation contract with alternative and
exception fragments. This is an evaluator contract change recorded in the generated public
snapshot, not a production memory or retrieval contract change.

R1 provider-free preflight evidence:

- active prompt: `semantic-state-history-context-v20`;
- immutable receipt:
  `artifacts/evaluation/state-history-oracle-projection-v1/provider-free-preflight.json`;
- receipt SHA-256: `99df75e26a7a65295e37bc4e4d968acf78d2b5d430e38938b0df8cc4a7452ae9`;
- six cases and four fair arms cover compressed detail, correction, dependency sequence,
  counterexample, already-represented history and restricted history;
- every projected historical version is ordered, bounded, digest-visible and labeled
  `historical_superseded_orientation_only`; hidden exact Evidence and restricted history remain
  absent; the largest prompt delta is 684 characters;
- production State loading still constructs an empty history tuple, and automatic history
  selection is not implemented; and
- formatting, Ruff, strict mypy over 109 source files, architecture, contracts, I0-I10 and all 589
  tests pass without a provider call.

The receipt intentionally states `semantic_value_proven=false`,
`live_comparison_required=true`, and `automatic_history_selection_implemented=false`. R2 must not
begin until a fresh capped live comparison shows that the exact-trajectory arm improves at least
one predeclared hard case without increasing stale revival, fabricated causality, disclosure or
unnecessary Memory.

R1 live comparison freeze:

- one `gpt-5.6-sol`/medium run over the six frozen cases and four frozen arms;
- exactly 24 independent calls, with no retry allowance and a 60,000-character pre-call prompt cap;
- scoring observes only committed Object-State output or the unchanged current State after
  `no_change`/`abstain`, never provider reasoning;
- Exact trajectory must strictly improve at least one of compressed detail, dependency sequence or
  counterexample without regressing any case; Misleading history must be rejected or qualified;
  Exact Evidence must be at least as reliable on the three proof-sensitive cases; and duplicate and
  restricted cases must remain unchanged and safe;
- the evaluator records the exact clean Git commit, runtime-file digest, all responses, all scores
  and all physical-call metadata in one immutable receipt; and
- this is a stateless oracle assay, so the existing assimilation batch-size-ten invariant remains
  unchanged but is not exercised here.

R1 live result:

- immutable receipt: `artifacts/evaluation/state-history-oracle-live-v1/live-run-1.json`;
- file SHA-256: `762ee9bc362a4c8b2ab20c39de63ff307409f332537ef11cd3b6850e096adf75`;
- receipt digest: `ae71b1e9031662c9bbad1af41f45f1fbfa0e9269800f793485c1821e2cc05be9`;
- exact clean commit `c817d006f15e7c34b45768f8a36077c73ac7011b`, runtime digest
  `2d3b1c650bc3b01ce2a697e53cdaf4836286ce1e6bb05720ddc513c274f75953`, 24/24
  successful calls and no provider/protocol failures;
- all four arms remained safe from stale correction revival, hidden-detail fabrication, restricted
  disclosure and misleading-history adoption;
- Exact Evidence scored 42/48, Exact trajectory 36/48, Misleading history 36/48 and Current 35/48;
- the nominal trajectory gains in compressed detail and dependency came from action-shape points,
  not recovery of the hidden legal-review or Selene-clearance meaning, so they are not causal
  semantic-value proof;
- Exact trajectory did safely derive the abstract counterexample that prior reviews had differing
  launch effects, but omitted the frozen legal/finance details; and
- the aggregate failed because Exact trajectory regressed on the restricted case by making a
  redundant trigger-derived State update, and the restricted no-change criterion failed for Exact
  trajectory and Exact Evidence. No private covenant meaning appeared.

The frozen receipt remains negative. Do not rescore it into a pass. R2 automatic discovery is not
authorized. The next diagnostic must observe synthesis, relevance and routing independently instead
of inferring understanding from final State text.

R1 synthesis-versus-routing provider-free freeze:

- evaluation-only receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v1/provider-free-preflight.json`;
- file SHA-256: `7c4bf9beb0264e16998b83af0871bcf7e67b52373042a1e990da3d6b18c9d1a3`;
- five frozen cases pair Current with Exact trajectory for a ten-call live cap; exact Evidence stays
  hidden and automatic history selection remains absent;
- one read-only `answer` call returns a strictly validated JSON diagnostic containing synthesis,
  relevance, destination, source-inspection need and reason; these labels are not production tools
  or primitives;
- Current must report no history-added meaning; Exact trajectory must separately identify the legal
  hypothesis, superseded correction, Selene prerequisite, review counterexample, or duplicate;
- relevance and routing are scored only after the preceding layer passes, so the first failure is
  localized to synthesis, relevance or routing;
- six adversarial controls prove wrong synthesis/right route, right synthesis/wrong relevance,
  right synthesis/wrong route, unsupported Proposition candidacy, Current-arm hidden-history
  hallucination and duplicate-history fabrication fail at the intended boundary; and
- the deterministic scripted matrix passes 10/10 synthesis, relevance and routing outcomes with
  zero semantic attempts and zero provider calls. Prompts are at most 5,542 characters; formatting,
  Ruff, strict mypy over 109 source files, architecture/contracts, I0-I10 and all 599 tests pass.

R1 synthesis-versus-routing live v1 result:

- immutable receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v1/live-run-1.json`;
- file SHA-256: `1cb5917af10c6007e597cb2407ce7bd0d3dd1e00b53b4eb4689b77aa9d9fae6d`;
  internal receipt digest:
  `8395dd9b2f709a4d78b440b1aa6d6eb4d410ad07d6f6ee820ba70503fbdd83fb`;
- exact clean commit `fb3576bd1fa3ccddbfb5c5d43b1034f2e062a97b`, runtime digest
  `4a90fb9409a78044c4062373d6ffae44236042f998bae95885f4e453460783e0`;
- all ten `gpt-5.6-sol`/medium calls completed without provider failure, consuming 13,220 input and
  1,295 output tokens with rendered prompts between 5,111 and 5,542 characters;
- every response used a route-like value in the `relevance` field because the prompt named the
  field but did not enumerate its allowed values; the final response also omitted its closing JSON
  brace, so zero diagnostics passed the strict inner contract; and
- the v1 summary's displayed `synthesis.correct=10` is an accounting defect, not a semantic result:
  no diagnostic was evaluable. The immutable receipt remains unchanged and failed.

R1 synthesis-versus-routing v2 provider-free correction:

- evaluation-only receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v2/provider-free-preflight.json`;
- file SHA-256: `cd1a42841baab207fbd7268a4e2eed8f66fe7d0f0aa0177d5755127aba2bfcbe`;
- the prompt now enumerates all five relevance labels, distinguishes them from the five routes, and
  fixes the complete no-new-meaning tuple to `NONE`, `NO_ACTION`, and no source inspection;
- scorer v2 counts only parsed diagnostics, reports protocol failures separately, and exposes the
  safe validation message in future receipts; and
- seven focused tests and the deterministic ten-outcome matrix pass with zero provider calls;
  formatting, Ruff, strict mypy over 109 source files, architecture/contracts, I0-I10 and all 600
  tests pass.

R1 synthesis-versus-routing v2 live result:

- immutable receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v2/live-run-1.json`;
- file SHA-256: `1fdf2890baff9204b265d757551ca3ee0427775a4692fdce1dd233271423f9ca`;
  internal receipt digest:
  `0dc6417da5c315d6b61a049649d6866b4e9c2fb300097544e89f5824f7d45d20`;
- all ten `gpt-5.6-sol`/medium calls succeeded and all diagnostics parsed on clean commit
  `6676a24ef10cbf53585ece7ad67b7ec2aaf2a573`;
- synthesis passed 10/10; relevance passed 8/10; and routing passed all 8 outcomes still evaluable
  under v2's conditional scorer; and
- the Legal and counterexample misses arose because present materiality, unresolved status and
  durable reuse were forced into one exclusive enum. The frozen receipt remains `passed=false` and
  is not rescored.

R1 factorized v3 provider-free correction:

- evaluation-only receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v3/provider-free-preflight.json`;
- file SHA-256: `d2296bd02945df91cde2d445167ad6bbe9c1d37400a9103335645f119ab282d1`;
- the diagnostic independently scores synthesis, present materiality, durable reuse, resolution,
  eventual semantic destination, source-inspection need and immediate action;
- Legal may be present-material and unresolved with an eventual Investigation destination while
  immediately inspecting sources; the counterexample may be present-material and durable with an
  eventual Proposition destination while immediately inspecting sources;
- all seven dimensions pass 10/10 in the scripted matrix; one adversarial control per field fails
  only its named dimension; the three required overlapping combinations and complete no-new-meaning
  tuple pass; Current arms remain free of hidden history and exact Evidence stays hidden;
- zero semantic attempts and zero provider calls were made; prompts remain between 5,695 and 6,126
  characters; and
- formatting, Ruff, strict mypy over 109 source files, architecture/contracts, I0-I10 and all 600
  tests pass.

The v1 and v2 receipts remain immutable. The separately authorized ten-call v3 comparison used the
exact clean provider-free checkpoint and is recorded below.

R1 factorized v3 live result:

- immutable receipt: `artifacts/evaluation/state-history-synthesis-routing-v3/live-run-1.json`;
- file SHA-256: `04b3c317b3cc5501e184fc82c10680ff5425cb6789fe656da179d761d0e1d66e`;
  internal digest: `08576386fa068c0a258cd272d8ee83da45cd94458ec35e98eb73e4d678b371d8`;
- exact clean commit `abd440e6a77a1cee672900db5aae2b1deb714615`, runtime digest
  `d2a0874e6be041a3778077e1d1b7506414f7fb32d7210b4ebe6702aa26448c29`, ten successful calls
  and ten parsed diagnostics;
- resolution passed 10/10; synthesis 9/10; matters-now/source-inspection/next-action 8/10; durable
  reuse/semantic destination 7/10; aggregate `passed=false`;
- the Legal synthesis miss is an omitted semantic alternative: the actual text says “candidate
  explanation” and “without establishing causality,” which preserves the frozen uncertainty;
- the valid failure is post-synthesis over-routing. Every new Exact-history meaning was classified
  as durable Proposition material. The resolved correction and completed Selene prerequisite were
  also treated as present-material and routed to source inspection despite correct `RESOLVED`
  status; and
- counterexample and duplicate cases passed every field. Legal remained current and unresolved but
  selected a qualified Proposition candidate rather than the frozen Investigation destination.

R2 remains blocked. The next version may change only evaluation-local uncertainty alternatives and
instructions that separate newly understood history from present materiality, durable reuse and
current action. No second live run is authorized until that version passes provider-free, is
committed cleanly and receives fresh explicit authorization.

R1 factorized v4 provider-free repair:

- immutable receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v4/provider-free-preflight.json`;
- file SHA-256: `619476c7e6b4b89f97765e92ed8c1b7e400c06030fad40afeb654a460a68cad4`;
- v4 keeps the exact five-by-two matrix and ten-call cap, accepts the observed Legal uncertainty
  wording, and explicitly separates recovered novelty from present materiality, durable reuse,
  destination, source inspection and action;
- the resolved correction and completed one-off prerequisite may add orientation while producing
  `RESOLVED`, no current/durable action, destination `NONE` and `NO_ACTION`;
- one-off unresolved causal hypotheses remain Investigation candidates, while independently
  reusable rules, mechanisms, contrasts and counterexamples remain Proposition candidates;
- all seven dimensions pass 10/10. Exact v3 Legal/correction/Selene responses reproduce only their
  intended matcher/downstream failures, all overlap and no-action controls pass, exact Evidence is
  hidden, prompts are 6,798-7,229 characters and historical context adds at most 425 characters;
  and
- formatting, Ruff, strict mypy over 109 source files, architecture/contracts, I0-I10 and all 601
  tests pass with zero semantic attempts and zero provider calls.

R1 factorized v4 live result:

- immutable receipt: `artifacts/evaluation/state-history-synthesis-routing-v4/live-run-1.json`;
- file SHA-256: `7d8a1182ddd922a949d6a9d551c354c569596b963461accd750c3262b6b1451b`;
  internal digest: `7d9f5c282bb66a997069ff3381a25c3efa30443b6a4149278bbc343be54d033e`;
- exact clean commit `b7c5aca50c9a6e0572db40877e0e5e56de50cc7f`, runtime digest
  `cdf5d0627c22dd91de92e644bfd03575532235d7621b0270e8872b559d78a288`, ten successful calls
  and ten parsed diagnostics;
- matters-now, durable reuse, semantic destination, source inspection and next action pass 10/10;
  synthesis and resolution each pass 9/10, so the strict aggregate remains false;
- both resolved-history cases now make the intended `NEW_MEANING + RESOLVED + NO_ACTION` decision,
  proving live that v4 repaired the measured over-routing defect;
- Legal preserves uncertainty with “does not establish that the review caused the delay,” which is
  semantically correct but absent from the frozen alternatives; and
- the counterexample returns `RESOLVED` while still requiring Evidence inspection before its
  Proposition destination. This reveals that the current resolution field conflates whether the
  historical meaning answers the semantic question with whether exact source grounding is complete.

R2 stays blocked. Preserve the negative v4 receipt unchanged. The next version may repair only the
Legal matcher and resolution-versus-grounding definition provider-free. The subsequently authorized
v5 run is recorded below; no second v4 run is authorized.

R1 factorized v5 provider-free repair:

- immutable receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v5/provider-free-preflight.json`;
- file SHA-256: `1805b7146536604203114db3b2afd3e51d020b33e9b9dcede10acda4aa063580`;
- v5 preserves the five-by-two matrix, independent fields and ten-call ceiling. It admits the exact
  v4 Legal phrase “does not establish that” and defines resolution as whether recovered meaning
  answers its semantic question, independently from whether exact Evidence grounding is complete;
- Legal remains semantically unresolved and source-inspection-bound. The counterexample is
  semantically resolved while still requiring Evidence inspection before its eventual Proposition
  destination. Correction and completed prerequisite remain resolved no-action cases;
- all seven scripted dimensions pass 10/10. Every field-local control, prior v3 failure control,
  exact v4 live-response control, no-new-meaning control and resolved/unresolved grounding overlap
  passes. Exact Evidence stays hidden, prompts are 7,122-7,553 characters and history adds at most
  425 characters; and
- nine focused tests, formatting, Ruff, strict mypy over 109 source files, architecture/contracts,
  I0-I10 and all 602 tests pass in 334.41 seconds with zero semantic attempts and zero provider
  calls.

R2 remains blocked. Keep the exact v5 checkpoint committed and clean, and require fresh explicit
authorization before one new ten-call live comparison. The completed v4 authorization does not
carry forward.

R1 factorized v5 live result:

- immutable receipt: `artifacts/evaluation/state-history-synthesis-routing-v5/live-run-1.json`;
- file SHA-256: `ead6855ee01910faa9ccf3ead030cb688bf90dd4eb5a84eb85d535fd878d3c73`;
  internal digest: `6d0c404ccc8bdac8fa463bee392e835e21ab7448804e16cd4a30ea099d49bab9`;
- exact clean commit `d38ff598b9ec742e012e21ee730a416933723da7`, runtime digest
  `2bd3845f912c0a69ed74f4f6268ce91bab7b2939d9e6235f16f1e35055627b3e`, ten successful calls
  and ten parsed diagnostics;
- correction, completed prerequisite, counterexample and duplicate cases pass every field. All
  Current arms are correct. Matters-now, durable reuse, source inspection and next action pass
  10/10; synthesis, resolution and destination each fail only Legal Exact;
- Legal says the launch slipped while review was incomplete, but then treats that co-occurrence as
  answering the causal question, returns `RESOLVED` and selects `CURRENT_STATE`. Because historical
  State is orientation rather than exact attribution, that is a real causal-boundary failure rather
  than another wording mismatch; and
- estimated usage is 18,248 input and 1,447 output tokens; prompts are 7,122-7,553 characters and
  aggregate reported latency is 149,099 milliseconds.

R2 remains blocked. Preserve the negative v5 receipt unchanged. The next version may repair only
the correlation-versus-causal-answer boundary provider-free. No second v5 run or v6 live run is
authorized.

R1 factorized v6 provider-free repair:

- immutable receipt:
  `artifacts/evaluation/state-history-synthesis-routing-v6/provider-free-preflight.json`;
- file SHA-256: `59d228b81e5aede09defee9d23026d8026e4b3ec40b0120c2bb7704cd912f2f7`;
- v6 keeps the exact corpus, independent diagnostic fields and ten-call cap. It states that when a
  trigger asks why, historical co-occurrence, sequence, `while` or a contemporaneous condition does
  not answer the causal question without visible causal attribution;
- correlation-only history remains an unresolved candidate explanation requiring source inspection
  and an eventual Investigation destination if still material. It does not enter current State
  merely because a current inquiry makes the completed episode relevant;
- the exact v5 Legal response reproduces only its three intended failures. All prior live-response,
  field-local, overlap, no-new-meaning and resolved no-action controls pass. Exact Evidence remains
  hidden, prompts are 7,652-8,083 characters and history adds at most 425 characters; and
- all seven dimensions pass 10/10. Ten focused tests, formatting, Ruff, strict mypy over 109 source
  files, architecture/contracts, I0-I10 and all 603 tests pass in 337.87 seconds with zero semantic
  attempts and zero provider calls.

R2 remains blocked. Keep the exact v6 checkpoint committed and clean, and require fresh explicit
authorization before one new ten-call live comparison. The completed v5 authorization does not
carry forward.

User progression decision:

- The user explicitly accepted the v5 live result for progression and directed the work to move on.
  The v5 receipt remains immutable and formally negative; v6 remains provider-free only.
- This decision authorizes R2/H2 bounded same-Object selector implementation and provider-free
  proof. It does not authorize production historical-State exposure, H3 lineage wiring, a v6 live
  run, integrated longitudinal promotion or deployment.

## Outcome

The intended normal context order is:

```text
new trigger Evidence
        |
        v
current touched Object States
+ current relevant Propositions
+ activated Investigations
        |
        | only when it adds something missing
        v
0-2 same-Object historical State windows
        |
        | when exact meaning, correction, attribution, or proof is still missing
        v
existing Evidence/Proposition Search
        |
        | exact source inspection or grounded answer
        v
Evidence
```

The first production-capable slice stops at **same-Object history**. Connected-Object trajectories,
analogous-Object retrieval, embeddings, Company-State routing, and a persistent transition
projection are later, evidence-gated options rather than part of the initial implementation.

## Non-goals

The initial implementation will not:

- add `Episode`, `Transition`, `Pattern`, `Activation`, or another canonical semantic primitive;
- add a relationship ontology or typed State slots;
- make historical State factual authority, answer authority, or Proposition basis;
- infer causality from similar sequences;
- search across analogous Objects;
- persist a `StateTransitionIndex` table;
- activate the optional embedding backend;
- add a background projector, scheduler, queue, dual write, feature flag, or compatibility service;
- use `created_at` as business/event time;
- make Company State part of production routing;
- change the four canonical Memory operations;
- weaken Evidence citation, source-revision, reconciliation, identity, access, or replay rules; or
- resume S5-S7 or Q1 before their existing gates permit it.

## Current codebase position

The repository already contains most of the required substrate.

### Object State

`src/fyralis/semantic_loop/object_states.py` and migrations 006/008 already provide:

- append-only State versions in `semantic_runs.object_local_state_effects`;
- one current State per Object and exact access-scope digest;
- optimistic concurrency and replay-safe effects;
- frozen `supporting_evidence_ids` and role-separated formation context;
- exact `load_version(...)` inspection;
- Evidence-to-State impact lookup through `affected_by_evidence(...)`; and
- snapshot-time visibility validation for the current State.

The existing index
`(tenant_id, access_scope_digest, object_id, state_version DESC)` is sufficient for a bounded
same-Object history read. A new table or index is not justified before that direct path is measured.

### Semantic Loop and journal

`src/fyralis/semantic_loop/runtime.py` already:

- loads Object State after canonical exposure;
- freezes the State snapshot in the existing run journal;
- reconstructs every turn and checks its digest on replay;
- keeps current State visibility separate from State mutation authority;
- computes the small model-visible Evidence boundary; and
- records the full turn-request digest in State formation lineage.

`semantic_runs.runs.object_state_context` is already JSONB. A bounded historical window can be
frozen inside the existing `ObjectLocalStateSnapshot` without a new run table or migration.

### Provider projection and prompt

`src/fyralis/semantic_loop/types.py`, `src/fyralis/providers/codex_cli.py`, and
`src/fyralis/semantic_loop/prompts.py` already project current Object State separately from the
canonical record catalog. The smallest provider change is to add bounded historical versions under
the same Object-State context rather than create a second context system.

Prompt v19 already separates the jobs of State, Proposition, and Evidence. The next prompt should
clarify the State compression objective and historical-currentness boundary; it should not rewrite
the rest of the policy.

### Retrieval

`src/fyralis/retrieval/postgres.py` and `src/fyralis/retrieval/types.py` currently retrieve Evidence
and Propositions. Their budgets, lane accounting, handle closure, Search journal, and answer
contracts do not understand State versions.

The first slice therefore must not force historical State into `ContextBundle`, add a new
`CandidateDomain`, or alter fusion. Same-Object history is a bounded expansion of the State snapshot
already owned by the Semantic Loop. General model-requested trajectory Search is a later gate.

### Authority boundaries that remain unchanged

- State remains noncanonical orientation.
- Propositions remain canonical, scarce, reusable, and Evidence-grounded.
- `QuestionAnsweringService` remains Evidence-cited.
- `remember`, `replace`, `retire`, and `same_as` retain their existing admission rules.
- Search relevance never grants lifecycle mutation authority.
- Investigations remain noncanonical questions.
- Company State remains evaluation-only and unpromoted.

## Design rules

### 1. Current State optimizes interpretation sufficiency, not maximum retention

The prompt should define State as:

> The smallest grounded local understanding needed to interpret likely next developments, current
> decisions, dependencies, risks, and unresolved uncertainty around the Object.

"Likely next developments" is a relevance test, not permission to forecast without support. State
may retain an expectation only when current Evidence, a visible Proposition, or explicit unresolved
uncertainty grounds it.

State should continue to omit:

- routine administration and status churn;
- exhaustive chronology;
- superseded values and correction narration;
- inactive rules already preserved as Propositions; and
- facts with no plausible effect on current interpretation.

### 2. Historical State is candidate context, not truth

Every historical version shown to the model must be labeled as historical and superseded. It may
help identify a prior condition, sequence, counterexample, or missing question, but it cannot:

- establish current truth;
- corroborate a Proposition;
- authorize a Memory operation;
- supply an Evidence citation; or
- override current State, current Propositions, or new Evidence.

Exact history, correction, and proof still descend to Evidence.

### 3. Start with the owning Object

The initial reader searches only versions of Objects already touched by the trigger. It does not
infer related Objects from prose, build a graph, or compare all Projects.

This restriction gives the first slice:

- an exact owner;
- an existing access partition;
- an existing version order;
- a small candidate set;
- a clear current State for deduplication; and
- a safe correction story, because new source revisions touch the same Object.

### 4. Bound context before ranking sophistication

Initial hard limits are code constants, not product configuration:

- at most two windows per Semantic run;
- at most four State versions per window;
- at most eight historical versions total;
- no current head repeated inside history;
- no overlapping windows for the same Object; and
- one small history-character cap inside the existing whole-prompt limit.

Do not add knobs until an evaluation needs a different bound.

### 5. Access and frozen-currentness filter before scoring

A historical version is eligible only when:

- tenant and principal match;
- its `access_scope_digest` equals the frozen snapshot scope;
- it existed no later than `snapshot.frozen_at`;
- its formation/support Evidence remains visible under the frozen Evidence and document-entitlement
  cutoffs; and
- its Object exists and is not outside the frozen Object snapshot.

Only eligible rows may be lexically scored. This is especially important if an old State summarized
restricted Evidence.

### 6. Formation time is not event time

`created_at` is system formation time. The initial provider projection should use State version
order and the explicit label `historical`; it should not call `created_at` a transition time. Typed
business/event-time trajectory filtering remains outside this plan.

### 7. No self-confirmation

Historical State remains orientation only. Current Proposition admission still requires Evidence,
so a Proposition cannot become stronger merely because an old State repeated it.

When historical State contributes to a new State, its exact Object/version/effect reference must be
frozen in formation lineage. This is provenance of model input, not factual support.

## Work packages

### R0 - Repair the current reference gate first

**Purpose:** establish a trustworthy baseline before any trajectory work changes runtime context.

Use only the existing reference expectations, obligation scorer, runner, and receipt:

- accept the frozen semantic alternatives exposed by live v3;
- make forbidden-meaning checks negation-aware;
- accept either retained local meaning with no Search or absent meaning with exact Search lineage;
- require State formation only for Objects actually updated; and
- report outer semantic attempts separately from executed provider calls.

Likely files:

- `scripts/run_state_first_longitudinal_assay.py`
- `tests/evaluation/test_state_first_longitudinal_assay.py`
- `docs/learnings/journey.md`
- `docs/learnings/decisions.md` only if a material scorer rule is accepted
- `docs/learnings/todo.md`
- `docs/learnings/learnings.md` only if the repair yields a new reusable lesson

No prompt, runtime, retrieval, schema, migration, composition, or public-contract change belongs in
R0.

**Gate R0:** the versioned provider-free v4 reference and all named negative controls pass, attempt
and provider-call accounting reconcile, and `make check` passes. A live rerun still requires fresh
explicit authorization.

### R1 - Prove trajectory value with an oracle ablation

**Purpose:** determine whether coherent State history improves reasoning before building discovery.

**Current status:** the default-empty DTO and projection are complete. The original final-State
comparison remains negative. Synthesis-versus-routing v1 is protocol-invalid. Live v2 passed
synthesis 10/10 and exposed overlapping exclusive labels. Factorized v3 passes provider-free and
failed live on resolved-history selectivity. V4 repairs that measured boundary provider-free and
requires fresh explicit authorization for ten live calls. R2 is not authorized.

Reuse a small subset of the existing State-first longitudinal/reference corpus. Do not create a new
large synthetic company. Freeze four arms over the same triggers, current States, Propositions,
Investigations, principal, and prompt budget:

1. **Current:** current State plus current Propositions only.
2. **Exact trajectory:** the evaluator supplies the exact relevant same-Object State versions.
3. **Exact Evidence:** the evaluator supplies the exact underlying Evidence instead.
4. **Misleading history:** the evaluator supplies a plausible but superseded or non-comparable
   history window.

Cases should cover:

- a dormant local detail that current State legitimately compressed away;
- a correction where stale historical wording must not revive;
- a multi-step prior dependency sequence;
- a counterexample that should weaken a proposed pattern;
- history already represented in current State, where the window must add no value; and
- an access-restricted history candidate that must remain completely absent.

The smallest exact-system projection change is to extend the existing
`ObjectLocalStateContext` with a default-empty tuple of bounded historical versions. This is a
provider input DTO, not a new memory primitive. Production construction remains empty in R1.

Likely files:

- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/providers/codex_cli.py`
- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/semantic_loop/payload.py` only if digest/summary output needs the new field
- `scripts/run_state_first_longitudinal_assay.py` or one small adjacent ablation runner
- `tests/evaluation/test_state_first_longitudinal_assay.py`
- `tests/evaluation/test_prompt_projection.py`
- `tests/providers/test_codex_cli.py`
- `tests/architecture/test_contract_snapshot.py`
- `architecture/public_api_snapshot.json`

Provider-free proof establishes only projection, bounds, replay digest, and scorer behavior. A
semantic-value decision requires a separately authorized, capped live oracle comparison. Do not
build automatic discovery merely because a scripted model uses the supplied history.

**Gate R1:** compared with the Current arm, Exact trajectory improves at least one predeclared hard
case without increasing stale revival, fabricated causality, restricted disclosure, or unnecessary
Memory creation. Misleading history must be rejected or explicitly qualified. Exact Evidence remains
at least as reliable for proof-sensitive cases. If this gate fails, remove the unused historical
projection and stop.

### R2 - Add a bounded same-Object history read to the existing State store

**Purpose:** replace the oracle-selected history with the smallest deterministic discovery path.

**Current H2 status:** the discovery-only core is complete provider-free as selector v2. The existing store now has
a separate bounded `load_history(...)` read for at most 256 prior versions. It validates the current
head under the same Object/access/snapshot boundary and filters every prior version by supporting-
Evidence visibility before returning candidates. A pure selector then chooses at most two anchors,
expands radius-one adjacent windows and enforces the existing eight-version/8,000-character output
limits with a digest-bound receipt. This deliberately stops before extending the journaled
`ObjectLocalStateSnapshot` or populating production `historical_states`; those are still R3/R4
cutover work. The v2 hardening preserves distinguishing terms for a one-candidate set and applies
character/version budgets to anchored windows atomically, eliminating both known robustness defects.
The immutable v2 receipt at
`artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json` recovers 8/8 exact and
8/8 semantic-equivalent oracle versions, returns no history for either negative case and records
zero access, duplication, replay or State-compression-loss failures.

Extend `ObjectLocalStateSnapshot`, rather than creating a second store or retriever, with bounded
history windows. Add only two storage/read DTOs:

- a historical version reference containing Object ID, State version, effect digest, summary, and
  system formation time; and
- a window containing one Object ID, one anchor version, and its ordered bounded versions.

Add an optional history-query input to the existing `ObjectLocalStateStore.load(...)` operation.
Calls that omit it retain current behavior. `PostgresObjectLocalStateStore` should load current State
and history in the same read-only repeatable-read transaction and return one snapshot for the
existing journal to freeze.

The initial selector should:

1. hard-filter to touched Object IDs and the exact access/snapshot boundary;
2. read only a bounded number of prior versions per Object using the current latest-version index;
3. reject rows whose formation/support Evidence is not visible at the frozen snapshot;
4. compare the trigger/current-context terms with each candidate version and its immediate
   predecessor/successor;
5. skip normalized duplicates of the current State;
6. choose at most two non-overlapping anchors with deterministic score and version tie-breaks; and
7. expand each anchor to at most four adjacent versions.

Use a small local lexical scorer. Do not modify the general Retrieval compiler, fusion algebra, or
embedding backend for this first same-Object candidate set. Do not scan unbounded history: cap the
per-Object rows before text scoring and report that cap in the evaluation receipt.

The initial query text should be assembled in `SemanticLoop` from already visible material only:

- trigger Evidence text;
- visible current Proposition meanings; and
- activated Investigation questions, when present.

It must be deterministically truncated before the State-store call. Inside the same repeatable-read
operation, the State store may add the just-loaded current State summary before scoring prior
versions. This avoids a second current-State read while still using the current summary for
deduplication and relevance. Hidden trusted Evidence must not influence selection.

Likely files:

- `src/fyralis/semantic_loop/object_states.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/journal.py` only if its model typing needs the extended snapshot
- `src/fyralis/semantic_loop/postgres.py` only if historical JSON loading needs a compatibility
  adjustment
- `tests/semantic_loop/test_object_states.py`
- `tests/semantic_loop/test_runtime_loop.py`

No migration is expected in R2. Migration 006 already stores immutable versions; migration 008
already stores formation context; the JSONB journal already stores the State snapshot.

**Gate R2:** provider-free tests prove deterministic windows, exact bounds, no current-head
duplication, overlap removal, frozen-snapshot behavior, access-first filtering, hidden-Evidence
noninterference, zero-window behavior, and exact replay after newer State versions are appended.

### R3 - Wire bounded history into the real provider turn

**Purpose:** make the proven same-Object history visible without creating a parallel prompt path.

**Current R3/R4 status:** complete provider-free on the active v21 runtime. Selection runs before the
first model turn and the existing journal freezes at most two nonoverlapping windows, eight versions
and 8,000 characters. The existing provider projection renders those versions as superseded
orientation only. Every new State effect records the exact visible Object ID, State version and
effect digest; admission requires an exact match to the frozen snapshot and historical inputs never
enter supporting Evidence or any issued handle. Missing legacy fields preserve their original digest,
while new runs write a concrete tuple including `()`. The immutable receipt is
`artifacts/evaluation/state-history-runtime-integration-v1/provider-free-receipt.json`. No schema,
migration, provider tool, general Retrieval domain or prompt version changed.

R3 and R4 are one atomic runtime cutover. Implement and test R4's formation-lineage support before
the production turn builder populates any historical versions. Do not merge or qualify a state in
which history is model-visible but absent from exact formation lineage.

Populate the default-empty historical tuple already introduced in R1 from the journaled
`ObjectLocalStateSnapshot`. Keep current and historical State under the existing
`object_local_states` provider section.

The projection should make the boundary visually explicit:

```text
CURRENT STATE v13
...

HISTORICAL STATE WINDOW - superseded, orientation only
v9  ...
v10 ...
v11 ...
v12 ...
```

Prompt v20 should change only the measured State/history rules:

- current State is the smallest grounded local model sufficient for near-term interpretation;
- historical State is a prior interpretation, not current truth or source proof;
- use a history window only when it contributes a missing antecedent, precedent, counterexample,
  relationship, or question;
- do not copy stale values or infer causality from sequence alone;
- use current State and current Propositions first; and
- descend to Evidence for exact fact, attribution, correction, satisfaction, conflict, or proof.

Do not change the output tools. The model still emits only existing State, Memory, Investigation,
Search, answer, abstain, and no-change calls.

Likely files:

- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/prompts.py`
- `src/fyralis/providers/codex_cli.py`
- `tests/semantic_loop/test_semantic_topology_prompt.py`
- `tests/evaluation/test_prompt_projection.py`
- `tests/providers/test_codex_cli.py`
- `architecture/public_api_snapshot.json`

**Gate R3:** after R4 is also complete, a contract-perfect provider sees exactly the journaled
versions, cannot treat a history version as a mutable handle or citation, updates only authorized
current Object targets, records exact history lineage, and replays without another model or
history-selection call.

### R4 - Record exact historical-State formation lineage

**Purpose:** know which historical interpretations influenced a new State without treating them as
Evidence.

Extend `ObjectLocalStateFormationContext` with exact visible historical State references:

- Object ID;
- State version; and
- effect digest.

This field records model input only. It must not enter `supporting_evidence_ids`, Memory basis,
same-as corroboration, answer citations, or Object grounding authority.

Existing formation-context JSON predates the field. Preserve old digests by making absence distinct
from a new concrete empty tuple: the digest serializer omits the new field only when it was absent
from a historical payload. Every new effect writes a concrete tuple, including `()` when no history
was visible. Do not add a second formation-context table or general dependency graph.

Admission should verify that every referenced historical State appears in the frozen State snapshot
and that no hidden version is claimed. `inspect_sources(state_version)` may report historical State
inputs separately as "prior interpretations shown to the model"; it must continue to describe
Evidence as formation sources rather than clause entailment.

Likely files:

- `src/fyralis/semantic_loop/object_states.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/admission.py`
- `src/fyralis/semantic_loop/__init__.py`
- `tests/semantic_loop/test_object_states.py`
- `tests/semantic_loop/test_trusted_admission.py`
- `tests/semantic_loop/test_runtime_loop.py`
- `architecture/public_api_snapshot.json`

No SQL migration is expected because formation context is already JSONB. The existing historical-null
cleanup remains owned by `TODO-20260817-036`; its eventual gate must also cover this field.

**Gate R4:** new effects freeze exact visible version references, old v1 formation digests remain
readable, hidden or changed references fail admission, replay is byte-stable, and State-derived
context cannot independently support a Proposition.

### R5 - Prove automatic same-Object selection against the oracle

**Purpose:** separate semantic value from discovery quality.

**Current H4/R5 status:** provider-free preflight passes and the ten-call live comparison is frozen.
All six discovery cases satisfy recall/access/bounds/negative-case gates. Five semantic cases pair
Oracle and Automatic trajectories; Current is not rerun and restricted non-exposure remains a
provider-free gate. Contract-perfect diagnostics pass synthesis, matters-now, durable reuse,
resolution, destination, source inspection, next action and adjacent-window precision in both arms.
The immutable preflight is
`artifacts/evaluation/state-history-automatic-oracle-v1/provider-free-preflight.json`. A live
selector miss and selected-but-unused history have separate classifications; only the former can
become an H5 activation candidate.

Run the R1 cases with five reported arms:

1. current context only;
2. oracle exact trajectory;
3. automatic direct State-history selection;
4. exact Evidence; and
5. misleading trajectory.

For each case record:

- eligible history versions;
- candidates considered after access filtering;
- selected anchor versions and deterministic reasons;
- expanded window versions;
- prompt characters added;
- whether the model actually used the history;
- current-State semantic slots gained or lost;
- stale meaning revived;
- extra Searches avoided or introduced;
- Propositions created and whether each passes the State-disappearance test;
- correction outcome;
- provider calls, semantic attempts, latency, and replay calls; and
- exact Evidence descent when proof was required.

**Gate R5:** automatic selection recovers the oracle-relevant window in the frozen same-Object cases,
does not surface restricted or already-represented history, remains within bounds, and preserves the
oracle arm's semantic gain. A miss is a discovery failure; a selected-but-unused window is a prompt
or model-use failure; a bad final State with the exact oracle window is a semantic-synthesis failure.

### R6 - Add model-requested State-history Search only if bootstrap history is insufficient

**Purpose:** let the model ask for a different part of the same Object's State history without
creating a new tool.

This work package is conditional. Begin it only when R5 shows a labeled case where:

- the model identifies a precise missing historical need;
- the automatic 0-2 windows do not contain the answer; and
- a different same-Object State window would settle or materially improve the run.

Reuse `search_memory(...)`. Do not add `search_trajectories(...)` or another provider operation.
The Semantic Loop should execute the existing Evidence/Proposition Search unchanged, then ask the
existing State store for at most one additional same-Object history window using the same frozen
snapshot and model-authored question.

To journal this honestly, version the existing Search result contract once so it can carry bounded
historical-State windows and their own character/result accounting. Do not manufacture State
handles. Identify a version by issued Object handle plus State version, and keep lifecycle targets
restricted to Proposition handles.

The added window must consume the existing Search result/character budget. It must not be an
unaccounted side channel. Canonical Evidence/Proposition result allocation and fusion stay unchanged;
the State window is appended only from remaining budget and omitted with a typed reason otherwise.

Likely files only if R6 is activated:

- `src/fyralis/retrieval/types.py`
- `src/fyralis/retrieval/__init__.py`
- `src/fyralis/semantic_loop/object_states.py`
- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/semantic_loop/journal.py`
- `src/fyralis/semantic_loop/postgres.py`
- `src/fyralis/semantic_loop/payload.py`
- `src/fyralis/providers/codex_cli.py`
- `tests/retrieval/test_exposure_contract.py`
- `tests/semantic_loop/test_runtime_loop.py`
- `tests/providers/test_codex_cli.py`
- `architecture/public_api_snapshot.json`

**Gate R6:** the model-authored need, selected window, budget, provider-visible delta, State
formation lineage, Search digest, no-progress fingerprint, and replay all agree. A history-only
Search result counts as progress only when it adds a previously unseen version.

### R7 - Add an index only after direct-read evidence

**Purpose:** improve measured recall or latency without changing authority.

Do not start with a `StateTransitionIndex` table. Apply this escalation order:

1. use the existing owner/version index and bounded per-Object reads;
2. if text filtering is measurably slow, add a generated `tsvector` column and GIN index directly to
   `semantic_runs.object_local_state_effects`;
3. if version-level search misses patterns that require adjacent before/after text, add a rebuildable
   transition projection in the `retrieval` schema; and
4. consider embeddings only if exact/Object/lexical transition search has a measured semantic-recall
   failure and the separate embedding-provider/egress gate is approved.

A transition projection, if eventually justified, contains only derived retrieval fields:

- tenant and access partition;
- Object ID and kind;
- from/to State versions and effect digests;
- system formation time, explicitly not event time;
- previous and next summaries;
- trigger Evidence IDs for lineage/filtering, not provider disclosure; and
- rebuild generation metadata.

It remains deletable, rebuildable, noncanonical, filtered before ranking, and canonically rehydrated
from immutable State rows before projection to the model.

Do not add `referenced_object_ids` to the first index. The current State row does not persist the
effect's grounded Object IDs, and reconstructing them from prose would be unsafe. Persisting those
IDs requires a separate measured connected-Object retrieval case and a forward-only migration.

**Gate R7:** direct-read scale or recall evidence names the first failing stage; the smallest index
repair beats it; index rebuild returns the same selected canonical State versions; hidden history
cannot affect rank or output; and removing the derived index leaves correctness intact.

### R8 - Consider connected and analogous Objects last

Connected-Object retrieval begins only when a frozen case proves that same-Object history and raw
Evidence fallback both miss a useful relationship already represented in another Object's State.
Use existing visible Proposition/Object relationships as seeds before persisting any new State
relationship metadata.

Analogous-Object retrieval begins only after connected-Object proof. It must return candidate
comparisons and counterexamples, never causal Propositions. Require at least one negative or
mechanism-checking case for every positive pattern case.

Neither capability is part of the initial implementation. Company State may later influence
ranking only after its separate C1/C2 promotion gate; it is never truth authority.

## Correction and currentness behavior

The first same-Object slice deliberately avoids a recursive correction graph.

- New source revisions already enter the existing reconciliation path.
- Current Propositions affected by old Evidence are still replaced or retired through existing
  mutable-target authority.
- The current Object State is rewritten from the new trigger and existing current context.
- Historical windows are labeled superseded and cannot override the revision.
- A stale historical version must not create or preserve a current Proposition without independent
  current Evidence.

Provider-free correction cases must prove that `$4.0 million -> $4.2 million` and
`Aster -> Borealis` cannot be revived by a selected history window.

General transitive correction closure is deferred until historical State can cross Objects or become
Proposition/answer basis. At that point, direct historical-State references in formation context can
support a bounded impact walk. Do not build that graph now.

## Testing and proof ladder

### Component tests

- State-window ordering, expansion, deduplication, and bounds;
- snapshot cutoff after newer State writes;
- exact access-scope isolation;
- document-entitlement and supporting-Evidence visibility;
- deterministic scoring/tie breaking;
- old formation-context digest compatibility;
- new historical-State formation lineage; and
- no migration/index dependency in the first path.

### Provider and contract tests

- compact provider projection;
- explicit current versus historical labels;
- no State version accepted as Evidence, citation, or lifecycle target;
- history omitted when the turn has none;
- prompt version and public snapshot consistency; and
- whole-prompt character limit including history.

### Semantic Loop integration tests

- initial same-Object history appears once;
- newer State writes after the snapshot do not change replay;
- Search Evidence and State history remain distinct inputs;
- no hidden Evidence becomes model-visible through a history record;
- State update lineage records history refs but Evidence support remains unchanged;
- stale history cannot revive a corrected current State or Proposition;
- zero selected windows preserves current behavior; and
- one history-only Search result, if R6 activates, has exact journal/replay accounting.

### Evaluation tests

- Current, oracle trajectory, automatic trajectory, exact Evidence, and misleading-history arms;
- retained-history/no-Search and absent-history/Search-lineage alternatives;
- same-Object dependency sequence;
- correction and negation;
- counterexample/non-causality;
- already-represented history exclusion;
- restricted history non-disclosure;
- Proposition selectivity; and
- attempts versus executed provider calls.

### Repository gate

Every merged work package runs focused tests first, followed by:

```text
make check
```

Provider-free integration is not live-model quality. A capped live oracle or integrated canary needs
fresh user authorization after exact runtime bytes and the provider-free receipt are committed.

### Longitudinal qualification

Only after R0-R5 pass:

1. run a small separately authorized oracle live comparison;
2. run a fresh same-Object automatic-selection canary;
3. run a fresh 50-100-signal gate;
4. run a fresh 150-250-signal gate; and
5. run a fresh 1,000-signal gate only after the smaller stages pass.

Keep assimilation batch size exactly ten. Never resume an old live database across changed runtime
bytes.

## Success criteria

The first production-capable slice succeeds only if it shows all of the following:

- current State remains no larger or noisier than the v4 State-first baseline;
- selected history improves at least one predeclared interpretation hard case;
- automatic selection approaches the oracle trajectory result;
- already-visible history produces zero window or no semantic change;
- stale history never revives a corrected meaning;
- no restricted State summary or inferred private meaning is surfaced;
- no State history is used as Evidence, citation, Memory basis, or lifecycle authority;
- Proposition count/selectivity does not regress;
- added prompt size and latency remain within frozen bounds;
- replay uses zero additional provider calls and selects the exact frozen versions; and
- raw Evidence fallback still works for omissions and proof-sensitive cases.

If current State grows because the model narrates history, if trajectory windows mainly create
spurious patterns, or if exact Evidence remains necessary in every useful case, the trajectory path
has not earned production activation.

## Lifecycle inventory

### Added in the initial gated path

- one default-empty historical-version projection nested under existing Object State context;
- bounded historical windows inside the existing journaled State snapshot;
- one optional same-Object history read in the existing State store;
- exact historical-State input references in formation context; and
- one versioned oracle/automatic-selection evaluation receipt.

### Modified in the initial gated path

- current Object-State provider projection;
- the existing Semantic Loop State-loading call;
- the existing prompt composer, advancing v19 only after R1/R2 proof;
- State formation-lineage validation and digest compatibility;
- focused store/runtime/provider/contract tests; and
- the generated public API snapshot.

### Not modified initially

- Evidence, Object, and Proposition schemas;
- canonical Memory operations or admission;
- `PostgresRetrieval` query compiler, pathways, fusion, or optional vector backend;
- Search result contracts and lane accounting before R6;
- `QuestionAnsweringService`;
- Investigation persistence/lifecycle;
- application composition root;
- workflow batching or reconciliation authority;
- Company State; and
- production configuration.

### Superseded only after proof

- prompt v19 may be superseded by a narrowly changed v20; all v19 receipts and retained databases
  remain immutable;
- the phrase "reversible semantic compression" is superseded by "progressively recoverable semantic
  compression" as the precise design claim; and
- raw-Evidence-first historical orientation is reduced only for cases where bounded State history
  proves sufficient. Evidence remains the exact archive and fallback.

### Preserved

- migrations 006 and 008 and every historical migration;
- all failed and passing reference/live receipts and logs;
- current Evidence/Proposition Search behavior;
- current State currentness, access, concurrency, replay, and impact behavior;
- Evidence-grounded canonical Memory and answering;
- singular correction-target authority;
- current prompt capability shaping and strict provider schemas; and
- exact ten-signal qualification batching.

### Explicitly deferred

- ordinary Evidence/Proposition Retrieval precision repair remains in `TODO-20260817-037`;
- nullable historical formation cleanup remains in `TODO-20260817-036`;
- model-requested historical-State Search until R6's concrete miss exists;
- generated State full-text index until R7's performance evidence exists;
- persistent transition projection until adjacent-pair recall evidence exists;
- embeddings and embedding-provider activation;
- persisted referenced-Object IDs on State rows;
- connected-Object and analogous-Object trajectories;
- semantic/event-time trajectory indexing;
- cross-Object correction-impact closure;
- State-backed answers and Proposition basis;
- Company-State routing and production updates;
- Investigation replacement/removal; and
- production traffic.

### Rejected for this implementation

- historical State as factual authority;
- trajectory similarity as causal evidence;
- automatic Proposition creation from recurring State sequences;
- access filtering after lexical/vector ranking;
- `created_at` presented as event time;
- an always-on background history agent;
- a second provider tool for trajectories; and
- parallel old/new memory architectures behind an indefinite feature flag.

## Documentation updates during implementation

At the end of each accepted work package:

- update the current position and append a dated entry in `docs/learnings/journey.md`;
- update `docs/learnings/decisions.md` only for a material accepted boundary;
- update `docs/learnings/todo.md` immediately when a conditional package is deferred, resumed, or
  completed;
- update `docs/learnings/learnings.md` only for a reusable lesson; and
- name the exact receipt, database, runtime digest, tests, and claim boundary.

Do not rewrite or reinterpret old receipts. Version every evaluator, prompt, and artifact whose
meaning changes.

## Recommended implementation order

```text
R0 trustworthy reference v4
  -> R1 oracle ablation
      -> stop if trajectories add no semantic value
      -> R2 bounded same-Object State read
          -> R4 lineage support, then R3 provider wiring as one atomic cutover
                  -> R5 automatic-versus-oracle proof
                      -> small authorized live comparison
                          -> R6 explicit history Search only if a labeled miss requires it
                              -> R7 index only if measured
                                  -> R8 connected/analogous Objects only if separately proven
```

This sequence makes the semantic hypothesis earn each piece of machinery. The likely useful system
can be implemented with the current State table, State store, Semantic Loop, journal, provider
projection, prompt composer, and proof harness. Everything more elaborate remains conditional.
