# `src/fyralis/retrieval/postgres.py`

**Owner:** Fresh authorized original-source boundary. **Scope:** shared_boundary.

Resolve exact source/page identities and compatible locators with current scope/snapshot/membership checks and complete original bodies/metadata.

Current source: [src/fyralis/retrieval/postgres.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1). SHA256 `d3767fce2f52f2534f2e525134fe3441c56e0dacec18525d3cb3e3911ba9f443`. Whole file 5689 lines; 15 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L05](../03-removal-register.md#L05); [L06](../03-removal-register.md#L06); [L07](../03-removal-register.md#L07). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The file differs from the earlier reconstruction. Changed function bodies are explicitly described below; unchanged descriptions are reused with that limitation.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `PostgresRetrieval._prepare_read`

[Current source L500–502](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:500). **Current function directly inspected for this audit.**

**Input contract:** `PostgresRetrieval._prepare_read(self, cursor: Any, *, in_write_transaction: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Sets the normal read-only repeatable-read transaction policy unless this call or its enclosing operation is already in a write transaction. The branch preserves transaction ownership rather than creating another independent transaction.

**Direct call expressions:** `_read_only_repeatable`; `self._in_write_transaction`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 22 repository call-name candidates; roots `{'src': 22}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6d2fe335f2b4975592f7aaee8030da3a6f2112797b41045a3a921d573979285c`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-prepare-read-500).

### `PostgresRetrieval.search_with_source_pages`

[Current source L915–923](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:915). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `PostgresRetrieval.search_with_source_pages(self, tenant_id: TenantId, principal: PrincipalContext, request: SearchRequest)`.

**Output contract:** `tuple[SearchResultBundle, tuple[SourceReadPage, ...]]`. Explicit return shapes: `(result, pages)`.

**Process / meaning:** Issue canonical page proofs only for explicitly selected, fully emitted sources.

**Direct call expressions:** `self._search`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 1, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `57956676330110bd05e9833f438fd04205660d1509fa2f0c86ef9d819bb9f57a`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-search-with-source-pages-915).

### `PostgresRetrieval.expose`

[Current source L1378–1387](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1378). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `PostgresRetrieval.expose(self, tenant_id: TenantId, principal: PrincipalContext, context: ContextBundle, *, _known_exposure: CanonicalExposure | None=None)`.

**Output contract:** `CanonicalExposure`. Explicit return shapes: `self._expose(tenant_id, principal, context, historical=False, _known_exposure=_known_exposure)`.

**Process / meaning:** Resolve issued handles for trusted runtime code, never for the model.

**Direct call expressions:** `self._expose`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 89 repository call-name candidates; roots `{'src': 18, 'scripts': 8, 'tests': 63}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3741e6a5044e76b49d63fdf993b53d94b5c54e86640b12e7ae2a567c2af2d451`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-expose-1378).

### `PostgresRetrieval.expose_historical`

[Current source L1389–1393](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1389). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `PostgresRetrieval.expose_historical(self, tenant_id: TenantId, principal: PrincipalContext, context: ContextBundle)`.

**Output contract:** `CanonicalExposure`. Explicit return shapes: `self._expose(tenant_id, principal, context, historical=True)`.

**Process / meaning:** Recover frozen mappings; caller must reauthorize every canonical input today.

**Direct call expressions:** `self._expose`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `32f8b0bccb9c28e028a14e0c8fc8e9727af83cecacc7eac2653636bdaf0d4c56`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-expose-historical-1389).

### `PostgresRetrieval._expose`

[Current source L1395–1410](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1395). **Current function directly inspected for this audit.**

**Input contract:** `PostgresRetrieval._expose(self, tenant_id: TenantId, principal: PrincipalContext, context: ContextBundle, *, historical: bool, _known_exposure: CanonicalExposure | None=None)`.

**Output contract:** `CanonicalExposure`. Explicit return shapes: `self._expose_many(tenant_id, principal, (context,), historical=historical, _known_exposure=_known_exposure)[0]`.

**Process / meaning:** Delegates a single ContextBundle to the existing multi-context exposure resolver with the same tenant, principal, historical flag and optional already-known exposure, returning the first exact mapping. Exposure mapping alone is not a reusable current permission verdict.

**Direct call expressions:** `self._expose_many`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b95b0b4243c72daaf06febfa108aca6bc0e403755a1645676af24b7ba793f185`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-expose-1395).

