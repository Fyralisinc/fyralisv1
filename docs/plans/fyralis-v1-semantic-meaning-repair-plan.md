# Proposed semantic meaning repair — 2026-09-07

Status: user authorized implementation and the gated tests on 2026-09-07. Work is isolated in
`codex/semantic-meaning-repair` from `298a2c36`. Gates A/B precede persistence integration;
production activation is outside this authorization.

## Objective and baseline

Make the four observed decisions more reliable: retaining time-scoped State, assessing independent
Learning cases, choosing semantic ownership, and declining duplicate operational learning.

Baseline: `codex/assimilation-world-model-prompt`, HEAD `298a2c36`; the completed live story used
runtime `a6078455`. Its eight width-20 batches and one correction completed with 48 LLM calls and
178 embedding calls. The original deployment dependency updated correctly. Six January entries
retain ambiguous knowledge-status clauses; they are not six proven logical contradictions.

Evidence: [investigation report](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-assimilation-world-model-prompt/artifacts/evaluation/practical-company-story-v1/investigation-20260907/report.md),
[reproducible audit](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-assimilation-world-model-prompt/artifacts/evaluation/practical-company-story-v1/investigation-20260907/audit.json).

Implementation starts in a new isolated `codex/semantic-meaning-repair` branch/worktree from the
verified baseline. Recheck HEAD, dirty files, active selectors and migrations before allocating
version numbers. Preserve the current checkout's untracked artifacts and retained databases.

## Smallest intended architecture

Keep existing ingestion, Object registry, observed State, State-history Search, embeddings,
Investigations, synthesized State, provenance, journals and write transactions. Use the existing
Assimilation and Learning calls. The plan does not require another runtime model call per decision.

Within an existing Learning hypothesis call, make three semantic judgments explicit:

1. What business observations are being compared, and which exact State facts support each?
2. What understanding does a proposed new belief add beyond already represented State?
3. Which issued Object is the subject or appropriate scope of that belief?

Trusted code validates references, snapshots, access, target identity, output consistency and
persistence. It must not label Object count as demonstrated observational independence or treat
shared-reference intersection as demonstrated semantic ownership.

State paragraphs remain the persistence format. For temporal interpretation, begin with a small
shared policy revision and a fixed-packet experiment. The existing prompt already contains relevant
instructions; no prompt change is called a fix until real outputs improve without erasing history.

## Phase 0 — Freeze the meaning contract and reproduce each failure

Deliver a versioned evaluation fixture and separate expected-meaning file, never included in model
input. Preserve the original story corpus and adjudication unchanged.

Use 24 compact scenarios: six families across four settings (delivery, procurement, hiring and
incident response). Each family includes positive and negative controls in its setup or transitions:

| Family | Required contrast |
|---|---|
| Temporal meaning | Current absence versus explicit as-of history; genuine correction versus delayed old report; notification visibility versus actual notification |
| Observational cases | One occurrence through many Objects/copies versus multiple occurrences of one Object; two distinguishable observations inside one State version |
| Ownership | Subject of the belief versus an incidental shared participant; legitimate company-wide conclusion versus an omitted subject |
| New contribution | Operational conclusion already in observed State versus a useful new comparison; existing synthesized duplicate under another relevant Object |
| Lifecycle | Correct historical association retained; one valid contrary case can trigger narrowing/retirement; obsolete duplicate can be closed |
| Authority and provenance | Restricted supporting State remains restricted; unissued references/owners fail; unavailable context does not become an absence claim |

Freeze two settings for development and two for transfer verification before prompt editing. These
are author-known synthetic controls, not an independently authored blind benchmark. If a transfer
failure informs a change, it becomes a regression case and needs a fresh transfer counterpart.

For each case record source meaning, current State, expected permissible outcomes, unacceptable
strengthening, required historical facts, relevant Objects, and actual observation/comparison unit.
Accept semantically equivalent wording. Do not grade only on words such as “January” or “public.”

Reproduce call 26's two-Object admission and vendor ownership, and calls 38/44's KEEP behavior using
the existing audit and immutable packets. Add an explicit-history control so an unnecessary rewrite
does not count as improvement. Separate contradiction, temporal ambiguity, valid history, missing
information, redundancy, wrong ownership and unsupported generalization.

Gate A: the evaluator distinguishes the known mistakes from the valid-history/valid-learning
controls before it is used to judge a candidate implementation.

