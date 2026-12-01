# `src/fyralis/app/capability_inquiries.py`

**Owner:** Targeted capability research adapter. **Scope:** shared_boundary.

Turn an exact capability need/attributed answer into a native question and sealed research input without consuming unrelated ordinary backlog.

Current source: [src/fyralis/app/capability_inquiries.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:1). SHA256 `4825c4030530aee92f7878a465f259186ffc5ea61604c42699bc4658b295b4b8`. Whole file 622 lines; 15 selected functions and 6 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L10](../03-removal-register.md#L10); [L11](../03-removal-register.md#L11); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `CapabilityReviewIncomplete.__init__`

[Current source L51–58](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:51). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityReviewIncomplete.__init__(self, run: RunId)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CapabilityReviewIncomplete.__init__` retains run ID and tells caller to preserve the run and explicitly start a separate review; repeating that command cannot restart indeterminate reasoning.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5d32dad2aa12656d2f3226ea5a592207e4511ed302f8c7f5544c1efaa25300e4`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityReviewIncomplete---init-51).

### `CapabilityInquiryService.__init__`

[Current source L83–95](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:83). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.__init__(self, connect: Callable[[], Connection[Any]], *, loop: PostgresScientificLearningLoop, retrieval: PostgresRetrieval, evidence: EvidenceLedger, authorizer: GoalDeclarationAuthorizer | None=None, clock: Clock | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CapabilityInquiryService.__init__`: retains connection, native scientific loop, Retrieval, Evidence, optional named-human grant and clock.

**Direct call expressions:** `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `bcb23caa95ef340f0deeb30cccfd72e2a81b121b46f7460ad4ed835b5bf10f16`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService---init-83).

### `CapabilityInquiryService.authorize_capability_disclosure`

[Current source L97–133](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:97). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.authorize_capability_disclosure(self, origin: PrincipalContext, recipient: PrincipalContext, reference: CapabilityReference)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `authorize_capability_disclosure`: first native origin-bound get. Same recipient returns; different recipient must share tenant and exact compartments, and exact capability publication context/conversation_prefix must exist. Delegates full-basis disclosure, translating native conflict to PermissionError. It grants neither a provider role nor writer identity.

**Direct call expressions:** `LearningHypothesisRequest.model_validate_json`; `PermissionError`; `connection.execute`; `connection.execute('SELECT p.context,p.conversation_prefix FROM semantic_runs.capability_versions v JOIN semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s AND v.version=%s', (*self._loop.capabilities._scope(origin), reference.capability_id, reference.version)).fetchone`; `json.dumps`; `self._authorize_disclosure`; `self._connect`; `self._loop.capabilities._scope`; `self._loop.capabilities.get`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 3, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6ffc317b48404b154fe1ff07572acdabe23e28ae7eea15be392b705baa086fb6`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-authorize-capability-disclosure-97).

### `CapabilityInquiryService.authorize_review_disclosure`

[Current source L135–153](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:135). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.authorize_review_disclosure(self, origin: PrincipalContext, recipient: PrincipalContext, seed_id: str)`.

**Output contract:** `LearningHypothesisRequest`. Explicit return shapes: `context`.

**Process / meaning:** `authorize_review_disclosure`: obtains <a id="capability-inquiries-CapabilityInquiryService--issued-246"></a>`_issued` saved context/output; same-origin needs no cross-disclosure. Others must share tenant/compartments and pass complete-basis authorization.

**Direct call expressions:** `PermissionError`; `self._authorize_disclosure`; `self._issued`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5194bf622b5b85d80a0acd96ae123f6b42666388cef93ccf8a99e495165194d7`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-authorize-review-disclosure-135).

### `CapabilityInquiryService._requests`

[Current source L155–177](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:155). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._requests(self, principal: PrincipalContext, run: RunId, need: CapabilityNeed, snapshot: RetrievalSnapshot)`.

