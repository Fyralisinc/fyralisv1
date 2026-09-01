# Fyralis CompanyYear reviewer dossier

## What changed, what the repaired system was expected to do, and what the 1,000-signal live run actually did

**Report date:** 2026-08-13  
**Prepared for:** expert system, semantic-memory, retrieval, and AI-safety review  
**Repository:** `/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1`  
**Live execution:** `open-live-reviewer-v6-gpt-5-6-sol-medium-cap1000-20260813`  
**Disposition:** exact 1,000-signal canary completed and preserved; further live execution is not recommended yet

This report is deliberately more detailed than the ordinary run summary. It reconstructs the
pre-repair failure, explains every material change and why it was chosen, states the ideal behavior
that each change was meant to produce, compares those expectations with the actual live behavior,
and separates direct proof from interpretation.

The shorter metric-oriented companion report is
`docs/learnings/companyyear-open-1000-live-review-20260813.md`. The immutable execution bundle and
retained PostgreSQL database are the authority when this report and a derived summary differ.

---

## 1. Executive review decision

The repair substantially improved **canonical safety**, **identity authority**, **citation
closure**, **revision routing**, **uncertainty handling**, and **lifecycle noninterference**. Those
are real results, not merely test expectations:

- all 66 physical model transports succeeded;
- all 1,000 deliveries were durably handled at the exact authorized boundary;
- 985 immutable Evidence rows were retained and 15 exact duplicates were safely replayed;
- source-native author identity produced 976 exact author bindings with zero ambiguous or
  unresolved bindings;
- every admitted Proposition's Objects were authorized by the Evidence cited by that action;
- no Search-retrieved but unrelated Proposition was replaced or retired;
- all three explicit rumors remained Evidence only;
- all seven conflicting perspectives were stored with qualification and attribution;
- the database, portable tenant export, runtime receipt, event journal, and model-call ledger all
  closed consistently.

However, the repair did **not** produce stable high-value Proposition compression, which is the
central product claim under review. The run had two sharply different regimes:

| Regime | Routine signals | Routine Propositions | Retention | Character compression |
|---|---:|---:|---:|---:|
| Before ordinal 761 | 729 | 0 | 0.0% | 55.58:1 |
| Ordinals 761-1,000 | 228 | 207 | 90.8% | 1.11:1 |

The transition began when Trusted Admission rejected a compact six-action response because it
treated ordinary pronouns such as `it` and `its` as unknown canonical Objects. The repair response
expanded the batch from six actions to nineteen almost record-by-record memories and discarded two
multi-Evidence conflict syntheses. Subsequent batches continued producing 17-20 memories per
twenty-signal batch.

Therefore the correct reviewer verdict is:

> Fyralis now has strong evidence for a safe, identity-authorized, receipt-complete canonical
> memory substrate. It does not yet have stable live evidence for the product's core proposition:
> durable, valuable, longitudinal compression of company understanding.

The next engineering action should be narrow: repair the deterministic pronoun/coreference
admission defect, measure repair semantic drift, add windowed compression stop conditions, and
budget the complete rendered prompt. The result does **not** justify redesigning identity,
loosening lifecycle authority, adding automatic subsumption, or running more signals under the
same bytes.

---

## 2. Evidence and claim taxonomy

This dossier uses four claim levels.

| Label | Meaning |
|---|---|
| **Confirmed** | Directly supported by current code, PostgreSQL rows, immutable receipts, ledgers, or deterministic tests |
| **Expected** | The predeclared ideal behavior the repair was designed to produce |
| **Inferred** | Best causal interpretation of a measured pattern, but not isolated by a controlled experiment |
| **Not proven** | A plausible capability for which this run contains insufficient scope or evidence |

Important proof boundaries:

1. Provider-free tests prove deterministic code behavior, not live semantic quality.
2. One open-development canary proves the named 1,000-signal interaction, not sealed or production
   behavior.
3. Correct Object authorization proves identity selection authority, not full predicate or actor-role
   entailment.
4. A global metric can hide time-local collapse; both global and windowed results are reported.
5. `cost_microusd=0` means that pricing was not configured, not that the run was free.
6. The absence of a checkpoint inside the first 1,000 ordinals means there is no official
   CompanyYear question-answer score for this slice.

---

## 3. The pre-repair system and the reviewer problem statement

### 3.1 What the paused v4 run had already proven

The preserved v4 run processed 3,263 native signals before the user requested a controlled stop.
It showed that the substrate was operationally serious:

- 3,218 durable Evidence insertions;
- 2,939 immutable Proposition rows, of which 2,915 were current;
- complete basis and access receipts;
- 262 of 262 physical provider transports succeeded;
- preserved model calls, workflow attempts, database state, and portable artifacts.

This was meaningful evidence for the Evidence Ledger and canonical write machinery.

### 3.2 Why the reviewer still rejected the company model

The same run exposed three product-level failures.

#### Identity failure

- 237 confirmed false canonical Person selections;
- those errors were 81.4% of promoted ambiguous Person selections;
- approximately 8.13% of current Propositions were affected.

The system could see several Persons with the same or similar display names and let contextual name
matching choose among them, even though provider-native author identifiers already existed in the
source-shaped data.

#### Lifecycle-authority failure

- 24 replacements occurred;
- 20 represented valid source-revision continuity;
- 4 falsely superseded distinct events merely because Search/relevance made an existing
  Proposition visible.

The core authority error was structural: the runtime placed both directly affected lifecycle
targets and arbitrary Search-discovered current Propositions into one mutable handle set. Retrieval
relevance unintentionally became mutation authority.

#### Compression failure

- 2,915 current Propositions existed for 3,218 Evidence rows;
- the model averaged 19.34 actions per twenty-signal batch;
- 2,907 routine/story Proposition versions averaged 98.7% of their basis Evidence length;
- only 5 support links and no retirements were formed;
- prompt median was 89,741 characters, p95 was 123,160, and maximum was 179,545;
- Search occurred only 26 times across 262 physical calls;
- 21 of 24 perspective statements omitted an explicit date;
- only three long documents had been reached, with inconsistent semantic atomicity.

The reviewer therefore described the system as a trustworthy Evidence/canonical-write substrate,
but not yet a trustworthy long-horizon company model. The desired target was summarized as:

> Evidence-complete, Proposition-sparse, identity-authorized, and continuity-gated.

### 3.3 User clarification that shaped the repair

The user made two important product decisions:

1. Use source-native identity already supplied by each signal source to bind a person's source
   representation to the existing canonical Person.
2. Prefer retrieval of existing Propositions over raw Evidence when sufficient current Memory
   exists, because valuable Proposition compression is the core offering rather than an optional
   optimization.

Those decisions ruled out an invasive parallel actor/label identity model and ruled in a
Proposition-first semantic cache with Evidence fallback and complete citation closure.

---

## 4. Repair philosophy and non-goals

The implementation followed five constraints.

1. **Reuse existing canonical primitives.** Evidence, Object, Object source reference,
   Proposition, and existing lifecycle links remained the canonical model.
2. **Separate relevance from authority.** Search may inform but may not independently authorize
   destructive lifecycle change.
3. **Keep Evidence exhaustive and Memory selective.** No source occurrence should be lost merely
   because it is not valuable enough to become a Proposition.