### `PostgresRetrieval._expose_many`

[Current source L1412–1484](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1412). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `PostgresRetrieval._expose_many(self, tenant_id: TenantId, principal: PrincipalContext, contexts: tuple[ContextBundle, ...], *, historical: bool, _known_exposure: CanonicalExposure | None=None)`.

**Output contract:** `tuple[CanonicalExposure, ...]`. Explicit return shapes: `tuple((results[i] for i in range(len(contexts))))`.

**Process / meaning:** Read a shared frozen namespace once, retaining each context's own projection.

**Direct call expressions:** `EvidenceId`; `ObjectId`; `PropositionId`; `RetrievalHandleError`; `_canonical_exposure_from_state`; `_load_candidate_state`; `_resolve_context_handles`; `_same_tenant`; `_validate_snapshot`; `connection.cursor`; `connection.transaction`; `context.snapshot.model_dump_json`; `dict.fromkeys`; `enumerate`; `frozenset`; `groups.setdefault`; `groups.setdefault(context.snapshot.model_dump_json(), []).append`; `groups.values`; `len`; `range`; `self._connect`; `self._prepare_read`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RetrievalHandleError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0c0e239bc9ea2941f4a07deee0991cf99e56a2a664955a8e8d7a8fc69df65ab0`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-expose-many-1412).

### `PostgresRetrieval._resolve_source_read`

[Current source L1643–1681](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1643). **Current delta reviewed.**

**Input contract:** `PostgresRetrieval._resolve_source_read(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, source_locator: str, *, historical: bool=False, _cursor: Any=None)`.

**Output contract:** `tuple[str, tuple[EvidenceId, ...]]`. Explicit return shapes: `resolve(_cursor)`; `resolve(cursor)`.

**Process / meaning:** Resolves a source read with optional already-validated snapshot/connection inputs for a single fresh batch. Exact source identity/body and current visibility semantics remain; this is not a permission cache.

**Direct call expressions:** `SearchAnchorSet`; `SearchRequest`; `_same_tenant`; `_validate_snapshot`; `connection.cursor`; `connection.transaction`; `resolve`; `self._connect`; `self._prepare_read`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `641e073afa8357968c7af13b42f9709d36c6f22aaedf027f95a8d7336b8fd9da`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-resolve-source-read-1643).

### `PostgresRetrieval._resolve_source_read.resolve`

[Current source L1661–1668](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1661). **Current delta reviewed.**

**Input contract:** `PostgresRetrieval._resolve_source_read.resolve(cursor: Any)`.

**Output contract:** `tuple[str, tuple[EvidenceId, ...]]`. Explicit return shapes: `(source_scopes[source_locator], source_members[source_locator])`.

**Process / meaning:** Uses the chosen transaction/connection to resolve the requested exact/compatible source with current membership data supplied by the enclosing fresh batch. It is scoped reuse within that operation, not across authority boundaries.

**Direct call expressions:** `_exact_source_reads`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 541 repository call-name candidates; roots `{'src': 48, 'scripts': 325, 'tests': 163, 'fyralis_evaluation': 2, 'demo': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ed352e1067d8aa16639b8edf81bb96325e5a3738c2e79cd42a0049162d329971`.

### `PostgresRetrieval.read_source_page`

[Current source L1683–1705](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1683). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `PostgresRetrieval.read_source_page(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, source_locator: str, *, offset: int | None=0, _issued_pages: tuple[SourceReadPage, ...] | None=None)`.

**Output contract:** `SourceReadPage`. Explicit return shapes: `self._read_resolved_source_page(tenant_id, principal, snapshot, source_locator, source_scope_id, ordered, offset=offset, _issued_pages=_issued_pages)`.

**Process / meaning:** Read an exact document/root/comment scope without ranked-result or section cuts.

**Direct call expressions:** `ValueError`; `self._read_resolved_source_page`; `self._resolve_source_read`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 50 repository call-name candidates; roots `{'src': 2, 'tests': 48}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b1f736497dc74275977df3eb7834b037f42205580dce72a5349452a326f682bb`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-read-source-page-1677).

### `PostgresRetrieval.reauthorize_source_pages`

[Current source L1707–1756](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1707). **Current delta reviewed.**

**Input contract:** `PostgresRetrieval.reauthorize_source_pages(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, pages: tuple[SourceReadPage, ...], *, historical: bool=False)`.

**Output contract:** `Iterator[SourceReadPage]`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Validates the exact source-page request batch with one fresh snapshot and current membership union in a transaction, returning the same scoped page authorizations. Withdrawal between operations must still invalidate access.

**Direct call expressions:** `EvidenceLedger`; `EvidenceLedger(self._connect).visible_ids`; `RetrievalNotFound`; `RetrievalStaleSnapshot`; `_same_tenant`; `_validate_snapshot`; `connection.cursor`; `connection.transaction`; `dict.fromkeys`; `frozenset`; `resolved.values`; `self._connect`; `self._prepare_read`; `self._read_resolved_source_page`; `self._resolve_source_read`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RetrievalNotFound`, `RetrievalStaleSnapshot`.

**Connections:** 5 repository call-name candidates; roots `{'src': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0eccac2ec61999c710dc89618e443e272275735e80f1c4d0101690170481a482`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-reauthorize-source-pages-1701).