**Output contract:** `tuple[ScientificLearningFrontierRequest, ScientificLearningSeedRequest]`. Explicit return shapes: `(ScientificLearningFrontierRequest(tenant_id=principal.tenant_id, principal=principal, learning_run_id=run, learning_scope='company', capability_need=need, capability_snapshot=snapshot), ScientificLearningSeedRequest(tenant_id=principal.tenant_id, principal=principal, learning_scope='company', snapshot=snapshot))`.

**Process / meaning:** `_requests`: builds company frontier plus seed using same run/need/frozen snapshot. <a id="capability-inquiries-CapabilityInquiryService--saved-requests-179"></a>`_saved_requests`: reads saved learning_batches.model_request, requires capability need/snapshot and valid same-tenant capability principal, then reconstructs those two requests from original principal. <a id="capability-inquiries-CapabilityInquiryService--review-run-id-199"></a>`_review_run_id`: hashes tenant/principal/command to stable bounded run ID.

**Direct call expressions:** `ScientificLearningFrontierRequest`; `ScientificLearningSeedRequest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'src': 3, 'scripts': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2e6f53d5a3e5f4a2359ff8294aa1374f9f161ce35853295a9ba3917eedd3d88b`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--requests-155).

### `CapabilityInquiryService._saved_requests`

[Current source L179–196](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:179). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._saved_requests(self, principal: PrincipalContext, run: RunId)`.

**Output contract:** `tuple[ScientificLearningFrontierRequest, ScientificLearningSeedRequest] | None`. Explicit return shapes: `None`; `self._requests(origin, run, discovery.capability_need, discovery.capability_snapshot)`.

**Process / meaning:** `_requests`: builds company frontier plus seed using same run/need/frozen snapshot. <a id="capability-inquiries-CapabilityInquiryService--saved-requests-179"></a>`_saved_requests`: reads saved learning_batches.model_request, requires capability need/snapshot and valid same-tenant capability principal, then reconstructs those two requests from original principal. <a id="capability-inquiries-CapabilityInquiryService--review-run-id-199"></a>`_review_run_id`: hashes tenant/principal/command to stable bounded run ID.

**Direct call expressions:** `LearningDiscoveryRequest.model_validate_json`; `PermissionError`; `connection.execute`; `connection.execute('SELECT model_request FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=%s', (str(principal.tenant_id), str(run))).fetchone`; `json.dumps`; `self._connect`; `self._requests`; `str`.

**Persistent relation candidates:** `semantic_runs.learning_batches`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 10 repository call-name candidates; roots `{'src': 7, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b2c091c061d5647b7991d826a3879abffd0fd3d4e5b06c5b025a44bbde8dae70`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--saved-requests-179).

### `CapabilityInquiryService._review_run_id`

[Current source L199–203](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:199). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._review_run_id(principal: PrincipalContext, command_id: str)`.

**Output contract:** `RunId`. Explicit return shapes: `RunId('capability-review:' + _digest([str(principal.tenant_id), str(principal.principal_id), command_id])[:32])`.

**Process / meaning:** `_requests`: builds company frontier plus seed using same run/need/frozen snapshot. <a id="capability-inquiries-CapabilityInquiryService--saved-requests-179"></a>`_saved_requests`: reads saved learning_batches.model_request, requires capability need/snapshot and valid same-tenant capability principal, then reconstructs those two requests from original principal. <a id="capability-inquiries-CapabilityInquiryService--review-run-id-199"></a>`_review_run_id`: hashes tenant/principal/command to stable bounded run ID.

**Direct call expressions:** `RunId`; `_digest`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `dff7fe73b473f5c7df3a7ef3e0ea78b58227555105cf8f4c3c33f7bddc072eb7`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--review-run-id-199).

### `CapabilityInquiryService.review`

