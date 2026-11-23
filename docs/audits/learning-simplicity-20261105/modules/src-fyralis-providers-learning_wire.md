# `src/fyralis/providers/learning_wire.py`

**Owner:** Current model effect contract. **Scope:** learning_and_direct_collaborator.

Issue phase-specific schemas and directions, decode model choices into canonical types and return precise bounded correction paths.

Current source: [src/fyralis/providers/learning_wire.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:1). SHA256 `4c3fa97f2e8f51c1b35b18d49b40203145698666c4e335577769a9030ab581bc`. Whole file 999 lines; 15 selected functions and 0 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L08](../03-removal-register.md#L08); [L09](../03-removal-register.md#L09); [L12](../03-removal-register.md#L12); [L13](../03-removal-register.md#L13). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_object_schema`

[Current source L31–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:31). **Source-matched prior reconstruction.**

**Input contract:** `_object_schema(properties: dict[str, object])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'type': 'object', 'additionalProperties': False, 'properties': properties, 'required': list(properties)}`.

**Process / meaning:** - `_object_schema(properties)` builds a closed object requiring the supplied property keys.

**Direct call expressions:** `list`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 31 repository call-name candidates; roots `{'src': 31}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8b0773f5b39b23388de1f7f131022c6a55a89788bc8fbad5fe8ed6250de5b218`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-31-37).

### `_learning_assessment_schema`

[Current source L40–63](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:40). **Source-matched prior reconstruction.**

**Input contract:** `_learning_assessment_schema()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `cast(dict[str, object], strict(raw))`.

**Process / meaning:** - `_learning_assessment_schema()` obtains canonical LearningMeaningAssessment schema and returns an inlined strict projection.

**Direct call expressions:** `LearningMeaningAssessment.model_json_schema`; `cast`; `raw.get`; `strict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `33650c2d8e571a05a1884c087d526c5015081461c5909dff1476e37dfa5f978f`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-40-63).

### `_learning_assessment_schema.strict`

[Current source L46–61](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:46). **Source-matched prior reconstruction.**

**Input contract:** `_learning_assessment_schema.strict(node: Any)`.

**Output contract:** `Any`. Explicit return shapes: `[strict(value) for value in node]`; `node`; `strict(definitions[node['$ref'].split('/')[-1]])`; `result`.

**Process / meaning:** - `_learning_assessment_schema.strict(node)` expands `$defs`, drops definition/default/title annotations and requires every object property with no extras; lists/scalars retain semantics.

**Direct call expressions:** `isinstance`; `list`; `node.items`; `node['$ref'].split`; `result.get`; `strict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 13 repository call-name candidates; roots `{'src': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `354d6c99f6442e78f998e2814ce4aa321cb312f81c3d5f3a7bd2f1a5bff05b15`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-46-61).

### `learning_hypothesis_schema`

[Current source L66–141](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:66). **Source-matched prior reconstruction.**

**Input contract:** `learning_hypothesis_schema(*, exploratory: bool=False, has_investigation: bool | None=None, has_maintenance_target: bool | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `schema`.

**Process / meaning:** - `learning_hypothesis_schema(exploratory,has_investigation,has_maintenance_target)` issues canonical hypothesis decisions from actual phase eligibility, nullable scientific assessment/proposal, ≤3 Search questions and reason. Proposal contains meaningful text/question/rating/inquiry/target/retirement fields. It adds optional read_coverage shape and labels wire-v6; packet-specific references remain separate checks.

**Direct call expressions:** `_learning_assessment_schema`; `_learning_hypothesis_decisions`; `_object_schema`; `capability_schema`; `cast`; `nullable_string`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 15 repository call-name candidates; roots `{'src': 1, 'tests': 14}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `13c3a7b936ab7f7bae27e239f1ec457822082f1ad0b17cd661fd23483e93a523`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-66-141).

### `learning_hypothesis_schema.nullable_string`

[Current source L74–80](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:74). **Source-matched prior reconstruction.**

**Input contract:** `learning_hypothesis_schema.nullable_string(maximum: int)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'anyOf': [{'type': 'string', 'minLength': 1, 'maxLength': maximum}, {'type': 'null'}]}`.

