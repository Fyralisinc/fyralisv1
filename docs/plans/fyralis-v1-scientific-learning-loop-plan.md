# Fyralis v1 scientific Learning loop

Status: implemented and provider-free qualified on 2026-08-28. The first bounded live semantic
qualification completed and rejected promotion; comparative-role semantics and response-reference
repeatability remain focused blockers before retained-corpus shadowing or scheduling.

## 1. Goal

Replace the current fixed-cohort, single-shot Learning behavior for new production callers with the
smallest loop that can discover and test reusable company understanding:

```text
bounded changed-State frontier
        -> candidate discovery batch
        -> durable hypothesis seeds
        -> one seed tested independently
        -> optional bounded Search
        -> falsify or narrow
        -> NO_CANDIDATE | INVESTIGATION | LEARNED_BELIEF
```

The core rule is: form a falsifiable theory, then try to break it. Assimilation remains the writer
of narrow observed State. Learning reads observed histories broadly enough to compare episodes but
writes at most one terminal result for one hypothesis.

## 2. Deliberate non-goals

This change does not add another memory primitive, ontology, embedding index, semantic verifier,
second reasoning model, background daemon or automatic scheduler. It does not change Evidence,
observed Object State, Retrieval, Investigation or synthesized-State persistence. It does not
delete or reinterpret historical Learning v2 batches or receipts.

## 3. Two different batches

Assimilation batches facts that arrived together. Learning uses two smaller semantic units:

1. A discovery frontier contains 3-64 newly changed observed State-entry versions. One model call
   accounts for every member exactly once by assigning it to at most four candidate seeds or
   dismissing it.
2. A hypothesis context contains one seed and at most twelve independent Object trajectories.
   That seed is tested alone, so unrelated candidate judgments do not compete in the same call.

The durable seed queue separates cheap broad discovery from deeper testing. A completed first seed
cannot starve later queued seeds.

## 4. Contracts and trusted boundaries

The v3 public contracts live in `semantic_loop/scientific_learning.py`:

- `LearningDiscoveryRequest/Output` describe the exact frontier partition.
- `LearningHypothesisRequest/Output` describe one hypothesis, its population, issued trajectories,
  owner candidates, active synthesized beliefs and prior Search rounds.
- `ScientificLearningFrontierRequest/Outcome` and `ScientificLearningSeedRequest/Outcome` are the
  caller-facing runtime contracts.
- `ScientificLearningModel` exposes exactly two stateless provider calls: discovery and hypothesis
  testing.

Trusted code enforces:

- exact, disjoint accounting of every frontier entry;
- only issued State versions, trajectories, Objects and owners may be referenced;
- all trajectories in a terminal decision are classified exactly once as support,
  counterexample or out of scope;
- learned support equals the exact observed State versions in the supporting trajectories;
- learned beliefs require at least two supporting trajectories and at least one non-support test;
- Investigation and learned-belief outputs have mutually exclusive shapes;
- replayed model requests, responses and Searches retain exact digests;
- access, snapshot and observed-State support are revalidated before a write.

The model may decide semantics. It may not invent authority, identifiers, persistence operations or
provenance.

## 5. Frontier discovery

`run_frontier_once` reads the next access-scoped observed State versions after the durable
checkpoint. It does not use synthesized State as independent evidence. Fewer than three meaningful
transitions return `no_work` without a provider call.

For a valid frontier, the loop records the fixed request, makes exactly one discovery call, validates
complete accounting, inserts zero to four immutable seed records and advances the checkpoint only
after the terminal discovery outcome commits. An indeterminate inflight provider call fails closed
without advancing the checkpoint.

## 6. One-seed scientific loop

`run_next_seed` claims the oldest queued or testing seed in the requested scope, unless an explicit
seed ID is supplied. It constructs initial trajectories from the seed's observed State lineages,
including bounded ADD/REVISE/CLOSE history, grounded neighboring Objects and the currently visible
synthesized beliefs that may orient but never establish the new learning.

Each seed allows at most three hypothesis calls and two Search rounds:

```text
hypothesis call 1
  -> terminal result, or concrete Search questions
real Retrieval + bounded current-State search
hypothesis call 2
  -> terminal result, or a second concrete Search
real Retrieval + bounded current-State search
hypothesis call 3
  -> required terminal result
```

