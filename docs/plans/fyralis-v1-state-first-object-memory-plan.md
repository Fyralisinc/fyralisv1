# Fyralis v1 state-first Object memory implementation plan

## Objective

Make the existing versioned Object-local state the primary context used to interpret new company
signals. Evidence remains the immutable source archive and exact-proof fallback. Propositions remain
canonical, scarce, reusable premises. This is a staged change to the current runtime, not a rewrite
and not authorization to make State factual answer or Proposition-basis authority immediately.
The core Object-State track proceeds independently of the optional Company-State research track.

The first executable slice is deliberately smaller: remove clause-level Evidence citations from
normal State updates and stop rendering the large trusted Evidence closure to the model. The runtime
still retains the full access-filtered closure for validation, while the model sees only the current
signal, its previous revision, reconciliation basis Evidence and Evidence returned by an explicit
Search.

## Existing components to keep

- `semantic_loop.object_states` remains the one State record/effect/store implementation. It already
  supplies immutable versions, optimistic concurrency, replay and access partitioning.
- `SemanticLoop` remains the only model orchestration path. Search, journal replay, repair and
  trusted admission stay in that loop.
- `PostgresRetrieval` remains the only historical lookup path. State does not get a second retriever
  or vector index.
- `PropositionStore` and its existing lifecycle operations remain canonical Memory.
- `QuestionAnsweringService` remains the read-only answer boundary until State-backed answering is
  separately proven.
- The Company is represented by the existing Object primitive. A Company State experiment must use
  the existing State store; it does not justify a Compass table or service.
- Investigations remain the existing noncanonical implementation during the comparison period. No
  new Investigation machinery is authorized.

## Invariants

1. State is a compact semantic replacement, not an Evidence transcript.
2. State updates do not require sentence citations. The runtime records which model-visible Evidence
   and Objects formed the version; this means "informed by," not clause-level proof.
3. Only the owning Object and frozen referenced Objects authorize State identity closure. Prompt
   presence never authorizes an Object.
4. State cannot become independent support for a Proposition that formed it. State-basis admission
   is forbidden until explicit lineage and circularity checks are implemented and proven.
5. Normal Object processing cannot mutate the Company State.
6. Evidence remains required for exact proof, corrections, retractions, canonical Memory under the
   current contract, and current grounded answers.
7. Search results must be compacted against what the model actually saw, not against the larger
   trusted runtime closure. A hidden bootstrap item becomes model-visible only after Search returns
   it.

## Work packages

### S1 — Citation-free State and a model-visible Evidence boundary

Status: implemented on `codex/state-first-object-memory`; provider-free qualification is part of
this branch closeout.

Modify the existing flat `update_object_state(object, summary)` call so its summary contains no
reserved Evidence citations. Add one explicit `model_evidence_handles` boundary to the existing
turn request. Keep the full sanitized `ContextBundle` available to trusted runtime validation, but
project only these Evidence records into the provider payload:

- question mode: the already-bounded retrieved answer context;
- assimilation: current trigger Evidence and its previous revision;
- reconciliation: trigger/previous Evidence plus the Evidence lineage of directly affected
  Propositions;
- every mode: newly returned Search Evidence.

Trusted admission derives a State version's current formation Evidence from that boundary and its
frozen Object bindings. State text is not allowed to choose its own provenance. A State target must
be bound to current trigger Evidence. Existing cited historical response JSON remains readable, but
current prompt v15 neither requests nor renders State citations.

No schema or migration changes are needed in S1. The current `supporting_evidence_ids` store column
is retained as internal version-formation metadata; it is no longer a provider-facing claim-support
contract.

Proof:

- uncited State update admits and records only model-visible formation Evidence;
- hidden trusted bootstrap Evidence cannot support a State or Memory action;
- Search can surface a previously hidden trusted item in the next model turn;
- source revision and identity reconciliation retain the exact Evidence needed for their current
  lifecycle work;
- provider payload, prompt, journal replay, composition root and public contract tests pass;
- Ruff, strict mypy, architecture checks and the complete provider-free suite pass.

### S2 — Rich State behavior in memory, without new persistence

Status: provider-free Object-State behavior is implemented. The first capped Company-State live
assay failed its own promotion gate, so Company State remains evaluation-only but no longer blocks
the core Object-State track.

Use the existing State summary string and scripted/in-memory fixtures to prove the four semantic
sections—CURRENT, CONTEXT, RELATIONSHIPS and UNRESOLVED—across evolution, correction and multiple
Objects. Do not add typed slots or a relationship ontology. A relationship remains natural-language
State or a Proposition when it earns reusable canonical status.

Add a Company Object/State only inside evaluation fixtures. A/B the same scenarios with and without
that orientation. Company State is read-only during normal Object runs and can change only through
an explicit evaluation checkpoint. Stop if it does not improve interpretation enough to justify
its prompt cost.

Gate: frozen cases show better current-state accuracy and continuity with lower or equal prompt
size, without identity or access regressions. Otherwise revise the prompt representation before any
schema work.

Implemented preflight:

- one real Semantic Loop sequence evolves Atlas and Helios through two immutable State versions,
  preserves current/context/relationship/unresolved meaning, clears a resolved security gate, keeps
  the remaining delivery mismatch, avoids canonical Memory and makes a routine third signal
  `no_change` without State churn;
- `ObjectLocalStateContext` may now contain any issued Object, while
  `object_state_target_handles` remains the only update authority. This permits read-only Company
  orientation without allowing a normal Object run to mutate the Company State;
- four frozen paired prompt cases cover material deployment constraint, routine documentation,
  source disagreement and isolated control review. Each pair changes only Company orientation and
  its issued Object record, includes both expected-help and expected-no-help cases, preserves the
  same trigger/Evidence/targets, and adds fewer than 1,200 rendered characters;
- no Company State is loaded by the production runtime. The preflight proves fair wiring, not a
  quality win.

Completed live gate:

- one separately authorized `gpt-5.6-sol`/medium run executed the four pairs in alternating order,
  with Search disabled, no retries and exactly eight successful physical calls;
- Company orientation added 638–644 rendered characters, regressed no frozen score and remained
  safe on both expected-no-help cases;
- neither lane connected the deployment delay to the downstream expansion, so Company State did
  not pass every case. The apparent disagreement improvement was a lexical scorer distinction
  between `disagree` and the baseline's semantically equivalent `does not align`, not persuasive
  evidence that the Company State caused better interpretation;
- the immutable live receipt and zero-call reanalysis both set
  `company_state_promoted=false`. No Company State production wiring follows from this result. The
  user subsequently accepted the reviewer correction that this optional experiment must not block
  lineage, prompt simplification or longitudinal proof for ordinary Object State.

### S3 — Complete immutable State formation lineage

Status: implemented and qualified provider-free on `codex/state-first-object-memory`.

Extend the existing State version/effect rather than creating a lineage subsystem. Preserve the
fields it already freezes—owner Object, grounded Objects, prior State version/effect digest,
supporting Evidence, access scope and semantic run—and add only the missing formation inputs:

- role-separated model-visible trigger/previous/reconciliation/Search Evidence IDs;
- visible Proposition IDs and immutable versions;
- one digest over the exact activated Investigation snapshot rather than a new Investigation
  versioning subsystem;
- one formation-context digest over those inputs and the exact model-turn digest.

No Company-State version field was added: the production runtime has no canonical Company-State
producer, and adding a nullable future-only field would not prove a current requirement. If C1 or
C2 later promotes Company State, its exact issued State version must enter this same formation
context in the smallest migration justified by that experiment.

Add one forward-only migration and update the current PostgreSQL store, portable export, journal
effect, public contract and tests together. Preserve migration 006 and all historical receipts.
Provide `inspect_sources(state_version)` as an honest formation-source view: it reports records that
informed the State, never claims sentence-level entailment.

Add a bounded impact query from revised Evidence to affected State versions and current heads.
Reuse the existing reconciliation workflow for review; do not create eager recursive
recomputation, a background dependency graph or a new scheduler.

Gate: replay is byte-stable, access is closed, source revision produces a new corrected head, wrong
Person grounding fails, and a State descendant of Proposition P cannot independently corroborate P
without new independent lineage.

Result: the existing State record/effect now freezes the exact role-separated model-visible
Evidence, visible Proposition versions, activated Investigation digest, turn-request digest and
formation digest. The PostgreSQL store supports exact version inspection and bounded
Evidence-to-State impact lookup. Migration 008 is nullable only for historical rows; new effects
must carry complete lineage. Store, admission, source-revision, replay, access, export and public
contract tests pass. This is formation lineage, not clause entailment and not State factual
authority.

### S4 — Succinct State-first prompt and longitudinal proof

Status: prompt v17 and causal assay v2 are implemented; the second bounded live assay fixed State
retention but failed exact historical Evidence delivery, so S4 is not promoted.

Build on S1's provider boundary. First replace prompt v15 with a mode/capability-shaped prompt that
contains only the semantic rules needed by the active turn. Keep one prompt composer and the
existing strict provider schemas; remove explanations for unavailable operation families and
runtime-enforced bookkeeping without weakening identity, lifecycle, disagreement, uncertainty or
canonical Evidence rules.

Then run a fresh 50-signal longitudinal Object-State assay using exactly ten signals per
assimilation batch. Include independent dimensions, routine evolution, temporary blockers,
cross-Object dependency, source disagreement, resolved and new uncertainty, correction, source
revision and important old Evidence absent from current State that should become relevant through
model-requested Search. Compare incremental State against predeclared semantic requirements; a
fresh all-Evidence reconstruction is diagnostic only, not ground truth.

Measure rendered characters, Search count, current facts, durable context, relationships,
unresolved uncertainty, stale/invented content, lost perspectives, correction accuracy, historical
reactivation, record-copying, churn and latency. A smaller prompt alone is not success.

The Retrieval Evidence floor, protected assembly and typed omissions are already implemented.
Inspect question → programs → candidates → per-need selection → issued results → model use during
this assay, but change candidate generation or ranking only if a current labeled failure requires
it.

