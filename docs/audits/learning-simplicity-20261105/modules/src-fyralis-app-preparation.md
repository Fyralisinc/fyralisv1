# `src/fyralis/app/preparation.py`

**Owner:** Prepared-input reuse and Goal adapter. **Scope:** shared_boundary.

Prepare authorized inputs and reuse exact immutable work where valid; current permissions and changed-input invalidation remain fresh.

Current source: [src/fyralis/app/preparation.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:1). SHA256 `722813e1f7ec018f3a431d4bf65957b4647847edd6f6a1762ee671c2f208d963`. Whole file 350 lines; 17 selected functions and 3 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L04](../03-removal-register.md#L04); [L05](../03-removal-register.md#L05); [L14](../03-removal-register.md#L14). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `WorkflowTrialReader.constrain_authority`

[Current source L46–51](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:46). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowTrialReader.constrain_authority(self, principal: PrincipalContext, command: PreparationCommand, allowed: PreparationAuthority)`.

**Output contract:** `PreparationAuthority`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `constrain_authority` must return authority no wider than installed host allowance; <a id="preparation-WorkflowTrialReader-trial-origin-53"></a>`trial_origin` must supply exact native current/historical approval inputs, locks and deadline; <a id="preparation-WorkflowTrialReader-trial-recipe-57"></a>`trial_recipe` must supply reviewed PreparationRecipe or actionable PreparationFeedback; <a id="preparation-WorkflowTrialReader-authorize-input-61"></a>`authorize_input` must reauthorize exact historical source custody; <a id="preparation-WorkflowTrialReader-input-is-current-63"></a>`input_is_current` must separately prove freshness for continuation. No ellipsis body itself provides those checks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d0dde31310d6a69a8978e4b9d59605804bbc83e14d6dd76b5e3a632915eca2c6`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-WorkflowTrialReader-constrain-authority-46).

### `WorkflowTrialReader.trial_origin`

[Current source L53–55](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:53). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowTrialReader.trial_origin(self, principal: PrincipalContext, command: PreparationCommand, *, current: bool=True)`.

**Output contract:** `PreparationOrigin`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `constrain_authority` must return authority no wider than installed host allowance; <a id="preparation-WorkflowTrialReader-trial-origin-53"></a>`trial_origin` must supply exact native current/historical approval inputs, locks and deadline; <a id="preparation-WorkflowTrialReader-trial-recipe-57"></a>`trial_recipe` must supply reviewed PreparationRecipe or actionable PreparationFeedback; <a id="preparation-WorkflowTrialReader-authorize-input-61"></a>`authorize_input` must reauthorize exact historical source custody; <a id="preparation-WorkflowTrialReader-input-is-current-63"></a>`input_is_current` must separately prove freshness for continuation. No ellipsis body itself provides those checks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9526f6cd33c4fe8b9a7297e07eac788bfcf384e46f2281f983ce1a05a1af445b`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-WorkflowTrialReader-trial-origin-53).

### `WorkflowTrialReader.trial_recipe`

[Current source L57–59](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:57). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowTrialReader.trial_recipe(self, principal: PrincipalContext, command: PreparationCommand, *, current: bool=True)`.

**Output contract:** `PreparationRecipe | PreparationFeedback`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `constrain_authority` must return authority no wider than installed host allowance; <a id="preparation-WorkflowTrialReader-trial-origin-53"></a>`trial_origin` must supply exact native current/historical approval inputs, locks and deadline; <a id="preparation-WorkflowTrialReader-trial-recipe-57"></a>`trial_recipe` must supply reviewed PreparationRecipe or actionable PreparationFeedback; <a id="preparation-WorkflowTrialReader-authorize-input-61"></a>`authorize_input` must reauthorize exact historical source custody; <a id="preparation-WorkflowTrialReader-input-is-current-63"></a>`input_is_current` must separately prove freshness for continuation. No ellipsis body itself provides those checks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2c70ba631137f4db2855e45728ce4bd70e06a5f9403a0d2de426f4f8244fec75`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-WorkflowTrialReader-trial-recipe-57).

### `WorkflowTrialReader.authorize_input`