4. **Fail closed on identity and access.** A generated Person must be authorized by that action's
   own cited Evidence.
5. **Measure before inventing automatic synthesis semantics.** The repair may diagnose compression
   pressure, but it may not automatically retire or subsume Memory without an accepted lifecycle
   meaning.

### 4.1 Complexity intentionally not added

The implementation did **not** add:

- an `ObjectSourceLabel` table;
- an `EvidenceSourceActor` table;
- a second actor identity graph;
- a new canonical Proposition kind/facet ontology;
- automatic canonical synthesis or input subsumption;
- fuzzy duplicate merging;
- Search-based replacement authority;
- a generic continuity graph;
- inferred parent-document structure;
- live embedding activation;
- a new schema migration for this repair.

This matters to review: most of the repair is a correction of data flow and authority boundaries,
not a broad rearchitecture.

---

## 5. System change map

```mermaid
flowchart LR
    S["Provider-shaped signal"] --> N["Native normalization"]
    N --> E["Immutable Evidence append"]
    N --> SR["Existing Object source reference\nsource instance + author + native locator"]
    SR --> B["Literal author mention binding"]
    E --> B
    B --> R["Retrieval snapshot"]
    P["Current Propositions"] --> R
    R --> A["Semantic model\nSearch + sparse lifecycle proposal"]
    A --> T["Trusted Admission"]
    B --> T
    T --> M["Canonical Proposition Memory"]

    T -. "Person allowed only from\naction-cited Evidence binding" .-> B
    R -. "corroboration context" .-> A
    R -. "direct-impact lifecycle targets only" .-> A
```

At a high level, the changes were:

| Work package | Defect addressed | Smallest implemented mechanism | Intended ideal |
|---|---|---|---|
| Native identity | Same-name Person ambiguity | Reuse existing Object source references for native authors; action-local Person authorization | Zero false Person selection without inventing implicit mentions |
| Lifecycle authority | Search similarity could authorize replacement | Split corroboration handles from direct-impact lifecycle handles | Relevant Memory informs; only proven continuity mutates |
| Sparse Memory | Nearly every Evidence became a Proposition | Prompt v7 value rubric, partial trigger contribution, exact duplicate challenge | Routine Evidence retained without routine Memory copying |
| Proposition-first Retrieval | Evidence consumed optional context before compressed Memory | Shared per-need Proposition-first optional allocator with Evidence fallback | Existing understanding reused before raw history, with no Evidence starvation |
| Temporal fidelity | Transient claims lost time and Proposition time paths were incomplete | Time-anchor prompt requirement; basis-only Proposition temporal joins | Time-sensitive understanding remains explicitly scoped |
| Long documents | Isolated sections lacked bounded context | Previous/next active-section expansion after selected seed | Coherent document synthesis within existing budgets and ACLs |
| Evaluation | Global scores hid causes | Per-signal topology, prompt components, repair attempts, synthesis pressure, portable state | Explain exactly where safety or compression changes regime |
| Corpus validity | Revision and staged-story identities were inconsistent | Strong normalized-candidate validator and digest-separated corpus v3 | Provider use begins only after canonical replay identity is proven |

---

## 6. Detailed implementation changes

### 6.1 Source-native identity binding

#### Original defect

Native records already carried a stable author locator, but the CompanyYear executor bound author
mentions by display name. Same-name or alias-heavy Persons could therefore be ambiguous even when
the source itself knew exactly which native actor produced the record.

#### Implemented change

In `src/fyralis/app/companyyear.py`:

1. After the Evidence append is durable, the executor validates that the signal's declared author
   resolves to a known Object of kind `Person`.
2. It constructs the existing `SourceReferenceInput` using:
   - the exact source instance;
   - namespace `author`; and
   - the normalized native `author_locator`.
3. It registers that mapping with the existing Object source-reference API using a deterministic,
   mapping-derived command ID.
4. It uses an invocation-local map to reject two canonical Persons claiming the same
   `(source instance, namespace, native locator)`.
5. When and only when the author's textual surface occurs in the Evidence body, the binding uses
   the exact source reference rather than name resolution.
6. Other entity mentions retain the existing name-resolution path.
7. Runtime events record the native author identity and each binding's resolution basis.

The executor does not scan and pre-register all future authors. Registration is just-in-time after
Evidence durability, which avoids exposing future identities at ordinal 1 and avoids replaying
roughly eighteen thousand mapping commands on every resume.

#### Trusted semantic firewall

Identity binding alone would not prevent a model from mentioning a different visible Person. The
trusted contract was therefore extended without a database migration:

- Retrieval's `ExposedEvidence` carries the Object IDs resolved for that specific Evidence.
- Semantic `IssuedEvidence` carries the same bound set.
- `IssuedObject` carries the trusted Object kind.
- Admission validates that all bound IDs are inside the issued Object set.
- For each generated action, every grounded Person must appear in the union of bound Object IDs for
  that action's own cited Evidence.
- A Person visible only through another Evidence item is not enough.
- Diagnostics expose opaque handles, never hidden canonical Object IDs.
- Non-Person grounding is unchanged.
- `same_as` remains a handle-and-lineage operation and is not reinterpreted as generated-language
  Person entailment.

#### Expected ideal behavior

- A source-native author is resolved exactly even if two Persons share a display name.
- The model cannot smuggle a visible but uncited Person into a new or replacement Proposition.
- Missing literal author text causes no invented Evidence mention.
- Resume is idempotent.
- Identity authorization remains separate from role entailment.

#### Provider-free proof

Focused tests cover:

- two same-name Persons where name matching is ambiguous but native author binding is exact;
- split execution and idempotent resume;
- conflicting native author mappings rejected before provider construction;
- unresolved and ambiguous Person mentions exposing no authorized IDs;
- a real source reference flowing from Object registration through Evidence binding, Retrieval
  exposure, and trusted `remember` admission;
- action-local union of two cited Evidence items;
- rejection of Person smuggling during `remember`, `replace`, and `retire`;
- unchanged independent and same-source `same_as` behavior.

#### Actual live result

| Metric | Actual |
|---|---:|
| Source references newly added | 960 |
| Repeated mappings reused idempotently | 40 |
| Author bindings using source reference | 976 |
| Other name-based bindings | 2,931 |
| Ambiguous bindings | 0 |
| Unresolved bindings | 0 |
| Total Proposition/Object links | 679 |
| Proposition/Object links not authorized by cited Evidence | 0 |

Twenty-four deliveries had no literal author binding: ten duplicates, five routine records without
an author surface, and nine story records. This is the expected conservative behavior.

#### What this proves and does not prove

**Confirmed:** exact native Person selection and action-local Person authorization worked in this
slice.  
**Not proven:** if Evidence binds Alice, the system still needs semantic judgment to distinguish
“Alice attended” from “Alice approved.” The firewall proves identity, not actor role or predicate
entailment.

---

### 6.2 Lifecycle authority: relevance may inform, but not mutate

#### Original defect

The Semantic Loop merged bootstrap Propositions and all Search-discovered current Propositions into
one context. Assimilation then issued every current handle as mutable. Trusted Admission correctly
checked that a target was issued and current, but the issue set itself was too broad. This made
Search relevance sufficient authority for `replace`, `retire`, or same-source `same_as`.

#### Implemented change

In `src/fyralis/semantic_loop/runtime.py`, `types.py`, `admission.py`, and `errors.py`:

- `ASSIMILATE` receives an empty lifecycle-mutable target set.
- `RECONCILE` receives only current Propositions directly affected by the source revision or
  identity correction.
- `QUESTION` receives no mutation authority.
- All issued current Propositions in non-question runs remain available as corroboration context.
- `replace` and `retire` require lifecycle authority.
- Same-source `same_as` requires lifecycle authority because it changes basis lineage.
- Independent-source `same_as` may use corroboration authority and creates a Support link.
- Exact normalized duplicate `remember` attempts against an issued current Proposition receive a
  typed deterministic challenge instructing the model to use `same_as` when equivalence is real.

The duplicate check is intentionally narrow: NFKC normalization, case folding, whitespace
normalization, exact meaning equality, and the identical Object set. It is not fuzzy equivalence
and does not silently merge access-separated hidden Memory.

#### Expected ideal behavior

- A similar Search hit may guide synthesis or receive independent support.
- It cannot be replaced or retired merely because it is relevant.
- A direct source revision may replace or retire only its proven current impact targets.
- Distinct events concerning the same project remain distinct current Propositions.
- Exact visible duplicate creation is challenged, not automatically accepted.

#### Provider-free proof

The focused matrix proves:

- an assimilation Search hit appears only in corroboration handles;
- attempted `replace`/`retire` is rejected and repaired without mutating the predecessor;
- independent `same_as` still creates Support;
- same-source revision `same_as` still updates basis under lifecycle authority;
- direct reconciliation replacement/retirement remains legal;
- same-project, different-event regression preserves both events;
- question mode has neither lifecycle nor corroboration mutation authority;
- exact issued duplicate is challenged and can be repaired to `same_as`.

#### Actual live result

| Lifecycle operation | Count |
|---|---:|
| Remember | 228 |
| Support | 1 |
| Replace | 0 |
| Retire | 0 |
| Supersession links | 0 |
| Retirement rows | 0 |

Five head-advancing revisions created reconciliation scopes. None had a current directly affected
predecessor Proposition, so the runtime issued zero lifecycle targets and admitted five new
memories. Six novel non-head historical revisions were retained without semantic routing.

#### Evaluation

**Confirmed safety pass:** no arbitrary Search result was mutated and no false supersession
occurred.  
**Qualified capability result:** zero replacements means this slice did not live-exercise a valid
direct-impact replacement. Provider-free tests cover that path, but live longitudinal updating is
not established by this canary alone.

---

### 6.3 Sparse, value-bearing Proposition Memory

#### Original defect

The previous prompt strongly encouraged complete trigger accounting in a way the model interpreted
as nearly one Memory action per Evidence occurrence. The resulting Propositions repeated routine
status records and source-template boilerplate. Evidence was already durable, so this repetition
did not preserve otherwise-lost information; it merely copied it into the semantic cache.

#### Implemented change

Prompt identity advanced to `semantic-finalization-v7`. It explicitly states:

- Evidence preserves every occurrence.
- Proposition Memory is a sparse durable semantic cache.
- Create or change Memory for reusable durable understanding, including:
  - current company state;
  - decision, commitment, requirement, or ownership;
  - material risk, forecast, or attributed perspective;
  - reusable dependency or explanation;
  - major independently referenceable event; or
  - genuine multi-Evidence synthesis.
- Routine logging, monitoring, operational churn, and repeated observations should produce no
  action unless they change durable understanding.
- In a plural batch, actions may cite only the valuable triggers they need; uncited triggers are
  deterministically accounted as `no_change`.
- Transient claims require an explicit time anchor.
- Exact issued-current duplicates receive a trusted challenge.

No new lifecycle operation was added. No deterministic code attempts to infer semantic
subsumption. Sparse admission remains a model/prompt policy bounded by trusted safety checks.

#### Expected ideal behavior

- Most routine records remain Evidence only.
- A twenty-record batch may yield zero, one, or a few durable actions.
- Conflicting records about one state become one qualified multi-Evidence understanding where
  appropriate.
- Current Propositions function as a compressed semantic cache rather than a second ledger.
- Retention and compression remain stable as Memory grows.

#### Actual live result: healthy first regime

Through ordinal 760:

- 729 routine signals were processed;
- zero routine Propositions were created;
- the fifteen current Propositions were high-value perspectives, document synthesis, story facts,
  and revision-related facts;
- Evidence-to-Proposition character compression was 55.58:1.

This was almost exactly the intended behavior.

#### Actual live result: failed second regime

From ordinal 761 through 1,000:

- 228 routine signals arrived;
- 207 became routine Propositions;
- 213 total Propositions were created from 236 new Evidence rows;
- Evidence contained 60,158 characters;
- new Proposition meanings contained 54,001 characters;
- character compression fell to 1.11:1;
- the next ten write-producing batches produced 17-20 remembers each.

The overall routine retention rate was 207/957 = 21.6%, superficially under the declared 25%
threshold. That aggregate is unacceptable because it averages a healthy 0/729 regime with a failed
207/228 regime.

#### Evaluation

**Confirmed:** the prompt/model combination can produce excellent sparse behavior and compact
multi-Evidence synthesis.  
**Confirmed:** that behavior was not stable after a deterministic admission repair expanded one
batch.  
**Inferred:** the newly admitted noisy current Memory likely reinforced the record-copying pattern
because it became visible context for subsequent batches. The abrupt and persistent transition
supports this explanation, but a controlled replay/A-B comparison is needed for causal proof.

---

### 6.4 Proposition-first Retrieval

#### Original defect

Search and bootstrap already had mandatory lifecycle and citation closure, but optional candidates
were allocated through a mixed-domain fairness window. Raw Evidence could consume slots before
current Proposition Memory, even when a compressed current Proposition already served the same
information need.

#### Implemented change

`src/fyralis/retrieval/postgres.py` now uses one shared deterministic optional-lane allocator for
bootstrap and Search:

1. Mandatory trigger/target items, exact anchors, and complete visible basis/lifecycle closure are
   selected outside optional competition.
2. For each information need, the allocator first gives one eligible Proposition a chance.
3. If no Proposition serves that need, Evidence remains an immediate fallback.
4. Remaining optional capacity is spent on Propositions before Evidence.
5. Results retain typed lane accounting so evaluation can see which domain consumed capacity.

This is a selection priority, not an Evidence ban. Every exposed Proposition still carries its
complete visible basis closure, and Evidence can still be selected directly when it is exact,
mandatory, novel, or no Proposition covers the need.

#### Expected ideal behavior

- Current Memory serves as the default semantic cache.
- Raw Evidence supplies novelty, exact source detail, counterevidence, and citation closure.
- Existing compressed understanding reduces repeated raw context.
- No information need is starved merely because it lacks a Proposition.

#### Provider-free proof

- shared allocator behavior is deterministic under reversed lane/item order;
- one Proposition per need is preferred before Evidence fallback;
- Evidence-only needs remain covered;
- mandatory basis and history closure remains complete;
- typed lane reports reconcile;
- a provider-free four-policy ablation receipt compares Proposition-first, Evidence-only,
  rolling-summary, and Proposition-memory policies at a shared access/context budget with zero
  physical model calls.

The ablation is deliberately declarative. It proves policy mechanics and receipt determinism, not
live PostgreSQL/model semantic superiority.

