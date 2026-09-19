# Fyralis v1 constrained sequential evidence promotion implementation plan

## Execution contract

- Intended implementer: `gpt-5.6-sol` at medium reasoning.
- Status: implemented through C7 on 2026-09-19 with provider-free shadow qualification and clean
  PostgreSQL 17/pgvector migration/replay proof. The active project path is opt-in and requires a
  persisted, current CSEP assessment; default composition remains `legacy_v3`. Production traffic,
  runtime self-learning and activation for non-project kinds remain outside this qualification.
- Parent architecture:
  `docs/plans/fyralis-v1-consolidated-hybrid-er-implementation-plan.md`.
- Target subsystem: deterministic provisional-identity evaluation and promotion in
  `src/fyralis/entity_resolution`.
- Working name: **Constrained Sequential Evidence Promotion (CSEP)**.
- Objective: replace the generic fixed rule of three source items across two source instances with
  a deterministic, dependence-aware and risk-bounded mathematical assessment while preserving the
  verified-identifier promotion path and `ObjectRegistry` as the only canonical writer.
- Required delivery style: implement the chunks below in order, prove each chunk at its named gate,
  and commit after each completed chunk. Do not combine chunks merely to reduce commit count.

Before implementation, read the repository `AGENTS.md`, the four learning ledgers, this plan, the
parent ER plan, migrations `006`, `007`, `010` and `011`, and the current promotion/runtime tests.
Treat code, migrations and persisted receipts as stronger evidence than this plan when they differ.
Resolve any material discrepancy in `docs/learnings/decisions.md` before changing runtime behavior.

## Outcome

CSEP must answer one narrow question:

> Does the currently visible family of observations support creating a new canonical Object for
> this provisional identity strongly enough, after accounting for duplicated evidence,
> source dependence, candidate Objects and false-merge cost?

It must return one of two operational decisions:

- `promote_new_object`; or
- `remain_ambiguous`.

The first activation must **not** introduce a new probabilistic path that automatically links a
provisional identity to an existing Object. Existing exact and qualified-contextual resolvers keep
that responsibility. CSEP scores existing Objects only to veto unsafe novelty. A later automatic
canonical-consolidation path requires a separate decision and proof.

## Current position and concrete defect

The current promotion policy v3 has two automatic paths:

1. one profile-authorized verified identifier, with no conflict; or
2. at least three distinct `independence_key` values across at least two source instances, stable
   Object kind and no conflicting verified identifier.

The verified path is authoritative and correct. Preserve it unchanged.

The generic path treats all counted observations as equal. It cannot express that:

- two rare, genuinely independent observations may be stronger than three generic copies;
- ten bot messages copied from one Jira ticket contain approximately one independent fact;
- Slack and GitHub may both be downstream of the same automation;
- exact name, fuzzy name and name embedding are correlated measurements of one signal;
- a common person name carries less identity information than a rare project name;
- an internally coherent provisional may still duplicate an existing canonical Object; or
- false person merges should have a higher promotion threshold than project promotion.

The current `independence_key = source_instance_id:source_item_key` remains useful as a fallback,
but it is not sufficient to represent cross-source causal lineage.

## Non-negotiable boundaries

1. Preserve the existing exact verified-reference path and its precedence over every score.
2. A verified-identifier conflict is a veto, never a negative weight.
3. Object-kind incompatibility, inaccessible Evidence, incomplete lineage, a truncated canonical
   search or a changed binding predecessor fails closed to `remain_ambiguous`.
4. Lexical, fuzzy, embedding, context and LLM-derived signals are evidence only. None has canonical
   write authority.
5. Do not add one score from each correlated technique. Combine related measurements into one
   calibrated feature-family observation.
6. Do not treat different applications as independent merely because their source-instance IDs
   differ.
7. Do not learn from CSEP's own probabilistic promotions. Calibration truth initially comes only
   from profile-authorized verified matches and verified conflicts.
8. Runtime parameters are immutable, reviewed artifacts with stable digests. There is no online
   weight update, automatic policy promotion or mutable learned state.
9. Runtime decisions use integer fixed-point arithmetic. Floating-point work is allowed only in
   the offline calibration builder; its output is quantized before admission.
10. Reprocessing the same evidence set, Object snapshot, policy and calibration must produce the
    same assessment bytes and ID regardless of arrival order.
11. CSEP must not create a second Object writer, vector-index lifecycle, worker or queue.
12. No database transaction spans an embedding transport, model call or calibration build.
13. An LLM signal, if present, is capped and can never satisfy evidence independence by itself.
14. Active application output remains only `resolved | ambiguous`.
15. Historical migrations, promotion operations, v3 policy receipts and canonical Objects remain
    immutable and readable.

## Mathematical decision model

### 1. Hypotheses

For provisional identity `P`, define:

- `H_C`: its observations describe one coherent real entity;
- `H_N`: it is novel rather than an existing canonical Object; and
- `H_K`: every admitted observation has one compatible Object kind.