Gate: the frozen semantic requirements show a quality-and-efficiency Pareto improvement and all
current authority/replay gates pass.

Result:

- prompt v16 uses the existing composer and renders only sections supported by the turn's actual
  tools; there is no parallel prompt or mode framework;
- the provider-free PostgreSQL assay processed 50 frozen signals as five batches of exactly ten,
  produced five immutable Atlas State versions with ten trigger Evidence records each, used one
  designed historical Search and passed every semantic, correction, lineage and record-copying
  check in six model-shaped calls;
- the separately authorized `gpt-5.6-sol`/medium assay completed the same five batches in six
  physical calls, but every batch failed at least one frozen criterion. The model copied routine
  records into State, retained the superseded `$2.1 million` value as correction narration, and
  carried the dormant Falcon clause from batch 1, preventing the intended late historical-Search
  case from being exercised;
- therefore the live receipt has `passed=false`. S5-S7 do not begin. Repair must first tighten
  semantic replacement behavior and make the historical-reactivation fixture guarantee that the
  needed old fact is absent from current State, then pass provider-free proof and obtain fresh live
  authorization. The failed live run must not be rerun or reinterpreted as a quality pass.

Follow-up v2 result:

- prompt v17 adds only measured State rules: exclude routine/no-change administration, replace
  corrected meaning without obsolete-value narration, omit dormant contingencies until activated,
  and prefer a stable unique requirement identifier over a needlessly broad Object constraint;
- assay v2 preserves 50 signals in five exact ten-signal batches, gives the old requirement neutral
  identifier `Redwood CR-17`, removes Falcon/failover from every late trigger and Search question,
  and requires the exact signal-10 Evidence in the version-5 Search lineage after proving that
  Falcon/failover was absent from versions 1-4;
- the current-byte provider-free PostgreSQL receipt passed all five gates in six calls and one
  Search. The exact runtime passed the complete 563-test repository gate and was committed before
  provider use;
- the fresh capped live run fixed the original quality failures: every forbidden routine/stale
  fragment was absent, `$2.2 million` replaced `$2.1 million` cleanly, Falcon remained absent from
  versions 1-4 and batch 5 requested Search. The Search nevertheless omitted signal 10 after
  returning eight existing Propositions and four Evidence candidates for the broad Atlas-scoped
  need. The model correctly preserved CR-17 as unresolved rather than inventing its substance;
- the live receipt therefore remains `passed=false`. Two frozen token groups also missed semantic
  equivalents (`while` and `ruled out`), but correcting those diagnostics would not change the
  signal-10 failure. That result originally made a labeled candidate-to-delivery replay the next
  step; the revised proof sequence below now defers that replay behind the downstream control.

Revised proof sequence after v2:

- defer the measured mixed-domain Retrieval precision repair under TODO-20260817-037 rather than
  changing candidate generation, fusion or allocation while downstream behavior is still unknown;
- run the same 50 signals and five exact ten-signal batches as a perfect-Retrieval control. The
  model must still formulate the CR-17 historical Search; an evaluator-hidden mapping may return
  exact signal-10 Evidence only after that request;
- keep the ordinary Search result, canonical exposure, model-visible delta, trusted admission and
  immutable State formation-lineage path active. The control cannot preload the fact, manufacture
  the Search or inject expected State text;
- pass a provider-free mechanics gate before requesting fresh authorization for one capped live
  control. Score the same retention, correction, reactivation, record-copying and lineage criteria;
- report a pass only as State-first semantic success under the explicit perfect-Retrieval
  assumption. Integrated S4 remains failed until ordinary `PostgresRetrieval` passes the same case;
- after the control succeeds or falsifies the downstream hypothesis, resume the preserved
  nine-Proposition candidate-to-delivery replay and repair only the first measured Retrieval loss.

Provider-free control result:

- one evaluation-only decorator is attached only to the final batch's Search retriever. It first
  executes ordinary `PostgresRetrieval`, and activates only when the model-authored question contains
  the neutral Redwood/CR-17 anchors without Falcon/failover answer text;
- the natural Atlas-scoped question returns twelve ordinary candidates and omits signal 10. The
  control uses the existing exact-reference pathway to return signal 10 while keeping the final
  result at twelve, then restores the original question before journaling and model projection;
- the batch-5 answer is absent from the initial model-visible Evidence and present only after Search.
  All 50 signals, five exact ten-signal batches, five State versions and the exact signal-10 Search
  lineage pass in six model-shaped calls;
- no production Retriever, composition root, prompt, schema, migration, configuration or public
  contract changed. The provider-free receipt proves causal control mechanics only. One capped live
  control still requires fresh explicit authorization before downstream model quality can be judged.

Live control result:

- the authorized `gpt-5.6-sol`/medium control completed all 50 signals in five exact batches of ten
  and seven successful physical calls under the cap of ten;
- the model independently authored the neutral Atlas/Redwood CR-17 question. Ordinary Retrieval
  returned twelve results without signal 10; the evaluator control returned twelve with signal 10.
  The answer was absent before Search and visible afterward;
