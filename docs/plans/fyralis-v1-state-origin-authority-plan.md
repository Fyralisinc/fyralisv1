# Fyralis v1 State-origin authority plan

Current-branch notice (2026-09-02): the origin contract below is superseded by
`fyralis-v1-material-claim-admission-plan.md`. Preserve this plan and the original receipts as
history. Its old assay requires its pinned runtime; current CLI execution is explicitly retired.

- Status: implemented; focused provider-free checks passed (no heavy tests or live calls)
- Saved: 2026-09-01
- Implementation base: clean tracked commit
  `440e20168bd781f896d2ee6942f2739309ffbe0f`
- Previous State contract: State-only prompt v43, protocol v30, signal catalog v2
- Implemented contract: State-only prompt v44/protocol v31, general Semantic v41/v18, catalog v3
- Scope: normal Object-local State `ADD` authority only
- Proof boundary: sections 1-19 preserve the implementation design; section 20 records implemented
  bytes and focused checks. Full-suite, live-model, deployment and production proof remain absent.

## 1. Why this work exists

Implementation authorization: the user approved this plan with parallel development, simple reuse
of existing components and no heavy tests. That restriction overrides the full-suite step below
for this execution. Full-suite and live qualification remain separate, unrun gates. The shared
general Semantic ADD schema also changes, so its prompt/protocol must advance to v41/v18 alongside
State-only v44/v31; no old-schema compatibility lane is introduced.

The stopped direct-live 1,000-signal lane on commit
`727efaf9eac9931dca724cc998ba9c3fab0f9e6c` completed 25 exact width-20 batches through signal 500
and restarted cleanly at 500. Its mechanics passed, but semantic review found State pollution in
batches 24 and 25, covering signals 461-500.

Before the failure, the run had 17 active State lineages: eight Project release-readiness entries,
eight rollback-owner entries and one valid learned Vendor belief. Batch 24 created sixteen generic
`project_status` lineages from routine source-local reports. Batch 25 created seven more and revised
eight of the new lineages by accumulating labels such as `in review`, `needs follow-up`, `watching`
and `complete`. Active State grew from 17 to 40 lineages.

The model did not fabricate the underlying reports. It attributed or qualified them correctly. The
error was promoting routine, source-local descriptions into durable company State. Once the first
`project_status` lineage existed, later routine reports appeared relevant to it and extended it.
Scientific Learning then opened five pollution-driven Investigations. It wrote no polluted learned
belief, but it could not repair upstream State.

The run was operator-stopped during batch 501-520. Its immutable evidence remains at:

`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state42-scale-1000-artifacts/727efaf9/runs/live-20260901T232310Z`

The self-digesting operator-stop receipt has digest
`2fba1cfc8fd2b7898b3eaee983349514da018a3b7f68730700b25941e466c8e3`.
The stopped database must not be resumed for qualification.

## 2. Current narrow guard and its limitation

State-only v43 added a lexical ADD guard. A new dimension must contain at least one non-generic word
that also appears in its basis Evidence. This blocks the demonstrated `project_status` catch-all and
has focused provider-free proof. A user-stopped partial live v43 run completed only its first
width-20 batch; it did not reach the original signals 461-500 failure boundary.

The lexical guard is a useful emergency circuit breaker, not the desired final authority:

- synonymous meaning without shared words can be rejected;
- exact word overlap can pass even when a report is source-local noise;
- a legitimate governing Project-status signal may deserve a generic status question;
- the real distinction is whether the Evidence can originate company State, not whether the label
  uses particular vocabulary.

## 3. Decision

Do not create a second question-admission subsystem or another LLM call.

Extend the existing governed signal catalog and existing trusted State admission instead:

```text
Evidence + current State
        |
        v
one existing Assimilation call
        |
        v
ADD / REVISE / SUPPORT / CLOSE / KEEP / Investigation / no-change
        |
        v
existing trusted admission and existing localized repair
```

Creating a new dimension remains part of Assimilation, but `ADD` becomes a privileged operation.
Every `ADD` must declare how its exact basis Evidence is allowed to originate State. Trusted code
checks that declaration against the existing exact signal-type catalog.

No new service, model, queue, table, ontology, background job or normal-path call is introduced.

## 4. Core semantic contract

Add exactly two State-origin modes:

```python
class StateOriginMode(StrEnum):
    NATIVE_FACT = "native_fact"
    EXPLICIT_ACT = "explicit_act"
```

### `native_fact`

The event itself establishes a fact within the exact signal definition's scope.

Examples include a documented architecture decision, a governing approval record, a feature-flag
audit action or a named monitored condition. The mode does not authorize claims broader than the
visible event and existing epistemic ceiling.

### `explicit_act`

The communication itself performs or records an identifiable decision, commitment, approval,
assignment or withdrawal.

For example, `We commit to Friday` may establish that the named party made that commitment. It does
not establish that Friday delivery will occur. `I think the Project is blocked` is an opinion, not
an institutional act.

### No declared capability

A signal type with no State-origin capability cannot originate a new dimension. It may still:

- revise, support or close an existing State question when current authority permits;
- open or advance an Investigation;
- remain canonical searchable Evidence;
- produce no State change.

## 5. Catalog extension

Modify:

- `src/fyralis/evidence/signal_types.py`
- `src/fyralis/evidence/signal_types.md`
- `src/fyralis/evidence/__init__.py`

Extend `SignalTypeDefinition` with an ordered, unique tuple:

```python
state_origins: tuple[StateOriginMode, ...] = ()
```

Reuse the current strict Markdown parser. Do not add YAML or another catalog format. The metadata
syntax should be:

```text
State-Origin: `native_fact`
```

or:

```text
State-Origin: `explicit_act`
```

The line may repeat only when one exact signal projection genuinely permits both modes. Duplicate
or unknown values fail catalog parsing. A missing line means an empty tuple and therefore no ADD
authority.

Bump `Catalog-Version` from `signal-types-v2` to `signal-types-v3`.

Review the current 48 exact signal definitions individually. Do not infer authority from a source
brand. Annotate only the exact content projections whose current definitions justify origination.
Routine descriptions, comments, task notes, build messages, CRM descriptions and source-local
workflow labels should remain default-deny unless their exact contract provides a concrete reason
otherwise.

Do not add source-specific conditionals in admission. The catalog is the only signal-origin policy
surface.

## 6. Model-facing ADD contract

Modify `src/fyralis/semantic_loop/tools.py`:

```python
class StateEntryAdd(Contract):
    origin: StateOriginMode
    lifecycle: ObjectLocalStateLifecycle
    epistemic_form: StateEntryEpistemicForm
    dimension: str
    statement: str
    basis_evidence_handles: tuple[RunHandle, ...]
```

`origin` is required and has no permissive default.

Example:

```json
{
  "origin": "explicit_act",
  "dimension": "delivery commitment",
  "statement": "Sales committed to Friday delivery.",
  "epistemic_form": "attributed_report",
  "basis_evidence_handles": ["evidence-handle"]
}
```