## Phase 1 — Prove a compact semantic contract without changing persistence

Implement the proposed request/response shape and pure reference validation in the evaluation core
first. Exercise the real provider renderer, schema and parser, but make no State writes or DDL
changes until Gate B. Avoid an alternate runtime or feature flag: this is an evaluation-only caller.

### 1A. Temporary case assessment

Continue selecting Object histories as context. Stop presenting their Object-derived episode labels
as proof of independent observations. New hypothesis output describes the comparison unit and a
bounded list of assessed cases, using request-local ordinals rather than persisted episode IDs.

The proposed logical shape is:

```text
comparison_unit: what counts as one observation for this hypothesis
cases:
  - scope: participants, event/period and relevant conditions
    observations:
      - issued State entry-version reference
        exact supporting clause(s)
    roles: grounding, falsification-test, counterexample (roles may overlap)
case_separation: why these cases represent distinct observations, or what remains uncertain
```

These fields are concise decision evidence, not a request for an unrestricted reasoning transcript.
Unused histories need no exhaustive classification. Search/no-candidate need not fill a large case
table merely for bookkeeping. Investigation requires the relevant observed support but not two
independent successful cases.

Exact clause references are temporary and justified by the positive control where one State version
contains two observations. Validate that each clause occurs in the issued State text; that proves
the quotation/reference, not its interpretation. Repeated background policy may be shared across
cases. Do not reject shared State/Evidence IDs wholesale or insist on disjoint documents.

Add a compact, access-checked map of source-lineage overlap for issued State, derived through the
existing support closure. It exposes provenance metadata, not raw Evidence content or new authority.
The model can see that two descriptions trace to the same rescheduling record. Different source
IDs are not treated as proof of independent business cases.

Validation rejects invented State references, invented quoted clauses, duplicate copies of the same
observation reference offered as extra observations, and internally inconsistent case roles. It
cannot deterministically prove that differently worded cases are independent. Persisted receipts
must describe this as a model case assessment, never a trusted independence certificate.

For a new empirical relationship, keep a minimum of two assessed grounding cases and an explicit
falsification test as a minimum eligibility condition. This is not sufficient evidence for causality
or broad generalization. Preserve scope, uncertainty and alternative explanations in the belief.

### 1B. New contribution

For proposed new learned beliefs, add a compact contribution assessment:

```text
contribution: additional_understanding | already_represented
explanation: what comparison/expectation changes beyond the issued State
related_state_refs: issued observed or synthesized entries relevant to duplication
```

An already represented operational conclusion returns the existing no-candidate outcome and writes
no new belief. Generic significance language or a reworded summary is not sufficient novelty.
Discovery also suppresses these seeds early; hypothesis testing remains the decisive check because
Search can reveal duplication later.

New contribution is semantic judgment, not text distance or an embedding cutoff. Keep the existing
exact duplicate checks as cheap structural checks. Compare against issued observed histories and
relevant active synthesized entries, including exact targets and entries under related owners.
Refresh that context after existing Search expands the relevant Objects. Do not claim global
deduplication from a bounded view; Search or qualify material unresolved comparison gaps.

Novelty applies to ADD. A targeted challenge must still resolve its issued belief; it cannot use
no-candidate as an escape that leaves a known duplicate or unsupported belief active.

### 1C. Semantic ownership

Expose actual eligible subject Objects before incidental common connectors. Use the current
registry and issued State participants; do not scan or issue the whole registry. Include the
existing configured company owner where it is a meaningful candidate.

For ADD, let the model propose one issued owner and a short explanation of the claim's subject or
scope. Runtime validates tenant, snapshot, issued-candidate membership, access/write authority,
and the exact supporting State. Shared references help discover candidates but do not select the
owner. Missing candidates must not silently turn into a company-level claim.

For REVISE/CLOSE, preserve the issued target's identity and owner. The known misowned acceptance
belief is also a duplicate; the corrective test closes it without manufacturing a replacement.
A general feature for moving valid old beliefs between owners is not required by this failure and
is outside this repair. Retained historical databases are not bulk rewritten.

### 1D. Temporal interpretation in Assimilation

Revise the shared policy with contrasting, domain-varied examples and a concrete order of work:

1. Identify what each material retained clause asserts: company fact, source-time report, or a
   statement about what is known/visible.
2. Determine its event/validity scope and any source-knowledge cutoff. Source time alone does not
   establish the validity of every clause or exhaustive company knowledge.
