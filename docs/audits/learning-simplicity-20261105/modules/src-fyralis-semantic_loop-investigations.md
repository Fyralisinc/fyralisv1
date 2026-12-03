# `src/fyralis/semantic_loop/investigations.py`

**Owner:** Durable unknown and settlement. **Scope:** learning_and_direct_collaborator.

Open, activate, read, reuse and settle consequential unknowns with exact basis, visibility, identity and writer authority.

Current source: [src/fyralis/semantic_loop/investigations.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1). SHA256 `6ddf63e0cb3f601563fc375352fa1ba78088061c5ef4d06950ba8fbe2e8c9a10`. Whole file 1966 lines; 45 selected functions and 10 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L09](../03-removal-register.md#L09); [L10](../03-removal-register.md#L10); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `InvestigationActivationRecord.valid_match`

[Current source L135–144](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:135). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationActivationRecord.valid_match(self)`.

**Output contract:** `'InvestigationActivationRecord'`. Explicit return shapes: `self`.

**Process / meaning:** - `InvestigationActivationRecord.valid_match` enforces unique sorted focus, unique routes and matched Evidence. `InvestigationActivation.unique_records` requires unique activation and expiration IDs and disjoint sets.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `31c4ebd9fd9ad0f1327f8f9a8debcf045788d52fa0fe63bf9b961b9256abd36d`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationactivationrecord-valid_match).

### `InvestigationActivation.unique_records`

[Current source L155–163](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:155). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationActivation.unique_records(self)`.

**Output contract:** `'InvestigationActivation'`. Explicit return shapes: `self`.

**Process / meaning:** - `InvestigationActivationRecord.valid_match` enforces unique sorted focus, unique routes and matched Evidence. `InvestigationActivation.unique_records` requires unique activation and expiration IDs and disjoint sets.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `22e484242c564335dd7ef433c947ea84fa728cc6420d204bf23d894a5e13e4e0`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationactivation-unique_records).

### `InvestigationOpenEffect.coherent_opening`

[Current source L187–207](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:187). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationOpenEffect.coherent_opening(self)`.

**Output contract:** `'InvestigationOpenEffect'`. Explicit return shapes: `self`.

**Process / meaning:** - `InvestigationOpenEffect.coherent_opening` checks exact NFKC/casefold/whitespace-normalized question, unique seeds, unique sorted focus and sorted unique compartments/input IDs. Nonempty complete input Evidence must include seeds, Objects must include focus. It does not infer semantic novelty.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `normalize_investigation_question`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f7422a6657be084e831c7ab84124241862399cd7232d978d7443f78d1863fc82`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationopeneffect-coherent_opening).

### `InvestigationDecisionEffect.unique_evidence`

[Current source L223–241](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:223). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationDecisionEffect.unique_evidence(self)`.

**Output contract:** `'InvestigationDecisionEffect'`. Explicit return shapes: `self`.

**Process / meaning:** - `InvestigationDecisionEffect.unique_evidence` checks unique sources; only keep_open may update paired working_state/next_needed; only resolved may carry durability/proposition metadata, and local-only/legacy settlement cannot point at a Proposition. Other durability consistency is owned by upstream native admission, not invented here.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b8597c8a0fcb6aef3e8d40c8044307062eb8f3231b70bfc9d63af455a42db701`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationdecisioneffect-unique_evidence).

### `InvestigationStore.open_count`

[Current source L245–245](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:245). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.open_count(self, tenant_id: TenantId, principal: PrincipalContext)`.

**Output contract:** `int`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `PostgresInvestigationStore.__init__` retains factory/clock. `open_count` requires matching tenant and returns all open tenant occupancy, including inaccessible records, without returning their text; cap is global.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7e06c80b4459df3187609178855ea0ca28620101ff112a86027641502943f360`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-open_count).

### `InvestigationStore.activate`

[Current source L247–260](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:247). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.activate(self, tenant_id: TenantId, principal: PrincipalContext, semantic_run_id: RunId, trigger_evidence_ids: tuple[EvidenceId, ...], *, evidence_cutoff_sequence: int, max_results: int, inactivity_window: int, focus_suppression_after_no_progress: int=3, snapshot: RetrievalSnapshot | None=None, selections: tuple[InvestigationSelection, ...]=())`.

**Output contract:** `InvestigationActivation`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `activate` requires matching tenant, unique selected investigations within max_results, and model-selected basis inside trigger IDs. Empty trigger or zero result budget returns empty. Under tenant transaction lock it reads every trigger ≤cutoff within compartments and checks full current/frozen source visibility. Open legacy v1 frontier blocks v2 activation. It deliberately performs no sequence-distance expiration: bulk ingestion sequence is not semantic inactivity. Candidate open v2 records exclude those created by this same run and must have created/evaluated sequences ≤cutoff, compartments and complete input visibility. Matching routes are: at least two focus overlaps for multi-Object inquiry, focus overlap plus at least two specific resolution terms (suppressed after no-progress threshold), same source-instance/item lineage, and explicit model selection. Model selection may add authorized trigger IDs. Priority is model-selected, exact focus, direct lineage, then focus-resolution; ties use oldest evaluated sequence and ID via sorting lambda. It emits max_results typed activation records with deterministic run handles, matched IDs and trigger max sequence, plus global backlog. It does not advance lifecycle or evaluation cursor.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'src': 1, 'tests': 20}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9559c6b605c7e866e8d177b1740373823758ae6837db1c14b10e4a876fcabc12`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-activate).

### `InvestigationStore.read_for_question`

[Current source L262–274](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:262). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.read_for_question(self, tenant_id: TenantId, principal: PrincipalContext, question: str, object_ids: tuple[ObjectId, ...], *, evidence_cutoff_sequence: int, max_results: int, include_ids: bool=False, snapshot: RetrievalSnapshot | None=None, investigation_ids: tuple[str, ...]=())`.

**Output contract:** `InvestigationActivation`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `read_for_question` requires tenant, returns empty on max_results zero, expands visible focus identity families, reads open v2 cutoff-bounded rows and complete input closure. It ranks positive focus overlap or ≥2 text-term overlap by descending focus/text then ID using its lambda, returns max_results frozen read receipts plus read-only uncertainties. include_ids controls canonical reuse IDs, not mutation handles. No activation/expiration/write occurs.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'src': 2, 'tests': 19}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `decde57ac4b9e8c32ee3cea94edd3a1a61be1a6df13d2f62a310134ba9117196`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-read_for_question).

### `InvestigationStore.reauthorize_activation`

[Current source L276–282](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:276). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.reauthorize_activation(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, activation: InvestigationActivation)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `reauthorize_activation` requires each saved question uncertainty have a receipt and authorizes the complete writers' inputs for activated/read IDs without reranking or changing the frozen frontier.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1261765ed72ece4d9e0f18571cc42abe19476290e69f15755949d2c4acabd676`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-reauthorize_activation).

