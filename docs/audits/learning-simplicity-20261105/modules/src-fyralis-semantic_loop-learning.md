# `src/fyralis/semantic_loop/learning.py`

**Owner:** Trusted learned-State admission. **Scope:** learning_and_direct_collaborator.

Validate issued observed support, evidence/lifecycle policy and current writer authority, then apply the allowed scientific transition without outsourcing authorization to model prose.

Current source: [src/fyralis/semantic_loop/learning.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1). SHA256 `2d4071830620f707dde11e1c32a75c29d15d04e4cfbcf5c07cefdb559caa452b`. Whole file 1269 lines; 25 selected functions and 15 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L09](../03-removal-register.md#L09); [L10](../03-removal-register.md#L10); [L12](../03-removal-register.md#L12); [L13](../03-removal-register.md#L13); [L17](../03-removal-register.md#L17). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `LearningTrajectory.preserve_untruncated_wire_bytes`

[Current source L101–107](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:101). **Source-matched prior reconstruction.**

**Input contract:** `LearningTrajectory.preserve_untruncated_wire_bytes(self, handler: SerializerFunctionWrapHandler)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** Serialize through Pydantic's handler, omitting context_truncated only when false so historical wire bytes/digests remain stable; the in-memory flag is retained.

**Direct call expressions:** `cast`; `handler`; `model_serializer`; `result.pop`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7a41638d80dadaf29bcb932a4e58126b5286b0fc4bdf3c69da2204ad7a84a483`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningtrajectory-preserve-untruncated-wire-bytes).

### `LearningTrajectory.ordered_unique_entries`

[Current source L110–117](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:110). **Source-matched prior reconstruction.**

**Input contract:** `LearningTrajectory.ordered_unique_entries(self)`.

**Output contract:** `LearningTrajectory`. Explicit return shapes: `self`.

**Process / meaning:** Reject repeated or out-of-order (Object, State version, entry version) keys; return the same validated history.

**Direct call expressions:** `ValueError`; `model_validator`; `set`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fb6fe0fe0b7f7da93ed66748cdb1b7d0b35128313669a2a35c1242f686d7d89e`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningtrajectory-ordered-unique-entries).

### `LearningCounterexampleReview.coherent_review`

[Current source L131–143](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:131). **Source-matched prior reconstruction.**

**Input contract:** `LearningCounterexampleReview.coherent_review(self)`.

**Output contract:** `LearningCounterexampleReview`. Explicit return shapes: `self`.

**Process / meaning:** Require sorted unique reviewed/contrary/falsification trajectory references and both contrary/falsification subsets of reviewed IDs; the role lists remain independent.

**Direct call expressions:** `ValueError`; `model_validator`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6a74fc014bad005c7f5326197e7ab96cbf560ebebcf153a83e6ad08627ee6c4e`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningcounterexamplereview-coherent-review).

### `ShadowLearningContext.coherent_context`

[Current source L181–201](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:181). **Source-matched prior reconstruction.**

**Input contract:** `ShadowLearningContext.coherent_context(self)`.

**Output contract:** `ShadowLearningContext`. Explicit return shapes: `self`.

**Process / meaning:** Require assessment and operation together; legacy unassessed context needs at least two histories. Enforce unique sorted trajectories/active IDs, unique ordered owner preferences, one shared access scope and issued review references.

**Direct call expressions:** `ValueError`; `any`; `len`; `model_validator`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0c4b5ed190947566372186ae90d581a5be1fc085c06298efaad3dcd726248d62`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-shadowlearningcontext-coherent-context).

### `ShadowLearningProposal.ordered_references`

[Current source L222–231](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:222). **Source-matched prior reconstruction.**

**Input contract:** `ShadowLearningProposal.ordered_references(self)`.

**Output contract:** `ShadowLearningProposal`. Explicit return shapes: `self`.

**Process / meaning:** Require sorted unique basis histories/versions and addressed contrary/falsification lists; do not derive scientific support from list size.

**Direct call expressions:** `ValueError`; `model_validator`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f2cfdb02eeee81f19885fecfe0e88a56467fb2f52491e72434be81a66e285ec1`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-shadowlearningproposal-ordered-references).

### `ShadowLearningReceipt.coherent_receipt`

