# `src/fyralis/app/capability_requests.py`

**Owner:** Controlled human request workflow. **Scope:** shared_boundary.

Own request/event/answer attribution and actual human interaction authority; a semantic recipient selection does not authorize sending.

Current source: [src/fyralis/app/capability_requests.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:1). SHA256 `cfe575fceb2dc79cb0f4cdc0e709e7b4a92fef05835234211ed32dd3e4dada86`. Whole file 997 lines; 29 selected functions and 5 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L11](../03-removal-register.md#L11); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `CapabilityRequestService.__init__`

[Current source L95–116](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:95). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.__init__(self, connect: Callable[[], Connection[Any]], *, inquiries: CapabilityInquiryService, retrieval: PostgresRetrieval, evidence: EvidenceLedger, objects: ObjectRegistry, authorizer: OperationAuthorizer | None=None, learning_principal: PrincipalContext | None=None, clock: Clock | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CapabilityRequestService.__init__`: joins inquiry/native capability store, Retrieval/Evidence/Objects, optional operational authorizer and installed Learning principal. <a id="capability-requests-CapabilityRequestService-grant-118"></a>`grant`: requires host grant, compartment subset and optional exact role; failure denies.

**Direct call expressions:** `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `30da5e1a4d7f22c95c75c57f8e6e1b05749fd531fc190b86076aab36fa9e5d8a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService---init-95).

### `CapabilityRequestService.grant`

[Current source L118–130](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:118). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.grant(self, principal: PrincipalContext, provider: ObjectId, role: Role | None=None)`.

**Output contract:** `CapabilityOperationGrant`. Explicit return shapes: `grant`.

**Process / meaning:** `CapabilityRequestService.__init__`: joins inquiry/native capability store, Retrieval/Evidence/Objects, optional operational authorizer and installed Learning principal. <a id="capability-requests-CapabilityRequestService-grant-118"></a>`grant`: requires host grant, compartment subset and optional exact role; failure denies.

**Direct call expressions:** `PermissionError`; `self._authorizer`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 29 repository call-name candidates; roots `{'src': 13, 'tests': 16}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `42b971356b6dd5f32218e0aa12307ae234d4cfd261e41e5a3f7f6c7bd708e89f`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-grant-118).

### `CapabilityRequestService._decode`

[Current source L133–137](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:133). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._decode(row: Any)`.

**Output contract:** `tuple[CapabilityRequest, PrincipalContext]`. Explicit return shapes: `(CapabilityRequest.model_validate_json(json.dumps(row[0])), PrincipalContext.model_validate_json(json.dumps(row[1])))`.

**Process / meaning:** `_decode`: parses canonical request and origin principal. <a id="capability-requests-CapabilityRequestService--load-139"></a>`_load`: loads latest request in tenant and authorizes full record; absent denies. <a id="capability-requests-CapabilityRequestService--authorize-record-153"></a>`_authorize_record`: within native capability boundary checks provider grant, complete capability and both review bases, then traverses operational input Evidence ancestors using attributes with deduplication and native authorized get. SQL identity_visible must accept requester/provider and every operational Object ancestor. Saved histories cannot bypass revoked uncited ancestors.

**Direct call expressions:** `CapabilityRequest.model_validate_json`; `PrincipalContext.model_validate_json`; `json.dumps`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 18 repository call-name candidates; roots `{'src': 11, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `df1f29d4c3f8a7d2824a965eb3a9bf91b3f18a87ac415c26d82caef23ad83476`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--decode-133).

### `CapabilityRequestService._load`

[Current source L139–151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:139). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._load(self, connection: Connection[Any], principal: PrincipalContext, request_id: str)`.

**Output contract:** `tuple[CapabilityRequest, PrincipalContext]`. Explicit return shapes: `(record, origin)`.

**Process / meaning:** `_decode`: parses canonical request and origin principal. <a id="capability-requests-CapabilityRequestService--load-139"></a>`_load`: loads latest request in tenant and authorizes full record; absent denies. <a id="capability-requests-CapabilityRequestService--authorize-record-153"></a>`_authorize_record`: within native capability boundary checks provider grant, complete capability and both review bases, then traverses operational input Evidence ancestors using attributes with deduplication and native authorized get. SQL identity_visible must accept requester/provider and every operational Object ancestor. Saved histories cannot bypass revoked uncited ancestors.

**Direct call expressions:** `PermissionError`; `connection.execute`; `connection.execute('SELECT record,origin_principal FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND request_id=%s ORDER BY version DESC LIMIT 1', (str(principal.tenant_id), request_id)).fetchone`; `self._authorize_record`; `self._decode`; `str`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 38 repository call-name candidates; roots `{'src': 33, 'scripts': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `798a4730fe169c990d1338ef5564883c72d26e0f819bc12437acd321251db9fe`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--load-139).

### `CapabilityRequestService._authorize_record`

[Current source L153–193](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:153). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._authorize_record(self, principal: PrincipalContext, record: CapabilityRequest, origin: PrincipalContext)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_decode`: parses canonical request and origin principal. <a id="capability-requests-CapabilityRequestService--load-139"></a>`_load`: loads latest request in tenant and authorizes full record; absent denies. <a id="capability-requests-CapabilityRequestService--authorize-record-153"></a>`_authorize_record`: within native capability boundary checks provider grant, complete capability and both review bases, then traverses operational input Evidence ancestors using attributes with deduplication and native authorized get. SQL identity_visible must accept requester/provider and every operational Object ancestor. Saved histories cannot bypass revoked uncited ancestors.

**Direct call expressions:** `EvidenceId`; `PermissionError`; `attrs.get`; `c.execute`; `c.execute("SELECT 1 FROM unnest(%s::text[]) AS named(id) WHERE NOT objects.identity_visible(%s,named.id,'',%s) LIMIT 1", (list(map(str, object_ids)), str(principal.tenant_id), sorted(principal.compartments))).fetchone`; `dict`; `json.loads`; `list`; `map`; `object_ids.update`; `pending.extend`; `pending.pop`; `seen.add`; `self._capabilities.authorization_boundary`; `self._connect`; `self._evidence.get`; `self._inquiries.authorize_capability_disclosure`; `self._inquiries.authorize_review_disclosure`; `self.grant`; `set`; `sorted`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `43ab563df6efe58994125d4d4e0fe1c591eb9340562c007085fa519c8f7b1a97`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--authorize-record-153).

### `CapabilityRequestService.presentation`

[Current source L195–265](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:195). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.presentation(self, principal: PrincipalContext, record: CapabilityRequest)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'roles': sorted(grant.roles), 'actor_object_id': str(grant.actor_object_id), 'names': names, 'resources': [{'object_id': str(oid), 'name': names[str(oid)]} for oid in sorted(grant.resource_object_ids, key=str) if str(oid) in names], 'sources': sources}`.

**Process / meaning:** `presentation`: first current authorized get; resolves names for actors/reviewer recipient/committed and grant resources, reads exact origin capability versions, review/routing State sources and capability source closure. Native Evidence reads supply selectable source labels; own operational JSON produces an attributed action/note label. Returns roles/actor/names/resource choices/sources. Sorting-reference lambda orders capability ID/version. <a id="capability-requests-CapabilityRequestService-original-source-267"></a>`original_source` allows only disclosed source choices then rereads and returns content/locator/time. <a id="capability-requests-CapabilityRequestService-operator-context-285"></a>`operator_context` resolves current actor/resources from grant without inference.

**Direct call expressions:** `EvidenceId`; `c.cursor`; `cmd.get`; `evidence.candidate.content.replace`; `ids.update`; `json.loads`; `original.get`; `references.add`; `report.get`; `selected.add`; `selected.update`; `self._capabilities._state_evidence_ids`; `self._capabilities.get`; `self._capabilities.source_evidence_ids`; `self._connect`; `self._evidence.get`; `self._load`; `self._objects.get`; `self.get`; `self.grant`; `set`; `sorted`; `sources.append`; `states.update`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8532c303d883066e2a5583e54984b5ac1638c5bd48232d7fcde50d3340a45c1a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-presentation-195).

### `CapabilityRequestService.original_source`

[Current source L267–283](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:267). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.original_source(self, principal: PrincipalContext, request_id: str, evidence_id: EvidenceId)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'evidence_id': str(evidence_id), 'content': candidate.content, 'source_locator': candidate.source_locator, 'recorded_at': source.recorded_at.isoformat()}`.

