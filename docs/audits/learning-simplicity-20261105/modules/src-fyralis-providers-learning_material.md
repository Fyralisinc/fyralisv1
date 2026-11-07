# `src/fyralis/providers/learning_material.py`

**Owner:** Conversation material delivery. **Scope:** learning_and_direct_collaborator.

Present complete authorized records with explicit omissions, bounded pages, field semantics and rollback; do not own permission verdicts or semantic endorsement.

Current source: [src/fyralis/providers/learning_material.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:1). SHA256 `329dd716017668e3c1fa4f152b8a41962ba99c10bff5ced626e9a252ddff900a`. Whole file 730 lines; 21 selected functions and 10 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L07](../03-removal-register.md#L07); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `selected_learning_references`

[Current source L44–69](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:44). **Source-matched prior reconstruction.**

**Input contract:** `selected_learning_references(value: object)`.

**Output contract:** `tuple[tuple[str, ...], tuple[str, ...]]`. Explicit return shapes: `(tuple(selected), tuple(related))`.

**Process / meaning:** - `selected_learning_references(value)` recursively separates explicit observation/routing/support entry selections from related_entry_version_ids. It preserves first-seen order and never promotes related context to support.

**Direct call expressions:** `tuple`; `visit`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `61e59fa92d03a72ffc3d445c6e04b25a8de52f7779e2e68b5d758bf551383268`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-44-69).

### `selected_learning_references.visit`

[Current source L49–66](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:49). **Source-matched prior reconstruction.**

**Input contract:** `selected_learning_references.visit(item: object)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `selected_learning_references.visit(item)` recognizes only structured string entry references in those named fields, recursing lists/dicts afterward.

**Direct call expressions:** `isinstance`; `item.items`; `reference.get`; `related.update`; `visit`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 38 repository call-name candidates; roots `{'src': 28, 'scripts': 3, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4ce6bd53cbb1af34a66c5184d386360308c0d7528133957784d55e890954e776`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-49-66).

### `material_page_units`

[Current source L100–147](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:100). **Source-matched prior reconstruction.**

**Input contract:** `material_page_units(packet: dict[str, Any], limit: int)`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `units`.

**Process / meaning:** - `material_page_units(packet,limit)` prioritizes obligations/schema/target/inquiry/selected entries, then fragments only response containers into atomic field/list-record units, retaining original record order and complete entry records.

**Direct call expressions:** `ordered.update`; `packet.items`; `visit`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c3f50791657470122fc24054f21cf61d049470190260aa760a2c586d6fda8bae`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-100-147).

### `material_page_units.visit`

[Current source L104–120](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:104). **Source-matched prior reconstruction.**

