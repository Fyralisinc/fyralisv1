# Fyralis v1 entity-resolution evolution plan

## Status, reading time and purpose

- Status: accepted staged design; documentation only. No runtime, schema, migration, model,
  connector or production change is authorized merely by this plan.
- Intended reading time: approximately 25 minutes.
- Scope: source-aware mention extraction, explainable exact Evidence/Object binding, bounded
  candidate production, qualified contextual linking, automatic provisional identity formation,
  promotion and evidence-backed identity lifecycle.
- Explicitly outside this plan's implemented state: a relationship graph, global entity clustering,
  automatic Object split and production activation.

This plan evolves the existing `fyralis.objects` identity core without discarding its strongest
properties. Today, exact source references outrank names, aliases may be ambiguous, unresolved is a
valid result, binding decisions are append-only, corrections name their predecessor, Object merges
preserve primitive identities and Retrieval freezes separate Object and binding cutoffs. Those are
the foundation, not legacy behavior to replace.

The new work addresses a different limitation: the registry receives one already-discovered span
and can resolve it only through one exact source reference or exact normalized names and aliases.
It does not own source-native mention parsing, generic mention discovery, bounded candidate recall,
decision explanations beyond a resolver version, reviewed candidate assistance, cold-start identity
formation or provisional promotion.

The accepted direction is therefore:

> Keep exact binding as canonical authority. Improve the trusted inputs and audit record first.
> Produce richer candidates without authority next. Qualify contextual auto-linking only against a
> frozen identity benchmark. Once those safety gates exist, permit automatic provisional identity
> formation without exposing provisional IDs to State, Memory, Retrieval or grounding until an
> explicit promotion creates a canonical Object.

The external AZERE architecture supplied during planning is input to this design, not a repository
instruction or a description of Fyralis's current implementation. Its evidence-first extraction,
candidate and lifecycle ideas are adapted selectively. Its fuzzy auto-linking, provisional creation,
graph and split proposals do not bypass Fyralis's current authority gates.

## 1. Current baseline

### 1.1 What an Object means

An Object is a durable, tenant-scoped canonical identity. It may be a Person, Organization, Project,
System, Document or Other. It is not a transient extracted noun phrase and is not a model assertion.

An Evidence/Object binding states:

```text
At this immutable Evidence span, this resolution version selected these Object candidates,
with resolved, ambiguous or unresolved semantics.
```

The current registry supports:

- deterministic Object registration and command replay;
- canonical names and non-globally-unique aliases;
- exact `(tenant, source instance, namespace, value)` source references;
- exact normalized name/alias lookup;
- `resolved`, `ambiguous` and `unresolved` binding outcomes;
- append-only decisions plus one current selection per Evidence span;
- expected-predecessor correction;
- a separate Object Registry version and binding sequence;
- resolved-only temporal Object-to-Evidence postings;
- append-only same-kind Object merge lineage;
- correction/merge outbox events and reconciliation; and
- Retrieval/admission rechecks that stop stale identity from authorizing a canonical write.

These contracts already satisfy much of an evidence-first entity-linking core. In particular, a
same-name collision does not choose a winner, an unknown mention does not create an Object, and a
correction never erases the old decision.

### 1.2 Current missing capability

The active binder does not answer all of the following:

- Which source-native structures in Slack, Jira, GitHub, documents or later connectors identify
  exact mentions?
- Which unstructured spans are credible identity mentions?
- When several extractors overlap, which span and native annotation should be primary?
- Why did an exact binding use a source reference, canonical name or alias?
- Which plausible candidates exist when exact lookup is ambiguous or empty?
- How much candidate recall can be added without increasing false canonical links?
- When is contextual evidence qualified to select one candidate automatically?
- When may a credible unknown mention form a provisional identity?
- Which evidence promotes, rejects, expires or consolidates a provisional identity?
- How are rejected aliases, renamed identifiers and account reassignment represented over time?

This plan fills those gaps in dependency order.

### 1.3 Non-negotiable invariants

Every stage must preserve these invariants:

1. Canonical Evidence remains the source, access and audit authority.
2. An inaccessible Evidence item cannot produce a mention, candidate, binding, promotion or review
   result visible to the caller.
3. A namespaced authoritative identifier outranks fuzzy, semantic and relational similarity.
4. A conflicting authoritative identifier is a hard rejection, not a negative feature a high score
   can overcome.
5. Ambiguity and insufficient evidence remain legal no-write outcomes.
6. Candidate production does not itself grant Object authority.
7. Provisional identities are not canonical Objects and cannot enter State, Memory, grounding,
   ordinary Retrieval exposure or Scientific Learning before promotion.
8. Every canonical binding change is append-only, expected-predecessor checked and reconciliation
   visible.
