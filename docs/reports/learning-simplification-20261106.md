# Learning simplification: product, ownership and implementation

This implements the safe subtractions identified by the [Learning audit](../audits/learning-simplicity-20261105/README.md). The product outcome remains useful company understanding: connect observations across time, explain mechanisms and uncertainty, preserve supported operational knowledge, and make the result usable by Goal/Ask. Finishing a receipt or increasing a cursor is not that outcome.

Current status: implementation and provider-free qualification complete on the consolidated
branch. The unchanged full-host acceptance gate passes the one serial baseline/candidate/control
comparison. The candidate is **not promoted** and Learning remains capacity-held at ACK2880;
033's unknown usage and later Alpen pause remain. No reviewer or real model call was used.
The sole newly approved proof copy OID627236782 and its dump are retired; final catalog absence
and zero clients before drop are recorded. This closes the mapped source simplification, not
the original backlog or live Assimilation → Learning → Goal/Ask objective.

## The executable core

```mermaid
flowchart TD
    O[Authorized observed State and pending work] --> W[Existing worker: claim, profile, allowance, lease]
    W --> N[Native pass and question journal]
    N --> S[Select useful questions once]
    S --> Q[Prepare one issued question]
    Q --> R[Read and reason within current authority]
    R --> E[Save the working explanation]
    E --> C[Publish independently useful capability when warranted]
    E --> F[Submit the research effect]
    C --> F
    F --> V{Native admission}
    V -->|Eligible narrow mistake| P[Retain exact draft; issue replacement choices]
    P -->|Explicit patch| V
    V -->|Accepted| D[Existing domain writers and durable outcome]
    V -->|Unresolved time boundary| J[Existing checkpoint journal]
    J -->|Fresh scope, profile and budget admission| Q
    D --> A[Worker acknowledgment and pending-work update]
    A --> G[Authorized Learning input for Goal and Ask]
    T[Physical provider: delivery, hard deadline and usage settlement] --- R
    T --- J
```

These are separate facts, not competing versions of the question: research progress; current read/write authority; a committed partial capability; a durable domain unknown; and physical provider usage. Combining their status fields into one success flag would hide failures. There remains one owner of each fact.

| Owner | Input and responsibility | Output / permitted next consumer |
| --- | --- | --- |
| `BackgroundLearningWorker` | Scoped principal, exact job/profile/snapshot, finite admitted allowance, lease | Calls the one native pass; acknowledges native durable outcomes. Compact inspection is optional; explicit full operator history remains available. |
| `PostgresScientificLearningLoop.run_pass_with_tools` | Frozen discovery/frontier, requested seed scope and current native journal | Owns exact selection replay, issuance, accepted outcome, checkpoint/CAS and native recovery. No fallback to historical execution. |
| `NativeLearningQuestion` | One claimed question and its issued context | Explicit read, Search, explanation, publication, submission and correction-custody callbacks. Native journal is the research truth. |
| `CodexCliProvider` | Native callbacks, issued material and the original physical limits | One typed transient question projection; transport/short choices and one physical receipt. Does not independently rediscover or overwrite native selection. |
| Current wire owner | Current context and already-issued choices | Phase-valid schema, explicit native policy, narrow reference patch compilation; final complete typed domain output is still validated. |
| Retrieval/capability/inquiry/State owners | Exact principal, purpose, snapshot and complete influencing inputs | Fresh authorized reads and canonical domain transitions. No permission cache or cited-only shortcut. |
| Usage ledger / process transport | Actual provider start, terminal usage, exit and process-group facts | Known charge, held unknown or fault. Research completion cannot manufacture usage settlement. |
| Goal/Ask readers | Explicitly admitted current Learning input | Consume authorized understanding and its support; a pending Learning summary cannot impersonate completed research or grant human-send authority. |

## Concrete subtractions, down to code