**Input contract:** `material_page_units.visit(value: Any, path: tuple[str, ...])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `material_page_units.visit(value,path)` recursively descends large/nonrecord dictionaries and wraps each list row/scalar/container in its original nested path; entry_version_id records remain indivisible.

**Direct call expressions:** `cast`; `deepcopy`; `isinstance`; `json.dumps`; `len`; `reversed`; `units.append`; `value.get`; `value.items`; `visit`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 38 repository call-name candidates; roots `{'src': 28, 'scripts': 3, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f7fcaae77cabc917e6b0ab6211a9c4712c4b65d7a391959e5f1ab7841e07aa63`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-104-120).

### `merge_material_fields`

[Current source L150–157](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:150). **Source-matched prior reconstruction.**

**Input contract:** `merge_material_fields(target: dict[str, Any], fields: dict[str, Any])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `merge_material_fields(target,fields)` recursively merges dicts, appends deep-copied list rows and replaces scalar fields in the page accumulator.

**Direct call expressions:** `deepcopy`; `fields.items`; `isinstance`; `merge_material_fields`; `target.setdefault`; `target.setdefault(key, []).extend`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9e07efb64869b141d28b29125196b82993ccc6fcaeb422b64303875265aa64fe`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-150-157).

### `material_remaining_fields`

[Current source L160–161](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:160). **Source-matched prior reconstruction.**

**Input contract:** `material_remaining_fields(units: list[dict[str, Any]], offset: int)`.

**Output contract:** `dict[str, int]`. Explicit return shapes: `dict(Counter((key for unit in units[offset:] for key in unit)))`.

**Process / meaning:** - `material_remaining_fields(units,offset)` counts remaining top-level unit keys so omitted material stays explicit.

**Direct call expressions:** `Counter`; `dict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1590e6fab5ad75d861c8ce7a1fba67827311ef1cfed15b133076b856102d58a7`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-160-161).

### `fit_material_page`

[Current source L164–191](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:164). **Source-matched prior reconstruction.**

**Input contract:** `fit_material_page(units: list[dict[str, Any]], offset: int, frame: Callable[[dict[str, Any], int], dict[str, Any]], measure: Callable[[dict[str, Any]], int], limit: int)`.

**Output contract:** `tuple[dict[str, Any], int]`. Explicit return shapes: `(result, position)`.

**Process / meaning:** - `fit_material_page(units,offset,frame,measure,limit)` measures full metadata plus fields before advancing. Oversized metadata or one indivisible first record raises SemanticHostDefect. Otherwise it returns the largest complete fitting prefix and next position, without granting delivery credit itself.

**Direct call expressions:** `SemanticHostDefect`; `deepcopy`; `frame`; `len`; `measure`; `merge_material_fields`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticHostDefect`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `57e03d86e9d12ff710f723629e7418413bee5ab6b3eb4a95d43c45d49c8092f4`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-164-191).

### `LearningPhaseControl.paused_checkpoint`

[Current source L204–207](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:204). **Source-matched prior reconstruction.**

**Input contract:** `LearningPhaseControl.paused_checkpoint(self)`.

**Output contract:** `'LearningPhaseControl'`. Explicit return shapes: `self`.

**Process / meaning:** - `LearningPhaseControl.paused_checkpoint()` requires a checkpoint iff budget_paused; ordinary phase reservation cannot impersonate a durable pause.

**Direct call expressions:** `ValueError`; `model_validator`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9ed801f302ea3016948b82b03e37b9af49ee865c034235f50528a3435da8e7bd`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-204-207).

### `material_entries`

[Current source L340–406](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:340). **Source-matched prior reconstruction.**

**Input contract:** `material_entries(request: LearningHypothesisRequest, *, _prepared: dict[str, tuple[_MaterialInput, MaterialEntry]] | None=None)`.

**Output contract:** `dict[str, MaterialEntry]`. Explicit return shapes: `entries`.

**Process / meaning:** - `material_entries(request,_prepared)` reconstructs membership from this request's issued trajectories and active synthesized entries every time. It derives predecessor successors/history membership, projects exact statements and source metadata, and reuses cached immutable projections only for equal complete input tuples. Synthesized records use their owner/rating; observed entries preserve lineage and maintenance relevance. Cache does not authorize foreign question support.

**Direct call expressions:** `MaterialEntry`; `_prepared.get`; `inputs.get`; `inputs.items`; `isinstance`; `item.model_dump`; `set`; `sorted`; `str`; `successors.get`; `successors.setdefault`; `successors.setdefault(entry.predecessor_entry_version_id, set()).add`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 11 repository call-name candidates; roots `{'src': 6, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7d68381e109bdccbb8539d1866b8b62846a7057859a1a3d444b5e3ffaaa2ba1c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-340-406).

### `material_context`

[Current source L409–490](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:409). **Source-matched prior reconstruction.**

**Input contract:** `material_context(request: LearningHypothesisRequest, previous: LearningHypothesisRequest | None=None, *, _entries: dict[str, MaterialEntry] | None=None)`.

**Output contract:** `MaterialContext`. Explicit return shapes: `MaterialContext(read_coverage=request.read_coverage.model_dump(mode='json') if request.read_coverage else None, question_recipients=request.question_recipients, capability_answer=next((p for p in request.source_read_pages if request.capability_need and request.capability_need.answer_evidence_id in p.evidence_ids), None), capability_need=request.capability_need.model_dump(mode='json') if request.ca`.