Adding a required field changes the model-facing tool schema. Advance:

- `STATE_ONLY_PROMPT_VERSION`: v43 to v44;
- `STATE_ONLY_PROTOCOL_VERSION`: v30 to v31;
- signal catalog: v2 to v3.

Scientific Learning remains v10/prompt v12. No State or Learning database migration is required.

## 7. Carry the catalog capability through existing requests

Modify:

- `src/fyralis/semantic_loop/types.py`
- `src/fyralis/semantic_loop/runtime.py`
- `src/fyralis/providers/codex_cli.py`

Extend the existing `SemanticSignalType` projection:

```python
class SemanticSignalType(Contract):
    signal_type: str
    description: str
    epistemic_ceiling: Literal["attributed_report", "governing_fact"]
    state_origins: tuple[StateOriginMode, ...]
```

Project this value from the same governed catalog already used for epistemic ceilings. Render it
once per used signal type, alongside the existing description and ceiling.

The provider JSON schema for each ADD must require:

```json
"origin": {
  "type": "string",
  "enum": ["native_fact", "explicit_act"]
}
```

The provider parser copies the field into `StateEntryAdd`. Do not add a second response type or an
adapter-only compatibility value.

## 8. Trusted admission

Modify `src/fyralis/semantic_loop/admission.py`.

For every `StateEntryAdd`, before persistence:

1. Resolve every basis Evidence item's exact `native_signal_type` attribute.
2. Fail closed if any basis Evidence lacks a signal type or uses an unknown type.
3. Load every exact signal definition.
4. Require every basis signal type to permit the declared origin.
5. Continue through all existing Object binding, language grounding, time/currentness, epistemic
   ceiling, source-independence and duplicate-dimension checks.

Use every establishing basis item, not merely one:

```python
for evidence in basis:
    signal_type = require_native_signal_type(evidence)
    if addition.origin not in signal_type_state_origins(signal_type):
        raise GroundingAdmissionError(
            "object_state_add_origin_not_authorized"
        )
```

This prevents one allowed record from smuggling unauthorized routine reports into a new State
entry's establishing support.

The origin check does not replace existing epistemic form. A communication that permits
`explicit_act` still remains limited by its signal ceiling, attribution and visible source scope.

## 9. Replace, do not layer, the ADD lexical authority

The State-origin rule supersedes `validate_add_basis_establishes_dimension` as ADD correctness.
After focused origin tests pass:

- remove the ADD call to that lexical validator;
- retire `object_state_add_basis_does_not_establish_dimension`;
- retire the ADD-specific lexical repair wording and runtime selector;
- replace the lexical ADD tests with origin-authority tests.

Preserve the v42 lexical question-address check for `REVISE`. It repaired a separate demonstrated
wrong-question revision defect and is outside this change.

Do not leave both ADD rules as permanent independent authorities. The final active ADD boundary is
signal-origin authority.

## 10. Localized repair

Reuse the existing repair turn in `src/fyralis/semantic_loop/runtime.py` and the existing repair
instruction router in `src/fyralis/semantic_loop/prompts.py`.

Use one stable diagnostic:

```text
object_state_add_origin_not_authorized
```

For this exact diagnostic, repair may:

- remove the unauthorized ADD; or
- change only `origin` when the same basis signal definitions permit another origin.

Freeze:

- call slot and Object;
- dimension, statement, lifecycle and epistemic form;
- basis Evidence handles;
- all REVISE, CLOSE, SUPPORT and KEEP operations;
- every valid sibling call.

Do not let origin repair rewrite the proposed belief or convert routine status into a different
dimension. Normal admission rechecks the recombined complete turn before the existing atomic write.

Do not add speculative empty-call recovery. If a pure cold-start ADD call cannot be safely repaired
without becoming empty, let the batch fail closed. Add a specialized no-change compilation only if
a real focused or live failure proves it necessary.

Valid responses add no provider call. Only invalid responses use the already-existing localized
repair path.

## 11. Reconciliation and other active ADD producers

The current active source producers of `StateEntryAdd` are limited:

- live provider parsing;
- belief-reconciliation compilation;
- CompanyYear's deterministic/provider-free semantic model.

Update each directly. Do not add a permissive factory or compatibility default to avoid touching
fixtures.

For `src/fyralis/semantic_loop/belief_reconciliation.py`:

- add `state_origins` to `ReconciliationSignalType`;
- add `origin: StateOriginMode | None` to `ReconciledBelief`;
- require origin for a new belief;
- forbid origin on an existing belief;
- compile the declared origin into `StateEntryAdd`;
- leave existing REVISE/SUPPORT/CLOSE behavior unchanged.

Do not infer origin from the existing `admission_path`; it describes a different semantic decision.

Update the deterministic CompanyYear producer with explicit origin values consistent with its
scripted Evidence contracts. Historical artifacts remain immutable.

## 12. Prompt v44

Make one narrow prompt change:

```text
ADD creates a new durable State question and therefore requires origin.

Use native_fact only when the cited event itself establishes the statement
within its signal definition.

Use explicit_act only when the communication itself performs or records a
decision, commitment, approval, assignment or withdrawal. Store the act
itself, not an unsupported prediction, opinion or asserted future outcome.

If Evidence cannot originate State, apply it to an existing question when
appropriate, open an Investigation for a consequential uncertainty, or leave
it as Evidence. Do not create a dimension merely because a record mentions an
Object or uses status language.
```

Do not duplicate the catalog in the prompt. The structured used-signal definitions remain the
model's authority context.

## 13. Runtime proof surface

The full-system runtime digest currently omits some files this change activates. Add these exact
paths to the frozen runtime path inventory in `scripts/run_full_system_e2e_100.py`:

- `src/fyralis/evidence/signal_types.py`
- `src/fyralis/evidence/signal_types.md`
- `src/fyralis/semantic_loop/tools.py`
- `src/fyralis/semantic_loop/belief_reconciliation.py`

The scale and pilot wrappers already extend this base tuple and should inherit the additions. Do not
create separate path lists.

Do not introduce a new receipt schema. The semantic response log records the declared origin; the
State effect retains exact basis Evidence; the catalog and all active contract files are bound by
the runtime digest.

## 14. Validation plan

No validation or provider call is authorized by this document. When separately authorized, run the
smallest focused checks first.

### Catalog/parser

Prove:

- missing State-Origin defaults to empty;
- recognized values parse;
- duplicate and unknown values fail closed;
- origins are deterministic, unique and ordered;
- all 48 current native projections remain covered;
- catalog version is v3.

### Provider contract

Prove:

- ADD origin is required;
- its only values are `native_fact` and `explicit_act`;
- used signal definitions expose `state_origins`;
- parsing preserves origin;
- REVISE schema is unchanged.

### Trusted admission

Use four decisive paired cases:

