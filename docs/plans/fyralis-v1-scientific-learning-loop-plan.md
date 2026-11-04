# Fyralis v1 scientific Learning loop

Status: Scientific Learning v11 is implemented, provider-free qualified and bounded-live qualified
for one CompanyYear fallback write plus one later challenge/revision model turn. On 2026-09-04 a
repaired retained shadow persisted one ownerless company-level learned belief; the later lifecycle
assay challenged its frozen analogue first and revised the exact target/dimension in two calls.
Same-lineage revision persistence is provider-free, not live-database proof. Automatic scheduling,
deployment and production operation remain unproved.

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

## 23. Scientific Learning v7 1,000-signal scale lane

Implementation status: the corrected zero-call provider-free execution passes the complete scale
path. The first live execution stopped after 140 durable signals on a separate Investigation-focus
authority mismatch; its artifacts are preserved and Scientific Learning v8 is the pending fresh
preflight boundary.

The scale lane processes 1,000 assimilations in fifty true batches of twenty, then one declared
revision probe. It reconstructs the executor at ordinal 500 while retaining one database and the
same bounded adapters. The frozen corpus slice spans all 48 source channels and includes open and
restricted records plus Slack-like chat, Jira, email, wiki and document-drive sources. This is
synthetic provider-shaped breadth, not production connectors or a capability-dense narrative gold
corpus.

Caps remain 120 semantic and 180 Scientific Learning calls. The scale-only rendered-prompt envelope
is 150,000 characters after the live run reached 87,480/100,000 characters by batch seven while
retaining mandatory current-State review. This does not change production defaults, truncate State
or authorize more calls. An envelope or call-cap stop is a preserved failed scale run, not
permission to widen either value in place.

The provider-free gate must prove the exact 1,000+revision materialization, fifty batches,
fifty-one Learning checkpoints, restart, source breadth, terminal seeds, access isolation,
revision, export, dump and zero-call replay. Live acceptance additionally reviews every learned
write for exact basis, shared structural owner, Object-level episode count, correlated sources,
counterexamples, scope and practical value. The answer gate requires the exact
Retrieval-discovered citation; redundant Search is not required.

The first preflight proved the exact Evidence was already present in the bounded answer context but
the provider-free control consulted it only after a Search and otherwise preferred current State.
The repaired clean preflight then passed all 1,000+revision, batching, restart, Learning, access,
answer, export, dump and replay invariants with zero physical calls. The failed and passing receipts
are both preserved; production Retrieval, State, Learning and answer contracts remain unchanged.

The first live scale execution completed seven width-20 batches with zero assimilation failure and
crossed six terminal Learning checkpoints. It stopped at checkpoint 140 after a valid Investigation
left routing focus empty. The issued twelve trajectories spanned nine Project Objects, while the
separate learned-belief owner-candidate list was capped at eight. Trusted fallback correctly derived
one route from the ninth trajectory but then incorrectly validated it only against owner candidates.
The same run accumulated eleven open Investigations, including repeated rewordings of the same
source-status-disagreement question, because discovery could not see the existing backlog.

## 24. Scientific Learning v8 routing authority and bounded duplicate suppression

Implementation status: focused provider-free repair complete; no new scale preflight or live call
has run.

Scientific Learning v8/prompt v10 keeps learned-belief ownership and Investigation routing as
separate authority sets. Explicit or derived Investigation focus may reference any Object actually
issued through an owner candidate or trajectory entry. Empty focus is still derived deterministically
from basis trajectory owners and capped at eight; an invented Object remains a hard failure.

Discovery now receives the complete visible open-Investigation question set, bounded by the existing
100-open tenant limit and frozen into the durable request. It must dismiss broader, narrower or
reworded hypotheses already under Investigation unless the condition, outcome or falsifier is
materially different. Access-restricted questions remain absent. This reuses the already-authorized
discovery call; it adds no fuzzy index, background pass or provider call.

Migration 021 isolates v8 workers from retained v7 seeds. The 1,000 runner includes migrations 020
and 021 plus the manifest and migration runner in its runtime digest, and advances to a new immutable
preflight path. The public request snapshot includes the bounded open-question field. State,
Retrieval, Investigation persistence, batch membership, checkpoint scheduling and physical call
caps remain unchanged. Focused PostgreSQL replay, exact nine-owner routing, provider parsing,
migration, scale configuration, Ruff, strict mypy, public snapshot and diff checks pass.

## 25. Scientific Learning v9 bounded context and frontier-call amplification

2026-09-03 amendment: DEC-20260903-262 and
`docs/plans/fyralis-v1-state-multipath-selection-plan.md` supersede this section's State
presentation-only router and automatic catalog. Localized repair and Learning batching remain.
The following text and proof describe the historical v9 implementation, not current State selection.

Implementation status: the narrow implementation is complete and focused provider-free checks
pass. No broad suite, fresh scale preflight, live/provider qualification or production operation has
run on these bytes.

The v8 scale lane exposed two independent amplification paths. Assimilation rendered every active
State entry in full and required an explicit decision for every observed entry, reaching 87,480
characters after 140 signals. Automatic Learning then tested each queued frontier seed through a
separate hypothesis provider call even though up to four seeds share one frozen checkpoint context.
Raising the prompt ceiling or splitting the outer width-20 assimilation batch would hide rather
than solve those costs.

State prompts v40 keep the complete authorized frozen State snapshot but partition its
presentation deterministically for assimilation and reconciliation. Up to 24 nominal entries are
detailed according to direct target, grounded Object and lexical relevance. Synthesized entries and
every entry in affected-existing or referenced-close-only scope are hard-required and remain
detailed even above that nominal budget. The remainder is a compact catalog containing exact entry
identity and a bounded current semantic descriptor. Catalog entries remain issued and mutable, but
are preserved by default; only detailed observed entries require explicit review. Their provider
projection keeps the exact stable entry identity plus a bounded current semantic descriptor and
optional effective time; it does not expose full lineage or supporting Evidence metadata. Question
turns continue to receive every entry in detailed form. This is a trusted presentation router, not
a new canonical State authority or selector database.