### `PostgresRetrieval._read_resolved_source_page`

[Current source L1758–1815](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:1758). **Current function directly inspected for this audit.**

**Input contract:** `PostgresRetrieval._read_resolved_source_page(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, source_locator: str, source_scope_id: str, ordered: tuple[EvidenceId, ...], *, offset: int | None, _issued_pages: tuple[SourceReadPage, ...] | None)`.

**Output contract:** `SourceReadPage`. Explicit return shapes: `page.model_copy(update={'source_locator': source_locator, 'source_scope_id': source_scope_id})`; `_source_page(tenant_id, snapshot, source_locator, ordered, offset, lambda selected: self.hydrate_evidence(tenant_id, principal, snapshot, selected), source_scope_id=source_scope_id)`.

**Process / meaning:** Uses already resolved current membership and ordered Evidence IDs. Enforces the exact next offset unless re-reading an already issued page, then reuses a previously issued complete body only when snapshot, offset, total count and selected Evidence IDs match. Otherwise hydrates the selected source page normally. Alias navigation can change locator/scope spelling without granting another source or fabricating a read.

**Direct call expressions:** `ValueError`; `_source_page`; `any`; `len`; `page.model_copy`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f1ada2ac7bd478884e84e6fa69f465cbe2474d30c84883e511660d80167b17e5`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-postgresretrieval-read-resolved-source-page-1740).

### `_validate_snapshot`

[Current source L2882–2920](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:2882). **Current function directly inspected for this audit.**

**Input contract:** `_validate_snapshot(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, *, historical: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Rejects changed principal policy/access-scope digest, requested cutoffs/catalog versions beyond the currently available snapshot, and changed document entitlement version for non-historical exposure. Historical mappings still require current input authorization at their consuming boundary; this check does not itself authorize all source bodies.

**Direct call expressions:** `RetrievalStaleSnapshot`; `_access_scope_digest`; `_freeze_snapshot`; `any`; `zip`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RetrievalStaleSnapshot`.

**Connections:** 12 repository call-name candidates; roots `{'src': 12}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `73c56d653a1860026ede056a90b22a42c23e9afd4cc495eba87037bce7ed8073`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-validate-snapshot-2864).

### `_source_page`