1. Governing event without lexical overlap:

   ```text
   Evidence: Approved to ship.
   origin: native_fact
   dimension: release readiness
   expected: accepted
   ```

2. Exact words without authority:

   ```text
   Routine record: release readiness status blocked
   origin: native_fact
   expected: rejected
   ```

3. Explicit act:

   ```text
   We commit to Friday.
   origin: explicit_act
   expected: attributed commitment State
   ```

4. Opinion:

   ```text
   I think it is blocked.
   expected: existing-State qualification, Investigation or no-change;
             never a new governing status dimension
   ```

The fourth case remains partly model-semantic. Do not build a deterministic NLP verifier merely to
force it.

### Localized repair

Prove:

- unauthorized ADD removal preserves valid siblings;
- a permitted origin correction changes only origin;
- Evidence, Object, statement, dimension and operation topology cannot drift;
- the complete recombined turn still admits and commits atomically.

### One database-backed integration

Use one width-20 outer batch containing:

- one authorized new fact;
- one routine unauthorized status ADD;
- existing valid KEEP/REVISE siblings.

Require one outer atomic batch, no unauthorized State effect, preserved valid effects and no new
normal-path model call.

Because `SignalTypeDefinition`, `SemanticSignalType`, `ReconciliationSignalType`, `StateEntryAdd`
and the provider schema are shared contracts, run the complete repository suite exactly once after
focused checks and final executable bytes. Do not repeat it after documentation-only closeout.

## 15. Qualification after implementation

Live execution requires separate user authorization.

When authorized:

1. Run one small paired live assay for synonym, exact-word/no-authority, explicit-act and opinion
   behavior.
2. Start one fresh scale run from signal one. Never resume the polluted or partial databases.
3. Inspect the original signals 441-500 boundary before continuing.
4. Continue to 1,000 only when:
   - no generic operational dimensions appear;
   - release-readiness and rollback-owner State remain intact;
   - no pollution-driven Learning Investigations appear;
   - prompt and call caps remain healthy;
   - restart at 500 adds zero replay calls.

Do not run repeated live assays or another full scale lane unless a concrete failure justifies it.

## 16. Known limitation and fail-closed response

State-origin capability constrains signal types, but broad communication types still require the LLM
to distinguish an explicit act from an opinion. A deliberately wrong model declaration can remain
semantically wrong even when it is structurally permitted.

Do not solve that limitation with another LLM verifier, regex act classifier or global speech-act
ontology. Qualify the narrow prompt and contract with the paired cases. If broad `explicit_act`
signals repeatedly self-authorize opinions, remove that capability from those signal definitions
and leave such communications as Evidence or Investigations until an upstream typed-act event is
actually justified.

This plan also does not change REVISE authority. Existing v42 question-address and epistemic checks
remain the current boundary. Extend origin/scope authority to revisions only if a new preserved run
shows a routine signal corrupting an already-existing governing question.

## 17. Lifecycle accounting

### Add

- `StateOriginMode`;
- signal-catalog State-origin metadata;
- required `StateEntryAdd.origin`;
- request/provider origin projection;
- trusted origin compatibility admission;
- prompt v44, protocol v31 and catalog v3;
- focused catalog, provider, admission and repair cases.

### Modify

- governed signal catalog and loader;
- direct Semantic request projection;
- provider schema and parser;
- belief-reconciliation request/output/compiler;
- CompanyYear deterministic producer;
- localized ADD repair;
- runtime digest inventory;
- directly affected tests and lifecycle documentation.

### Supersede and retire

- ADD lexical-overlap correctness;
- `object_state_add_basis_does_not_establish_dimension`;
- its ADD-specific repair instruction and tests.

### Preserve

- v42 REVISE question-address guard;
- State database schema and bitemporal history;
- Evidence and Source Descriptor authority;
- Object grounding and exact handles;
- epistemic forms and source ceilings;
- State routing/catalog presentation optimization;
- batch atomicity, restart and replay contracts;
- Scientific Learning v10/prompt v12;
- migration history and every passed, failed and operator-stopped receipt.

### Deliberately do not build

- a new admission agent or normal-path provider call;
- a Question table, Question Object or immutable question field;
- a global ontology or predicate registry;
- embeddings or similarity as authority;
- source-brand runtime conditionals;
- a background queue or feature flag;
- a database migration;
- a compatibility dual path for signal catalog v2 and v3.

## 18. Documentation closeout

After executable proof, update only records with meaningful lifecycle changes:

- current position and a dated entry in `docs/learnings/journey.md`;
- the ADD follow-up under DEC-20260901-248 in `docs/learnings/decisions.md`, or a new decision only
  if the final contract materially differs;
- `docs/learnings/learnings.md` with the reusable distinction between epistemic strength and
  authority to originate a durable question;
- TODO-20260901-071 to record that ADD lexical authority was retired while structured stable-question
  identity remains deferred for future demonstrated need;
- the direct-State and Scientific Learning plans with exact proof boundaries and artifact paths.

Do not rewrite or delete the v42/v43 history. The failed and stopped runs are the evidence that
justifies this change.

## 19. Completion definition

Implementation is complete only when all of the following are true:

- one signal catalog v3 is active and fail-closed;
- every model-authored ADD declares one allowed origin;
- every basis Evidence signal type authorizes that origin;
- lexical overlap is no longer ADD correctness;
- no extra normal-path model call, service, table or migration exists;
- active reconciliation and deterministic producers use the same contract;
- focused checks pass; the complete suite remains explicitly deferred for this execution under the
  user's no-heavy-tests instruction (TODO-20260901-072);
- runtime receipts bind every active changed file;
- documentation records what was superseded and what remains deferred.

Live qualification is a later gate. It requires a fresh run from signal one and direct inspection of
the original 441-500 failure boundary.

## 20. Implementation closeout — 2026-09-01

### Checkout and scope