3. Construct the complete supported answer, preserving historical outcomes and continuing rules.
4. Choose existing ADD/REVISE/KEEP/CLOSE operations for that resulting meaning.

Necessary scope must appear in stored text. “No later review had been measured” may become an
explicit as-of report if historically useful, or be omitted from a retained January outcome while
the February outcome is recorded separately. Do not automatically split every sentence into a new
entry. Keep qualifications attached to their claim and split only independently changing questions.

Use the current State tools and KEEP reason; do not add a redundant required explanation field,
regex absence detector, forced KEEP rule, or unproved persistent claim taxonomy. The current
language already partly asks for this behavior, so measure the effect of the changed decision order
and examples rather than treating prompt-text assertions as proof.

Update the supported revised policy and the old-policy/current-contract adapter together. Archived
historical prompts remain byte-identical. Label the old arm as old policy plus the current shared
contract, rather than claiming the original frozen prompt ran unchanged.

Gate B: actual rendered packets expose the intended facts, references and owner candidates; all
provider-free contract controls pass; bounded live proposal tests improve the temporal cases and
correctly distinguish cases/novelty/ownership without valid-history or genuine-learning regressions.
Use matched fixed Evidence for temporal policy comparisons and preserve every failed response.
If the temporal candidate does not improve behavior, keep that track unqualified; do not add
persistence machinery to compensate. Other independently passing repairs can proceed separately.

## Phase 2 — Integrate validated decisions through admission and persistence

Only after the small contract is shown useful, update the active Scientific Learning path.

1. Replace Object-derived episode counting with the assessed-case decision in the current
   hypothesis schema, provider validation, runtime admission and receipt.
2. Replace shared-connector owner selection for ADD with validation of the model's issued choice.
3. Enforce decision consistency: already-represented ADD cannot write; genuine uncertainty and
   invalid output remain different outcomes; challenges must disposition their exact target.
4. Derive exact establishing State-version IDs from selected case observations. Retain shared
   background support where warranted. Do not silently expand every inspected history into proof.
5. Route the result through the existing synthesized-State writer and transaction. Do not convert
   new semantic cases back into fake Object episodes merely to appease the old admission adapter.

### Lifecycle must permit correction with fewer cases

The current two-case assumption exists in `LearningHypothesisOutput`, `LearningModelOutput`,
`ShadowLearningContext`, `assess_shadow_learning_candidate`, `_trusted_owner`, State mutation/record
validators, and SQL formation constraints. Changing only the first check would leave another blocker.

Use operation-aware admission. New or strengthened empirical claims require the appropriate
grounding and falsification assessment. A contrary observation can justify narrowing or closing an
issued belief even when two independent supporting cases no longer exist. The model must retain
the target, population and actual falsification reason; it cannot evade the test by inventing a
different narrow claim. Continued positive assertions still need their own warranted support.

One observed State version may contain more than one distinguishable case; one contrary version may
justify retirement. State-reference count therefore cannot be the scientific independence rule.
For the new contract, permit at least one exact observed State basis with an accepted operation-aware
receipt. Keep the existing upper bound and evidence/provenance restrictions. No evidence-free writes.

Add forward migrations to register the new Scientific Learning contract and update the existing
synthesized-State formation constraint from a two-version minimum to a one-version minimum, with
the runtime receipt enforcing semantic eligibility. Update both mutation and loaded-record validators
so a successful write cannot become unreadable. No new table, index or persisted episode identity.

### Versions and historical compatibility

Current versions are Scientific Learning v15/prompt v16; general prompt v57/protocol v24 and
State-only v58/protocol v40. Allocate the next unused versions at implementation. Advance the
Assimilation protocol only if its wire contract changes; changing instructions alone changes prompt
identity. Learning receives a new response/admission version because its meaning and fields change.

New receipt fields record assessed grounding-case count, case-assessment digest and selected owner;
they do not present model-assessed separation as proven independence. Keep old receipt decoding and
digest replay exact, including old `independent_episode_count` values. Do not mutate old receipts
or add default fields that change their serialized bytes.

Historical compatibility owner: the semantic-loop implementation owner for this change. Cleanup
gate: all active producers/consumers use the new contract, new writes cannot select the old adapter,
and frozen historical receipts still decode/replay exactly. At closeout, remove superseded active
Scientific adapters and obsolete field consumers. Retain only explicitly historical decoding/replay
and separately identified legacy assays. No automatic fallback to the old behavior on failure.