### `InvestigationStore.reauthorize_question_reads`

[Current source L284–293](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:284). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.reauthorize_question_reads(self, tenant_id: TenantId, principal: PrincipalContext, receipts: tuple[InquiryReadReceipt, ...], *, evidence_cutoff_sequence: int, snapshot: RetrievalSnapshot, historical: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `reauthorize_question_reads` requires tenant. Historical mode preserves frozen receipt content after later resolution: current row/access must still exist, then frozen Evidence/Object IDs are authorized under supplied snapshot; it does not demand current open text equality. Ordinary mode rereads exact open cutoff rows with at least one visible per-row focus, reconstructs receipts and requires full equality; changed content/source/access/focus fails. One inquiry's readable identities never supply another's missing focus.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 2, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `10445c70871ffc5a6a623d0db901527f228532fecfa8c0ff8eeb0c3b133f8275`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-reauthorize_question_reads).

### `InvestigationStore.search_open`

[Current source L295–307](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:295). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.search_open(self, tenant_id: TenantId, principal: PrincipalContext, question: str, resolution_need: str, focus_object_ids: tuple[ObjectId, ...], *, evidence_cutoff_sequence: int, offset: int=0, limit: int=20, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `InvestigationLookupPage`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `search_open` requires tenant and offset≥0/limit1–50, obtains complete ranked authorized candidates from `_search_open_candidates`, then slices with total/next_offset. `_search_open_candidates` expands requested focus identities, selects open v2 rows at cutoff with combined access, filters full per-row inputs, converts lookup items and applies pure lexical/focus ranking. It is separate from activation work shortlist.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 22 repository call-name candidates; roots `{'src': 9, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `727542797a902b0ebb53618ac83f011626eaad87f271ebb1ef889ecc00955d20`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-search_open).

### `InvestigationStore.validate_opening`

[Current source L309–317](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:309). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.validate_opening(self, tenant_id: TenantId, principal: PrincipalContext, opening: InvestigationOpenEffect, *, evidence_cutoff_sequence: int, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_opening` gets current full ranking once, using empty query for explicit reuse. An exact normalized-question/access/focus/resolution duplicate can pass for automatic exact dedup. Otherwise it requires explicit scoped review/reuse/novelty via review_inquiry_opening and adds actionable lookup_investigations feedback; it writes nothing.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 4, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c62f5a12489256d8de169887f4a19e52174fc77add39f8151e49788bca6f24fe`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-validate_opening).

### `InvestigationStore.apply_effects`

[Current source L319–331](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:319). **Source-matched prior reconstruction.**

**Input contract:** `InvestigationStore.apply_effects(self, tenant_id: TenantId, semantic_run_id: RunId, openings: tuple[InvestigationOpenEffect, ...], decisions: tuple[InvestigationDecisionEffect, ...], *, max_open: int, inactivity_window: int, expired_investigation_ids: tuple[str, ...]=(), principal: PrincipalContext | None=None, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `InvestigationEffectReceipt`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `apply_effects` requires unique ordinals across opening and decision tuples, then performs the whole frontier group under one tenant transaction lock. Each opening resolves every seed/complete input in tenant, requires writer source and explicit input Object visibility, and derives access exactly from complete Evidence union. A stored opening-admission digest replays opened/reused classification; legacy same-run/ordinal creation replay compares all semantic/provenance/seeds exactly. Exact existing open normalized question/access/focus/resolution deduplicates only with writer visibility and records admission. Otherwise current open candidates are freshly visible/ranked for each opening, excluding this run; explicit compatible reuse or novelty is checked again under lock. Missing review raises InvestigationReviewRequired before commit. Fresh creation respects global max_open including hidden inquiries, deterministically IDs tenant/run/ordinal, initializes created/matched/evaluated sequence from complete-input max, records expiry metadata (not automatic expiration), inserts seeds and digest-bound admission.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 179 repository call-name candidates; roots `{'src': 8, 'scripts': 6, 'tests': 163, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `41a5c8f97ae4a5a09cc526c4dcf40e85d4fdf9d0048572e2759c8db0cdb550b7`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--investigationstore-apply_effects).

### `PostgresInvestigationStore.__init__`

[Current source L337–339](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:337). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.__init__(self, connect: ConnectionFactory, *, clock: Clock | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `PostgresInvestigationStore.__init__` retains factory/clock. `open_count` requires matching tenant and returns all open tenant occupancy, including inaccessible records, without returning their text; cap is global.

**Direct call expressions:** `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e72d3e14b62b071ea50d6ad7e97bff4b7d36c43a3c98df71d90347e51264a722`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-__init__).

### `PostgresInvestigationStore.open_count`

[Current source L341–352](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:341). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.open_count(self, tenant_id: TenantId, principal: PrincipalContext)`.

**Output contract:** `int`. Explicit return shapes: `int(row[0])`.

**Process / meaning:** - `PostgresInvestigationStore.__init__` retains factory/clock. `open_count` requires matching tenant and returns all open tenant occupancy, including inaccessible records, without returning their text; cap is global.

**Direct call expressions:** `InvestigationStoreConflict`; `connection.execute`; `connection.execute("SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id=%s AND status='open'", (str(tenant_id),)).fetchone`; `int`; `self._connect`; `str`.

**Persistent relation candidates:** `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 9 repository call-name candidates; roots `{'src': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9086ab859be90a957fde5df65d11446972cea97ecf8e6d6208596414d07c6100`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-open_count).

### `PostgresInvestigationStore.activate`

[Current source L354–653](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:354). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.activate(self, tenant_id: TenantId, principal: PrincipalContext, semantic_run_id: RunId, trigger_evidence_ids: tuple[EvidenceId, ...], *, evidence_cutoff_sequence: int, max_results: int, inactivity_window: int, focus_suppression_after_no_progress: int=3, snapshot: RetrievalSnapshot | None=None, selections: tuple[InvestigationSelection, ...]=())`.

**Output contract:** `InvestigationActivation`. Explicit return shapes: `InvestigationActivation()`; `InvestigationActivation(records=records, expired_investigation_ids=expired, open_investigation_backlog=int(count_row['count']))`.

**Process / meaning:** - `activate` requires matching tenant, unique selected investigations within max_results, and model-selected basis inside trigger IDs. Empty trigger or zero result budget returns empty. Under tenant transaction lock it reads every trigger ≤cutoff within compartments and checks full current/frozen source visibility. Open legacy v1 frontier blocks v2 activation. It deliberately performs no sequence-distance expiration: bulk ingestion sequence is not semantic inactivity. Candidate open v2 records exclude those created by this same run and must have created/evaluated sequences ≤cutoff, compartments and complete input visibility. Matching routes are: at least two focus overlaps for multi-Object inquiry, focus overlap plus at least two specific resolution terms (suppressed after no-progress threshold), same source-instance/item lineage, and explicit model selection. Model selection may add authorized trigger IDs. Priority is model-selected, exact focus, direct lineage, then focus-resolution; ties use oldest evaluated sequence and ID via sorting lambda. It emits max_results typed activation records with deterministic run handles, matched IDs and trigger max sequence, plus global backlog. It does not advance lifecycle or evaluation cursor.

**Direct call expressions:** `EvidenceId`; `InvestigationActivation`; `InvestigationActivationRecord`; `InvestigationStoreConflict`; `ObjectId`; `_investigation_handle`; `_resolution_terms`; `_support_visible`; `_tenant_lock`; `_terms`; `_visible_inquiry_rows`; `any`; `bool`; `connection.cursor`; `connection.transaction`; `cursor.execute`; `cursor.fetchall`; `cursor.fetchone`; `int`; `len`; `matched_ids.add`; `max`; `min`; `ranked.append`; `ranked.sort`; `route_set.update`; `selected.get`; `self._connect`; `set`; `sorted`; `str`; `trigger_content.items`; `trigger_objects.get`; `tuple`.

**Persistent relation candidates:** `evidence.items`, `objects.current_evidence_bindings`, `objects.evidence_binding_decisions`, `objects.evidence_binding_objects`, `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 21 repository call-name candidates; roots `{'src': 1, 'tests': 20}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d466da5e41b14fe323af8af35deb17459c039ea463f87410dd1604778e96feb5`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-activate).

### `PostgresInvestigationStore.read_current`

[Current source L655–697](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:655). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.read_current(self, principal: PrincipalContext, investigation_ids: tuple[str, ...])`.

**Output contract:** `tuple[CurrentInquiry, ...]`. Explicit return shapes: `()`; `tuple(result)`.

**Process / meaning:** - `read_current` deduplicates requested canonical IDs in input order, reads v2 rows with current compartments, requires full current support and focus visibility, and returns derived current view for each. Missing/denied IDs become unavailable without text. It can represent terminal statuses; it does not alter historical receipts.

**Direct call expressions:** `CurrentInquiry`; `_visible_inquiry_rows`; `connection.cursor`; `current_inquiry`; `cursor.execute`; `cursor.fetchall`; `dict.fromkeys`; `list`; `result.append`; `self._connect`; `sorted`; `str`; `tuple`; `visible.get`.

**Persistent relation candidates:** `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'src': 3, 'tests': 18}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `48cbdb851186436ea6ef271c24c11da48103443bd6a5d1070b3a4289d51321c3`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-read_current).

### `PostgresInvestigationStore.read_for_question`

[Current source L699–762](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:699). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.read_for_question(self, tenant_id: TenantId, principal: PrincipalContext, question: str, object_ids: tuple[ObjectId, ...], *, evidence_cutoff_sequence: int, max_results: int, include_ids: bool=False, snapshot: RetrievalSnapshot | None=None, investigation_ids: tuple[str, ...]=())`.

**Output contract:** `InvestigationActivation`. Explicit return shapes: `InvestigationActivation()`; `InvestigationActivation(question_read_receipts=tuple((_inquiry_read_receipt(row) for _, _, row in ranked[:max_results])), question_uncertainties=tuple((QuestionUncertainty(investigation_id=row['investigation_id'] if include_ids else None, question=row['question'], materiality=row['materiality'], resolution_need=row['resolution_need'], working_state=row['working_state'], next_needed=row['next_neede`.

**Process / meaning:** - `read_for_question` requires tenant, returns empty on max_results zero, expands visible focus identity families, reads open v2 cutoff-bounded rows and complete input closure. It ranks positive focus overlap or ≥2 text-term overlap by descending focus/text then ID using its lambda, returns max_results frozen read receipts plus read-only uncertainties. include_ids controls canonical reuse IDs, not mutation handles. No activation/expiration/write occurs.

**Direct call expressions:** `InvestigationActivation`; `InvestigationStoreConflict`; `QuestionUncertainty`; `_inquiry_read_receipt`; `_question_inquiry_rows`; `_terms`; `_visible_inquiry_rows`; `connection.cursor`; `len`; `map`; `ranked.append`; `ranked.sort`; `self._connect`; `set`; `tuple`; `visible_identity_family_members`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 21 repository call-name candidates; roots `{'src': 2, 'tests': 19}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d4895ebeb9758c57c0408ae3c571d322918eddea8646b5a6df7327105ed21314`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-read_for_question).

### `PostgresInvestigationStore.reauthorize_activation`

[Current source L764–780](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:764). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.reauthorize_activation(self, tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, activation: InvestigationActivation)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `reauthorize_activation` requires each saved question uncertainty have a receipt and authorizes the complete writers' inputs for activated/read IDs without reranking or changing the frozen frontier.

**Direct call expressions:** `InvestigationStoreConflict`; `_inquiry_writers_visible`; `connection.cursor`; `identifiers.update`; `len`; `self._connect`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 5 repository call-name candidates; roots `{'src': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `aecb7797e04fa9a7b931b9350bfa30f1b83f94da9bf6bd4496e16f47431c2577`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-reauthorize_activation).

### `PostgresInvestigationStore.reauthorize_question_reads`

[Current source L782–854](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:782). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.reauthorize_question_reads(self, tenant_id: TenantId, principal: PrincipalContext, receipts: tuple[InquiryReadReceipt, ...], *, evidence_cutoff_sequence: int, snapshot: RetrievalSnapshot, historical: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `reauthorize_question_reads` requires tenant. Historical mode preserves frozen receipt content after later resolution: current row/access must still exist, then frozen Evidence/Object IDs are authorized under supplied snapshot; it does not demand current open text equality. Ordinary mode rereads exact open cutoff rows with at least one visible per-row focus, reconstructs receipts and requires full equality; changed content/source/access/focus fails. One inquiry's readable identities never supply another's missing focus.

**Direct call expressions:** `InvestigationStoreConflict`; `_inquiry_read_receipt`; `_question_inquiry_rows`; `_visible_inquiry_rows`; `connection.cursor`; `current.get`; `current_receipts.get`; `cursor.execute`; `cursor.fetchall`; `frozen_rows.append`; `len`; `self._connect`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 10 repository call-name candidates; roots `{'src': 2, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4e992b5dd227aaa96c7b0a63852e29286f84c3b86a10aa0cb6e9444abeba0f88`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-reauthorize_question_reads).

### `PostgresInvestigationStore.search_open`

[Current source L856–888](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:856). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.search_open(self, tenant_id: TenantId, principal: PrincipalContext, question: str, resolution_need: str, focus_object_ids: tuple[ObjectId, ...], *, evidence_cutoff_sequence: int, offset: int=0, limit: int=20, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `InvestigationLookupPage`. Explicit return shapes: `InvestigationLookupPage(items=ranked[offset:stop], total=len(ranked), next_offset=stop if stop < len(ranked) else None)`.

**Process / meaning:** - `search_open` requires tenant and offset≥0/limit1–50, obtains complete ranked authorized candidates from `_search_open_candidates`, then slices with total/next_offset. `_search_open_candidates` expands requested focus identities, selects open v2 rows at cutoff with combined access, filters full per-row inputs, converts lookup items and applies pure lexical/focus ranking. It is separate from activation work shortlist.

**Direct call expressions:** `InvestigationLookupPage`; `InvestigationStoreConflict`; `ValueError`; `len`; `self._search_open_candidates`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`, `ValueError`.

**Connections:** 22 repository call-name candidates; roots `{'src': 9, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `064083533f1d9ce1635e0b74e6b1c90ebdb2dee254e72a7cdb730dbb102ece5e`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-search_open).

### `PostgresInvestigationStore._search_open_candidates`

[Current source L890–939](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:890). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore._search_open_candidates(self, tenant_id: TenantId, principal: PrincipalContext, question: str, resolution_need: str, focus_object_ids: tuple[ObjectId, ...], *, evidence_cutoff_sequence: int, snapshot: RetrievalSnapshot | None)`.

**Output contract:** `tuple[InvestigationLookupItem, ...]`. Explicit return shapes: `rank_open_inquiries(candidates, question, resolution_need, focus_object_ids)`.

**Process / meaning:** - `search_open` requires tenant and offset≥0/limit1–50, obtains complete ranked authorized candidates from `_search_open_candidates`, then slices with total/next_offset. `_search_open_candidates` expands requested focus identities, selects open v2 rows at cutoff with combined access, filters full per-row inputs, converts lookup items and applies pure lexical/focus ranking. It is separate from activation work shortlist.

**Direct call expressions:** `InvestigationStoreConflict`; `_lookup_item`; `_visible_inquiry_rows`; `connection.cursor`; `cursor.execute`; `cursor.fetchall`; `rank_open_inquiries`; `self._connect`; `sorted`; `str`; `tuple`; `visible_identity_family_members`.

**Persistent relation candidates:** `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `43d86fe2c790082a383e90f5ef4f592eccfc13c1ce6f0af3f9fe224a340ef998`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-_search_open_candidates).

### `PostgresInvestigationStore.validate_opening`

[Current source L941–981](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:941). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.validate_opening(self, tenant_id: TenantId, principal: PrincipalContext, opening: InvestigationOpenEffect, *, evidence_cutoff_sequence: int, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_opening` gets current full ranking once, using empty query for explicit reuse. An exact normalized-question/access/focus/resolution duplicate can pass for automatic exact dedup. Otherwise it requires explicit scoped review/reuse/novelty via review_inquiry_opening and adds actionable lookup_investigations feedback; it writes nothing.

**Direct call expressions:** `InquiryReviewRequired`; `ValueError`; `any`; `normalize_investigation_question`; `review_inquiry_opening`; `self._search_open_candidates`; `set`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `InquiryReviewRequired`, `ValueError`.

**Connections:** 10 repository call-name candidates; roots `{'src': 4, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d801fb2c59ddefc18d901723a067a34326ac067e3088877a1cfa0f134a3c6655`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-validate_opening).

### `PostgresInvestigationStore.supersede`

[Current source L983–1059](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:983). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.supersede(self, tenant_id: TenantId, principal: PrincipalContext, semantic_run_id: RunId, investigation_id: str, canonical_investigation_id: str, reason: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `supersede` requires matching tenant/nonblank reason. Under tenant lock it row-locks both source/target, requires two distinct currently writer-visible inquiries and same-access open semantics. Exact replay of source superseded by target/run/reason returns; changed replay conflicts. It marks source superseded with target/run/time/reason without claiming resolution or answering the unknown.

**Direct call expressions:** `InvestigationStoreConflict`; `_inquiry_writer_visible`; `_lookup_item`; `_lookup_item({**canonical, 'access_compartments': canonical['full_access']}).model_copy`; `_lookup_item({**source, 'access_compartments': source['full_access']}).model_copy`; `_tenant_lock`; `connection.cursor`; `connection.transaction`; `cursor.execute`; `cursor.fetchall`; `len`; `reason.strip`; `self._clock.now`; `self._connect`; `sorted`; `str`; `validate_inquiry_supersession`.

**Persistent relation candidates:** `semantic_runs.investigations`. SQL mutation syntax is present.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 4 repository call-name candidates; roots `{'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5a1227cf5b5b4491f9da61a80059032a833351c09cb69967efbb48a88305816c`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-supersede).

### `PostgresInvestigationStore.apply_effects`

[Current source L1061–1573](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1061). **Source-matched prior reconstruction.**

**Input contract:** `PostgresInvestigationStore.apply_effects(self, tenant_id: TenantId, semantic_run_id: RunId, openings: tuple[InvestigationOpenEffect, ...], decisions: tuple[InvestigationDecisionEffect, ...], *, max_open: int, inactivity_window: int, expired_investigation_ids: tuple[str, ...]=(), principal: PrincipalContext | None=None, snapshot: RetrievalSnapshot | None=None)`.

**Output contract:** `InvestigationEffectReceipt`. Explicit return shapes: `InvestigationEffectReceipt(opened_investigation_ids=tuple(opened), deduplicated_investigation_ids=tuple((identifier for identifier in dict.fromkeys(deduplicated) if identifier not in {*kept, *resolved, *rejected})), kept_open_investigation_ids=tuple(kept), resolved_investigation_ids=tuple(resolved), rejected_investigation_ids=tuple(rejected), expired_investigation_ids=expired_investigation_ids, op`.

**Process / meaning:** - `apply_effects` requires unique ordinals across opening and decision tuples, then performs the whole frontier group under one tenant transaction lock. Each opening resolves every seed/complete input in tenant, requires writer source and explicit input Object visibility, and derives access exactly from complete Evidence union. A stored opening-admission digest replays opened/reused classification; legacy same-run/ordinal creation replay compares all semantic/provenance/seeds exactly. Exact existing open normalized question/access/focus/resolution deduplicates only with writer visibility and records admission. Otherwise current open candidates are freshly visible/ranked for each opening, excluding this run; explicit compatible reuse or novelty is checked again under lock. Missing review raises InvestigationReviewRequired before commit. Fresh creation respects global max_open including hidden inquiries, deterministically IDs tenant/run/ordinal, initializes created/matched/evaluated sequence from complete-input max, records expiry metadata (not automatic expiration), inserts seeds and digest-bound admission.

**Direct call expressions:** `(opened if admitted['disposition'] == 'opened' else deduplicated).append`; `EvidenceId`; `InvestigationCapacityExceeded`; `InvestigationEffectReceipt`; `InvestigationReviewRequired`; `InvestigationSettlementReceipt`; `InvestigationStoreConflict`; `ObjectId`; `_append_disposition`; `_decision_digest`; `_input_objects_visible`; `_inquiry_writer_visible`; `_investigation_id`; `_lookup_item`; `_record_opening_admission`; `_seed_rows`; `_tenant_lock`; `_visible_inquiry_rows`; `_writer_support_visible`; `bool`; `connection.cursor`; `connection.transaction`; `cursor.execute`; `cursor.executemany`; `cursor.fetchall`; `cursor.fetchone`; `deduplicated.append`; `dict.fromkeys`; `hashlib.sha256`; `hashlib.sha256(opening.model_dump_json().encode()).hexdigest`; `int`; `len`; `list`; `max`; `opened.append`; `opening.model_dump_json`; `opening.model_dump_json().encode`; `rank_open_inquiries`; `review_inquiry_opening`; `self._clock.now`; `self._connect`; `set`; `set().union`; `set(row['state_access_compartments']).union`; `settlements.append`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.investigation_opening_admissions`, `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. SQL mutation syntax is present.

**Local explicit raises:** `InvestigationCapacityExceeded`, `InvestigationReviewRequired`, `InvestigationStoreConflict`.

**Connections:** 179 repository call-name candidates; roots `{'src': 8, 'scripts': 6, 'tests': 163, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1af8ed091cd42b6cb56123250920de3e6039534fdd2c7d9fe8fc5388a879a52f`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--postgresinvestigationstore-apply_effects).

### `normalize_investigation_question`

[Current source L1576–1577](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1576). **Source-matched prior reconstruction.**

**Input contract:** `normalize_investigation_question(value: str)`.

**Output contract:** `str`. Explicit return shapes: `' '.join(unicodedata.normalize('NFKC', value).casefold().split())`.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `' '.join`; `unicodedata.normalize`; `unicodedata.normalize('NFKC', value).casefold`; `unicodedata.normalize('NFKC', value).casefold().split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 16 repository call-name candidates; roots `{'src': 5, 'scripts': 1, 'tests': 10}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b81c34701b5f537d944c24771b7f45925286d58405e0ca54ab53a8c2d4367960`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--normalize_investigation_question).

### `_decision_digest`

[Current source L1580–1581](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1580). **Source-matched prior reconstruction.**

**Input contract:** `_decision_digest(effect: InvestigationDecisionEffect)`.

**Output contract:** `str`. Explicit return shapes: `hashlib.sha256(effect.model_dump_json().encode()).hexdigest()`.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `effect.model_dump_json`; `effect.model_dump_json().encode`; `hashlib.sha256`; `hashlib.sha256(effect.model_dump_json().encode()).hexdigest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7816e14689a6b8247b29e6b0f85162af04ac262be3b6a8e15767adf9e2c29c64`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_decision_digest).

### `_seed_rows`

[Current source L1584–1601](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1584). **Source-matched prior reconstruction.**

**Input contract:** `_seed_rows(cursor: Any, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...])`.

**Output contract:** `tuple[dict[str, Any], ...]`. Explicit return shapes: `rows`.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `InvestigationStoreConflict`; `cursor.execute`; `cursor.fetchall`; `len`; `str`; `tuple`.

**Persistent relation candidates:** `evidence.items`. No literal SQL mutation detected in this body.

**Local explicit raises:** `InvestigationStoreConflict`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `25f07a67067674323c4369d5b47facdb15f0923e40c3bb1f7a3f83ed12953835`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_seed_rows).

### `_tenant_lock`

[Current source L1604–1605](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1604). **Source-matched prior reconstruction.**

**Input contract:** `_tenant_lock(cursor: Any, tenant_id: TenantId)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `cursor.execute`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d808094a5ca3a16d35130ef8eb3cff2cbc7d146ba47cb849d85bc1ed8eb3f8a6`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_tenant_lock).

### `_investigation_id`

[Current source L1608–1610](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1608). **Source-matched prior reconstruction.**

**Input contract:** `_investigation_id(tenant_id: TenantId, run_id: RunId, ordinal: int)`.

**Output contract:** `str`. Explicit return shapes: `f'inv_{digest}'`.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `f'{tenant_id}:{run_id}:{ordinal}'.encode`; `hashlib.sha256`; `hashlib.sha256(f'{tenant_id}:{run_id}:{ordinal}'.encode()).hexdigest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d0ef448acdc448b2a22b1b74ef16118a2c05486e7bfcbc9d350b587986568efa`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_investigation_id).

### `_investigation_handle`

[Current source L1613–1621](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1613). **Source-matched prior reconstruction.**

**Input contract:** `_investigation_handle(tenant_id: TenantId, run_id: RunId, investigation_id: str)`.

**Output contract:** `InvestigationHandle`. Explicit return shapes: `InvestigationHandle(token=f'ih_{digest}')`.

**Process / meaning:** - `normalize_investigation_question` returns NFKC+casefold+collapsed whitespace; `_decision_digest` hashes exact typed decision JSON. `_seed_rows` requires all Evidence IDs exist in tenant and returns deterministic sequence/ID order with access labels. `_tenant_lock` serializes tenant frontier work. `_investigation_id` hashes tenant/run/ordinal into inv_; `_investigation_handle` hashes tenant/run/existing ID into ih_, preventing lookup reuse references from becoming this run's mutation handles.

**Direct call expressions:** `InvestigationHandle`; `f'{tenant_id}:{run_id}:investigation:{investigation_id}'.encode`; `hashlib.sha256`; `hashlib.sha256(f'{tenant_id}:{run_id}:investigation:{investigation_id}'.encode()).hexdigest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `68e91c4fc684da215624ae77f481909102f55be7839451128f44709158a41e4e`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_investigation_handle).