**Process / meaning:** - `learning_hypothesis_schema.nullable_string(maximum)` defines a nonempty bounded string or null.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c5f959bf9d8cd2e5109c00119ccb843f201e18a38434e9440e8acaf75a03f310`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-74-80).

### `decode_learning_submission`

[Current source L144–193](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:144). **Source-matched prior reconstruction.**

**Input contract:** `decode_learning_submission(envelope: object)`.

**Output contract:** `tuple[LearningHypothesisOutput | None, list[dict[str, object]]]`. Explicit return shapes: `(None, [{'path': '/', 'message': 'Provide exactly one result object.'}])`; `(None, [{'path': '/result/' + str(key), 'message': 'Field is not part of the current submission contract.'} for key in sorted(extra)])`; `(None, [{'path': '/result/' + '/'.join(map(str, item['loc'])), 'code': item['type'], 'message': item['msg']} for item in error.errors(include_input=False, include_context=False, include_url=False)])`; `(None, [{'path': '/result/assessment/cases', 'message': 'Submit the complete observed assessment; empty cases are an incomplete submission. Never probe with placeholders.'}])`; `(output, [])`.

**Process / meaning:** - `decode_learning_submission(envelope)` requires exactly `{result:...}`, rejects unknown current fields with paths, constructs LearningHypothesisOutput and translates Pydantic errors to safe path/code/message issues. Learned/inquiry/resolve/reject effects require nonempty assessed cases; returns `(output,[])` or `(None,issues)` without publication.

**Direct call expressions:** `'/'.join`; `LearningHypothesisOutput.model_validate_json`; `error.errors`; `isinstance`; `json.dumps`; `map`; `set`; `sorted`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 1, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `621457ee18e66b4455d4e866e50a2f946b7c0423a914044152101adcb1de3c8a`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-144-193).

### `learning_effect_schema`

[Current source L196–344](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:196). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_schema(*, capability_review_required: bool=False, context: LearningHypothesisRequest | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'title': 'learning-effect-wire-v12', 'anyOf': branches}`.

**Process / meaning:** - `learning_effect_schema(capability_review_required,context)` builds native effect-v12 action-specific branches. No-candidate is unavailable for targeted maintenance; local resolve/reject require open inquiry without maintenance. Local effects cite top-level observed clauses and next-needed/novelty/reuse as appropriate. Learned effects use scientific assessment plus claim text; host-fixed target/owner/new marker/account are omitted. Counterexamples imply falsification_test=True, other cases must choose it. Observation quote may be omitted to select a complete read statement. Capability publication receipt fields and request target metadata stay host-owned; capability-need and human-question shapes appear only when applicable.

**Direct call expressions:** `_learning_assessment_schema`; `_object_schema`; `assessed_case['required'].remove`; `branch`; `cast`; `cast(list[str], assessment['required']).remove`; `cast(list[str], proposal_schema['required']).remove`; `deepcopy`; `list`; `local_decisions.append`; `local_decisions.extend`; `properties.pop`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 29 repository call-name candidates; roots `{'src': 2, 'tests': 27}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `536ba7fffd689562020a1e984d29a4886ca6a0037c4258a828c910dd7ec11d5f`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-196-344).

### `learning_effect_schema.branch`

[Current source L219–259](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:219). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_schema.branch(decisions: list[str], properties: dict[str, object])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `learning_effect_schema.branch(decisions,properties)` appends strict decision/reason branches, optionally requires capability review or request assessment, removes authored review after committed writes, constrains retained capability refs to issued C selectors and adds read coverage; related references are optional.

**Direct call expressions:** `_object_schema`; `bound['properties'].pop`; `bound['required'].remove`; `branches.append`; `capability_schema`; `cast`; `cast(dict[str, object], schema['properties']).pop`; `cast(list[str], schema['required']).append`; `cast(list[str], schema['required']).remove`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f90c93a2cb9e25a64200d5f3f125ef8b53a0162cb6cb78338e628de93feeeccb`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-219-259).

### `learning_effect_instructions`

[Current source L347–510](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:347). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_instructions(*, exploratory: bool=False, context: LearningHypothesisRequest | None=None)`.

**Output contract:** `str`. Explicit return shapes: `'NATIVE LEARNING EFFECTS — wire12\n' + capability_review + "An unresolved scientific explanation does not invalidate supported descriptive work mechanics. A published review reports committed writes, including maps visibly needing review; it does not certify current availability. Retained reviews require fresh active records. Use superseding_entry_version_ids to read changed support before describ`.

**Process / meaning:** - `learning_effect_instructions(exploratory,context)` transforms canonical scientific guidance into native tools/effects: one saved account, top-level local observations, explicit maintenance/new boundaries and separate capability publication. It removes capability-need guidance if absent and preserves semantic choices rather than inventing support.

**Direct call expressions:** `instructions.removeprefix`; `instructions.replace`; `learning_hypothesis_instructions`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 1, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cbff723ee5790710336e2c474e179d0d783f4b3825634db771e6721a77851a96`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-347-510).

### `learning_effect_path`

[Current source L513–528](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:513). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_path(path: object)`.