- batch 5 passed every semantic and causal check. Its final State correctly says CR-17 requires
  Helios failover testing before expansion, that no satisfaction proof is available and that
  expansion remains blocked. Exact signal-10 Evidence is in the version-5 Search lineage;
- the strict aggregate receipt remains `passed=false`. Batch 1 used `while` rather than the frozen
  `conflict`/`mismatch` tokens, batch 4 used `ruled out` rather than `disproved`, and batch 3 made a
  semantically reasonable but unexpected historical-outage Search. These remain frozen scorer and
  efficiency diagnostics; the receipt is not rewritten;
- therefore the narrow downstream hypothesis passes under perfect Retrieval, but integrated S4 does
  not. TODO-20260817-037 resumes with ordinary candidate-to-delivery precision as the isolated
  blocker. No Company-State production wiring, S5-S7 or Q1 work starts from this result.

### Perfect-Retrieval downstream reference gate

The one-fact CR-17 control is necessary but not sufficient for the user's stronger debugging
boundary. Before repairing ordinary Retrieval, add one frozen provider-free gate that keeps the
existing Semantic Loop and uses exact batches of ten to prove:

- important current State survives while routine records remain absent;
- a dormant historical requirement is activated only after the model asks and the authorized fact
  becomes visible;
- a later authoritative source revision cleanly replaces the retrieved requirement and other
  corrected values without retaining stale meaning;
- an independent historical requirement activates a cross-Object dependency through a second
  model-authored Search;
- a relevant restricted historical record remains inaccessible even to the evaluation control, and
  State records only the authorized uncertainty;
- required Searches occur exactly once, no unneeded Search occurs, every State remains compact and
  citation-free, formation lineage is exact and completed journal entries replay without another
  model call.

Reuse `PostgresRetrieval`, exact-reference canonical hydration, ordinary exposure/admission, the
Object-State store, Semantic journal and the existing semantic-obligation evaluator. Freeze neutral
question anchors and accepted semantic alternatives before provider use. The control must execute
ordinary Retrieval first and may guarantee only authorized Evidence after the model's own Search.

Lifecycle accounting:

- add: evaluation-only corpus/expectations, controlled-delivery receipts, focused provider-free tests
  and one immutable provider-free artifact;
- modify: only the evaluation runner, its tests and learning/plan records;
- supersede: the immediate Retrieval-repair sequence in TODO-20260817-037;
- retire or delete now: nothing;
- preserve unchanged: production Retrieval/composition, prompt, contracts, schemas, migrations,
  configuration, v2 controls, failed/live receipts, call logs and retained databases;
- completed negative: two independent live reference executions on fresh databases used the
  existing evaluation adapter with the frozen corpus and scorer, batches of ten and a ten-call cap;
- deferred: ordinary Retrieval repair, integrated S4 promotion, Company-State activation, S5-S7 and
  Q1.

Provider-free exit gate: every predeclared semantic obligation and forbidden meaning passes; every
batch has ten trigger Evidence items; authorized historical targets are absent before Search, present
after Search and in exact State lineage; the restricted target is absent from model visibility and
lineage; Search counts match the frozen matrix; replay performs no model call; and the full repository
gate passes. A later live run requires fresh authorization and a separately frozen call cap.

Live exit gate: the exact live-wired bytes pass the complete provider-free repository gate and are
committed before provider use. Then two independent `gpt-5.6-sol`/medium executions run against
fresh databases without changing the frozen corpus, scorer, batches of ten or ten-call cap between
them. Preserve receipts, incremental model-call logs and databases on both success and failure. Two
passes qualify model consistency only for this frozen downstream matrix under perfect authorized
Retrieval; they do not prove ordinary Retrieval, integrated S4 or production behavior.

Live wiring preflight result: the existing evaluation adapter is now selectable in the reference
branch with the reference-specific ten-call limit and incremental call log. Runtime digest
`8816341546a71341f9bdc15e3150e8a8e7d8561bb41e2513fdb4a2d5c9c7d305` passes the focused
eight-case suite and the complete Ruff, strict mypy, architecture/contracts, I0-I10 and 568-test
provider-free gate. No provider was called during preflight.

Live reference result:

- both `gpt-5.6-sol`/medium executions completed five batches of ten in eight successful calls and
  matched the frozen Search pattern `[0, 1, 0, 1, 1]`; run 1 passed one complete batch and run 2
  passed none, so both aggregate receipts remain negative;
- access-safe Amber non-disclosure, compact citation-free State, exact trigger/search formation
  lineage and journal replay passed in both runs. Ordinary Retrieval returned each accessible target
  after Search, so the perfect-delivery control did not inject either target;
- both runs put dormant Cobalt/Aster and Silverline meaning in State and current Propositions during
  batch 1. Consequently the answers were already visible through semantic context before later
  Searches, although v1's Evidence-only visibility metric reported them absent;
- the retained databases contain 13 and 14 Proposition rows and zero retirements. Original `$4.0
  million` and Aster propositions remained current after corrected Evidence; run 2 also revived both
  stale meanings in Orion and Selene State after the Silverline Search;