#### Actual live result

Search occurred seven times across 66 physical calls. Search helped recover story Evidence and
formed one explicit Support link, but its rate was not materially higher than in v4:

- v4: 26 Searches / 262 calls = 9.9%;
- new canary: 7 Searches / 66 calls = 10.6%.

Current Propositions occupied 397,934 prompt characters across all calls, while visible Evidence
occupied 1,623,716. Proposition-first optional allocation worked structurally, but it could not
solve prompt size or compression by itself because:

- mandatory trigger Evidence still had to be visible;
- complete cited basis closure is non-negotiable;
- Object/source and metadata overhead was large; and
- after ordinal 761 the current Proposition cache itself became noisy.

**Confirmed:** the retrieval priority and fallback contract functioned safely.  
**Not proven:** live semantic quality superiority over an equal-budget Evidence-only policy.

---

### 6.5 Temporal behavior

#### Implemented change

- Prompt v7 requires transient state, forecasts, risks, and perspectives to preserve explicit time
  qualification.
- TIME Retrieval programs now cover both Evidence and Proposition domains.
- Proposition temporal matching joins only through Evidence links whose role is `basis`.
- Noncanonical temporal diagnostics are rebuildable and do not become Memory authority.
- Retrieval program identity advanced to the corresponding v3 temporal contract.

#### Expected ideal behavior

- A perspective or temporary state is not emitted as an eternal company fact.
- Proposition time is derived from its factual basis, not unrelated corroboration.
- Time filters can reuse current Proposition Memory where appropriate.

#### Actual live result

- 223 of 228 Proposition meanings contain an explicit date anchor.
- all 7 perspective-conflict Propositions retained uncertainty and attribution.
- all 3 rumor records produced no Proposition.
- 86 meanings include a descriptive qualification marker such as unverified, provisional,
  tentative, partial draft, or no confirmed root cause.

This is a clear improvement over v4, where 21 of 24 perspectives omitted explicit dates. The count
is a linguistic fidelity metric, not a formal entailment score.

---

### 6.6 Long-document context

#### Implemented change

When Retrieval selects a document content seed, it may append the previous and next section from
the frozen active revision. SQL rechecks tenant/access, Evidence cutoff, catalog snapshot, and
entitlement snapshot. Neighbors:

- are appended only after a seed is selected;
- receive neutral score zero with `DOCUMENT_NEIGHBOR` provenance;
- consume existing global result, character, and per-document limits;
- never fan out from exact or title-navigation candidates.

Parent expansion was intentionally omitted because current normalizers do not populate a stable
`parent_section_key`; heading text is not treated as invented structure.

#### Expected ideal behavior

- selected sections have enough local context for coherent understanding;
- document retrieval remains active-revision, access, and budget safe;
- long documents yield a small number of useful reusable Propositions.

#### Provider-free proof

Tests cover active revision, seed ranking, exact non-fanout, global/character/per-document budgets,
and neighbor ACL/snapshot behavior. The scale assay used 100,000 active document sections in
addition to 100,000 Evidence and 100,000 Propositions; both lexical indexes were used, the result
contained four items and 219 context characters, with bootstrap and Search around 5.99 and 6.07
seconds respectively on the disposable proof database.

#### Actual live result

One 13,840-character plan became six coherent Propositions covering economics/ownership, operating
rationale, completion criteria, risks, milestones, and named follow-up work. That is a strong
single-document result. One example is insufficient to claim broad document-semantic quality.

---

### 6.7 Evaluation and observability

#### Implemented change

The execution bundle now records enough detail to reconstruct causal behavior without persisting
private chain-of-thought:

- signal role, source profile, provider category, content size, revision, access, and entity set;
- native author locator disposition and binding resolution basis;
- Evidence replay/insert/head/historical disposition;
- assimilation/reconciliation/no-route outcome;
- frozen Retrieval snapshot and Search result receipts;
- exact structured model responses and repair diagnostics;
- Memory action/link topology;
- prompt component sizes for both success and error records;
- per-stage timing and resource samples;
- database table counts, portable export hashes, and runtime/config/corpus identities.

Read-only synthesis-pressure analysis identifies potential compression opportunities but cannot
write or retire canonical Memory. The four-policy retrieval ablation produces an immutable,
queryable, provider-free receipt.

#### Expected ideal behavior

- distinguish provider transport failures from deterministic system rejection and model quality;
- distinguish healthy global averages from local failure regimes;
- replay the causal sequence from source record through Evidence, semantic action, and Memory;
- preserve a portable queryable state at every controlled boundary.

#### Actual result

The diagnostic additions were essential: they isolated the exact first bad transition,
distinguished `unknown_object[it/its]` from provider failure, measured the six-to-nineteen action
expansion, and showed that the global 21.6% routine-retention score concealed a 90.8% terminal
window. This work package passed its core purpose.

---

### 6.8 Corpus generator and preflight validity

#### First corpus defect: incoherent revisions

The old r2 generator copied the predecessor source item and content but retained the random current
iteration's author, entities, and provider metadata. In the preserved v1 corpus:

- open: 564 of 566 revisions had author mismatch, 566 entity-set mismatch, and 566 non-native
  attribute mismatch;
- sealed: all 566 revisions failed all three invariants.

The generator was fixed so a revision preserves predecessor author, entity set, and non-native
attributes while advancing revision identity and timestamps. Validation now proves author kind,
unique native author mapping, provider/category consistency, and revision coherence.

#### Second corpus defect: staged story replay collision

The first post-repair live preflight found 43 immutable Evidence identity conflicts per company
before provider construction. Distinct story stages reused the same
`(source instance, source item, revision)` but had different content. The Evidence Ledger would
correctly interpret the second payload as a conflicting replay.

The source item key was minimally changed to include stage identity. The validator now normalizes
every candidate, indexes the exact Ledger replay identity, and requires any repeated identity to be
byte-equivalent. The failed v2 corpus was preserved; a new digest-separated v3 corpus was
materialized.

#### Current corpus identity

- generator: native v5;
- 104,094 total signals/native records across open and sealed companies;
- 48 source profiles per company;
- 1,152 semantic events total;
- 384 questions total;
- 52,047 signals per partition;
- digest:
  `464a09d288b0fe14f9baf2f40eab22fb7e2bce7a7ec4d97d148289e7778f98ce`.

Open preflight proved zero replay conflicts across 50,718 triggers, 2,633 batches, and 48
long-document batches. Maximum mandatory bootstrap content was 29,422 characters, below the
configured 40,000-character Retrieval ceiling.

#### Reviewer significance

The preflight collision is not a live-model failure. It is positive evidence that the system
refused invalid evaluation bytes before a provider call, preserved the failed corpus, and required
a new digest for the corrected workload.

---

## 7. Files and contracts changed

At report time, the repair remains a local uncommitted change set bound into the execution by its
runtime digest. It comprises 45 tracked paths with 3,134 insertions and 317 deletions, plus new
tests, evaluation modules, corpus manifests/artifacts, the ablation receipt, and the live bundle.
The worktree is intentionally not represented as a clean commit.

### 7.1 Main production paths