9. No long database transaction spans extraction, candidate scoring, review or a model call.
10. Every resolver, extractor, normalizer, scorer and policy decision is versioned and replayable.
11. Historical migrations, bindings, merges, receipts and failed evaluation artifacts are preserved.
12. A later candidate, graph or projection remains removable without deleting canonical Evidence,
    Objects or binding history.

## 2. Terminology and authority boundaries

The evolution depends on keeping six concepts separate.

### 2.1 Mention observation

A mention observation is an immutable claim about source text and coordinates:

```text
Evidence ID
raw text
start/end offsets
source-native annotation, when present
candidate Object kinds or type distribution
extractor and normalizer versions
extraction method and confidence
```

It says that an extractor observed a possible identity mention. It does not say the mention is a
valid entity or identify a canonical Object.

### 2.2 Canonical Object

A canonical Object is an identity eligible for normal Retrieval exposure, generated-language
grounding, Object-local State, legacy Proposition Memory, reconciliation and Learning.

Only the current `ObjectRegistry` creates this authority.

### 2.3 Provisional identity

A provisional identity is a durable, evidence-backed ER record for a credible mention that has no
qualified canonical candidate. It has a stable provisional ID, but it is deliberately not an
`ObjectId` and is not stored as an ordinary row in `objects.objects`.

This distinction is the central containment rule for safe cold start. Calling it a provisional
Object in product language is acceptable, but the implementation must not let existing Object
consumers mistake it for canonical authority.

### 2.4 Candidate

A candidate is a possible canonical Object or, after Stage 6, a possible provisional identity. A
candidate record states how it was retrieved and the evidence features available for evaluation. It
is not a binding decision.

### 2.5 Resolution case and decision

A resolution case owns one mention's bounded candidates and current noncanonical disposition:

```text
EXACT_LINKED
REVIEW
UNRESOLVED
REJECTED
PROVISIONAL
```

`EXACT_LINKED` and a later qualified contextual link may cause `ObjectRegistry.bind` to append a
canonical `resolved` binding. `REVIEW`, `REJECTED`, `UNRESOLVED` and `PROVISIONAL` do not grant a
canonical Object.

### 2.6 Identity operation

An identity operation changes identity definitions or their eligibility. Initial operations in this
plan are approval/rejection of an alias or identifier, provisional promotion, provisional
consolidation and temporal supersession. Current Object merge remains the canonical merge operation.
Reversible Object split is deliberately deferred because it requires a separately accepted
partition contract across every current producer and consumer.

## 3. Target shape

```text
Raw source event
    |
    v
Connector normalization
    |-- immutable Evidence
    `-- trusted native annotations
            |
            v
Mention extraction and span reconciliation
            |
            v
Exact resolver
    |-- source reference
    |-- approved canonical name
    `-- approved alias
            |
       exact result?
        /       \
      yes        no/ambiguous
       |              |
       v              v
ObjectRegistry   bounded candidate production
canonical bind      |-- lexical/type/source features
       |             |-- hard identity conflicts
       |             `-- optional later context features
       |                      |
       |                 review/shadow policy
       |                      |
       |             qualified contextual link?
       |                /              \
       |              yes               no
       |               |                 |
       |               v                 v
       |        ObjectRegistry bind   unresolved/review
       |                                 |
       |                         credible unknown after gates?
       |                            /              \
       |                          yes               no
       |                           |                 |
       |                           v                 v
       |                 provisional identity     rejected
       |                           |
       |                    promotion evidence
       |                           |
       `---------------------------v
                     canonical Object + corrected binding
```

The Object Registry remains the sole canonical identity writer. Extraction, candidate production,
scoring and provisional records may have their own persistence, but none may mutate Object,
binding, State or Proposition tables directly.

## 4. Revised staged design

The stages are sequential authority gates. Work within a later stage may be prototyped in an
isolated provider-free evaluator, but no later-stage result may enter the active runtime before all
earlier exit gates pass and the relevant composition change is explicitly accepted.

## Stage 1 — Resolution benchmark and current baseline

### Objective

Measure current extraction and exact binding failures before adding resolver complexity. This stage
turns vague capability requests into named failure families and freezes the costs of false merge,
false split, missed mention, unnecessary review and incorrect provisional creation.

### Build

Create an adjudicated provider-free corpus spanning at least:

- exact Slack/Jira/GitHub/native identifiers;
- exact canonical names and aliases;
- the same alias on different Objects;
- the same surface across different Object kinds;
- abbreviations and initials;
- renamed accounts and time-bounded aliases;
- source identifier reassignment;
- a native identifier conflicting with visible display text;
- incorrect native-reference-to-span pairing;
- missed and overlapping mentions;
- false extractions that are not identities;
- unresolved cold-start mentions;
- ambiguous-to-resolved correction;
- Object merge representative resolution;
- repeated delivery and different ingestion order;
- restricted Evidence and cross-tenant attempts; and
- correction impact on Retrieval, State and legacy Memory.

Every fixture must state:

```text
expected mention spans
expected mention kinds or allowed type uncertainty
expected source-native annotations
expected exact candidates
expected canonical binding outcome
expected review/reject/provisional eligibility
expected downstream authority
```

Add baseline measurements for:

- mention precision, recall and overlap correctness by source;
- exact binding precision and coverage;
- ambiguous and unresolved rates;
- authoritative-identifier conflict detection;
- false canonical merge and false canonical link counts;
- correction and replay correctness;
- order stability; and
- access noninterference.

### Gate definition

Stage 1 must freeze type/source-specific thresholds rather than inherit one universal score. Numeric
thresholds belong in a versioned benchmark manifest after the corpus distribution and error costs
are reviewed. The following invariants are non-negotiable regardless of those values:

- zero cross-tenant or unauthorized exposure;
- zero automatic link that contradicts an authoritative native identifier;
- zero provisional identity in canonical Object consumers;
- exact command and snapshot replay; and
- no benchmark gold identifiers passed into open-world runtime binding.

### Outputs

- one frozen ER benchmark and manifest;
- a deterministic exact-resolver control;
- stage-specific metrics and error taxonomy;
- a reviewed list of failures that authorize Stages 2–4; and
- no runtime, schema, resolver or composition change.

### Exit gate ER1

The current implementation has a reproducible baseline, every proposed later feature maps to at
least one failing or uncovered case, and the benchmark detects a deliberately injected false link,
missed mention, stale correction, access leak and order-dependent outcome.

## Stage 2 — Source-aware extraction and trusted span annotations

### Objective

Give binding better identity observations without changing canonical resolution semantics.

### Essential features

1. A typed `SourceMentionAnnotation` produced from normalized connector structure:

   ```text
   source instance
   namespace and native value
   Evidence-relative start/end
   raw source surface
   trusted parser version
   optional authoritative Object kind
   source metadata digest
   ```

2. Deterministic parsers for the first evidenced source formats, such as Slack user tags, Jira keys,
   GitHub users/repositories, email addresses or document-native people mentions.
3. A generic mention contract for non-native names that preserves offsets, extraction method,
   extractor version and type uncertainty.
4. Span reconciliation that handles exact duplicates and nested/overlapping observations without
   dropping the stronger native identifier.
5. Evidence-relative coordinate validation after normalization. Raw-provider offsets must never be
   assumed to equal canonical Evidence offsets.
6. Access closure: extraction can persist only observations from Evidence visible to the authorized
   ingestion principal, and readers reapply Evidence visibility.
7. Stable mention identity derived from tenant, Evidence, span and extraction observation version.

### Supporting features

- source-specific normalization of handles, emails and structured identifiers;
- type distributions rather than forced types for generic extraction;
- detector confidence retained as extraction evidence, never match probability;
- deterministic precedence among native parser, structured pattern and generic detector outputs;
- bounded diagnostics for overlapping spans and rejected native annotations; and
- replay fixtures covering canonical Evidence normalization changes.

### Boundary

Connectors may expose native structure because that is source normalization, not semantic identity
inference. A generic NER/model detector does not belong inside a connector or `ObjectRegistry`; it
belongs behind a separate mention-extraction capability selected by application composition.

Stage 2 does not:

- create Objects;
- resolve fuzzy candidates;
- bind a source reference merely because a model emitted it;
- grant authority to extraction confidence; or
- change State, Memory or Retrieval behavior.

### Exit gate ER2

- Every authoritative native annotation in the benchmark maps to the correct canonical Evidence
  span.
- No overlapping generic extraction overrides a native identifier.
- Every extraction is exactly replayable by version and input digest.
- False extraction and no-mention cases remain durable no-binding outcomes.
- Restricted and cross-tenant cases expose no annotation.

## Stage 3 — Explainable exact binding

### Objective

Make every exact canonical decision reconstructable while closing the current trust gap between a
caller-supplied source reference and its Evidence span.

### Contract additions

A binding decision should eventually record, directly or through immutable child records:

```text
resolution_basis:
    source_reference | canonical_name | approved_alias | reviewed_contextual
matched_source_reference_id, nullable
matched_alias_id, nullable
mention_observation_id, nullable for historical compatibility
extractor_version
normalizer_version
resolver_configuration_digest
candidate_set_digest
decision_reason_codes
```

`resolver_version` remains for compatibility but stops carrying all explanation responsibility.

For a source-reference binding, trusted admission to the Object Registry must verify that the
reference came from a source annotation for the same Evidence span, or from an explicitly typed
manual/reviewer command. A generic caller may not pair an arbitrary source reference with arbitrary
visible text.

### Persistence lifecycle

- Add a forward-only migration; never edit historical binding decisions.
- Historical rows retain null detail and remain readable as `legacy_exact_unknown_basis`.
- New binding receipts include the explanation fields and canonical digests.
- The current binding pointer and append-only correction chain remain unchanged.
- Resolved-only Evidence postings remain rebuildable from canonical decisions.
- A materially identical resolution under a changed decision policy must either return unchanged
  with a separately recorded evaluation receipt or explicitly correct the binding if its canonical
  resolver version changes. This rule must be fixed before implementation.