[Current source L205–244](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:205). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.review(self, principal: PrincipalContext, need: CapabilityNeed, command_id: str)`.

**Output contract:** `CapabilityInquiryReview`. Explicit return shapes: `CapabilityInquiryReview(learning_run_id=run, result=result)`; `CapabilityInquiryReview(learning_run_id=run, result=result)`; `CapabilityInquiryReview(learning_run_id=run, result=result, assessment=output.request_assessment, question_id=outcome.seed_id if output.human_question else None, investigation_id=outcome.investigation_ids[0] if outcome.investigation_ids else None, question=output.human_question.question if output.human_question else None, resolution_need=output.proposal.resolution_test if output.proposal else None`.

**Process / meaning:** `review`: rejects blank command, freezes new snapshot or reuses saved request after exact principal/need comparison. Runs native tool pass; indeterminate becomes CapabilityReviewIncomplete. Noncompleted or admission-rejected returns native status without synthetic assessment. Completed pass reauthorizes all completed input, requires exactly one outcome, reads its issued output and projects assessment/human question/inquiry references. - `_issued`: joins completed seed and completed latest attempt, excludes admission-rejected outcome and verifies response digest. Reconstructs saved review and calls completed_input; loads saved conversation context and typed output. Different principal must be the granted exact named recipient, with required scope and same compartments; then complete disclosure is checked. Missing/tampered journals deny.

**Direct call expressions:** `CapabilityInquiryReview`; `CapabilityReviewIncomplete`; `PermissionError`; `ValueError`; `command_id.strip`; `len`; `self._issued`; `self._loop.completed_input`; `self._loop.run_pass_with_tools`; `self._requests`; `self._retrieval.freeze_snapshot`; `self._review_run_id`; `self._saved_requests`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityReviewIncomplete`, `PermissionError`, `ValueError`.

**Connections:** 39 repository call-name candidates; roots `{'src': 4, 'scripts': 3, 'tests': 32}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7b120c9ae5adb19eb699f47d79c227717172e4b21e5e7b45107c55d1d8507a37`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-review-205).

### `CapabilityInquiryService._issued`

[Current source L246–291](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:246). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._issued(self, principal: PrincipalContext, question_id: str)`.

**Output contract:** `tuple[LearningHypothesisRequest, LearningHypothesisOutput]`. Explicit return shapes: `(context, output)`.

**Process / meaning:** `authorize_review_disclosure`: obtains <a id="capability-inquiries-CapabilityInquiryService--issued-246"></a>`_issued` saved context/output; same-origin needs no cross-disclosure. Others must share tenant/compartments and pass complete-basis authorization.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `PermissionError`; `RunId`; `_digest`; `connection.execute`; `connection.execute("SELECT seed.learning_run_id,attempt.response_json,attempt.response_digest FROM semantic_runs.learning_seeds seed JOIN semantic_runs.attempts attempt ON attempt.tenant_id=seed.tenant_id AND attempt.semantic_run_id=seed.seed_id WHERE seed.tenant_id=%s AND seed.seed_id=%s AND seed.status='completed' AND seed.terminal_outcome->>'disposition'<>'admission_rejected' AND attempt.status='completed' ORDER BY attempt.attempt_number DESC LIMIT 1", (str(principal.tenant_id), question_id)).fetchone`; `json.dumps`; `self._authorize_disclosure`; `self._authorizer`; `self._connect`; `self._loop._load_learning_conversation`; `self._loop.capabilities.get`; `self._loop.completed_input`; `self._saved_requests`; `str`.

**Persistent relation candidates:** `semantic_runs.attempts`, `semantic_runs.learning_seeds`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 7 repository call-name candidates; roots `{'src': 5, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `39d916b171e3daca2075b7d796b3da20fbace580e981d0efb8efd62910111dc9`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--issued-246).

### `CapabilityInquiryService._authorize_disclosure`

