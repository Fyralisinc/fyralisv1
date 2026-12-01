# `src/fyralis/semantic_loop/capability_store.py`

**Owner:** Capability versions and publication. **Scope:** learning_and_direct_collaborator.

Own idempotent/CAS publication and exact saved input provenance; freshly authorize visible records and nested original dependencies.

Current source: [src/fyralis/semantic_loop/capability_store.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:1). SHA256 `92960dab5101c83177ceeff43528f13f63327ba365da363d5c5922740c631b9d`. Whole file 992 lines; 20 selected functions and 3 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L05](../03-removal-register.md#L05); [L10](../03-removal-register.md#L10). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `PostgresCapabilityStore.__init__`

[Current source L71–87](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:71). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.__init__(self, connect: ConnectionFactory, authorize_basis: BasisAuthorizer)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `PostgresCapabilityStore.__init__` installs connection and basis-authorizer callbacks; ContextVars hold current authorized publication set, typed records, fresh stamps and review results. A locked OrderedDict retains at most 64 prepared immutable receipts across operations.

**Direct call expressions:** `ContextVar`; `OrderedDict`; `RLock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0aba664cafa83be03fab6fb023664f36dbda1239269e4ea95cac3e30b950ac3b`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-__init__).

### `PostgresCapabilityStore._clear_boundary`

[Current source L89–97](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:89). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._clear_boundary(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_clear_boundary` clears all four current-operation dictionaries/sets if active. `authorization_boundary` reuses an existing uninterrupted boundary; any nested BaseException clears tentative authorization/records before rethrow. A new boundary sets all ContextVars and restores tokens on exit, preventing scope leakage.

**Direct call expressions:** `self._authorized.get`; `self._records.get`; `self._reviews.get`; `self._stamps.get`; `value.clear`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1c5819a2ca8e198c2f84ec7c50049c1ae7030255869b5ce4fd8191d1c41756cf`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_clear_boundary).

### `PostgresCapabilityStore.authorization_boundary`

[Current source L100–123](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:100). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.authorization_boundary(self)`.

**Output contract:** `Iterator[set[str]]`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_clear_boundary` clears all four current-operation dictionaries/sets if active. `authorization_boundary` reuses an existing uninterrupted boundary; any nested BaseException clears tentative authorization/records before rethrow. A new boundary sets all ContextVars and restores tokens on exit, preventing scope leakage.

**Direct call expressions:** `self._authorized.get`; `self._authorized.reset`; `self._authorized.set`; `self._clear_boundary`; `self._records.reset`; `self._records.set`; `self._reviews.reset`; `self._reviews.set`; `self._stamps.reset`; `self._stamps.set`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 61 repository call-name candidates; roots `{'src': 34, 'tests': 27}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8d54d5df29ae13cd3f7612683889e8458ab6569208ab19fc1357a55a7e039870`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-authorization_boundary).

### `PostgresCapabilityStore._receipt_stamp`

[Current source L126–130](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:126). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._receipt_stamp(row: dict[str, Any])`.

**Output contract:** `tuple[Any, ...]`. Explicit return shapes: `tuple((row[name] for name in ('publication_id', 'basis_cutoff', 'basis_digest', 'receipt_fingerprint')))`.

**Process / meaning:** - `_receipt_stamp` extracts publication ID, basis cutoff/digest and receipt fingerprint. `_prime_receipt_stamps` gathers just requested references not yet checked in this operation; prepared receipts provide dependency hints only. It follows prepared authorizer's capability-reference hints, reads fresh member/publication fingerprints in a batched SQL frontier, hashes each publication once, and rejects changed stamps within a boundary. Matching immutable stamps/member fingerprints reuse prepared reconstruction; missing references become explicit None. Cold references deliberately skip preliminary header read and use the full native read instead.

**Direct call expressions:** `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3e566855b0addbb318e9ad05b7e446c3556e93aecfa5aace0463b7ca225b33ad`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_receipt_stamp).

### `PostgresCapabilityStore._prime_receipt_stamps`

[Current source L132–221](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:132). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._prime_receipt_stamps(self, principal: PrincipalContext, references: Iterable[CapabilityReference])`.

**Output contract:** `_FreshReceiptStamps`. Explicit return shapes: `fresh`; `fresh`; `fresh`.