| Requirement | Affected paths | Exact change / removed responsibility |
| --- | --- | --- |
| Routine control does not decode historical failures | `app/learning_worker.py::inspect_job` | `include_history=False` exposes the existing compact native path. Default explicit operator inspection remains full. Prior internal history optimization is preserved, not claimed as newly implemented. |
| One discovery acknowledgment owner | Native `select` closure; provider `run_learning_pass_with_tools.select` | Exact duplicate selection is acknowledged by the native loop with one journal save. Changed selection rejects there. The provider no longer keeps another semantic selection object and duplicate-validation policy. |
| One current execution route | `semantic_loop/learning_compat.py`; current loop and all old callers | Five old entry algorithms leave the current loop API. Historical scripts/evaluations/tests import the explicit adapter. Algorithms and old journal readers remain; there is no alias, `__getattr__` or implicit fallback. |
| One per-question physical projection | `providers/codex_cli.py::_LearningQuestionDelivery`, `_LearningQuestionTools` | Parallel callback/rejection/contract/frozen-support maps and tuple-plus-output-hook mutation are replaced by named state derived from the native question. Preview retains only its exact requested seed binding. |
| A checkpoint cannot reset a correction or lose its draft | `NativeLearningCorrection`, native `save_correction`, existing issued-context CAS | Optional versioned custody stores the format count and at most one nonrecursive failure snapshot. Ordinary successful questions omit it. Same journal/table, no migration, second recovery service or new allowance. Batch/current/saved readers preserve it losslessly; model payload omits private custody. |
| Correct a reference without rewriting the answer | `learning_reference_patch_schema`, `decode_learning_reference_patch`, existing `apply_reference_repair` | Current reference correction issues only exact `path`/`replacement` choices. The host retains meaning and explanation and compiles the complete typed result. Full-draft echo and model reconstruction disappear from that phase. Quote reassessment and inquiry-basis correction retain their explicitly permitted semantic freedom and existing limits. |
| Known illegal choices are not advertised | `learning_effect_schema`, `LearningHandles.capability_choice` | Current retained reviews list only already-issued active, non-review-needed capabilities; empty eligible sets permit only the unsupported disposition. No auto-retain or host semantic judgment. |
| Current policy has one explicit transport owner | `providers/learning_wire.py::learning_effect_instructions` | The canonical-to-native chain of text replacements is removed. Explicit current native policy emits the exact prior bytes for six context/exploration variants. Historical canonical policy remains with its actual historical consumers. |
| A current producer does not fabricate host receipts | `app/workflow_learning.py` | Teaching publication stops constructing a duplicate `CapabilityReview` after canonical publication. Native host binds the actual committed receipt. Work execution/settings remain untouched. |

### Reference correction before and after

Before: an invalid source/owner reference produced the full rejected effect again. The model had to reconstruct every unchanged field, and a new contact could lose the provider's frozen draft and correction count.

After: the native journal retains the exact draft and count. Feedback names the invalid canonical field and its short issued choices. The next submission contains only:

```json
{"result":{"replacements":[{"path":"/assessment/cases/0/observations/0/entry_version_id","replacement":"S2"}]}}
```

The compiler substitutes only that issued field. The existing admission checks validate the resulting complete answer. New Search, changed explanation, allowance reset, foreign choices and replacement of the frozen draft remain rejected. A normal restart reconstructs the same correction from the journal and successful cold replay needs no provider.

### Persistent contract and cleanup lifecycle

No database migration, scheduler, feature flag, generic patch language, permission cache, new service or dual writer is added. `native_correction` is optional in the existing request/context contract. Old records without it omit the field when serialized. Its frozen snapshot cannot contain another correction record. Read authorization includes the frozen influencing inputs; it does not trust a saved permission result.

The historical adapter is deliberately retained, owned by the semantic Learning component. Its remaining consumers are listed in `artifacts/learning-simplification-20261106/historical-caller-map.json` and `historical-caller-migration.json`. Delete it only after those historical assays, typed readers and saved-journal recovery obligations have a proven replacement. It is not a temporary native fallback. Five normalized algorithms match frozen27 exactly; moving them does not prove their missing archived evaluation datasets execute today.

Historical migrations, original failed bundles, all held/retired ledgers, frozen runtimes and applied recovery receipts stay immutable. Current source is unpromoted until its actual gates qualify it. The old capacity blocker is not converted into a normal checkpoint.

## Disposition of every audit finding