[Current source L61–61](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:61). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowTrialReader.authorize_input(self, principal: PrincipalContext, item: WorkInput)`.

**Output contract:** `bool`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `constrain_authority` must return authority no wider than installed host allowance; <a id="preparation-WorkflowTrialReader-trial-origin-53"></a>`trial_origin` must supply exact native current/historical approval inputs, locks and deadline; <a id="preparation-WorkflowTrialReader-trial-recipe-57"></a>`trial_recipe` must supply reviewed PreparationRecipe or actionable PreparationFeedback; <a id="preparation-WorkflowTrialReader-authorize-input-61"></a>`authorize_input` must reauthorize exact historical source custody; <a id="preparation-WorkflowTrialReader-input-is-current-63"></a>`input_is_current` must separately prove freshness for continuation. No ellipsis body itself provides those checks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 37 repository call-name candidates; roots `{'src': 20, 'tests': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9421eece838b208104bdb1472668cda7fc0a9bc01039b8e3f2baf862f9c2c514`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-WorkflowTrialReader-authorize-input-61).

### `WorkflowTrialReader.input_is_current`

[Current source L63–63](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:63). **Source-matched prior reconstruction.**

**Input contract:** `WorkflowTrialReader.input_is_current(self, principal: PrincipalContext, item: WorkInput)`.

**Output contract:** `bool`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `constrain_authority` must return authority no wider than installed host allowance; <a id="preparation-WorkflowTrialReader-trial-origin-53"></a>`trial_origin` must supply exact native current/historical approval inputs, locks and deadline; <a id="preparation-WorkflowTrialReader-trial-recipe-57"></a>`trial_recipe` must supply reviewed PreparationRecipe or actionable PreparationFeedback; <a id="preparation-WorkflowTrialReader-authorize-input-61"></a>`authorize_input` must reauthorize exact historical source custody; <a id="preparation-WorkflowTrialReader-input-is-current-63"></a>`input_is_current` must separately prove freshness for continuation. No ellipsis body itself provides those checks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 23 repository call-name candidates; roots `{'src': 9, 'scripts': 1, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8695f6175c100860795cc6e81281afd290c04ac41f026b2e218be02782e9c005`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-WorkflowTrialReader-input-is-current-63).

### `CompanyWorkPreparation.__init__`

[Current source L69–100](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:69). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.__init__(self, connect: Callable[[], Connection[Any]], *, execution: CapabilityExecutionService, authority: Callable[[PrincipalContext, PreparationCommand], PreparationAuthority | None], references: NativeSlotResolver, reference_authorized: Callable[[PrincipalContext, GroundedReference], bool], gap_recipe: PreparationRecipe | None=None, new_work_limits: tuple[int, int] | None=None)`.

**Output contract:** `No return annotation`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CompanyWorkPreparation.__init__`: retains execution/authority/gap recipe/new limits; starts Ask origin registry plus historical copy, creates GroundedWorkAdmission and ParameterizedWorkPreparer. The builder receives installed tool discovery, reference resolver/currentness/authorization and recipe/authority callbacks. The two historical lambdas explicitly select current=False for saved replay.

**Direct call expressions:** `GroundedWorkAdmission`; `ParameterizedWorkPreparer`; `dict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0c751992a5b3d47b56a87d33645e3f0c59421d76915ec4c1693b2d4b76852123`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation---init-69).

### `CompanyWorkPreparation._ask_origin`

[Current source L103–107](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:103). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation._ask_origin(principal: PrincipalContext, command: PreparationCommand)`.

**Output contract:** `PreparationOrigin`. Explicit return shapes: `PreparationOrigin(command.selection)`.

**Process / meaning:** `_ask_origin`: requires Ask context and exact question_run_id==command_id, then returns requested selection without inventing source inputs.

**Direct call expressions:** `PreparationOrigin`; `ValueError`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `73e09d33c0bd57c31a94bf3a843e0b4ba74f2cd60f3debd1d2a9d5dc0baadb1e`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation--ask-origin-103).

### `CompanyWorkPreparation.install_origins`

[Current source L109–123](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:109). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.install_origins(self, goal_next: GoalNextService, request_work: CapabilityRequestWorkService | None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `install_origins`: wires Goal Next and optional request_gap/request_fulfillment origin readers plus current=False historical lambdas; retains Goal input authorizer. <a id="preparation-CompanyWorkPreparation-install-workflow-authoring-125"></a>`install_workflow_authoring`: installs one exact service only and current/historical workflow_trial origins.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `77810525cad04977a5ce369b53f5849b2d9300183d4370cd7575e7a4b7c066a7`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-install-origins-109).

### `CompanyWorkPreparation.install_workflow_authoring`

[Current source L125–133](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:125). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.install_workflow_authoring(self, service: WorkflowTrialReader)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `install_origins`: wires Goal Next and optional request_gap/request_fulfillment origin readers plus current=False historical lambdas; retains Goal input authorizer. <a id="preparation-CompanyWorkPreparation-install-workflow-authoring-125"></a>`install_workflow_authoring`: installs one exact service only and current/historical workflow_trial origins.

**Direct call expressions:** `ValueError`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `44e465db471b4903925e37e22b12c862e209269f6cab24c74cfe571bde758276`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-install-workflow-authoring-125).