**Process / meaning:** - `_receipt_stamp` extracts publication ID, basis cutoff/digest and receipt fingerprint. `_prime_receipt_stamps` gathers just requested references not yet checked in this operation; prepared receipts provide dependency hints only. It follows prepared authorizer's capability-reference hints, reads fresh member/publication fingerprints in a batched SQL frontier, hashes each publication once, and rejects changed stamps within a boundary. Matching immutable stamps/member fingerprints reuse prepared reconstruction; missing references become explicit None. Cold references deliberately skip preliminary header read and use the full native read instead.

**Direct call expressions:** `SemanticRunConflict`; `_FreshReceiptStamps`; `available.get`; `available.update`; `available.values`; `connection.cursor`; `cursor.execute`; `cursor.execute("WITH wanted AS MATERIALIZED (SELECT v.capability_id,v.version,v.publication_id,encode(sha256(convert_to(v.record::text,'UTF8')),'hex') AS record_fingerprint FROM semantic_runs.capability_versions v WHERE v.tenant_id=%s AND v.scope_digest=%s AND (v.capability_id,v.version) IN (SELECT * FROM unnest(%s::text[],%s::bigint[]))), receipts AS MATERIALIZED (SELECT p.publication_id,p.basis_cutoff,p.basis_digest,CASE WHEN p.publication_id=ANY(%s::text[]) THEN NULL ELSE encode(sha256(convert_to(jsonb_build_array(p.request,p.context,p.records,p.conversation_prefix)::text,'UTF8')),'hex') END AS receipt_fingerprint FROM semantic_runs.capability_publications p WHERE p.tenant_id=%s AND p.scope_digest=%s AND p.publication_id IN (SELECT publication_id FROM wanted)) SELECT wanted.*,receipts.basis_cutoff,receipts.basis_digest,receipts.receipt_fingerprint FROM wanted JOIN receipts USING(publication_id)", (*scope[:2], [ref[0] for ref in needed], [ref[1] for ref in needed], list(fresh.publications), *scope[:2])).fetchall`; `dict.fromkeys`; `fresh.publications.get`; `fresh.references.setdefault`; `getattr`; `list`; `members.get`; `needed.append`; `pending.extend`; `pending.pop`; `prepared.member_fingerprints.get`; `principal.model_dump_json`; `scopes.setdefault`; `seen.add`; `self._connect`; `self._receipt_stamp`; `self._receipts.items`; `self._scope`; `self._stamps.get`; `set`; `tuple`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticRunConflict`.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `685ad5756cd3d301386f3670f38d87aad5d587421faf66db59db7926681fe71b`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_prime_receipt_stamps).

### `PostgresCapabilityStore._verified_receipt`

[Current source L223–334](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:223). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._verified_receipt(self, principal: PrincipalContext, reference: CapabilityReference)`.

**Output contract:** `_VerifiedReceipt`. Explicit return shapes: `cached`; `receipt`.

**Process / meaning:** - `_verified_receipt` primes headers and denies explicit absence. Equal fresh stamp and member fingerprint may reuse immutable prepared receipt, moving LRU entry; mismatch discards stale preparation. Cold/full SQL joins version/publication and fingerprints every sibling member's stored record. It verifies stable fresh receipt, basis digest of request/context/records/prefix and membership of requested record, decodes every member and constructs the immutable preparation. It populates per-operation reference headers/prepared data, including absent/corrupt sibling state. This verifies custody, not access rights.

**Direct call expressions:** `CapabilityRecord.model_validate_json`; `PermissionError`; `SemanticRunConflict`; `_VerifiedReceipt`; `cached.member_fingerprints.get`; `connection.cursor`; `cursor.execute`; `cursor.execute("SELECT v.record,p.*,encode(sha256(convert_to(v.record::text,'UTF8')),'hex') AS record_fingerprint,encode(sha256(convert_to(jsonb_build_array(p.request,p.context,p.records,p.conversation_prefix)::text,'UTF8')),'hex') AS receipt_fingerprint,(SELECT jsonb_agg(jsonb_build_array(item->>'capability_id',item->'version',encode(sha256(convert_to(item::text,'UTF8')),'hex'),member.publication_id,encode(sha256(convert_to(member.record::text,'UTF8')),'hex'))) FROM jsonb_array_elements(CASE WHEN jsonb_typeof(p.records)='array' THEN p.records ELSE '[]'::jsonb END) item LEFT JOIN semantic_runs.capability_versions member ON member.tenant_id=p.tenant_id AND member.scope_digest=p.scope_digest AND member.capability_id=item->>'capability_id' AND member.version=CASE WHEN jsonb_typeof(item->'version')='number' THEN CASE WHEN (item->>'version')::numeric BETWEEN 1 AND 9223372036854775807 AND trunc((item->>'version')::numeric)=(item->>'version')::numeric THEN (item->>'version')::numeric::bigint END END) AS member_fingerprints FROM semantic_runs.capability_versions v JOIN semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s AND v.version=%s", (*scope[:2], reference.capability_id, reference.version)).fetchone`; `dict`; `fresh.prepared.get`; `fresh.publications.get`; `fresh.references.get`; `fresh.references.setdefault`; `json.dumps`; `principal.model_dump_json`; `self._basis_digest`; `self._connect`; `self._prime_receipt_stamps`; `self._receipt_stamp`; `self._receipts.get`; `self._receipts.move_to_end`; `self._receipts.pop`; `self._scope`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `SemanticRunConflict`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `338a13006708b9f8b73cda4fd089dfa21f2aa32d6c0783b78c92a5d2e7328a8f`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_verified_receipt).