| Finding | Disposition in this change |
| --- | --- |
| L01 history/control | Native compact public inspection added; prior internal control fix preserved. No pruning or evidence deletion. |
| L02 multiple protocols | Retired from current loop API; explicit historical adapter and caller migration. Historical algorithms/readers retained with a deletion gate. |
| L03 duplicated question coordination | Native selection acknowledgment plus one typed per-question physical projection. |
| L04 aggregate copies | Removed the identified provider coordination copies. Immutable snapshot, acquisition, accepted-result and usage facts remain because they are different facts. No claim that all copying is unnecessary. |
| L05 repeated dependency authorization | Fresh complete-input authority remains required. Prior transaction-local batching remains. No cross-boundary permission cache or removal of uncited dependencies; further computational changes need their measured complete-operation proof. |
| L06 exact-source lookup | Existing source resolver/current alias, section, comment and entitlement semantics retained. Prior fresh page batching remains. No speculative SQL rewrite is bundled into a lifecycle subtraction. |
| L07 material protocol | Preserve bounded delivery, restore and exact eligibility. The one physical projection removes duplicate coordination; removing paging would change material/budget guarantees. |
| L08 exact legal review choices | Implemented early schema restriction, while keeping explicit semantic suitability judgment. |
| L09 full resubmission | Current reference patch and durable correction custody implemented; semantic reassessment remains a distinct permitted act. |
| L10 publication/finalization | Preserve useful independently committed capability and real transaction/lost-ACK boundaries. A wrapper around separate commits is not atomicity. No fake combined success state. |
| L11 work/unknown/human interaction | Preserve distinct seed, Inquiry and human-send authority. No automatic conversion or string-equality equivalence rule. |
| L12 scientific formalism | Preserve meaning/support/contrary-evidence policy. Current local inquiry and descriptive capability branches already avoid learned-belief case boilerplate; weakening scientific admission is not established dead-code removal. |
| L13 policy duplication | Current runtime no longer rewrites historical protocol prose; phase schema/patch/decoder stay at the wire owner and complete canonical admission stays independent. |
| L14 Goal adapter | Preserve existing shared Goal phase/timing, standalone216+24 inside240, effort and one-question contact policy. No scheduling redesign or budget expansion. |
| L15 private recovery sprawl | Native journal owns the new ordinary correction recovery. Old controllers/ACK helpers remain evidence; no held pilot recovery is inferred or generalized from them. Compact native inspection is available for a later qualified entry. |
| L16 proof mismatch | Add current owner/custody regressions to the existing audit gate; map old assertions explicitly and retain the unchanged full-host performance gate. Retained proof remains a separate requirement. |
| L17 early eligibility | Exact retained-review choices restricted now. Preserve frozen cutoff and current State rejection; do not reject all research merely because a later observed version exists. |
| L18 adjacent inactive machinery | Retain Goal, Work and generic budget adapters with actual consumers. Only the evidenced stale Learning teaching receipt producer changes. No indiscriminate directory deletion. |

“Retain” means a specific current requirement justifies the distinction, not that complexity is free. Unproved optimizations and product-policy redesign are not silently reported as completed simplification.

## Proof and remaining gates

The artifact root is `artifacts/learning-simplification-20261106/`. It preserves starting dirty status/pins, failing regressions, intermediate setup/typing/caller mistakes, positive native/cold results, exact policy parity, historical algorithm parity, caller mapping and preservation review. Consolidation assertions are mapped, not removed to make a smaller suite green.

Executed proof:

- `make test-learning-audit`: **368 passed**, including the new owner/custody checks; architecture, public contracts, typecheck and consolidation prerequisites pass.
- Exact frozen source: all357Python files match current source;13 fresh native cases plus the saved Blockscout SDK correction/publication/cold case pass from `runtime-29-simplification-proof-r1`.
- The fixed retained010 operation performs the same13native tool calls, nine semantic actions and24committed writes on each role. Complete Inquiry, capability versions/episodes/support, original publication, and all51authorized source bodies/metadata match. Cited and uncited withdrawal → rejection → exact restoration → independent cold replay pass with providers and writes forbidden in replay.
- Serial host wall: **36.462s baseline →35.588s candidate →36.594s control**. SQL statements2055→1658 and transaction commits736→471; committed writes stay24. The candidate uses the new compact native inspection API; old baseline/control use their original full inspection. Model-visible workload, source data, profile, effort and budgets stay fixed.
- `make qualify-learning-host LEARNING_HOST_EVIDENCE=artifacts/learning-simplification-20261106/committed-proof/host-gate/evidence.json LEARNING_HOST_RUNTIME=<private runtime-29-simplification-proof-r1>`: **performance_qualified=true**, no failures. Target/recipe/checker were not relaxed, and no timing was repeated to obtain green. This is about a2.4%host improvement against baseline in one matched case, not a reliable estimate of live model speed or the14–23minute frontiers.
- Owned-copy retirement rechecks exactOID627236782, owner token and zero clients without forcing clients off; catalog target absent and dump removed. About27.9GB decimal free afterwards. All99original ledger pins and settings bytes remain exact; seven old apps remain alive;033still8physical/7reported/1unknown/0inflight.

Rerunnable gate evidence and compact source pins are in
[`proof.json`](../../artifacts/learning-simplification-20261106/proof.json).
The full fixed gate receipt is
[`host-gate.log`](../../artifacts/learning-simplification-20261106/committed-proof/host-gate.log).
Native/cold/copy custody remains in the private qualification root; the retired copy is not needed
to validate saved receipts. Reexecuting committed comparison would require fresh copy authority.

