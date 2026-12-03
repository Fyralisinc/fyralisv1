# `src/fyralis/semantic_loop/learning_pending.py`

**Owner:** Durable fair backlog. **Scope:** learning_and_direct_collaborator.

Union and claim exact pending source intervals and subtract only acknowledged claimed sources, preserving concurrent arrivals.

Current source: [src/fyralis/semantic_loop/learning_pending.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_pending.py:1). SHA256 `aa261c13e8c9cc136437f95267d554c4a29b0955e96397c9777d3c91025a68c4`. Whole file 136 lines; 4 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `enqueue_work`

[Current source L10–46](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_pending.py:10). **Source-matched prior reconstruction.**

**Input contract:** `enqueue_work(cursor: Any, scope: tuple[str, str, str], *, key: str, kind: str, sources: list[dict[str, Any]], target: str | None=None, subject: str | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Ignore empty source sets; insert scoped obligation or union source versions on conflict, keep oldest first_sequence and maximum through_sequence. Existing claim identity/claimed sources are not overwritten by concurrent intake.

**Direct call expressions:** `cursor.execute`; `max`; `min`.

**Persistent relation candidates:** `semantic_runs.learning_pending_work`. SQL mutation syntax is present.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'src': 2, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2c0513fe19b71d4f4d08fcdb01b47c82d81e433026dc6c1f42c21af2f042174b`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-pending-enqueue-work).

### `pending_rows`

[Current source L49–57](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_pending.py:49). **Source-matched prior reconstruction.**

**Input contract:** `pending_rows(cursor: Any, scope: tuple[str, str, str])`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `list(cursor.execute('SELECT * FROM semantic_runs.learning_pending_work\n           WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s\n             AND claimed_by_run IS NULL ORDER BY first_sequence,work_key', scope).fetchall())`.

**Process / meaning:** Read all unclaimed scoped pending rows ordered by oldest sequence then work key; no claim or acknowledgment is made.

**Direct call expressions:** `cursor.execute`; `cursor.execute('SELECT * FROM semantic_runs.learning_pending_work\n           WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s\n             AND claimed_by_run IS NULL ORDER BY first_sequence,work_key', scope).fetchall`; `list`.

**Persistent relation candidates:** `semantic_runs.learning_pending_work`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `27d07e7459e11c95367cfccf4ecd102a1ed43ff566de3b3cb3806ed3055be0f4`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-pending-pending-rows).

### `claim_work`

[Current source L60–109](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_pending.py:60). **Source-matched prior reconstruction.**

**Input contract:** `claim_work(cursor: Any, scope: tuple[str, str, str], run_id: str, visible: dict[str, dict[str, Any]], *, capacity: int=4)`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `claims`.

**Process / meaning:** Read four oldest intersecting visible obligations per kind; apply pure fair policy; freeze up to twelve oldest visible versions per chosen row and CAS claimed_by_run from NULL. Return only successfully claimed rows; unselected/residual work remains.

**Direct call expressions:** `LearningWork`; `claims.append`; `cursor.execute`; `cursor.execute("SELECT pending.* FROM (VALUES ('maintenance'), ('subject')) AS kind(work_kind)\n           CROSS JOIN LATERAL (\n               SELECT * FROM semantic_runs.learning_pending_work\n               WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s\n                 AND claimed_by_run IS NULL AND work_kind=kind.work_kind\n                 AND source_entry_version_ids && %s::text[]\n               ORDER BY first_sequence,work_key LIMIT 4\n           ) AS pending", (*scope, list(visible))).fetchall`; `list`; `select_learning_work`; `sorted`; `tuple`.

**Persistent relation candidates:** `semantic_runs.learning_pending_work`. SQL mutation syntax is present.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c04fbd4a4cad06a183563e5e3c52c10e1d85812fb885c8ebd0311457fcef14db`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-pending-claim-work).

### `acknowledge_seed`

[Current source L112–136](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_pending.py:112). **Source-matched prior reconstruction.**

**Input contract:** `acknowledge_seed(connection: Any, tenant_id: str, seed_id: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Within the caller's connection/transaction, subtract only frozen claimed sources for this exact seed, release claim fields, delete empty unclaimed rows and recompute residual first sequence. Current/concurrent source arrivals survive; this is bookkeeping, not model/State evidence.

**Direct call expressions:** `connection.execute`.

**Persistent relation candidates:** `semantic_runs.learning_pending_work`, `semantic_runs.object_local_state_entry_versions`. SQL mutation syntax is present.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 3, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1a0c6f53bf847200d4727067711925ec54a2752422e432fbee935f22d660ed7a`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-pending-acknowledge-seed).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