Search is hypothesis-directed rather than exploratory. Each request must ask what could strengthen,
weaken, narrow or falsify the current claim. A Search may return at most sixteen Evidence items and
20,000 Evidence characters, plus at most four Objects, eight current State entries and 8,000 State
characters. The combined hypothesis context remains capped at twelve trajectories.

## 7. Terminal outcomes

`NO_CANDIDATE` records why the seed was rejected and writes no canonical understanding.

`INVESTIGATION` is used for a consequential, specific and future-resolvable hypothesis that lacks
enough support. Trusted code resolves its observed State basis to currently visible Evidence and
uses the existing Investigation store. It opens or deduplicates one bounded question; no new
Investigation datatype or lifecycle exists.

`LEARNED_BELIEF` is used only for a compact, scoped, falsifiable conclusion supported by multiple
independent observed trajectories after a real non-support test. Trusted code adapts the accepted
result to the existing shadow admission and synthesized Object-State writer. ADD, REVISE and CLOSE
therefore keep the existing ownership, lineage, access and replay rules.

## 8. Persistence and recovery

Migration 016 adds one contract-version column to existing Learning batches and one durable
`semantic_runs.learning_seeds` queue. Existing rows default to `learning-runtime-v2`; migration 017
preserves v3 and makes new frontier batches explicitly use `scientific-learning-v4`.

Seed hypothesis attempts and Searches reuse the existing `semantic_runs.runs`, `attempts` and
`searches` journal tables. The seed row stores the immutable proposal, lifecycle status and terminal
outcome. No dual writer or compatibility flag exists. The old v2 runtime remains readable and
callable only for historical replay and evaluation while new callers opt into the separately wired
scientific loop.

## 9. Composition and activation

`compose_runtime` accepts an optional `scientific_learning_model`. Supplying it wires
`PostgresScientificLearningLoop`; omitting it leaves the loop absent. The existing `learning_model`
parameter and v2 loop remain unchanged for historical canaries and retained callers.

There is intentionally no automatic schedule in this change. A caller must explicitly invoke
frontier discovery and seed testing. Production selection requires a later live quality gate and an
explicit activation decision.

## 10. Evaluation and proof boundary

Frozen `scientific_learning_v1` contains fifteen cases covering noise dismissal, independence,
support, causal overreach, counterexamples, scope, Investigation, disconfirming Search, genericity,
regime change, duplicate handling, REVISE, CLOSE, authority and queue/replay.

Provider-free PostgreSQL tests prove frontier accounting, real Retrieval/Search continuation,
NO_CANDIDATE, synthesized State, Investigation opening, access/snapshot bounds, exact replay and
queue progress. Provider schemas, fake transport, composition and migration replay have direct
tests. The five older Learning preflights are regenerated under new immutable version names because
their current-byte digests intentionally include source and migration bytes.

This proves deterministic contracts, persistence, Search transport and terminal writes. It does
not prove that a real model discovers high-quality theories repeatedly, that the loop is economical
on the retained 10,000-signal corpus, or that a production scheduler operates it.

The first live root assay preserved v1 after finding that its one-episode and association gold cases
were under-specified. Versioned v2 added exposed/unexposed comparison episodes without changing the
Learning prompt. Across six roots repeated three times, v2 made 21 physical calls: independence and
counterexample handling passed 3/3 each; the new-consequence Investigation passed 2/3; causal
weakening, disconfirming Search and duplicate lifecycle did not match the exact frozen outcome.
Review shows two defensible alternative representations—narrow noncausal Learning for the causal
case and REVISE for a materially narrowed active belief—but also one real contract boundary:
comparison controls can support an association while simultaneously constituting its falsification
test. The current mutually exclusive support/counterexample/out-of-scope roles plus retained v2
shadow admission cannot represent that dual role cleanly. Two SL08 outputs and one SL07 output also
omitted exact required references and failed before admission. Do not promote or schedule v3 until
that narrow role contract is resolved and requalified; do not alter the preserved raw receipts.

## 11. Cleanup lifecycle

Added now:

- v3 contracts/runtime/prompts;
- durable seed queue migration;
- provider and fake-provider methods;
- optional composition wiring;
- frozen benchmark, focused tests and versioned zero-call receipts.

Superseded for new Learning callers:

- fixed shared-connector cohort selection and one-shot v2 reasoning.