[Current source L279–294](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:279). **Source-matched prior reconstruction.**

**Input contract:** `ShadowLearningReceipt.coherent_receipt(self)`.

**Output contract:** `ShadowLearningReceipt`. Explicit return shapes: `self`.

**Process / meaning:** v4/v5 require assessed count and no independent_episode_count; older receipts require the inverse. Require candidate iff no rejection reasons and recompute the exact version-aware receipt digest.

**Direct call expressions:** `ValueError`; `_receipt_digest`; `model_validator`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `676211a71fe37687fe2f6ddf9c80eefa82082bb7bd973cffad0e5eecc5543635`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-shadowlearningreceipt-coherent-receipt).

### `LearningStateTransition.admitted_transition`

[Current source L315–361](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:315). **Source-matched prior reconstruction.**

**Input contract:** `LearningStateTransition.admitted_transition(self)`.

**Output contract:** `LearningStateTransition`. Explicit return shapes: `self`.

**Process / meaning:** Recompute admission and reject changed/rejected receipts, mismatched principal/tenant, anything but one ordinal-one synthesized mutation, assessed operation/owner/scope/basis/target/dimension/text/capability mismatches, or altered formation/proposal/receipt lineage.

**Direct call expressions:** `ValueError`; `assess_shadow_learning_candidate`; `len`; `model_validator`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `48600a3c95c321a4ef5cda1789dc7b9fdf6a66064c69940d99ddd7e0a3f10965`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningstatetransition-admitted-transition).

### `LearningModelRequest.frozen_selection`

[Current source L392–403](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:392). **Source-matched prior reconstruction.**

**Input contract:** `LearningModelRequest.frozen_selection(self)`.

**Output contract:** `LearningModelRequest`. Explicit return shapes: `self`.

**Process / meaning:** Require sorted unique histories, one access scope and unique eligible-owner preferences; leave actual authorization to the caller/store.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8c52bf1e4b62ccdf097758dd7cadf75ccb6311f567dcb7148d93c5b577b963a6`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningmodelrequest-frozen-selection).

### `LearningModelOutput.canonicalize_references`

[Current source L435–438](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:435). **Source-matched prior reconstruction.**

**Input contract:** `LearningModelOutput.canonicalize_references(cls, value: object)`.

**Output contract:** `object`. Explicit return shapes: `tuple(sorted(value))`; `value`.

**Process / meaning:** Sort list/tuple string reference fields before decoding; duplicates are subsequently rejected.

**Direct call expressions:** `all`; `field_validator`; `isinstance`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `718db0bdbbc06b28919d23a6eae87b5c802620f22f78046064e19aaefdf789f2`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningmodeloutput-canonicalize-references).

### `LearningModelOutput.complete_decision`

[Current source L441–493](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:441). **Source-matched prior reconstruction.**

**Input contract:** `LearningModelOutput.complete_decision(self)`.

**Output contract:** `LearningModelOutput`. Explicit return shapes: `self`; `self`.

**Process / meaning:** No-candidate must empty every transition field. Transitions require operation/dimension/statement/owner and two legacy or one assessed container/basis minima; add forbids target/closure, revise requires target without closure, close requires exact target/disposition/reason.

**Direct call expressions:** `ValueError`; `any`; `len`; `model_validator`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8450fec16be269aaa64d01c3e2be04b4360a3a2ad244b37bd6bdf1584de7c9c8`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningmodeloutput-complete-decision).

### `LearningRunRequest.coherent_request`

[Current source L507–512](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:507). **Source-matched prior reconstruction.**

**Input contract:** `LearningRunRequest.coherent_request(self)`.

**Output contract:** `LearningRunRequest`. Explicit return shapes: `self`.

**Process / meaning:** Require tenant/principal agreement and minimum transition threshold no larger than maximum.

**Direct call expressions:** `ValueError`; `model_validator`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2863f6a7d564d41a97790f55d8ba17539abc9c2f2ed181ab1b65081cf8619119`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learningrunrequest-coherent-request).

### `PostgresLearningStateWriter.__init__`

[Current source L522–531](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:522). **Source-matched prior reconstruction.**

**Input contract:** `PostgresLearningStateWriter.__init__(self, connect: ConnectionFactory, object_states: ObjectLocalStateStore, *, clock: Clock | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Store connection factory, Object-State store and supplied/default SystemClock; construction performs no provider call or State mutation.

**Direct call expressions:** `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1d57448cef78b161b4564e07e98ba4232f002dc9c4f1866d454c902842c939d2`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-postgreslearningstatewriter---init).