**Process / meaning:** `presentation`: first current authorized get; resolves names for actors/reviewer recipient/committed and grant resources, reads exact origin capability versions, review/routing State sources and capability source closure. Native Evidence reads supply selectable source labels; own operational JSON produces an attributed action/note label. Returns roles/actor/names/resource choices/sources. Sorting-reference lambda orders capability ID/version. <a id="capability-requests-CapabilityRequestService-original-source-267"></a>`original_source` allows only disclosed source choices then rereads and returns content/locator/time. <a id="capability-requests-CapabilityRequestService-operator-context-285"></a>`operator_context` resolves current actor/resources from grant without inference.

**Direct call expressions:** `PermissionError`; `self._evidence.get`; `self.get`; `self.presentation`; `source.recorded_at.isoformat`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a603788711e48021f84059e04e5c32f869c3adadf294fcc6c996c0675166d7f8`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-original-source-267).

### `CapabilityRequestService.operator_context`

[Current source L285–298](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:285). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.operator_context(self, principal: PrincipalContext, provider: ObjectId)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'roles': sorted(grant.roles), 'actor_object_id': str(grant.actor_object_id), 'actor_name': actor.canonical_name if actor else 'Operator', 'resources': resources}`.

**Process / meaning:** `presentation`: first current authorized get; resolves names for actors/reviewer recipient/committed and grant resources, reads exact origin capability versions, review/routing State sources and capability source closure. Native Evidence reads supply selectable source labels; own operational JSON produces an attributed action/note label. Returns roles/actor/names/resource choices/sources. Sorting-reference lambda orders capability ID/version. <a id="capability-requests-CapabilityRequestService-original-source-267"></a>`original_source` allows only disclosed source choices then rereads and returns content/locator/time. <a id="capability-requests-CapabilityRequestService-operator-context-285"></a>`operator_context` resolves current actor/resources from grant without inference.