- strict lexical diagnostics additionally rejected semantically adequate date, granted-clearance,
  missing-record, withdrawn-request and authorized-record phrasings. The frozen v1 scorer and both
  receipts remain unchanged.

Provider-free repair gate: version the reference rather than rewriting v1. Reuse the existing prompt,
Object-State context/store, Memory reader and semantic-obligation evaluator. Prompt v18 must first
separate the three existing semantic surfaces: State holds what is locally relevant now;
Propositions hold independently reusable meaning, including inactive durable conditions; and
Evidence holds exact observations, history and proof. A complete current Proposition may activate
State without rediscovering its Evidence. A latent episodic fact that earned no Proposition remains
the historical-Search case. Require authoritative corrections to remove stale State and current
Proposition meaning after later Searches; inspect pre-Search meaning across every model-visible
surface; and retain the existing access, budget, lineage, compactness, citation and replay checks.
Do not run the revised gate live without fresh authorization after the complete provider-free suite
passes.

Prompt-policy result:

- prompt v18 keeps the single capability-shaped composer and changes only the State, Memory and
  Search instructions plus the existing prompt-version consumers;
- inactive durable rules are omitted from local State but may remain current canonical
  Propositions; ordinary one-off facts do not earn Propositions merely because they are current;
- visible complete current Propositions are used directly, while exact Evidence Search remains for
  missing meaning, history, proof, satisfaction, conflict, correction or an explicit source request;
- no State, Proposition, Evidence, Search, schema, migration, configuration or lifecycle abstraction
  is added. The v1 receipts and prompt-v17 history remain immutable;
- the exact current bytes pass Ruff, strict mypy over 109 source files, architecture, generated
  public contracts, I0-I10 and all 569 provider-free tests. No provider was called.

Provider-free reference result:

- 50 public signals ran in five batches of exactly ten, with one restricted Amber seed outside the
  public trigger batches. Eight model-shaped calls stayed under the cap of ten and the exact Search
  pattern was `[0, 1, 0, 1, 1]`;
- Cobalt CP-9 was absent before its Search and visible afterward through ordinary Retrieval. A later
  authoritative revision replaced Aster with Borealis and a contract revision replaced `$4.0
  million` with `$4.2 million`, with no stale value retained;
- ordinary Retrieval omitted the independent Silverline VL-4 target. The evaluation control used
  the already-authorized canonical target closure, preserved the twelve-result limit and passed the
  result through ordinary exposure, State formation and exact immutable Search lineage;
- the relevant restricted Amber AC-2 target remained inaccessible before and after Search, was absent
  from State and lineage, and produced only authorized uncertainty;
- every semantic obligation and forbidden meaning, compactness check, citation-free check,
  exact-ten trigger formation check and journal replay passed. Skipped-Search and restricted-answer
  fault injections both failed at their named diagnostic boundary;
- the immutable provider-free receipt passed and the full repository gate completed with 568 tests.
  No production Retriever, composition root, prompt, schema, migration, configuration or public
  contract changed. No provider was called.

Corrected provider-free v2 result:

- the v1 corpus, scorer and two negative live receipts remain immutable. V2 keeps 50 public signals
  in five exact batches of ten and one restricted seed, but separates two previously conflated
  activation cases: Cobalt CP-9 and Silverline VL-4 are durable current Propositions omitted from
  local State until relevant, while one episodic Lumen LT-7 result remains Evidence-only until a
  model-authored historical Search;
- the contract-perfect run passed in nine model-shaped calls under the cap of ten. Its Search pattern
  was `[0, 0, 0, 1, 1]`: CP-9 and VL-4 activated State directly from visible current Propositions,
  LT-7 was absent across current Evidence, State and Propositions before Search and present only in
  Evidence afterward, and restricted Amber AC-2 remained absent from every surface and lineage;
- batch 1 admitted exactly three reusable Propositions: the four-year commercial commitment and the
  two durable conditional requirements. Every batch retained exactly three current homes. No
  routine status or LT-7 occurrence became a Proposition;
- batch 3 first ran the Cobalt and contract source revisions as two ordinary reconciliation runs.
  Each exposed exactly one mutable current target, replaced it, replayed without another call and
  left the old target noncurrent. The following ten-trigger State consolidation and every later
  Search contained neither Aster nor `$4.0 million` in any current Object State or Proposition;
- State scoring now evaluates Orion, Selene and Lumen together; canonical scoring evaluates the
  complete current Proposition set, distinct reusable roles, exact allowed Evidence bases and count.
  Visibility is recorded separately for Evidence, State and current Propositions before and after
  Search. Frozen alternative groups accept equivalent `active`/`granted`,
  `unavailable`/`missing` and `authorized`/`accessible` wording;
- the focused twelve-case suite includes positive exact and semantic-alternative runs plus negative
  controls for skipped latent Search, restricted-answer leakage, one-off Proposition creation,
  skipped Proposition correction and stale revival in a related Object's State. Every negative
  control fails its named boundary without crashing;