Preserved deliberately:

- historical v2 contracts, batches, receipts and canaries;
- existing observed and synthesized State, Investigation and Retrieval stores;
- caller-owned scheduling and every immutable failure/proof artifact.

Deferred behind explicit gates:

- a bounded live-model benchmark repetition;
- a provider-free shadow over a clone of the retained 10,000-signal State;
- scheduler/worker activation and production selection;
- eventual v2 runtime retirement after all retained callers are inventoried.

## 12. Narrow comparative-role repair

Scientific v4 replaces the terminal output's mutually exclusive support/counterexample/out-of-scope
arrays with one exact population assessment per issued trajectory. Population membership remains
exclusive, while basis, comparison, falsification-test and counterexample roles may overlap. This
changes no discovery, Search, Investigation, State writer, scheduler or memory primitive.

Prompt v4 defines population independently of the tested condition and outcome, forbids excluding
inconvenient comparisons, requires an explicit falsification target and asks what future expectation
the claim changes. Trusted code derives every basis State-version ID from the chosen trajectories.
Shadow-admission v3 adds only an explicit falsification-test set that may overlap basis; its v1/v2
payload and digest behavior remain intact.

Benchmark v4 preserves the fifteen families and introduces exact, accepted-alternative, contract-
failure and semantic-failure judgments. SL04 prefers no candidate but accepts a consequential
Investigation; SL08 alone requires Search because its decisive contrary histories are deliberately
behind that fixture; SL11 freezes a materially narrowed REVISE. SL08's corrected continuation has
equal wait rates in the condition and comparison groups. It passed three live repetitions: every
attempt searched once, found the claim falsified and returned `NO_CANDIDATE`. The immutable raw 0/3
score is separately adjudicated 3/3 because its former scorer mislabeled ordinary controls as
required falsification tests. The other five roots subsequently passed 15/15 exact in 21 calls,
making the complete selected lane 18/18 across 27 calls. Ten repetitions, generalized discovery,
retained-corpus shadowing, scheduling and production remain deferred.

## 13. Retained-corpus shadow result

The first disposable-clone assay over the sealed 10,000-signal database exposed one contract gap:
discovery could return more source versions than the twelve-trajectory hypothesis runtime accepts.
Prompt v5, the typed seed contract and strict provider schema now all enforce twelve. Trusted
validation remains unchanged and still rejects an invalid response rather than truncating it.

The corrected run processed one natural 32-transition frontier. Discovery queued three hypotheses;
the runner tested two under its explicit cap. One non-discriminating vendor-readiness theory became
`NO_CANDIDATE`, while recurrent label/check ambiguity opened an Investigation because no comparable
resolved-check control existed. No learned State was written. Replay made zero calls, the sealed
source dump remained byte-identical, and the disposable clone was removed. This proves one bounded
natural discovery/testing path, not later frontier coverage, natural Search, scheduling, deployment
or production selection.

## 14. Automatic CompanyYear pilot activation

The pilot activates the existing scientific loop synchronously after each durable CompanyYear
assimilation drain. Supplying `scientific_learning_model` to `CompanyYearCorpusExecutor.compose`
is the activation decision: the executor discovers the new observed-State frontier and processes
every seed returned by that frontier before it consumes another signal batch. The existing
twenty-signal assimilation batch remains unchanged.

Learning runs only after Evidence and observed State have committed. A Learning failure therefore
cannot roll back assimilation, does not advance the Learning checkpoint, is written to the durable
execution journal and stops the pilot instead of silently degrading it. Frontier, Retrieval
snapshot and seed identities are deterministic and journaled so completed work replays without
another provider call or State write.

This activation adds no migration, background daemon, feature flag, memory primitive, prompt or
second writer. The historical connected-cohort `PostgresLearningLoop` remains readable and directly
callable for its preserved canaries, but the pilot runner no longer selects it. The full-system gate
must report automatic frontier, seed, Search and terminal outcomes separately; a justified
`no_candidate` is valid, while a compact falsification-rich assay separately proves an admitted
learned belief and downstream delivery.

Lifecycle accounting:

- add automatic checkpoint orchestration, durable journal events and focused integration tests;
- modify CompanyYear execution and the full-system E100 runner;
- supersede explicit end-of-run connected-cohort Learning only for new pilot execution;
- preserve every historical runtime, migration, receipt and State contract;
- defer background scheduling, deployment, indeterminate-call retry policy and scale qualification.