**Direct call expressions:** `resources.append`; `self._objects.get`; `self.grant`; `sorted`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fe36f47f9bd1c9ed874e11414a012098d037280cee0f178f255fe51d81f25b8e`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-operator-context-285).

### `CapabilityRequestService.get`

[Current source L300–302](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:300). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.get(self, principal: PrincipalContext, request_id: str)`.

**Output contract:** `CapabilityRequest`. Explicit return shapes: `self._load(connection, principal, request_id)[0]`.

**Process / meaning:** `get`: authorized latest `_load`. <a id="capability-requests-CapabilityRequestService-get-version-304"></a>`get_version`: exact immutable version with fresh full-record authorization. <a id="capability-requests-CapabilityRequestService-catalog-320"></a>`catalog`: requires provider grant; optional Learning identity must share tenant; each catalog capability passes disclosure and denied ones are omitted. <a id="capability-requests-CapabilityRequestService-history-342"></a>`history`: current authorization then every version is independently authorized. <a id="capability-requests-CapabilityRequestService-list-359"></a>`list`: up to100 latest provider requests, omitting individually denied records.

**Direct call expressions:** `self._connect`; `self._load`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5524 repository call-name candidates; roots `{'src': 2885, 'scripts': 879, 'tests': 1329, 'fyralis_evaluation': 425, 'demo': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2876db758f5ecc85ec17e2c33190a10ad12b404dc6fd3b94b1c4c7244fb9ec5a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-get-300).

### `CapabilityRequestService.get_version`

[Current source L304–318](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:304). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.get_version(self, principal: PrincipalContext, request_id: str, version: int)`.

**Output contract:** `CapabilityRequest`. Explicit return shapes: `record`.

**Process / meaning:** `get`: authorized latest `_load`. <a id="capability-requests-CapabilityRequestService-get-version-304"></a>`get_version`: exact immutable version with fresh full-record authorization. <a id="capability-requests-CapabilityRequestService-catalog-320"></a>`catalog`: requires provider grant; optional Learning identity must share tenant; each catalog capability passes disclosure and denied ones are omitted. <a id="capability-requests-CapabilityRequestService-history-342"></a>`history`: current authorization then every version is independently authorized. <a id="capability-requests-CapabilityRequestService-list-359"></a>`list`: up to100 latest provider requests, omitting individually denied records.

**Direct call expressions:** `PermissionError`; `c.execute`; `c.execute('SELECT record,origin_principal FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND request_id=%s AND version=%s', (str(principal.tenant_id), request_id, version)).fetchone`; `self._authorize_record`; `self._connect`; `self._decode`; `str`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9ff14942f0a9edefb8db0f828b3bf3cc394bb51009f8640824a4467e6c58d181`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-get-version-304).

### `CapabilityRequestService.catalog`

[Current source L320–340](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:320). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.catalog(self, principal: PrincipalContext, provider: ObjectId)`.

**Output contract:** `tuple[CapabilityView, ...]`. Explicit return shapes: `tuple(result)`.

**Process / meaning:** `get`: authorized latest `_load`. <a id="capability-requests-CapabilityRequestService-get-version-304"></a>`get_version`: exact immutable version with fresh full-record authorization. <a id="capability-requests-CapabilityRequestService-catalog-320"></a>`catalog`: requires provider grant; optional Learning identity must share tenant; each catalog capability passes disclosure and denied ones are omitted. <a id="capability-requests-CapabilityRequestService-history-342"></a>`history`: current authorization then every version is independently authorized. <a id="capability-requests-CapabilityRequestService-list-359"></a>`list`: up to100 latest provider requests, omitting individually denied records.

**Direct call expressions:** `CapabilityReference`; `PermissionError`; `result.append`; `self._capabilities.catalog`; `self._inquiries.authorize_capability_disclosure`; `self.grant`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 16 repository call-name candidates; roots `{'src': 7, 'scripts': 2, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `37c203bd328d4fb73731475997e476a984782abf408fc78bfc5fa55e059d12e3`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-catalog-320).

### `CapabilityRequestService.history`

[Current source L342–357](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:342). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.history(self, principal: PrincipalContext, request_id: str)`.

**Output contract:** `tuple[CapabilityRequest, ...]`. Explicit return shapes: `tuple(values)`.