### `_terms`

[Current source L1624–1629](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1624). **Source-matched prior reconstruction.**

**Input contract:** `_terms(value: str)`.

**Output contract:** `frozenset[str]`. Explicit return shapes: `frozenset((token for token in (item.casefold() for item in _WORD.findall(value)) if len(token) >= 2 and token not in _STOP_WORDS))`.

**Process / meaning:** - `_terms` returns ≥2-character non-stop-word casefolded tokens; `_resolution_terms` further removes generic status/dependency/owner words. `_append_disposition` appends ID to the matching kept/resolved/rejected accumulator. `_lookup_item` produces normalized access tuple and canonical focus for an open lookup candidate.

**Direct call expressions:** `_WORD.findall`; `frozenset`; `item.casefold`; `len`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 12 repository call-name candidates; roots `{'src': 4, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5da4dc9f15b1c79f7550e60436ca1bc93bb031ef782ea82290d2ef21951489c6`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_terms).

### `_resolution_terms`

[Current source L1632–1633](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1632). **Source-matched prior reconstruction.**

**Input contract:** `_resolution_terms(value: str)`.

**Output contract:** `frozenset[str]`. Explicit return shapes: `_terms(value) - _GENERIC_RESOLUTION_WORDS`.

**Process / meaning:** - `_terms` returns ≥2-character non-stop-word casefolded tokens; `_resolution_terms` further removes generic status/dependency/owner words. `_append_disposition` appends ID to the matching kept/resolved/rejected accumulator. `_lookup_item` produces normalized access tuple and canonical focus for an open lookup candidate.