Implemented without committing in
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-automatic-learning-live-run`, branch
`codex/automatic-scientific-learning-live-run`, based on
`440e20168bd781f896d2ee6942f2739309ffbe0f`. The environment's separate `fyralisv1` checkout was not
the implementation target. Filesystem access was restored before work resumed. Existing untracked
run artifacts were preserved.

The shared runtime digest from `scripts/run_full_system_e2e_100.py::_runtime_digest` is
`1f1c42597a5b2c542f5941f9fb5a8fd6025c0428ac32d748644df019da021a7d`. It identifies the current working
bytes, not a committed or executed live receipt. Catalog loader/Markdown, ADD contract and
reconciliation compiler are now included in its path inventory; specialized runners retain their
own additional digest inputs. Recompute after any executable change.

### Added, changed, removed and preserved

- Added `StateOriginMode`, exact catalog permissions, required ADD origin, and focused origin
  admission/repair/CompanyYear/integration cases. Catalog v3 has 48 entries: 10 native-fact,
  seven explicit-act and 31 deny; no projection grants both modes.
- Changed direct request and reconciliation projections, model schema/parser, compiler, admission,
  prompts, localized repair and deterministic CompanyYear production. Every ADD basis must permit
  the declared mode. Existing epistemic/source ceilings, grounding and full-turn admission remain.
- Changed active evaluation declarations, script constructors, transport serializers and the
  generated `architecture/public_api_snapshot.json`. Unknown synthetic types project empty
  permissions; a constructor declaring an origin does not confer authority on its Evidence.
- Removed the v43 ADD lexical validator, its diagnostic and ADD-specific repair test file;
  `test_runtime_add_origin_repair_contract.py` replaces it. V42 REVISE lexical validation stays.
- Removed legacy summary-to-ADD pseudo-upgrades in retention, persistence and repair-drift readers.
  Old originless responses are now explicitly incompatible, not rewritten with invented origin or
  Evidence. Historical compiler replays preserve source digests and report incompatibility instead
  of claiming a current-contract score.
- Modified deterministic full-system relational controls to allow only exact explicit-act types,
  attributed to the document's recorded ownership assignment. Automatic/chronological controls
  skip unauthorized new native-fact ADDs; existing revision paths remain. Old fixture-dependent
  eight-episode/trajectory discovery counts are not requalified. The state-only normal canary uses
  genuine native monitoring/ADR fixtures and leaves a churn opinion in Evidence; old artifacts stay.
- Preserved State persistence schema/rows, migrations, historical receipts/gold, batch atomicity,
  Search and State routing, Source Descriptors, canonical composition selection, and Scientific
  Learning v10/prompt v12. No configuration switch, service, index, ontology, durable question
  table, queue, compatibility lane or additional normal-path model call was added.

Origin repair may remove an invalid ADD or alter only its origin. It cannot rewrite its statement,
dimension, lifecycle, epistemic form, Evidence, Object or call slot, nor alter authorized ADD
siblings or REVISE/CLOSE/SUPPORT/KEEP. The entire recombined response is admitted again before
writing. Review found that mixed errors or truncated diagnostic strings could escape this envelope;
the fix examines all issues before presentation truncation. Mixed origin/other errors stop with
`state_add_origin_repair_mixed_scope`; homogeneous origin errors retain exact call ordinals and one
stable diagnostic. No new retry strategy was introduced. An emptied ADD-only call still fails closed
because the existing contract has no empty update operation.

### Focused evidence

All commands used the target checkout and `uv run --no-sync`; providers were mocked/scripted.
Counts below describe separate targeted runs, not a deduplicated suite total.

- Catalog: 11 checks; provider/contracts/reconciler group: 109 checks.
- Evaluation consumer group: 60 lightweight checks and the selected normal-assimilation PostgreSQL
  integration. Native CompanyYear producer: 18 no-database cases.
- Scripted controls: 10 tiny unit cases in `tests/scripts/test_state_origin_script_controls.py`
  pass without databases, providers or materialization. They cover denied/unknown sources despite
  matching prose, permitted document-scoped explicit acts, permitted native events and preserved
  chronological REVISE behavior.
- Trusted admission: 16 selected PostgreSQL cases covering both origins, missing/unknown/routine
  types, mixed-basis order, explicit commitment, source ceilings and unchanged REVISE behavior.
- Final repair plus width-20 integration command: 17 checks passed:
  `uv run --no-sync pytest -q tests/semantic_loop/test_state_origin_integration.py tests/semantic_loop/test_runtime_add_origin_repair_contract.py`.
  The integration processes 20 trigger Evidence items with valid/denied ADDs and existing
  REVISE/KEEP. It proves one normal plus one scripted repair call, no pre-repair State write, valid
  sibling preservation, and one final atomic State effect. It is not production Retrieval or a
  live-model qualification.
- Root compatibility/consumer group: 35 checks covering the generated public contract snapshot,
  State capacity, repair-drift reader, historical compiler replay, restricted repair projection,
  historical citation revocation, unchanged State, and source-revision lineage.
- Six selected dimension-repair and scale-configuration tests passed; the 1,000-signal materializer
  was excluded. No preflight entrypoint was run.
- Ruff passed over all 65 changed/new Python files; touched source modules passed scoped mypy
  checks. AST scan found no direct `StateEntryAdd` constructor missing origin. Search of current
  source/scripts/tests/snapshot found no retired ADD lexical diagnostic. Diff formatting passed.

An initial snapshot-regeneration command lacked `PYTHONPATH=.:src`; rerunning with the correct
environment succeeded. Three historical replay tests initially failed because old ADDs have no
origin. The repair was explicit incompatibility reporting, not synthetic migration of receipts.
The final independent read-only review confirmed the mixed/truncated repair fix.

The original `operator-stop-receipt-v1.json` was read, not rewritten. Its self-digest recomputes to
`2fba1cfc8fd2b7898b3eaee983349514da018a3b7f68730700b25941e466c8e3`, matching the preserved value;
the whole-file SHA-256 is `4449843cccc72fb573acc6165cccc8014aa98aa4d420bcf96b041a36ae4534e7`.

### Remaining gates and limitations

Permission is deterministic; recognizing a real explicit act in broadly typed communication is
still model judgment. Native-fact permissions also do not replace semantic grounding and source
scope. No claim is made that live pollution, model latency or scale quality is fully solved.
Missing native metadata (including the current generic document-section importer) denies new ADD;
existing historical State remains readable. Legacy synthetic assays are not automatically valid
under this contract and must not receive fabricated capabilities to recover old scores.

Full-suite and live qualification are deferred under TODO-20260901-072. A later live gate needs
explicit provider authority, a frozen signal/call cap and fresh execution from signal one. Inspecting
the historical 441-500 pollution boundary requires separate authority if it exceeds that cap; do
not silently turn a requested 200-signal pilot into 1,000 signals. Do not resume the stopped database
or modify its preserved receipts. No deployment or production claim follows from this closeout.

Records updated: journey current position plus dated entry, DEC-20260901-249,
LRN-20260901-317, TODO-20260901-071 follow-up and TODO-20260901-072, and the direct-State and
Scientific Learning plan follow-ups. Structured stable-question identity remains deferred; no
temporary compatibility machinery needs later removal.

## 21. Authorized bounded live gate

The user approved committing implementation, one 20-signal live check, and a fresh 200-signal pilot
only if that check passes. Implementation is committed as `665a4712`. Add the evaluation-only
`scripts/run_state_origin_20_live.py`, reusing the existing SemanticLoop, database setup, Evidence
helpers, provider adapter, response recorder and immutable export/dump/receipt components. Change
no runtime, catalog, migration, configuration default or historical fixture/receipt. The small
assay uses 20 new triggers plus one zero-provider-call historical fixture establishing two entries.
It covers native approval, an explicit commitment, exact-word routine reporting, opinion, an
existing revision and an unchanged sibling. Expected outcomes are not supplied to the model.

Freeze the small assay at three physical Semantic calls, zero Search/Learning calls, medium
reasoning and a 480-second per-call timeout. It is a directly bound semantic assay, not a complete
production ingestion/Retrieval proof. Require all mechanical checks plus inspection of actual
statements before starting the pilot. No retry, repair implementation or scope expansion is
authorized automatically after failure.

The conditional pilot retains the existing 200-signal runner's width-20 batches, restart at 100,
50 Semantic/70 Learning call ceilings and one existing revision probe. Preserve the historical
operator preference for direct live execution (no new provider-free preflight); full-suite and
larger runs remain deferred. Use a fresh database and immutable run directory with clean committed
bytes. Retain failed results and do not rewrite legacy quality thresholds to turn a failure green.

## 22. Live result and read-only diagnosis

The authorized small assay passed in one 21.704-second call on `1ad8f6e5`, including native approval,
attributed commitment, routine/opinion abstention, existing revision/KEEP and zero-call replay.
The conditional pilot completed one width-20 batch in one 33.844-second call, then Learning discovery
in 10.085 seconds. Its first hypothesis request (one seed, four short trajectories, 10,443 prompt
characters) timed out after 480.035 seconds. No automatic retry or further batch ran.

The synchronous Learning checkpoint explains why subsequent ingestion waited. The external wait
is confirmed, but its internal cause is not: timeout handling drops stderr/stream diagnostics.
No runtime fix was authorized or implemented during the subsequent read-only investigation.
`docs/reports/state-origin-live-20260902.md` records the exact source/runtime and artifact digests,
retained databases, failed cursor, proof boundaries and recommended next diagnostic step.

## 23. Authorized timeout-observability repair

The user approved the recommended small diagnostic repair, not another live request. Add bounded
safe timeout metadata and timestamped CLI progress events; modify the existing process runner and
all three timeout-normalization branches. Wire a separate `provider-progress.jsonl` into the
full-system/pilot runner and the two directly used State canaries, and retain timeout metadata in
their existing failure records. Use documented `codex exec --json` event types without persisting
message/reasoning bodies or arbitrary stderr. Retire silent loss of available timeout diagnostics.

Preserve process-group termination, strict final-response-file validation, four-argument injected
test runners, exception messages/categories, historical receipts, State/learning semantics, model,
deadlines and call budgets. No migration, canonical schema, new service, background worker,
configuration flag, retry or asynchronous Learning path is introduced. Public API signature
snapshot may change for the optional diagnostic callback; regenerate and check only that snapshot.
Validate with small local subprocess fixtures, mocked provider stages and focused runner tests;
no broad suite or live call. Progress means emitted CLI events, not proof of first-token or backend
retry visibility. Unknown diagnostic text must remain redacted, not guessed into a diagnosis.

Implemented using the documented JSON event stream and the existing subprocess/JSONL helpers.
The default runner observes output at most one second after each sampling point, emits idle
heartbeats every 15 seconds, retains the last 32 sanitized events and writes at most 128 individual
CLI event rows per invocation plus heartbeats/start/terminal records. The fixed overall deadline
and TERM-then-KILL cleanup remain. Diagnostic persistence is bounded; subprocess `communicate`
still buffers raw streams in memory. No token/HTTP timing or complete backend retry accounting is
claimed. Unknown text and event payloads are deliberately omitted. Injected test runners retain
their four-argument contract and own telemetry rather than inheriting the default runner's sink.

Lifecycle closeout: modified `providers/codex_cli.py`, the full-system runner reused by the pilot,
both direct State canaries and focused provider/script tests. Added one diagnostic test module.
Retired timeout-output discard in the shared runner and all three exception-normalization paths.
Preserved default provider selection, other callers without an optional progress sink, custom
runner compatibility, exception categories, strict response-file admission and historical evidence.
The separate legacy shadow-Learning transport is not a caller of this shared runner and was not
modified. Global producer/consumer search found no remaining shared-runner consumer depending on
the old bare `subprocess.TimeoutExpired`; its direct reconciliation wrapper still propagates the
public provider exception. No canonical contract, migration, catalog, configuration default or
public-contract snapshot changed. No temporary compatibility flag or later runtime deletion needed.

Validation command (provider-free, no preflight):

```sh
PYTHONPATH=.:src uv run --no-sync pytest -o addopts='' -q \
  tests/providers/test_codex_cli_diagnostics.py tests/providers/test_codex_cli.py \
  tests/providers/test_codex_cli_learning_hypothesis_batch.py \
  tests/scripts/test_full_system_e2e_100_learning_batch_adapter.py \
  tests/scripts/test_full_system_e2e_100.py \
  -k 'not preflight_matches_current_runtime and not multisource_quality_review_is_digest_bound_and_uses_dynamic_counts'