A State-only repair turn now receives only the rejected State calls, their target current State and
the minimum already-issued Evidence, source and Object closure needed to correct them. The runtime
then restores the complete frozen turn, recombines the repaired and accepted calls and reruns trusted
validation before the existing atomic write. Repair gains no authority and cannot partially persist.

Scientific Learning v9/prompt v11 adds one batch request for the active frontier, bounded to four
explicit seed IDs sharing one snapshot. Each hypothesis round uses one provider turn for the batch;
Search, admission, terminal outcomes, attempt receipts and replay remain per seed. CompanyYear
submits seeds in frontier order, requires the same result count and order and journals outcomes in
that order. `run_next_seed` remains supported for non-batched callers.

Lifecycle accounting:

- Added: deterministic detailed/catalog State presentation, localized State-repair projection and
  one bounded hypothesis-batch request/response path per frontier round.
- Modified: assimilation/reconciliation turn construction, required-review derivation, repair
  finalization, Scientific hypothesis orchestration, provider projection and CompanyYear frontier
  execution.
- Superseded: all-active-State detailed mandatory review, full-turn repair rendering and per-seed
  hypothesis provider calls inside automatic frontier processing.
- Retired: the scale lane's temporary 150,000-character rendered-prompt allowance; the standard
  100,000-character fail-closed ceiling is restored.
- Preserved: the complete frozen snapshot and mutation authority, true width-20 outer batch and
  atomic cursor advancement, Search and State semantics, per-seed durable attempts and outcomes,
  checkpoint timing and journal shape, question-mode detail, historical migrations, failed receipts
  and the single-seed API for non-batched callers. No new canonical authority is introduced.

The focused proof covers a 30-entry snapshot partitioned into 24 detailed and six catalog entries,
hard-required overflow, exact required-review membership, question-mode full detail, deterministic
replay, a width-20 localized repair that retains frozen siblings and atomically writes the recombined
turn, one provider hypothesis call for a multi-seed round, and one CompanyYear `run_seed_batch` call
with frontier-order outcomes. Migration 022 isolates v9 from retained versions. These checks are
component and narrow integration evidence only; the next qualification boundary remains one fresh
immutable provider-free preflight, followed separately by an authorized live run on identical
committed bytes.

## 26. Scientific Learning v9 live failure and v10 per-seed terminalization

Implementation status: the v9 failure is preserved; the narrow v10 repair and focused
provider-free checks are complete. No v10 preflight, live rerun, broad suite or production
qualification has run.

The fresh v9 200-signal execution `live-20260901T195951Z` stopped at the first automatic Learning
checkpoint after signal 20. The first assimilation batch completed in one 52,501-character
semantic call with zero repair and wrote the expected Project review/rollback State plus eight
Project-specific review-operation entries on Vendor BF83C1. There was no prior active State, so the
detailed/catalog router was not involved in the failure. Learning then used one 14,975-character
discovery turn and two correctly ordered three-seed hypothesis batches of 33,147 and 62,442
characters. All three seeds searched once.

The first terminal result was scientifically cautious but violated trusted independence. It used
eight Vendor-owned basis trajectories representing eight Projects; each had a distinct trajectory
ID but the same conservative `episode_id=object:<BF83C1>`. Trusted admission therefore counted one
episode and raised `learned belief requires two independent observed episodes`. Both hypothesis
attempts and Searches were already durably complete for every seed, while all three seeds remained
testing. The raw exception prevented two valid sibling Investigation outputs from applying. An
exact-byte internal replay would use zero provider calls but repeat the same error; the harness has
no live-resume CLI, and changed bytes require a fresh qualification. The failed receipt, call logs,
retained database and dump under
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-scientific-learning-v9-pilot-200-artifacts/7e4ad1d2/runs/live-20260901T195951Z`
remain immutable.

Scientific Learning v10/prompt v12 keeps the conservative Object-level episode proxy. It now tells
the model that independence is the number of distinct issued `episode_id` values selected as basis;
several trajectories, questions or referenced Objects sharing one value count once. If a
`LEARNED_BELIEF` still selects fewer than two distinct basis episodes, trusted runtime completes
that seed independently as nonwriting `no_candidate` with reason
`insufficient_independent_episodes`, preserving its provider and Search counts. Sibling terminal
outputs can then complete normally. No State ownership, trajectory selection, Search, admission
threshold or business-episode inference changes.

Migration 023 isolates v10 from retained v9 seeds and is included in full-system, 1,000-scale and
retained-shadow runtime digests. Focused proof covers the exact eight-trajectory/one-episode
terminalization, prompt rule, migration apply/replay and scale configuration. The next gate is one
fresh immutable zero-call 200-signal preflight, followed only after it passes by a separately
authorized fresh live 200 run on identical committed bytes with 50 semantic and 70 Learning call
caps and the standard 100,000-character prompt ceiling. The 1,000-signal lane remains blocked until
that gate passes. Richer business-episode identity and production recovery remain deferred under
TODO-20260901-066.

## 27. V10 partial-live State repair boundary

Implementation status: the committed stopped v10 run remains preserved; the repaired bytes now pass
one fresh zero-call preflight and one bounded live 200-signal qualification on exact commit
`da1131719fce5a29498e75135f2c01312d734af8`.

Execution `live-20260901T201740Z` completed five exact width-20 assimilation batches with zero
assimilation failures before the operator stopped one inflight checkpoint-100 Learning call. Its
receipt is
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-scientific-learning-v10-pilot-200-artifacts/e314b2f1/runs/live-20260901T201740Z/operator-stop-receipt-v1.json`
with digest `4854cbdc75dd8ce91832e7d4f1f4d6142efba1acd6ff8a2b2ff8c4ea179a2259`.
The run remains `stopped_not_qualified` at `next_ordinal=101` and cannot prove later checkpoints,
replay, questions, revision reconciliation, export or terminal quality.