Automatic generic promotion requires all three. `H_K` remains a deterministic gate. `H_C` and
`H_N` use conservative evidence bounds.

### 2. Fixed-point representation

Use these runtime units:

```text
Ppm          integer in [0, 1_000_000]
MicroNat     signed integer log-likelihood units; 1 nat = 1_000_000 MicroNat
WeightPpm    integer source-reliability multiplier in [0, 1_000_000]
```

The calibration artifact stores every probability interval, likelihood interval, threshold and
cap already quantized. Runtime code must compare log-odds directly; the promotion decision must not
depend on a runtime `exp`, `log`, sigmoid or floating-point result.

### 3. Evidence roots and source families

Each observation is assigned:

```text
independence_root_id
source_family_id
source_instance_id
source_item_key
lineage_authority
```

`independence_root_id` identifies the underlying fact-producing event. Cross-application copies of
one event share a root. `source_family_id` groups sources whose errors or upstream data are likely
correlated.

Root selection order:

1. a connector-supplied lineage root explicitly authorized by the selected source evidence
   profile;
2. a trusted provider-native upstream event identifier authorized by that profile; or
3. the existing `source_instance_id:source_item_key` fallback.

An unrecognized lineage attribute may collapse evidence but must never create extra independence
or source diversity. Unknown source types use one conservative `unknown` family and contribute no
positive lower-bound evidence until a versioned source evidence profile is added.

### 4. Feature families

One observation/root may emit at most one interval for each family. Initial executable families:

- `name`: a calibrated joint bucket over normalized equality, token overlap, fuzzy similarity and
  optional name/profile embedding similarity;
- `source_context`: agreement derived from bounded local Evidence context and existing persisted
  candidate/context features;
- `relationship`: only explicit, Evidence-backed typed relationships already available to the
  extractor; absence produces no signal;
- `temporal`: only explicit compatible/incompatible source times; proximity alone is weak and
  capped;
- `semantic`: an optional embedding or deterministically validated LLM compatibility category,
  always capped below what is sufficient for promotion.

Object kind is not a weighted family. It is a hard compatibility gate. Verified identifiers are
not a weighted family. They remain the authoritative path or a conflict veto.

Do not add unused feature extractors for fields that current Evidence does not contain. The
contract may carry a stable string family ID, but the first calibration artifact must list only
families with executable, Evidence-grounded producers.

For feature bucket `b`, store the calibrated likelihood interval:

```text
lambda_b.lower = log(P(b | same entity) / P(b | different entities)) lower bound
lambda_b.upper = log(P(b | same entity) / P(b | different entities)) upper bound
```

in `MicroNat` units.

### 5. Dependence-aware aggregation

For each independence root `r`, select one stable feature interval per family and compute:

```text
root_lower_raw = sum(feature.lower)
root_upper_raw = sum(feature.upper)

root_lower = floor(root_lower_raw * source_reliability_lower_ppm / 1_000_000)
root_upper = ceil(root_upper_raw * source_reliability_upper_ppm / 1_000_000)
```

When multiple observations share a root, combine each feature family using the most conservative
interval union; do not sum the copies.

Group positive root support by `source_family_id`. Apply the integer concave cap:

```text
cap_B(x) = floor(B * x / (B + x)), for x >= 0
```

where `B` is the calibrated family cap in `MicroNat`. The first independent root contributes most;
later roots from the same correlated family have diminishing returns. Preserve soft negative
evidence without a positive cap. Hard negative evidence is already a veto.

The conservative cohesion log-odds are:

```text
cohesion_lower = kind_prior_lower + sum(capped_positive_family_lower)
                  + sum(uncapped_negative_lower)
```

Promotion compares this integer directly with the kind-specific lower threshold.

### 6. Effective evidence and diversity

Let `w_r = max(0, root_lower)` for every distinct independence root.

Effective evidence is the Kish effective sample size:

```text
N_eff = (sum(w_r) ** 2) / sum(w_r ** 2)
```

Avoid division in the decision:

```text
(sum(w_r) ** 2) >= minimum_effective_roots * sum(w_r ** 2)
```

This yields `3` for three equally informative roots and remains near `1` when one root dominates.

Let `W_s` be the positive support assigned to source family `s`. Use the Hill/Simpson effective
diversity:

```text
D_source = (sum(W_s) ** 2) / sum(W_s ** 2)
```

and use the same cross-multiplied comparison. This is deterministic and gives the effective number
of contributing source families without runtime logarithms.

### 7. Signed observation graph and medoid guard

Represent the bounded provisional family as a signed graph:

- nodes: visible observations;
- weighted positive edges: lower-bound pair compatibility;
- hard negative edges: verified-ID or Object-kind conflict; and
- soft negative edges: calibrated disagreement.

The family is capped at the existing 64-observation boundary, so an `O(n^2)` pair computation is
acceptable and must be measured.