### `PostgresLearningStateWriter.apply`

[Current source L533–649](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:533). **Source-matched prior reconstruction.**

**Input contract:** `PostgresLearningStateWriter.apply(self, transition: LearningStateTransition)`.

**Output contract:** `LearningStateWriteOutcome`. Explicit return shapes: `outcome.model_copy(update={'replayed': True})`; `existing.model_copy(update={'replayed': True})`; `outcome`.

**Process / meaning:** Journal exact provider-free invocation digests under run lock, replay completed identical outcomes, delegate synthesized effect with observed fences, then lock/reconcile and save terminal receipt. Effect and terminal journal are separate transactions; changed transition or terminal content conflicts.

**Direct call expressions:** `LearningStateWriteOutcome`; `LearningStateWriteOutcome.model_validate_json`; `SemanticJournalError`; `SemanticRunConflict`; `_digest`; `connection.cursor`; `connection.execute`; `connection.execute('\n                SELECT mode, request_digest, status, terminal_outcome\n                FROM semantic_runs.runs\n                WHERE tenant_id = %s AND semantic_run_id = %s\n                FOR UPDATE\n                ', (str(transition.tenant_id), str(transition.learning_invocation_id))).fetchone`; `connection.transaction`; `cursor.execute`; `cursor.fetchone`; `existing.model_copy`; `existing.model_dump`; `json.dumps`; `outcome.model_copy`; `outcome.model_dump`; `outcome.model_dump_json`; `self._clock.now`; `self._connect`; `self._object_states.apply_effects`; `str`; `transition.model_dump`.

**Persistent relation candidates:** `semantic_runs.runs`. SQL mutation syntax is present.

**Local explicit raises:** `SemanticJournalError`, `SemanticRunConflict`.

**Connections:** 411 repository call-name candidates; roots `{'src': 19, 'scripts': 18, 'tests': 372, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `48219d7867db54c9bf3e2baa938f4cff65ecc62b271405b24fca9ebae3ef8d9b`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-postgreslearningstatewriter-apply).

### `counterexample_review_digest`

[Current source L652–658](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:652). **Source-matched prior reconstruction.**

**Input contract:** `counterexample_review_digest(review: LearningCounterexampleReview)`.

**Output contract:** `str`. Explicit return shapes: `_digest(payload)`.

**Process / meaning:** Hash the review's canonical JSON, removing an empty falsification list for historical compatibility; does not perform the review.

**Direct call expressions:** `_digest`; `payload.pop`; `review.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 3, 'scripts': 4, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `79a745124420ab16e72c3af3489fef4640eb5f081fa31fd3f21c1ce0fe227fa1`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-counterexample-review-digest).

### `learning_trajectory_from_state_records`

[Current source L661–703](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:661). **Source-matched prior reconstruction.**

**Input contract:** `learning_trajectory_from_state_records(*, trajectory_id: str, episode_id: str, access_scope_digest: str, records: tuple[ObjectLocalStateRecord, ...])`.

**Output contract:** `LearningTrajectory`. Explicit return shapes: `LearningTrajectory(trajectory_id=trajectory_id, episode_id=episode_id, access_scope_digest=access_scope_digest, entries=entries)`.

**Process / meaning:** Require nonempty unique ordered contract-v2 authorized records; project dimensioned active entries into ordered immutable history, rejecting a record set with no visible entry. No source metadata is invented.