[Current source L293–411](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:293). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._authorize_disclosure(self, recipient: PrincipalContext, origin: PrincipalContext, context: LearningHypothesisRequest, *, conversation_prefix: dict[str, Any] | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_authorize_disclosure`: within capability authorization boundary walks full immutable context, optional conversation prefix and original batch model request. Nested recursive <a id="capability-inquiries-CapabilityInquiryService--authorize-disclosure-references-326"></a>`references` scans nested dict/list fields for capability refs, State entry versions, inquiry IDs, Evidence and Object IDs; each unseen capability is origin-authorized and its context/prefix appended for recursive closure. Goal context uses installed Goal reader with recipient principal. Then freezes recipient snapshot, requires inquiry writer visibility, expands State support Evidence, SQL-checks identity visibility and native-reads every Evidence. Uncited inputs remain part of custody.

**Direct call expressions:** `EvidenceId`; `PermissionError`; `RunId`; `_inquiry_writers_visible`; `any`; `connection.cursor`; `connection.execute`; `connection.execute('SELECT model_request FROM semantic_runs.learning_batches WHERE tenant_id=%s AND learning_run_id=(SELECT learning_run_id FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s)', (str(origin.tenant_id), str(origin.tenant_id), context.seed_id)).fetchone`; `context.model_dump`; `cursor.execute`; `cursor.execute("SELECT objects.identity_visible(%s,%s,'',%s)", (str(recipient.tenant_id), identifier, sorted(recipient.compartments))).fetchone`; `evidence.update`; `payloads.append`; `payloads.pop`; `references`; `self._connect`; `self._evidence.get`; `self._loop.capabilities._state_evidence_ids`; `self._loop.capabilities.authorization_boundary`; `self._retrieval.freeze_snapshot`; `set`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** `semantic_runs.learning_batches`, `semantic_runs.learning_seeds`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1a836b16106f1c139f960990bd238d4ad1d03139be3d8e446f901a4c4b07e4b7`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--authorize-disclosure-293).

### `CapabilityInquiryService._authorize_disclosure.references`

[Current source L326–381](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:326). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService._authorize_disclosure.references(value: Any)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_authorize_disclosure`: within capability authorization boundary walks full immutable context, optional conversation prefix and original batch model request. Nested recursive <a id="capability-inquiries-CapabilityInquiryService--authorize-disclosure-references-326"></a>`references` scans nested dict/list fields for capability refs, State entry versions, inquiry IDs, Evidence and Object IDs; each unseen capability is origin-authorized and its context/prefix appended for recursive closure. Goal context uses installed Goal reader with recipient principal. Then freezes recipient snapshot, requires inquiry writer visibility, expands State support Evidence, SQL-checks identity visibility and native-reads every Evidence. Uncited inputs remain part of custody.

**Direct call expressions:** `CapabilityReference.model_validate_json`; `LearningGoalContext.model_validate_json`; `PermissionError`; `connection.execute`; `connection.execute('SELECT p.context,p.conversation_prefix FROM semantic_runs.capability_versions v JOIN semantic_runs.capability_publications p USING(tenant_id,scope_digest,publication_id) WHERE v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s AND v.version=%s', (*self._loop.capabilities._scope(origin), ref.capability_id, ref.version)).fetchone`; `evidence.update`; `goals.model_copy`; `inquiries.update`; `isinstance`; `json.dumps`; `key.endswith`; `objects.update`; `payloads.extend`; `references`; `seen.add`; `self._connect`; `self._loop._goal_reader.authorize_completed`; `self._loop.capabilities._scope`; `self._loop.capabilities.get`; `states.update`; `value.get`; `value.items`.

**Persistent relation candidates:** `semantic_runs.capability_publications`, `semantic_runs.capability_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 10 repository call-name candidates; roots `{'src': 7, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `71472042aca43b156eef885d68410b33cd4c297371a9eef326c55ebc6037b5b4`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService--authorize-disclosure-references-326).

### `CapabilityInquiryService.get_question`

[Current source L413–434](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:413). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.get_question(self, principal: PrincipalContext, question_id: str)`.

**Output contract:** `CapabilityIssuedQuestion`. Explicit return shapes: `CapabilityIssuedQuestion(question_id=question_id, investigation_id=row[0]['investigation_ids'][0], question=output.human_question.question, resolution_need=output.proposal.resolution_test, human_question=output.human_question)`.

**Process / meaning:** `get_question`: requires issued human question+proposal and exactly one terminal canonical inquiry; returns question/resolution need/routing together.

**Direct call expressions:** `CapabilityIssuedQuestion`; `ValueError`; `connection.execute`; `connection.execute('SELECT terminal_outcome FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s', (str(principal.tenant_id), question_id)).fetchone`; `len`; `self._connect`; `self._issued`; `str`.