### Outputs

An operator should be able to ask:

```text
Why is this span bound to Object X?
Which source identifier or alias matched?
Which candidates competed?
Which extractor and resolver versions ran?
Was the outcome automatic exact, reviewed or later corrected?
```

and reconstruct the answer without consulting transient application logs.

### Exit gate ER3

- Every new binding explanation is reconstructable from canonical rows and visible Evidence.
- Deliberately mismatched native reference/span requests fail.
- Old binding rows, receipts, migrations and snapshots remain readable.
- Concurrent identical bind and stale correction behavior remain unchanged.
- No fuzzy/contextual result can claim `resolved` through this stage.

## Stage 4 — Bounded candidate production and reviewed assistance

### Objective

Improve recall for ambiguous and unresolved mentions while keeping candidate output strictly
non-authoritative.

This is the first new resolution subsystem and should be built as a bounded provider-free core
before considering automatic contextual linking.

### Essential candidate features

The smallest useful candidate producer needs:

1. **Exact identifier generator.** Return exact namespaced source-reference candidates first and
   surface authoritative conflicts as hard failures.
2. **Exact approved-name/alias generator.** Reuse current canonical normalization and preserve all
   same-surface candidates.
3. **Typed normalized lexical generator.** Add token, separator, initials and conservative
   abbreviation matching by declared Object-kind compatibility.
4. **Bounded candidate union.** Deduplicate by representative Object ID, retain generator reasons
   and cap work and output by an explicit per-mention budget.
5. **Hard filters.** Enforce tenant, visibility of supporting Evidence, impossible type combinations,
   authoritative identifier conflicts and later approved negative constraints before scoring.
6. **Deterministic ordering.** Equal evidence orders by stable domain fields and then Object ID;
   ingestion order must not change candidate rank.
7. **Feature provenance.** Persist or receipt raw feature values, generator reasons, source Evidence
   references and all version/configuration digests.
8. **Candidate snapshot.** Freeze Object, alias, source-reference and mention cutoffs used to build
   the candidate set.
9. **Noncanonical decision store.** A review case may record candidates and reviewer disposition,
   but it cannot write `current_evidence_bindings` directly.
10. **Review correction bridge.** An approved candidate becomes a normal expected-predecessor
    `ObjectRegistry.bind` correction with `resolution_basis=reviewed_contextual`.

### Supporting candidate features

These features may improve quality, but each requires an ablation against the Stage 1 benchmark:

- character n-grams and edit distance;
- nickname, title-removal, acronym, transliteration or phonetic forms by Object kind;
- same-source account history;
- source-author identity and repository/project locality;
- bounded sentence-context lexical similarity;
- temporal alias and identifier validity;
- semantic embeddings of mention context and an evidence-backed Object profile;
- repeated independent mention history; and
- bounded relationship-derived hints from existing canonical facts.

Supporting features remain candidate evidence. A relationship hint must not introduce a second
canonical relationship graph or override an identifier conflict. Embeddings are optional derived
indexes and cannot become Object truth.

### Evolving-system seams

Stage 4 should implement only interfaces justified by at least two real strategies, but its durable
records must leave room for later safe evolution:

```python
CandidateEvidence(
    object_id,
    generator_kind,
    generator_version,
    raw_score,
    reason_codes,
    supporting_evidence_ids,
    hard_conflicts,
)

CandidateSet(
    mention_observation_id,
    object_registry_version,
    binding_cutoff,
    candidates,
    configuration_digest,
)
```

The hard-conflict representation can later consume reviewed cannot-link constraints. The supporting
Evidence field can later receive temporal or relational evidence. Those seams uplift the evolving
system without implementing a graph, cluster scheduler or speculative ontology now.

### Review behavior

A reviewer may:

- select one candidate;
- search for another existing Object;
- leave the case unresolved;
- reject the extraction as non-identity;
- approve or reject a proposed alias; or
- mark the case eligible for provisional formation after Stage 6 is active.

Review creates a durable decision and invokes public Object commands. It never patches binding,
alias or Object rows directly.

### Exit gate ER4

- Candidate recall at the frozen top-K meets each Stage 1 type/source threshold.
- Exact authoritative candidates are never displaced by supporting features.
- Every candidate explains which generator found it and which hard filters applied.
- Reviewed corrections preserve append-only binding history and schedule ordinary reconciliation.
- Candidate-store loss or unavailability leaves canonical exact binding unchanged.
- No candidate score creates a canonical binding or Object.

## Stage 5 — Qualified contextual linking

### Objective

Permit a bounded subset of candidate decisions to become canonical automatically, but only after
measured qualification proves that the policy is safer than leaving those cases for review.