### `PostgresCapabilityStore._basis_digest`

[Current source L337–347](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:337). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._basis_digest(request: dict[str, Any], context: dict[str, Any], records: list[dict[str, Any]], prefix: dict[str, Any])`.

**Output contract:** `str`. Explicit return shapes: `hashlib.sha256(json.dumps([request, context, records, prefix], sort_keys=True, separators=(',', ':')).encode()).hexdigest()`.

**Process / meaning:** - `_basis_digest` hashes sorted compact JSON of request/context/records/conversation prefix. `_scope` returns tenant/access digest.

**Direct call expressions:** `hashlib.sha256`; `hashlib.sha256(json.dumps([request, context, records, prefix], sort_keys=True, separators=(',', ':')).encode()).hexdigest`; `json.dumps`; `json.dumps([request, context, records, prefix], sort_keys=True, separators=(',', ':')).encode`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 4, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ee1dad8f217a0967cc8328b7ba1f132e1f9105d01c1076e1bcb9ff4ccd5b405b`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_basis_digest).

### `PostgresCapabilityStore._scope`

[Current source L349–350](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:349). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._scope(self, principal: PrincipalContext)`.

**Output contract:** `tuple[str, str]`. Explicit return shapes: `(str(principal.tenant_id), _access_scope_digest(principal))`.

**Process / meaning:** - `_basis_digest` hashes sorted compact JSON of request/context/records/conversation prefix. `_scope` returns tenant/access digest.

**Direct call expressions:** `_access_scope_digest`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 30 repository call-name candidates; roots `{'src': 23, 'scripts': 2, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9281b88702bc86e3cc7dc93409bd10484eda52432a22aa953ccf82fcb7af6408`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_scope).

### `PostgresCapabilityStore.current`

[Current source L352–362](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:352). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.current(self, principal: PrincipalContext, capability_id: str)`.

**Output contract:** `CapabilityView`. Explicit return shapes: `self.get(principal, CapabilityReference(capability_id=capability_id, version=row[0]))`.

**Process / meaning:** - `current` reads max scoped capability version then calls authorized `get`, denying absent. `get` creates/reuses a fresh boundary and deep-copies returned view. `get_many` primes a group once, reads each exact ref through `_get` and deep-copies results. - `_get` first validates fresh receipt/member stamp and optional evidence cutoff. Within only this boundary, a publication's full input is authorized once: a prepared authorizer is rerun with principal or `_authorize_basis` reconstructs/checks the saved full request/context/prefix and may return a reusable pure plan. Only successful authorization marks publication checked; prepared plans enter bounded LRU, not permission decisions. Exact record is then retained operation-locally. review=False returns it directly. Review detects support-State successors outside the already-reviewed assessment/definition basis, marks supporting_state_changed, and compares every component's cutoff-bounded current record with the exact pinned prior record. It releases SQL connection before recursive child reads. Missing component, changed definition/retired child, stale descendant and composition cycles yield explicit review reasons. Stack/taint prevents caching cycle-dependent views; acyclic review results may be shared inside the same boundary. Record access and present suitability remain distinct.

**Direct call expressions:** `CapabilityReference`; `PermissionError`; `connection.execute`; `connection.execute('SELECT max(version) FROM semantic_runs.capability_versions WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s', (*self._scope(principal), capability_id)).fetchone`; `self._connect`; `self._scope`; `self.get`.

**Persistent relation candidates:** `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 507 repository call-name candidates; roots `{'src': 52, 'scripts': 37, 'tests': 416, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c1eda9934b6d0687ce135a0029cb2e7c49586bbdab83040f35a1636c4dd21a51`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-current).

### `PostgresCapabilityStore.get`

[Current source L364–375](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:364). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.get(self, principal: PrincipalContext, reference: CapabilityReference, *, cutoff: int | None=None, review: bool=True)`.

**Output contract:** `CapabilityView`. Explicit return shapes: `self._get(principal, reference, cutoff=cutoff, review=review).model_copy(deep=True)`.

**Process / meaning:** - `current` reads max scoped capability version then calls authorized `get`, denying absent. `get` creates/reuses a fresh boundary and deep-copies returned view. `get_many` primes a group once, reads each exact ref through `_get` and deep-copies results. - `_get` first validates fresh receipt/member stamp and optional evidence cutoff. Within only this boundary, a publication's full input is authorized once: a prepared authorizer is rerun with principal or `_authorize_basis` reconstructs/checks the saved full request/context/prefix and may return a reusable pure plan. Only successful authorization marks publication checked; prepared plans enter bounded LRU, not permission decisions. Exact record is then retained operation-locally. review=False returns it directly. Review detects support-State successors outside the already-reviewed assessment/definition basis, marks supporting_state_changed, and compares every component's cutoff-bounded current record with the exact pinned prior record. It releases SQL connection before recursive child reads. Missing component, changed definition/retired child, stale descendant and composition cycles yield explicit review reasons. Stack/taint prevents caching cycle-dependent views; acyclic review results may be shared inside the same boundary. Record access and present suitability remain distinct.

**Direct call expressions:** `self._get`; `self._get(principal, reference, cutoff=cutoff, review=review).model_copy`; `self.authorization_boundary`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5524 repository call-name candidates; roots `{'src': 2885, 'scripts': 879, 'tests': 1329, 'fyralis_evaluation': 425, 'demo': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6cea300eb1392f148fbcb4e457834d899e8fbbf8cf0306677fec52161373b4e8`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-get).

### `PostgresCapabilityStore.get_many`

[Current source L377–392](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:377). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.get_many(self, principal: PrincipalContext, references: Iterable[CapabilityReference], *, cutoff: int | None=None, review: bool=True)`.

**Output contract:** `tuple[CapabilityView, ...]`. Explicit return shapes: `tuple((self._get(principal, ref, cutoff=cutoff, review=review).model_copy(deep=True) for ref in references))`.

**Process / meaning:** - `current` reads max scoped capability version then calls authorized `get`, denying absent. `get` creates/reuses a fresh boundary and deep-copies returned view. `get_many` primes a group once, reads each exact ref through `_get` and deep-copies results. - `_get` first validates fresh receipt/member stamp and optional evidence cutoff. Within only this boundary, a publication's full input is authorized once: a prepared authorizer is rerun with principal or `_authorize_basis` reconstructs/checks the saved full request/context/prefix and may return a reusable pure plan. Only successful authorization marks publication checked; prepared plans enter bounded LRU, not permission decisions. Exact record is then retained operation-locally. review=False returns it directly. Review detects support-State successors outside the already-reviewed assessment/definition basis, marks supporting_state_changed, and compares every component's cutoff-bounded current record with the exact pinned prior record. It releases SQL connection before recursive child reads. Missing component, changed definition/retired child, stale descendant and composition cycles yield explicit review reasons. Stack/taint prevents caching cycle-dependent views; acyclic review results may be shared inside the same boundary. Record access and present suitability remain distinct.

**Direct call expressions:** `self._get`; `self._get(principal, ref, cutoff=cutoff, review=review).model_copy`; `self._prime_receipt_stamps`; `self.authorization_boundary`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 79 repository call-name candidates; roots `{'src': 18, 'tests': 60, 'fyralis_evaluation': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5cb06811429a926ad9373044a83510cd44dfd826bdb516e82be670ccfbb8c5d3`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-get_many).

### `PostgresCapabilityStore._get`

[Current source L394–575](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:394). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._get(self, principal: PrincipalContext, reference: CapabilityReference, *, cutoff: int | None=None, review: bool=True, _review_stack: set[str] | None=None, _review_taint: list[bool] | None=None)`.

**Output contract:** `CapabilityView`. Explicit return shapes: `CapabilityView(record=record)`; `CapabilityView(record=record, needs_review=True, review_reasons=('component_cycle',))`; `reviews[review_key]`; `result`.

**Process / meaning:** - `current` reads max scoped capability version then calls authorized `get`, denying absent. `get` creates/reuses a fresh boundary and deep-copies returned view. `get_many` primes a group once, reads each exact ref through `_get` and deep-copies results. - `_get` first validates fresh receipt/member stamp and optional evidence cutoff. Within only this boundary, a publication's full input is authorized once: a prepared authorizer is rerun with principal or `_authorize_basis` reconstructs/checks the saved full request/context/prefix and may return a reusable pure plan. Only successful authorization marks publication checked; prepared plans enter bounded LRU, not permission decisions. Exact record is then retained operation-locally. review=False returns it directly. Review detects support-State successors outside the already-reviewed assessment/definition basis, marks supporting_state_changed, and compares every component's cutoff-bounded current record with the exact pinned prior record. It releases SQL connection before recursive child reads. Missing component, changed definition/retired child, stale descendant and composition cycles yield explicit review reasons. Stack/taint prevents caching cycle-dependent views; acyclic review results may be shared inside the same boundary. Record access and present suitability remain distinct.

**Direct call expressions:** `CapabilityRecord.model_validate_json`; `CapabilityReference`; `CapabilityView`; `PermissionError`; `authorized.add`; `basis.update`; `bool`; `capability_observations`; `components.append`; `connection.cursor`; `cursor.execute`; `cursor.execute('SELECT 1 FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND predecessor_version_id=ANY(%s) AND NOT entry_version_id=ANY(%s) AND (%s::bigint IS NULL OR NOT EXISTS(SELECT 1 FROM evidence.items e WHERE e.tenant_id=%s AND e.evidence_id=ANY(basis_evidence_ids) AND e.evidence_sequence>%s)) LIMIT 1', (str(principal.tenant_id), sorted(basis), sorted(basis), cutoff, str(principal.tenant_id), cutoff)).fetchone`; `cursor.execute('SELECT record FROM semantic_runs.capability_versions WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version=%s', (*self._scope(principal), step.component.capability_id, step.component.version)).fetchone`; `cursor.execute('SELECT v.record FROM semantic_runs.capability_versions v JOIN semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s AND (%s::bigint IS NULL OR p.basis_cutoff<=%s) ORDER BY version DESC LIMIT 1', (*self._scope(principal), step.component.capability_id, cutoff, cutoff)).fetchone`; `fresh.references.get`; `json.dumps`; `len`; `principal.model_dump_json`; `reasons.append`; `receipt.authorize`; `records.get`; `self._authorize_basis`; `self._authorized.get`; `self._connect`; `self._get`; `self._prime_receipt_stamps`; `self._receipts.move_to_end`; `self._receipts.popitem`; `self._records.get`; `self._reviews.get`; `self._scope`; `self._verified_receipt`; `set`; `sorted`; `stack.add`; `stack.remove`; `str`; `tuple`.

**Persistent relation candidates:** `evidence.items`, `semantic_runs.capability_publications`, `semantic_runs.capability_versions`, `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 13 repository call-name candidates; roots `{'src': 12, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `68ef49ddd37c434cbdb32da549df66c720f76d06681c18cac676a3301b1f087b`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_get).

### `PostgresCapabilityStore.authorize_publication`

[Current source L577–591](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:577). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.authorize_publication(self, principal: PrincipalContext, publication_id: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `authorize_publication` finds scoped publication, takes its first exact member and reads review=False, thereby authorizing the publication's complete input. `authorize_views` reauthorizes each exact reference with optional cutoff in one boundary and requires stored records equal caller-saved records, not just IDs.

**Direct call expressions:** `CapabilityRecord.model_validate_json`; `CapabilityReference`; `PermissionError`; `connection.execute`; `connection.execute('SELECT records FROM semantic_runs.capability_publications WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s', (*self._scope(principal), publication_id)).fetchone`; `json.dumps`; `self._connect`; `self._scope`; `self.get`.

**Persistent relation candidates:** `semantic_runs.capability_publications`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `73aee6ec55fe99c932ddd3c237397cad1d1ab50975c04f0b30dc2f696742e4aa`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-authorize_publication).

### `PostgresCapabilityStore.authorize_views`

[Current source L593–614](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:593). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.authorize_views(self, principal: PrincipalContext, views: Iterable[CapabilityView], *, cutoff: int | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `authorize_publication` finds scoped publication, takes its first exact member and reads review=False, thereby authorizing the publication's complete input. `authorize_views` reauthorizes each exact reference with optional cutoff in one boundary and requires stored records equal caller-saved records, not just IDs.

**Direct call expressions:** `CapabilityReference`; `PermissionError`; `self._get`; `self._prime_receipt_stamps`; `self.authorization_boundary`; `tuple`; `zip`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 4 repository call-name candidates; roots `{'src': 3, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f76ef0e4976abe6ac78bda39026e879b24d75c643c148a057a6d1691fd0e1164`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-authorize_views).

### `PostgresCapabilityStore._state_evidence_ids`

[Current source L616–631](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:616). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._state_evidence_ids(self, cursor: Any, principal: PrincipalContext, identifiers: set[str])`.

**Output contract:** `set[str]`. Explicit return shapes: `{str(identifier) for row in rows for identifier in _entry_support_closure(cursor, principal.tenant_id, row, ancestors)[0]}`.

**Process / meaning:** - `_state_evidence_ids` loads selected State entries, computes support ancestors/closure and unions original Evidence. `source_evidence_ids` first authorizes full views, collects assessment/step/handoff/episode State refs and returns sorted original Evidence leads; leads do not replace complete publication authorization.

**Direct call expressions:** `_entry_support_closure`; `_support_ancestors`; `cursor.execute`; `cursor.execute('SELECT * FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND entry_version_id=ANY(%s)', (str(principal.tenant_id), sorted(identifiers))).fetchall`; `sorted`; `str`.

**Persistent relation candidates:** `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `60a73f43d09e6b9388de3c03e88b0a898b2f5f0226314ca57a5678c702bb245f`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_state_evidence_ids).

### `PostgresCapabilityStore.source_evidence_ids`

[Current source L633–652](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:633). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.source_evidence_ids(self, principal: PrincipalContext, views: tuple[CapabilityView, ...])`.

**Output contract:** `tuple[EvidenceId, ...]`. Explicit return shapes: `tuple((EvidenceId(identifier) for identifier in sorted(self._state_evidence_ids(cursor, principal, identifiers))))`.

**Process / meaning:** - `_state_evidence_ids` loads selected State entries, computes support ancestors/closure and unions original Evidence. `source_evidence_ids` first authorizes full views, collects assessment/step/handoff/episode State refs and returns sorted original Evidence leads; leads do not replace complete publication authorization.

**Direct call expressions:** `EvidenceId`; `capability_observations`; `connection.cursor`; `self._connect`; `self._state_evidence_ids`; `self.authorize_views`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'src': 4, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `271970db85453147247facf47f42d0ca0cea2922a1971abbec699c79eda5f401`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-source_evidence_ids).

### `PostgresCapabilityStore.catalog`

[Current source L654–666](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:654). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.catalog(self, principal: PrincipalContext, provider_ids: Iterable[ObjectId], *, cutoff: int | None=None, limit: int=8, offset: int=0, query: str='')`.

**Output contract:** `tuple[CapabilityView, ...]`. Explicit return shapes: `self.catalog_page(principal, provider_ids, cutoff=cutoff, limit=limit, offset=offset, query=query)[0]`.

**Process / meaning:** - `catalog` returns first component of `catalog_page`. `catalog_page` checks query ≤1000, limit 1–8 and offset 0–1024; SQL chooses latest heads within cutoff before active/provider filtering, ranks definition text by query and reads at most limit+1. It fresh-primes headers then individually authorizes records, clearing tentative group state if priming failed. Revoked/broken rows are omitted. A full raw page that becomes underfilled through denial still supplies a continuation past scanned rows; it cannot falsely announce EOF. One authorized extra row is deferred with its raw index.

**Direct call expressions:** `self.catalog_page`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 16 repository call-name candidates; roots `{'src': 7, 'scripts': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `39cacc87d35ef72e88938e2968f112b42b0eaec295558286a25eb7f2c358b923`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-catalog).

### `PostgresCapabilityStore.catalog_page`

[Current source L668–741](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:668). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.catalog_page(self, principal: PrincipalContext, provider_ids: Iterable[ObjectId], *, cutoff: int | None=None, limit: int=8, offset: int=0, query: str='')`.

**Output contract:** `tuple[tuple[CapabilityView, ...], int | None]`. Explicit return shapes: `(tuple(result[:limit]), offset + index)`; `(tuple(result), offset + len(rows) if len(rows) == limit + 1 else None)`.

**Process / meaning:** - `catalog` returns first component of `catalog_page`. `catalog_page` checks query ≤1000, limit 1–8 and offset 0–1024; SQL chooses latest heads within cutoff before active/provider filtering, ranks definition text by query and reads at most limit+1. It fresh-primes headers then individually authorizes records, clearing tentative group state if priming failed. Revoked/broken rows are omitted. A full raw page that becomes underfilled through denial still supplies a continuation past scanned rows; it cannot falsely announce EOF. One authorized extra row is deferred with its raw index.

**Direct call expressions:** `CapabilityReference`; `ValueError`; `_question_state_tsquery`; `connection.execute`; `connection.execute("SELECT capability_id,version FROM (SELECT DISTINCT ON(v.capability_id) v.capability_id,v.version,v.record FROM semantic_runs.capability_versions v JOIN semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s AND v.scope_digest=%s AND (%s::bigint IS NULL OR p.basis_cutoff<=%s) ORDER BY v.capability_id,v.version DESC) heads WHERE record->>'provider_object_id'=ANY(%s) AND record->>'status'='active' ORDER BY CASE WHEN %s='' THEN 0 ELSE ts_rank(to_tsvector('simple',record->'definition'::text),to_tsquery('simple',%s)) END DESC,capability_id LIMIT %s OFFSET %s", (*self._scope(principal), cutoff, cutoff, [str(p) for p in provider_ids], _question_state_tsquery(query), _question_state_tsquery(query), limit + 1, offset)).fetchall`; `enumerate`; `isinstance`; `len`; `result.append`; `self._clear_boundary`; `self._connect`; `self._prime_receipt_stamps`; `self._scope`; `self.authorization_boundary`; `self.get`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 8 repository call-name candidates; roots `{'src': 2, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0ab3c78f4a2eed6b531aa8561cacf66e1a6d733dc46b4a6eb2e34a0e51e5cf6c`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-catalog_page).