**Persistent relation candidates:** `semantic_runs.learning_seeds`. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 4 repository call-name candidates; roots `{'scripts': 1, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `27b57b05dd7ffafe08b20ece485debfce5f3250cf24900c15510e3a21c9bf4b3`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-get-question-413).

### `CapabilityInquiryService.submit_answer`

[Current source L436–547](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:436). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.submit_answer(self, principal: PrincipalContext, request: CapabilityHumanAnswer)`.

**Output contract:** `CapabilityAnswerReceipt`. Explicit return shapes: `CapabilityAnswerReceipt(evidence_id=appended.evidence.evidence_id, question_id=request.question_id, investigation_id=inquiry_ids[0], replayed=prior is not None)`.

**Process / meaning:** `submit_answer`: checks nonblank text/command, issued context/need and exact recipient grant. Requires one linked inquiry, obtains original frozen snapshot and trajectory support Evidence. In one connection transaction plus append advisory lock, nested <a id="capability-inquiries-CapabilityInquiryService-submit-answer-borrowed-495"></a>`borrowed` yields that connection for append_human_report. Appends attributed clarification with authenticated principal/actor/question/inquiry/capability/condition metadata, rechecks grant and returns replay based on existing append receipt. EvidenceCommandConflict becomes changed-command ValueError. This records a report, never verified performance.

**Direct call expressions:** `CapabilityAnswerReceipt`; `EvidenceId`; `PermissionError`; `RunId`; `ValueError`; `_digest`; `append_human_report`; `cast`; `connection.execute`; `connection.execute('SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s', (str(principal.tenant_id), command)).fetchone`; `connection.execute('SELECT DISTINCT unnest(basis_evidence_ids) FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND entry_version_id=ANY(%s)', (str(principal.tenant_id), list(refs))).fetchall`; `connection.execute('SELECT terminal_outcome,learning_run_id FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s', (str(principal.tenant_id), request.question_id)).fetchone`; `connection.transaction`; `len`; `list`; `request.command_id.strip`; `request.model_dump`; `request.question_id.split`; `request.response_text.strip`; `self._authorizer`; `self._connect`; `self._issued`; `self._loop.capabilities.get`; `self._saved_requests`; `sorted`; `str`; `tuple`.

**Persistent relation candidates:** `evidence.append_receipts`, `semantic_runs.learning_seeds`, `semantic_runs.object_local_state_entry_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 15 repository call-name candidates; roots `{'src': 1, 'tests': 14}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4026f715859b81a321d0448ac8d15abf5747a0c3585f7f4cd2f63069bcdfa6ae`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-submit-answer-436).

### `CapabilityInquiryService.submit_answer.borrowed`

[Current source L495–496](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:495). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.submit_answer.borrowed()`.

**Output contract:** `Iterator[Connection[Any]]`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `submit_answer`: checks nonblank text/command, issued context/need and exact recipient grant. Requires one linked inquiry, obtains original frozen snapshot and trajectory support Evidence. In one connection transaction plus append advisory lock, nested <a id="capability-inquiries-CapabilityInquiryService-submit-answer-borrowed-495"></a>`borrowed` yields that connection for append_human_report. Appends attributed clarification with authenticated principal/actor/question/inquiry/capability/condition metadata, rechecks grant and returns replay based on existing append receipt. EvidenceCommandConflict becomes changed-command ValueError. This records a report, never verified performance.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `085a1dca28a3d6601e3d2996426b20c273f185a3689de4b1afd7fe111baa4467`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-submit-answer-borrowed-495).

### `CapabilityInquiryService.process_answer`

