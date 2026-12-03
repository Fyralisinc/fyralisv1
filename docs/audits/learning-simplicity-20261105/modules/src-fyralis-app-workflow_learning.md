# `src/fyralis/app/workflow_learning.py`

**Owner:** Optional verified-work teaching adapter. **Scope:** shared_boundary.

Feed exact verified execution sources to native Learning with separate scope; Work remains off in this pilot.

Current source: [src/fyralis/app/workflow_learning.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:1). SHA256 `2c5c8dce0d2122ea2bfbca5dcc1d90906bcfdb840766236de0e0a53573bc8262`. Whole file 525 lines; 5 selected functions and 2 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L11](../03-removal-register.md#L11); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_definition`

[Current source L61–100](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:61). **Source-matched prior reconstruction.**

**Input contract:** `_definition(draft: WorkflowDraft, observation: LearningObservation)`.

**Output contract:** `CapabilityDefinition`. Explicit return shapes: `CapabilityDefinition(name=draft.name, outcome=draft.outcome.description, inputs=descriptions.inputs, outputs=draft.outcome.outputs, conditions=descriptions.conditions, exclusions=descriptions.exclusions, unknowns=draft.context.unknowns, steps=tuple((CapabilityStep(key=step.key, action=step.action, role=step.role, inputs=step.inputs, outputs=step.outputs, support=(observation,)) for step in draft.m`.

**Process / meaning:** `_definition`: projects canonical five-part draft meaning into CapabilityDefinition. Native descriptions supply inputs/conditions/exclusions; outputs/unknowns/steps retain reviewed text. Groups preparation handoffs by source/target and spells exact tool versions/output→argument pointers, attaching same observed local-trial support to every step/handoff.

**Direct call expressions:** `'; '.join`; `CapabilityDefinition`; `CapabilityHandoff`; `CapabilityStep`; `canonical_workflow_descriptions`; `defaultdict`; `edges.items`; `edges[transfer.source_step, transfer.target_step].append`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ba07d66f304c578184346ea5e01ec07b39ddea342992856a6f29d49fae90d4ab`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#workflow-learning-definition-61).

### `_ReviewedWorkflowLearning.__init__`

[Current source L106–115](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:106). **Source-matched prior reconstruction.**

**Input contract:** `_ReviewedWorkflowLearning.__init__(self, draft: WorkflowDraft, definition: CapabilityDefinition, observation: LearningObservation, command_id: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_ReviewedWorkflowLearning.__init__`: deterministic adapter retains reviewed draft/definition/observation/publication command; record starts None.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3ec39302bbac0ed938eb511cd3b33bbaaf47fa513288c7aa83cddc7eb94a33a1`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#workflow-learning-ReviewedWorkflowLearning---init-106).

### `_ReviewedWorkflowLearning.run_learning_pass_with_tools`

[Current source L117–242](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:117). **Source-matched prior reconstruction.**

**Input contract:** `_ReviewedWorkflowLearning.run_learning_pass_with_tools(self, request: LearningDiscoveryRequest, select: Callable[[LearningDiscoveryOutput], tuple[str, ...]], prepare: Callable[[str], NativeLearningQuestion], **options: Any)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_ReviewedWorkflowLearning.run_learning_pass_with_tools`: finds exact observed frontier entry, submits one bounded discovery seed and requires one selected ID. Prepared native question must expose capability read/publish/explain. Reads exact base capability for revision (or catalog for create), requires exact current base, builds create/revise CapabilityChange with reported_action grounding and narrow verified-local-trial/consent limits. Calls native explain/publication, requires published, finds exactly one canonical record of expected next version/definition/provider, then decodes native no_candidate scientific effect with CapabilityReview(published) and requires submit accepted. No LLM interpretation occurs in this adapter; native Learning still owns admission/publication/journals.

**Direct call expressions:** `CapabilityChange`; `CapabilityGrounding`; `CapabilityPublication`; `CapabilityPublication(command_id=self.command_id, changes=(change,)).model_dump`; `CapabilityReference`; `CapabilityReview`; `CapabilityReview(disposition='published', reason='The exact demonstrated method was published.', observations=(self.observation,), capabilities=(reference,)).model_dump`; `LearningDiscoveryOutput`; `LearningSeedProposal`; `ObjectId`; `PermissionError`; `ValueError`; `decode_learning_effect`; `len`; `next`; `prepare`; `question.current`; `question.explain`; `question.publish_capabilities`; `question.read_capabilities`; `question.submit`; `question.submit(output).get`; `result.get`; `select`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 54 repository call-name candidates; roots `{'src': 3, 'scripts': 1, 'tests': 50}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f107bbc09bbbd608bbe063c43046ea804527dda4ee60cd46ca0104f8f76dc2ce`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#workflow-learning-ReviewedWorkflowLearning-run-learning-pass-with-tools-117).

### `WorkflowLearningPublisher.__init__`

[Current source L246–254](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:246). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowLearningPublisher.__init__(self, runtime: RuntimeApplication, connect: ConnectionFactory | None=None, clock: Clock | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `WorkflowLearningPublisher.__init__`: keeps runtime/scoped factory/clock. <a id="workflow-learning-WorkflowLearningPublisher-publish-256"></a>`publish`: requires installed demonstration and Work, same-tenant/exact-compartment knowledge principal with disclosure reader if different. Requires sealed draft digest, attributed same-provider demonstration/current demonstrator grant and exact authenticated future-use consent JSON/source/author/attributes. Saved trial must be completed with exact draft pins, native completion checks, current inputs and noninvalidated output currentness. Stable command key determines observed State entry and native publication IDs; `_definition` validates bounds before any effect. Reauthorizes teaching/consent under knowledge principal and binds exact provider/actor ID mentions via ContextualBindEvidenceRequest with registry CAS. Bootstraps assimilation context, begins journal and loads target. Only knowledge scope's own State head supplies CAS; cross-scope authorized historical view cannot be writer head. Existing exact entry is replayed only statement/source equal, otherwise applies one observed entry effect with native support/formation digest. Freezes fresh post-State Learning snapshot, runs deterministic adapter through new native ScientificLearningLoop with explicit one-entry authoring scope, requires completed/one capability write and exact definition/provider. Optional disclosure authorizes canonical result back to employee. It does not publish execution binding; coordinator separately owns activation. Failed intermediate receipts/effects remain for explicit recovery.

**Direct call expressions:** `SystemClock`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c57adc6d05037761ab63105006e9bc65026e2785894e0b71952b0779aea42f3c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#workflow-learning-WorkflowLearningPublisher---init-246).

### `WorkflowLearningPublisher.publish`

[Current source L256–525](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:256). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowLearningPublisher.publish(self, principal: PrincipalContext, *, draft: WorkflowDraft, teaching_evidence_id: EvidenceId, trial_work_id: str, consent_evidence_id: EvidenceId, command_id: str)`.

**Output contract:** `CapabilityRecord`. Explicit return shapes: `record`.

**Process / meaning:** `WorkflowLearningPublisher.__init__`: keeps runtime/scoped factory/clock. <a id="workflow-learning-WorkflowLearningPublisher-publish-256"></a>`publish`: requires installed demonstration and Work, same-tenant/exact-compartment knowledge principal with disclosure reader if different. Requires sealed draft digest, attributed same-provider demonstration/current demonstrator grant and exact authenticated future-use consent JSON/source/author/attributes. Saved trial must be completed with exact draft pins, native completion checks, current inputs and noninvalidated output currentness. Stable command key determines observed State entry and native publication IDs; `_definition` validates bounds before any effect. Reauthorizes teaching/consent under knowledge principal and binds exact provider/actor ID mentions via ContextualBindEvidenceRequest with registry CAS. Bootstraps assimilation context, begins journal and loads target. Only knowledge scope's own State head supplies CAS; cross-scope authorized historical view cannot be writer head. Existing exact entry is replayed only statement/source equal, otherwise applies one observed entry effect with native support/formation digest. Freezes fresh post-State Learning snapshot, runs deterministic adapter through new native ScientificLearningLoop with explicit one-entry authoring scope, requires completed/one capability write and exact definition/provider. Optional disclosure authorizes canonical result back to employee. It does not publish execution binding; coordinator separately owns activation. Failed intermediate receipts/effects remain for explicit recovery.

**Direct call expressions:** `BootstrapRequest`; `ContextualBindEvidenceRequest`; `LearningObservation`; `Mention`; `ObjectLocalStateFormationContext`; `PermissionError`; `PostgresScientificLearningLoop`; `RunId`; `ScientificLearningFrontierRequest`; `ScientificLearningSeedRequest`; `SemanticRunRequest`; `ValueError`; `_ReviewedWorkflowLearning`; `_definition`; `all`; `any`; `app.demonstrations.authorize`; `app.demonstrations.read`; `app.evidence.get`; `app.journal.begin_or_load`; `app.object_states.apply_effects`; `app.object_states.load`; `app.objects.bind`; `app.objects.get`; `app.objects.object_registry_version`; `app.retrieval.bootstrap`; `app.retrieval.freeze_snapshot`; `app.work.input_is_current`; `app.work.read_saved`; `app.work.runner.dispatcher.result_is_current`; `canonical_json`; `canonical_json([str(principal.tenant_id), str(principal.principal_id), command_id]).encode`; `cast`; `completion_satisfied`; `consent.candidate.content.encode`; `definition.model_dump`; `dict`; `dict(consent.candidate.attributes).get`; `execution.capability_reader`; `execution.disclose_capability`; `frozenset`; `getattr`; `hashlib.sha256`; `hashlib.sha256(canonical_json([str(principal.tenant_id), str(principal.principal_id), command_id]).encode()).hexdigest`; `hashlib.sha256(consent.candidate.content.encode()).hexdigest`; `item.candidate.content.find`; `json.loads`; `learning.capabilities.get`; `learning.run_pass_with_tools`; `len`; `make_object_local_state_entry_effect`; `make_object_local_state_entry_mutation`; `next`; `sorted`; `str`; `tuple`; `workflow_draft_digest`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 128 repository call-name candidates; roots `{'src': 5, 'scripts': 1, 'tests': 122}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `90b1e3e2b4dda61ad46bd07028d0dfabbc0d5c329bd347889e3d652f7042503f`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#workflow-learning-WorkflowLearningPublisher-publish-256).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `_ReviewedWorkflowLearning`

[Source L103–242](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:103); bases: none.

Deterministic exact-review publication through the existing native Learning tools.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `WorkflowLearningPublisher`

[Source L245–525](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/workflow_learning.py:245); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `draft` | `_ReviewedWorkflowLearning.__init__` | 113 | unannotated here | Tuple |
| `definition` | `_ReviewedWorkflowLearning.__init__` | 113 | unannotated here | Tuple |
| `observation` | `_ReviewedWorkflowLearning.__init__` | 113 | unannotated here | Tuple |
| `command_id` | `_ReviewedWorkflowLearning.__init__` | 114 | unannotated here | Name |
| `record` | `_ReviewedWorkflowLearning.__init__` | 115 | CapabilityRecord &#124; None | Constant |
| `record` | `_ReviewedWorkflowLearning.run_learning_pass_with_tools` | 215 | unannotated here | Subscript |
| `runtime` | `WorkflowLearningPublisher.__init__` | 252 | unannotated here | Name |
| `connect` | `WorkflowLearningPublisher.__init__` | 253 | unannotated here | BoolOp |
| `clock` | `WorkflowLearningPublisher.__init__` | 254 | unannotated here | BoolOp |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