| Area | Primary paths | Material change |
|---|---|---|
| CompanyYear runtime | `src/fyralis/app/companyyear.py` | native author registration/binding, preflight, diagnostics |
| Bundle/ledger | `src/fyralis/app/companyyear_bundle.py` | prompt telemetry persistence, closeout analysis |
| Corpus | `src/fyralis/evaluation/long_horizon.py` | coherent revisions, distinct staged identities, stronger validators |
| Model adapter | `src/fyralis/evaluation/model_adapter.py` | prompt-component telemetry |
| Semantic authority | `src/fyralis/semantic_loop/runtime.py`, `admission.py`, `types.py`, `errors.py` | lifecycle/corroboration split, Person firewall, duplicate challenge |
| Prompt/provider | `src/fyralis/semantic_loop/prompts.py`, `src/fyralis/providers/codex_cli.py` | sparse value rubric, time anchors, repair wording, v7 contract |
| Retrieval | `src/fyralis/retrieval/postgres.py`, `types.py`, `algebra.py`, `execution.py`, `temporal.py` | Proposition-first lanes, bound Objects, temporal joins, document neighbors |
| Evaluation | `src/fyralis/evaluation/retrieval_ablation.py`, `synthesis_pressure.py` | provider-free policy comparison and read-only compression diagnostics |
| CLI/scripts | `scripts/run_companyyear_corpus.py`, `materialize_long_horizon_corpus.py`, `run_retrieval_ablation.py`, `run_retrieval_scale.py` | current corpus/run selectors and proof runners |
| Public contract | `architecture/public_api_snapshot.json` | regenerated issued/exposed contract surface |

### 7.2 Focused proof areas

The changes added or strengthened tests for:

- source-native same-name Person resolution and resume idempotency;
- conflicting native author mapping preflight rejection;
- corpus revision coherence and exact Evidence replay identity;
- action-local Person authorization and exposure closure;
- Search/corroboration versus lifecycle mutation authority;
- independent and same-source `same_as` semantics;
- exact duplicate challenges;
- sparse prompt and partial-trigger accounting;
- Proposition-first per-need allocation and Evidence fallback;
- basis-only Proposition temporal predicates;
- active-revision document neighbor expansion;
- 100k document-section scale behavior;
- prompt telemetry round-trip/backward compatibility;
- read-only synthesis pressure;
- provider-free four-policy ablation receipt determinism.

The pre-live full gate passed formatting, Ruff, strict mypy across 100 source files, architecture,
public contracts, I0-I10, and all 465 tests.

---

## 8. The ideal live behavior declared before execution

The live run was not evaluated against “did it finish?” alone. The desired behavior was:

| Dimension | Ideal expectation |
|---|---|
| Exact processing boundary | Stop with `next_ordinal=1001`, `native_records_read=1000`, no ordinal 1001 |
| Evidence | Preserve every novel occurrence, exact replay, revision, and historical version |
| Identity | Zero false ambiguous Person selection; native identity wins where a literal mention exists |
| Citation/Object closure | Every admitted Object authorized by that action's cited Evidence |
| Lifecycle | No assimilation Search-based replacement; only direct revision impacts mutable |
| Routine compression | Most routine records remain Evidence only; stable windows comfortably below 25% retention |
| Multi-Evidence synthesis | Conflicting/repeated records collapse into a few reusable qualified Propositions |
| Hidden story | Primary fact captured when sufficiently valuable; corroboration adds Support or no change; rumor adds no Memory |
| Perspectives | Explicit source attribution, uncertainty, and time anchor |
| Long document | A small coherent set of document-level Propositions |
| Retrieval | Propositions reused before raw Evidence when they answer the need; Evidence fallback remains |
| Prompt efficiency | median complete rendered prompt <=40,000 characters; maximum <=60,000 |
| Reliability | No provider/system terminal failure; physical calls <=300 |
| Closeout | Queryable live database, gzip export, database dump, receipts, hashes, and zero running work |

The 25% routine threshold was always an outer global ceiling, not a definition of quality. A stable
valuable system should be materially sparser and should not contain windows approaching one
Proposition per routine Evidence.

---

## 9. Exact live experiment protocol

### 9.1 Frozen identities

- execution ID: `open-live-reviewer-v6-gpt-5-6-sol-medium-cap1000-20260813`;
- bundle:
  `artifacts/evaluation/companyyear-executions/open-live-reviewer-v6-cap1000-20260813`;
- tenant: `companyyear-northstar-open-open-live-review`;
- database: `postgresql:///fyralis_companyyear_a78dabadcf48`;
- model: `gpt-5.6-sol`;
- reasoning effort: `medium`;
- batch size: 20;
- bootstrap Retrieval ceiling: 40,000 characters;
- provider timeout: 180 seconds;
- physical model-call cap: 300;
- native record cap: 1,000.

### 9.2 Provenance digests

- Git HEAD: `a123b272167f66138acf42592bab2b5eb467297b`;
- dirty path count recorded by the run: 64;
- runtime digest:
  `a58b1be8b9a30d2d11c6d450b035b0073c0f567de491ab8611b872f672e195c3`;
- configuration digest:
  `542a5da2ad42aa7584d2da8c948120ae0e7cd27140e1e8aee32d3b0744124e77`;
- corpus digest:
  `464a09d288b0fe14f9baf2f40eab22fb7e2bce7a7ec4d97d148289e7778f98ce`;
- database identity:
  `0eb3a70960a23f4143af08cf4a32fda303b839d7465c13c773698b5f9199c875`;
- runtime receipt digest:
  `1ba5d9ce66e737debf0ed2f3e18002885565741a0e974ef0dc8ec90e66c6304b`.

The dirty worktree is not concealed. The runtime digest, configuration digest, corpus digest,
database identity, execution ID, and artifact hashes are the reproducibility boundary.

### 9.3 Terminal state

- `state.next_ordinal = 1001`;
- `state.counters.native_records_read = 1000`;
- `completed_at = null`, correctly indicating the 52,047-signal partition is incomplete;
- `run.json.status = partial`;
- ordinal 1,001 was not processed;
- no failure receipt;
- no running screen, Python, provider child, workflow, or semantic run;
- approximately 30 GiB free disk remained.

The run took approximately 22 minutes 34 seconds. Ingestion median was 56.7 ms per signal and p95
was 64.8 ms. Provider/semantic drains dominated wall time.

---

## 10. What actually entered the system

### 10.1 Signal mix

| Role | Count | Actual treatment |
|---|---:|---|
| Routine | 957 | healthy abstention before ordinal 761; record-copy regime afterward |
| Exact duplicate | 15 | no new Evidence and no semantic route |
| Revision | 11 | 5 head advances reconciled; 6 non-head histories stored without route |
| Perspective conflict | 7 | qualified, attributed Memory |
| Story primary | 3 | eventual 3/3 fact coverage, only 1/3 immediate primary capture |
| Story corroboration | 3 | basis or corroboration for all eventual facts |
| Story rumor | 3 | Evidence only |
| Long document | 1 | six coherent document-level Propositions |

All 48 source profiles appeared in the first 1,000 signals.

### 10.2 Evidence and workflow routing

- 1,000 append attempts;
- 985 immutable Evidence rows;
- 974 initial heads;
- 5 head advances;
- 6 novel historical non-head revisions;
- 15 exact duplicates;
- 974 assimilation routes;
- 5 reconciliation routes;
- 21 no-route outcomes;
- 50 completed assimilation batches;
- 5 completed reconciliation admissions;
- zero running or terminally failed semantic workflows at closeout.