```

Result: 62 passed, two deselected, 7.97 seconds. The quality-review case was first run and failed,
then reproduced separately on the untouched detached `1ad8f6e5` checkout. It remains a known gate
failure, not a passing test. The other exclusion is the frozen current-runtime preflight check;
no new preflight artifact was generated. Ruff, scoped provider mypy and public-contract snapshot
checks pass. Full/live gates stay with TODO-20260901-072. No LLM calls or commits were made for this
diagnostic repair. Journey, learnings, TODO and the run report were updated; `decisions.md` needs no
new architectural decision for this transport-only implementation.

## 24. Authorized one-invocation diagnostic replay

On 2026-09-02 the user approved freezing the diagnostic repair and one isolated replay of the
failed Learning hypothesis batch from `live-20260902T034044Z`. Preserve its exact rendered prompt,
typed request and generated schema; retain `gpt-5.6-sol`, medium reasoning and the 480-second
deadline. Freeze the application-level CLI invocation cap at one, with no application retry,
Search execution, canonical/database write, stopped-run resumption or 200-signal pilot. The CLI's
internal backend request count remains outside that cap's observability. Save the diagnostic
harness and input/output hashes in a new artifact directory. Reuse the shared provider, Learning
recorder and progress writer; add no production runtime component. Afterward inspect the result
and investigate the pre-existing quality-review test separately before any future pilot.

The adjacent quality-review failure is isolated to the mock receipt omitting the already-required
`automatic_learning_hypotheses_batched` invariant. The runtime producer and evaluator agree. Update
only that fixture, adding true/false/missing cases to prove the existing check remains fail-closed.
No evaluator, runtime, thresholds, schema, migration or historical receipt changes are needed;
the incomplete happy-path fixture is superseded. Validate only the three parametrized cases plus
the existing batching-adapter check and touched-file lint. Do not rerun a full suite or live call.

Result: diagnostic commit `19e9e0c4e06352b0fcf53b37994f465cdbd6378e` made exactly one replay
invocation and one recorder call, completing in 32.992 seconds. Its four-question Search response
passed typed and request-relative validation; Search and canonical admission were not exercised.
The prompt/schema/typed-request checks matched the historical bytes. No timeout or known retry
marker was observed, but the original timeout remains causally unresolved. All ten saved artifact
digests verify in `fyralis-state-origin-live-artifacts/hypothesis-replay-5wwuaV`; the original failed
receipt and database dump hashes are unchanged. The diagnostic harness is retained there with
its hash, not added as another production runtime or reusable subsystem.

Quality fixture closeout: three parametrized true/false/missing-invariant cases and the existing
batch-adapter test passed (four checks, 0.33 seconds); touched-file Ruff and diff checks pass. Only
`tests/scripts/test_full_system_e2e_100.py` executable test bytes changed after the frozen live
commit. No production source changed, so the previous 62 checks are not rerun. The inaccurate
happy-path fixture was replaced; no runtime path or artifact was deleted. Full-suite, fresh
preflight and completed-pilot qualification remain with TODO-20260901-072.

## 25. Authorized fresh diagnostic 200-signal pilot

On 2026-09-02 the user authorized one fresh pilot on committed `6a544a29`, with ten true width-20
batches, the existing restart check at 100 and revision probe, `gpt-5.6-sol`/medium, a 480-second
per-call deadline and 50 Semantic/70 Learning application-invocation caps. Normal Learning Search
and follow-up are in scope within those caps. Operator explicitly skips preflight; no heavy suite,
larger run, old-database resume, implementation change or automatic new pilot is authorized.

Use the clean detached checkout `/tmp/fyralis-pilot200-diagnostic-mTwUy4/checkout`, a fresh runner-
created database and new immutable `live-20260902T130708Z` artifacts under
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/6a544a29/pilot-200`.
The parent directory retains `authorization.md`. Preserve source bytes, prior failures and new
terminal evidence; do not rewrite quality expectations to turn a failing run green. This is a
synthetic corpus pilot, not production connector or general end-to-end qualification.