**Direct call expressions:** `LearningStateEntryVersion`; `LearningTrajectory`; `ValueError`; `any`; `set`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 8 repository call-name candidates; roots `{'scripts': 5, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `06e24be0fb6e533f09cababb9ae88ac5c399e511cce61dbffa267639b08c8188`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-learning-trajectory-from-state-records).

### `assess_shadow_learning_candidate`

[Current source L706–811](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:706). **Source-matched prior reconstruction.**

**Input contract:** `assess_shadow_learning_candidate(context: ShadowLearningContext, proposal: ShadowLearningProposal)`.

**Output contract:** `ShadowLearningReceipt`. Explicit return shapes: `_assess_meaning_candidate(context, proposal)`; `ShadowLearningReceipt(**provisional.model_dump(exclude={'receipt_digest'}), receipt_digest=_receipt_digest(provisional))`.

**Process / meaning:** Dispatch assessed contexts to meaning admission; legacy path checks exact selected-entry union, disjoint entry sets, at least two episode labels, exact review digest, independent/explicit falsification, addressed contrary cases, nearest owner and duplicate meaning/dimension. Produce nonwriting versioned digest receipt.

**Direct call expressions:** `ShadowLearningReceipt`; `ShadowLearningReceipt.model_construct`; `_assess_meaning_candidate`; `_digest`; `_normalize`; `_receipt_digest`; `_shadow_context_payload`; `_shadow_proposal_payload`; `any`; `bool`; `counterexample_review_digest`; `enumerate`; `len`; `provisional.model_dump`; `reasons.append`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 31 repository call-name candidates; roots `{'src': 3, 'scripts': 5, 'tests': 23}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f63f23a084644ef7f65ce2cd96ad2824d9c0a6d994ed25b61c448666ffc3131f`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-assess-shadow-learning-candidate).

### `_assess_meaning_candidate`

[Current source L814–914](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:814). **Source-matched prior reconstruction.**

**Input contract:** `_assess_meaning_candidate(context: ShadowLearningContext, proposal: ShadowLearningProposal)`.

**Output contract:** `ShadowLearningReceipt`. Explicit return shapes: `ShadowLearningReceipt(**provisional.model_dump(exclude={'receipt_digest'}), receipt_digest=_receipt_digest(provisional))`.

**Process / meaning:** Recheck quotes/case roles/owner/lifecycle with assess_learning_meaning, derive exact cited basis/history membership, preserve capability assessment on nonclosing revisions, prohibit changed owner/dimension and duplicate active meaning. Emit v4/v5 nonwriting receipt with declared grounding count.

**Direct call expressions:** `ShadowLearningReceipt`; `ShadowLearningReceipt.model_construct`; `_digest`; `_normalize`; `_receipt_digest`; `_shadow_context_payload`; `_shadow_proposal_payload`; `any`; `assess_learning_meaning`; `counterexample_review_digest`; `frozenset`; `list`; `next`; `provisional.model_dump`; `reasons.append`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `99cc77e1da10e2ffec3ff47a49a5d7dccd67f713bc622a77b27dbaa604043d79`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-assess-meaning-candidate).

### `make_shadow_learning_state_mutation`

[Current source L917–977](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:917). **Source-matched prior reconstruction.**

**Input contract:** `make_shadow_learning_state_mutation(*, context: ShadowLearningContext, proposal: ShadowLearningProposal, receipt: ShadowLearningReceipt, owner_object_id: ObjectId, operation_ordinal: int, operation: Literal['add', 'revise', 'close'], dimension: str, entry_id: str, entry_version: int, entry_version_id: str, statement: str | None, basis_evidence_ids: tuple[EvidenceId, ...], grounded_object_ids: tuple[ObjectId, ...], predecessor_version_id: str | None, close_disposition: ObjectLocalStateCloseDisposition | None, close_reason: str | None)`.

**Output contract:** `ObjectLocalStateEntryMutation`. Explicit return shapes: `make_object_local_state_entry_mutation(operation_ordinal=operation_ordinal, operation=operation, dimension=dimension, entry_id=entry_id, entry_version=entry_version, entry_version_id=entry_version_id, statement=statement, basis_evidence_ids=basis_evidence_ids, grounded_object_ids=grounded_object_ids, capability=proposal.capability if operation != 'close' else None, formation_mode='synthesized', ba`.

**Process / meaning:** Recompute exact candidate admission, require candidate/owner/operation/dimension/text/target agreement and grounded owner; enforce add versus lifecycle/close shape, then build one synthesized mutation carrying exact State basis and learning receipt.

**Direct call expressions:** `ValueError`; `assess_shadow_learning_candidate`; `make_object_local_state_entry_mutation`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 9 repository call-name candidates; roots `{'src': 1, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `720ee3b9bc80393b1c8877a425fcda697008fa0deb226679e7bbc021e5b5f7e0`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-make-shadow-learning-state-mutation).

### `_admit_learning_output`

[Current source L980–1048](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:980). **Source-matched prior reconstruction.**

**Input contract:** `_admit_learning_output(request: LearningModelRequest, output: LearningModelOutput, *, falsification_test_trajectory_ids: tuple[str, ...]=())`.

**Output contract:** `tuple[ShadowLearningContext, ShadowLearningProposal, ShadowLearningReceipt]`. Explicit return shapes: `(context, proposal, assess_shadow_learning_candidate(context, proposal))`.

**Process / meaning:** Require transition owner/dimension/text, validate contrary histories, build trusted review/context, derive current citation basis from all assessed clauses (legacy uses explicit basis), construct deterministic candidate and assess it. Returns context, proposal, receipt without effects.

**Direct call expressions:** `LearningCounterexampleReview`; `ShadowLearningContext`; `ShadowLearningProposal`; `ValueError`; `any`; `assess_shadow_learning_candidate`; `counterexample_review_digest`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 4 repository call-name candidates; roots `{'src': 1, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `982dd057d62d2f65978b2c3656e698fa9d5cf4d575df718f2d903a5b1fbca98d`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-admit-learning-output).

### `_normalize`

[Current source L1051–1052](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1051). **Source-matched prior reconstruction.**

**Input contract:** `_normalize(value: str)`.

**Output contract:** `str`. Explicit return shapes: `' '.join(value.casefold().split())`.

**Process / meaning:** Casefold and collapse whitespace for exact normalized meaning/dimension duplicate comparisons.

**Direct call expressions:** `' '.join`; `value.casefold`; `value.casefold().split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 51 repository call-name candidates; roots `{'src': 19, 'scripts': 15, 'fyralis_evaluation': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `808daf25b4d98e0ef6fe2fef9b6753094f067195b033c9b01c35ba9cbaadd7fa`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-normalize).

### `_shadow_context_payload`

[Current source L1055–1070](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1055). **Source-matched prior reconstruction.**

**Input contract:** `_shadow_context_payload(context: ShadowLearningContext, *, legacy: bool)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `payload`; `payload`.

**Process / meaning:** Build version-compatible canonical context payload; omit empty falsification list and, only for dimensionless legacy receipts, remove dimensions from observed/active entries.

**Direct call expressions:** `context.model_dump`; `entry.pop`; `payload['counterexample_review'].pop`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `eb75f509079eedd75f67bbdb57b5275442b070442a481f5062a7ad43249cc8cb`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-shadow-context-payload).