## Phase 3 — Complete wiring and lifecycle inventory

| Surface | Planned change |
|---|---|
| `semantic_loop/scientific_learning.py` | Request projection, temporary cases, contribution/owner choices, Search refresh, discovery suppression, terminal admission and exact target handling |
| `semantic_loop/learning.py` | Versioned admission/receipt semantics, operation-aware support, writer boundary and historical decoding; remove the active Scientific-to-old-case conversion |
| `semantic_loop/object_states.py` | Align synthesized mutation and record basis constraints; preserve existing observed State and support closure |
| `semantic_loop/prompts.py` | Validated temporal policy and shared versioned guidance; no generic reviewer |
| `providers/codex_cli.py` | Real renderer, single/batched schemas, per-request references, clause and owner validation; preserve per-seed authority in batch adapters |
| `providers/fake.py`, public exports | Update active scripted responses and exported current contracts |
| `app/compose.py`, `app/companyyear.py` | Select new contract consistently; keep latest State embeddings, batching, access and journal wiring |
| `scripts/old_prompt_policy.py` and supported comparison callers | Apply the shared current contract to both supported policy arms; preserve historical source modules |
| Practical/full-system/Learning runners and evaluation adapters | Update active fake/live adapters and digests; explicitly classify frozen historical runners |
| Migrations | Forward-only contract-version and existing formation-constraint changes; preserve historical migrations |
| Configuration | Preserve practical width-20 capacities, Search/timeout settings and embedding configuration; no new runtime mode or background worker |
| Tests | Replace active Object-count guarantees; add semantic contrasts, lifecycle, provider-boundary, transaction and replay controls |
| Proof artifacts | Add new versioned fixtures, manifests and receipts; preserve every original run, failed result and database dump |
| Documentation | Update this plan's status and meaningful journey/decision/learnings/TODO records upon implementation; current proposal is not acceptance |

At implementation, search every reference to `episode_id`, `independent_episode_count`,
`grounding_trajectory_ids`, `eligible_owner_ids_nearest_first`, `_trusted_owner`,
`LearningHypothesisOutput`, `LearningModelOutput`, `ShadowLearningReceipt`, and synthesized basis
cardinality. Classify each consumer as active/new contract, historical replay or removed. Include
SQL readers/writers, provider schemas, composition, workflow classification, scripts, public
snapshots and evaluation adapters. A zero-hit or explicit-classification audit is the cleanup gate.

## Phase 4 — Provider-free composed proof

Use disposable PostgreSQL databases and the real composition, serializer, parser, admission,
writer, State-history Search and embedding integration. Preserve original receipts/dumps.

Required checks:

- Multiple descriptions of one case do not gain extra-case eligibility; two supported cases can
  belong to one Object, source or State version without an arbitrary identity rejection.
- A customer-subject proposal can select the issued Customer rather than a common Vendor;
  an unissued owner, other tenant or broader-access write is rejected.
- Duplicated observed meaning creates no second learned entry. An exact challenged duplicate is
  closed; no-candidate cannot leave it silently active.
- One valid contrary case can revise/close a target; unsupported strengthening still fails.
- Shared context remains valid without counting as another observation. Fabricated clause or
  source references fail before writes. Read/EXTEND lineage remains complete.
- Historical source-scoped truth survives; stale/current qualifiers are judged independently of
  correct QA. Scripted controls test wiring only, not real model understanding.
- A write is readable under the new constraints; migration replay, rollback-on-failure, journal
  reconstruction and provider-free replay preserve exactly one effect.
- Test interruptions after a model result is durably journaled and before/after commit. Resume
  without a duplicate call or write when the journal establishes the result. Preserve indeterminate
  provider outcomes instead of blindly retrying them.
- A failed Learning seed does not erase committed Assimilation or force source ingestion to restart.
  Normal failure accounting remains visible; an isolated failure is not silently marked successful.

Run focused tests in semantic_loop, providers, app, evaluation and scripts for the changed surfaces;
then shared architecture/contract checks, lint, typing and diff checks. Broaden only for affected
shared boundaries or new failures. A missing generated legacy fixture is reported separately from
a runtime regression. Keep known baseline failures identified rather than calling the suite green.

Gate C: composed width-20 provider-free story and migration/recovery checks pass with exact new
runtime bytes. A proposal-only or mocked-admission result cannot satisfy this gate.