Result: failed at 20/200 with one completed State batch/four ADDs, one completed discovery and a
480-second hypothesis timeout. Three application calls, zero Search, no second batch, no restart
or revision probe. The parent waited on the external CLI; preserved startup/heartbeat/timeout
metadata does not distinguish the provider-internal cause. The failed database and dump are
retained, source bytes remain invariant and the detached checkout remains clean. The new report
`docs/reports/state-origin-pilot-200-20260902T130708Z.md` records exact hashes, in-flight durable
Learning state and unadjudicated State-quality flags. No retry, runtime repair or new test ran.
Only documentation changed; full and complete-live qualification remain with TODO-20260901-072.

## 26. Authorized bounded provider-boundary comparison

The user subsequently approved bounded redacted error capture and a three-call State/discovery/
hypothesis replay, with one isolated hypothesis control if needed. DEC-20260902-250 supersedes
section 23's marker-only treatment: preserve error/stderr excerpts up to 2,000 characters with
common credential redaction, but no raw streams, reasoning or agent/tool-output bodies. Add
correlation IDs, usage and local process state to existing diagnostic events. No semantic prompt,
schema, model, timeout, migration, configuration flag, recovery policy or application wiring changes.

The initial State turn was reconstructed read-only with its original persisted digest. Frozen
Learning prompts and all provider schemas were checked before dispatch. A harness reload failure
made zero calls and remains preserved; the exact-round-trip reload correction changed no runtime
contract. The three calls completed in 40.631, 15.933 and 28.835 seconds. The identical isolated
hypothesis completed in 33.276 seconds. Four live calls total; zero Search, admission or database
writes. Fifty-eight focused provider tests, Ruff, mypy and receipt digests pass; no broad suite ran.

This is not a full persistence/checkpoint replay. New model outputs did not change downstream
inputs. The startup error item was a feature warning; a shared-cache writer-version mismatch was
also observed on successful calls. The historical timeout remains causally unresolved. Preserve
the artifacts at `fyralis-state-origin-live-artifacts/timeout-boundary-wo7hdr`; do not infer extra
live authority or resume a retained failed pilot. Detailed evidence and limits are in
`docs/reports/hypothesis-timeout-boundary-20260902.md`.

## 27. Authorized real first-checkpoint diagnostic

The user approved one instrumented real width-20 checkpoint after the frozen replay comparison.
Use the existing CompanyYear production-path composition and the same first twenty native records
as the latest failed pilot, with a fresh database, natural State/discovery outputs and normal
Learning Search/follow-up. Stop at ordinal 20; no restart, revision probe, second batch, preflight,
heavy suite, old-database resume or automatic rerun. Preserve `gpt-5.6-sol`/medium and the 480-second
deadline. Bound physical calls to eight total, at most four Semantic and four Learning calls.

Retain the diagnostic-only provider patch already proven in section 26; no new runtime repair,
schema/configuration change, CLI upgrade or cache cleanup is part of this execution. The cap is
enforced in the shared runner and existing model adapters. Save every prompt, schema, call-start,
raw final response, progress stream, database dump and portable export, including on failure.
Process/network sampling and read-only PostgreSQL inspection may observe the in-flight call;
they must not create another provider request or mutate retained data.

Execution `live-checkpoint20-20260902T142154Z`, database `fyralis_checkpoint20_284cff6b0306`,
artifacts `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/checkpoint20-ujrHlL`.
The native/signal inputs were checked byte-for-byte after decompression against the previous
pilot. This diagnostic is not completed-pilot, production-connector or broad semantic-quality proof.

Result: the first hypothesis again timed out at 480.019 seconds after successful State and
discovery (33.186/15.960 seconds). Three calls, 20 Evidence, four observed ADDs, cursor 21 and zero
Search; no second batch or retry. In-flight OS/DB observations found no database session wait,
continuing encrypted traffic and no final response. The root cause remains unresolved. Fresh
request/schema behavior versus previously submitted replay bytes is still a comparison confound.
Raw receipt, exact inputs, process sample, read-only verifier, dump and portable export are
preserved and their hashes verified. No runtime/test bytes changed or heavy tests ran. See
`docs/reports/hypothesis-real-checkpoint20-20260902.md`; existing recovery/qualification TODOs stay
open. No remaining call budget from this completed diagnostic authorizes another experiment.

## 28. Authorized static hypothesis schema and bounded comparison

The user approved the narrowed reviewer response: stabilize hypothesis schemas using existing
opaque IDs, preserve scientific meaning and trusted authority, and investigate before broader
repairs. OpenAI Docs is used for supported schema structure, not as proof of a cold-cache cause.

Lifecycle before implementation:

- Modify only the shared CLI provider's single/batched hypothesis schema builders and response
  validation, plus directly affected provider tests. Use fixed global bounds and existing IDs.
- Add one private shared reference validator before returning provider responses. Reuse existing
  typed decision validation and exact ordered batch accounting; explicitly check terminal
  trajectory coverage, issued owners/focus Objects and issued synthesized targets.
- Supersede request-specific ID enums, per-request array bounds and per-seed/decision duplication
  in hypothesis schemas. Preserve the old source only inside the immutable comparison artifact;
  no production feature flag or dual schema path remains.