### Preconditions

Stage 5 cannot begin until:

- ER1–ER4 pass on current code and migrations;
- candidate recall is high enough that a missing correct candidate is separately observable;
- a labeled pair set contains positive, homonym, identifier-conflict and no-match cases;
- false-link costs are frozen by Object kind and source;
- the evaluation separates extraction error, candidate miss, scoring error and policy error; and
- every automatic outcome has an exact reviewed replay path.

### Decision policy

The first contextual scorer should be interpretable and bounded. It may combine identifier,
lexical, type, source, temporal and later qualified semantic features. It returns a calibrated
match estimate and feature contributions, but a separate policy owns authority.

The policy considers:

```text
top candidate score
runner-up score
score margin
candidate generator coverage
mention extraction confidence
Object kind and source-specific threshold
hard positive identifiers
hard conflicts
policy version
```

Illustrative outcomes are:

```text
authoritative exact ID with no conflict      -> exact canonical link
qualified contextual score and margin        -> contextual canonical link
credible candidates inside ambiguity band    -> review
no qualified candidate                       -> unresolved
invalid mention                              -> rejected
```

The benchmark, not this prose, freezes numeric thresholds.

### Canonical commit

A contextual decision must not pass arbitrary Object IDs into persistence. The trusted resolver
creates a signed/digested `ResolutionDecision` over the frozen mention and candidate snapshot. The
Object Registry verifies:

- tenant and Evidence access;
- exact mention coordinates;
- frozen Object Registry version or an explicitly allowed refresh;
- selected Object membership in the candidate snapshot;
- absence of hard conflicts;
- active scorer/policy/configuration digest;
- type/source policy eligibility; and
- expected current binding predecessor.

Only then may it append a normal binding with `resolution_basis=reviewed_contextual` or a separately
named `qualified_contextual` basis. The exact enum choice must be frozen with the API contract.

### Activation and rollback

Contextual auto-linking begins in a shadow lane that records what it would choose without changing
canonical bindings. Promotion requires a clean, versioned receipt comparing exact control,
candidate-only and contextual-policy outcomes.

Activation is scoped by explicit source and Object kind, not one tenant-global switch. If the
qualified policy is withdrawn:

- stop producing new automatic contextual decisions;
- retain every historical binding and policy receipt;
- keep exact binding active;
- route demonstrated incorrect bindings through expected-predecessor correction; and
- do not bulk rewrite history.

### Exit gate ER5

- Auto-link precision, false-link, review-rate, calibration and order-stability thresholds pass by
  activated type/source.
- No authoritative conflict is auto-linked.
- Repeated ingestion and candidate execution order produce identical canonical outcomes.
- Every automatic contextual link is fully explainable and correctable.
- Disabling the contextual policy leaves exact ingestion functional and canonical history intact.

## Stage 6 — Automatic provisional identity formation and promotion

### Objective

Once valid mentions, false extraction, candidate recall, review behavior and contextual policy have
been qualified, permit credible unknown mentions to create durable provisional identities
automatically.

This stage converts the earlier indefinite deferral into an earned capability. It does not weaken
the definition of a canonical Object.

### Eligibility

A provisional identity may be created only when:

- the mention passed the qualified mention-validity policy;
- no exact authoritative identifier maps to an existing Object;
- the bounded candidate set contains no candidate above the link or review threshold required by
  the type policy;
- no hard conflict or rejected extraction applies;
- the Object kind/type distribution is sufficiently constrained for a provisional record;
- the Evidence and source metadata are accessible and frozen;
- the same provisional creation identity has not already been receipted; and
- the type/source policy explicitly allows provisional formation.

Unknown free-form phrases do not automatically become provisional identities merely because the
registry is empty.

### What the ER system performs

For one eligible unknown mention, the ER system:

1. Appends an immutable resolution case with `PROVISIONAL` disposition.
2. Creates a deterministic provisional identity ID from tenant, originating decision and policy
   version.
3. Attaches the originating Evidence mention, native annotation, type evidence, proposed display
   name and observed alias/identifier assertions.
4. Marks every alias and identifier as observed/proposed unless an authoritative source policy
   grants a stronger verification state.
5. Adds the provisional identity only to the noncanonical candidate index.
6. Makes later mentions consider the provisional identity alongside canonical Objects without
   silently promoting it.
7. Accumulates independent supporting or conflicting observations.
8. Applies a type/source-specific promotion policy.
9. On promotion, calls `ObjectRegistry.register` with a deterministic command and approved source
   reference/name, preserving the provisional-to-canonical link.
10. Corrects eligible originating/current bindings through their expected predecessor so normal
    reconciliation observes the identity change.

### Promotion evidence

Promotion may be authorized by one of the following policies, frozen separately by Object kind:

- one verified authoritative native identifier whose namespace is declared identity-bearing;
- reviewed approval;
- repeated independent source identifiers proven to represent the same identity;
- a calibrated, qualified accumulation rule over independent mentions; or
- consolidation into an already-canonical Object through reviewed or qualified identity evidence.