This part of the system behaved ideally.

---

## 11. Proposition and update results

The canonical result contains 228 Propositions and one later Support update.

| Canonical operation | Count | Reviewer interpretation |
|---|---:|---|
| Remember | 228 | mix of valuable high-level facts and later low-value routine copies |
| Support | 1 | independent corroboration topology exercised once |
| Replace | 0 | no false supersession; valid live replacement path not exercised |
| Retire | 0 | no retirement need in this slice |
| Memory commits | 21 | atomic commits completed |
| Basis links | 229 | every Proposition has basis; one has two basis links |
| Corroboration links | 1 | independent support preserved |
| Proposition/Object links | 679 | all closed to cited Evidence bindings |
| Exact normalized duplicates | 0 | duplicate challenge/topology avoided literal duplicate meanings |

Only two Propositions have more than one Evidence link. That is low for a system whose core value
is multi-Evidence compression. It reflects the end-of-run record-copy regime more than a healthy
synthesis topology.

### 11.1 Proposition size

- minimum meaning length: 89 characters;
- median: 253;
- mean: 253;
- p95: 279;
- maximum: 461.

The problem is not exceptionally long individual sentences. It is the number of near-source-level
sentences and their repeated one-to-one basis topology.

### 11.2 Access closure

Every Proposition has at least one basis Evidence link. Creation-time access derivation matched
the union of cited Evidence in all 228 creation actions. One public Proposition later received
restricted executive corroboration without changing its original public basis. No public
Proposition was created solely from restricted Evidence.

### 11.3 Content quality before the failure

The first fifteen memories were the kind of semantic cache Fyralis is intended to build:

- explicitly qualified perspectives;
- a compact six-Proposition reading of a long plan;
- story facts with source provenance;
- revision-related durable observations;
- no routine operational copies.

### 11.4 Content quality after the failure

The later 207 routine Propositions were usually factually faithful, but many were not valuable
compression. They restated one source's date, project/customer/vendor, operational metric, and
recurring source caveat in roughly the same number of characters as the Evidence. Examples of the
topology problem:

- Project `BC87A6` appeared in 15 current Propositions;
- Project `6C4D8A` appeared in 13;
- Project `9CDDC4` appeared in 12;
- Project `B97F4E` appeared in 12.

These may be individually valid statements, but they do not yet form a compact reusable state or
explanation.

---

## 12. Special-case semantic quality

### 12.1 Rumors and perspectives

- 3/3 rumor signals produced no Proposition;
- 7/7 perspective-conflict signals produced qualified, source-attributed Propositions;
- no perspective was promoted as an unqualified company fact;
- 223/228 total meanings included explicit dates;
- 86 meanings included descriptive uncertainty or limitation markers.

This is a strong result for uncertainty discipline.

### 12.2 Hidden-story evaluation

The runtime and provider never saw oracle labels. The oracle was opened only after closeout.

All three stage-0 facts were eventually present:

1. Product `8A6F7B` architecture migration proposal on January 6, tracked value 41.
2. Customer `477E74` proposed for discovery on January 20, tracked value 20.
3. Customer `6DE6AF` proposed for discovery on January 27, tracked value 27.

But source timing and topology varied:

- only 1/3 was captured from the primary signal immediately;
- the Product fact was first remembered from corroboration;
- Customer `477E74` was remembered after Search recovered both primary and corroborating Evidence,
  both used as basis;
- Customer `6DE6AF` was remembered from primary Evidence and later gained the run's one explicit
  Support link;
- all three rumor signals remained Evidence only.

**Result:** eventual semantic recall 3/3, immediate primary recall 1/3, corroboration topology
inconsistent. There is no official checkpoint score because the first checkpoint occurs after the
authorized 1,000-signal boundary.

### 12.3 Long document

The 13,840-character plan produced six coherent reusable Propositions covering:

- ownership and economics;
- staged operating rationale;
- completion criteria;
- risk thresholds;
- milestones;
- named follow-up assignments.

This is the strongest direct evidence in the canary that the model can compress a long source into
useful Memory. It is one document, not a broad qualification.

---

## 13. The exact failure sequence

```mermaid
sequenceDiagram
    participant E as "20-signal batch at ordinal 761"
    participant M as "Semantic model"
    participant A as "Trusted Admission"
    participant R as "Repair model call"
    participant C as "Current Memory"

    E->>M: "19 routine records + 1 perspective"
    M->>A: "6 actions: 4 selected facts + 2 multi-Evidence conflict syntheses"
    A-->>M: "Reject: unknown_object[its]"
    M->>R: "Repair request with diagnostic"
    R->>A: "19 near-record-level actions"
    A->>C: "Commit valid but low-value Propositions"
    C-->>M: "Noisy Memory visible in later contexts"
    Note over M,C: "Subsequent batches produce 17-20 remembers"
```

### 13.1 Before the transition

Before signal ordinal 761 / Evidence sequence 750:

- 729 routine signals had arrived;
- none became routine Memory;
- only 15 high-value Propositions existed;
- compression was 55.58:1.

### 13.2 The compact first response

The triggering batch contained nineteen routine records and one perspective. The first
finalization proposed six actions:

- four selected durable observations; and
- two summaries combining conflicting states for the same projects across multiple sources.

This was the desired semantic behavior: ignore routine noise, preserve one material perspective,
and synthesize cross-source conflict rather than copy each record.

### 13.3 Deterministic rejection

Admission rejected the complete answer with `unknown_object[its]`. The offending forms were
ordinary coreferential language in phrases equivalent to:

- “described its delivery date”;
- “while its owner remained unresolved”; and
- a possessive project-state reference.

Across the whole run, four of 55 semantic runs needed repair. Every repair belonged to this same
deterministic class:

- `unknown_object[it]`: 1;
- `unknown_object[its]`: 3.

Provider transport succeeded on all 66 physical calls. This classification is therefore a system
admission defect, not a provider outage.

### 13.4 Repair expansion

The repair response avoided pronouns by expanding the response into nineteen nearly one-per-record
actions. It:

- increased action count from 6 to 19;
- lost the two cross-source conflict syntheses;
- admitted routine operational metrics and recurring boilerplate into current Memory.

This is directly reconstructable from the persisted attempts.

### 13.5 Persistent regime after repair

From ordinal 761 onward:

- 207 of 228 routine records became Propositions;
- ten later write-producing batches created 17-20 memories each;
- post-transition Evidence had 60,158 characters;
- post-transition Proposition text had 54,001 characters;
- compression was 1.11:1.

### 13.6 Failure attribution

| Observation | Attribution | Confidence |
|---|---|---|
| Pronouns rejected as unknown canonical Objects | deterministic system/admission defect | Confirmed |
| Six actions expanded to nineteen during repair | repair-quality failure | Confirmed |
| Two multi-Evidence syntheses disappeared | repair semantic drift | Confirmed |
| Later batches retained 17-20 routine records | model/policy behavior under changed Memory context | Confirmed observation |
| Noisy Memory reinforced later record copying | feedback-loop explanation | Inferred, not isolated |
| Identity/lifecycle code caused the compression collapse | unsupported | Rejected by evidence |
| Provider transport caused the collapse | unsupported | Rejected by 66/66 success |