### `CompanyWorkPreparation._origin`

[Current source L135–145](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:135). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation._origin(self, principal: PrincipalContext, command: PreparationCommand, *, current: bool=True)`.

**Output contract:** `PreparationOrigin`. Explicit return shapes: `reader(principal, command)`.

**Process / meaning:** `_origin`: selects registry by current flag; absent native origin reader denies.

**Direct call expressions:** `(self.origins if current else self.historical_origins).get`; `PermissionError`; `reader`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8c8db991ce60ff414877ae1c8581704ee983c8ab913f46e9d49946ea1a7ed659`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation--origin-135).

### `CompanyWorkPreparation.authority`

[Current source L147–164](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:147). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.authority(self, principal: PrincipalContext, command: PreparationCommand, *, current: bool=True)`.

**Output contract:** `PreparationAuthority | None`. Explicit return shapes: `None`; `allowed`; `replace(allowed, deadline=origin.deadline)`.

**Process / meaning:** `authority`: calls host; None remains denied. Reads origin, lets authoring narrow it, caps deadline to earlier origin deadline using dataclass replacement. It cannot enlarge host authority.

**Direct call expressions:** `replace`; `self._origin`; `self.host_authority`; `self.workflow_authoring.constrain_authority`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 20 repository call-name candidates; roots `{'src': 7, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `917dba3c3af20596ca5a4c89f055cd95fb67a9e9e85fec728e090e242d902293`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-authority-147).

### `CompanyWorkPreparation.select_command`

[Current source L166–218](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:166). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.select_command(self, principal: PrincipalContext, command: PreparationCommand)`.

**Output contract:** `PreparationCommand | PreparationFeedback`. Explicit return shapes: `recovered`; `command`; `command`; `command.model_copy(update={'selection': origin.selection})`; `command`; `PreparationFeedback(status='needs_clarification', slot='method', message='Check which current saved method fits this request before execution.', alternatives=tuple((name[:200] for _, name in named))[:24])`; `PreparationFeedback(status='needs_clarification' if choices else 'unavailable', slot='method', message='Choose the company ability to use.' if choices else 'No clearly applicable saved method was identified for this request.', alternatives=tuple((name[:200] for _, name in choices))[:24])`; `command.model_copy(update={'selection': choices[0][0]})`.

**Process / meaning:** `select_command`: first recovers native previously selected admission. Trial forbids saved-capability impersonation; gap gathering keeps command. Native origin selection must agree with explicit command and otherwise fills it. An explicit selection remains. It may materialize shared methods, then reads current preparation options and regex-matches complete casefolded names or exact capability ID. Authoring-enabled Ask always requests semantic method applicability clarification outside saved-answer transaction. Otherwise exactly one named choice selects it; multiple request clarification and none return unavailable. Candidate count alone is not applicability proof.

**Direct call expressions:** `PermissionError`; `PreparationFeedback`; `ValueError`; `callable`; `command.instruction.casefold`; `command.model_copy`; `getattr`; `item[1].casefold`; `len`; `materialize`; `re.escape`; `re.search`; `self._origin`; `self.admission.selected_command`; `self.execution.preparation_options`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`, `ValueError`.

