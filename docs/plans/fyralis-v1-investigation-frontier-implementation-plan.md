# Fyralis v1 Investigation Frontier Implementation Plan

Status: implemented and fully gated provider-free on 2026-08-13, then exercised with real
`gpt-5.6-sol`/medium calls. Preserved v7 exposed a missing assimilation success mapping for
`completed_with_investigations`; preserved v8 exposed Search-follow-up preflight journal
terminalization and prompt-headroom defects. Both minimal system repairs pass the complete
provider-free gate. Fresh v9 crossed both boundaries and stopped normally at 700 durable signals
under the frozen quality policy: routine retention was 60.42% and one batch produced 15 actions.
One investigation opened, activated 29 times, stayed open, and was associated with 57 Memory
actions and 27 multi-Evidence Propositions. The mechanics are proven; live selectivity and
compression improvement are not. Do not continue to the 1,000-signal cap or change code until the
preserved v9 model-quality evidence has been reviewed.

The simplest credible implementation is to add a small, noncanonical **Investigation Frontier** inside the existing Semantic Loop. It should reuse the current Evidence, Search, access-control, model-journal, admission, and replay machinery—not become a new knowledge system.

## 1. Target behavior

```mermaid
flowchart TD
    E["New Evidence batch"] --> B["Retrieve current Propositions"]
    B --> Q{"Can current Memory explain it?"}

    Q -->|"Yes"| NC["No canonical change"]
    Q -->|"Durable change"| M["Remember / Replace / Retire / Support"]
    Q -->|"Material unresolved residual"| I["Open Investigation"]

    I --> F["Durable noncanonical frontier"]
    F --> A["Future Evidence activates relevant questions"]
    A --> S["Use existing Search"]
    S --> D{"What was learned?"}

    D -->|"Still unresolved"| K["Keep investigation open"]
    D -->|"Supported durable understanding"| M
    D -->|"Unhelpful or disproven"| C["Close investigation"]

    M --> P["Canonical Proposition"]
```

The critical authority boundary remains:

- Evidence records what occurred.
- Investigations record what the system considers worth understanding.
- Propositions record what Fyralis currently knows.
- Only Evidence may support canonical Memory.
- An investigation must never become Evidence, Proposition basis, or lifecycle authority.

## 2. Keep the first version deliberately small

The first implementation should have:

- One new investigation store.
- Two database tables.
- One new model operation: `investigate`.
- One compact list of activated investigations in the Semantic Loop prompt.
- One synchronous activation query per assimilation batch.
- Existing Search for all historical research.
- Existing model journal and replay for crash recovery.

It should not have:

- A background investigation worker.
- A hypothesis graph.
- A new retrieval domain.
- Vector similarity as a requirement.
- Automatic fuzzy question merging.
- Investigation-to-investigation relationships.
- User-facing investigation APIs or UI.
- Canonical "candidate facts."
- Predefined project, person-pair, department, or relationship scopes.
- Automatic Proposition creation from investigation state.
- Rescanning the entire Evidence history.

That is the main simplicity constraint.

## 3. Data model

Add one migration:

`migrations/semantic_runs/004_investigations.sql`

Keep the tables inside the existing `semantic_runs` schema because investigations are Semantic Loop execution state, not canonical Memory.

### 3.1 `semantic_runs.investigations`

Proposed columns:

```sql
tenant_id
investigation_id
question
normalized_question
status
access_compartments

created_by_run
creation_ordinal
created_at
created_evidence_sequence

last_matched_evidence_sequence
last_evaluated_evidence_sequence
expires_after_evidence_sequence

closed_by_run
closed_at
close_reason

search_document
```

Statuses:

```text
open
resolved
rejected
expired
```

Important constraints:

- Primary key: tenant plus investigation ID.
- Unique effect identity: tenant, creating semantic run, creation ordinal.
- Exact open-question deduplication on:
  - tenant;
  - normalized question;
  - sorted access compartments.
- `access_compartments` must be stored in deterministic sorted order.
- Search index over the normalized question.
- Index open investigations by status and evaluation watermark.

Use the same exact normalization already used for Proposition duplicate checking:

- Unicode NFKC;
- case folding;
- whitespace normalization.

Do not implement semantic or fuzzy deduplication in v1.

### 3.2 `semantic_runs.investigation_seed_evidence`

```sql
tenant_id
investigation_id
evidence_id
evidence_sequence
```

This records why the investigation was initially opened.

It is not Proposition basis. It is an operational receipt.

Constraints:

