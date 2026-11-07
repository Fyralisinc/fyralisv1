# `src/fyralis/providers/learning_handles.py`

**Owner:** Issued reference identity. **Scope:** learning_and_direct_collaborator.

Bind short session handles to exact already-issued canonical identities; diagnostics must not issue foreign choices or alter source text.

Current source: [src/fyralis/providers/learning_handles.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:1). SHA256 `ffb734211a4dcf539d4bafab5917dc35f9d2d09f61e15a2ac96764bb55d03b55`. Whole file 233 lines; 11 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L07](../03-removal-register.md#L07); [L08](../03-removal-register.md#L08); [L13](../03-removal-register.md#L13). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_kind`

[Current source L9–20](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:9). **Source-matched prior reconstruction.**

**Input contract:** `_kind(field: str)`.

**Output contract:** `str | None`. Explicit return shapes: `'Q'`; `'E'`; `'S'`; `'O'`; `None`.

**Process / meaning:** - `_kind(field)` classifies seed IDs as Q, entry IDs as E, entry versions as S and Object/focus IDs as O; unrelated prose/keys remain canonical text.

**Direct call expressions:** `field.endswith`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 3, 'scripts': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d60dc44bb5d9bc7b8c42e4652fe5d81c88cd2322e9aa57694e7ffb4a03288680`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-9-20).

### `LearningHandles.__init__`

[Current source L26–29](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:26). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.__init__(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `LearningHandles.__init__()` initializes independent kind+canonical→selector and selector→kind+canonical maps and per-kind counters.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5d0319c1687df499adbce90692ab74fa450c669229664b9f25e96ecab72f8018`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-26-29).

### `LearningHandles._reference`

[Current source L31–49](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:31). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles._reference(self, value: Any, kind: str, mode: str)`.

**Output contract:** `Any`. Explicit return shapes: `[self._reference(item, kind, mode) for item in value]`; `value`; `found[1]`; `self._forward.get(key, value)`.

**Process / meaning:** - `LearningHandles._reference(value,kind,mode)` recurses arrays, preserves malformed nonstrings for validators, requires exact kind-matching issued selectors on decode, allocates sequential kind labels on issue and never allocates on display.

**Direct call expressions:** `ValueError`; `isinstance`; `self._counts.get`; `self._forward.get`; `self._reference`; `self._reverse.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 26 repository call-name candidates; roots `{'src': 26}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fb0ff9d0222512b36344f329a935df0aaa393c3edb681d3631c55af08b94ea41`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-31-49).

### `LearningHandles._walk`

[Current source L51–150](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:51). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles._walk(self, value: Any, mode: str, bound_seed_ids: frozenset[str]=frozenset())`.

**Output contract:** `Any`. Explicit return shapes: `[self._walk(item, mode, bound_seed_ids) for item in value]`; `value`; `result`.

**Process / meaning:** - `LearningHandles._walk(value,mode,bound_seed_ids)` maps schema-aware ID fields, exact capability metadata and C selectors; capability reuse requires previously issued C choices. `new:` components expand only to local version-one references. Internal host-bound seed scopes may pass decode unchanged. Structured frozen rejected_response_json and reference diagnostics use display mode, never issuance.

**Direct call expressions:** `ValueError`; `_kind`; `all`; `bound_scope`; `frozenset`; `isinstance`; `item.startswith`; `item['capability_id'].startswith`; `json.dumps`; `json.loads`; `len`; `parts[-1].isdigit`; `ref.startswith`; `references.append`; `self._forward.get`; `self._reference`; `self._reverse.get`; `self._walk`; `set`; `str`; `str(value.get('path', '')).split`; `value.get`; `value.items`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 11 repository call-name candidates; roots `{'src': 11}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c875e36a38cae3c88647324488a9ffbc99190de104507693b6c9865bae32c16c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-51-150).

### `LearningHandles._walk.bound_scope`

[Current source L125–128](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:125). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles._walk.bound_scope(reference: Any)`.

**Output contract:** `Any`. Explicit return shapes: `reference`; `self._reference(reference, 'Q', mode)`.

**Process / meaning:** - `LearningHandles._walk.bound_scope(reference)` passes only a canonical seed explicitly bound by host dispatch; other inputs must decode as Q references.

**Direct call expressions:** `isinstance`; `self._reference`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0ac41dcdd1f61f48984a5ea5d3bef70ad3a2c57c9966f3d7535eea822ad8aeed`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-125-128).

### `LearningHandles.issue`