Choose a deterministic medoid:

```text
medoid = argmax(node -> sum(lower_pair_score(node, other)))
```

Break ties by lexical `observation_id`. Require every observation to meet the kind-specific minimum
lower-bound compatibility with the medoid. This prevents a transitive chain where A resembles B
and B resembles C while A contradicts C.

Do not implement global correlation clustering or split a provisional automatically in this work.
The local signed graph is a promotion veto only. A graph that appears multi-component remains
ambiguous.

### 8. Canonical-novelty competition

Build a bounded union of canonical candidates from every visible family observation against one
pinned Object Registry and binding cutoff. Reuse the current candidate generators and their
authoritative conflict filters; do not add a second search index.

For each candidate Object `O_j`, calculate conservative match log-odds with the same feature-family
and dependence rules:

```text
existing_match_upper[j]
existing_match_lower[j]
```

Promotion to a new Object is allowed only when:

```text
max(existing_match_upper) <= novelty_veto_threshold
```

Any incomplete/truncated candidate search vetoes promotion. A strong existing match remains
ambiguous in CSEP v1; exact or qualified-contextual resolution may resolve it elsewhere.

### 9. Final generic-promotion rule

After the verified-reference path, return `promote_new_object` only when every condition holds:

```text
no hard conflict
one stable Object kind
complete visible Evidence and lineage
complete canonical candidate search
cohesion_lower >= kind promotion threshold
best_existing_match_upper <= novelty veto threshold
effective-root inequality passes
effective-source-diversity inequality passes
minimum medoid-edge lower score passes
positive support is not supplied only by semantic/LLM features
```

Otherwise return `remain_ambiguous` with stable reason codes.

### 10. Sequential behavior

Reassess after an observation adds a new evidence-set digest to an open provisional family.
Repeated observations within the same root may change explanation data but cannot create a new
independent vote. Once promoted, the existing promotion saga remains terminal and replayable.

This is a sequential probability decision in architecture, not an unbounded loop: one new durable
observation causes at most one new immutable assessment.

### 11. Calibration mathematics

For each feature bucket `b`, collect authoritative counts:

```text
same_positive[b], same_negative[b]
different_positive[b], different_negative[b]
```

Use Beta priors to shrink sparse estimates:

```text
m_b = (alpha_m + same_positive) /
      (alpha_m + beta_m + same_positive + same_negative)

u_b = (alpha_u + different_positive) /
      (alpha_u + beta_u + different_positive + different_negative)
```

Construct a conservative concentration envelope around each shrunk estimate using a documented,
fixed confidence level. Then derive:

```text
lambda_lower = log(m_lower / u_upper)
lambda_upper = log(m_upper / u_lower)
```

The offline builder may use floating point, but must quantize to `MicroNat`, emit the source counts,
priors, confidence level and exact input digest, and produce byte-stable canonical JSON.

Use the same Beta-shrinkage plus conservative envelope for source reliability. A new source inherits
only its registered source-class prior until authoritative outcomes qualify a source-specific
artifact.

Training examples initially come only from:

- positive pairs sharing one profile-authorized verified tenant identifier;
- negative pairs with the same normalized surface/kind but conflicting verified identifiers; and
- frozen hand-audited safety fixtures already accepted by repository decisions.

Never use CSEP promotions, LLM categories, coactivity or name equality as labels.

### 12. Decision-theoretic thresholds and abstention

Each Object kind has a versioned false-merge cost, delay cost and resulting minimum threshold:

```text
T_kind = false_merge_cost / (false_merge_cost + delay_cost)
```

Store the reviewed quantized log-odds threshold directly in the admitted policy. The cost values
explain the threshold but are not recomputed at runtime.

Person and `other` kinds must start more conservatively than project/document kinds. A threshold
is not activated merely because it was mathematically derived: the shadow qualification gate below
must pass. Below threshold, CSEP abstains and the public state remains `ambiguous`.

## Contracts

Add the smallest contracts needed to make every decision explainable and replayable. Names may be
adjusted to fit established repository conventions, but semantics may not change silently.