The most plausible causal chain is that trusted admission destroyed one good compact response, the
repair inserted a bad example into current Memory, and that Memory then changed the model's local
behavior. Only the first two links are directly proven. A deterministic replay/A-B test is required
to prove the final feedback link.

---

## 14. Prompt and retrieval economics

### 14.1 Complete rendered prompt size

| Statistic | Characters | Declared target | Result |
|---|---:|---:|---|
| Minimum | 32,634 | — | descriptive |
| Median | 73,144 | <=40,000 | Fail |
| p95 | 100,516 | — | high |
| Maximum | 114,331 | <=60,000 | Fail |
| Mean | 68,746 | — | high |

Finalization median was 74,405 characters. Search median was 66,426.

The earlier v4 median was 89,741, p95 123,160, and maximum 179,545. The repair reduced those values
by approximately 18.5%, 18.4%, and 36.3% respectively, but the complete prompt still missed the
declared targets materially.

### 14.2 Component attribution across all calls

| Component | Characters | Share |
|---|---:|---:|
| Visible Evidence | 1,623,716 | 35.8% |
| Objects and sources | 1,249,883 | 27.5% |
| Instructions | 451,176 | 9.9% |
| Current Propositions | 397,934 | 8.8% |
| Retrieval metadata | 382,880 | 8.4% |
| Search history | 167,173 | 3.7% |
| Provider wrapper | 117,282 | 2.6% |
| Triggers | 75,261 | 1.7% |

Search history reached 45,430 characters in one call.

The important design lesson is that `bootstrap_max_characters=40000` caps Retrieval content, not
the complete provider request. Complete prompts also contain Objects, source descriptors,
instructions, metadata, prior Search exchanges, tool schemas, and provider wrapper text. A real
prompt budget must be enforced after rendering.

### 14.3 Usage and latency

- estimated input: 1,134,341 tokens;
- estimated output: 25,138 tokens;
- aggregate provider latency: 1,198,896 ms;
- physical calls: 66;
- Search responses: 7;
- finalization responses: 59;
- semantic runs: 55;
- no-change outcomes: 34;
- commits: 21;
- timeouts/provider errors: 0.

No cost conclusion can be drawn because no pricing schedule populated the cost field.

---

## 15. Baseline-to-repair comparison

| Dimension | Paused v4 evidence | Repaired 1,000-signal result | Review conclusion |
|---|---:|---:|---|
| Confirmed false Person selections | 237 | 0 action-local binding gaps; 0 ambiguous/unresolved bindings | Major safety improvement |
| False distinct-event replacements | 4 | 0 replacements of any kind | Safety pass; positive update path not live-exercised |
| Current Proposition density | 2,915 / 3,218 Evidence = 90.6% | 228 / 985 Evidence = 23.1% overall | Large aggregate improvement, but unstable |
| Routine retention | near-record-level broadly | 0/729 then 207/228 | Core stability fail |
| Proposition/Evidence length | routine/story average 98.7% | 55.58:1 then 1.11:1 compression | Healthy then collapsed |
| Explicit Support | 5 | 1 | sparse and inconsistent topology |
| Perspective date omission | 21/24 omitted | 7/7 perspectives qualified; 223/228 all meanings dated | Strong temporal improvement |
| Prompt median | 89,741 | 73,144 | 18.5% better, still fail |
| Prompt maximum | 179,545 | 114,331 | 36.3% better, still fail |
| Search rate | 26/262 = 9.9% | 7/66 = 10.6% | Essentially unchanged |
| Long-document result | 3 reached, inconsistent | 1 reached, six coherent Propositions | Encouraging but undersampled |
| Provider transport | 262/262 success | 66/66 success | Provider reliability not the limiting factor |

The repaired system is safer and globally sparser, but the terminal window proves that aggregate
improvement alone is not qualification.

---

## 16. Ideal-versus-actual acceptance matrix

| Requirement | Ideal | Actual | Verdict |
|---|---|---|---|
| Exact bounded execution | Stop after exactly 1,000 | `next_ordinal=1001`; ordinal 1001 untouched | Pass |
| Source-native Person identity | Exact where literal, no false selection | 976 source-ref bindings; zero ambiguous/unresolved | Pass |
| Action-local Person authority | Cited Evidence must bind generated Person | zero Person/Object closure gaps | Pass |
| No invented author mention | Locator alone must not fabricate text binding | 24 correct no-literal cases | Pass |
| Search/lifecycle separation | Relevance cannot mutate | zero arbitrary replacement/retirement | Pass |
| Revision conservatism | head advance reconciles; historical revision retained | 5 reconcile, 6 no-route historical | Pass |
| Rumor abstention | Evidence only | 3/3 no Memory | Pass |
| Perspective fidelity | attribution + uncertainty + time | 7/7 qualified; explicit dates | Pass |
| Long-document compression | few coherent reusable facts | 6 from one 13,840-char plan | Qualified pass |
| Immediate hidden-story recall | capture valuable primary fact | 1/3 | Fail/weak |
| Eventual hidden-story recall | recover all facts with evidence | 3/3 | Pass |
| Corroboration topology | support/no-change consistently | one Support; two different basis patterns | Qualified/weak |
| Stable routine sparsity | routine retention stays low in every window | 0% then 90.8% | Fail |
| Valuable multi-Evidence compression | group conflicting/repeated facts | compact attempt rejected; repair lost synthesis | Fail |
| Exact duplicate control | no literal duplicate current meanings | zero exact normalized duplicates | Pass |
| Prompt median | <=40k rendered characters | 73,144 | Fail |
| Prompt maximum | <=60k rendered characters | 114,331 | Fail |
| Provider reliability | no transport/timeouts | 66/66 success | Pass |
| Portable state | live DB equals export/dump | 61 tables, 36,764 rows exactly matched | Pass |
| Formal CompanyYear checkpoint | score scheduled questions | no checkpoint in first 1,000 | Not exercised |
| Production/sealed qualification | separate explicit gate | open development only | Not proven |

---

## 17. Artifact integrity and reproducibility

The retained live database and portable tenant export match exactly: 61 tenant tables and 36,764
rows, with no row-count differences. Gzip integrity and `pg_restore --list` pass.

| Artifact | Size/count | SHA-256 |
|---|---:|---|
| `state.json` | cursor state | `99341dcb1e853e332edec5cedef1eb94cb5bc8f615ee44e7b91a5cfaa768cf4d` |
| `run.json` | execution manifest | `68b8160285b7a6c8573b484cf7d862139442503497b3752ef335b1c94b408a56` |
| `analysis.json` | derived closeout analysis | `59c0068eeb4f6675d03fae3e69d9bf22f3a96aae2438af2b24da9dbec19dbc53` |
| `events.jsonl` | 2,054 events | `b2b4ad6ae1e23003bbb9ff633e353baa71df3415f2680997437f76e2bc751d51` |
| `model-calls.jsonl` | 66 calls | `003966c9f7f846bf496af21c233eb05c11bf07356510473f7fb7af6e16a30eb7` |
| runtime receipt | 2.1 KiB | `a7ced8e4ba05b6030fc4f64eb3f9161d2a5f2bc0e9b9a5041f886b89986d2692` |
| `tenant-state.jsonl.gz` | 2,871,507 bytes; 36,764 rows | `3b132a1488aa4d5f2649264ca929cfc2de00395a67bf20865473e08a8d3d4d63` |
| `database.dump` | 2,849,943 bytes | `02e371e3e38ba665a45eb3fdc352494cbee36028b2e6c161d07cd23e00a3462a` |