- Preserve prompts, request/response fields, model/effort/deadline, transport/diagnostics, discovery
  and State schemas, scheduling, frozen context, admission, migrations and historical artifacts.
  No slot mapping, public API, canonical contract, config, worker, retry or recovery change.
- Add a one-off comparison harness/report and update the relevant learning records. Focused provider
  checks plus the small existing seed-batch integration check are sufficient for this gate; no
  full suite, preflight, 200/1,000-signal execution or production claim.

Freeze live authority at four application invocations: two fresh seed-ID variants of the latest
failed request, each submitted once with the preserved dynamic schema and once with the static
schema, randomized within each pair. Paired prompt bytes must match; the static schema must be
identical across pairs and each dynamic schema must have a previously unsubmitted hash within
this recorded experiment. Preserve all other request content, gpt-5.6-sol/medium and 480 seconds.
No Search, admission, database write or automatic retry. Record first-use locally without claiming
knowledge of the backend cache. This contrasts representations, not a proven compilation mechanism.
Stop on an unexpected harness failure; retain ordinary provider timeout/invalid results and proceed
only through the frozen comparison schedule. No additional live call follows automatically.

Recovery remains separate under TODO-20260901-066; workers, asynchronous Learning and transport
replacement are not part of this patch. The previous frozen reports remain historical evidence.

Result: all four calls completed with typed Search decisions. Fresh dynamic: 23.504/38.297 seconds;
static: 29.226/25.257 seconds. Static schema is 3,858 bytes versus 16,100 for each dynamic control.
The randomized schedule happened to put dynamic first in both pairs, so order was not
counterbalanced. Only seed IDs changed; unknown backend cache behavior remains a limitation.
Both static raw outputs included assessments discarded by the existing Search normalizer; no
Search action or admission followed. All 40 artifact hashes verify and provider bytes stayed
unchanged. 83 focused checks plus scoped static checks pass; no broad suite or new live workflow.
The experiment is complete, not a timeout repair proof. See
`docs/reports/hypothesis-static-schema-comparison-20260902.md` and DEC-20260902-251.

## 29. Authorized static-schema real width-20 checkpoint

The user approved one fresh real checkpoint following the isolated comparison. Use the current
static-schema provider, natural State/discovery outputs and normal Search/finalization, the same
first twenty native records, a new database, gpt-5.6-sol/medium and a 480-second per-call deadline.
The shared runner enforces eight total application invocations; each existing adapter has an
eight-call ceiling within that shared budget. Stop after ordinal 20, with no automatic retry,
second batch, retained-database resume, preflight or heavy tests.

Lifecycle: add a uniquely named harness/artifact bundle and outcome report; update relevant
qualification records. Reuse the earlier checkpoint harness, correcting its post-success query
to count real batch members instead of the nonexistent member_count column. Preserve previous
harnesses, failed receipts and databases. No runtime, contract, schema, migration, provider,
transport, configuration-default, test, scheduling or recovery implementation changes; no
superseded runtime path, new compatibility path or deletion. Database writes occur only in the
fresh checkpoint database. Capture calls, diagnostics, dump/export and read-only verification.

Artifacts: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/static-checkpoint20-dIDKLW`.
This is a narrow integration gate, not a larger pilot or production qualification. Recovery stays
separate under TODO-20260901-066. A failure does not authorize an additional replay.

Result: `live-static-checkpoint20-20260902T153415Z` completed one width-20 batch and its real
Learning checkpoint using four calls in 123.055 seconds including preparation/preservation.
State/discovery completed in 36.491/14.134 seconds, and hypothesis calls in 22.214/23.200 seconds.
One Search returned eight Evidence observations with four counterexamples; terminal Learning
correctly rejected the proposed rule as falsified. Four observed ADDs, no synthesized writes or
Investigations, all recorded attempts complete. Database `fyralis_static20_bfd1254849e6`, dump,
export, receipt and read-only adjudications are preserved; all forty mapped artifact hashes and
source/runtime/provider invariance verify. No extra calls or tests followed. This proves one
Search-to-negative-terminal integration, not timeout causality, admission, recovery or scale.
See `docs/reports/hypothesis-static-checkpoint20-20260902.md`. The bounded gate is closed.

## 30. Caught Learning-call failure bookkeeping and fresh 200-signal pilot

The user authorized the narrow bookkeeping repair and the next fresh 200-signal run. For caught
provider/response errors, settle each dispatched hypothesis attempt, its run and its seed in one
transaction, then propagate the error without retry. Discovery uses its existing failed-batch
record. Preserve error category and timestamps, not raw exception text in the database; existing
call logs preserve diagnostics. Explicit requests for failed work must report failure, not retry
or silently appear missing. Do not classify acknowledgement/persistence failures or uncaught
process interruption as known provider failures.

Lifecycle before implementation:

- Modify only ScientificLearningLoop's discovery and single/batched hypothesis failure boundaries
  and failed-work reads. Reuse its existing batch mark/ack helpers for the single path.
- Add a private atomic failure helper and focused failure-path tests. Supersede silent caught-error
  exits and duplicated single-call mark/ack SQL; preserve normal Search, admission and replay.
- Reuse existing failed attempt/seed/batch statuses and error/timestamp columns. Runs use the
  existing completed lifecycle status with a failure terminal JSON receipt, not a scientific
  no-candidate success. This private failed-run receipt records failed_terminal, error code,
  identity, time and call/Search counts; failed seeds never parse it as a successful seed outcome.
- No new tables, migrations, public result type, provider schema, prompt, model, feature flag,
  transport, queue, scheduler or automatic retry. Scan all readers/writers of these statuses.
- Preserve historical failures/databases and existing dirty changes; do not rewrite old records.
  Hard-crash ambiguity, lost acknowledgement, concurrency ownership and admission crash windows
  remain under TODO-20260901-066. No temporary dual path or runtime cleanup flag is introduced.
- Update journey, decision, reusable learning, TODO and report with actual proof and limits.

Validation is only the directly affected failure/normal-path tests, scoped lint/type checks and
small PostgreSQL integration fixtures. No full suite or provider-free preflight. If those pass,
freeze one fresh pilot with the established 50 Semantic/70 Learning invocation caps (120 total),
ten width-20 batches, existing restart-at-100/revision/replay checks, gpt-5.6-sol/medium and
480-second per-call deadlines. Preserve immutable source/run identities and failed receipts.
Normal bounded Search and existing semantic correction are allowed; no new provider retry,
old-database resume, 1,000-signal expansion or second pilot is authorized. Stop on failure.

Result: implemented with 14 passing focused tests, scoped Ruff/mypy and no full suite/preflight.
The temporary-index snapshot `60e281a559b5e3ec55b232793261cd1f13775f64` ran from clean detached
checkout `/tmp/fyralis-pilot200-bookkeeping-vWMszw/checkout`, preserving the working branch/index.
Execution `live-20260902T154948Z` completed in 699.941 seconds with 14 Semantic/nine Learning calls,
zero failures, ten complete width-20 batches, restart/revision/zero-call replay and three real
Learning Searches. Both existing gates passed without threshold changes. Two seeds returned
no-candidate and one opened an Investigation; no synthesized belief was written. All fifteen
artifact hashes and source/runtime invariance verify. Retain the exact snapshot, database
`fyralis_full_e2e_100_321e5c093009` and bundle at
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/bookkeeping-pilot200-Yx7b5e`.
The run had no live failure, so caught-error proof remains focused fault injection. Historical
timeout causality and broader recovery remain unproven. This gate is closed; no further live run
or full test suite follows automatically. See the failure-bookkeeping pilot report.