**Output contract:** `str`. Explicit return shapes: `value`.

**Process / meaning:** - `learning_effect_path(path)` maps grouped canonical local observations back to their ordered native index (`case*64+row`) and renames related/inquiry fields to their authored paths. - `learning_effect_path` substitution lambda calculates that flattened index; it changes diagnostic location only.

**Direct call expressions:** `re.sub`; `str`; `value.replace`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 3, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cceba97e104f44cbb958ee52706118b5dbf65f3a834a2655f34dafed90bfc7be`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-513-528).

### `learning_effect_phase_issues`

[Current source L531–564](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:531). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_phase_issues(envelope: object, context: LearningHypothesisRequest)`.

**Output contract:** `list[dict[str, object]]`. Explicit return shapes: `[]`; `[{'path': '/result/capability_review', 'code': 'committed_capability_review_is_host_owned', 'message': 'Remove capability_review and resubmit the unchanged research effect. The host binds the exact committed publication receipt. To change capability meaning or suitability, use publish_learning_capabilities before finalizing.'}]`; `[{'path': '/result/request_assessment/capability', 'code': 'requested_capability_target_is_host_owned', 'message': 'Remove capability and resubmit the unchanged request assessment. The host binds the exact current issued target; keep status, support and limits.'}]`; `[]`.

**Process / meaning:** - `learning_effect_phase_issues(envelope,context)` inspects field presence only: committed capability_review and requested target capability are rejected as host-owned with remove-and-resubmit feedback. Unknown reference values never issue choices.

**Direct call expressions:** `envelope.get`; `isinstance`; `value.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f90fd04be4283c6b7ff623cacc2d280b388d3f3afcd10e0bce743f5819905ec1`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-531-564).

### `decode_learning_effect`

[Current source L567–897](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:567). **Source-matched prior reconstruction.**

**Input contract:** `decode_learning_effect(envelope: object, context: LearningHypothesisRequest)`.

**Output contract:** `tuple[LearningHypothesisOutput | None, list[dict[str, object]]]`. Explicit return shapes: `(None, [{'path': '/', 'message': 'Provide exactly one result object.'}])`; `(None, phase_issues)`; `(None, [{'path': '/result/decision', 'message': 'Select an explicit supported effect; Search has its own tool.'}])`; `(None, [{'path': '/result/decision', 'message': 'Targeted maintenance requires an explicit disposition of the selected belief: review the changed support without change, revise/retire the claim, or retain a supported unresolved inquiry.'}])`; `(None, [{'path': '/result/decision', 'message': "Local settlement requires an issued open inquiry without targeted maintenance. Choose this question's applicable effect."}])`; `(None, [{'path': '/result/' + key, 'message': 'Field is inapplicable to this effect.'} for key in sorted(extra)])`; `(None, [{'path': '/result', 'message': 'Save the complete working account before submitting this effect.'}])`; `(None, [{'path': '/result/request_assessment', 'message': str(error)}])`; `(None, capability_issues)`; `(None, [{'path': '/result/decision', 'message': 'The exact selected belief target must be issued before its maintenance effect.'}])`; `(None, [{'path': '/result', 'message': 'A learned effect requires its scientific assessment and claim proposal.'}])`; `(None, [{'path': f'/result/{parent}/{key}', 'message': 'Remove copied target metadata or this inapplicable field.'} for parent, keys in (('assessment', forbidden_assessment), ('proposal', forbidden_proposal)) for key in sorted(keys)])`; `(None, [{'path': '/result/assessment/claim_change', 'message': 'Choose the explicit claim change for a new belief or the selected maintenance target.'}])`; `(None, [{'path': '/result/observations', 'message': 'Cite nonempty exact observed support for this effect.'}])`; `(None, [{'path': f'/result/observations/{index}/entry_version_id', 'code': 'unissued_observation_state', 'message': 'Select a current issued observed-State record, not synthesized context or an unknown reference.'}])`; `(None, [{'path': f'/result/observations/{index}/quote', 'code': 'quote_required_for_long_observation', 'message': 'This full statement exceeds the quote limit. Select an exact observed clause of at most 2000 characters.'}])`; `(None, [{'path': '/result/decision', 'message': 'Unchanged review requires the exact selected belief target.'}])`; `(None, [{'path': '/result/next_needed', 'message': 'Name the decisive evidence still needed for the inquiry.'}])`; `(output, issues)`.