**Process / meaning:** `get`: authorized latest `_load`. <a id="capability-requests-CapabilityRequestService-get-version-304"></a>`get_version`: exact immutable version with fresh full-record authorization. <a id="capability-requests-CapabilityRequestService-catalog-320"></a>`catalog`: requires provider grant; optional Learning identity must share tenant; each catalog capability passes disclosure and denied ones are omitted. <a id="capability-requests-CapabilityRequestService-history-342"></a>`history`: current authorization then every version is independently authorized. <a id="capability-requests-CapabilityRequestService-list-359"></a>`list`: up to100 latest provider requests, omitting individually denied records.

**Direct call expressions:** `c.execute`; `c.execute('SELECT record,origin_principal FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND request_id=%s ORDER BY version', (str(principal.tenant_id), request_id)).fetchall`; `self._authorize_record`; `self._connect`; `self._decode`; `self.get`; `str`; `tuple`; `values.append`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 85 repository call-name candidates; roots `{'src': 15, 'scripts': 6, 'tests': 61, 'demo': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ae02bc3a631001116a2b66e4e0abf1c851130d409397943351d937719de79391`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-history-342).

### `CapabilityRequestService.list`

[Current source L359–379](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:359). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.list(self, principal: PrincipalContext, provider: ObjectId)`.

**Output contract:** `tuple[CapabilityRequest, ...]`. Explicit return shapes: `tuple(result)`.

**Process / meaning:** `get`: authorized latest `_load`. <a id="capability-requests-CapabilityRequestService-get-version-304"></a>`get_version`: exact immutable version with fresh full-record authorization. <a id="capability-requests-CapabilityRequestService-catalog-320"></a>`catalog`: requires provider grant; optional Learning identity must share tenant; each catalog capability passes disclosure and denied ones are omitted. <a id="capability-requests-CapabilityRequestService-history-342"></a>`history`: current authorization then every version is independently authorized. <a id="capability-requests-CapabilityRequestService-list-359"></a>`list`: up to100 latest provider requests, omitting individually denied records.

**Direct call expressions:** `c.execute`; `c.execute('SELECT DISTINCT ON(request_id) record,origin_principal,request_id,version FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND provider_object_id=%s ORDER BY request_id,version DESC LIMIT 100', (str(principal.tenant_id), str(provider))).fetchall`; `result.append`; `self._authorize_record`; `self._connect`; `self._decode`; `self.grant`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 818 repository call-name candidates; roots `{'src': 389, 'scripts': 158, 'tests': 236, 'fyralis_evaluation': 35}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c357746d3a8267c3b4a342ff21cb0068054869d024dd0603c089ac891360af93`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-list-359).

### `CapabilityRequestService._lock`

[Current source L381–390](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:381). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._lock(self, c: Connection[Any], principal: PrincipalContext, provider: ObjectId, command_id: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_lock`: exclusive ObjectPublicationFence plus provider and principal-command advisory transaction locks. <a id="capability-requests-CapabilityRequestService--replay-392"></a>`_replay`: exact principal command digest; changed payload conflicts; matching record reauthorizes custody and returns replayed receipt.

**Direct call expressions:** `ObjectPublicationFence.acquire`; `c.execute`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 16 repository call-name candidates; roots `{'src': 16}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `62b772551f9bfc3452ce1b5d1acbd3430e66089f8a4dbf2fa807eee2678952ba`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--lock-381).

### `CapabilityRequestService._replay`

[Current source L392–407](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:392). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._replay(self, c: Connection[Any], principal: PrincipalContext, command_id: str, digest: str)`.

**Output contract:** `CapabilityRequestReceipt | None`. Explicit return shapes: `None`; `CapabilityRequestReceipt(request=record, replayed=True)`.

**Process / meaning:** `_lock`: exclusive ObjectPublicationFence plus provider and principal-command advisory transaction locks. <a id="capability-requests-CapabilityRequestService--replay-392"></a>`_replay`: exact principal command digest; changed payload conflicts; matching record reauthorizes custody and returns replayed receipt.

**Direct call expressions:** `CapabilityRequestConflict`; `CapabilityRequestReceipt`; `c.execute`; `c.execute('SELECT record,origin_principal,command_digest FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND principal_id=%s AND command_id=%s', (str(principal.tenant_id), str(principal.principal_id), command_id)).fetchone`; `self._authorize_record`; `self._decode`; `str`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3a18a19fd1a4389f633078f75e1561e49019e383f1f814df9d2ee5e568b95e11`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--replay-392).

### `CapabilityRequestService._save`

[Current source L409–448](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:409). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._save(self, c: Connection[Any], principal: PrincipalContext, origin: PrincipalContext, grant: CapabilityOperationGrant, command_id: str, digest: str, action: str, record: CapabilityRequest)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `CapabilityRequestReceipt(request=record)`.

**Process / meaning:** `_save`: publication-fences request+actor, inserts immutable version/action/origin/authenticated command fields and clock, then requires grant equality before returning. Caller transaction owns atomicity.

**Direct call expressions:** `CapabilityRequestReceipt`; `Jsonb`; `ObjectPublicationFence.check`; `PermissionError`; `c.execute`; `origin.model_dump`; `record.model_dump`; `self._clock.now`; `self.grant`; `str`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. SQL mutation syntax is present.

**Local explicit raises:** `PermissionError`.

**Connections:** 60 repository call-name candidates; roots `{'src': 48, 'scripts': 12}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9dcf4fbde94aaa00ec8e7e34337981208cff6fd600ae4fe96d2fdd0ad2bb0382`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--save-409).

### `CapabilityRequestService._human_evidence`

[Current source L450–520](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:450). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._human_evidence(self, c: Connection[Any], principal: PrincipalContext, origin: PrincipalContext, grant: CapabilityOperationGrant, request_id: str, command: CreateCapabilityRequest | CapabilityOperationCommand, terms: CapabilityRequestTerms, record: CapabilityRequest | None=None)`.