Signal 100 exposed a direct-State defect, not a Scientific v10 episode defect. Five correct
unresolved EXTEND revisions were rejected because epistemic admission measured independent sources
only in the new delta and ignored retained predecessor support. Generic repair then changed them to
REPLACE and discarded predecessor meaning. The repair modifies only direct-State admission,
constrained repair validation, State-only prompt guidance and focused regressions. EXTEND now uses
deduplicated predecessor-plus-current support for epistemic admission; ADD/REPLACE remain unchanged.
Prompt v41/protocol v30 and trusted runtime freeze target, operation topology, support mode and
Evidence basis for this repair diagnostic.

Lifecycle accounting:

- Modified: direct-State epistemic admission, localized repair validation, State-only prompt v41
  guidance and focused admission/runtime/prompt tests.
- Superseded/retired: delta-only epistemic validation for EXTEND and generic semantic rewrite
  authority for `object_state_synthesis_requires_independent_sources`.
- Preserved: Scientific Learning v10/prompt v12, migration 023, checkpoint scheduling, per-seed
  batching and receipts, true width-20 assimilation, State schema/history, Retrieval, all historical
  migrations and the complete stopped artifact/database.
- Added: no schema, migration, provider tool, model call, durable authority, index or compatibility
  path.
- Deferred: trusted business-episode identity, indeterminate-attempt recovery, concurrency,
  semantic Investigation dedupe, 1,000-signal qualification, deployment and production operation.

That gate passed at
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state41-pilot-200-artifacts/da113171/runs/live-20260901T205325Z`,
runtime digest `fc8b3e8af6f2eabf4c512927761d83b902885cac100fd87b6ccea5f39ae27a27`.
It completed ten exact width-20 batches, restart at 100, one revision and zero-call replay in 18/18
Learning calls. Ten discovery calls plus eight physical hypothesis-batch calls represented twelve
ordered per-seed hypothesis attempts. Six seeds searched once and terminalized as six distinct open
Investigations; no learned State write occurred. The maximum Learning prompt was 58,267 characters.
This proves batching, order, issued-trajectory isolation, owner-level episode accounting, empty-focus
fallback, Investigation suppression/terminality and replay. It does not live-prove the under-two-
episode terminalization or learned-write admission. The separate 1,000-signal lane may resume under
its frozen caps; richer episode identity, interruption recovery, real connectors, deployment and
production remain deferred.

## 28. Provider-free scale pass, stopped live lane and State v42 boundary

Implementation status: the v10 provider-free 1,000-signal scale gate passed on exact commit
`734319847161e8f7286efb39e18259272abafe80`; the paired live lane is preserved as
`stopped_not_qualified`; the subsequent State v42 repair has focused provider-free proof only.

The provider-free run completed 1,000 signals in 50 exact width-20 batches, restart at 500, 51
Learning checkpoints, revision reconciliation, export and zero-call replay under the frozen
120-semantic/180-Learning caps. Its receipt digest is
`cf26e7b96ef56ae12ecb9dcb4bf7a9d943b84becc4a6a8deb2bc8b92ae72d087`.

The live run durably completed three width-20 batches and stopped by operator request during the
checkpoint-60 hypothesis batch. It logged three successful semantic and seven successful Learning
calls; one additional physical Learning call covering three inflight seed attempts is indeterminate.
Checkpoint 20 completed as one Investigation. Checkpoint 40 admitted one scoped, correlational
Vendor-owned latency-regime belief from eight distinct Project episodes, providing bounded live
learned-write evidence without making the incomplete run a scale qualification.
Restart, later signals, replay, questions, revision reconciliation, export and terminal quality are
not proved. The retained database, valid custom dump and self-digesting stop receipt remain at
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state41-scale-1000-artifacts/73431984/runs/live-20260901T215311Z`.
Exact-byte recovery terminalizes the three inflight attempts as indeterminate before later signals,
while changed runtime bytes require a fresh qualification run.

The first 60 signals exposed two wrong-dimension direct-State revisions, not a Scientific Learning
failure and not the cause of the operator stop. State-only v42 adds a conservative question-address
guard and a constrained KEEP-plus-optional-ADD repair. Scientific Learning v10/prompt v12,
checkpoint scheduling, batched frontier calls, seed persistence and migration 023 are unchanged.
No new Learning contract or migration is introduced. Structured stable-question/relation identity,
including the lexical guard's synonym/paraphrase false-reject boundary, is deferred under
TODO-20260901-071. A fresh committed-byte provider-free scale gate is required before any v42 live
scale rerun; live/provider authorization remains separate.

## 29. V42 live stop and runtime-only repair-order boundary

The fresh v42 provider-free scale gate passed, but the live run is preserved as
`stopped_not_qualified`. Batch 120 failed atomically when direct-State repair returned the required
KEEP before an existing frozen KEEP and runtime required it last. This was an accidental ordering
constraint, not a Scientific Learning failure. Evaluation continued through a completed batch 140;
Evidence through 160 is durable and batch 160 remained running at the operator stop. Restart 500,
replay, revision, questions, export and terminal quality are unproved.