[Current source L152–194](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:152). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.issue(self, payload: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `LearningHandles.issue(payload)` first applies learning_model_payload, discovers exact capability records/components, registers C choices, then issues all references and adds capability_choices for discovered records.

**Direct call expressions:** `learning_model_payload`; `records`; `self._walk`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 189 repository call-name candidates; roots `{'src': 60, 'scripts': 2, 'tests': 127}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4ffc3261d5c294a5bbe51a83cab0b3d971c8a2eadf80808b57ce9660d5dc9138`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-152-194).

### `LearningHandles.issue.records`

[Current source L157–188](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:157). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.issue.records(node: Any, *, in_record: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `LearningHandles.issue.records(node,in_record)` recursively recognizes well-shaped capability record IDs/integer versions and existing components inside those records; new components are not issued as existing catalog choices.

**Direct call expressions:** `component['capability_id'].startswith`; `isinstance`; `json.dumps`; `node.get`; `node.items`; `record.get`; `records`; `self._reference`; `set`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ffca869037d6784687027299c34b0ddb695fa610c5d3adf4602401bb2882920d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-157-188).

### `LearningHandles.display`

[Current source L196–198](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:196). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.display(self, payload: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self._walk(payload, 'display')`.

**Process / meaning:** - `LearningHandles.display(payload)` encodes diagnostics without admitting rejected references.

**Direct call expressions:** `self._walk`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 78 repository call-name candidates; roots `{'src': 9, 'scripts': 7, 'tests': 62}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ed7e8cbbe270aed2597dabc976232a6c3a97c2b3a511a1b7cfffcaecbd13c280`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-196-198).

### `LearningHandles.decode`

[Current source L200–204](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:200). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.decode(self, payload: dict[str, Any], *, bound_seed_ids: tuple[str, ...]=())`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self._walk(payload, 'decode', frozenset(bound_seed_ids))`.

**Process / meaning:** - `LearningHandles.decode(payload,bound_seed_ids)` decodes choices with the explicit internal seed exception.

**Direct call expressions:** `frozenset`; `self._walk`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 273 repository call-name candidates; roots `{'src': 110, 'scripts': 15, 'tests': 148}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b6c8adead5ac3826ae13caf16e41f82177c21bf86c32fbaa01d92b5866233309`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-200-204).

### `LearningHandles.schema`

[Current source L206–220](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:206). **Source-matched prior reconstruction.**

**Input contract:** `LearningHandles.schema(self, value: Any, field: str='')`.

**Output contract:** `Any`. Explicit return shapes: `[self.schema(item, field) for item in value]`; `value`; `result`.

**Process / meaning:** - `LearningHandles.schema(value,field)` recursively maps only reference-bearing enum values according to their enclosing property name; it uses display mode and does not issue schema values.

**Direct call expressions:** `_kind`; `isinstance`; `item.items`; `self._reference`; `self.schema`; `value.items`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 58 repository call-name candidates; roots `{'src': 20, 'tests': 38}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `737f83e2fbec464949fc2e56d0b4d5d5a42789a9dba921e55c2688ca6a0300da`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-206-220).

### `learning_acknowledgement`

[Current source L223–233](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:223). **Source-matched prior reconstruction.**

**Input contract:** `learning_acknowledgement(receipt: dict[str, Any], seed_id: str)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `receipt`; `result`.

**Process / meaning:** - `learning_acknowledgement(receipt,seed_id)` leaves nonaccepted receipts intact. Accepted/publication_pending replies reduce durable callback details to status, seed and optional disposition; pending also retains code/instruction. Full native audit receipt remains with callback owner.

**Direct call expressions:** `isinstance`; `outcome.get`; `receipt.get`; `result.update`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2b9c0c613bca80477c4986b81a67a21f10cb0ed43ff2cb47993d3649a9a05a4b`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_handles-223-233).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningHandles`

[Source L23–220](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_handles.py:23); bases: none.

Stable append-only handles, scoped to one native pass, never persisted as identity.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_forward` | `LearningHandles.__init__` | 27 | dict[tuple[str, str], str] | Dict |
| `_reverse` | `LearningHandles.__init__` | 28 | dict[str, tuple[str, str]] | Dict |
| `_counts` | `LearningHandles.__init__` | 29 | dict[str, int] | Dict |
| `_counts` | `LearningHandles._reference` | 45 | unannotated here | BinOp |
| `_forward` | `LearningHandles._reference` | 47 | unannotated here | Name |
| `_reverse` | `LearningHandles._reference` | 48 | unannotated here | Name |
| `_reference` | `LearningHandles.issue.records` | 168 | unannotated here | Name |
| `_reference` | `LearningHandles.issue.records` | 179 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