**Output contract:** `EvidenceId`. Explicit return shapes: `appended.evidence.evidence_id`.

**Process / meaning:** `_human_evidence`: nested borrowed factory yields the existing transaction connection. Reads capability source closure plus prior request Evidence and command inventory/report sources/resources, authorizes all sources, freezes snapshot, appends original JSON of human declaration (explicitly not verification/Goal intent) with actor and transitive Evidence/Object metadata. Stable hashed command supports append idempotency.

**Direct call expressions:** `PermissionError`; `RunId`; `any`; `append_human_report`; `cast`; `command.model_dump`; `goal_digest`; `inputs.update`; `isinstance`; `json.dumps`; `objects.update`; `self._capabilities.get`; `self._capabilities.source_evidence_ids`; `self._evidence.get`; `self._retrieval.freeze_snapshot`; `set`; `sorted`; `str`; `terms.model_dump`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c7243ac4217d248c43853694fe03421bbbb7d2fd91814c8f263d9e014b3ba81a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--human-evidence-450).

### `CapabilityRequestService._human_evidence.borrowed`

[Current source L462–463](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:462). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._human_evidence.borrowed()`.

**Output contract:** `Iterator[Connection[Any]]`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CapabilityRequestService._human_evidence.borrowed`: yields exactly caller's existing transaction connection to append_human_report; it opens no separate transaction or commit. The parent operation owns atomic request/Evidence publication.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a98a2156a38b3900e09bb0263f536c0a0e40e89e95906437f07bbc5a514a2c8e`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--human-evidence-borrowed-462).

### `CapabilityRequestService.create`

[Current source L522–557](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:522). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.create(self, principal: PrincipalContext, command: CreateCapabilityRequest)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `replay`; `self._save(c, principal, origin, grant, command.command_id, digest, 'create', record)`.

**Process / meaning:** `create`: request role and current capability disclosure; provider must match an active capability. Transaction locks/replay precede UUID/new_request and native human Evidence append; `_save` commits request and Evidence together.

**Direct call expressions:** `CapabilityRequestConflict`; `PermissionError`; `c.transaction`; `command.model_dump`; `goal_digest`; `new_request`; `self._capabilities.get`; `self._clock.now`; `self._connect`; `self._human_evidence`; `self._inquiries.authorize_capability_disclosure`; `self._lock`; `self._replay`; `self._save`; `self.grant`; `uuid4`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`, `PermissionError`.

**Connections:** 138 repository call-name candidates; roots `{'src': 3, 'scripts': 9, 'tests': 126}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d244c2f898832d5c8dd112eadb939cf915f7788e784f84b892383ed361515385`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-create-522).

### `CapabilityRequestService._inputs_current`

[Current source L559–591](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:559). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._inputs_current(self, c: Connection[Any], origin: PrincipalContext, record: CapabilityRequest)`.

**Output contract:** `bool`. Explicit return shapes: `False`; `False`; `all((version <= versions.get(obj, 0) for obj, version in rows))`.

**Process / meaning:** `_inputs_current`: requires assessment, exact active reviewed current assessed capability, and original review disclosure. Computes max observed State version in original trajectories/search rounds; SQL latest observed versions for those Objects must not exceed input versions. A new observed version makes commitment/start stale.

**Direct call expressions:** `all`; `c.execute`; `c.execute("SELECT e.object_id,max(f.state_version) FROM semantic_runs.object_local_state_entry_versions e JOIN semantic_runs.object_local_state_effects f ON f.tenant_id=e.tenant_id AND f.effect_id=e.formation_effect_id WHERE e.tenant_id=%s AND e.access_scope_digest=%s AND e.formation_mode='observed' AND e.object_id=ANY(%s) GROUP BY e.object_id", (*self._capabilities._scope(origin), list(map(str, versions)))).fetchall`; `list`; `map`; `max`; `self._capabilities._scope`; `self._capabilities.current`; `self._inquiries.authorize_review_disclosure`; `versions.get`.