```python
class PromotionDecision(StrEnum):
    PROMOTE_NEW_OBJECT = "promote_new_object"
    REMAIN_AMBIGUOUS = "remain_ambiguous"


class PromotionReason(StrEnum):
    VERIFIED_IDENTIFIER = "verified_identifier"
    CONFLICTING_VERIFIED_IDENTIFIERS = "conflicting_verified_identifiers"
    INCOMPATIBLE_KIND = "incompatible_kind"
    INCOMPLETE_EVIDENCE = "incomplete_evidence"
    INCOMPLETE_CANDIDATE_SEARCH = "incomplete_candidate_search"
    BELOW_COHESION_THRESHOLD = "below_cohesion_threshold"
    EXISTING_OBJECT_NOT_EXCLUDED = "existing_object_not_excluded"
    INSUFFICIENT_EFFECTIVE_EVIDENCE = "insufficient_effective_evidence"
    INSUFFICIENT_SOURCE_DIVERSITY = "insufficient_source_diversity"
    WEAK_GRAPH_EDGE = "weak_graph_edge"
    SEMANTIC_ONLY_SUPPORT = "semantic_only_support"
    QUALIFIED_SEQUENTIAL_EVIDENCE = "qualified_sequential_evidence"


class PromotionSignalInterval(Contract):
    feature_family_id: NonEmpty
    bucket_id: NonEmpty
    lower_micro_nats: int
    upper_micro_nats: int
    calibration_digest: Digest
    provenance_ids: tuple[NonEmpty, ...]


class PromotionEvidenceRoot(Contract):
    independence_root_id: NonEmpty
    source_family_id: NonEmpty
    observation_ids: tuple[MentionObservationId, ...]
    source_reliability_lower_ppm: Ppm
    source_reliability_upper_ppm: Ppm
    signals: tuple[PromotionSignalInterval, ...]


class PromotionCandidateAssessment(Contract):
    object_id: ObjectId
    lower_micro_nats: int
    upper_micro_nats: int
    hard_conflicts: tuple[CandidateHardConflict, ...]


class PromotionAssessment(Contract):
    assessment_id: NonEmpty
    provisional_identity_id: ProvisionalIdentityId
    expected_current_decision_id: ProvisionalDecisionId
    evidence_set_digest: Digest
    object_registry_version: int
    binding_cutoff: int
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    cohesion_lower_micro_nats: int
    effective_root_numerator: int
    effective_root_denominator: int
    source_diversity_numerator: int
    source_diversity_denominator: int
    minimum_medoid_edge_micro_nats: int
    best_existing_candidate: PromotionCandidateAssessment | None
    roots: tuple[PromotionEvidenceRoot, ...]
    decision: PromotionDecision
    reasons: tuple[PromotionReason, ...]
    created_at: datetime
```

Extend `PromotionAuthorizationBasis` with
`QUALIFIED_SEQUENTIAL_EVIDENCE = "qualified_sequential_evidence"`. Preserve
`QUALIFIED_INDEPENDENT_EVIDENCE` for all historical v2/v3 operations and readers.

Replace `PromotionEvidenceSummary` only in the new assessment path. Keep its reader compatibility
until all current consumers use `PromotionAssessment`; do not reinterpret old fields as weighted
values.

## Component boundaries

### `PromotionLineageResolver`

- Inputs: visible Evidence item, selected source identity/evidence profile.
- Output: one trusted/fallback root and one source family.
- Owns no scoring and no persistence.
- Fails closed when a profile claims a required lineage selector but its value is malformed.

### `PromotionSignalExtractor`

- Inputs: bounded observation/root family and optional injected embedding transport.
- Output: raw, typed feature buckets with Evidence provenance.
- Combines correlated lexical/fuzzy/embedding name measurements into one `name` bucket.
- Performs no probability conversion and no decision.

### `PromotionCalibration`

- Immutable parsed artifact containing priors, source reliabilities, feature likelihood intervals,
  family caps, kind thresholds and policy bounds.
- Validates stable ordering, integer bounds and its own digest.
- Unknown buckets map to a zero-support lower bound and conservative upper bound; they never inherit
  a favorable value by string similarity.

### `ConstrainedPromotionScorer`

- Pure function over a frozen assessment input and calibration.
- Owns integer aggregation, effective-root/source inequalities, signed graph medoid, candidate
  novelty comparison and reason codes.
- Has no database, clock, Object writer, embedding transport or model dependency.

### `PromotionAssessmentService`

- Loads the visible provisional family.
- Pins Evidence set, Registry version and binding cutoff.
- Builds the bounded union of canonical candidates.
- Invokes lineage, signal and pure scoring components.
- Persists one immutable assessment and returns replay for the same command/input digest.
- Does not promote or bind.

### `ProvisionalPromotionService`

- Keeps the existing verified-native path unchanged.
- In shadow mode, evaluates both legacy v3 and CSEP, persists CSEP, and executes only v3.
- In active mode, accepts only a persisted CSEP `PROMOTE_NEW_OBJECT` assessment whose provisional
  decision, Evidence set, Registry version and binding cutoff are still current.
- Continues to create canonical state solely through the existing durable Object saga.

## Persistence

Add forward-only migration:

```text
migrations/entity_resolution/012_constrained_promotion_assessments.sql
```

Create one append-only table, not a mutable score cache:

```text
entity_resolution.promotion_assessments
```

Required columns:

- tenant and deterministic assessment ID;
- provisional identity and expected current decision IDs;
- command ID and request digest;
- evidence-set digest and bounded Evidence IDs;
- Registry version and binding cutoff;
- policy/calibration IDs, versions and digests;
- mode (`shadow` or `active`);
- decision and ordered reason codes;
- verified reference JSON, hard-conflict JSON;
- root/signal JSON;
- graph-summary JSON;
- canonical-candidate JSON and search-truncated flag;
- integer score/inequality fields required to reproduce the decision;
- Principal/access provenance; and
- recorded time.