The direct-State validator now accepts the required KEEP in any position only when removing it
recovers the exact original KEEP sequence. Scientific Learning v10/prompt v12, its seven completed
checkpoints through 140, three terminal seeds, two open Investigations, migration 023 and all
frontier contracts are unchanged. State prompt v42/protocol v30 are also unchanged; no migration is
needed. The stop receipt and dump remain under
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state42-scale-1000-artifacts/a099182b/runs/live-20260901T223618Z`.
Focused proof only has run on the ordering fix; fresh scale qualification must start from signal one.

## 30. Direct-live restart proof, ADD pollution and the V43 fresh-run gate

Clean commit `727efaf9eac9931dca724cc998ba9c3fab0f9e6c` was run directly live under the user's explicit
provider-free-preflight override. The first attempt crossed the prior checkpoint-20 Scientific
response-schema failure and timed out at checkpoint 40 under 240 seconds. A separate 480-second
attempt crossed checkpoint 40, completed 25 exact width-20 assimilation batches, checkpointed
Scientific Learning through ordinal 500 and restarted cleanly at 500 with no replay calls.

The operator stopped after semantic review identified direct-State ADD pollution in batches 24-25.
Scientific Learning did not promote that pollution into learned State: five affected seeds
terminalized as Investigations. This is containment, not correction; automatic Learning cannot make
polluted current State acceptable. The run stopped during the next assimilation batch with Evidence
through 520 durable, State cursor 501 and one semantic attempt inflight. Its self-digesting receipt
and valid custom dump are preserved at
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state42-scale-1000-artifacts/727efaf9/runs/live-20260901T232310Z`.
Receipt digest: `2fba1cfc8fd2b7898b3eaee983349514da018a3b7f68730700b25941e466c8e3`.

State-only v43 extends the v42 non-generic Evidence-anchor guard from REVISE to
ADD and constrains repair to the offending same-basis ADD. Scientific Learning v10/prompt v12,
frontier batching, checkpoint scheduling, seeds, Investigations, migration 023 and call caps do not
change. No Learning migration or new authority is required. Focused admission, repair and prompt
checks pass; scale qualification must start from signal one. The stopped database must not be
resumed, and no preflight, full run, deployment or production claim follows from those focused checks.

## 31. Direct-State v44 origin permission and unchanged Learning boundary

The direct-State ADD lexical rule described in section 30 is superseded by catalog-v3 exact
signal-origin permission, with required `native_fact` or `explicit_act` on each ADD and every basis
Evidence authorizing the chosen mode. State-only prompt/protocol v44/v31 and shared general v41/v18
are implemented. See `docs/plans/fyralis-v1-state-origin-authority-plan.md` section 20 for lifecycle
inventory, current working-byte digest and focused proof.

Scientific Learning v10/prompt v12, discovery batching, seed/frontier contracts, Investigations,
checkpoint scheduling, migration 023 and call caps remain unchanged. New State cannot be justified
by downstream Learning containment. The deterministic automatic and chronological controls now
skip new native-fact ADDs when their inherited exact source projection lacks permission; historical
eight-episode/trajectory discovery counts are not current-contract qualification. Source identities
and old receipts were not altered to restore those counts.

Focused direct-State admission and atomic repair checks pass without live providers; no heavy suite,
scale preflight or new Learning run was started. These checks do not prove fewer Investigations,
better live semantic quality, or full production Retrieval. Explicit-act recognition in broad
communications remains model judgment. Full-suite/live gates are deferred under TODO-20260901-072,
must obey fresh authority and frozen caps, and must not resume the preserved stopped database.

## 32. Scientific Learning v11 State-native simplification

Implementation status: provider-free implemented. The first authorized v11 retained-shadow attempt
is unqualified: it reached final receipt serialization, which rejected a relative preflight path,
so any physical-call count and model outputs are unavailable. The source dump is
byte-identical and the disposable clone was removed. The runner now normalizes the path before any
live work; no retry, live quality, demo activation or production operation is authorized or proved.

The active flow is now:

```text
Evidence -> Assimilation -> observed Object State histories
                         -> changed-State frontier
                         -> challenge active learned beliefs first
                         -> discover remaining novel hypotheses
                         -> one Object-history case set per hypothesis
                         -> optional one-round State-history Search
                         -> no candidate | Investigation | learned belief | admission rejection
```

Learning no longer invokes general Evidence Retrieval or places raw Evidence in its model context.
It reuses current Object-State search, then expands matched observed entries into their bounded
histories. Evidence remains underneath every State version and is resolved only by trusted code for
provenance, access validation, Investigation seeding, correction and audit.

Discovery no longer requires the model to dismiss every frontier entry. Trusted code derives the
unselected set and carries at most sixteen changes into exactly the next discovery window, while
reserving room for new State and refusing to invoke discovery from carryover alone. Relevant active
synthesized beliefs are explicit discovery targets; targeted challenges must precede novel seeds.

Hypothesis execution is one seed per call, with at most two calls total and one Search between them.
Object history is the conservative default case unit: all issued observed State lineages for one
Object are grouped into one case. This prevents multiple State questions on one Object from
manufacturing independence but still undercounts genuinely distinct business episodes on that
Object; TODO-20260901-066 remains open.

The terminal schema is deliberately small: `decision`, `reason`, `search_questions`, grounding,
falsification and counterexample case IDs, plus one optional proposal containing natural-language
text, dimension, resolution test, target and retirement intent. The model never selects an owner or
persistence operation. Trusted code derives owner and lifecycle, revalidates access and
independence, reconstructs exact State lineage and reuses the Investigation or synthesized-State
writers.

Lifecycle accounting:

- Added: v11/prompt v13, migration 024, active-belief discovery targets, one-window carryover and
  compact proposal/output contracts.
- Modified: frontier claiming, Object-history construction, State-only Search, provider schemas,
  composition, current runners/assays, focused tests, documentation and the public snapshot.