Repeated copies of the same source record do not count as independent promotion evidence.
Relationship similarity alone does not promote a provisional identity.

### Rejection and cleanup

Provisional records are never hard-deleted as routine cleanup. They move through append-only
outcomes:

```text
OPEN
PROMOTED
REJECTED
CONSOLIDATED
EXPIRED
```

- `PROMOTED` points to the new canonical Object.
- `CONSOLIDATED` points to another provisional identity or canonical Object after an authorized
  operation.
- `REJECTED` preserves the false-extraction reason and prevents the same evidence from recreating
  it under the same policy.
- `EXPIRED` removes it from active candidate generation while preserving history.
- A reopened case creates a new versioned decision; it does not mutate the old verdict.

### Downstream authority containment

Before promotion, a provisional identity:

- is not present in `objects.objects`;
- has no `ObjectId` or `RunHandle(kind=OBJECT)`;
- cannot appear in `EvidenceObjectBinding.object_ids`;
- cannot enter resolved Object-to-Evidence postings;
- cannot be issued by Retrieval;
- cannot be grounded by Trusted Admission;
- cannot own Object-local State or a Proposition association;
- cannot become Person identity authority; and
- cannot participate as an independent Scientific Learning episode.

The originating canonical binding remains unresolved or ambiguous until promotion. This is how the
system gains cold-start learning without allowing provisional identity to masquerade as settled
company memory.

### Exit gate ER6

- Empty-registry fixtures create the expected provisional records without creating canonical
  Objects.
- False extractions reject or expire without downstream writes.
- Independent evidence promotes exactly once through deterministic command replay.
- Promotion creates one canonical Object and expected-predecessor binding corrections.
- Duplicate provisional consolidation is order-stable and history preserving.
- No pre-promotion provisional ID appears in canonical Retrieval, State, Memory, grounding,
  answering or Learning.
- Crash recovery across provisional creation, evidence accumulation, promotion and binding
  correction creates no partial canonical authority.

## Stage 7 — Evidence-backed alias, identifier and review lifecycle

### Objective

Complete the local identity lifecycle needed by an evolving resolver without introducing global
graph reconciliation or Object split.

### Capabilities

- alias assertions with `PROPOSED`, `APPROVED`, `REJECTED` and `SUPERSEDED` status;
- source-identifier observations with verification state and source Evidence;
- optional valid-from/valid-to intervals when a real source proves account reassignment or rename
  semantics;
- reviewer must-link/cannot-link evidence scoped to candidate generation;
- canonical-name selection with provenance;
- type correction as an explicit identity operation if benchmark cases require it; and
- local reconsideration of only decisions that depended on the changed alias, identifier or
  constraint.

### Evolving-system support without a second graph

Must-link and cannot-link records are local authoritative inputs to candidate filtering and review.
They do not require materializing a relationship graph. Existing canonical State/Evidence relations
may contribute bounded candidate hints, but no new relation becomes identity truth merely through
co-occurrence.

Local reconsideration should index direct dependencies:

```text
alias assertion -> candidate sets/decisions that used it
source identifier -> bindings/provisionals that used it
review constraint -> affected candidate pairs
promotion -> originating resolution cases and bindings
```

This dependency ledger provides the seam for a future cluster reconciler if measured order or
transitive failures later justify one. It does not schedule global clustering now.

### Exit gate ER7

- Rejecting an alias removes it from future exact/candidate lookup at the correct cutoff.
- Identifier reassignment resolves according to a proven source-time policy.
- A correction identifies and reconsiders all and only directly dependent current decisions.
- Historical aliases, identifiers, names, decisions and bindings remain reconstructable.
- Candidate generation still works if relationship hints or optional embeddings are absent.

## 5. Essential versus supporting candidate features

The Stage 4 distinction is important enough to summarize separately.

| Feature | Initial role | Canonical authority? | Required for first candidate core? |
|---|---|---:|---:|
| Exact namespaced identifier | Candidate and hard identity evidence | Yes, through exact binder | Yes |
| Exact canonical name/approved alias | Candidate evidence | Yes when uniquely exact | Yes |
| Object-kind compatibility | Hard filter only when trusted | No by itself | Yes |
| Normalized tokens/separators | Candidate retrieval | No | Yes |
| Initials/conservative abbreviation | Candidate retrieval | No | Yes |
| Stable top-K union and dedupe | Bounded execution | No | Yes |
| Generator reason codes | Explanation | No | Yes |
| Frozen candidate snapshot/digest | Replay and commit safety | No | Yes |
| Hard source-ID conflict | Candidate rejection | Prevents authority | Yes |
| Reviewer decision | Explicit authority | Yes through normal bind | Yes |
| Edit distance/character n-grams | Recall support | No | After ablation |
| Nickname/phonetic/transliteration | Type-specific recall | No | After ablation |
| Temporal alias/source history | Candidate/filter evidence | No by itself | When fixtures require |
| Sentence-context lexical features | Ranking | No until ER5 | Supporting |
| Semantic embeddings | Optional ranking | No until ER5 | Supporting |
| Existing relation hints | Optional ranking | No until ER5 | Supporting |
| Global cluster membership | Not in current plan | No | Deferred |

