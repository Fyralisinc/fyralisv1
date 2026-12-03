# `src/fyralis/providers/capability_wire.py`

**Owner:** Capability wire adapter. **Scope:** learning_and_direct_collaborator.

Map issued capability choices/change sets to the exact canonical domain contract while preserving full operating content and support.

Current source: [src/fyralis/providers/capability_wire.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:1). SHA256 `15cd759e16c052a590d99cbfa6924158b189254f66cdd7148abc43650926337a`. Whole file 71 lines; 6 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L08](../03-removal-register.md#L08); [L10](../03-removal-register.md#L10); [L13](../03-removal-register.md#L13). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `capability_schema`

[Current source L8–9](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:8). **Source-matched prior reconstruction.**

**Input contract:** `capability_schema(contract: type[BaseModel])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `inline_schema(contract.model_json_schema())`.

**Process / meaning:** - `capability_schema(contract)` obtains a Pydantic schema and inlines local references for embedding below an MCP argument.

**Direct call expressions:** `contract.model_json_schema`; `inline_schema`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 5, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `dc71fdf16c77b0f1818bea99c9fab803d33ce778f2d093dc2ae8d438c798ebe9`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-8-9).

### `capability_publication_schema`

[Current source L12–16](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:12). **Source-matched prior reconstruction.**

**Input contract:** `capability_publication_schema(*, legacy: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `project_capability_publication_schema(capability_model_schema(legacy=legacy))`.

**Process / meaning:** - `capability_publication_schema(legacy)` obtains canonical capability publication schema from semantic_loop and projects it at the author boundary.

**Direct call expressions:** `capability_model_schema`; `project_capability_publication_schema`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `33095a82c00af98a1bccb5924d9b8fdcf19213d66b59640e5ce5caa758c3e055`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-12-16).

### `project_capability_publication_schema`

[Current source L19–55](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:19). **Source-matched prior reconstruction.**

**Input contract:** `project_capability_publication_schema(raw: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `schema`; `cast(dict[str, Any], references(schema))`.

**Process / meaning:** - `project_capability_publication_schema(raw)` inlines a copy. Legacy command_id schemas pass unchanged. Current changes describe host dependency ordering, replace target metadata with C selectors and recursively project component version references to issued C or `new:<change key>` strings.

**Direct call expressions:** `cast`; `inline_schema`; `references`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bdcfa740f2cbca7e640ffd97fbc36e8841100d17313525a8b3ddb3db6c1a3058`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-19-55).

### `project_capability_publication_schema.references`

[Current source L36–53](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:36). **Source-matched prior reconstruction.**

**Input contract:** `project_capability_publication_schema.references(node: Any)`.

**Output contract:** `Any`. Explicit return shapes: `[references(child) for child in node]`; `node`; `{'type': 'string', 'pattern': '^(C[1-9][0-9]*|new:.+)$', 'description': 'Choose an issued capability or new:<change key>.'}`; `result`.

**Process / meaning:** - `project_capability_publication_schema.references(node)` recursively replaces exactly `{capability_id,version}` property shapes and annotates component selection, preserving unrelated schema structure.

**Direct call expressions:** `isinstance`; `node.get`; `node.items`; `references`; `result.get`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 7, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2bfb65f6af452401f84d6188a09ab9c20babef761987f5b4d3849db672e7ceb1`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-36-53).

### `inline_schema`

[Current source L58–71](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:58). **Source-matched prior reconstruction.**

**Input contract:** `inline_schema(raw: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `cast(dict[str, Any], inline(raw))`.

**Process / meaning:** - `inline_schema(raw)` captures `$defs` and recursively returns a schema without definitions or local `$ref` nodes.

**Direct call expressions:** `cast`; `inline`; `raw.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 10}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8a448502fe5f225c80ab39e5b9c85a6f37d8c29282ef5dbb068b71013d792611`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-58-71).

### `inline_schema.inline`

[Current source L62–69](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/capability_wire.py:62). **Source-matched prior reconstruction.**

**Input contract:** `inline_schema.inline(node: Any)`.

**Output contract:** `Any`. Explicit return shapes: `[inline(item) for item in node]`; `node`; `inline(definitions[node['$ref'].split('/')[-1]])`; `{key: inline(value) for key, value in node.items() if key != '$defs'}`.

**Process / meaning:** - `inline_schema.inline(node)` expands a referenced definition by final path component and handles lists/dicts recursively; missing definitions propagate lookup errors.

**Direct call expressions:** `inline`; `isinstance`; `node.items`; `node['$ref'].split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 16 repository call-name candidates; roots `{'src': 16}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `467d155ae741215da19a65c4513c0fe73326d15b8c91a7a35b0d26238ad8c193`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#capability_wire-62-69).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