- Primary key on investigation and Evidence.
- Foreign keys to the investigation and Evidence.
- Maximum seeds enforced by admission, initially eight.

### 3.3 Tables intentionally omitted

Do not initially add:

- `investigation_matches`;
- `investigation_events`;
- `investigation_hypotheses`;
- `investigation_objects`;
- `investigation_propositions`;
- scoring history.

The existing `semantic_runs.attempts.response_json` is already the immutable receipt for model decisions. The current investigation row is enough for operational state.

If detailed lifecycle history later proves necessary, it can be added from actual observed requirements.

## 4. Application component

Add one focused module:

`src/fyralis/semantic_loop/investigations.py`

It should contain:

```python
class InvestigationStore(Protocol):
    activate(...)
    apply_effects(...)

class PostgresInvestigationStore:
    ...
```

Avoid repositories, managers, services, registries, schedulers, or separate domain packages.

The store owns only two responsibilities:

1. Find open investigations touched by new Evidence.
2. Apply idempotent open/keep/close decisions after trusted admission.

## 5. Opening an investigation

Add a model-facing operation:

```text
investigate {
  question
  seed_evidence_handles
}
```

Suggested trusted type:

```python
@dataclass(frozen=True)
class InvestigateCall:
    question: NonEmptyText
    seed_evidence_handles: tuple[EvidenceHandle, ...]
```

Admission requirements:

- Question length: 1–500 characters.
- Between one and eight seed Evidence handles.
- Every seed must have been issued in the current frozen run.
- At least one seed must be trigger Evidence from the current assimilation batch.
- Person names must pass the existing action-local identity grounding rule.
- Access is the union of the seed Evidence's access compartments.
- The investigation cannot cite Proposition handles as seeds.
- The investigation cannot be opened in `QUESTION` mode.
- Initially permit it only in `ASSIMILATE`, not `RECONCILE`.

Requiring current trigger Evidence prevents the model from opening arbitrary curiosity based only on old retrieved context.

### Exact duplicates

When an identical open question already exists under the same access scope:

- Treat the creation as an idempotent no-op.
- Return the existing investigation in the effect receipt.
- Do not create another row.
- Do not force an additional model repair.

Do not automatically merge approximately similar questions.

## 6. Access control

Investigation visibility should use the same access rule as Evidence and Propositions:

```text
investigation.required_compartments ⊆ principal.compartments
```

Derive investigation access using the existing `AccessDerivation` union rule over seed Evidence.

Consequences:

- A question derived from private Evidence remains private.
- Public Evidence cannot expose the existence or wording of a private investigation.
- The same normalized question can exist separately under different access scopes.
- Cross-access fuzzy merging is forbidden.

This reuses the existing security model without introducing a separate ACL system.

## 7. Activating investigations

Activation belongs in the normal assimilation path. It should not be a background pass.

### 7.1 Runtime sequence

For every assimilation batch:

1. Freeze the normal retrieval snapshot.
2. Retrieve current Evidence and Propositions through bootstrap.
3. Use the same snapshot and trigger Evidence to activate relevant open investigations.
4. Add those investigations to the Semantic Loop context.
5. Let the model use existing Search if more history is needed.
6. Apply Memory and investigation effects.
7. Complete the journaled semantic run.

New investigations created in a run are not activated until a future run.

### 7.2 Candidate generation

Use only two bounded activation lanes initially.

#### Object overlap

An investigation is a candidate when current trigger Evidence shares a bound Object with its seed Evidence.

This reuses existing Evidence bindings and object indexes.

#### Lexical overlap

An investigation is a candidate when its question overlaps meaningful terms from the new Evidence.

Reuse the current stop-word-filtered, disjunctive lexical query behavior. If necessary, extract the existing lexical-term normalization into one small shared helper without changing Search semantics.

Do not require embeddings for v1.

### 7.3 Deterministic ranking

Rank candidates by:

1. Both Object and lexical match.
2. Object match only.
3. Lexical match only.
4. Least recently evaluated.
5. Investigation ID as a stable tie-breaker.

Cap the number returned to the model.

Recommended initial configuration:

```text
max_new_investigations_per_run = 2
max_activated_investigations_per_run = 3
max_seed_evidence_per_investigation = 8
max_open_investigations_per_tenant = 100
investigation_inactivity_window = 5,000 Evidence sequences
```

These should live in `SemanticExecutionConfig` so they are digest-bound and visible in receipts.

The values are initial evaluation safeguards, not permanent semantic truths.