**Direct call expressions:** `_terms`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a25b56b2ba20e3896b11f39427c45197ff2db07aaa1d1ef5436c8674ae0c2091`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_resolution_terms).

### `_append_disposition`

[Current source L1636–1647](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1636). **Source-matched prior reconstruction.**

**Input contract:** `_append_disposition(disposition: InvestigationDisposition, investigation_id: str, kept: list[str], resolved: list[str], rejected: list[str])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_terms` returns ≥2-character non-stop-word casefolded tokens; `_resolution_terms` further removes generic status/dependency/owner words. `_append_disposition` appends ID to the matching kept/resolved/rejected accumulator. `_lookup_item` produces normalized access tuple and canonical focus for an open lookup candidate.

**Direct call expressions:** `{InvestigationDisposition.KEEP_OPEN: kept, InvestigationDisposition.RESOLVED: resolved, InvestigationDisposition.REJECTED: rejected}[disposition].append`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `54849e730aebfaa3c3341019000aa071131ed7520aad0ee4aa52d482f3432487`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_append_disposition).

### `_lookup_item`

[Current source L1650–1657](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1650). **Source-matched prior reconstruction.**

**Input contract:** `_lookup_item(row: dict[str, Any])`.

**Output contract:** `InvestigationLookupItem`. Explicit return shapes: `InvestigationLookupItem(investigation_id=row['investigation_id'], question=row['question'], resolution_need=row['resolution_need'], focus_object_ids=tuple((ObjectId(item) for item in row['focus_object_ids'])), access_compartments=tuple(sorted(set(row['access_compartments']))))`.

**Process / meaning:** - `_terms` returns ≥2-character non-stop-word casefolded tokens; `_resolution_terms` further removes generic status/dependency/owner words. `_append_disposition` appends ID to the matching kept/resolved/rejected accumulator. `_lookup_item` produces normalized access tuple and canonical focus for an open lookup candidate.

**Direct call expressions:** `InvestigationLookupItem`; `ObjectId`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `24071accedc5dede7de19c195f70258a486a89091462c2bad7fdcee3d336f640`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_lookup_item).

### `_record_opening_admission`

[Current source L1660–1681](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1660). **Source-matched prior reconstruction.**

**Input contract:** `_record_opening_admission(cursor: Any, tenant_id: TenantId, semantic_run_id: RunId, opening: InvestigationOpenEffect, digest: str, investigation_id: str, disposition: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_record_opening_admission` inserts exact tenant/run/ordinal/digest/ID/opened-or-reused custody. `_question_inquiry_rows` shares the open/v2/access/cutoff/optional-ID SQL predicate between selection and replay. `_inquiry_read_receipt` hashes original text/state/focus/sequence/support/access fields plus nonempty provenance; omission of empty added fields preserves immutable old digests. Receipt Evidence IDs are complete support union and Object IDs include focus plus complete explicit inputs.

**Direct call expressions:** `cursor.execute`; `str`.

**Persistent relation candidates:** `semantic_runs.investigation_opening_admissions`. SQL mutation syntax is present.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `126eb572d991c424ab8a367897401111974decf2124d865a154a033e530349bf`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_record_opening_admission).

### `_question_inquiry_rows`

[Current source L1684–1718](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1684). **Source-matched prior reconstruction.**

**Input contract:** `_question_inquiry_rows(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, evidence_cutoff_sequence: int, investigation_ids: tuple[str, ...])`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `cast(list[dict[str, Any]], cursor.fetchall())`.

**Process / meaning:** - `_record_opening_admission` inserts exact tenant/run/ordinal/digest/ID/opened-or-reused custody. `_question_inquiry_rows` shares the open/v2/access/cutoff/optional-ID SQL predicate between selection and replay. `_inquiry_read_receipt` hashes original text/state/focus/sequence/support/access fields plus nonempty provenance; omission of empty added fields preserves immutable old digests. Receipt Evidence IDs are complete support union and Object IDs include focus plus complete explicit inputs.

**Direct call expressions:** `cast`; `cursor.execute`; `cursor.fetchall`; `list`; `sorted`; `str`.

**Persistent relation candidates:** `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `469ecbd10c9e44b4397abef121966348d3fc915c6229bb55819f1824afa067ba`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_question_inquiry_rows).