[Current source L3217–3253](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:3217). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_source_page(tenant_id: TenantId, snapshot: RetrievalSnapshot, source_locator: str, ordered: tuple[EvidenceId, ...], offset: int, hydrate: Callable[[tuple[EvidenceId, ...]], EvidenceHydration], *, source_scope_id: str | None=None)`.

**Output contract:** `SourceReadPage`. Explicit return shapes: `SourceReadPage(source_locator=source_locator, source_scope_id=source_scope_id, snapshot=snapshot, offset=offset, total_records=len(ordered), next_offset=end if end < len(ordered) else None, evidence_ids=selected, context=context)`.

**Process / meaning:** One page definition for direct reads and acquisition-time coverage proofs.

**Direct call expressions:** `SourceReadPage`; `ValueError`; `_handle`; `context.model_copy`; `context.model_dump_json`; `hydrate`; `len`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5c7f13da2011caa0102be854e29dfd138c61ec4fdedadbe11b46d534c7226f7a`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-source-page-3199).

### `_exact_source_reads`

[Current source L3275–3573](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:3275). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_exact_source_reads(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, request: SearchRequest, *, complete: bool=False, source_scopes: dict[str, str] | None=None, source_members: dict[str, tuple[EvidenceId, ...]] | None=None)`.

**Output contract:** `tuple[dict[str, tuple[RunHandle, ...]], frozenset[str]]`. Explicit return shapes: `(result, frozenset(unavailable))`.

**Process / meaning:** Resolve explicit direct reads without treating arbitrary URLs as authority.

**Direct call expressions:** `'-?'.join`; `EvidenceId`; `RetrievalHandleError`; `RetrievalNotFound`; `_handle`; `_notion_page_id`; `citing_match.group`; `citing_match.group(1).casefold`; `cursor.execute`; `cursor.fetchall`; `dict.fromkeys`; `evidence_read.group`; `frozenset`; `hashlib.sha256`; `hashlib.sha256(json.dumps([str(tenant_id), request.snapshot.model_dump(mode='json'), root['source_instance_id'], root.get('scope_locator', root['source_locator'])], sort_keys=True, separators=(',', ':')).encode()).hexdigest`; `issued_evidence.get`; `json.dumps`; `json.dumps([str(tenant_id), request.snapshot.model_dump(mode='json'), root['source_instance_id'], root.get('scope_locator', root['source_locator'])], sort_keys=True, separators=(',', ':')).encode`; `len`; `match.group`; `re.escape`; `re.findall`; `re.fullmatch`; `reads.append`; `reference.partition`; `reference.partition('#')[2].startswith`; `request.snapshot.model_dump`; `result.get`; `root.get`; `sections.sort`; `selected.extend`; `set`; `sorted`; `str`; `topic.casefold`; `tuple`; `unavailable.add`; `{'issues': 'jira', 'messages': 'slack', 'documents': 'document'}.get`.

**Persistent relation candidates:** `evidence.document_head_transitions`, `evidence.document_revision_sections`, `evidence.document_revisions`, `evidence.items`, `evidence.source_descriptors`. No literal SQL mutation detected in this body.

**Local explicit raises:** `RetrievalHandleError`, `RetrievalNotFound`.

**Connections:** 4 repository call-name candidates; roots `{'src': 3, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `eff94405bb6afb58ec2bde7a2111bc40a582d529a5b9cb2c6b830d0b38b9c0fa`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-exact-source-reads-3257).

### `_same_tenant`

[Current source L5673–5675](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/retrieval/postgres.py:5673). **Current function directly inspected for this audit.**

**Input contract:** `_same_tenant(tenant_id: TenantId, principal: PrincipalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Rejects a tenant different from the principal tenant using RetrievalNotFound. No cross-tenant body or identity is exposed.

**Direct call expressions:** `RetrievalNotFound`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RetrievalNotFound`.

**Connections:** 14 repository call-name candidates; roots `{'src': 14}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0fcd08cf04d150ebfec0de5fb3f06a20a8033b594b03b6ba9c72844ebeaa5462`. [Prior detailed dossier](../../../system-reconstruction/semantic/05-retrieval.md#postgres-same-tenant-5655).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