**Connections:** 3 repository call-name candidates; roots `{'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `137629d253d2fb8026c8332ffb87a1cf8c26943af54d8aee3d6fd2b7afe46301`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-select-command-166).

### `CompanyWorkPreparation.recipe`

[Current source L220–304](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:220). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.recipe(self, principal: PrincipalContext, command: PreparationCommand, *, current: bool=True)`.

**Output contract:** `PreparationRecipe | PreparationFeedback`. Explicit return shapes: `recipe`; `PreparationRecipe(recipe.template, step_bindings=recipe.step_bindings, inputs=(*origin.inputs, *recipe.inputs), locked_values={**origin.locked_values, **recipe.locked_values})`; `PreparationFeedback(status='unavailable', message='Install the native evidence-gathering template.')`; `PreparationRecipe(recipe.template, step_bindings=recipe.step_bindings, inputs=(*origin.inputs, *recipe.inputs), locked_values=origin.locked_values)`; `PreparationFeedback(status='needs_clarification', message='Choose the company ability to use.')`; `PreparationFeedback(status='unavailable', message='This binding has no validated preparation template.')`; `PreparationRecipe(binding.preparation, selected, self.execution.bound_steps(principal, binding, current=current), (*origin.inputs, *inputs), locked_values=origin.locked_values)`.

**Process / meaning:** `recipe`: trial uses authoring reader, forbids all capability pins and conflicting locked origin values, merges origin and draft inputs/locks. Request gap requires installed gathering recipe; if it names a capability, rereads exact current/historical binding, requires template equality, and uses native bound steps/inputs. Other origins require a selection matching native origin, read exact capability/binding, require preparation template and return template/selection/steps/inputs/locked values. Missing template/selection returns actionable PreparationFeedback rather than execution.

**Direct call expressions:** `CapabilityReference`; `PermissionError`; `PreparationFeedback`; `PreparationRecipe`; `any`; `isinstance`; `origin.locked_values.items`; `self._origin`; `self.execution.bound_steps`; `self.execution.preparation_inputs`; `self.execution.read`; `self.workflow_authoring.trial_recipe`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PermissionError`.

**Connections:** 6 repository call-name candidates; roots `{'src': 2, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4be544d14c17faa0a5cb0bd6a8b4362df17f945d8763a9b5b8bbddb76c2c0a9c`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-recipe-220).

### `CompanyWorkPreparation.prepare_command_request`

[Current source L306–309](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:306). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.prepare_command_request(self, principal: PrincipalContext, command: PreparationCommand)`.

**Output contract:** `PreparedCommand | PreparationFeedback`. Explicit return shapes: `self.builder.prepare_command_request(principal, command)`.

**Process / meaning:** `prepare_command_request`: delegates typed command building; <a id="preparation-CompanyWorkPreparation-authorize-311"></a>`authorize` and <a id="preparation-CompanyWorkPreparation-labels-314"></a>`labels` delegate saved native admission authority/access labels.

**Direct call expressions:** `self.builder.prepare_command_request`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 2, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `347036897cd183b1a3302edda13f76d7f0541bf64823c0ed722b5520ac013312`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-prepare-command-request-306).

### `CompanyWorkPreparation.authorize`

[Current source L311–312](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:311). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.authorize(self, principal: PrincipalContext, request: WorkRequest)`.

**Output contract:** `bool`. Explicit return shapes: `self.admission.authorize(principal, request)`.

**Process / meaning:** `prepare_command_request`: delegates typed command building; <a id="preparation-CompanyWorkPreparation-authorize-311"></a>`authorize` and <a id="preparation-CompanyWorkPreparation-labels-314"></a>`labels` delegate saved native admission authority/access labels.

**Direct call expressions:** `self.admission.authorize`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 69 repository call-name candidates; roots `{'src': 44, 'tests': 25}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4908370135bdff686768cb061772246c93d6fc70461ce248acf9744517c3e014`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-authorize-311).

### `CompanyWorkPreparation.labels`

[Current source L314–315](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:314). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.labels(self, principal: PrincipalContext, request: WorkRequest)`.