**Persistent relation candidates:** `semantic_runs.object_local_state_effects`, `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `422584280859789daff8bf64f7c751e8386382b20275e7307c646582cb787155`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--inputs-current-559).

### `CapabilityRequestService._collision`

[Current source L593–621](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:593). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._collision(self, c: Connection[Any], principal: PrincipalContext, record: CapabilityRequest, command: CapabilityOperationCommand)`.

**Output contract:** `bool`. Explicit return shapes: `False`; `True`; `False`.

**Process / meaning:** `_collision`: if committing, scans latest other provider requests; any nonfailed/noncancelled commitment with same reservation or conflicting resources blocks. <a id="capability-requests-CapabilityRequestService-operate-623"></a>`operate`: applies action role, requester identity for revisions/uncommitted withdrawals and resource grant subset; inside lock/replay reloads and checks currentness for commit/start. First transition probes validity/collision with placeholder Evidence, then appends native human source and applies transition with real Evidence, saving atomically. No planning claim itself sends work.

**Direct call expressions:** `CapabilityRequest.model_validate_json`; `c.execute`; `c.execute('SELECT DISTINCT ON(request_id) record FROM semantic_runs.capability_request_versions WHERE tenant_id=%s AND provider_object_id=%s AND request_id<>%s ORDER BY request_id,version DESC', (str(principal.tenant_id), str(record.terms.provider_object_id), record.request_id)).fetchall`; `json.dumps`; `resource_conflicts`; `str`.

**Persistent relation candidates:** `semantic_runs.capability_request_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `238e39ec5018bbff7717b3c19531b323fe1f943b8695f7aba9cac22da947638a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--collision-593).

### `CapabilityRequestService.operate`

[Current source L623–685](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:623). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.operate(self, principal: PrincipalContext, request_id: str, command: CapabilityOperationCommand)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `replay`; `self._save(c, principal, origin, grant, command.command_id, digest, command.action, result)`.

**Process / meaning:** `_collision`: if committing, scans latest other provider requests; any nonfailed/noncancelled commitment with same reservation or conflicting resources blocks. <a id="capability-requests-CapabilityRequestService-operate-623"></a>`operate`: applies action role, requester identity for revisions/uncommitted withdrawals and resource grant subset; inside lock/replay reloads and checks currentness for commit/start. First transition probes validity/collision with placeholder Evidence, then appends native human source and applies transition with real Evidence, saving atomically. No planning claim itself sends work.

**Direct call expressions:** `EvidenceId`; `PermissionError`; `c.transaction`; `command.model_dump`; `goal_digest`; `self._clock.now`; `self._collision`; `self._connect`; `self._human_evidence`; `self._inputs_current`; `self._load`; `self._lock`; `self._replay`; `self._save`; `self.get`; `self.grant`; `transition`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 19 repository call-name candidates; roots `{'tests': 19}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f162ae85b483ff42d6c87f3f1656c0ee6bcd08930de5cd19997f58ceeff651e1`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-operate-623).

### `CapabilityRequestService._need`

[Current source L688–704](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:688). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._need(record: CapabilityRequest)`.

**Output contract:** `CapabilityNeed`. Explicit return shapes: `CapabilityNeed(capability=terms.capability, requested_outcome=terms.assessment_text(), materiality='Assess prospective feasibility before a human commitment, not whether delivery has already happened. Dated authoritative reports may support current request conditions without independently verifying performance; keep that limit explicit. Future delivery acceptance happens after execution, so do not`.

**Process / meaning:** `_need`: creates exact prospective-feasibility request from terms, preserving attributed dated reports versus independent performance and delivery acceptance. <a id="capability-requests-CapabilityRequestService--before-review-706"></a>`_before_review`: reads/grants, allows answer to add Evidence without plan role, checks command replay/version and returns origin/grant/digest/need or a replay receipt.

**Direct call expressions:** `CapabilityNeed`; `terms.assessment_text`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ede5310f6b1c651ee9b386481b743c61758135f3d2c485f48b69153e0500a048`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--need-688).

### `CapabilityRequestService._before_review`

[Current source L706–733](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:706). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._before_review(self, principal: PrincipalContext, request_id: str, command: CapabilityReviewCommand | CapabilityReplyCommand, action: str)`.

**Output contract:** `tuple[CapabilityRequest | CapabilityRequestReceipt, PrincipalContext | None, CapabilityOperationGrant | None, str | None, CapabilityNeed | None]`. Explicit return shapes: `(replay, None, None, None, None)`; `(record, origin, grant, digest, self._need(record))`.

**Process / meaning:** `_need`: creates exact prospective-feasibility request from terms, preserving attributed dated reports versus independent performance and delivery acceptance. <a id="capability-requests-CapabilityRequestService--before-review-706"></a>`_before_review`: reads/grants, allows answer to add Evidence without plan role, checks command replay/version and returns origin/grant/digest/need or a replay receipt.

**Direct call expressions:** `CapabilityRequestConflict`; `command.model_dump`; `goal_digest`; `self._connect`; `self._load`; `self._need`; `self._replay`; `self.get`; `self.grant`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `413f3dfd4da192f295a7c7dccc9b642b614ffd945ba41613bb784f53bd264b38`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--before-review-706).