- Superseded for active use: raw-Evidence Learning Search, exact frontier dismissal bookkeeping,
  per-trajectory role matrices, model-selected owners/operations, two Search rounds and batched
  hypothesis calls.
- Retired now: raw Evidence from Learning model context and Investigation as a fallback for missing
  persistence ownership.
- Preserved: Evidence beneath State, historical migrations and receipts, observed/synthesized State
  stores, Investigation lifecycle, replay journals and the compatibility batch transport.
- Unchanged: runtime configuration, scheduler policy, database tables and demo activation.
- Deferred: trusted multi-episode identity within one Object, indeterminate-attempt recovery,
  concurrency ownership, live semantic qualification, deployment and production proof.

Live closeout: after explicit retry authorization, exact commit `5e042e0e` passed one bounded
retained-State shadow in four of seven allowed calls. Discovery queued three seeds; the lane
processed two, including one State-history Search, and call-free replay passed. Both learned-belief
proposals lacked a natural owner and terminalized as admission rejections, so no Investigation or
synthesized State was written. This live-proves the conservative State-native path, not learned-write
admission, ownerless company-level representation, challenge revision, later carryover, scheduling,
deployment or production operation. Full result:
`docs/reports/scientific-learning-v11-retained-shadow-20260904.md`.

## 33. CompanyYear fallback for ownerless learned beliefs

Implementation status: provider-free implemented and exact saved-response replay qualified. No new
live call was made.

CompanyYear conditionally registers one deterministic Organization Object when Scientific Learning
is composed. The application passes its Object ID through the trusted seed request. Admission still
derives a natural owner first and uses the fallback only for `natural_owner_unavailable`. It does
not resolve `natural_owner_ambiguous`, insufficient independence, invalid observed-State basis,
missing lifecycle targets or access/snapshot failure. Existing belief revisions and retirements
remain on their current owner.

The fallback Object must be in the same tenant, have Organization kind and exist within the frozen
Object cutoff. Its ID participates in seed replay identity. It consumes the first slot in the
existing eight-owner write context; trusted code retains at most seven other contextual owners.
There is no model owner field, new ontology, generic episode layer, store, table, migration,
configuration flag or second admission path.

Lifecycle accounting:

- Added: optional trusted `fallback_owner_object_id` and the conditional CompanyYear root Object.
- Modified: natural-owner admission, CompanyYear composition, retained-shadow runner, focused
  tests, documentation and public request snapshot.
- Superseded: owner-unavailable rejection only when a valid trusted fallback is present.
- Retired: nothing.
- Preserved: natural-owner priority, ambiguity rejection, target-owner lifecycle, access,
  independence, provenance, Evidence beneath State, Investigation semantics, historical receipts
  and all database schemas.
- Deferred: no generic root-Object ontology or non-CompanyYear provisioning; add one only if a
  concrete application requires it. Live requalification, deployment and production proof remain
  separate gates.

Provider-free proof replays the exact discovery, Search-follow-up and two learned-belief responses
from the retained 10k live receipt over a disposable restored clone. Both beliefs persist on the
same CompanyYear Object, synthesized State increases by two, Investigations remain unchanged,
physical provider calls remain zero, the source dump digest is unchanged and the clone is removed.
The current retained-shadow runner preflight v6 also passes with zero calls on exact source commit
`935628d0`; it authorizes no live retry by itself.

One later authorized live attempt used that exact preflighted commit and fixed bounds, but is
unqualified: after the provider phase, receipt serialization rejected the external absolute
preflight path. Physical-call count and semantic outputs are unavailable. Source-dump invariance,
clone cleanup and process termination are verified; no retry ran. The provider-free serializer now
supports both repository-relative and external absolute preflight references. A fresh preflight and
explicit live authority are required before any second attempt.
Provider-free preflight v7 now passes on exact repaired commit `f46a4adc`; it does not itself grant
that authority.

After explicit authorization, the second attempt passed on those exact bytes with three of seven
allowed calls. Discovery queued three seeds and the lane processed the first two without Search.
One narrow proposal-to-governance +3 tracked-value association wrote synthesized State version 1 to
the CompanyYear Object. The second learned-belief proposal exceeded the establishing-Evidence
capacity and terminalized as `admission_rejected`, with no Investigation or write. Replay was
call-free; source invariance and clone cleanup passed. This proves the direct retained-shadow
fallback write, not scheduler behavior, belief challenge/revision, downstream use or production.

## 34. CompanyYear belief challenge and revision

Implementation status: provider-free implemented and one bounded live lifecycle assay passed.

A synthesized fallback belief is relevant to later observed State when its grounded Object IDs
overlap the changed frontier, even though the belief itself is owned by CompanyYear. Discovery may
route a targeted challenge through that already-issued owner. This does not make CompanyYear a
model-selected owner: the target is an active trusted belief and REVISE/CLOSE still inherit its
current owner.

The provider-free runtime fixture writes an initial fallback belief from three independent Project
histories, appends three later observed revisions, discovers the active belief before any novel
hypothesis, and revises the same CompanyYear State-entry lineage. Exactly one successor remains
active, the predecessor remains historical, no Investigation opens and exact frontier/seed replay
makes zero model calls.

The bounded live assay reuses the production discovery and hypothesis prompts/provider schemas. It
contains one changed-State frontier, one issued CompanyYear belief, one targeted seed and at most
one State-history Search. Its physical ceiling is three calls: one discovery, one hypothesis and
one optional post-Search hypothesis. It qualifies model behavior only; the PostgreSQL write and
replay path are proved by the provider-free runtime fixture.

Lifecycle accounting:

- Added: one provider-free end-to-end lifecycle fixture and one bounded live assay runner.
- Modified: active-belief relevance, targeted discovery focus, the matching provider enum and
  focused tests/documentation.