### `_inquiry_read_receipt`

[Current source L1721–1750](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1721). **Source-matched prior reconstruction.**

**Input contract:** `_inquiry_read_receipt(row: dict[str, Any])`.

**Output contract:** `InquiryReadReceipt`. Explicit return shapes: `InquiryReadReceipt(investigation_id=row['investigation_id'], digest=hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), evidence_ids=_support_ids(row), object_ids=tuple(sorted(set(row['focus_object_ids']) | set(row.get('input_object_ids', ())))))`.

**Process / meaning:** - `_record_opening_admission` inserts exact tenant/run/ordinal/digest/ID/opened-or-reused custody. `_question_inquiry_rows` shares the open/v2/access/cutoff/optional-ID SQL predicate between selection and replay. `_inquiry_read_receipt` hashes original text/state/focus/sequence/support/access fields plus nonempty provenance; omission of empty added fields preserves immutable old digests. Receipt Evidence IDs are complete support union and Object IDs include focus plus complete explicit inputs.

**Direct call expressions:** `InquiryReadReceipt`; `_support_ids`; `hashlib.sha256`; `hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest`; `json.dumps`; `json.dumps(payload, sort_keys=True).encode`; `payload.update`; `row.get`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c37e7ae59b0efc0ede6684bc4d9a7e9481e3ca120128928037c5b94e2b3ba080`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_inquiry_read_receipt).

### `_support_ids`

[Current source L1753–1761](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1753). **Source-matched prior reconstruction.**

**Input contract:** `_support_ids(row: dict[str, Any])`.

**Output contract:** `tuple[EvidenceId, ...]`. Explicit return shapes: `tuple((EvidenceId(value) for value in sorted(set(row['state_evidence_ids']) | set(row['seed_evidence_ids']) | set(row.get('input_evidence_ids', ())))))`.

**Process / meaning:** - `_support_ids` sorts/deduplicates seed, progress-State and complete-input Evidence. `_input_objects_visible` treats no IDs as vacuously true, otherwise requires tenant-matching principal and every exact input ID visible via identity representatives at optional cutoff. `_row_inputs_visible` requires both support and explicit Object closure.

**Direct call expressions:** `EvidenceId`; `row.get`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b7bd1ddb179977ff82fda43ce585668f5b428ac4a47c3a5ab4da1970f19fd0b0`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_support_ids).