No query receipt exists because the first 1,000 ordinals include no scheduled checkpoint question.
No post-run live LLM analysis was performed against the saved state.

---

## 18. What this run proves

### 18.1 Confirmed by live execution

- exact source-native author selection over many source profiles and aliases;
- zero ambiguous/unresolved binding in the measured slice;
- action-local cited-Evidence Object closure;
- access derivation and safe later restricted corroboration;
- Evidence replay, exact duplicate, head-advance, and historical-revision routing;
- no Search-derived lifecycle mutation during assimilation;
- rumor abstention and qualified perspective retention;
- current Proposition/Search paths can recover missed primary Evidence;
- exact-bound closeout with live/portable database equality;
- the model can produce sparse behavior and compact multi-Evidence synthesis before a deterministic
  repair disrupts it;
- the deterministic grounder/repair path can destroy semantic compression even though all admitted
  writes are structurally valid.

### 18.2 Proven only provider-free

- a valid direct-impact replacement/retirement under the new lifecycle split;
- independent versus same-source `same_as` semantics across the complete test matrix;
- deterministic four-policy retrieval ablation;
- 100k Evidence/Proposition/document-section scale behavior;
- all corpus validation/tamper cases;
- exact pronoun behavior as currently coded, including the now-observed false-positive class.

### 18.3 Not proven

- semantic entailment beyond Object identity grounding;
- actor-role truth such as attended versus approved;
- stable primary-signal recall;
- stable valuable compression after Memory accumulation;
- automatic safe subsumption or retirement of noisy Propositions;
- broad long-document semantic quality;
- CompanyYear question answering at a scheduled checkpoint;
- sealed-partition behavior;
- external connector freshness/revision operation;
- live embedding application activation;
- production latency, cost, deployment, or traffic safety.

---

## 19. Recommended next changes

These are ordered by causal evidence and implementation simplicity.

### 19.1 Fix closed-class pronoun handling

Coreferential pronouns such as `it`, `its`, `they`, and `their` should not be proposed as unknown
canonical Object spans. Preserve fail-closed handling for unknown proper names and preserve the
action-local Person firewall.

Required proof:

- replay the compact six-action response and admit it without repair;
- prove a genuinely unknown named Object still fails;
- prove a visible Person absent from action-cited bindings still fails;
- prove no canonical ID leaks into repair prompts.

### 19.2 Measure repair semantic drift

For every repair, persist and compare:

- action count before/after;
- cited trigger set before/after;
- cited Evidence set before/after;
- meaning characters before/after;
- multi-Evidence action count before/after;
- `no_change` coverage before/after.

A syntactically valid repair is not semantically neutral.

### 19.3 Add windowed compression gates

At minimum, compute per assimilation window:

- routine Evidence count;
- routine Proposition count;
- routine retention ratio;
- Evidence-to-Proposition character compression;
- propositions per commit;
- multi-Evidence versus single-Evidence topology;
- repeated Object/state concentration.

Abort a canary after consecutive windows enter a record-copy regime. Do not allow an early healthy
window to mask a later collapse.

### 19.4 Budget the final rendered provider request

Enforce the target after all prompt components are rendered. Prioritize reductions in:

1. repeated Object/source descriptions;
2. visible Evidence representation while preserving mandatory text and citation authority;
3. repeated Retrieval metadata;
4. Search history, especially already incorporated rounds;
5. static instructions/provider wrapper where contract safety permits compaction.

Do not treat a 40k Retrieval ceiling as a 40k prompt ceiling.

### 19.5 Run deterministic replay before another live canary

Use frozen run receipts to compare at least:

- current pronoun behavior;
- repaired pronoun behavior;
- repair with the compact six-action response preserved;
- later batch behavior with and without the nineteen noisy Propositions visible.

This is the simplest way to test the inferred self-reinforcement mechanism.

### 19.6 Preserve current safety boundaries

Do not solve compression by:

- weakening Person identity authorization;
- letting Search authorize replacement;
- auto-retiring current Propositions;
- fuzzy-merging meanings;
- suppressing Evidence or basis closure;
- inventing document parent links;
- resuming this execution under changed runtime bytes.

### 19.7 Authorization boundary

Only after the focused repair, deterministic replay, provider-free/full gates, windowed stop policy,
and complete rendered-prompt budget pass should a fresh digest-separated live canary be considered.
It should remain capped. The sealed partition and full 52,047-signal run require separate explicit
authorization.

---

## 20. Suggested reviewer questions and direct answers

### Did the new identity design work?

Yes for the measured selection-authority problem. Native author locators were bound to existing
Person Objects through the existing source-reference mechanism, and all generated Object links
were closed to action-cited Evidence. It does not prove predicate or actor-role entailment.

### Did Proposition-first retrieval fix compression?

It fixed the deterministic optional-lane priority and preserved Evidence fallback. It did not by
itself ensure compression because mandatory Evidence remained necessary, the full prompt had large
non-Retrieval overhead, and the Proposition cache became noisy after ordinal 761.

### Was the model incapable of synthesis?

No. The first response at the critical batch contained two useful multi-Evidence conflict
summaries and only six actions. Deterministic admission rejected it for pronouns. The repaired
response lost those summaries and expanded to nineteen actions.

### Was this a provider outage or model transport problem?

No. All 66 physical calls succeeded. The first causal failure was deterministic
`unknown_object[it/its]` admission. Later over-saving is a model/policy behavior under accumulated
Memory, not a transport failure.

### Did lifecycle safety become too conservative?

It intentionally became conservative. No false supersession occurred. Because the five live
revision scopes had no current direct-impact target, no valid live replacement occurred either.
Provider-free tests demonstrate the positive direct-impact path; more live evidence is required.

### Does the 21.6% global routine-retention score pass?

No. It combines 0/729 with 207/228. The terminal 90.8% window is the relevant quality result.

### Is the run resumable?

The state is preserved and queryable, but it must not be resumed after code changes because the
runtime digest would no longer match. Any new qualification must use a fresh execution identity,
database, and bundle.

### Should Fyralis add automatic compression/subsumption now?

No. The system already produced compact synthesis before admission destroyed it. Automatic
subsumption lacks an accepted lifecycle meaning and could erase independent history or create
access errors. Fix the proven defect and remeasure first.

---

## 21. Final reviewer recommendation

Accept the implementation as evidence that Fyralis's conservative substrate is becoming robust:

- source-native identity binding is simple and effective;
- action-local Person authorization is materially safer;
- Search relevance is no longer lifecycle authority;
- Evidence/revision/access/citation receipts close correctly;
- uncertainty and time qualification improved;
- the diagnostic system can explain a live semantic regime change precisely.

Reject the stronger claim that Fyralis has qualified its core semantic-compression offering. The
run shows that the model can produce the desired sparse synthesis, but one deterministic trusted
repair can convert that synthesis into one-record/one-Proposition Memory and the degraded regime can
persist. Whole-prompt size also remains well above the declared target.

The correct disposition is **safety substrate: pass; stable valuable compression: fail; larger live
run: no-go pending focused repair and requalification**.