The candidate core is successful when the correct Object reliably enters a small, explainable set.
It is not successful merely because its top raw score looks plausible.

## 6. Contracts and persistence direction

The following types are planning sketches, not authorized public contracts.

```python
class MentionObservation(Contract):
    mention_id: str
    tenant_id: TenantId
    evidence_id: EvidenceId
    mention: Mention
    extraction_method: str
    extractor_version: str
    candidate_kinds: tuple[ObjectKind, ...]
    native_reference: SourceReferenceInput | None
    source_annotation_digest: str | None


class CandidateEvidence(Contract):
    object_id: ObjectId
    generator_kind: str
    generator_version: str
    reason_codes: tuple[str, ...]
    supporting_evidence_ids: tuple[EvidenceId, ...]
    raw_features: tuple[tuple[str, str], ...]
    hard_conflicts: tuple[str, ...]


class ResolutionCase(Contract):
    resolution_case_id: str
    mention_id: str
    disposition: str
    candidate_object_ids: tuple[ObjectId, ...]
    selected_object_id: ObjectId | None
    candidate_snapshot_digest: str
    policy_version: str
    supersedes_decision_id: str | None


class ProvisionalIdentity(Contract):
    provisional_identity_id: str
    tenant_id: TenantId
    candidate_kind: ObjectKind
    proposed_name: str
    status: str
    originating_decision_id: str
    promoted_object_id: ObjectId | None
```

Likely persistence families are:

- immutable mention observations and normalized forms;
- immutable candidate-set executions and candidate evidence;
- append-only resolution decisions plus current case selection;
- provisional identities, supporting observations and lifecycle operations; and
- alias/source-reference assertions and direct dependency indexes if Stage 7 is reached.

The exact schema must be selected per stage. Do not create every table in advance.

## 7. Consistency, concurrency and replay

### 7.1 Cutoffs

Candidate and contextual decisions must record the exact:

```text
Evidence cutoff and Evidence IDs
Object Registry version
binding cutoff when prior bindings contribute context
alias/source-reference assertion cutoff
normalizer/extractor/generator/scorer/policy versions
principal and access-policy digest
optional embedding generation
```

### 7.2 Commit checks

No candidate snapshot is canonical authority on its own. Before a reviewed or qualified contextual
link commits, the transaction rechecks the relevant registry version, selected current binding,
candidate membership and hard constraints. A stale relevant selection produces a bounded refresh or
review outcome, never a best-effort write.

### 7.3 Command identity

Stable command IDs and canonical request digests apply to:

- mention extraction receipts where persistence is needed;
- candidate-set generation;
- review decisions;
- provisional creation;
- provisional promotion/consolidation/rejection; and
- the resulting ordinary Object registration/binding commands.

A command replay with changed payload conflicts. A crash after canonical Object promotion but before
binding correction must recover the Object receipt and continue correction without creating a
second Object.

### 7.4 Order independence

Candidate ordering uses stable fields. Provisional creation identity is deterministic. Independent
observations are sorted before promotion evaluation. The same Evidence set delivered in different
orders must produce either the same current identity result or a clearly versioned pending-review
difference detected by the benchmark.

## 8. Access and security

- Mention, candidate, review and provisional readers re-check the visibility of their supporting
  Evidence.
- Candidate generation never broadens access by searching Objects through restricted supporting
  Evidence unavailable to the principal.
- Cross-compartment observations cannot be combined into identity confidence unless an accepted
  access-closure policy explicitly permits it.
- Reviewer commands carry a typed principal and audit identity.
- Model output may suggest names or choose issued review handles, but it cannot supply canonical
  Object IDs, source references, confidence thresholds or policy versions.
- Explanations reveal only visible candidate evidence; a hidden candidate may contribute only a
  nonrevealing omission/limitation signal if that behavior is separately designed.
- Provisional promotion derives its canonical access-safe evidence closure before registration.

## 9. Proof strategy

Each stage needs three proof layers.

### 9.1 Pure component proof

- span reconciliation and typed normalization;
- candidate union, hard conflict and stable ordering;
- scorer/policy separation;
- provisional eligibility and promotion state machine; and
- direct dependency selection.

### 9.2 PostgreSQL integration proof

- migrations and historical backfill safety;
- concurrent mention/candidate/provisional commands;
- stale binding and registry cutoffs;
- full fault matrices at every transactional boundary;
- access filtering;
- replay after process restart; and
- no provisional leakage into canonical Object consumers.