**Process / meaning:** - `material_context(request,previous,_entries)` derives changed index rows (or all initially), target, issued owners/inquiry/capabilities, source progress and actual remaining Search rounds. It includes exact read receipts/account/prior clauses and selects an answer source page for a capability need. Previous request changes only index presentation; it does not transfer authority.

**Direct call expressions:** `MaterialContext`; `MaterialIndexEntry.model_validate`; `before.get`; `dict.fromkeys`; `entries.get`; `entries.items`; `entry.model_dump`; `learning_source_progress`; `learning_source_progress(request).items`; `len`; `map`; `material_entries`; `next`; `r.model_dump`; `request.capability_need.model_dump`; `request.goal_context.orientation`; `request.read_coverage.model_dump`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 41 repository call-name candidates; roots `{'src': 2, 'tests': 39}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `afb97cd9c1d5cfdc6724a68d838fb6209c3cf06b2672e6cf135b51954f394912`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-409-490).

### `read_material`

[Current source L493–517](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:493). **Source-matched prior reconstruction.**

**Input contract:** `read_material(request: LearningHypothesisRequest, ids: tuple[str, ...], *, _entries: dict[str, MaterialEntry] | None=None)`.

**Output contract:** `MaterialRead`. Explicit return shapes: `candidate`; `result.model_copy(update={'remaining_entry_version_ids': ids[position:]})`; `result`.

**Process / meaning:** - `read_material(request,ids,_entries)` accepts 1..6 distinct issued IDs, rejects unknowns, and returns whole records up to a 24,000-character batch target. One oversized first record is still readable; omitted later IDs are explicit.

**Direct call expressions:** `MaterialRead`; `ValueError`; `candidate.model_copy`; `candidate.model_dump`; `enumerate`; `json.dumps`; `len`; `material_entries`; `result.model_copy`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 12 repository call-name candidates; roots `{'src': 1, 'tests': 11}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `86ccd995837b9c690c5f2004811f7be0fdad2ff334e0cde29cbe95560316723b`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-493-517).

### `LearningMaterialDelivery.__init__`

[Current source L523–550](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:523). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.__init__(self, *, goal_context: dict[str, Any] | None=None, frontier_entries: tuple[LearningFrontierEntry | ActiveSynthesizedEntry, ...]=())`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `LearningMaterialDelivery.__init__(goal_context,frontier_entries)` initializes delivered index/source counters, immutable projection cache, complete frontier body projection and prior Goal/capability view state.

**Direct call expressions:** `MaterialEntry`; `isinstance`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c82d3d134454c0f735996d31c4ca750979207f638ecc4a0d9bc2596a53f7250a`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-523-550).

### `LearningMaterialDelivery.checkpoint_delivery`

[Current source L552–564](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:552). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.checkpoint_delivery(self)`.

**Output contract:** `Callable[[], None]`. Explicit return shapes: `rollback`.

**Process / meaning:** - `LearningMaterialDelivery.checkpoint_delivery()` captures only delivery index/source counters and Goal/capability presentation state, returning rollback without discarding immutable projection cache or canonical research.

**Direct call expressions:** `dict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bdb131632ed2db5510305856326690df3ee1bdc6ab9b848b75972ddd92f879e2`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-552-564).

### `LearningMaterialDelivery.checkpoint_delivery.rollback`

[Current source L559–562](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:559). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.checkpoint_delivery.rollback()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `LearningMaterialDelivery.checkpoint_delivery.rollback()` restores precisely those captured presentation fields after failed delivery.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'scripts': 3, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3cc3c2a01d6098c657cb79af1cc650847ee24a62a1954bd8d6dbc20ea4f475de`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-559-562).

### `LearningMaterialDelivery.known_entry`