### `_shadow_proposal_payload`

[Current source L1073–1080](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1073). **Source-matched prior reconstruction.**

**Input contract:** `_shadow_proposal_payload(proposal: ShadowLearningProposal)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `payload`.

**Process / meaning:** Build version-compatible proposal payload by omitting empty falsification list and dimension/target fields for a dimensionless legacy proposal.

**Direct call expressions:** `payload.pop`; `proposal.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `880a2b479367ea56302b2d5e52fac0cf6c84251dd677cfda22ab4601f0a7ff03`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-shadow-proposal-payload).

### `_digest`

[Current source L1083–1086](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1083). **Source-matched prior reconstruction.**

**Input contract:** `_digest(value: object)`.

**Output contract:** `str`. Explicit return shapes: `hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()`.

**Process / meaning:** SHA-256 of UTF-8 JSON with sorted keys, compact separators and literal Unicode; no external state.

**Direct call expressions:** `hashlib.sha256`; `hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest`; `json.dumps`; `json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 337 repository call-name candidates; roots `{'src': 199, 'scripts': 91, 'tests': 32, 'fyralis_evaluation': 15}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `376328753c1459020c283c4968c21ecd511ae6227a11ab5c9bf8f9bc41f99526`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-digest).

### `_receipt_digest`

[Current source L1089–1093](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1089). **Source-matched prior reconstruction.**

**Input contract:** `_receipt_digest(receipt: ShadowLearningReceipt)`.

**Output contract:** `str`. Explicit return shapes: `_digest(payload)`.