### `_input_objects_visible`

[Current source L1764–1783](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1764). **Source-matched prior reconstruction.**

**Input contract:** `_input_objects_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext | None, object_ids: tuple[ObjectId, ...], snapshot: RetrievalSnapshot | None)`.

**Output contract:** `bool`. Explicit return shapes: `True`; `False`; `set(visible_identity_representatives(cursor, tenant_id, principal, object_ids, None if snapshot is None else snapshot.object_cutoff_version)) == set(object_ids)`.

**Process / meaning:** - `_support_ids` sorts/deduplicates seed, progress-State and complete-input Evidence. `_input_objects_visible` treats no IDs as vacuously true, otherwise requires tenant-matching principal and every exact input ID visible via identity representatives at optional cutoff. `_row_inputs_visible` requires both support and explicit Object closure.

**Direct call expressions:** `set`; `visible_identity_representatives`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 4, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c34100db9463dfa71a3fb3877c07855cf2da1ed01b5715f852a12869684de3c4`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_input_objects_visible).

### `_row_inputs_visible`

[Current source L1786–1797](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1786). **Source-matched prior reconstruction.**

**Input contract:** `_row_inputs_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, row: dict[str, Any], snapshot: RetrievalSnapshot | None)`.

**Output contract:** `bool`. Explicit return shapes: `_support_visible(cursor, tenant_id, principal, _support_ids(row), snapshot) and _input_objects_visible(cursor, tenant_id, principal, tuple(row.get('input_object_ids', ())), snapshot)`.

**Process / meaning:** - `_support_ids` sorts/deduplicates seed, progress-State and complete-input Evidence. `_input_objects_visible` treats no IDs as vacuously true, otherwise requires tenant-matching principal and every exact input ID visible via identity representatives at optional cutoff. `_row_inputs_visible` requires both support and explicit Object closure.

**Direct call expressions:** `_input_objects_visible`; `_support_ids`; `_support_visible`; `row.get`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 3, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4e3c42ba88e86f01c22e6a883da2d8f28ad8e38818e393555dd92ebaa91a872d`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_row_inputs_visible).