**Process / meaning:** - `decode_learning_effect(envelope,context)` requires one result and applicable explicit decision, rejects inapplicable fields/maintenance no-op/local settlement, and requires a saved full working account for all non-no-candidate effects. It binds the exact account hash, committed capability review and exact requested capability target. Capability review/need validators run before acceptance. Learned effects require assessment+proposal, reject copied target metadata, infer only fixed new/target/owner/dimension/retire fields and implied counterexample flag. Local effects require observed references; omitted quote selects a ≤2000-character issued complete statement, otherwise asks for a clause. They become canonical non-grounding/non-falsification adapter cases of ≤64 observations, never positive scientific cases. Inquiry text inherits the issued question. Final canonical decoding and capability-need checks produce output or path-mapped issues; no write is acknowledged here.

**Direct call expressions:** `CapabilityReview.from_committed`; `CapabilityReview.model_validate_json`; `assessment.get`; `assessment.setdefault`; `assessment.update`; `canonical.get`; `canonical.update`; `case.get`; `committed.model_dump`; `context.capability_need.assessment_target`; `context.working_explanation.encode`; `decode_learning_submission`; `dict`; `enumerate`; `hashlib.sha256`; `hashlib.sha256(context.working_explanation.encode('utf-8')).hexdigest`; `isinstance`; `issue.get`; `issues.append`; `json.dumps`; `learning_effect_path`; `learning_effect_phase_issues`; `len`; `next`; `proposal.update`; `range`; `reference.get`; `selected.append`; `set`; `sorted`; `str`; `target_reference.model_dump`; `validate_capability_need_result`; `validate_capability_review`; `value.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 51 repository call-name candidates; roots `{'src': 2, 'scripts': 1, 'tests': 48}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `de92df85ef6e3cbb00e179ce3baf3e3b3ab2f6f2317cf723fdd50276464a369e`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-567-897).

### `learning_effect_policy_issues`

[Current source L900–963](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:900). **Source-matched prior reconstruction.**

**Input contract:** `learning_effect_policy_issues(context: LearningHypothesisRequest, output: LearningHypothesisOutput)`.

**Output contract:** `list[dict[str, object]]`. Explicit return shapes: `[{'path': '/result/assessment', 'code': 'learning_positive_policy_not_satisfied', 'rejection_reasons': list(meaning.rejection_reasons), 'message': 'Existing learned admission rejected this declared assessment: ' + ', '.join(meaning.rejection_reasons) + '. Preserve actual evidence; do not invent cases or tests. Correct the assessment only when warranted, or choose a supported local/nonwriting effec`; `[]`.

**Process / meaning:** - `learning_effect_policy_issues(context,output)` applies existing positive learned-belief policy using issued observed statements, related entries, owners and exact target lifecycle. Pure policy failures return learning_positive_policy_not_satisfied before acknowledgement; reference/quote mistakes remain available to scoped correction. The authoritative writer checks again later.

**Direct call expressions:** `', '.join`; `assess_learning_meaning`; `frozenset`; `list`; `next`; `reference_errors.intersection`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `519721869b53de1db46259e6ed590a4436be4299b9123b7475fbd9fc81e13d34`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-900-963).

### `learning_publication_review_schema`

[Current source L966–970](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:966). **Source-matched prior reconstruction.**

**Input contract:** `learning_publication_review_schema()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `LearningPublicationReviewDecision.model_json_schema()`.

**Process / meaning:** - `learning_publication_review_schema()` exposes only mutable inquiry-admission metadata via the canonical review-decision model; acknowledged research fields remain immutable.

**Direct call expressions:** `LearningPublicationReviewDecision.model_json_schema`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `23690ef0328ceb2edea2a0621160cfd65298cb66cee3d73319f0be5d2b6fa58d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-966-970).

### `decode_publication_review_submission`

[Current source L973–999](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/learning_wire.py:973). **Source-matched prior reconstruction.**

**Input contract:** `decode_publication_review_submission(envelope: object, view: dict[str, Any])`.

**Output contract:** `tuple[LearningHypothesisOutput | None, list[dict[str, object]]]`. Explicit return shapes: `(None, [{'path': '/arguments', 'message': 'Submit only the publication review result.'}])`; `(apply_publication_review_decision(repair, decision), [])`; `(None, [{'path': '/result', 'message': str(error)}])`.

**Process / meaning:** - `decode_publication_review_submission(envelope,view)` requires one result, constructs review decision and repair from exact frozen acknowledged response/candidates/access compartments, delegates canonical application and returns output/issues. It cannot rewrite the acknowledged research.

**Direct call expressions:** `LearningInquiryReviewRepair.model_validate_json`; `LearningPublicationReviewDecision.model_validate`; `apply_publication_review_decision`; `isinstance`; `json.dumps`; `set`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e3472e71bdfedabf84365ed006afbebdd3f47d0ad87265f02e820c556ca2cff5`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#learning_wire-973-999).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