Constraints:

- primary key `(tenant_id, assessment_id)`;
- unique `(tenant_id, command_id)`;
- unique immutable input identity over provisional decision, evidence-set digest, Registry/binding
  cutoffs, policy digest and calibration digest;
- JSON type and bounded-array checks;
- foreign keys to provisional identity/current decision without cascading deletes; and
- checks tying `promote_new_object` to no conflicts, complete search and every passing inequality.

Do not persist vectors. Persist only the embedding model/input digest and the admitted calibrated
bucket. Do not add a background assessment queue; the existing runtime observation path owns the
sequential trigger.

Add `PromotionAssessmentStore` methods to `entity_resolution/api.py` and implement them in
`provisional_postgres.py` or a dedicated `promotion_postgres.py` if the former would become
materially harder to navigate. Prefer the dedicated file once the assessment store exceeds one
cohesive table mapper.

## Source lineage and reliability profile

Do not overload `SourceIdentityProfile` with statistical policy. Add a separate immutable
`SourceEvidenceProfile` catalog in the ER package:

```python
class SourceEvidenceProfile(Contract):
    profile_id: NonEmpty
    profile_version: int
    source_type: NonEmpty
    source_family_id: NonEmpty
    trusted_lineage_selector: NonEmpty | None
    reliability_class_id: NonEmpty
    maximum_positive_micro_nats: int
```

Initial profiles cover only the currently implemented `slack`, `jira`, `github` and `document`
source types. Their initial source families must be conservative; do not claim Slack, Jira and
GitHub independence without lineage evidence. A connector-specific profile may refine the family
only after its declared lineage is proven.

Use an attribute such as `evidence_lineage.v1` only after defining one typed, bounded JSON contract.
It may carry an upstream root and automation ancestry, not an identity claim. The profile selects
whether that attribute is trusted. Preserve the external `EvidenceCandidate` shape by using its
existing attributes collection.

## Calibration artifact and builder

Add:

```text
src/fyralis/entity_resolution/promotion_calibration.py
scripts/build_entity_resolution_promotion_calibration.py
artifacts/entity_resolution/promotion-calibration-v1.json
```

If repository policy excludes generated artifacts from Git, place the frozen input and expected
digest under `benchmarks/entity_resolution_promotion/` and generate the admitted Python constant.
Follow existing artifact conventions rather than inventing a third convention.

The builder must:

1. read only explicitly authorized labeled pairs;
2. split labels by identity root before estimating anything, preventing one identity from
   appearing in both fit and qualification inputs;
3. count feature buckets and source outcomes;
4. apply declared Beta priors and conservative envelopes;
5. derive and quantize likelihood intervals;
6. emit source reliability intervals, caps and kind thresholds;
7. emit complete input hashes and sample counts;
8. be byte-stable over sorted canonical JSON; and
9. reject insufficient samples rather than emit favorable unknown weights.

The runtime never invokes this builder.

## Activation and temporary compatibility lifecycle

Add an explicit promotion assessment mode to the versioned ER runtime configuration:

```text
legacy_v3
csep_shadow
csep_active
```

This is a temporary compatibility path with an owner and cleanup gate:

- Owner: the ER promotion subsystem.
- `legacy_v3`: current behavior and rollback.
- `csep_shadow`: execute v3 authority, persist CSEP assessments, compare decisions.
- `csep_active`: verified path plus CSEP generic authority; v3 generic counts become explanation
  telemetry only and cannot promote.
- Removal evidence: all qualified Object kinds have completed shadow and active rollback proof;
  no configured runtime uses `legacy_v3`; preserved historical receipts load without the branch.
- Cleanup gate: add a later forward migration/config removal that deletes only the active legacy
  selector. Never rewrite old promotion operations or delete their authorization basis.

Activation is by Object kind. Start with `project`. Keep `person`, `organization`, `system`,
`document` and `other` on v3 or shadow until their own gates pass. Do not infer that a project
threshold is safe for person identity.

## Human-sized implementation chunks

### C0 — Freeze the contract and safety fixtures

Deliver:

- this plan accepted by a decision record;
- pure fixture cases for independent evidence, copied evidence, common/rare names, conflicts,
  existing canonical competition and arrival-order permutations;
- expected legacy v3 decision for every fixture;
- lifecycle inventory and explicit non-goals.

No migration or runtime behavior changes.

Gate:

- fixture manifest/digests pass;
- current scenario-quality v2 remains byte-for-byte unchanged; and
- no existing source/profile contract changes.

Commit: `Document constrained ER promotion contract`.

### C1 — Implement the pure fixed-point mathematical core

Add `promotion_math.py` containing:

- fixed-point value validation;
- interval arithmetic with explicit floor/ceiling rounding;
- rational concave cap;
- effective-root and source-diversity cross-multiplied predicates;
- deterministic medoid and weakest-edge calculation;
- candidate novelty veto;
- stable reason ordering; and
- assessment/configuration digest helpers.

Use property tests for:

- permutation invariance;
- adding an exact duplicate never increases effective evidence;
- adding a positive independent root never lowers raw cohesion;
- adding a hard conflict can never promote;
- widening uncertainty cannot turn ambiguity into promotion;
- adding a plausible existing candidate cannot make novelty easier;
- family caps are monotone with diminishing increments;
- integer overflow bounds; and
- stable tie-breaking.

No database or application composition change.

Gate: pure tests, Hypothesis, Ruff and strict mypy pass.

Commit: `Add fixed-point promotion evidence model`.

### C2 — Add trusted lineage and source evidence profiles

Deliver:

- `SourceEvidenceProfile` contracts/catalog;
- typed bounded `evidence_lineage.v1` parser;
- deterministic fallback roots;
- cross-source common-root collapse;
- unknown-source conservative behavior;
- profile and lineage digests; and
- tests for bot copies, malformed lineage and untrusted attributes.

Do not change canonical Evidence storage; attributes already persist with Evidence.

Gate:

- Jira-origin Slack/GitHub copies count as one root when trusted lineage agrees;
- without verified lineage, different application labels alone do not create extra source-family
  diversity; fallback roots remain subject to the conservative family cap;
- malformed lineage fails closed; and
- existing extraction/profile tests remain unchanged.

Commit: `Add promotion evidence lineage profiles`.

### C3 — Add feature-family extraction and frozen calibration

Deliver:

- `PromotionSignalExtractor`;
- one joint name feature bucket rather than additive lexical/fuzzy/embedding votes;
- current Evidence-grounded context buckets;
- optional capped semantic bucket with model/input digest;
- calibration contracts and loader;
- offline authoritative-label builder; and
- frozen v1 calibration plus reproducibility receipt.

No canonical or promotion behavior changes.

Gate:

- exact artifact regeneration;
- no identity-root leakage between fit and qualification fixtures;
- rare and common values receive different admitted buckets only when counts justify it;
- unknown/new sources have non-favorable lower bounds;
- omitting embeddings remains deterministic and supported; and
- LLM/semantic-only support cannot satisfy promotion.

Commit: `Add calibrated promotion signal families`.

### C4 — Persist immutable shadow assessments

Deliver:

- migration `012`;
- assessment store protocol/PostgreSQL implementation;
- `PromotionAssessmentService`;
- full visible-family access closure;
- Registry/binding cutoff pinning;
- bounded union of existing Object candidates;
- immutable replay and input-conflict behavior; and
- `csep_shadow` composition wiring.

In this chunk v3 remains the only generic promotion authority.

Gate:

- fresh migration, replay and schema-contract tests;
- same input returns byte-identical assessment;
- changed Evidence set creates a new assessment;
- inaccessible family member, candidate truncation or stale decision fails closed;
- no Object write occurs from the assessment service; and
- crash before/after assessment persistence is recoverable without duplicate rows.

Commit: `Persist constrained promotion assessments`.

### C5 — Add graph cohesion and canonical-novelty proof

Complete the assessment input/output with:

- all-pairs bounded observation graph;
- deterministic medoid/weakest edge;
- source-family capped aggregation;
- effective root and source diversity;
- existing Object upper-bound competition; and
- explanatory per-gate values.

This is a separate chunk because it is the first end-to-end mathematical assessment over live
repository objects rather than synthetic scalar inputs.

Gate scenarios:

- three equally strong independent roots pass the initial project policy;
- one Jira event copied into Slack and GitHub remains effectively one root;
- one strong root plus many weak roots fails `N_eff`;
- three roots from one correlated family fail diversity;
- A-B/B-C similarity with weak A-C compatibility fails the medoid guard;
- a plausible existing `Atlas` Object vetoes new generic promotion;
- a new verified project ID still uses the authoritative path and is not absorbed by `Atlas`; and
- all 64-observation worst-case assessments remain within the declared latency bound.

Commit: `Add graph and novelty promotion gates`.

### C6 — Shadow qualification and policy selection

Run CSEP shadow against:

- frozen scenario-quality v2;
- the clean cross-source company scenario;
- copied-event/adversarial fixtures from C0;
- same-name person fixtures with verified negative pairs;
- current historical promotion receipts where Evidence remains available; and
- source-order/replay/concurrency permutations.

Produce a checked-in provider-free comparison receipt containing:

- legacy decision;
- CSEP decision/reasons;
- false-merge safety counters;
- effective roots/diversity distributions;
- novelty veto counts;
- abstention changes;
- latency and row-growth measurements; and
- exact policy/calibration digests.