The broad audit exposed two preexisting stale assertions, also reproduced on frozen27: explicit
budget-paused work was mislabeled `not_due`. Their status assertions now name `budget_paused`;
no-repeat, pending-ACK and independent Goal-only completion assertions remain. No scheduling
implementation changed. The first owned setup guard also refused a historical stage mismatch
before writes: its older tail receipt had been captured after removing the known target
publication. Read-only inspection proved the sole extra was that exact original publication;
the revised setup checks all59later rows plus the complete target record. Failed scripts/logs
and the original source proof stay preserved.

Remaining limits: complete-input dependency reconstruction/source resolution and serial model
round trips remain material costs. Scientific policy, useful partial saves, paging limits and
Goal timing are intentionally retained.21archival evaluation checks lack their old corpus or
have preexisting expectation drift; that infrastructure was not rebuilt. The five migrated
historical algorithms retain exact normalized AST parity and available native callers pass;
this does not make the missing historical datasets executable. No autonomous semantic improvement,
provider availability, sustained production reliability, whole backlog, fresh111versions/10504
or live Goal/Ask completion is claimed.

## Changed micro contracts

| Function / carrier | Exact input | Process and side effect | Output and consumer |
| --- | --- | --- | --- |
| `inspect_job(principal, job_id, include_history=True)` | Existing scoped principal/job, optional projection choice | Same scope/recovery/profile checks. False uses compact SQL without failure history; no recovery or grant is performed. | Status/profile/result/blockers; full default additionally returns historical failures. Routine controller may select compact output. |
| Native `select(output)` | Validated/normalized `LearningDiscoveryOutput` | First exact selection journals once. Duplicate digest returns the same IDs. Changed acknowledged selection refuses. | Native seed ID tuple to the physical adapter; no second model selection truth. |
| `_LearningQuestionTools` | Existing native search/submit/reject/current callbacks and optional native correction save | Names physical Search/submission/accepted receipt, format rejection, remaining allowance and frozen repair access; no mutable output-hook list. | One typed record stored alongside its exact `NativeLearningQuestion` and delivered-contract projection. |
| `NativeLearningCorrection` | Version1, format failures0–3, optional single frozen-context JSON | Native save revalidates, forbids count reset, recursion, changed initial freeze or replacement of a frozen snapshot; issued-context CAS commits before advancing RAM. | Host-only persisted correction custody. No new table, semantic decision or permission result. |
| `NativeLearningQuestion.save_correction(value)` | Validated custody for that active unacknowledged question | Checks native phase and current context/digest; writes only through existing `save_read_context`. Failure propagates; no retry. | None; `current()` returns the committed view, which the next contact reconstructs. |
| `learning_reference_patch_schema(repair, display)` | Actual frozen invalid paths and existing issued short-choice projection | Emits only the supplied paths and eligible replacement values; compiler additionally enforces exactly one edit per required path. | Phase schema in preparation/feedback and strict native MCP submission. |
| `decode_learning_reference_patch(repair, envelope, display=...)` | Only `result.replacements` with issued path/choice pairs | Decode JSON against the existing typed patch; map exact issued short choices; use existing `apply_reference_repair`; preserve every other field. | Complete `LearningHypothesisOutput`, still subject to native reference/admission/publication checks. |
| `LearningHandles.capability_choice(id, version)` | An exact capability pair already issued to this conversation | Reads its existing Cchoice, refuses unissued pairs, never creates eligibility. | String used to restrict current retained-review schema. |
| `learning_effect_instructions(exploratory=False, context=None)` | Current phase/context | Composes explicit current native policy and shared Goal guidance, without rewriting historical prose. | Exact prior emitted policy bytes for six variants; native transport only. |
| `learning_compat.*` | Explicit native owner plus the original historical typed requests | Executes the preserved historical algorithm and same native journal/admission helpers; never called as native-failure fallback. | Original historical outcomes for named assays/readers. Removed from current loop dispatch API. |

New correction records require the repaired reader; this is not a promise that old binaries can
read newly extended contexts. Old records without the optional field retain their serialized
bytes. No automatic downgrade/retry path is introduced.

Ordinary `time_budget`/`question_yield` checkpoints may continue only through the existing worker's
fresh scope/profile/budget admission. An explicit tool-budget stop, genuine host/permission fault,
unknown charge or unfinished provider/publication boundary remains distinct and held. The original
capacity-held033 has no safe native continuation proved by this source qualification.