- Superseded: owner-ID-only active-belief discovery for fallback-owned beliefs.
- Retired: nothing.
- Preserved: target-owner inheritance, natural-owner admission, compact outputs, one-Search bound,
  State provenance, Investigation semantics, persistence schema, migrations and prior receipts.
- Unchanged: prompts, response models, scheduler, database tables, configuration and deployment.
- Deferred: automatic CompanyYear scheduling, interruption recovery and production qualification.

Live closeout: exact commit `0320819670689a79a513827046a52ed27d8961b4` passed the zero-call
preflight and the single authorized attempt. Discovery challenged the issued CompanyYear belief
first. The next call revised the exact target and dimension without Search, using four Object
histories for grounding and three as falsification pressure. The proposal says assigned ownership
does not guarantee same-day approval, rejects causal/general-rate inference and names what future
State would weaken it. Two of three allowed calls were used. This is live model-contract proof;
same-lineage PostgreSQL persistence and replay remain the provider-free proof, not a live database
claim. Report: `docs/reports/scientific-learning-lifecycle-20260904.md`.
The complete repository suite reproduced the same 49 known baseline failures, with no changed-path
failure.

## 35. Automatic CompanyYear fallback lifecycle

Implementation status: provider-free implemented and qualified. The first live attempt failed its
assay-only plurality bound and was not retried. The replacement v2 runner removes that artificial
bound and awaits exact-commit qualification.

The existing synchronous scheduler is exercised across two real durable assimilation drains rather
than by calling the Learning loop directly. The first three-record drain creates three independent
observed Project-State histories and automatically writes one ownerless learned belief to the
trusted CompanyYear fallback. The second three-record drain revises those Projects, automatically
issues the active belief as a challenge target and revises the same synthesized State-entry
lineage. Both frontiers are journaled at their through ordinals and replay is call-free.

The assay deliberately reuses CompanyYear execution, normal provider-free State assimilation,
Scientific Learning, the existing fallback owner and the production PostgreSQL stores. Its live
lane changes only the Learning model. It allows one seed per frontier, one bounded Search round per
seed, at most six physical model calls across both frontiers and no retries. A uniquely named
database is migrated for the attempt and dropped afterward; request/response records and a terminal
receipt are retained even on failure.

Lifecycle accounting:

- Added: one six-record automatic-lifecycle regression, one provider-free/live assay runner and
  versioned receipts.
- Modified: focused qualification documentation only.
- Superseded: the earlier proof limitation that automatic scheduling and belief revision had only
  been demonstrated separately.
- Retired or deleted: nothing.
- Preserved: runtime scheduler, fallback admission, model prompts and schemas, one-Search bound,
  persistence contracts, migrations, configuration, prior receipts and Investigation semantics.
- Unchanged runtime paths: CompanyYear composition, assimilation, Learning orchestration,
  persistence, replay and deployment selection.
- Deferred: interruption recovery, scale, deployment and production operation.

The provider-free result is two completed checkpoints at ordinals 3 and 6, two learned-belief
outcomes on one CompanyYear State lineage, one active successor, zero Investigations and zero
replay calls. It proves the existing scheduling and persistence composition, not live model quality
or production operation.

Live closeout: exact commit `07a063520e1b9f890061a7a79303e110e78c0d40` passed the zero-call
preflight. The one authorized attempt used one physical discovery call and then stopped because the
model returned two grounded, falsifiable seeds while the assay allowed at most one seed per
frontier. No hypothesis or Search call ran, no live learned belief was admitted, the second
frontier was never reached, the disposable database was removed and no retry ran. This is a failed
qualification boundary, not evidence that production CompanyYear scheduling failed. The
provider-free automatic scheduling, same-lineage revision and replay proof remains valid. Report:
`docs/reports/companyyear-learning-lifecycle-20260904.md`.

The v2 runner imposes no seed-count or physical-call ceiling beyond Scientific Learning's existing
production contract. It processes all one-to-four discovered seeds in order, permits the existing
single Search round per seed, accepts additional legitimate terminal outcomes and requires only
that the automatic run contains a real CompanyYear belief revision with an active successor.
Provider calls time out after 90 seconds and are never retried, so transport or contract failures
return directly. This modifies qualification code only; production Learning remains unchanged.

V2 live closeout: exact commit `c861fe220320666cc685bf18ffd1f62af680fecb` passed the zero-call
preflight. The single live run used ten successful calls: two discovery calls and eight hypothesis
calls across four seeds, including one Search round per seed. Three first-frontier seeds became
Investigations because the available State established simultaneous blockage but not shared cause,
dependency order or reporting artifact. The later seed became `no_candidate`. Both scheduler
checkpoints completed and replay was call-free, but no learned belief existed to revise, so the
lifecycle assertion failed. No retry ran. This qualifies automatic scheduling, production
plurality, Search, Investigation/no-candidate terminality and replay, but not live learned-belief
creation or revision. Report:
`docs/reports/companyyear-learning-lifecycle-v2-20260904.md`.

## 36. Direct World Model Learning corpus

Implementation status: implemented and provider-free development-qualified.

The primary fast Scientific Learning lifecycle test starts from a checked-in versioned World Model
corpus rather than asking Assimilation to reconstruct the test world. The corpus defines five
Objects, four initial Project-State outcomes and three later revisions. The initial cases provide a
three-case pattern plus one contrast; the later revisions provide three direct counterexamples.

The loader persists only the minimum immutable provenance anchors required by trusted State and
learned-belief admission, binds each anchor to its Object and writes observed versions through the
existing `PostgresObjectLocalStateStore`. It creates zero Assimilation jobs. Scientific Learning
receives only observed State histories, never the provenance content or a gold learned answer.