### `PostgresCapabilityStore.publish`

[Current source L743–759](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:743). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore.publish(self, principal: PrincipalContext, request: ScientificLearningSeedRequest, context: LearningHypothesisRequest, publication: CapabilityPublication, *, statements: dict[str, str], owner_ids: frozenset[ObjectId])`.

**Output contract:** `tuple[CapabilityRecord, ...]`. Explicit return shapes: `self._publish(principal, request, context, publication, statements=statements, owner_ids=owner_ids)`.

**Process / meaning:** - `publish` always clears preceding decisions, even inside a caller-owned boundary, before `_publish`; committed mutation also invalidates operation-local decisions.

**Direct call expressions:** `self._clear_boundary`; `self._publish`; `self.authorization_boundary`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 128 repository call-name candidates; roots `{'src': 5, 'scripts': 1, 'tests': 122}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3507b348ee312b3c164e9ea197df5561f44b6aa31ac72127cca7d808b9eea511`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-publish).

### `PostgresCapabilityStore._publish`

[Current source L761–992](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:761). **Source-matched prior reconstruction.**

**Input contract:** `PostgresCapabilityStore._publish(self, principal: PrincipalContext, request: ScientificLearningSeedRequest, context: LearningHypothesisRequest, publication: CapabilityPublication, *, statements: dict[str, str], owner_ids: frozenset[ObjectId])`.

**Output contract:** `tuple[CapabilityRecord, ...]`. Explicit return shapes: `tuple((CapabilityRecord.model_validate_json(json.dumps(item)) for item in old['records']))`; `records`.

**Process / meaning:** - `publish` always clears preceding decisions, even inside a caller-owned boundary, before `_publish`; committed mutation also invalidates operation-local decisions.

**Direct call expressions:** `':'.join`; `CapabilityPublicationRejected`; `CapabilityRecord.model_validate_json`; `ObjectPublicationFence.acquire`; `ObjectPublicationFence.check`; `PermissionError`; `any`; `apply_capability_changes`; `bind_legacy_episode_versions`; `connection.cursor`; `connection.transaction`; `context.model_dump`; `context.model_dump_json`; `current.items`; `cursor.execute`; `cursor.execute("SELECT 1 FROM semantic_runs.learning_seeds s JOIN semantic_runs.learning_conversations c USING(tenant_id,seed_id) JOIN semantic_runs.learning_passes p USING(tenant_id,learning_run_id) JOIN semantic_runs.learning_batches b USING(tenant_id,learning_run_id) WHERE s.tenant_id=%s AND s.seed_id=%s AND s.status='testing' AND p.status='inflight' AND p.budget_checkpoint IS NULL AND b.contract_version IN('scientific-learning-v50','scientific-learning-v51') AND c.issued_context=%s::jsonb FOR UPDATE OF s,c,p", (str(principal.tenant_id), context.seed_id, context.model_dump_json())).fetchone`; `cursor.execute('SELECT * FROM semantic_runs.capability_publications WHERE tenant_id=%s AND scope_digest=%s AND publication_id=%s', (*scope, publication_id)).fetchone`; `cursor.execute('SELECT DISTINCT ON(capability_id) record FROM semantic_runs.capability_versions WHERE tenant_id=%s AND scope_digest=%s AND capability_id=ANY(%s) ORDER BY capability_id,version DESC', (*scope, sorted(identifiers))).fetchall`; `cursor.execute('SELECT b.model_request,s.learning_run_id FROM semantic_runs.learning_batches b JOIN semantic_runs.learning_seeds s USING(tenant_id,learning_run_id) WHERE s.tenant_id=%s AND s.seed_id=%s', (str(principal.tenant_id), context.seed_id)).fetchone`; `cursor.execute('SELECT c.issued_context FROM semantic_runs.learning_conversations c JOIN semantic_runs.learning_seeds s USING(tenant_id,seed_id) WHERE s.tenant_id=%s AND s.learning_run_id=%s AND s.seed_id<>%s ORDER BY s.seed_ordinal', (str(principal.tenant_id), batch['learning_run_id'], context.seed_id)).fetchall`; `cursor.execute('SELECT record FROM semantic_runs.capability_versions WHERE tenant_id=%s AND scope_digest=%s AND capability_id=%s AND version<=%s ORDER BY version', (*scope, identifier, record.version)).fetchall`; `hashlib.sha256`; `hashlib.sha256(identity.encode()).hexdigest`; `hashlib.sha256(publication.model_dump_json().encode()).hexdigest`; `identity.encode`; `isinstance`; `json.dumps`; `publication.model_dump_json`; `publication.model_dump_json().encode`; `record.model_dump`; `record.model_dump_json`; `request.model_dump`; `request.model_dump_json`; `self._authorize_basis`; `self._basis_digest`; `self._clear_boundary`; `self._connect`; `self._scope`; `set`; `sorted`; `str`; `tuple`; `validate_capability_support`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`, `semantic_runs.goal_gap_changes`, `semantic_runs.learning_batches`, `semantic_runs.learning_conversations`, `semantic_runs.learning_passes`, `semantic_runs.learning_seeds`. SQL mutation syntax is present.