**Process / meaning:** Hash all receipt content except receipt_digest, additionally omitting reviewed falsification tests in historical v1/v2; used both construction and validation.

**Direct call expressions:** `_digest`; `payload.pop`; `receipt.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a301fce7313537a6714ffe3d4a37b6c0301e5cc26f99cee4f66cf5c893df2e03`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-receipt-digest).

### `build_learning_state_transition`

[Current source L1096–1269](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:1096). **Source-matched prior reconstruction.**

**Input contract:** `build_learning_state_transition(connect: ConnectionFactory, request: LearningRunRequest, output: LearningModelOutput, context: ShadowLearningContext, proposal: ShadowLearningProposal, receipt: ShadowLearningReceipt)`.

**Output contract:** `LearningStateTransition`. Explicit return shapes: `LearningStateTransition(tenant_id=request.tenant_id, learning_invocation_id=request.learning_run_id, principal=request.principal, context=context, proposal=proposal, admission_receipt=receipt, effect=effect)`.

**Process / meaning:** Reload exact observed basis and recursive Evidence/Object support, require current visibility/capacity, load owner/head and active synthesized target, preserve dimension/lifecycle, derive deterministic IDs plus expected Object/State/prior-effect fences, construct synthesized mutation/effect and fully validated transition. No effect is committed here.

**Direct call expressions:** `LearningStateTransition`; `ObjectLocalStateConflict`; `ObjectLocalStateFormationContext`; `_current_evidence_visible`; `_entry_support_closure`; `active_ids.add`; `active_ids.remove`; `any`; `connect`; `connection.cursor`; `connection.transaction`; `cursor.execute`; `cursor.fetchall`; `cursor.fetchone`; `int`; `len`; `list`; `make_object_local_state_entry_effect`; `make_shadow_learning_state_mutation`; `object_local_state_entry_id`; `object_local_state_entry_version_id`; `set`; `sorted`; `state_evidence_capacity`; `str`; `tuple`.

**Persistent relation candidates:** `objects.objects`, `semantic_runs.object_local_state_effects`, `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `ObjectLocalStateConflict`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `325fa798ba03c8145b45df650d9244a49425ba738bb3963bc27a726c3f406956`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-build-learning-state-transition).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningSourceMetadata`

[Source L62–68](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:62); bases: `Contract`.

Original record dates and locator; never an inferred business effective date.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| evidence_id | `NonEmpty` | required / no declared default |
| source_created_at | `datetime &#124; None` | `None` |
| source_updated_at | `datetime &#124; None` | `None` |
| source_locator | `NonEmpty` | required / no declared default |

### `LearningStateEntryVersion`

[Source L71–86](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:71); bases: `Contract`.

One immutable State-entry version inside a selected trajectory.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| object_id | `ObjectId` | required / no declared default |
| state_version | `Annotated[int, Field(ge=1)]` | required / no declared default |
| state_effect_digest | `Digest` | required / no declared default |
| entry_version_id | `NonEmpty` | required / no declared default |
| predecessor_entry_version_id | `NonEmpty &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| dimension | `Annotated[str, Field(min_length=1, max_length=200)] &#124; None` | `None` |
| statement | `Annotated[str, Field(min_length=1)]` | required / no declared default |
| source_lineage_ids | `tuple[str, ...]` | `Field(default=(), exclude_if=lambda value: not value)` |
| source_metadata | `tuple[LearningSourceMetadata, ...]` | `Field(default=(), exclude_if=lambda value: not value)` |

### `LearningTrajectory`

[Source L89–117](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:89); bases: `Contract`.

An Object-history container; its legacy episode_id does not certify a business case.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| trajectory_id | `NonEmpty` | required / no declared default |
| episode_id | `NonEmpty` | required / no declared default |
| access_scope_digest | `Digest` | required / no declared default |
| context_truncated | `bool` | `False` |
| entries | `Annotated[tuple[LearningStateEntryVersion, ...], Field(min_length=1)]` | required / no declared default |

### `LearningCounterexampleReview`

[Source L120–143](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:120); bases: `Contract`.