## Phase 5 — Live semantic qualification and checkpoint continuation

First qualify the remaining frozen transfer scenarios through the actual composed implementation.
Repeat the decisive temporal, duplicate-case, ownership and retirement controls to expose variance;
record planned logical decisions separately from physical calls, Search continuations and repairs.
Do not equate two grounding cases with two provider calls. Preserve model settings and exact prompts.

Apply the temporal contrasts to both supported old and revised policy compositions. Attribute
differences to the tested composition and hold Evidence constant. Do not claim one prompt wins
generally from this focused gate. Keep transfer expectations hidden from generation and grade
arm-blinded outputs against the frozen meanings where practical.

For the integrated story, restore an immutable clone of checkpoint 4: it precedes the duplicate
B5 learned belief and the later temporal failures. Resume B5 through B8, including the original
source correction, Learning, relevant questions and actual State embeddings. Record the inherited
prefix's runtime separately from the new suffix. Do not overwrite the source database or receipt.

The existing runner saves checkpoints after a completed batch; add only the stage/cursor handling
needed to repeat a failed post-Assimilation Learning or question stage without re-ingesting successful
signals. Prove that handling before live continuation. Do not restart the entire story for a minor
identifiable adapter issue. Preserve its failed receipt, apply a targeted fix, and continue from the
last durable boundary under a new recorded runtime digest. Do not splice new contracts into an
already-started old attempt; finish/replay its frozen contract or create an explicitly new attempt.

Stop the live continuation for serious authority/access/corruption failures, or recurring serious
semantic failures after a targeted correction. Record isolated semantic misses and continue safe,
independent checkpoints; a completion result must not hide them or relax the frozen criteria.

Inspect persisted State and Learning independently from QA at every affected checkpoint. Required
outcomes include explicit temporal scope, preserved January truth, no duplicate acceptance belief,
correct ownership for genuine new beliefs, correction propagation, and release-scoped dependency
resolution. If the duplicate seed is correctly suppressed, exercise owner selection separately on
a genuinely novel belief; absence of the bad belief alone does not prove the owner path.

Gate D: the repeated semantic controls and the integrated new suffix pass independently. A resumed
story qualifies evolution from the inherited checkpoint, not all formation on the new runtime.
Fresh formation is covered by the composed small scenarios. A later fresh full story is a separate
proof step if complete new-version source-to-final qualification is required; it is not a compulsory
rerun for every defect. Guided binding remains outside open-world registry qualification.

## Acceptance criteria and failure boundaries

The repair is accepted only when:

1. Repeating an event across Objects/records does not manufacture independent cases, while distinct
   observations inside one Object or record remain representable.
2. New belief ownership follows the meaning of the claim; candidate issuance/access remain enforced.
3. Existing operational meaning is not saved as a duplicate learned belief, and old duplicate
   targets can be corrected without needing artificial extra cases.
4. Current knowledge qualifiers are clear and historical truths remain intact across the temporal
   controls and story suffix. Neither deleting history nor correct QA can substitute for this.
5. New response fields reach the physical provider boundary, and the resulting writes survive
   readback, migration/restart and call-free replay. No silent historical-digest changes occur.
6. Existing successful correction, dependency, access and noncausal-learning behavior does not regress.

Structural admission failure means no write from that seed/attempt. A well-formed but semantically
wrong proposal is a failed semantic test, not evidence that more structural checks will fix it.
An ambiguous expected meaning is separately adjudicated before judging the model. Search omission
and exhausted context must remain visible; no assertion of global absence or uniqueness follows
from a bounded packet. No general reviewer, global causal graph or new episode registry is part
of this implementation.

## Delivery and documentation

Deliver small reviewable commits for fixture/core contracts, validated temporal policy, Learning
admission/ownership/novelty and migrations, global wiring/recovery, and proof closeout. The core
semantic gate precedes persistence expansion. No code lands merely to support a hypothetical layer.

At closeout update journey with actual completed gates, decisions with accepted behavioral changes,
learnings with reusable findings, and TODO only for explicitly agreed or evidenced unfinished work.
Report what was removed versus retained for historical replay, remaining consumers and their cleanup
gate, model/embedding call totals, exact digests, retained artifacts, and any unqualified track.

Only this proposal document was added while preparing the plan. Source code, prompts, tests,
migrations, live databases and implementation-status records were not changed.