The real v11 loop must write an initial fallback belief, discover it through its grounded Projects,
revise the same lineage after the counterexample phase, retain one active successor and replay both
frontiers and seeds without additional model calls. A separate small Evidence-to-Assimilation-to-
State smoke test remains responsible for composition proof.

Lifecycle accounting:

- Added: one JSON World Model corpus, typed corpus/receipt contracts, direct State loader, reusable
  runner, provider-free CLI and focused PostgreSQL tests.
- Modified: evaluation and documentation only.
- Superseded: using an Assimilation-dependent corpus as the primary Learning semantic benchmark.
- Retired or deleted: nothing.
- Preserved: production assimilation, Scientific Learning, trusted State/provenance/admission,
  fallback ownership, Search, Investigations, persistence schemas, migrations and prior receipts.
- Deferred: live qualification over this corpus, broader pattern families, scale, deployment and
  production operation.

The development gate completes in about one second with zero physical provider calls and zero
Assimilation jobs. It is precise provider-free Learning/persistence proof, not live-model or full
source-to-Learning evidence.

Exact closeout: commit `bd4c76dce7ac8bd956a14cde9b41a561076a6957` passed the immutable
provider-free gate in 1.098799 seconds. Receipt SHA-256:
`f70903810b4859c0024739bc1dc68aed86fb5ab289a1ae72623f55a115885a2d`. Report:
`docs/reports/scientific-learning-world-model-v1-20260904.md`.

The live lane reuses the exact corpus, loader, stores and Scientific Learning loop. Only the model
transport changes. Every request and response is recorded, each provider call has a 90-second
timeout and no retry occurs. If the initial phase produces no learned belief, execution stops before
loading counterexamples because lifecycle revision is then impossible. Final evaluation accepts
either an admitted same-lineage revision with an active successor or a justified retirement with no
active successor; wording is not matched exactly. Additional valid seeds and Investigations do not
fail the gate by themselves.

Live closeout: exact commit `2a72e74e36ab596a1eee2cb24d5f79011a5079a3` passed the zero-call
preflight. The one live attempt used four successful calls. Phase one discovered one hypothesis,
searched for counterexamples and wrote a narrow non-causal CompanyYear belief. Phase-two discovery
then correctly targeted that belief first, but its seed omitted the issued CompanyYear owner from
`focus_object_ids` while naming the exact target and all three changed Projects. Trusted validation
raised `Learning belief challenge must route through its issued owner` before hypothesis testing.
No retry ran and the database was removed. This proves live initial discovery, Search and fallback
belief creation over the direct World Model; it does not prove live revision or retirement. Report:
`docs/reports/scientific-learning-world-model-live-20260904.md`.

Trusted-owner repair: challenge routing now adds the owner already fixed by the issued target ID;
the provider response stays raw and novel seeds remain frontier-only. The direct corpus reference
model deliberately omits CompanyYear on phase two, and the complete provider-free revision/replay
gate passes on exact commit `39395c39`.

The one subsequent live attempt used three successful calls in 40.968512 seconds. Its initial
hypothesis searched for comparable contrary ownership/outcome combinations and then opened an
Investigation because the initial corpus contains only one assigned-owner contrast and cannot
isolate a causal effect. The runner stopped before counterexamples by design. No owner-normalized
challenge, live belief lifecycle or broader pattern-family test occurred. No retry ran; database
cleanup passed. Report: `docs/reports/scientific-learning-world-model-live-v2-20260904.md`.

The v2 corpus preserves v1 and adds a balanced comparable cohort: three assigned-owner/same-day
cases against three unassigned-owner/three-to-five-day cases under the same checklist and risk
class, followed by three direct counterexamples. Exact commit `4acb7f21` passed preflight. Its one
live attempt wrote the initial bounded belief and discovered the exact challenge first, proving the
trusted CompanyYear routing repair, but the terminal response omitted its issued target ID and was
rejected before revision.

Trusted hypothesis completion now inherits only a null target from the targeted request; a changed
non-null target remains invalid. The raw response is preserved. Exact commit `340605ca` passes the
provider-free lifecycle with both redundant model echoes deliberately absent. No second live run or
broader pattern-family test is included because the prerequisite live lifecycle remains incomplete.
Report: `docs/reports/scientific-learning-world-model-v2-live-20260904.md`.

Final v2 qualification: exact commit `5a677cbc19bb5b8da6cfa69626e1449e2d663959` passed preflight
and the one live run completed in eight calls. It wrote the initial bounded association after
Search, challenged that exact belief first after the three counterexamples, searched once and
revised the same lineage. One active successor remained and replay was call-free. Both trusted
owner and target inheritance were exercised live. The extra novel temporal seed was safely
nonwriting and did not affect the lifecycle result. Database cleanup passed with zero retries.
Report: `docs/reports/scientific-learning-world-model-v2-live-pass-20260904.md`.

Pattern-family closeout (2026-09-05): the direct World Model gate now covers comparative
association, temporal ordering and numeric threshold patterns. Association and threshold each
completed the live initial-belief -> targeted-counterexample -> same-lineage-revision lifecycle.
Temporal ordering learned the initial belief, targeted it after three counterexamples and opened an
Investigation after its one Search found no contemporaneous late-finalization control cohort. That
is accepted as conservative epistemic behavior, not counted as lifecycle revision.

The threshold lane exposed and closed one general contract defect: a targeted learned-belief result
no longer has to reproduce the issued active dimension verbatim. Trusted code inherits target,
owner and dimension while leaving the model's statement and reason free to narrow the belief. A
different non-null target remains invalid. No prompt, schema, store, migration, scheduler or second
judge was added.