**Local explicit raises:** `CapabilityPublicationRejected`, `PermissionError`.

**Connections:** 7 repository call-name candidates; roots `{'src': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `714df4ee054f70dff0b948431ba0940468f39d2d251ad5bdd1a47b09b47ce4ba`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_store--postgrescapabilitystore-_publish).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `_VerifiedReceipt`

[Source L52–60](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:52); bases: none.

Private immutable input preparation; never a cached permission decision.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| stamp | `tuple[Any, ...]` | required / no declared default |
| row | `dict[str, Any]` | required / no declared default |
| record | `CapabilityRecord` | required / no declared default |
| records | `dict[tuple[str, int], CapabilityRecord]` | required / no declared default |
| member_fingerprints | `dict[tuple[str, int], str]` | required / no declared default |
| authorize | `_PreparedBasisAuthorization &#124; None` | `None` |

### `_FreshReceiptStamps`

[Source L64–67](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:64); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| references | `dict[tuple[str, int], dict[str, Any] &#124; None]` | required / no declared default |
| publications | `dict[str, tuple[Any, ...]]` | required / no declared default |
| prepared | `dict[str, _VerifiedReceipt]` | required / no declared default |

### `PostgresCapabilityStore`

[Source L70–992](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_store.py:70); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `PostgresCapabilityStore.__init__` | 72 | unannotated here | Name |
| `_authorize_basis` | `PostgresCapabilityStore.__init__` | 73 | unannotated here | Name |
| `_authorized` | `PostgresCapabilityStore.__init__` | 74 | ContextVar[set[str] &#124; None] | Call |
| `_records` | `PostgresCapabilityStore.__init__` | 77 | ContextVar[dict[tuple[str, str, str, int], tuple[CapabilityRecord, int, str, str]] &#124; None] | Call |
| `_stamps` | `PostgresCapabilityStore.__init__` | 80 | ContextVar[dict[tuple[str, ...], _FreshReceiptStamps] &#124; None] | Call |
| `_reviews` | `PostgresCapabilityStore.__init__` | 83 | ContextVar[dict[tuple[str, str, str, int, int &#124; None], CapabilityView] &#124; None] | Call |
| `_receipts` | `PostgresCapabilityStore.__init__` | 86 | OrderedDict[tuple[str, str, str, str], _VerifiedReceipt] | Call |
| `_receipts_lock` | `PostgresCapabilityStore.__init__` | 87 | unannotated here | Call |
| `_scope` | `PostgresCapabilityStore._get` | 448 | unannotated here | Tuple |
| `_receipts` | `PostgresCapabilityStore._get` | 441 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