**Output contract:** `tuple[AccessLabel, ...]`. Explicit return shapes: `self.admission.labels(principal, request)`.

**Process / meaning:** `prepare_command_request`: delegates typed command building; <a id="preparation-CompanyWorkPreparation-authorize-311"></a>`authorize` and <a id="preparation-CompanyWorkPreparation-labels-314"></a>`labels` delegate saved native admission authority/access labels.

**Direct call expressions:** `self.admission.labels`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 3, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `013ee0740afa9fd85fe5aeb8dab65bdf98cde54f8849faf569c76f12e58964be`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-labels-314).

### `CompanyWorkPreparation.install`

[Current source L317–350](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:317). **Source-matched prior reconstruction.**

**Input contract:** `CompanyWorkPreparation.install(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `install`: wraps Work authorize/labels only for preparation_version1; old requests retain previous callbacks. Two ordered input lambdas route workflow-authoring keys, preparation keys, capability kinds and Goal kinds to their native authorizers/currentness readers, falling back only for other inputs. Installs builder prepare and selection callbacks on the same WorkService; no second runner exists.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 63 repository call-name candidates; roots `{'src': 2, 'tests': 61}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a6acfcf0922956b931c8cc3cba39bb43778060db15e0986b5e7c35c22dfdd23a`. [Prior detailed dossier](../../../system-reconstruction/semantic/14-app-composition-work.md#preparation-CompanyWorkPreparation-install-317).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `PreparationOrigin`

[Source L38–42](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:38); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| selection | `CapabilityBindingRef &#124; None` | required / no declared default |
| inputs | `tuple[WorkInput, ...]` | `()` |
| deadline | `datetime &#124; None` | `None` |
| locked_values | `dict[str, JsonValue]` | `field(default_factory=dict)` |

### `WorkflowTrialReader`

[Source L45–63](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:45); bases: `Protocol`.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CompanyWorkPreparation`

[Source L66–350](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/app/preparation.py:66); bases: none.

Install once per host; company abilities contribute reviewed binding data.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `execution` | `CompanyWorkPreparation.__init__` | 80 | unannotated here | Tuple |
| `host_authority` | `CompanyWorkPreparation.__init__` | 80 | unannotated here | Tuple |
| `gap_recipe` | `CompanyWorkPreparation.__init__` | 81 | unannotated here | Name |
| `new_work_limits` | `CompanyWorkPreparation.__init__` | 82 | unannotated here | Name |
| `workflow_authoring` | `CompanyWorkPreparation.__init__` | 83 | WorkflowTrialReader &#124; None | Constant |
| `origins` | `CompanyWorkPreparation.__init__` | 84 | dict[str, Callable[[PrincipalContext, PreparationCommand], PreparationOrigin]] | Dict |
| `historical_origins` | `CompanyWorkPreparation.__init__` | 87 | unannotated here | Call |
| `admission` | `CompanyWorkPreparation.__init__` | 88 | unannotated here | Call |
| `builder` | `CompanyWorkPreparation.__init__` | 89 | unannotated here | Call |
| `origins` | `CompanyWorkPreparation.install_origins` | 112 | unannotated here | Attribute |
| `historical_origins` | `CompanyWorkPreparation.install_origins` | 113 | unannotated here | Lambda |
| `goal_inputs` | `CompanyWorkPreparation.install_origins` | 116 | unannotated here | Name |
| `workflow_authoring` | `CompanyWorkPreparation.install_workflow_authoring` | 129 | unannotated here | Name |
| `origins` | `CompanyWorkPreparation.install_workflow_authoring` | 130 | unannotated here | Attribute |
| `historical_origins` | `CompanyWorkPreparation.install_workflow_authoring` | 131 | unannotated here | Lambda |
| `origins` | `CompanyWorkPreparation.install_origins` | 118 | unannotated here | Attribute |
| `origins` | `CompanyWorkPreparation.install_origins` | 119 | unannotated here | Attribute |
| `historical_origins` | `CompanyWorkPreparation.install_origins` | 120 | unannotated here | Lambda |
| `historical_origins` | `CompanyWorkPreparation.install_origins` | 123 | unannotated here | Subscript |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