Trusted record of which bounded trajectories were checked against a candidate structure.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| reviewed_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field(min_length=1)]` | required / no declared default |
| counterexample_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |
| falsification_test_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |
| alternative_explanations_considered | `Annotated[tuple[Annotated[str, Field(min_length=1, max_length=500)], ...], Field(max_length=8)]` | `()` |

### `ActiveSynthesizedEntry`

[Source L146–155](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:146); bases: `Contract`.

One active synthesized meaning exposed only for duplicate checks.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| owner_object_id | `ObjectId` | required / no declared default |
| entry_version_id | `NonEmpty` | required / no declared default |
| capability | `CapabilityAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| dimension | `Annotated[str, Field(min_length=1, max_length=200)] &#124; None` | `None` |
| statement | `Annotated[str, Field(min_length=1)]` | required / no declared default |

### `ShadowLearningContext`

[Source L158–201](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:158); bases: `Contract`.

One access-scoped and bounded input frozen before a shadow proposal is assessed.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| access_scope_digest | `Digest` | required / no declared default |
| assessment_provenance | `Literal['all_assessed'] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| assessment | `LearningMeaningAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| assessment_operation | `Literal['add', 'revise', 'close'] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| trajectories | `Annotated[tuple[LearningTrajectory, ...], Field(min_length=1)]` | required / no declared default |
| eligible_owner_ids_nearest_first | `Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]` | required / no declared default |
| counterexample_review | `LearningCounterexampleReview` | required / no declared default |
| active_synthesized_entries | `Annotated[tuple[ActiveSynthesizedEntry, ...], Field(max_length=16)]` | `()` |

### `ShadowLearningProposal`

[Source L204–231](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:204); bases: `Contract`.

One proposed synthesized meaning; it is never itself a State write.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| candidate_id | `NonEmpty` | required / no declared default |
| capability | `CapabilityAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| dimension | `Annotated[str, Field(min_length=1, max_length=200)] &#124; None` | `None` |
| statement | `Annotated[str, Field(min_length=1)]` | required / no declared default |
| owner_object_id | `ObjectId` | required / no declared default |
| target_entry_version_id | `str &#124; None` | `None` |
| basis_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field(min_length=1)]` | required / no declared default |
| basis_entry_version_ids | `Annotated[tuple[NonEmpty, ...], Field(min_length=1, max_length=64)]` | required / no declared default |
| counterexample_review_digest | `Digest` | required / no declared default |
| addressed_counterexample_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |
| falsification_test_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |

### `ShadowLearningReceipt`

[Source L248–294](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:248); bases: `Contract`.

Digest-bound result of trusted shadow admission; ``would_write`` is always false.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| shadow_learning_version | `Literal['shadow-learning-v1', 'shadow-learning-v2', 'shadow-learning-v3', 'shadow-learning-v4', 'shadow-learning-v5']` | `SHADOW_LEARNING_VERSION` |
| candidate_id | `NonEmpty` | required / no declared default |
| context_digest | `Digest` | required / no declared default |
| proposal_digest | `Digest` | required / no declared default |
| disposition | `Literal['candidate', 'rejected']` | required / no declared default |
| rejection_reasons | `tuple[str, ...]` | required / no declared default |
| natural_owner_id | `ObjectId` | required / no declared default |
| independent_episode_count | `Annotated[int, Field(ge=0)] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| assessed_grounding_case_count | `Annotated[int, Field(ge=0)] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| basis_trajectory_ids | `tuple[NonEmpty, ...]` | required / no declared default |
| basis_entry_version_ids | `tuple[NonEmpty, ...]` | required / no declared default |
| reviewed_counterexample_trajectory_ids | `tuple[NonEmpty, ...]` | required / no declared default |
| found_counterexample_trajectory_ids | `tuple[NonEmpty, ...]` | required / no declared default |
| reviewed_falsification_test_trajectory_ids | `tuple[NonEmpty, ...]` | `()` |
| would_write | `Literal[False]` | `False` |
| receipt_digest | `Digest` | required / no declared default |

### `LearningStateTransition`

[Source L297–361](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:297); bases: `Contract`.

One explicitly invoked synthesized transition that already passed trusted admission.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| observed_through_sequence | `Annotated[int, Field(ge=0)] &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| observed_object_ids | `tuple[ObjectId, ...]` | `Field(default=(), exclude_if=lambda value: not value)` |
| tenant_id | `TenantId` | required / no declared default |
| learning_invocation_id | `RunId` | required / no declared default |
| principal | `PrincipalContext` | required / no declared default |
| context | `ShadowLearningContext` | required / no declared default |
| proposal | `ShadowLearningProposal` | required / no declared default |
| admission_receipt | `ShadowLearningReceipt` | required / no declared default |
| effect | `ObjectLocalStateEffect` | required / no declared default |