[Current source L566–570](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:566). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.known_entry(self, identifier: str)`.

**Output contract:** `MaterialEntry | None`. Explicit return shapes: `entry`.

**Process / meaning:** - `LearningMaterialDelivery.known_entry(identifier)` returns a frontier record or cached projection; knowledge of body is not support eligibility.

**Direct call expressions:** `self._frontier.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4b8aebd0f8fb54509d370bd17df8c6289445ba9f060a10e74c2db02720368763`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-566-570).

### `LearningMaterialDelivery.known_statement`

[Current source L572–574](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:572). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.known_statement(self, identifier: str)`.

**Output contract:** `str | None`. Explicit return shapes: `entry.statement if entry is not None else None`.

**Process / meaning:** - `LearningMaterialDelivery.known_statement(identifier)` extracts that known exact statement or None.

**Direct call expressions:** `self.known_entry`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7bbaa47cfecfb86fdb1146223fead6d0fa3337f2615d473e001831448d4efde0`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-572-574).

### `LearningMaterialDelivery.entries`

[Current source L576–582](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:576). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.entries(self, request: LearningHypothesisRequest)`.

**Output contract:** `dict[str, MaterialEntry]`. Explicit return shapes: `self._entries`.

**Process / meaning:** - `LearningMaterialDelivery.entries(request)` rebuilds entries/context only when the request object changes, using immutable projection cache but current membership.

**Direct call expressions:** `material_context`; `material_entries`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 12 repository call-name candidates; roots `{'src': 8, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7246a56bcbacb28d16ffb82715f15afe834380c66b0e73a8a1a97d87dac52b5a`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-576-582).

### `LearningMaterialDelivery.capability_page`