## 15. Live automatic-pilot finding

The compact live assay did not reach discovery. Its eight falsification-rich inputs were completed
historical episodes, and the live assimilation model correctly returned `NO_CHANGE` rather than
misrepresenting them as current Object State. Scientific Learning v4 reads only observed State-entry
versions, so the automatic frontier was empty. The provider-free control passed only by mechanically
writing those episodes into State and is therefore structural plumbing proof, not semantic proof.

Preserve the current-State contract and the failed live receipt. Before another live call, define the
smallest canonical historical-observation input that retains Evidence provenance, valid and recorded
time, access boundaries and deterministic Retrieval freezing. Do not implement that input, weaken
State or rerun the assay without a separately approved lifecycle plan.

## 16. Chronological automatic-pilot proof

Historical recording remains deferred. A separate two-batch assay tests the path already present in
the product: current truth first enters State, then changes through normal revision. Eight Projects
enter active readiness review in the first width-20 batch and reach a new current readiness answer in
the second. The control must dismiss the pending-only frontier and may seed only after all eight
stable entries expose two ordered observed versions.

Development provider-free preflight v2 passes. It proves exactly eight `ADD -> REVISE` histories,
one automatic
hypothesis test over all eight two-version trajectories, one admitted synthesized belief, restart,
Retrieval/Search, access isolation, revision reconciliation, persistence and zero-call replay. It
does not prove live assimilation recall, live discovery quality, deployment or production behavior.
The clean bounded live run from commit `68cec22` passed every full-system invariant in fourteen
calls. Live State created eight approval-status and eight rollback-owner entries, revised the same
eight approval identities, and automatic Learning returned one `NO_CANDIDATE`, one admitted learned
belief and one Investigation. Quality adapter v1's false result is a representation-specific false
negative: it expected the control's single dimension and fixed sequence numbers. The immutable raw
result and versioned adjudication are preserved. No large run or historical-State implementation is
part of this slice.

## 17. Multi-source automatic-Learning pilot

The smallest next qualification reuses the selected CompanyYear runtime without changing its
semantic prompt, schemas, composition or checkpoint policy:

1. Process 200 assimilations as ten exact durable batches of 20, restart at ordinal 100 and then
   process one independent source-revision probe.
2. Preserve the proven eight-lineage chronological cohort entirely inside batches one and two so
   automatic Learning receives normal current-State `ADD -> REVISE` history.
3. Exercise at least 40 provider-shaped source systems and require Slack, Jira, executive-email,
   wiki and document-drive families, while explicitly disclosing that the selected prefix is
   routine-heavy and the 16-record Learning cohort is engineered.
4. Run every automatic checkpoint through the production CompanyYear composition, fail closed on
   Learning errors, enforce 50 semantic and 70 Learning physical-call subcaps, and require call-free
   replay, pending frontier below three and no saturated 64-version frontier.
5. Preserve the database, portable export, journal, provider logs, source bytes and immutable raw
   receipt. Treat the wrapper result as structural only; publish a separate versioned review of
   active State, citations, access, hypotheses, falsification and every terminal Learning outcome.

Before the live gate, project legal persisted `CLOSE` versions into Learning-readable meaning using
their required dimension, disposition and reason. This is a consumer projection only: keep the null
State statement, storage schema and model-facing State contract unchanged. Prove it with a real
PostgreSQL `ADD -> REVISE -> CLOSE` trajectory and call-free terminal replay.

Lifecycle accounting:

- add the 200-signal evaluation runner, structural quality receipt and closure regression;
- modify only the evaluation materializer/source-answer selector and Learning read projection;
- supersede no production runtime, prompt, schema, migration or prior proof;
- preserve every earlier failed and passing artifact immutably;
- defer the richer natural company-demo distribution, historical episode substrate, deployment and
  production operation to their existing explicit gates.

## 18. Multi-source live result and repair gate

Clean preflight v3 passed on commit `c3f7981`, but the single bounded live run stopped at the first
automatic checkpoint after 20 assimilations and four total calls. The ordinal-20 State transition,
discovery and falsification Search were semantically useful. The post-Search response failed the
trajectory-assessment validator on a Vendor workflow trajectory that was outside the Project
population yet materially relevant context.

Before another live attempt:

1. Choose one representation for non-population contextual trajectories. Either exclude them from
   the hypothesis trajectory set or add an explicit context role that cannot count toward episode
   support, comparison, falsification or counterexample minima.
2. Apply that choice consistently to selection, prompt, provider schema, trusted validation,
   admission and persisted receipts.
3. Preserve rejected diagnostic response bytes in the immutable provider-call record.
4. Prove the exact post-Search case with a Vendor context trajectory provider-free and through fake
   transport. Add bounded correction only if the aligned contract still fails empirically.
5. Require a new clean immutable preflight and separately authorized live run. Do not resume the
   retained `model_inflight` attempt or treat checkpoint advancement as terminal seed completion.

Until this gate passes, the 200-signal live pilot remains failed at ordinal 20. The provider-free
200-signal receipt is structural evidence only.

Implementation status: Scientific Learning v5/prompt v6 selects the explicit-context option.
Out-of-scope context is represented by the exclusive `context` role and cannot enter basis,
comparison, falsification, counterexample, independent-support or synthesized-lineage accounting.
The provider schema/parser, trusted validator, admission path, provider-free producer, migration and
failed-response logging are aligned. Exact post-Search, fake-transport, persistence/replay and
non-counting regressions pass. The failed v4 attempt remains immutable and unresumable by v5.

Remaining gate: generate a new clean `provider-free-preflight-v4.json` pilot artifact, then obtain
separate live authorization for a fresh execution. Do not claim that focused implementation proof
qualifies the 200-signal pilot. Trusted independent-episode identity is a separate deferred boundary
under TODO-20260831-063.

## 19. Scientific Learning v5 live result and neutral-member gate

The clean provider-free preflight at commit `a83049a` passed 200 assimilations, ten exact width-20
batches, 45 source systems, eleven automatic checkpoints, one terminal learned belief and call-free
replay with zero physical calls. One fresh live run used the identical commit and runtime digest.
It stopped safely after signal 40 and nine physical calls: two semantic calls succeeded, six of
seven Learning calls succeeded, two seeds opened cautious Investigations and two bounded Learning
Searches executed. No retry or resume occurred.

The raw rejected response is preserved. It proposed a third Investigation about post-approval
deployment dwell and assessed Project F2BA6D's rollback-owner trajectory as `population=in_scope`,
`roles=[]`. The Project belongs to the population, but that State question did not contribute to
the tested deployment-dwell claim. The response said this explicitly. Scientific v5 rejected it
because every in-scope trajectory currently requires at least one role.

Before another live attempt:

1. Permit `in_scope` with an empty role set as an assessed neutral population member.
2. Keep `context` exclusive to relevant out-of-scope orientation.
3. Keep basis, comparison, falsification, counterexample and learned-belief minima unchanged.
4. Prove the exact raw response, provider round-trip and admission non-counting provider-free.
5. Require a new committed-byte preflight and separately authorized fresh live run. Never resume
   the retained testing seed.

No selector, State, Retrieval, persistence, migration, batching or scheduling change is justified
by this failure. Trusted episode identity remains the separate TODO-20260831-063 boundary.

Implementation status: complete in the focused provider-free scope. Scientific v5 now accepts an
assessed `in_scope` trajectory with `roles=[]`; prompt v7 defines that representation narrowly and
warns against hiding weakening evidence or inventing a role. The provider wire schema was already
correct and remains unchanged. The preserved twelve-assessment live Investigation now parses, and
the DB-backed admission regression proves the neutral trajectory and its State versions enter no
basis, falsification, counterexample, independent-episode count or synthesized lineage. Context
exclusivity and all learned-belief minima remain unchanged. No broad suite or live call was run.

## 20. Prompt-v7 live result and twelve-basis admission alignment

The matching provider-free 200-signal preflight passed every structural invariant with zero calls.
One fresh live execution then processed seven exact width-20 batches through signal 140, recovered
at the ordinal-100 restart, completed eight semantic calls and twelve Learning calls, opened three
Investigations, performed four Learning Searches and admitted one synthesized belief. That belief
directly proved the neutral contract: one in-scope rollback-owner trajectory carried `roles=[]` and
was absent from basis, falsification, counterexample, independent-count and State lineage.