### `LearningStateWriteOutcome`

[Source L364–372](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:364); bases: `Contract`.

Durable acknowledgement for one provider-free Learning invocation.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| tenant_id | `TenantId` | required / no declared default |
| learning_invocation_id | `RunId` | required / no declared default |
| admission_receipt_digest | `Digest` | required / no declared default |
| object_state_receipt | `ObjectLocalStateReceipt` | required / no declared default |
| completed_at | `datetime` | required / no declared default |
| replayed | `bool` | `False` |

### `LearningModelRequest`

[Source L375–403](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:375); bases: `Contract`.

One frozen bounded cohort presented to the Learning model.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| learning_runtime_version | `Literal['learning-runtime-v1', 'learning-runtime-v2']` | `LEARNING_RUNTIME_VERSION` |
| prompt_version | `Literal['learning-prompt-v1', 'learning-prompt-v2']` | `LEARNING_PROMPT_VERSION` |
| learning_run_id | `RunId` | required / no declared default |
| trajectories | `Annotated[tuple[LearningTrajectory, ...], Field(min_length=1)]` | required / no declared default |
| eligible_owner_ids_nearest_first | `Annotated[tuple[ObjectId, ...], Field(min_length=1, max_length=8)]` | required / no declared default |
| active_synthesized_entries | `Annotated[tuple[ActiveSynthesizedEntry, ...], Field(max_length=16)]` | `()` |

### `LearningModelOutput`

[Source L406–493](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:406); bases: `Contract`.

Strict semantic decision returned by one Learning model call.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| assessment | `LearningMeaningAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| decision | `Literal['no_candidate', 'transition']` | required / no declared default |
| operation | `Literal['add', 'revise', 'close'] &#124; None` | `None` |
| capability | `CapabilityAssessment &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| dimension | `Annotated[str, Field(min_length=1, max_length=200)] &#124; None` | `None` |
| statement | `Annotated[str, Field(min_length=1)] &#124; None` | `None` |
| owner_object_id | `ObjectId &#124; None` | `None` |
| target_entry_version_id | `str &#124; None` | `None` |
| basis_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |
| basis_entry_version_ids | `Annotated[tuple[NonEmpty, ...], Field(max_length=64)]` | `()` |
| counterexample_trajectory_ids | `Annotated[tuple[NonEmpty, ...], Field()]` | `()` |
| close_disposition | `ObjectLocalStateCloseDisposition &#124; None` | `None` |
| close_reason | `Annotated[str, Field(min_length=1)] &#124; None` | `None` |
| reason | `Annotated[str, Field(min_length=1)]` | required / no declared default |

### `LearningRunRequest`

[Source L496–512](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:496); bases: `Contract`.

Explicit incremental Learning execution; scheduling remains caller-owned.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| tenant_id | `TenantId` | required / no declared default |
| learning_run_id | `RunId` | required / no declared default |
| learning_scope | `NonEmpty` | required / no declared default |
| principal | `PrincipalContext` | required / no declared default |
| min_meaningful_transitions | `Annotated[int, Field(ge=2, le=64)]` | `3` |
| max_meaningful_transitions | `Annotated[int, Field(ge=3, le=64)]` | `64` |

### `LearningRunIndeterminate`

[Source L515–516](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:515); bases: `RuntimeError`.

A provider call may have completed without a durable response.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `PostgresLearningStateWriter`

[Source L519–649](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning.py:519); bases: none.

Journal and apply one already-admitted synthesized State transition.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_connect` | `PostgresLearningStateWriter.__init__` | 529 | unannotated here | Name |
| `_object_states` | `PostgresLearningStateWriter.__init__` | 530 | unannotated here | Name |
| `_clock` | `PostgresLearningStateWriter.__init__` | 531 | unannotated here | BoolOp |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