[Current source L584–613](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:584). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.capability_page(self, page: dict[str, Any], *, exact: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{**page, 'capabilities': [], 'capability_context_update': 'reuse', 'capability_references': [{'capability_id': v.record.capability_id, 'version': v.record.version} for v in views], 'instruction': 'These exact capability records were already delivered. Reuse them; an empty capabilities list here is not an empty catalog. Use exact references to reread complete records, or restore the question only i`; `page`.

**Process / meaning:** - `LearningMaterialDelivery.capability_page(page,exact)` validates native CapabilityView rows and, for nonexact identical previously delivered records, returns empty bodies with explicit reuse refs/instruction. Exact reads retain full records. New visible records extend only presentation history.

**Direct call expressions:** `CapabilityView.model_validate_json`; `all`; `json.dumps`; `known.get`; `known.update`; `known.values`; `page.get`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 2, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2cf7442e213e03a19670a06980ae8ddbbde1406f9680de3a267349e6756a0151`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-584-613).

### `LearningMaterialDelivery.read`

[Current source L615–642](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:615). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.read(self, request: LearningHypothesisRequest, ids: tuple[str, ...], *, conversation_known: bool=False, acquired_trajectories: tuple[LearningTrajectory, ...]=())`.

**Output contract:** `MaterialRead`. Explicit return shapes: `read_material(request, ids, _entries=available)`.

**Process / meaning:** - `LearningMaterialDelivery.read(request,ids,conversation_known,acquired_trajectories)` projects authorized acquired bodies into cache without changing question index/support. Normal reads use current eligibility; the explicit conversation-known path can read retained bodies, still distinct from selected support.

**Direct call expressions:** `material_entries`; `read_material`; `request.model_copy`; `self._prepared.items`; `self.entries`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 753 repository call-name candidates; roots `{'src': 192, 'scripts': 31, 'tests': 518, 'fyralis_evaluation': 1, 'demo': 11}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ea323243caf6f4027d52b7e7ee86b08c1e515b71b0e8edc5b2eab07f74cc54ba`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-615-642).

### `LearningMaterialDelivery.missing_bodies`

[Current source L644–648](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:644). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.missing_bodies(self, request: LearningHypothesisRequest, ids: tuple[str, ...])`.

**Output contract:** `tuple[str, ...]`. Explicit return shapes: `tuple((identifier for identifier in ids if identifier not in available))`.

**Process / meaning:** - `LearningMaterialDelivery.missing_bodies(request,ids)` subtracts current/frontier/cache body membership and returns missing IDs for actual acquisition.

**Direct call expressions:** `self._frontier.keys`; `self._prepared.keys`; `self.entries`; `self.entries(request).keys`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `50f56de8b5e2085f43a52b9547faf4eeb69cd6eae1a81b809d604b47ecb680ae`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-644-648).

### `LearningMaterialDelivery.context`

[Current source L650–710](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:650). **Source-matched prior reconstruction.**

**Input contract:** `LearningMaterialDelivery.context(self, request: LearningHypothesisRequest, *, selected_entry_version_ids: tuple[str, ...]=(), restore: bool=False)`.

**Output contract:** `MaterialContext`. Explicit return shapes: `current.model_copy(update={'selected_entries': selected.entries, 'remaining_selected_entry_version_ids': tuple((identifier for identifier in selected_entry_version_ids if identifier not in inline_ids)), 'capability_context': () if reuse_capabilities else current.capability_context, 'capability_context_update': capability_update, 'goal_context': None if reuse_goal else current.goal_context, 'goal_c`.

**Process / meaning:** - `LearningMaterialDelivery.context(request,selected_entry_version_ids,restore)` refreshes current request, optionally resets receiver presentation history, inlines up to six selected complete entries, emits only changed noninline index rows, tracks source-search append offsets and Goal/capability reuse. It preserves complete eligible IDs and remaining selected bodies. Restore causes replacement/redelivery, not new research or replayed effects.

**Direct call expressions:** `MaterialRead`; `current.model_copy`; `len`; `self._index.clear`; `self._index.get`; `self._index.update`; `self._source_counts.clear`; `self._source_counts.get`; `self.entries`; `self.read`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 136 repository call-name candidates; roots `{'src': 7, 'tests': 129}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cf75fc97ade18c425433bf0fcc6fffd8a21375e31b594e8ff81893a8cc31df3c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_material-650-710).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `MaterialPage`

[Source L72–97](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:72); bases: `BaseModel`.

Lossless pieces of one already-issued response, never a new knowledge claim.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| status | `Literal['material_page']` | `'material_page'` |
| seed_id | `str` | required / no declared default |
| source_tool | `str` | required / no declared default |
| source_is_error | `bool` | `False` |
| fields | `dict[str, Any]` | required / no declared default |
| page | `str` | required / no declared default |
| continuation | `str &#124; None` | required / no declared default |
| complete | `bool` | required / no declared default |
| remaining_fields | `dict[str, int]` | required / no declared default |
| session_time_budget | `dict[str, float] &#124; None` | `None` |
| pending_material | `tuple[dict[str, Any], ...]` | `()` |
| instruction | `str` | `"Read these complete fields and records directly for this question; the host retains the current view, support scope and accepted state. Ordinary page retries reuse delivered fields; view='restore' with the same page choice rereads a lost response without rebuilding the question. Complete records are never cut. A partial array is not a complete catalog or proof of absence. The page envelope has the current session_time_budget. remaining_fields names omitted material. Read needed pages with prepare_learning_question(seed_id, continuation), never by repeating Search, publication or view='restore'. pending_material preserves earlier unfinished views."` |

### `LearningPhaseControl`

[Source L194–207](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:194); bases: `BaseModel`.

Native scheduling acknowledgement, never a material/source read or publication.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| status | `Literal['research_time_reserved_for_goals', 'budget_paused']` | required / no declared default |
| session_time_budget | `dict[str, float]` | required / no declared default |
| instruction | `str` | required / no declared default |
| checkpoint | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |

### `MaterialSourceRead`

[Source L210–219](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:210); bases: `SourceReadPage`.

Native delivery metadata; the durable retrieval page remains unchanged.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| seed_id | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| session_time_budget | `dict[str, float] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| learning_checkpoint | `LearningPhaseControl &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |

### `MaterialIndexEntry`

[Source L222–236](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:222); bases: `BaseModel`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| entry_version_id | `str` | required / no declared default |
| kind | `Literal['observed', 'synthesized']` | required / no declared default |
| object_id | `str` | required / no declared default |
| dimension | `str &#124; None` | required / no declared default |
| capability | `CapabilityAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| state_version | `int &#124; None` | `None` |
| predecessor_entry_version_id | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| superseding_entry_version_ids | `tuple[str, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| history_ids | `tuple[str, ...]` | `()` |
| observation_preview | `str &#124; None` | `None` |
| relevance | `str &#124; None` | `None` |

### `MaterialEntry`

[Source L239–242](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:239); bases: `MaterialIndexEntry`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| statement | `str` | required / no declared default |
| source_lineage_ids | `tuple[str, ...]` | `()` |
| source_metadata | `tuple[dict[str, Any], ...]` | `()` |

### `MaterialContext`

[Source L245–306](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:245); bases: `BaseModel`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| learning_checkpoint | `LearningPhaseControl &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| capability_choices | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| session_time_budget | `dict[str, float] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| status | `Literal['research_time_reserved_for_goals'] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| instruction | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| publication_instructions | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| submission_schema | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| capability_publication_schema | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| question_recipients | `tuple[CapabilityQuestionRecipient, ...] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| capability_answer | `SourceReadPage &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| capability_need | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| capability_review_required | `bool` | `Field(default=False, exclude_if=lambda v: not v)` |
| read_coverage | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| selected_entries | `tuple[MaterialEntry, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| remaining_selected_entry_version_ids | `tuple[str, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| capability_context | `tuple[CapabilityView, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| capability_provider_object_ids | `tuple[str, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| capability_context_update | `Literal['replace', 'reuse'] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| goal_context | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| goal_context_update | `Literal['replace', 'reuse']` | `'replace'` |
| source_search_enabled | `bool` | `False` |
| complete_reads_enabled | `bool` | `False` |
| history_read_receipts | `tuple[dict[str, Any], ...]` | `()` |
| source_read_progress | `tuple[dict[str, Any], ...]` | `()` |
| source_searches | `tuple[SearchResultBundle, ...]` | `()` |
| source_searches_update | `Literal['replace', 'append']` | `'replace'` |
| search_rationales | `tuple[str, ...]` | `()` |
| working_explanation | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| budget_checkpoint | `dict[str, Any] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| seed_id | `str` | required / no declared default |
| question | `str` | required / no declared default |
| why_useful | `str` | required / no declared default |
| target | `MaterialEntry &#124; None` | required / no declared default |
| inquiry | `LearningInvestigationContext &#124; None` | required / no declared default |
| owners | `tuple[LearningOwnerCandidate, ...]` | required / no declared default |
| remaining_new_investigations | `int &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| open_inquiry_candidates | `tuple[dict[str, Any], ...]` | `()` |
| index | `tuple[MaterialIndexEntry, ...]` | required / no declared default |
| truncated_history_ids | `tuple[str, ...]` | required / no declared default |
| remaining_search_rounds | `int &#124; None` | required / no declared default |
| maintenance_source_entry_version_ids | `tuple[str, ...]` | `()` |
| prior_assessed_clauses | `tuple[dict[str, Any], ...]` | `()` |
| index_update | `Literal['replace', 'merge']` | `'replace'` |
| eligible_entry_version_ids | `tuple[str, ...]` | `()` |

### `MaterialRead`

[Source L309–323](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:309); bases: `BaseModel`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| session_time_budget | `dict[str, float] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| learning_checkpoint | `LearningPhaseControl &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| seed_id | `str` | required / no declared default |
| entries | `tuple[MaterialEntry, ...]` | required / no declared default |
| remaining_entry_version_ids | `tuple[str, ...]` | `()` |
| support_eligible_entry_version_ids | `tuple[str, ...] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| instruction | `str &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |

### `MaterialHistoryRead`

[Source L326–332](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:326); bases: `MaterialRead`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| question_recipients | `tuple[CapabilityQuestionRecipient, ...] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| object_id | `str` | required / no declared default |
| after_sequence | `int` | required / no declared default |
| next_after_sequence | `int &#124; None` | required / no declared default |

### `LearningMaterialDelivery`

[Source L520–710](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:520); bases: none.

Reuse index text within one conversation, without sharing question authority.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `PublicationReviewView`

[Source L713–730](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_material.py:713); bases: `BaseModel`.

Read-only acknowledged research plus the only currently open admission decision.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| session_time_budget | `dict[str, float] &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| learning_checkpoint | `LearningPhaseControl &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| phase | `Literal['publication_review']` | required / no declared default |
| seed_id | `str` | required / no declared default |
| question | `str` | required / no declared default |
| acknowledged_response | `dict[str, Any]` | required / no declared default |
| candidates | `tuple[dict[str, Any], ...]` | required / no declared default |
| access_compartments | `tuple[str, ...]` | required / no declared default |
| instruction | `str` | required / no declared default |
| submission_schema | `dict[str, Any]` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_index` | `LearningMaterialDelivery.__init__` | 529 | dict[str, MaterialIndexEntry] | Dict |
| `_prepared` | `LearningMaterialDelivery.__init__` | 530 | dict[str, tuple[_MaterialInput, MaterialEntry]] | Dict |
| `_request` | `LearningMaterialDelivery.__init__` | 531 | LearningHypothesisRequest &#124; None | Constant |
| `_entries` | `LearningMaterialDelivery.__init__` | 532 | dict[str, MaterialEntry] | Dict |
| `_context` | `LearningMaterialDelivery.__init__` | 533 | MaterialContext &#124; None | Constant |
| `_source_counts` | `LearningMaterialDelivery.__init__` | 534 | dict[str, int] | Dict |
| `_frontier` | `LearningMaterialDelivery.__init__` | 535 | unannotated here | DictComp |
| `_goal_context` | `LearningMaterialDelivery.__init__` | 548 | unannotated here | Name |
| `_goal_delivered` | `LearningMaterialDelivery.__init__` | 549 | unannotated here | Compare |
| `_capability_context` | `LearningMaterialDelivery.__init__` | 550 | tuple[CapabilityView, ...] &#124; None | Constant |
| `_source_counts` | `LearningMaterialDelivery.context` | 681 | unannotated here | Call |
| `_goal_context` | `LearningMaterialDelivery.context` | 683 | unannotated here | Attribute |
| `_goal_delivered` | `LearningMaterialDelivery.context` | 684 | unannotated here | Constant |
| `_index` | `LearningMaterialDelivery.checkpoint_delivery.rollback` | 560 | unannotated here | Tuple |
| `_source_counts` | `LearningMaterialDelivery.checkpoint_delivery.rollback` | 560 | unannotated here | Tuple |
| `_goal_context` | `LearningMaterialDelivery.checkpoint_delivery.rollback` | 561 | unannotated here | Tuple |
| `_goal_delivered` | `LearningMaterialDelivery.checkpoint_delivery.rollback` | 561 | unannotated here | Tuple |
| `_capability_context` | `LearningMaterialDelivery.checkpoint_delivery.rollback` | 562 | unannotated here | Name |
| `_entries` | `LearningMaterialDelivery.entries` | 579 | unannotated here | Call |
| `_context` | `LearningMaterialDelivery.entries` | 580 | unannotated here | Call |
| `_request` | `LearningMaterialDelivery.entries` | 581 | unannotated here | Name |
| `_capability_context` | `LearningMaterialDelivery.capability_page` | 612 | unannotated here | Call |
| `_goal_delivered` | `LearningMaterialDelivery.context` | 665 | unannotated here | Constant |
| `_capability_context` | `LearningMaterialDelivery.context` | 666 | unannotated here | Constant |
| `_capability_context` | `LearningMaterialDelivery.context` | 689 | unannotated here | Attribute |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