This is qualification, not an instruction to tune against expected scenario outputs. Threshold
changes require a new calibration/policy version and explanation. Do not weaken a hard gate to make
one fixture pass.

Project activation gate:

- zero new false merges or unauthorized exposures;
- verified-ID behavior identical;
- every legacy-safe project promotion either remains safe or has an explained conservative
  abstention;
- copied evidence never crosses promotion;
- canonical-novelty veto has no false new-Object creation;
- p95 assessment latency and row growth satisfy declared limits; and
- exact rollback to `legacy_v3` is proven.

Commit: `Qualify constrained promotion in shadow mode`.

### C7 — Activate CSEP for qualified Object kinds

Deliver:

- new policy version and `QUALIFIED_SEQUENTIAL_EVIDENCE` authorization basis;
- `csep_active` promotion validation;
- assessment ID/digest on the durable resolution operation;
- stale-assessment rejection before recording the Object saga;
- project-only initial activation;
- rollback/configuration tests; and
- telemetry for promote/abstain reasons.

Migration `013` may be required to add assessment provenance and the new authorization basis to
`provisional_resolution_operations`. If so, recreate any `SELECT *` views that consume altered
tables and test fresh full migration plus historical row hydration. Do not modify migration `007`
or `011`.

Gate:

- CSEP can authorize the existing Object registration/binding saga but cannot write Object tables;
- every effect/replay crash point still converges to one Object;
- a changed provisional decision/Evidence set/Registry cutoff invalidates the assessment;
- v3 historical operations still load;
- project activation passes the full ER/Object/migration/app/workflow suite; and
- person identities remain shadow/legacy until their separate gate passes.

Commit: `Activate constrained project promotion`.

### C8 — Close integration and cleanup accounting

Deliver:

- global producer/consumer audit for `PromotionEvidenceSummary`, policy v3 fields,
  `QUALIFIED_INDEPENDENT_EVIDENCE` and assessment provenance;
- public-contract snapshot updates;
- architecture diagram update;
- current-position and dated journey update;
- decision/learning/TODO updates only where material;
- exact list of active legacy paths and their removal gate; and
- branch push/PR update.

Do not delete historical promotion contracts or rows. Record the temporary selector cleanup in
`todo.md` if it remains after project activation.

Commit: `Close constrained promotion integration`.

## File-level change map

Expected additions:

```text
src/fyralis/entity_resolution/promotion_math.py
src/fyralis/entity_resolution/promotion_calibration.py
src/fyralis/entity_resolution/promotion_assessment.py
src/fyralis/entity_resolution/promotion_postgres.py
migrations/entity_resolution/012_constrained_promotion_assessments.sql
tests/entity_resolution/test_promotion_math.py
tests/entity_resolution/test_promotion_calibration.py
tests/entity_resolution/test_promotion_assessment_postgres.py
scripts/build_entity_resolution_promotion_calibration.py
```

Expected modifications:

```text
src/fyralis/entity_resolution/types.py
src/fyralis/entity_resolution/api.py
src/fyralis/entity_resolution/promotion.py
src/fyralis/entity_resolution/runtime.py
src/fyralis/entity_resolution/profiles.py or a new source_evidence_profiles.py
src/fyralis/entity_resolution/payload.py
src/fyralis/entity_resolution/__init__.py
src/fyralis/app/compose.py
tests/entity_resolution/test_promotion_postgres.py
tests/entity_resolution/test_runtime_postgres.py
tests/entity_resolution/test_scenario_quality_postgres.py
tests/db/test_migrations.py
tests/app/test_compose.py
```

Do not modify unrelated Evidence, Memory, State, Retrieval or semantic-loop contracts unless a
concrete compile/test failure proves a direct consumer. Search all public exports and snapshot
fixtures before closeout.

## Required proof matrix

### Pure mathematics

- interval and rounding correctness;
- cap monotonicity/diminishing returns;
- ESS/diversity edge cases and zero denominator;
- graph tie and weak-link behavior;
- novelty monotonicity;
- order invariance; and
- configuration/artifact digest stability.

### Lineage/dependence

- same-root copies across apps count once;
- independent events in one app remain distinct roots but one correlated family;
- malformed/untrusted lineage cannot add support;
- unknown sources cannot promote through favorable defaults; and
- source family/profile changes produce a new digest and assessment.

### Safety

- verified conflict veto;
- kind conflict veto;
- access closure over every family observation;
- incomplete/truncated canonical search veto;
- stale provisional decision, Registry version or binding cutoff rejection;
- semantic-only support veto;
- plausible existing Object novelty veto; and
- no direct Object-table write.

### Sequential/replay

- duplicate root does not create a second effective vote;
- independent root creates one new assessment;
- same command/input replays;
- changed input conflicts or versions forward;
- concurrent third observations converge safely;
- crash at assessment/saga boundaries recovers; and
- arrival permutations yield the same terminal decision and Object ID.