### 7.4 Compact prompt representation

Each activated question should expose only:

```text
opaque investigation handle
question
created sequence/time
last evaluated sequence
fresh matching trigger Evidence handles
```

Do not automatically inject every seed or all related history.

The model can call the existing `Search` tool using the question or a better query.

## 8. Handles

Do not extend the canonical retrieval `HandleKind` in the first version.

Investigations are not Evidence, Objects, Propositions, or Source Instances. They only need an opaque run-local token.

Add a semantic-loop-local contract:

```python
@dataclass(frozen=True)
class InvestigationHandle:
    token: NonEmptyToken
```

The runtime privately maps that token to the durable investigation ID for the current run.

This preserves the opaque-handle boundary without making investigations a canonical retrieval primitive.

## 9. Model finalization contract

The current finalization supports Memory actions, `no_change`, `abstain`, and answers. Extend it to support investigation effects alongside Memory actions.

Suggested structure:

```python
@dataclass(frozen=True)
class InvestigationDecision:
    investigation: InvestigationHandle
    disposition: InvestigationDisposition
    reason: NonEmptyText
    evidence_handles: tuple[EvidenceHandle, ...] = ()
```

Dispositions:

```text
keep_open
resolved
rejected
```

For every activated investigation, the model must provide exactly one decision.

### Meaning of decisions

#### `keep_open`

The new Evidence is relevant, but support remains insufficient.

Runtime effects:

- Advance `last_matched_evidence_sequence`.
- Advance `last_evaluated_evidence_sequence`.
- Extend the inactivity boundary.
- Leave status `open`.

#### `resolved`

The current turn has enough information to answer the question.

Usually this accompanies a normal Memory action, but resolution itself is noncanonical. The Memory action must independently pass all existing Evidence, identity, lifecycle, and duplicate admission checks.

The investigation never acts as support for that Memory action.

#### `rejected`

The question is no longer worth pursuing, was based on a misleading residual, or is contradicted enough to abandon.

This closes only the noncanonical investigation. It does not retire any Proposition.

#### `expired`

This is runtime-controlled, not model-controlled. It is applied lazily when activation checks discover that an investigation passed its inactivity boundary.

No background cleanup job is needed.

## 10. Finalization rules

For `ASSIMILATE`, permit:

- Memory actions only.
- Investigation effects only.
- Both.
- True `no_change`.
- Abstention.

Rules:

- `answer` remains exclusive to question mode.
- `abstain` remains exclusive of all effects.
- Every activated investigation receives one and only one decision.
- A model cannot reference an investigation that was not issued.
- Investigation handles cannot appear in Memory basis, replacement targets, retirement targets, or `same_as`.
- `no_change` is valid only if there are no Memory or investigation effects.
- New investigations have a separate cap and do not consume the Memory action cap.

Add a new execution result when there are frontier effects but no Memory write:

```text
COMPLETED_WITH_INVESTIGATIONS
```

If both occur, retain:

```text
COMPLETED_WITH_WRITES
```

and include both the Memory receipt and investigation receipt.

Extend trigger accounting with:

```text
contributed_to_investigation
```

This lets evaluation distinguish:

- ignored routine Evidence;
- Evidence that changed Memory;
- Evidence that kept a question alive;
- Evidence that opened a question;
- Evidence explicitly judged irrelevant.

## 11. Prompt changes

Bump the Semantic Loop prompt to v8.

The prompt should present one ordered policy:

1. Explain new Evidence using current Memory.
2. If it durably changes understanding, update Memory.
3. If it exposes a material unanswered question, investigate it.
4. If the answer can be obtained now, use Search before opening a question.
5. If it is routine and unlikely to matter later, do nothing.
6. Prefer one well-scoped question over several speculative ones.
7. Seek evidence that could disconfirm the suspected pattern.

Recommended wording:

> Open an investigation only when the unresolved question is material, future Evidence could plausibly answer it, and the answer would change durable company understanding. Do not open investigations merely because the Evidence is new, detailed, unusual, or potentially interesting.

This is the main defense against replacing Proposition explosion with question explosion.

## 12. Fix the prerequisite grounding defect first

The frontier should not be used to hide the run's pronoun-grounding failure.

Before activating investigations, fix the demonstrated case where a valid multi-Evidence synthesis was rejected because "it" or "its" was treated as an unknown Object.

The bounded fix should:

- permit a pronoun only when it has one unambiguous antecedent among already grounded issued Objects;
- fail closed when multiple antecedents are plausible;
- preserve the Person identity firewall;
- preserve the opaque-handle boundary;
- add a regression using the exact six-action response shape from the run;
- prove that the accepted response remains compressed instead of repairing into 19 one-signal memories.

This is phase zero because otherwise investigation evaluation would be contaminated by a known admission defect.

## 13. Transaction and replay behavior

Reuse the existing semantic-run journal.

Recommended application order:

1. Validate all Memory and investigation effects.
2. Apply canonical Memory through the existing idempotent writer.
3. Apply all investigation effects in one database transaction.
4. Mark the semantic run terminal.

If Memory commits but the investigation transaction fails:

- Leave the semantic run nonterminal.
- Replay the saved `response_json`.
- Reapply Memory idempotently.
- Retry the investigation transaction.
- Do not call the model again.

Idempotency keys:

```text
tenant_id
semantic_run_id
effect_ordinal
```

The existing attempt journal already preserves the model response, so this does not require a new event-log system.

## 14. Integration points

### New files

- `migrations/semantic_runs/004_investigations.sql`
- `src/fyralis/semantic_loop/investigations.py`
- `tests/semantic_loop/test_investigations.py`
- `tests/workflows/test_investigation_frontier.py`

### Focused modifications

- `migrations/manifest.json` — register migration.
- `src/fyralis/semantic_loop/types.py` — investigation contracts, context, configuration, outcome.
- `src/fyralis/semantic_loop/tools.py` — `investigate`.
- `src/fyralis/semantic_loop/runtime.py` — validation, application, replay integration.
- `src/fyralis/semantic_loop/prompts.py` — prompt v9, after the stabilization prompt v8.
- `src/fyralis/semantic_loop/payload.py` — canonical serialized contract.
- `src/fyralis/semantic_loop/postgres.py` — journal request/response persistence if needed.
- `src/fyralis/providers/codex_cli.py` — provider contract wording.
- `src/fyralis/workflows/ingest.py` — activate questions before semantic execution.
- `src/fyralis/app/compose.py` — construct one PostgreSQL store.
- `src/fyralis/evaluation/companyyear_bundle.py` — portable export, table counts, and analysis telemetry.
- `architecture/public_api_snapshot.json` — regenerated only after contracts stabilize.

Avoid changing canonical Memory migrations or retrieval algebra.

## 15. Implementation sequence

### Phase 0 — Repair pronoun grounding

Deliver:

- Exact regression for the rejected synthesis.
- Minimal unambiguous-pronoun grounding.
- Admission and workflow tests.
- No frontier code yet.

Exit condition:

- The original compressed response is admitted.
- Ambiguous pronouns still fail closed.
- No hidden canonical ID leaks into repair prompts.

### Phase 1 — Durable investigation store

Deliver:

- Migration and manifest update.
- Store open, exact deduplication, keep, close, expire.
- Access derivation.
- Idempotent effect application.
- Store-level tests.

Exit condition:

- Replaying identical effects produces identical state.
- Differing-access investigations never merge.
- Tenant boundaries are enforced.
- No canonical Memory tables are touched.

### Phase 2 — Activation

Deliver:

- Object-overlap lane.
- Lexical-overlap lane.
- Deterministic ranking and cap.
- Lazy expiry.
- Opaque run-local handles.
- Assimilation workflow integration.

Exit condition:

- Relevant future Evidence activates a question.
- Unrelated Evidence does not.
- Hidden questions remain invisible.
- Candidate ordering is stable under reversed database/input order.
- Activation uses indexes and performs no full table scan at scale.

### Phase 3 — Model and admission contract

Deliver:

- `investigate`.
- Activated investigation decisions.
- Finalization validation.
- Identity grounding for question language.
- Prompt v8.
- Provider compact schema.

Exit condition:

- The model can create Memory and investigations in one response.
- Every activated question is accounted for exactly once.
- Investigations cannot enter canonical authority fields.
- Question and reconciliation modes cannot open investigations.

### Phase 4 — Replay and portability

Deliver:

- Investigation receipts in outcomes.
- Journal recovery proof.
- CompanyYear database dump/export support.
- Analysis counters.
- Runtime/configuration version receipts.

Exit condition:

- Simulated failure after Memory commit retries without another model call.
- No duplicate Memory or investigation effects.
- PostgreSQL dump and portable state agree.

### Phase 5 — Provider-free semantic evaluation

Create deterministic scenarios for:

1. Routine observation that never matters.
2. Routine observations that later form a durable pattern.
3. Investigation that remains open.
4. Investigation that is contradicted and rejected.
5. Investigation resolved through multi-Evidence synthesis.
6. Cross-domain pattern involving several unrelated Object types.
7. Private investigation invisible to a public principal.
8. Duplicate-question pressure.
9. Backlog cap and lazy expiry.
10. Search that finds insufficient evidence and keeps the question open.

Exit condition:

- Canonical Propositions are created only when Evidence supports them.
- The system retains material unresolved questions.
- Routine Proposition creation stays bounded.
- Question creation also stays bounded.
- The long-range pattern case is learned without a historical rescan.

### Phase 6 — Fixed 1,000-signal canary

Only after all provider-free gates pass, run the previously agreed 1,000-signal cap with a real model.

No real-model call should happen without explicit authorization at that point.

## 16. Evaluation metrics

Add these counters to the CompanyYear analysis:

```text
investigations_opened
investigations_deduplicated
investigations_activated
investigations_kept_open
investigations_resolved
investigations_rejected
investigations_expired
open_investigation_backlog
investigation_activation_by_object
investigation_activation_by_lexical
evidence_contributed_to_investigation
searches_from_activated_investigations
memory_actions_from_activated_investigations
multi_evidence_propositions_from_investigations
routine_propositions
routine_no_change
routine_investigation_opened
```

Quality measures should include:

- Proposition compression ratio.
- Evidence per new Proposition.
- Evidence per updated Proposition.
- Multi-Evidence synthesis rate.
- Investigation-to-Proposition conversion rate.
- Median Evidence distance from question opening to resolution.
- False activation rate.
- Duplicate-question rate.
- Expiration rate.
- Prompt size attributable to investigations.
- Physical model-call increase.
- Search-call increase.
- Access violations: required zero.
- Canonical unsupported-write rate: required zero.

The primary evaluation question is not "How many questions did it open?"

It is:

> Did the frontier reduce both premature forgetting and premature Proposition creation while improving later multi-Evidence understanding?

## 17. Proof scenarios mapped to invariants

| Scenario | Required proof |
|---|---|
| One routine status log | No Proposition and no investigation |
| Several weak related observations | One investigation, no premature Proposition |
| Later corroborating Evidence | Existing investigation activates |
| Enough independent support | Normal multi-Evidence Proposition |
| Contrary Evidence | Keep open or reject; no forced synthesis |
| Exact repeated question | Idempotent no-op |
| Similar but not identical question | Separate in v1; counted for evaluation |
| Private seed Evidence | Private investigation |
| Hidden investigation match | Not exposed |
| Investigation wording mentions Person | Existing identity firewall enforced |
| Investigation resolves | Canonical write still cites Evidence |
| Crash after Memory commit | Replay without model call or duplicate |
| Old open question receives no evidence | Lazy expiry |
| Question flood attempt | Per-run and per-tenant caps enforced |
| Question appears in Search | Impossible; not a retrieval domain |
| Investigation used as Proposition basis | Admission failure |

## 18. Versioning and documentation

Version changes:

```text
semantic prompt: v7 → v8
semantic protocol: compact-search-v2 → compact-search-v3
investigation frontier: investigation-frontier-v1
retrieval program: unchanged
```

After implementation:

- Append the accepted architecture decision to `docs/learnings/decisions.md`.
- Record the implementation and proof boundary in `docs/learnings/journey.md`.
- Add reusable findings to `docs/learnings/learnings.md`.
- Record fuzzy deduplication, embedding activation, UI, and background scheduling as explicit deferrals in `docs/learnings/todo.md`.
- Preserve the original failed run and its receipts unchanged.

## 19. Final acceptance criteria

The first version is complete only if all of these hold:

1. A routine signal can result in:
   - no action;
   - a Memory update;
   - or a durable open investigation.

2. Investigations are:
   - durable;
   - access-controlled;
   - bounded;
   - replayable;
   - noncanonical;
   - activated only by relevant future Evidence.

3. Investigations can never:
   - support a Proposition;
   - replace or retire Memory;
   - bypass identity grounding;
   - expose hidden Evidence;
   - be returned as factual answers.

4. A future multi-Evidence pattern can become a Proposition through the existing Memory path.

5. The provider-free suite proves the complete lifecycle before any live-model claim.

6. The live proof remains capped at exactly 1,000 signals.

The core implementation should remain roughly one migration, one store module, one new tool operation, two activation lanes, and focused extensions to the existing Semantic Loop. Anything materially larger should require new evidence that this design is insufficient.