The ordinal-140 checkpoint later failed on a distinct internal cardinality mismatch. Scientific
Learning issued twelve Project trajectories; the valid learned-belief response selected eleven as
basis and one as neutral. The provider parsed it, but compilation through the older
`LearningModelOutput` adapter rejected eleven basis IDs because that DTO, `ShadowLearningProposal`
and receipt independent-count still cap at eight. The eleven bases were eleven distinct Projects
and only seventeen State versions, so neither neutral misuse nor episode duplication caused this
failure.

Smallest repair gate:

1. Align the three obsolete basis/independent-episode trajectory ceilings and the legacy provider
   schema with the existing twelve-trajectory Scientific request.
2. Add one twelve-issued, eleven-basis, one-neutral provider-free learned-belief regression through
   trusted admission and one synthesized State write.
3. Preserve prompt v7, exact basis provenance, selector, the 64-version lineage cap, persistence,
   State writer, Retrieval, batching and scheduling.
4. Require a new clean preflight and separately authorized live execution. Never resume the retained
   testing seed or overwrite the failed bundle.

The failed run is partial proof only: signals 141–200, revision, final questions, negative access
probe, export and replay did not execute. Trusted general episode identity remains separately owned
by TODO-20260831-063.

## 21. Scientific Learning v6 representability and owner authority

Implementation status: focused provider-free repair complete; no new live qualification has run.

The ordinal-140 failure was not one isolated ceiling. Eleven basis trajectories fit the canonical
twelve-trajectory hypothesis contract, but their seventeen exact Evidence dependencies could not
fit the unchanged synthesized-State Evidence bound. The same audit found that Scientific Learning
made the model-selected owner appear trusted by moving it to the head of the legacy owner list.

Scientific Learning v6 therefore uses one executable rule: a learned write happens only when the
exact model-selected basis is fully representable and trusted code can derive one natural owner.
The active compatibility DTOs accept twelve trajectories and the legal two-episode minimum. A
basis exceeding 64 State versions, 16 transitive Evidence items, or containing a closed observed
version completes as a visible non-writing result; nothing is truncated or relabeled. ADD requires
one shared grounded organization/system/other connector across at least two distinct basis-owner
Objects. REVISE and CLOSE inherit the active target owner. Current synthesized State is re-read
before admission, so a sibling write can reject an exact duplicate instead of crashing later.

The same bounded repair preserves original trajectories when Search adds context, truncates only the
model-facing copy of a long Search result, accepts null statement for CLOSE while using the target
statement only inside the legacy admission adapter, and makes synthesized EXTEND validation use the
same transitive closure as State construction. Prompt v8 names only this organization, not Fyralis.
Migration 019 isolates v6 workers from retained v5 seeds. Historical contracts, migrations,
receipts, failed databases, State capacity and the 64-version lineage bound remain unchanged.

The next gate is a new clean provider-free 200-signal preflight followed, only with separate
authorization, by one fresh live execution. Recovery beyond a single-process pilot and trusted
business-episode identity remain deferred under TODO-20260901-066; TODO-20260831-063 is complete
through the conservative Object-level proxy described below.

## 22. Scientific Learning v7 Investigation routing and conservative episode identity

Implementation status: narrow provider-free repair complete; no preflight or live qualification has
run.

The v6 live run proved the model can correctly refuse to invent a shared learned-belief owner, but
then failed because an Investigation with `focus_object_ids=[]` crossed a schema that allowed empty
and a validator that did not. Scientific Learning v7/prompt v9 makes Investigation focus explicitly
routing-only. When absent, trusted runtime derives a deterministic sorted set of at most eight
Object routes from basis trajectories; supplied routes must still be issued.

The same version replaces State-entry-based independent episode counting with a conservative
Object-level proxy. Distinct State questions remain distinct model-visible trajectories, but several
questions on one Object count once for trusted admission. This prevents observed support inflation
without adding an episode table or inferring identity from language or time. Genuine repeated
episodes on one Object may be undercounted until a trusted business-episode primitive is justified.

Migration 020 isolates v7 workers from retained v6 seeds. Historical contracts, failed runs,
receipts and migrations remain immutable. CompanyYear recovery code, provider schema shape, State,
Retrieval, batching and the benchmark are unchanged. The narrow proof is the minimized failed live
response through provider parsing and PostgreSQL Investigation persistence, plus a twelve-trajectory
projection across eight Projects through trusted admission.