### `CapabilityRequestService._link_review`

[Current source L735–797](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:735). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._link_review(self, principal: PrincipalContext, origin: PrincipalContext, grant: CapabilityOperationGrant, record: CapabilityRequest, command: CapabilityReviewCommand | CapabilityReplyCommand, digest: str, action: str, review: CapabilityInquiryReview, *, feedback: bool=False, human_evidence_id: EvidenceId | None=None)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `replay`; `self._save(c, principal, origin, grant, command.command_id, digest, action, updated)`.

**Process / meaning:** `_link_review`: rejects admission rejection/incomplete/multiple outcomes, constructs RequestAssessment tied to terms version and seed, reauthorizes newly acquired full review basis, transaction-locks/replays/rechecks request version, performs assessment_transition and optionally appends new human Evidence ID before `_save`. The native review remains durable if request changed while model ran.

**Direct call expressions:** `CapabilityRequestConflict`; `RequestAssessment`; `any`; `assessment_transition`; `c.transaction`; `current.model_copy`; `len`; `self._connect`; `self._inputs_current`; `self._inquiries.authorize_review_disclosure`; `self._load`; `self._lock`; `self._replay`; `self._save`; `str`; `updated.model_copy`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b3f1cb7b0c843ac6aab32b6f7be85c757173315352176bcd010bda63eb85b343`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--link-review-735).

### `CapabilityRequestService.assess`

[Current source L799–823](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:799). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.assess(self, principal: PrincipalContext, request_id: str, command: CapabilityReviewCommand)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `record`; `self._link_review(principal, origin, grant, record, command, digest, 'assess', review)`.

**Process / meaning:** `assess`: plan gate, forbids supplied outcome Evidence and post-start/terminal statuses, invokes deterministic operational assessment command then links result. <a id="capability-requests-CapabilityRequestService-answer-825"></a>`answer`: requires issued human question, submits exact-recipient report, processes as original Learning principal through intake and links as prospective assessment or post-start feedback.

**Direct call expressions:** `CapabilityRequestConflict`; `ValueError`; `goal_digest`; `isinstance`; `self._before_review`; `self._inquiries.review`; `self._link_review`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`, `ValueError`.

**Connections:** 27 repository call-name candidates; roots `{'scripts': 2, 'tests': 25}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0ac7d5faea62ec4a9b876721d36f7471058629ebc30c8325e5fb49dddfe74926`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-assess-799).

### `CapabilityRequestService.answer`

[Current source L825–863](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:825). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.answer(self, principal: PrincipalContext, request_id: str, command: CapabilityReplyCommand, *, runner: SharedIdentityBatchRunner)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `record`; `self._link_review(principal, origin, grant, record, command, digest, 'answer', review, feedback=record.status in {'in_progress', 'awaiting_acceptance', 'fulfilled', 'failed', 'cancelled'}, human_evidence_id=answer.evidence_id)`.

**Process / meaning:** `assess`: plan gate, forbids supplied outcome Evidence and post-start/terminal statuses, invokes deterministic operational assessment command then links result. <a id="capability-requests-CapabilityRequestService-answer-825"></a>`answer`: requires issued human question, submits exact-recipient report, processes as original Learning principal through intake and links as prospective assessment or post-start feedback.

**Direct call expressions:** `CapabilityHumanAnswer`; `CapabilityRequestConflict`; `isinstance`; `self._before_review`; `self._inquiries.process_answer`; `self._inquiries.submit_answer`; `self._link_review`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`.

**Connections:** 72 repository call-name candidates; roots `{'src': 1, 'tests': 70, 'fyralis_evaluation': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `44d983df42b8b67043d7edba577107d3d227488afbd14d6e50a728faeb8ad342`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-answer-825).

### `CapabilityRequestService.learn`

[Current source L865–893](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:865). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService.learn(self, principal: PrincipalContext, request_id: str, command: CapabilityReviewCommand, *, runner: SharedIdentityBatchRunner)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `record`; `self._learn_evidence(principal, origin, grant, record, command, digest, need, runner=runner, action='learn')`.

**Process / meaning:** `learn`: selected Evidence must belong to request and native operational source, with exact request ID and report/accept/reject/fail/cancel/note action; intent/commitment cannot masquerade as outcome. <a id="capability-requests-CapabilityRequestService--learn-evidence-895"></a>`_learn_evidence`: shared intake/review route for verified caller custody; requires one route, blocks noncomplete prior batch, completes selected intake before Learning, resumes only open inquiry. Prospective statuses retain feasibility materiality; later episodes explicitly review attributed execution/acceptance, not broad reliability. Existing saved review command must match except derived open/closed resume choice, so frozen need wins. Links feedback and new Work Evidence where appropriate. No implicit unfinished-batch or paused-run recovery.