[Current source L549–622](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:549). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityInquiryService.process_answer(self, principal: PrincipalContext, evidence_id: EvidenceId, *, runner: 'SharedIdentityBatchRunner')`.

**Output contract:** `CapabilityInquiryReview`. Explicit return shapes: `self.review(principal, need, command)`.

**Process / meaning:** `process_answer`: accepts only native human-capability clarification Evidence; only original Learning principal may process it. Requires exactly one assimilate route. Existing noncomplete batch denies automatic resume. Otherwise runs selected intake and requires acknowledgment+complete before reassessment. Replays prior frozen answer-review need when present; otherwise resumes only an open linked inquiry and binds answer Evidence. Finally calls explicit review under deterministic answer command.

**Direct call expressions:** `PermissionError`; `RunId`; `ValueError`; `connection.execute`; `connection.execute("SELECT r.identity_ready,b.status,r.event_id,r.status FROM evidence.route_outbox r LEFT JOIN workflow_assimilation.batch_members m USING(tenant_id,event_id) LEFT JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) WHERE r.tenant_id=%s AND r.evidence_id=%s AND r.semantic_route='assimilate'", (str(principal.tenant_id), str(evidence_id))).fetchall`; `connection.execute('SELECT learning_run_id FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s', (str(principal.tenant_id), attrs['question_id'])).fetchone`; `connection.execute('SELECT status FROM semantic_runs.investigations WHERE tenant_id=%s AND investigation_id=%s', (str(principal.tenant_id), attrs['investigation_id'])).fetchone`; `context.capability_need.model_copy`; `dict`; `len`; `runner.run`; `self._connect`; `self._evidence.get`; `self._issued`; `self._review_run_id`; `self._saved_requests`; `self.review`; `str`.

**Persistent relation candidates:** `evidence.route_outbox`, `semantic_runs.investigations`, `semantic_runs.learning_seeds`, `workflow_assimilation.batch_members`, `workflow_assimilation.batches`. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 11 repository call-name candidates; roots `{'src': 1, 'tests': 10}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `45c13eb251b67dcf6768bd1411fb0beb5d92f845ceee373a8f1b0522e5aeb8c8`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#capability-inquiries-CapabilityInquiryService-process-answer-549).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CapabilityInquiryReview`

[Source L37–45](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:37); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| learning_run_id | `RunId` | required / no declared default |
| result | `NativeLearningPassOutcome` | required / no declared default |
| assessment | `CapabilityRequestAssessment &#124; None` | `None` |
| question_id | `str &#124; None` | `None` |
| investigation_id | `str &#124; None` | `None` |
| question | `str &#124; None` | `None` |
| resolution_need | `str &#124; None` | `None` |
| human_question | `CapabilityHumanQuestion &#124; None` | `None` |

### `CapabilityReviewIncomplete`

[Source L48–58](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:48); bases: `LearningRunIndeterminate`.

A saved review cannot settle by replay; its original journals remain intact.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CapabilityHumanAnswer`

[Source L61–64](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:61); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| command_id | `Annotated[str, Field(min_length=1, max_length=200)]` | required / no declared default |
| question_id | `Annotated[str, Field(min_length=1)]` | required / no declared default |
| response_text | `Annotated[str, Field(min_length=1, max_length=20000)]` | required / no declared default |

### `CapabilityIssuedQuestion`

[Source L67–72](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:67); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| question_id | `str` | required / no declared default |
| investigation_id | `str` | required / no declared default |
| question | `str` | required / no declared default |
| resolution_need | `str` | required / no declared default |
| human_question | `CapabilityHumanQuestion` | required / no declared default |

### `CapabilityAnswerReceipt`

[Source L75–79](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:75); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| evidence_id | `EvidenceId` | required / no declared default |
| question_id | `str` | required / no declared default |
| investigation_id | `str` | required / no declared default |
| replayed | `bool` | required / no declared default |

### `CapabilityInquiryService`

[Source L82–622](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/capability_inquiries.py:82); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `learning_run_id` | `CapabilityReviewIncomplete.__init__` | 52 | unannotated here | Name |
| `_connect` | `CapabilityInquiryService.__init__` | 93 | unannotated here | Tuple |
| `_loop` | `CapabilityInquiryService.__init__` | 93 | unannotated here | Tuple |
| `_retrieval` | `CapabilityInquiryService.__init__` | 94 | unannotated here | Tuple |
| `_evidence` | `CapabilityInquiryService.__init__` | 94 | unannotated here | Tuple |
| `_authorizer` | `CapabilityInquiryService.__init__` | 95 | unannotated here | Tuple |
| `_clock` | `CapabilityInquiryService.__init__` | 95 | unannotated here | Tuple |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
