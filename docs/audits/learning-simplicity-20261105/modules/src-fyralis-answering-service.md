# `src/fyralis/answering/service.py`

**Owner:** Answer dependency authorization. **Scope:** shared_boundary.

Authorize Learning-dependent inputs before answering, keeping current source rights and completed/observed meaning distinct.

Current source: [src/fyralis/answering/service.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:1). SHA256 `9bfeb204b67b9982aca4764afaa97e81bb239e35b75f3bdb00bf2cc917e21546`. Whole file 1473 lines; 5 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L05](../03-removal-register.md#L05); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `QuestionAnsweringService._reauthorize_inputs`

[Current source L178–206](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:178). **Source-matched prior reconstruction.**

**Input contract:** `QuestionAnsweringService._reauthorize_inputs(self, request: SemanticRunRequest, inputs: QuestionInputClosure, *, historical: bool)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Check identical receipts once inside the existing fresh read boundary.

**Direct call expressions:** `QuestionNotAnswered`; `checked.add`; `getattr`; `hashlib.sha256`; `hashlib.sha256(json.dumps([str(request.tenant_id), request.principal.model_dump(mode='json'), request.mode.value, request.context.snapshot.model_dump(mode='json'), historical, inputs.model_dump(mode='json')], sort_keys=True, separators=(',', ':')).encode()).hexdigest`; `inputs.model_dump`; `isinstance`; `json.dumps`; `json.dumps([str(request.tenant_id), request.principal.model_dump(mode='json'), request.mode.value, request.context.snapshot.model_dump(mode='json'), historical, inputs.model_dump(mode='json')], sort_keys=True, separators=(',', ':')).encode`; `request.context.snapshot.model_dump`; `request.principal.model_dump`; `self.authorization_boundary`; `set`; `str`; `verifier`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `QuestionNotAnswered`.

**Connections:** 5 repository call-name candidates; roots `{'src': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `23e7c98e3d023bda720959e5340bad00c951b49b85e4d73caadc03e019018e60`. [Prior detailed dossier](../../../system-reconstruction/semantic/16-answering-product.md#answering-service-questionansweringservice-reauthorize-inputs-l178).

### `QuestionAnsweringService.reauthorize_original`

[Current source L895–914](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:895). **Current function directly inspected for this audit.**

**Input contract:** `QuestionAnsweringService.reauthorize_original(self, principal: PrincipalContext, context: ContextBundle, item: ContextEvidence)`.

**Output contract:** `EvidenceId`. Explicit return shapes: `ids[0]`.

**Process / meaning:** Constructs a context limited to the selected original Evidence item, removing unrelated Object/proposition projections. Resolves current canonical exposure and separately checks current visible Evidence IDs. Requires exactly one matching visible original, otherwise raises QuestionNotAnswered; returns its canonical Evidence ID rather than accepting a model handle as authority.

**Direct call expressions:** `QuestionNotAnswered`; `cast`; `cast(ExposureResolver, self._bootstrapper).expose`; `context.model_copy`; `frozenset`; `len`; `self._evidence_reader.visible_ids`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `QuestionNotAnswered`.

**Connections:** 4 repository call-name candidates; roots `{'src': 1, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4ae9db22f2c5e7500618d4374386d00b84d0de25ab39e2f2662ce343ba9e11af`. [Prior detailed dossier](../../../system-reconstruction/semantic/16-answering-product.md#answering-service-questionansweringservice-reauthorize-original-l895).

### `QuestionAnsweringService.reauthorize_objects`

[Current source L916–937](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:916). **Source-matched prior reconstruction.**

**Input contract:** `QuestionAnsweringService.reauthorize_objects(self, principal: PrincipalContext, context: ContextBundle, items: tuple[ContextObject, ...])`.

**Output contract:** `dict[str, ObjectId]`. Explicit return shapes: `{}`; `{item.handle.token: item.object_id for item in exposed.objects}`.

**Process / meaning:** Resolve selected exact native identities and check their current visibility.

**Direct call expressions:** `QuestionNotAnswered`; `cast`; `cast(ExposureResolver, self._bootstrapper).expose`; `context.model_copy`; `frozenset`; `len`; `self._object_reader.visible_ids`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `QuestionNotAnswered`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4a3d1b7a0f8568b0d385c94f9d968b19cc2a0347a65d1cb67e1439819c42552e`. [Prior detailed dossier](../../../system-reconstruction/semantic/16-answering-product.md#answering-service-questionansweringservice-reauthorize-objects-l916).

### `QuestionAnsweringService.reauthorize_feedback`

[Current source L939–1037](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:939). **Source-matched prior reconstruction.**

**Input contract:** `QuestionAnsweringService.reauthorize_feedback(self, request: QuestionRequest)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Preserve every original dependency of supplied historical judgments.

**Direct call expressions:** `QuestionNotAnswered`; `SemanticRunRequest`; `capability_views.extend`; `checked.update`; `frozenset`; `hashlib.sha256`; `hashlib.sha256(request.principal.model_dump_json().encode()).hexdigest`; `isinstance`; `item.model_dump_json`; `learning_inputs.extend`; `list`; `missing.intersection`; `missing_objects.intersection`; `request.principal.model_dump_json`; `request.principal.model_dump_json().encode`; `self._evidence_reader.visible_ids`; `self._learning_input_authorizer`; `self._object_reader.visible_ids`; `self._reauthorize_inputs`; `self.authorization_boundary`; `self.capability_reader.authorize_views`; `set`; `sorted`; `tuple`; `{item.model_dump_json(): item for item in learning_inputs}.values`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `QuestionNotAnswered`.

**Connections:** 34 repository call-name candidates; roots `{'src': 8, 'tests': 26}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1d229f44cb61f2258f82d13d964edf280524984051ae1f39b00650063cf99307`. [Prior detailed dossier](../../../system-reconstruction/semantic/16-answering-product.md#answering-service-questionansweringservice-reauthorize-feedback-l939).

### `QuestionAnsweringService.reauthorize`

[Current source L1039–1151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/answering/service.py:1039). **Source-matched prior reconstruction.**

**Input contract:** `QuestionAnsweringService.reauthorize(self, principal: PrincipalContext, released: ReleasedQuestionAnswer, *, require_current_coverage: bool=True)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Authorize a complete saved answer input closure; never invoke the provider.

**Direct call expressions:** `QuestionCoverageChanged`; `QuestionNotAnswered`; `SemanticRunRequest`; `_answer_digest`; `any`; `frozenset`; `getattr`; `hydrator`; `self._bootstrapper.freeze_snapshot`; `self._coverage_matches`; `self._evidence_reader.visible_ids`; `self._goal_history`; `self._goal_names`; `self._goal_store.load`; `self._goal_store.processing_warnings`; `self._object_reader.visible_ids`; `self._reauthorize_inputs`; `self.authorization_boundary`; `self.reauthorize_feedback`; `sources.get`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `QuestionCoverageChanged`, `QuestionNotAnswered`.

**Connections:** 124 repository call-name candidates; roots `{'src': 27, 'scripts': 2, 'tests': 95}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5174fcd5c9b7c50b35cafdee79a00e636fe37acfb068dafff2af56d35955f67b`. [Prior detailed dossier](../../../system-reconstruction/semantic/16-answering-product.md#answering-service-questionansweringservice-reauthorize-l1039).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