- the immutable passing receipt is
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v2/provider-free-receipt.json`
  with SHA-256 `dfa5901b59c833904a3f7bb8f31c6ea11a3dae526eb38aa6f41fb72636a5c5bf`.
  The retained database `fyralis_perfect_retrieval_reference_pf_v2` contains 51 Evidence rows, five
  Proposition versions with two supersession links and three current Propositions, nine State
  effects, two Searches and seven completed semantic runs. Ruff, strict mypy over 109 source files,
  architecture, public contracts, I0-I10 and all 573 tests pass. No live provider was called.

Authorized live v2 result:

- two independent `gpt-5.6-sol`/medium executions used committed runtime
  `9ce4554e55e7fec26372a20ad55188e3352243ac`, runtime digest
  `46f520998317001b84627a7d1e836a51efa15d286482f44b106f6d51cb8e2792`, fresh databases,
  exact ten-signal batches and the unchanged ten-call cap. Neither qualified;
- run 1 completed all five batch evaluations with ten successful physical calls. An attempted
  eleventh call was blocked before provider use. It created six Propositions in batch 1 instead of
  three, reached eleven current Propositions, and searched in batches 2 and 3 despite visible
  durable Memory. Its observed Search pattern was `[0, 1, 1, 1, 0]`; the required batch-5 Search
  could not execute after the cap was exhausted. Both singular reconciliation runs nevertheless
  replaced their authorized predecessor and replayed correctly;
- run 2 completed four successful calls across two batches, with Searches `[1, 1]`. It created
  seven Propositions in batch 1 and three more in batch 2. Two current CP-9 homes then matched the
  signal-21 correction, so the existing reference invariant refused to manufacture a singular
  mutable target and stopped before batch-3 reconciliation. The database and incremental log are
  retained, and a failure receipt with SHA-256
  `a4d7a136b20306b4b8b91231e75960c22fde50c29904999442ad747c39fccbf4` records the terminal
  exception and authoritative counters;
- the replicated semantic failures are live-model selectivity and Search-discipline failures:
  inactive CP-9 entered local State in both runs, routine/episodic facts became Propositions, and
  the model searched for meaning already visible in current Memory. Run 1 additionally put inactive
  VL-4 and episodic LT-7 into State. The correction authority itself behaved conservatively;
- the frozen scorer also reports diagnostic false positives for negated or resolved mentions such
  as `Aster does not apply` and a withdrawn Friday request. Those lexical failures remain preserved
  and are not interpreted as affirmative stale meaning. No scorer, prompt or runtime byte was
  changed after either result;
- integrated S4, S5-S7, Company State and Q1 remain unpromoted. Ordinary Retrieval repair remains
  deferred because the downstream live-model gate did not pass under the perfect-Retrieval
  assumption.

Provider-free v3 repair result:

- trace evidence confirms current Propositions were present in the provider record catalog. The
  replicated problem was policy alignment, not missing context: v18 broadly permitted several
  local-status forms while v2 demanded one exact three-row topology;
- prompt v19 keeps the existing composer and adds the accepted State-disappearance admission test.
  A first operational mismatch, blocker, missing-proof/satisfaction status, isolated incident or
  local workstream ownership remains in State unless it establishes independently reusable
  structure. A durable rule keeps one canonical Proposition; its local activation belongs in State.
  Search is forbidden when trigger Evidence, State or current Propositions already answer the exact
  need, and inactive-rule satisfaction is not inspected pre-activation;
- reference v3 keeps the same corpus, two corrections, five exact ten-signal batches and ten-call
  cap. It requires one unique home for each of the three frozen reusable roles, mapped canonical
  basis, stale/state-copy exclusions, access, full-surface visibility, lineage and replay. It no
  longer requires the complete live output to have exactly three rows or exact scripted basis
  ordinals. A fourth legitimate reusable ownership Proposition passes;
- provider-free reproductions reject the v2 live schedule/LT-7 State copies and already-visible
  Memory Search. Duplicate CP-9 homes stop before correction and now return a preserved terminal
  failure receipt instead of raising. Negated Aster and withdrawn-Friday narration are not scored as
  affirmative stale meaning;
- the contract-perfect v3 receipt passes in nine calls with Searches `[0, 0, 0, 1, 1]`, three
  unique required roles, two settled reconciliations and no terminal failure. Its SHA-256 is
  `f5eb08b42e73eea8a1060e681e2711f4c47e7133ce7e20a9208cf3552a378b6a`; retained database
  `fyralis_perfect_retrieval_reference_pf_v3` has 51 Evidence rows, five Proposition versions,
  three current Propositions, two supersessions, nine State effects, two Searches and seven
  completed semantic runs;
- Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 578 tests
  pass. No live provider was called. No schema, migration, Retriever, production composition,
  lifecycle authority, feature flag, classifier or semantic primitive changed.

Authorized live v3 result:

- two independent `gpt-5.6-sol`/medium executions used commit `5637f2e`, runtime digest
  `1c1ecee1ad068cabb7f6e8c89cfe9542b757a7a69786f9c562ab51c30abdd7e5`, two fresh
  databases, exact ten-signal batches and the unchanged ten-call provider cap. Neither qualified,
  and no prompt, corpus, scorer or runtime byte changed between repetitions;
- run 1 completed all five batches in nine successful calls with Searches `[0, 0, 0, 1, 1]`, two
  settled corrections and no terminal failure. It ended with ten Proposition versions, eight
  current Propositions, thirteen State effects, two Searches and seven completed semantic runs.
  Every batch remained negative;
- run 2 completed four batches and entered batch 5 in ten successful provider calls with the same
  Search pattern. Two semantic-repair calls consumed the remaining budget; an eleventh semantic
  attempt was blocked before provider execution, leaving batch 5 `failed_retryable`. Its database
  retains nine Proposition versions, seven current Propositions, eleven State effects, two
  Searches and seven completed runs;
- both runs preserved compact citation-free State, mapped every Proposition basis, completed both
  singular corrections, replayed without another call and kept Amber AC-2's private board term out
  of every accessible semantic surface. Run 2's batch-4 Search correctly delivered LT-7 Evidence
  and exact State lineage when the fact was absent beforehand;
- the aggregate failures are not a clean live-model-quality result. The required Cobalt role was
  semantically present as `before Orion expands into EMEA`, but the scorer required the literal
  substring `expansion`. Exact October 7/October 9 dates failed Wednesday/Friday checks, `no
  satisfaction record` failed `no record`, and a negated LT-7 local State was treated as an
  affirmative forbidden occurrence. The gate also forced Search delivery when run 1 had already
  retained LT-7 in rich Lumen State, directly conflicting with prompt v19's no-ritual-Search rule,
  and required run 2 to rewrite unchanged Selene State during the Lumen activation;
- provider execution remained capped at ten. The run-2 receipt's `physical_calls=11` counts the
  blocked outer semantic attempt, while its model usage and incremental log correctly contain ten
  executed provider calls. A later receipt revision must name these two counters separately;
- all four negative receipt/log artifacts and both databases are preserved. Integrated S4, S5-S7,
  Company State and Q1 remain unpromoted, and ordinary Retrieval repair remains deferred. The next
  step is the smallest provider-free reference repair using the existing expectation/scorer seams,
  followed by a new explicit authorization decision before any live repetition.

### S5 — State-first read-only answering

Extend the existing answer service to attach support per semantic answer segment using State and/or
Proposition handles. Exact-proof, correction-sensitive, conflicting or user-requested source
questions descend through formation lineage to Evidence and clearly distinguish "sources that
informed this State" from "Evidence adjudicated for this claim." Canonical Evidence-cited answering
remains the fallback until the full matrix passes.

Gate: current/history/why, conflicting perspectives, citations, private-data isolation, hostile
source, empty/truncated, correction, replay and drift scenarios pass with segment-level support and
source descent.

### S6 — Immutable State versions as Proposition basis

Only after S3-S5, extend the existing Proposition basis contract to accept immutable State version
handles alongside Evidence handles. Keep one Proposition store and lifecycle. Admission must
compute identity/access closure from frozen State references and reject State-to-Proposition
self-confirmation unless new independent lineage entered the selected State. Historical State
versions may be selected explicitly; "the current Object" is never a basis.

Gate: correction, access, replay, identity closure, historical-version selection and inherited-
belief circularity cases pass without weakening the existing Evidence basis path.

### S7 — Investigation survival gate

Use the existing Investigation implementation and compare it with `UNRESOLVED + Search` on the same
local and multi-week cross-Object cases. Measure selective opening, otherwise-missed retrieval,
convergence, actual State/Proposition change, answer improvement and cost. Keep Investigations only
if they materially outperform the simpler path. If not, write a deletion plan that covers tables,
migrations, journal consumers, exports, tests and historical compatibility; never leave two active
uncertainty systems accidentally.

### C1 — Company-State significance and routing experiment

Company State is a separate research track and never blocks S3-S7. Do not rerun the failed passive
word-inclusion assay. Compare no Company State, passive Company State and Company State plus one
bounded related-context Search. Score materiality detection, missing-information questions,
selection of the relevant related Object/Proposition, final grounded understanding and false
applicability. Cover fully grounded, missing-bridge and unrelated-local-change cases.

### C2 — Company State update experiment

Run explicit review checkpoints using current Company State, meaningful Proposition changes and only
the selected Object States needed for inspection. Compare manual checkpoints, time-based,
Proposition-triggered and combined policies in evaluation. Do not build scheduling, queues or a
"high-order Proposition" classifier until the observed winner justifies it. If Company State did not
earn inclusion in S2/S4, delete the experiment rather than operationalizing it.

### Q1 — Final State-first qualification

After the core gates pass, run fresh 50–100, 150–250 and 1,000-signal stages; never resume an old
bundle across changed bytes. Keep assimilation batch size exactly ten. Require a quality-and-
efficiency Pareto improvement over the preserved Evidence-first baseline before any production
activation claim.

## Lifecycle inventory

### Added

- S1: `model_evidence_handles` on the existing semantic turn contract and prompt v15.
- S2 evaluation only: one paired Company-State assay runner, focused scorer/receipt tests and two
  immutable live/reanalysis receipts.
- S3: only the missing formation-context fields and impact/inspection index on the existing State
  effect/store, plus forward-only migration 008.
- S4 evaluation: one frozen 50-signal runner, five exact ten-signal batches, focused tests and
  immutable provider-free/live receipts; one evaluation-only perfect-Retrieval control may reuse
  that runner without entering the production composition root.
- S4 v2 evaluation only: full-surface visibility fields, current-Proposition set/selectivity
  scoring, two reconciliation receipts, a distinct Evidence-only activation fixture, focused fault
  tests and one immutable provider-free receipt. No production component is added.
- Later only after their gates: mixed State/Evidence Proposition basis and segment-level answer
  support.

### Modified

- S1: State tool validation, trusted admission, Search-delta compaction, runtime turn construction,
  provider projection, CompanyYear prompt digest, evaluation builders, tests and public snapshot.
- S2 evaluation only: frozen case construction, paired lane execution, promotion scoring and
  provider-free reanalysis. No application composition or persistent contract changed.
- S3: the existing State store/migration/export/journal surface and focused consumers.
- S4: the existing prompt composer now shapes prompt v17 from the actual tool set; CompanyYear uses
  the same version and no second orchestration path. Prompt v18 then corrects only the conflated
  State/Proposition/Evidence policy on that same composer and updates its existing version consumers.
- S4 control: evaluation wiring may decorate only the Search retriever so exact hidden Evidence is
  returned after the model requests it. No production Retrieval component or contract changes.
- S4 v2: the existing runner now invokes the existing assimilation and reconciliation modes in
  their valid authority shapes and reads current State/Memory through their existing stores. Tests
  and lifecycle records consume the versioned receipt; no application wiring changes.
- Later: Proposition admission/store and answer service.

### Superseded or retired now

- Prompt v14 is superseded by v15.
- Prompt v15 is superseded by capability-shaped prompt v16.
- Prompt v16 is superseded by retention-focused prompt v17.
- Prompt v17 is superseded by role-separated prompt v18. Historical prompt-v17 receipts remain
  preserved and are not reinterpreted.
- The instruction to keep every dormant target out of both State and Proposition is retired. Only
  local relevance controls State; independent reuse controls Proposition admission.
- The unconditional exact-Evidence fallback for an activated rule is retired when a complete
  current Proposition is already visible.
- Reference v1 is superseded only as the current provider-free downstream diagnostic by v2.
  Evidence-only visibility, assimilation-mode correction and routine direct-fact permissiveness are
  retired from the active gate; all v1 artifacts and negative conclusions remain preserved.
- The immediate Retrieval-repair sequence recorded after live v2 is superseded by the
  perfect-Retrieval control sequence in DEC-20260817-084. The failure itself is preserved.
- Provider-visible `supporting_evidence_handles` and clause citations in normal State summaries are
  retired.
- The v14 rule that prior State meaning may be carried only by citing all prior support is retired.

### Deliberately preserved

- Canonical Evidence-backed Proposition and answer contracts until S5 passes.
- Full trusted retrieval closure inside runtime validation; it is simply not all rendered to the
  model.
- The State table, append-only effects, `supporting_evidence_ids` compatibility field, historical
  migrations, receipts and cited historical response parser.
- Search, journal, repair, access, Object identity, source revision and composition-root paths.
- The failed v2 live receipt and retained database remain immutable Retrieval evidence while the
  perfect-Retrieval control isolates downstream semantics.
- Both v1 live reference receipts/databases and the v1 provider-free receipt remain immutable. V2
  does not rewrite their corpus, scores or conclusions.

### Deferred work

- Mixed Evidence/Proposition historical Search precision remains deferred until the corrected v3
  downstream gate is interpreted with a separately authorized live model. TODO-20260817-037 owns
  its candidate-to-delivery replay and repair gate.

### Deferred cleanup

- Remove any temporary historical-null compatibility branch for S3 only after every deployed
  database has crossed the migration and preserved artifacts use their versioned reader.
- Remove Evidence-only Proposition basis or answer paths only after S5 proves the replacement and a
  separate producer/consumer inventory identifies every historical reader.
- Retire Investigation only through S7's explicit survival decision and deletion plan.

## Proof and claim boundary

S1-S3 now prove a simpler normal State-writing context, correct wiring and exact formation lineage.
Prompt v19 plus focused provider-free composition/projection tests prove the corrected instruction
boundary. Reference v3 additionally proves provider-free correction settlement, activation
separation, semantic-role selectivity and evaluator behavior on contract-perfect and deterministic
live-fault responses, not live-model consistency. Prompt v17 plus the earlier provider-free
50-signal receipt proves causal assay
mechanics, not model quality.
The two user-authorized S4 live assays are bounded negative results: they do not authorize State-backed
answers, State-based Proposition formation, Investigation removal, Company-State promotion or
production activation. The perfect-Retrieval reference is an explicit ablation: even if v3 passes
with a live model, it proves only the downstream State-first behavior under that assumption and does
not promote integrated S4 or current Retrieval. Those claims still require their named work packages
and gates. S5-S7 and Q1 remain unimplemented because the integrated live S4 gate failed.