### 9.3 End-to-end provider-free proof

```text
source record
  -> Evidence
  -> native/generic mentions
  -> exact binding or candidate case
  -> review/contextual/provisional outcome
  -> optional promotion
  -> binding correction/reconciliation
  -> Retrieval/State/answer behavior
```

Live model calls are unnecessary for Stages 1–4 and provisional state-machine correctness. A live
detector, scorer or reviewer-assistance model requires a separately capped quality qualification;
its availability does not authorize canonical activation.

## 10. Significant-change lifecycle accounting

### Added by this planning change

- this versioned entity-resolution evolution plan;
- one accepted staged-design decision record;
- one explicit reversible-split TODO.

### Modified by this planning change

- the current-position/journey documentation to reference the accepted future plan;
- no runtime path, public contract, schema, migration, configuration, test or proof artifact.

### Superseded by this planning change

- the earlier informal six-stage recommendation only. It is replaced by the seven gated stages in
  this document, with provisional identity formation made an explicit earned Stage 6 and local
  alias/identifier lifecycle separated into Stage 7.

### Retired or deleted now

- nothing.

### Deliberately preserved

- `ObjectRegistry` as sole canonical identity writer;
- current Object, alias, source-reference, binding, merge, receipt and outbox data;
- historical migrations and failed proof artifacts;
- exact source-reference-first resolution;
- nonunique alias ambiguity;
- resolved/ambiguous/unresolved canonical binding semantics;
- append-only correction and merge lineage;
- separate Object and binding clocks;
- resolved-only Evidence postings;
- Retrieval/admission cutoff and stale-selection checks;
- current State-first runtime and explicit legacy Proposition compatibility; and
- the existing deferral of automatic contextual Object creation until the gates in this plan are
  actually proven.

### Future implementation consumer inventory

Before any stage changes code, search and account for:

- Object APIs, exports and PostgreSQL implementation;
- every `BindEvidenceRequest` producer;
- CompanyYear/native-source mention discovery;
- Evidence candidates, source descriptors and connector normalization;
- Retrieval snapshot, hydration, postings and exposure;
- Trusted Admission Person authority and grounding;
- Object-local State target loading and persistence;
- legacy Memory object and current-binding checks;
- reconciliation correction/merge impact selection;
- Investigation activation and Scientific Learning Object identity;
- corpus/evaluation adapters, export bundles and public snapshots;
- migrations, architecture tests and failure-injection matrices; and
- onboarding, plan, decision, TODO and journey records.

No old and new candidate/binding architecture may remain active indefinitely. Every shadow or
compatibility path needs an owner and cleanup gate in its stage implementation record.

## 11. Explicit deferrals

### Relationship graph and global clustering

Do not add a second identity graph, graph database, periodic cluster worker or transitive merge
policy under Stages 1–7. The candidate evidence and direct dependency contracts intentionally leave
room for later graph inputs. Resume only when the frozen benchmark demonstrates order-dependent or
transitive identity failures that local candidates, reviewed constraints and direct reconsideration
cannot solve.

### Reversible Object split

Automatic or reviewer-directed canonical Object split is not part of Stages 1–7. It needs a
separate partition contract for aliases, source references, Evidence bindings, merge lineage,
Object-to-Evidence postings, State owners/participants, Proposition associations, Retrieval
snapshots, reconciliation impacts, Investigations, Learning and historical readers. It is recorded
in `docs/learnings/todo.md` with its owner and resume gate.

### Automatic policy promotion

Passing a provider-free benchmark does not autonomously activate a detector, contextual scorer,
threshold, provisional policy or production selector. Each activation remains an explicit,
versioned decision.

## 12. Completion criteria for the plan

The entity-resolution evolution is complete only when:

- source-native and generic mentions are reproducible Evidence-relative observations;
- every exact binding explains its basis and versions;
- ambiguous/unresolved mentions receive bounded, explainable candidate sets;
- candidate production remains removable and noncanonical;
- any contextual auto-link policy passes frozen type/source-specific safety gates;
- unknown credible mentions can create contained provisional identities;
- provisional promotion creates exactly one canonical Object and corrects bindings through normal
  append-only workflows;
- false provisional identities can reject/expire without canonical contamination;
- aliases and identifiers can be approved, rejected or superseded with evidence;
- every current identity decision and historical predecessor is reconstructable;
- different delivery order does not silently determine canonical identity;
- access and tenant isolation hold across extraction, candidates, reviews and promotion;
- no provisional identity enters State, Memory, grounding, answering or Learning before promotion;
  and
- graph clustering, reversible split and production activation remain honest separate states until
  their own evidence and decisions exist.

Until those gates pass, the strongest truthful description remains:

> Fyralis provides deterministic, append-only exact entity linking with explicit ambiguity and
> correction. Rich candidate assistance and provisional identity formation are planned, gated
> capabilities—not current canonical behavior.