Twenty-two focused tests, Ruff, strict mypy and both exact post-fix provider-free preflights pass.
The threshold live pass used five calls, zero retries, replayed call-free and removed its disposable
database. All earlier failure receipts remain preserved. Further pattern families, the missing
temporal control cohort, scale, deployment and production operation are outside this closeout.
Report: `docs/reports/scientific-learning-pattern-families-v1-20260905.md`.

Demo integration closeout (2026-09-05): `codex/recorded-run-demo` fast-forwarded from its latest
committed demo tip `f00d690a` to the qualified Learning tip `8b1b0728`. The original dirty demo
checkout was preserved without byte changes on
`codex/recorded-run-demo-uncommitted-preserved-20260905`; the integrated target is cleanly checked
out at `fyralis-recorded-run-demo-learning`. Combined Learning/provider/CompanyYear/demo tests,
targeted Ruff and strict Learning mypy pass. This is branch integration, not deployment or
production activation.

Live demo repair gate (2026-09-05): the first activated live demo run stopped after an otherwise
scientifically valid learned-belief response also supplied `resolution_test`. The narrow repair
removes only the rule that this explanatory falsifier must be null for a learned belief;
Investigation still requires it and all trusted admission, identity, ownership, provenance and
persistence gates remain unchanged. No prompt, provider schema, migration or compatibility path is
added. The focused provider-free gate must pass before one fresh authorized 20-signal run with the
same shared 12-call cap, zero retries and no question call. Both the failed run and the fresh run
remain immutable qualification evidence.

Fresh gate result (2026-09-05): the repair passed provider-free, but the one fresh run stopped after
Assimilation and discovery because one of three seeds added a contextual Vendor to routing focus
without citing Vendor-owned or Vendor-grounded State. The complete discovery response and database
are retained; no hypothesis call or write occurred and no retry ran. The smallest follow-up repair
normalizes routing focus from cited issued State and any issued challenge owner before validation.
It changes no semantic hypothesis, source membership, target identity, prompt, schema, migration or
write gate. Focused provider-free validation passes; another live qualification is outside the
consumed authorization.

Investigation-persistence gate (2026-09-05): the next fresh run crossed normalized discovery,
searched two hypotheses and durably opened the first Investigation. The second Investigation result
failed because its 554-character terminal explanation was used as the bounded identity question.
The narrow repair maps the already-issued seed hypothesis to `question`, keeps the terminal reason
as materiality and keeps `resolution_test` as the resolution need. The raw response remains intact.
No prompt, schema, migration, store or retry is added. Focused provider-free validation passes; the
consumed run is not retried.

Question-capacity gate (2026-09-05): the user explicitly requested doubling the shared Investigation
question capacity and rerunning. Align the typed inputs, activation/read models, both provider
schemas and PostgreSQL at 1,000 characters through additive migration 025. Preserve the stable
seed-hypothesis mapping, historical migration 004, old receipts and databases. Update the manifest
and current migration-pinned runners; add no truncation, prompt, alternate store or retry path. Run
the focused contract/persistence/demo gate first, then exactly one fresh authorized 20-signal live
session under the existing shared twelve-call ceiling with zero retries and no question call.
The focused gate passes. The one full-suite run required by the shared contract change exposed and
closed only its expected public-snapshot drift; 49 unrelated or frozen-runtime failures remain and
do not authorize rewriting historical receipts.

Question-capacity live result (2026-09-05): exact commit `5c0c9f05` passed the single fresh run in
eight calls with zero retries. Assimilation processed 20 signals into 24 observed State versions;
three discovered hypotheses each searched once and opened one durable Investigation. The demo wrote
the complete visual checkpoint and all receipt/source checks pass. No learned belief was written
because the frontier did not contain the outcome cohorts required to support one. The demo
Investigation path is qualified; learned-belief quality, deployment and production remain separate.

## 2026-09-06 — Repair synthesized support validation

Restore the existing EXTEND support contract by loading complete observed entry rows in the
synthesized-State validator. Add real PostgreSQL regression coverage for inherited support across
multiple revisions, REPLACE boundaries, exact Evidence rejection, and Learning write/replay.
Modify only this shared validator query and focused tests; no new abstraction or compatibility
path. Preserve closure semantics, visibility/identity checks, support limits, prompts, contracts,
schemas, migrations, configuration, and all failed live databases/receipts. No runtime path is
retired; the incomplete projection is superseded. Update journey, reusable lessons and TODO
status at closeout. This repair does not authorize new live calls or qualify the complete story.

## 2026-09-06 — Complete-story blocker repair lifecycle

User authorized fixing the identified blockers and continuing both stories. Modify runtime Search
composition to keep State-owner anchors soft, and reserve the existing configured repair allowance
independently for coherence findings versus ordinary semantic admission. Preserve total repair
telemetry and replay reconstruction; adjust finite call bound. No migration/provider schema/config
field or prompt change. Retire only automatic State-owner hard filtering and the shared exhaustion
behavior. Preserve explicit Retrieval hard filters and all historical journals/receipts.

Add focused real-runtime regressions and a checkpoint continuation runner with stage receipts,
passed-checkpoint clone restore, distinct retry question IDs, per-question failures, and no skipping
failed State. Candidate restarts only B5 from passed B4; baseline keeps recovered B7 and retries
failed Q7 separately. Preflight without provider calls before live. Existing cumulative64-call arm
ceilings remain (candidate24 inherited, baseline47). No production recovery schema or terminal-journal
rewriting. Preserve source DBs; disposable preflight clones removed after dumps; live clones retained.

Continuation adjustment: add only general reviewer update-compatibility clarification and explicit
B5 source/output selection in the evaluation runner. Preserve failed correction receipt; restore
passed B5 on a new clone with36 inherited calls. No runtime journal reset, new schema, additional
repair allowance, or mutation to completed baseline. Version the changed reviewer policy in source
and new receipts; do not claim a controlled old/new prompt comparison across this extra change.
