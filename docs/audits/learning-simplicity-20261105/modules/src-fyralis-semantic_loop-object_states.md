# `src/fyralis/semantic_loop/object_states.py`

**Owner:** Observed/learned State lifecycle. **Scope:** shared_boundary.

Own exact State versions, lifecycle and support ancestry; retain the distinction between observation, synthesis, visibility and later revisions.

Current source: [src/fyralis/semantic_loop/object_states.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:1). SHA256 `9951138de155f3b305218a5c25333e35875678e2748a7c86841fe59d0ca7d4a4`. Whole file 5057 lines; 6 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L05](../03-removal-register.md#L05); [L10](../03-removal-register.md#L10); [L12](../03-removal-register.md#L12); [L17](../03-removal-register.md#L17). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `ObjectLocalStateStore.apply_effects`

[Current source L1245–1256](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:1245). **Source-matched prior reconstruction.**

**Input contract:** `ObjectLocalStateStore.apply_effects(self, tenant_id: TenantId, semantic_run_id: RunId, principal: PrincipalContext, effects: tuple[ObjectLocalStateEffect, ...], *, supports: tuple[ObjectLocalStateSupportMutation, ...]=(), write_authority: Literal['observed', 'synthesized']='observed', observed_through_sequence: int | None=None, observed_object_ids: tuple[ObjectId, ...]=())`.

**Output contract:** `ObjectLocalStateReceipt`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** **`semantic_search_enabled`** advertises optional discovery; <a id="object-states-1149-objectlocalstatestore-load"></a>**`load`** reads frozen owner State; <a id="object-states-1157-objectlocalstatestore-load-selected"></a>**`load_selected`** reads chosen bodies/conflicts; <a id="object-states-1163-objectlocalstatestore-prepare-assimilation-state"></a>**`prepare_assimilation_state`** recalls one authorized candidate union; <a id="object-states-1172-objectlocalstatestore-materialize-assimilation-state"></a>**`materialize_assimilation_state`** projects selected heads; <a id="object-states-1178-objectlocalstatestore-hydrate-assimilation-state"></a>**`hydrate_assimilation_state`** replaces light candidates with checked full records; <a id="object-states-1183-objectlocalstatestore-discover-referenced-active"></a>**`discover_referenced_active`** finds compact relation owners; <a id="object-states-1193-objectlocalstatestore-load-referenced-active"></a>**`load_referenced_active`** returns affected relation bodies; <a id="object-states-1203-objectlocalstatestore-owners-for-entries"></a>**`owners_for_entries`** resolves retained/governing/correction owners; <a id="object-states-1214-objectlocalstatestore-search"></a>**`search`** nominates one bounded State neighborhood; <a id="object-states-1230-objectlocalstatestore-search-many"></a>**`search_many`** nominates independent question neighborhoods with shared reads; <a id="object-states-1245-objectlocalstatestore-apply-effects"></a>**`apply_effects`** publishes exact effects/support under stated formation authority; <a id="object-states-1258-objectlocalstatestore-load-version"></a>**`load_version`** reads one historical version; <a id="object-states-1266-objectlocalstatestore-load-history"></a>**`load_history`** reads bounded prior versions; <a id="object-states-1277-objectlocalstatestore-affected-by-evidence"></a>**`affected_by_evidence`** returns formation-impact metadata. The protocol itself runs no SQL, and custom implementations must uphold these semantic contracts rather than treating the signatures as evidence of authorization.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 179 repository call-name candidates; roots `{'src': 8, 'scripts': 6, 'tests': 163, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ca3277481a5401f03727d069ca41ef1e295be4487aa3b2a29560003fb7258cee`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-1245-objectlocalstatestore-apply-effects).

### `PostgresObjectLocalStateStore.apply_effects`

[Current source L2778–3104](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:2778). **Source-matched prior reconstruction.**

**Input contract:** `PostgresObjectLocalStateStore.apply_effects(self, tenant_id: TenantId, semantic_run_id: RunId, principal: PrincipalContext, effects: tuple[ObjectLocalStateEffect, ...], *, supports: tuple[ObjectLocalStateSupportMutation, ...]=(), write_authority: Literal['observed', 'synthesized']='observed', observed_through_sequence: int | None=None, observed_object_ids: tuple[ObjectId, ...]=())`.

**Output contract:** `ObjectLocalStateReceipt`. Explicit return shapes: `_receipt(replay_rows, replay_support_rows)`; `_receipt(inserted, inserted_supports)`.

**Process / meaning:** **`apply_effects`** checks tenant, nonempty work, contiguous effect/support ordinals, unique owners/support pairs, correct observed/synthesized formation authority and caller-scope effects. Inside one transaction it locks the semantic run, reads prior effect/support rows, and returns replay receipts only when the exact proposed digest sequences match; a different replay conflicts. Fresh writes acquire shared registry lock, observed-frontier lock for observed publication, and sorted owner/read-dependency locks. A Learning observed watermark rejects any newer observed input on dependency owners. For each effect it rechecks exact Object version, latest access-scoped State version/digest and current visible identity; merged origin owners allow existing v2 revision/closure but no new lineage. Legacy effects cannot follow v2 history. Current support/lineage validators execute before inserts. It appends effect rows, immutable entry versions, then validated optional support edges and returns typed receipts; any raised exception rolls back the transaction. No model call is held under these locks. Exact durable replay is checked before fresh publication checks; current replay authorization above this store remains a separate caller responsibility.