### `_visible_inquiry_rows`

[Current source L1800–1852](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1800). **Source-matched prior reconstruction.**

**Input contract:** `_visible_inquiry_rows(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, rows: list[dict[str, Any]], snapshot: RetrievalSnapshot | None, *, include_focus: bool=False, require_focus: bool=False)`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `[]`; `[row for row, evidence, identities in zip(rows, support, objects, strict=True) if set(evidence) <= visible_evidence and identities <= visible_objects.keys() and (not require_focus or bool(set(row['focus_object_ids']) & visible_objects.keys()))]`.

**Process / meaning:** - `_visible_inquiry_rows` batches source/identity predicates over a fresh read union but independently requires each row's entire support and explicit inputs; include_focus adds every focus Object, require_focus needs at least one readable focus without borrowing from sibling rows. Sources pass current and optional snapshot visibility. No authorization result escapes this fresh read.

**Direct call expressions:** `ObjectId`; `_support_ids`; `_visible_evidence_ids`; `bool`; `row.get`; `set`; `sorted`; `tuple`; `visible_identity_representatives`; `visible_objects.keys`; `zip`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bea31e6239f9a99ddccaadc1da71e761e82a1e60261cbc56bebb53b3bf5507ad`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_visible_inquiry_rows).

### `_support_visible`

[Current source L1855–1865](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1855). **Source-matched prior reconstruction.**

**Input contract:** `_support_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext, evidence_ids: tuple[EvidenceId, ...], snapshot: RetrievalSnapshot | None)`.

**Output contract:** `bool`. Explicit return shapes: `_current_evidence_visible(cursor, tenant_id, principal, evidence_ids) and (snapshot is None or _evidence_visible_at_snapshot(cursor, tenant_id, principal, snapshot, evidence_ids))`.

**Process / meaning:** - `_support_visible` combines current Evidence permission with frozen visibility when supplied. `_writer_support_visible` requires matching tenant principal plus that check; principal=None is legacy direct-fixture compatibility only and rejects document sections instead of inferring entitlements from compartments.

**Direct call expressions:** `_current_evidence_visible`; `_evidence_visible_at_snapshot`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 3, 'scripts': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `06e37314a61e94b764c443a66c6adee92a0c57495485583a0313a752979eb582`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_support_visible).

### `_writer_support_visible`

[Current source L1868–1886](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1868). **Source-matched prior reconstruction.**

**Input contract:** `_writer_support_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext | None, evidence_ids: tuple[EvidenceId, ...], snapshot: RetrievalSnapshot | None)`.

**Output contract:** `bool`. Explicit return shapes: `principal.tenant_id == tenant_id and _support_visible(cursor, tenant_id, principal, evidence_ids, snapshot)`; `cursor.fetchone() is None`.

**Process / meaning:** - `_support_visible` combines current Evidence permission with frozen visibility when supplied. `_writer_support_visible` requires matching tenant principal plus that check; principal=None is legacy direct-fixture compatibility only and rejects document sections instead of inferring entitlements from compartments.

**Direct call expressions:** `_support_visible`; `cursor.execute`; `cursor.fetchone`; `list`; `str`.

**Persistent relation candidates:** `evidence.document_revision_sections`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2f19d3b9c43558d8cee1c70654dbfc50ded5fe37f50eefe17dcbc57262c7c17f`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_writer_support_visible).

### `_inquiry_writer_visible`

[Current source L1889–1896](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1889). **Source-matched prior reconstruction.**

**Input contract:** `_inquiry_writer_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext | None, investigation_id: str, snapshot: RetrievalSnapshot | None)`.

**Output contract:** `bool`. Explicit return shapes: `_inquiry_writers_visible(cursor, tenant_id, principal, (investigation_id,), snapshot)`.

**Process / meaning:** - `_inquiry_writer_visible` delegates one ID to `_inquiry_writers_visible`. The latter requires all requested tenant rows exist and combined current compartments fit principal, unions complete source/input Object closure and authorizes it. Optional checked_inputs shares only already-successful same tenant/principal/snapshot support/identity predicates within an uninterrupted boundary, namespaced by hash; inquiry rows/current access are always reread. Failed inputs are never added to the checked set.