**Direct call expressions:** `ValueError`; `isinstance`; `json.loads`; `original.get`; `original.get('human_command', {}).get`; `self._before_review`; `self._evidence.get`; `self._learn_evidence`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 13 repository call-name candidates; roots `{'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4416b695f6d758344e7be399470fb31c42545a61b0b62abfbd32a8a72f99902e`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService-learn-865).

### `CapabilityRequestService._learn_evidence`

[Current source L895–997](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:895). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityRequestService._learn_evidence(self, principal: PrincipalContext, origin: PrincipalContext, grant: CapabilityOperationGrant, record: CapabilityRequest, command: CapabilityReviewCommand, digest: str, need: CapabilityNeed, *, runner: SharedIdentityBatchRunner, action: str)`.

**Output contract:** `CapabilityRequestReceipt`. Explicit return shapes: `self._link_review(principal, origin, grant, record, command, digest, action, review, feedback=not prospective, human_evidence_id=command.evidence_id if action != 'learn' else None)`.

**Process / meaning:** `learn`: selected Evidence must belong to request and native operational source, with exact request ID and report/accept/reject/fail/cancel/note action; intent/commitment cannot masquerade as outcome. <a id="capability-requests-CapabilityRequestService--learn-evidence-895"></a>`_learn_evidence`: shared intake/review route for verified caller custody; requires one route, blocks noncomplete prior batch, completes selected intake before Learning, resumes only open inquiry. Prospective statuses retain feasibility materiality; later episodes explicitly review attributed execution/acceptance, not broad reliability. Existing saved review command must match except derived open/closed resume choice, so frozen need wins. Links feedback and new Work Evidence where appropriate. No implicit unfinished-batch or paused-run recovery.

**Direct call expressions:** `CapabilityRequestConflict`; `c.execute`; `c.execute("SELECT r.identity_ready,b.status,r.event_id,r.status FROM evidence.route_outbox r LEFT JOIN workflow_assimilation.batch_members m USING(tenant_id,event_id) LEFT JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) WHERE r.tenant_id=%s AND r.evidence_id=%s AND r.semantic_route='assimilate'", (str(origin.tenant_id), str(command.evidence_id))).fetchall`; `c.execute('SELECT status FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s', (str(origin.tenant_id), record.assessment.investigation_id)).fetchone`; `goal_digest`; `len`; `need.model_copy`; `runner.run`; `saved_need.model_copy`; `self._connect`; `self._inquiries._review_run_id`; `self._inquiries._saved_requests`; `self._inquiries.review`; `self._link_review`; `self._need`; `str`.

**Persistent relation candidates:** `evidence.route_outbox`, `semantic_runs.investigations`, `workflow_assimilation.batch_members`, `workflow_assimilation.batches`. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityRequestConflict`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `252f6fef0d329014e2bddc200d0a4a14dad34aafdaa6ae0243828faaaa17c44c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-requests-CapabilityRequestService--learn-evidence-895).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CapabilityOperationGrant`

[Source L57–59](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:57); bases: `GoalDeclarationGrant`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| roles | `frozenset[Role]` | `frozenset()` |
| resource_object_ids | `frozenset[ObjectId]` | `frozenset()` |

### `CapabilityRequestReceipt`

[Source L65–67](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:65); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| request | `CapabilityRequest` | required / no declared default |
| replayed | `bool` | `False` |

### `CapabilityReviewCommand`

[Source L70–73](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:70); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| command_id | `str` | `Field(min_length=1, max_length=200, pattern='\\S')` |
| expected_version | `int` | `Field(ge=1)` |
| evidence_id | `EvidenceId &#124; None` | `None` |

### `CapabilityReplyCommand`

[Source L76–79](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:76); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| command_id | `str` | `Field(min_length=1, max_length=200, pattern='\\S')` |
| expected_version | `int` | `Field(ge=1)` |
| response_text | `str` | `Field(min_length=1, max_length=20000, pattern='\\S')` |

### `CapabilityRequestService`

[Source L94–997](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_requests.py:94); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `CapabilityRequestService.__init__` | 107 | unannotated here | Tuple |
| `_inquiries` | `CapabilityRequestService.__init__` | 107 | unannotated here | Tuple |
| `_retrieval` | `CapabilityRequestService.__init__` | 107 | unannotated here | Tuple |
| `_evidence` | `CapabilityRequestService.__init__` | 107 | unannotated here | Tuple |
| `_authorizer` | `CapabilityRequestService.__init__` | 113 | unannotated here | Tuple |
| `_clock` | `CapabilityRequestService.__init__` | 113 | unannotated here | Tuple |
| `_learning_principal` | `CapabilityRequestService.__init__` | 114 | unannotated here | Name |
| `_objects` | `CapabilityRequestService.__init__` | 115 | unannotated here | Name |
| `_capabilities` | `CapabilityRequestService.__init__` | 116 | unannotated here | Attribute |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