## 31. Claim-fidelity repair and one bounded contrastive check

The user authorized the proposed narrow semantic repair after reviewing the successful pilot.
Interpret the source's exact claim before origin selection; never recast an ineligible description
as an assignment or designation to make ADD permissible. A bare ownership/coordination description
does not alone establish an act; an approved responsibility register can record a standing assignment
without a special verb. Proposals remain proposals. Keep every current source permission unchanged.

Lifecycle before implementation:

- Modify the shared State prompt, general prompt version/default and State-only prompt version.
  Replace overlapping origin guidance with meaning-first instruction and contrastive examples;
  retain the existing output shape, both protocol versions and all admission/repair rules.
- Update focused prompt tests and the generated public configuration-default snapshot. Composition
  roots already consume the shared constants; inspect both general and State-only consumers.
- Correct the evaluation-only relational control that currently fabricates assigned ownership from
  bare descriptions; require an explicitly approved assignment fixture for that scripted output.
  This is a fixture correction, not a runtime lexical act classifier or changed source permission.
- Reuse the existing width-20 State-origin assay, versioning it to v2. Replace some filler records
  with descriptions, a proposal, an explicit assignment and a standing assignment. Retain approval,
  commitment, existing-State update, noise, atomic admission and replay checks. Preserve old v1
  receipts and committed source; do not rewrite the latest pilot or force its old quality counts.
- No new production abstraction, model call, fields, tables, migrations, permissions, provider
  schema, retrieval path, Learning change, configuration flag, compatibility lane or retry.
- Existing dirty files and all historical source/run/database evidence are preserved. Earlier v40
  test expectations already stale before this repair are not silently rewritten as new proof.

Validation: focused prompt/control checks, public snapshot, small origin/repair integration and
scoped lint/type checks only. No full suite or pilot preflight. Then one fresh, frozen-byte v2 assay
using gpt-5.6-sol/medium, at most three LLM invocations including existing correction/repair, with
480-second deadlines. Exact Object binding, one twenty-trigger State call, no Search or Learning.
Review raw meaning in addition to the mechanical checks; preserve responses, inputs, DB dump,
export and a separate semantic adjudication. Stop on failure; no second assay or larger run.

This bounded check cannot prove general act recognition or restore the six excluded release
histories. Historical learned-basis admission, broad recovery and larger quality gates stay outside
this repair. Add implementation results and proof limits after the check completes.

Result: shared prompt v42/State-only v45, unchanged protocols v18/v31; general default and public
snapshot aligned. Fifty-seven focused tests passed in 2.08 seconds, Ruff and prompts/types mypy
passed. Only one new fixture-test catalog argument needed correction before that gate.

Temporary-index snapshot `41218c9fdaf72cbd58c8c3b8ac79b7f21861c803` in
`/tmp/fyralis-origin-fidelity-c8VcFd/checkout` completed `live-20260902T171124Z` in one call with
no repair: 31.770 provider seconds, 33.669 wall seconds, thirteen mechanical checks and zero-call
replay. Raw semantic review confirms descriptions/proposal/opinion/noise remain Evidence, both
actual assignments preserve attribution/participants, the commitment is not execution, and Atlas's
approval changes without disturbing rollback. Six active lineages; no Search/Learning or other
canonical writes. Database `fyralis_state_only_live_bbcb127b0b0a` and artifacts remain under
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/claim-fidelity-v2-1fYWzE`.
Dump/export hashes and source invariance verify; the snapshot stays clean. See semantic-review-v1.md.

The gate is closed. No second assay, larger pilot, broad suite or production claim follows.
The corrected scripted description fixture is not retuned to satisfy old full-system counts;
unrelated older v40 diagnostic assertions remain explicitly outside this focused proof. No source
or test bytes changed after live qualification; closeout edits only records. No historical evidence
was deleted and no temporary runtime compatibility path was introduced.

## 32. Authorized assimilation-only 200-signal follow-up

The user now authorizes one fresh 200-signal live test with Learning disabled, specifically to
review Object-State semantic quality after section 31. Reuse the previous pilot's exact saved
native/normalized inputs and source/entity catalog; consume only the first 200, not its 201st
revision probe. Ten true width-20 production workflow batches, restart after 100, no question or
Learning calls. Same gpt-5.6-sol/medium, 480-second deadlines, maximum 50 Semantic calls and zero
Learning calls; stop on failure, no automatic rerun. No preflight or broad tests.

Lifecycle: add only a scoped evaluation runner reusing CompanyYear, existing call/response logging,
database setup, export/dump and batch-proof helpers. Existing composition with both Learning
models omitted already disables both loops; no production flag, schema, migration, configuration
contract, provider or source-permission change. Retire nothing; preserve prior scripts, receipts,
databases, dirty user changes and the previous failed/successful evidence. The old Learning-specific
count gate is intentionally not reused for this different test. Review all emitted State against
raw source meaning and inspect important abstentions separately. New artifact/report records will
include source invariance, per-batch timing, disabled-Learning proof and limitations. No temporary
production compatibility path or postponed runtime cleanup is introduced.

Result: `live-20260902T172639Z` on detached `1d26e3ccd6c72020af3237255827a2768be4aaa2`
completed ten width-20 batches in 11 calls, zero Learning and 285.456 seconds. No failures or repair.
All original/copy input hashes match; only the first 200 records were consumed. Both Learning loops
were absent and their persisted batches/checkpoints/seeds, Investigations and Propositions are zero.
The three final relational descriptions now produce NO_CHANGE, not the previous nine invented acts.
Four active entries, two status revisions and two SUPPORT edges remain. Durations, six excluded
release histories and a potentially stale owner phase qualifier bound the semantic claim.

Retain the snapshot, fresh database `fyralis_assimilation_200_855c25b49fd3` and
`fyralis-state-origin-live-artifacts/assimilation200-no-learning-vdlUcS` bundle. Source and receipt
digests verify; detailed raw review, batch timings, hashes and minor harness metadata limitations
are in `docs/reports/assimilation-only-pilot-200-semantic-review-20260902.md`. Runner syntax,
Ruff and scoped mypy passed; no preflight, source-test suite or additional live run. No production
bytes changed for this follow-up, and no source/test bytes changed after qualification. Removed
nothing; existing scripts and historical evidence remain, with no temporary compatibility lane.