**Direct call expressions:** `_inquiry_writers_visible`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 4, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5530611357a6e5280b036f1d3e23f446bf625f0b98c25a24058768fd8803f5d2`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_inquiry_writer_visible).

### `_inquiry_writers_visible`

[Current source L1899–1966](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:1899). **Source-matched prior reconstruction.**

**Input contract:** `_inquiry_writers_visible(cursor: Any, tenant_id: TenantId, principal: PrincipalContext | None, investigation_ids: tuple[str, ...], snapshot: RetrievalSnapshot | None, *, checked_inputs: set[str] | None=None)`.

**Output contract:** `bool`. Explicit return shapes: `True`; `False`; `_writer_support_visible(cursor, tenant_id, principal, evidence_ids, snapshot) and _input_objects_visible(cursor, tenant_id, principal, object_ids, snapshot)`; `False`; `False`; `True`.

**Process / meaning:** - `_inquiry_writer_visible` delegates one ID to `_inquiry_writers_visible`. The latter requires all requested tenant rows exist and combined current compartments fit principal, unions complete source/input Object closure and authorizes it. Optional checked_inputs shares only already-successful same tenant/principal/snapshot support/identity predicates within an uninterrupted boundary, namespaced by hash; inquiry rows/current access are always reread. Failed inputs are never added to the checked set.

**Direct call expressions:** `ObjectId`; `_input_objects_visible`; `_support_ids`; `_writer_support_visible`; `any`; `checked_inputs.update`; `cursor.execute`; `cursor.fetchall`; `evidence_keys.items`; `evidence_keys.values`; `hashlib.sha256`; `hashlib.sha256(json.dumps([str(tenant_id), principal.model_dump(mode='json') if principal is not None else None, snapshot.model_dump(mode='json') if snapshot is not None else None], sort_keys=True).encode()).hexdigest`; `json.dumps`; `json.dumps([str(tenant_id), principal.model_dump(mode='json') if principal is not None else None, snapshot.model_dump(mode='json') if snapshot is not None else None], sort_keys=True).encode`; `object_keys.items`; `object_keys.values`; `principal.model_dump`; `set`; `snapshot.model_dump`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.investigation_seed_evidence`, `semantic_runs.investigations`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 4, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e89140e7691bda1524f0460ab3772287641728c215f14e2f816bacd1086fd651`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#investigations--_inquiry_writers_visible).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `InvestigationStoreError`

[Source L100–101](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:100); bases: `RuntimeError`.

Frontier state could not be safely read or changed.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `InvestigationStoreConflict`

[Source L104–105](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:104); bases: `InvestigationStoreError`.

A replay or concurrent effect disagreed with durable frontier state.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `InvestigationReviewRequired`

[Source L108–109](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:108); bases: `InvestigationStoreConflict`.

No opening committed; current candidate review is required before publication.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `InvestigationCapacityExceeded`

[Source L112–113](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:112); bases: `InvestigationStoreError`.

The tenant's bounded open-investigation backlog is full.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `InvestigationActivationRecord`

[Source L116–144](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:116); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| investigation_id | `NonEmpty` | required / no declared default |
| handle | `InvestigationHandle` | required / no declared default |
| focus_object_ids | `Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]` | required / no declared default |
| question | `Annotated[str, Field(min_length=1, max_length=1000)]` | required / no declared default |
| materiality | `Annotated[str, Field(min_length=1)]` | required / no declared default |
| resolution_need | `Annotated[str, Field(min_length=1, max_length=2000)]` | required / no declared default |
| working_state | `Annotated[str, Field(min_length=1)] &#124; None` | `None` |
| next_needed | `Annotated[str, Field(min_length=1, max_length=2000)] &#124; None` | `None` |
| progress_count | `Annotated[int, Field(ge=0)]` | `0` |
| no_progress_count | `Annotated[int, Field(ge=0)]` | `0` |
| created_at | `datetime` | required / no declared default |
| created_evidence_sequence | `Annotated[int, Field(ge=1)]` | required / no declared default |
| last_evaluated_evidence_sequence | `Annotated[int, Field(ge=1)]` | required / no declared default |
| matching_evidence_sequence | `Annotated[int, Field(ge=1)]` | required / no declared default |
| matching_evidence_ids | `Annotated[tuple[EvidenceId, ...], Field(min_length=1)]` | required / no declared default |
| activation_routes | `Annotated[tuple[InvestigationActivationRoute, ...], Field(min_length=1)]` | required / no declared default |

### `InvestigationActivation`

[Source L147–163](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:147); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| records | `tuple[InvestigationActivationRecord, ...]` | `()` |
| question_uncertainties | `tuple[QuestionUncertainty, ...]` | `()` |
| question_read_receipts | `tuple[InquiryReadReceipt, ...]` | `()` |
| expired_investigation_ids | `tuple[NonEmpty, ...]` | `()` |
| open_investigation_backlog | `Annotated[int, Field(ge=0)]` | `0` |

### `InvestigationOpenEffect`

[Source L166–207](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:166); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| effect_ordinal | `Annotated[int, Field(ge=1)]` | required / no declared default |
| question | `Annotated[str, Field(min_length=1, max_length=1000)]` | required / no declared default |
| normalized_question | `NonEmpty` | required / no declared default |
| materiality | `Annotated[str, Field(min_length=1)]` | required / no declared default |
| resolution_need | `Annotated[str, Field(min_length=1, max_length=2000)]` | required / no declared default |
| focus_object_ids | `Annotated[tuple[ObjectId, ...], Field(min_length=1)]` | required / no declared default |
| seed_evidence_ids | `Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=8)]` | required / no declared default |
| access_compartments | `tuple[str, ...]` | `()` |
| input_evidence_ids | `tuple[EvidenceId, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| input_object_ids | `tuple[ObjectId, ...]` | `Field(default=(), exclude_if=lambda v: not v)` |
| reviewed_investigation_ids | `tuple[str, ...]` | `()` |
| novelty_reason | `Annotated[str, Field(min_length=1, max_length=2000)] &#124; None` | `None` |
| reuse_investigation_id | `str &#124; None` | `None` |

### `InvestigationDecisionEffect`

[Source L210–241](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:210); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| effect_ordinal | `Annotated[int, Field(ge=1)]` | required / no declared default |
| investigation_id | `NonEmpty` | required / no declared default |
| disposition | `InvestigationDisposition` | required / no declared default |
| reason | `NonEmpty` | required / no declared default |
| evidence_ids | `tuple[EvidenceId, ...]` | `()` |
| matched_evidence_sequence | `Annotated[int, Field(ge=1)]` | required / no declared default |
| working_state | `Annotated[str, Field(min_length=1)] &#124; None` | `None` |
| next_needed | `Annotated[str, Field(min_length=1, max_length=2000)] &#124; None` | `None` |
| durability | `InvestigationDurability &#124; None` | `None` |
| represented_by_proposition_id | `PropositionId &#124; None` | `None` |

### `InvestigationStore`

[Source L244–331](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:244); bases: `Protocol`.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `PostgresInvestigationStore`

[Source L334–1573](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/investigations.py:334); bases: none.

Bounded noncanonical frontier using existing Evidence and Object bindings.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `PostgresInvestigationStore.__init__` | 338 | unannotated here | Name |
| `_clock` | `PostgresInvestigationStore.__init__` | 339 | unannotated here | BoolOp |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