### Compatibility

- existing verified promotions are byte/behavior compatible;
- old `qualified_independent_evidence` operations hydrate;
- historical review records remain readable;
- scenario-quality v1/v2 remain preserved;
- exact-only and qualified-contextual rollback modes remain intact; and
- no active human-review producer returns.

## Performance bounds

Declare and verify these initial bounds rather than optimizing speculatively:

- maximum family observations: existing limit of 64;
- maximum canonical candidates: reuse configured ER top-K/scan limit and surface truncation;
- graph comparisons: at most `64 * 63 / 2 = 2,016`;
- one assessment per new evidence-set digest;
- no persisted vector payload;
- no external model requirement; and
- no background scan over all provisionals.

Measure p50/p95/max wall time and row/database growth in the PostgreSQL company scenario. Add an
index only if query evidence identifies the missing access path.

## Significant-change lifecycle accounting

### Added

- immutable lineage/source-evidence profiles;
- fixed-point calibrated evidence model;
- signed local graph cohesion;
- effective evidence and source diversity;
- canonical-novelty veto;
- immutable promotion assessments and calibration artifacts;
- shadow/active policy modes with an explicit cleanup gate; and
- sequential-evidence authorization provenance.

### Modified

- generic provisional promotion evaluation;
- ER runtime configuration/composition;
- promotion operation provenance;
- migrations, tests, telemetry and architecture records.

### Superseded

- fixed `3 items / 2 source instances` as sufficient generic promotion authority once CSEP is
  active for an Object kind.

### Retired from active authority

- raw source-instance count as a proxy for independence;
- additive treatment of correlated lexical/fuzzy/embedding signals.

### Deleted

- Nothing in the first implementation. Historical policies, operations, receipts and migrations
  remain evidence.

### Deliberately preserved

- verified identifier promotion;
- exact/contextual resolution;
- provisional containment;
- two-state public result;
- isolated Luna adjudication and deterministic post-model gates;
- `ObjectRegistry` ownership and promotion saga;
- existing source identity profile versions;
- all historical migration and review data; and
- production inactivity.

### Deferred

- automatic probabilistic consolidation into an existing canonical Object;
- automatic splitting of a multi-component provisional graph;
- online/adaptive calibration;
- using CSEP outputs as training truth;
- a second ER vector index;
- background rescoring of every historical provisional; and
- activation for each unqualified Object kind.

## Completion criteria

This plan is complete only when:

- all chunks are independently committed and their gates pass;
- the verified-reference path is unchanged;
- CSEP decisions are integer, deterministic, replayable and fully explained;
- copied/correlated evidence receives diminishing or zero duplicate support;
- correlated feature techniques are combined by family rather than added as independent votes;
- canonical novelty is proven before generic Object creation;
- unknown sources fail conservatively;
- the model abstains to `ambiguous` whenever a bound or gate is unresolved;
- shadow evidence justifies activation for each selected Object kind;
- historical policy v3 and promotion operations remain readable;
- focused and broader PostgreSQL suites, Ruff, strict mypy and public-contract verification pass;
- documentation states exactly what remains temporary and its cleanup gate;
- unrelated user worktree changes remain untouched; and
- the branch and existing PR are updated only after the final gate succeeds.

## References informing the model

- [Fellegi and Sunter, *A Theory for Record Linkage*](https://nhis.ipums.org/nhis/resources/Fellegi69.pdf)
  — likelihood-ratio linkage with an explicit possible-link region.
- [Sequential probability-ratio evidence accumulation](https://pmc.ncbi.nlm.nih.gov/articles/PMC9729330/)
  — accumulate evidence until a decision boundary is crossed; otherwise continue observing.
- [Census research on frequency-dependent linkage probabilities](https://www.census.gov/library/working-papers/2000/adrm/rr2000-07.html)
  — rare agreements carry more identity information than common values.
- [Census research on dependency structures in record linkage](https://www.census.gov/content/dam/Census/library/working-papers/1992/adrm/rr92-08.pdf)
  — correlated comparison fields invalidate naive conditional-independence assumptions.
- [Bayesian graphical entity resolution with partition priors](https://arxiv.org/abs/2301.02962)
  — uncertainty-aware linkage structure and distortion modeling.
- [Correlation clustering](https://proceedings.mlr.press/v178/liu22h.html) — signed positive and
  negative compatibility structure, used here only as a bounded local promotion guard.
- [Selective classification under a risk/coverage constraint](https://proceedings.mlr.press/v206/pugnana23a/pugnana23a.pdf)
  — maximize safe coverage under an explicit error bound and abstain elsewhere.
- Bayesian/Beta shrinkage, information-theoretic effective diversity and concave evidence
  aggregation provide the implementable sparse-data, dependence and diminishing-return pieces.

These references motivate the implementation; the admitted calibration artifact, versioned policy
and repository proof—not a paper citation—determine runtime behavior.