**Direct call expressions:** `ObjectLocalStateConflict`; `ValueError`; `_access_scope_digest`; `_effect_id`; `_object_local_state_formation_context_payload`; `_receipt`; `_validate_current_evidence`; `_validate_entry_effect_transition`; `_validate_state_support`; `any`; `connection.cursor`; `connection.transaction`; `cursor.execute`; `cursor.fetchall`; `cursor.fetchone`; `inserted.append`; `inserted_supports.append`; `int`; `json.dumps`; `len`; `list`; `mutation.capability.model_dump_json`; `object_local_state_support_edge_id`; `range`; `self._clock.now`; `self._connect`; `set`; `sorted`; `str`; `tuple`; `visible_identity_representatives`.

**Persistent relation candidates:** `objects.objects`, `semantic_runs.object_local_state_effects`, `semantic_runs.object_local_state_entry_support_edges`, `semantic_runs.object_local_state_entry_versions`. SQL mutation syntax is present.

**Local explicit raises:** `ObjectLocalStateConflict`, `ValueError`.

**Connections:** 179 repository call-name candidates; roots `{'src': 8, 'scripts': 6, 'tests': 163, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3da87b72169b209257f315855d6fb385f37b94899fcae55dce70b81e8307c04d`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-2778-postgresobjectlocalstatestore-apply-effects).

### `_visible_evidence_ids`

[Current source L4340–4374](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:4340). **Source-matched prior reconstruction.**

**Input contract:** `_visible_evidence_ids(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, evidence_ids: tuple[EvidenceId, ...], snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `set[str]`. Explicit return shapes: `{row['evidence_id'] for row in cursor.fetchall()}`.

**Process / meaning:** **`_visible_evidence_ids`** queries current compartment/document entitlement or, with a snapshot, frozen document catalog/entitlement plus Evidence sequence ceiling. <a id="object-states-4377--evidence-visible-at-snapshot"></a>**`_evidence_visible_at_snapshot`** and <a id="object-states-4389--current-evidence-visible"></a>**`_current_evidence_visible`** require exact full-set equality, never partial support acceptance.

**Direct call expressions:** `cursor.execute`; `cursor.fetchall`; `list`; `sorted`; `str`.

**Persistent relation candidates:** `evidence.items`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 13 repository call-name candidates; roots `{'src': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `306b51bc9eb3507af604b9776a47b96deef1c2a396348a8d0c92a86c0f0ab750`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-4340--visible-evidence-ids).

### `_current_evidence_visible`

[Current source L4389–4395](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:4389). **Source-matched prior reconstruction.**

**Input contract:** `_current_evidence_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, evidence_ids: tuple[EvidenceId, ...])`.

**Output contract:** `bool`. Explicit return shapes: `_visible_evidence_ids(cursor, tenant_id, principal, evidence_ids) == set(evidence_ids)`.

**Process / meaning:** **`_visible_evidence_ids`** queries current compartment/document entitlement or, with a snapshot, frozen document catalog/entitlement plus Evidence sequence ceiling. <a id="object-states-4377--evidence-visible-at-snapshot"></a>**`_evidence_visible_at_snapshot`** and <a id="object-states-4389--current-evidence-visible"></a>**`_current_evidence_visible`** require exact full-set equality, never partial support acceptance.

**Direct call expressions:** `_visible_evidence_ids`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 15 repository call-name candidates; roots `{'src': 15}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6cae6895a617df0d0759a9c765566264178cc520a4f522d7c4510d78718359db`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-4389--current-evidence-visible).

### `_support_ancestors`

[Current source L4808–4842](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:4808). **Source-matched prior reconstruction.**

**Input contract:** `_support_ancestors(cursor: Any, tenant_id: TenantId, rows: list[dict[str, Any]])`.

**Output contract:** `dict[str, dict[str, Any]]`. Explicit return shapes: `{}`; `{item['entry_version_id']: item for item in cursor.fetchall()}`.

**Process / meaning:** **`_support_ancestors`** performs recursive UNION over narrow identity/predecessor/support-mode references for EXTEND roots, stopping at replace. It hydrates the exact deduplicated support-column union once, keeping rebuildable search columns outside recursive identity semantics.

**Direct call expressions:** `', '.join`; `cursor.execute`; `cursor.fetchall`; `row.get`; `str`.

**Persistent relation candidates:** `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e1d2d3762dd3d0f01f3411891dd420a0d3b6ec899a603ff01d246ceb9e2a334b`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-4808--support-ancestors).

### `_entry_support_closure`

[Current source L4845–4884](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/object_states.py:4845). **Source-matched prior reconstruction.**

**Input contract:** `_entry_support_closure(cursor: Any, tenant_id: TenantId, row: dict[str, Any], ancestors: dict[str, dict[str, Any]] | None=None)`.

**Output contract:** `tuple[tuple[EvidenceId, ...], tuple[ObjectId, ...]]`. Explicit return shapes: `(tuple(sorted(evidence, key=str)), tuple(sorted(objects, key=str)))`.

**Process / meaning:** **`_entry_support_closure`** begins with operation Evidence/grounded IDs, follows only explicit EXTEND predecessors, rejects missing/cyclic/cross-lineage/owner/scope/dimension/closed ancestry, unions support to basis-derived capacity and returns sorted exact IDs. Replace severs predecessor establishing support; corroboration never enters this closure.

**Direct call expressions:** `EvidenceId`; `ObjectId`; `ObjectLocalStateConflict`; `_support_ancestors`; `ancestors.get`; `current.get`; `evidence.update`; `len`; `objects.update`; `predecessor.get`; `row.get`; `sorted`; `state_evidence_capacity`; `str`; `tuple`; `visited.add`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ObjectLocalStateConflict`.

**Connections:** 17 repository call-name candidates; roots `{'src': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `02803ab1168ba65fabdf45391a72bcc4c153efc4d57a293d8c249fee1da7941a`. [Prior detailed dossier](../../../system-reconstruction/semantic/08-semantic-state.md#object-states-4845--entry-support-closure).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
