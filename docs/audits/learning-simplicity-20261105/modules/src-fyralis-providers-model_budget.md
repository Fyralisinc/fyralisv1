# `src/fyralis/providers/model_budget.py`

**Owner:** Alternative generic model adapter. **Scope:** learning_and_direct_collaborator.

Budget generic SemanticModel calls; this is not the active preview CLI Learning accounting route and does not establish double charging.

Current source: [src/fyralis/providers/model_budget.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:1). SHA256 `2410081862df8ae9f9fc819c567f6f9365e0daf6597a5fbfc5b349289b5b51b3`. Whole file 637 lines; 30 selected functions and 7 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `RenderedPromptLimitExceeded.__init__`

[Current source L34–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:34). **Source-matched prior reconstruction.**

**Input contract:** `RenderedPromptLimitExceeded.__init__(self, *, rendered_characters: int, limit: int)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `RenderedPromptLimitExceeded.__init__` retains observed size/limit and emits a preflight error; `PhysicalCallLimitExceeded` marks refusal before another call. `ModelPricing.__post_init__` rejects negative prices. `PromptComponentSizes`, `ModelCallRecord` and `_InlineSearchAccounting` are immutable accounting shapes, including estimates versus reports, semantic identity, callback digests, latency and failure category.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fff16c5148921a24a231f9fd2275093c63eea650ef19781ef0fb7948fc920dd3`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-renderedpromptlimitexceeded-init-34).

### `ModelPricing.__post_init__`

[Current source L45–50](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:45). **Source-matched prior reconstruction.**

**Input contract:** `ModelPricing.__post_init__(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `RenderedPromptLimitExceeded.__init__` retains observed size/limit and emits a preflight error; `PhysicalCallLimitExceeded` marks refusal before another call. `ModelPricing.__post_init__` rejects negative prices. `PromptComponentSizes`, `ModelCallRecord` and `_InlineSearchAccounting` are immutable accounting shapes, including estimates versus reports, semantic identity, callback digests, latency and failure category.

**Direct call expressions:** `ValueError`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `36c823c93cd4aed65b206c3a4972e27946e3c68200a17290339b5001f3f57acf`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-modelpricing-post-init-45).

### `BudgetedModelAdapter.__init__`

[Current source L123–148](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:123). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.__init__(self, delegate: SemanticModel, *, physical_call_limit: int, pricing: ModelPricing | None=None, prior_records: Sequence[ModelCallRecord]=(), record_sink: Callable[[ModelCallRecord], None] | None=None, rendered_prompt_character_limit: int | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `Lock`; `ModelPricing`; `ValueError`; `len`; `range`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e1b1d44ffcd9c6164cd6095b05209629b3cb314b6ceb4bb932674fb543c951d5`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-init-123).

### `BudgetedModelAdapter.call_timeout_seconds`

[Current source L151–154](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:151). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.call_timeout_seconds(self)`.

**Output contract:** `float`. Explicit return shapes: `self._delegate.call_timeout_seconds if isinstance(self._delegate, DeadlineModel) else 0`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `isinstance`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ec7064eb88ffb258cb8477e2cb50d1500d784a3663b56e6bca07b68f9d768761`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-call-timeout-seconds-151).

### `BudgetedModelAdapter.records`

[Current source L157–161](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:157). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.records(self)`.

**Output contract:** `tuple[ModelCallRecord, ...]`. Explicit return shapes: `tuple(self._records)`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `RuntimeError`; `len`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RuntimeError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ec6ec8aac6268473e0cbb6999c957e68be2dba0c76816a8930be53972ae7cf33`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-records-157).

### `BudgetedModelAdapter.remaining_calls`

[Current source L164–166](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:164). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.remaining_calls(self)`.

**Output contract:** `int`. Explicit return shapes: `self._physical_call_limit - self._charged_calls`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `53f114e6e881086fe005f68f7f96f528a753d58ef48f4ce4680459c471070405`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-remaining-calls-164).

### `BudgetedModelAdapter.usage`

[Current source L169–173](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:169). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.usage(self)`.

**Output contract:** `UsageAccounting`. Explicit return shapes: `total`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `UsageAccounting`; `total.plus`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3b9177bbb2fd15e29969d15e9550787739b63abaadec5eab07c03291a936fc4f`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-usage-169).

### `BudgetedModelAdapter.deliberate`

[Current source L175–180](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:175). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.deliberate(self, request: SemanticTurnRequest)`.

**Output contract:** `SemanticTurnResponse`. Explicit return shapes: `self._recorded_deliberation(request, lambda: self._delegate.deliberate(request), [])`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `self._recorded_deliberation`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 202 repository call-name candidates; roots `{'src': 7, 'scripts': 60, 'tests': 134, 'fyralis_evaluation': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8aa27676cca51a94259b0b5cf6359e8ef9a0b46128ebf4f68b847798dc661996`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-deliberate-175).

### `BudgetedModelAdapter.supports_inline_search`

[Current source L182–185](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:182). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.supports_inline_search(self, request: SemanticTurnRequest)`.

**Output contract:** `bool`. Explicit return shapes: `isinstance(self._delegate, InlineSearchCapableModel) and self._delegate.supports_inline_search(request)`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `isinstance`; `self._delegate.supports_inline_search`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'src': 7, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5e59f00c56ca5d8721d4f251aa94c903090d1f2bf00f93c0badf2f16b73f60a1`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-supports-inline-search-182).

### `BudgetedModelAdapter.supports_investigation_lookup`

[Current source L188–189](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:188). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.supports_investigation_lookup(self)`.

**Output contract:** `bool`. Explicit return shapes: `bool(getattr(self._delegate, 'supports_investigation_lookup', False))`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `bool`; `getattr`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cb86aa5a1d5854e3e1b1f55c5b3114c967aab7e4ef5a6ae31ba735157b99c275`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-supports-investigation-lookup-188).

### `BudgetedModelAdapter.supports_proposal_validation`

[Current source L192–193](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:192). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.supports_proposal_validation(self)`.

**Output contract:** `bool`. Explicit return shapes: `bool(getattr(self._delegate, 'supports_proposal_validation', False))`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `bool`; `getattr`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `44f199be4a0e228fe7d39531d80ca5c6dab6af7370e03d99908be5b5995fe9bb`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-supports-proposal-validation-192).

### `BudgetedModelAdapter.supports_goal_lookup`

[Current source L196–197](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:196). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.supports_goal_lookup(self)`.

**Output contract:** `bool`. Explicit return shapes: `bool(getattr(self._delegate, 'supports_goal_lookup', False))`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `bool`; `getattr`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6ae386171891bd0ed0a46bab5aeab1ae7b1e9caa269eec0870e23e3b2178150e`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-supports-goal-lookup-196).

### `BudgetedModelAdapter.supports_callback`

[Current source L199–202](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:199). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.supports_callback(self, request: SemanticTurnRequest, capability: CallbackCapability)`.

**Output contract:** `bool`. Explicit return shapes: `supports_model_callback(self._delegate, request, capability)`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `supports_model_callback`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'src': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1e7184c4451c49e19d95369856081e117e22f6da7bf59ecc3acbc8229c2cb12d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-supports-callback-199).

### `BudgetedModelAdapter.deliberate_with_search`

[Current source L204–237](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:204). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.deliberate_with_search(self, request: SemanticTurnRequest, execute_search: InlineSearchExecutor, current_turn: Callable[[], SemanticTurnRequest], lookup_investigations: Callable[[dict[str, object]], dict[str, object]] | None=None, lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None=None, validate_proposal: Callable[[SemanticTurnResponse], tuple[str, ...]] | None=None)`.

**Output contract:** `SemanticTurnResponse`. Explicit return shapes: `self._recorded_deliberation(request, lambda: deliberate(request, recorded_search, current_turn, **callbacks), searches)`.

**Process / meaning:** `deliberate_with_search` rejects a non-inline-capable delegate, wraps `execute_search` in `recorded_search` to retain each successful result, forwards only supported optional callbacks, and uses a deferred invocation lambda so reservation happens before execution. `_recorded_deliberation` checks availability, renders preflight input, attributes components, clears stale usage, then atomically reserves an ordinal after preflight. It returns the typed delegate response or rethrows any primary failure, but always consumes usage, calculates Search digests/counts, estimates missing tokens as ceil(characters/4), writes a record and preserves failures from usage/record sinks without losing the original exception. Response kind is Search if any response call is `SearchCall`, otherwise finalization. In-memory reservation is not a durable crash-safe journal.

**Direct call expressions:** `SemanticModelPreflightError`; `isinstance`; `self._recorded_deliberation`; `self.supports_callback`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticModelPreflightError`.

**Connections:** 11 repository call-name candidates; roots `{'src': 2, 'tests': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8dec64ff37890d767ac744abe62cab2213a84deaadc490091f135239344c8b31`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-deliberate-with-search-204).

### `BudgetedModelAdapter.deliberate_with_search.recorded_search`

[Current source L218–221](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:218). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.deliberate_with_search.recorded_search(value: InlineSearchQuestions)`.

**Output contract:** `InlineSearchResult`. Explicit return shapes: `result`.

**Process / meaning:** `deliberate_with_search` rejects a non-inline-capable delegate, wraps `execute_search` in `recorded_search` to retain each successful result, forwards only supported optional callbacks, and uses a deferred invocation lambda so reservation happens before execution. `_recorded_deliberation` checks availability, renders preflight input, attributes components, clears stale usage, then atomically reserves an ordinal after preflight. It returns the typed delegate response or rethrows any primary failure, but always consumes usage, calculates Search digests/counts, estimates missing tokens as ceil(characters/4), writes a record and preserves failures from usage/record sinks without losing the original exception. Response kind is Search if any response call is `SearchCall`, otherwise finalization. In-memory reservation is not a durable crash-safe journal.

**Direct call expressions:** `execute_search`; `searches.append`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `802a8e93869a7bb23714dcca42f3595fe3884db75d9fe962dd944f5bf5f90473`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-deliberate-with-search-recorded-search-218).

### `BudgetedModelAdapter._recorded_deliberation`

[Current source L239–345](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:239). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter._recorded_deliberation(self, request: SemanticTurnRequest, invoke: Callable[[], SemanticTurnResponse], searches: list[InlineSearchResult])`.

**Output contract:** `SemanticTurnResponse`. Explicit return shapes: `response`.

**Process / meaning:** `BudgetedModelAdapter.__init__` validates a nonnegative call cap, positive optional rendered limit, sorted contiguous prior ordinals and prior count within cap; its lock protects charged calls separately from completed records. The sorting lambda uses ordinal. `call_timeout_seconds` forwards a deadline-capable delegate or zero. `records` refuses export while a charged call lacks settlement; `remaining_calls` includes active charges; `usage` sums completed `UsageAccounting`. `deliberate` wraps a lambda invoking the delegate in `_recorded_deliberation`. `supports_inline_search` checks the protocol and delegate; `supports_investigation_lookup`, `supports_proposal_validation` and `supports_goal_lookup` expose delegate flags, and `supports_callback` delegates request-specific capability checking.

**Direct call expressions:** `(reported_usage or {}).get`; `ModelCallRecord`; `PhysicalCallLimitExceeded`; `_estimated_tokens`; `_failure_category`; `_inline_search_accounting`; `_prompt_component_sizes`; `_reported_token_counts`; `_semantic_run_id`; `_take_reported_usage`; `_usage`; `any`; `final_error.add_note`; `invoke`; `isinstance`; `len`; `request.__dict__.get`; `request.model_dump_json`; `response.model_dump_json`; `self._record`; `self.preflight`; `time.perf_counter_ns`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `PhysicalCallLimitExceeded`, `usage_error`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `03cc86c406f3d077eac2a1220482d8e7191e2893714c91c89d1cf7d85bb38c11`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-recorded-deliberation-239).

### `BudgetedModelAdapter.preflight`

[Current source L347–361](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:347). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter.preflight(self, request: SemanticTurnRequest)`.

**Output contract:** `tuple[int, int, int, object | None]`. Explicit return shapes: `(rendered, response_schema, projection, provider_payload)`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `RenderedPromptLimitExceeded`; `_rendered_prompt_details`; `_response_schema_characters`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `RenderedPromptLimitExceeded`.

**Connections:** 29 repository call-name candidates; roots `{'src': 6, 'scripts': 4, 'tests': 19}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6543df6779627b2ddd03f1b716a15a287afa9c7918762232aba7aa20ccff4b1e`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-preflight-347).

### `BudgetedModelAdapter._record`

[Current source L363–368](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:363). **Source-matched prior reconstruction.**

**Input contract:** `BudgetedModelAdapter._record(self, record: ModelCallRecord)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `self._record_sink`; `self._records.append`; `self._records.sort`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 19 repository call-name candidates; roots `{'src': 1, 'tests': 18}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b368a65ec905faf221de35994e877d30409cae133e2283133460a28518b7f870`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-budgetedmodeladapter-record-363).

### `_inline_search_accounting`

[Current source L371–379](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:371). **Source-matched prior reconstruction.**

**Input contract:** `_inline_search_accounting(searches: list[InlineSearchResult])`.

**Output contract:** `_InlineSearchAccounting`. Explicit return shapes: `_InlineSearchAccounting(calls=len(searches), questions=sum((len(item.search.request.questions) for item in searches)), request_digests=tuple((item.request_digest for item in searches)), result_digests=tuple((item.result_digest for item in searches)), tool_result_digests=tuple((item.tool_result_digest for item in searches)), elapsed_milliseconds=sum((item.elapsed_milliseconds for item in searches))`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `_InlineSearchAccounting`; `len`; `sum`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6727132544d96df05de57848ef2bffe914b39038d917aec7cc57965927cb1a92`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-inline-search-accounting-371).

### `_rendered_prompt_details`

[Current source L382–399](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:382). **Source-matched prior reconstruction.**

**Input contract:** `_rendered_prompt_details(delegate: SemanticModel, request: SemanticTurnRequest)`.

**Output contract:** `tuple[int, int, object | None]`. Explicit return shapes: `(characters, characters, None)`; `(len(prompt), projection_characters, projection)`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `TypeError`; `delegate.render_payload`; `delegate.render_prompt`; `isinstance`; `json.dumps`; `len`; `request.model_dump_json`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `TypeError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fd9475457fbd709961eeec7e563a93a12ae53ab71dcb4cd80da00203e7a4c1b5`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-rendered-prompt-details-382).

### `_response_schema_characters`

[Current source L402–409](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:402). **Source-matched prior reconstruction.**

**Input contract:** `_response_schema_characters(delegate: SemanticModel, request: SemanticTurnRequest)`.

**Output contract:** `int`. Explicit return shapes: `0`; `characters`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `TypeError`; `getattr`; `isinstance`; `render`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `TypeError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `83cb2842759116bfc60cad134f2c88e45e24a6e96480bdca736df76142b60c4c`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-response-schema-characters-402).

### `_take_reported_usage`

[Current source L412–425](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:412). **Source-matched prior reconstruction.**

**Input contract:** `_take_reported_usage(delegate: SemanticModel)`.

**Output contract:** `dict[str, int] | None`. Explicit return shapes: `None`; `None`; `{key: value for key, value in usage.items() if isinstance(key, str) and type(value) is int and (value >= 0)}`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `TypeError`; `consume`; `getattr`; `isinstance`; `type`; `usage.items`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `TypeError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5777af39982618d3063d4dc7c468550ea4df74bcdaa05ccd67fd94bffaffe441`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-take-reported-usage-412).

### `_reported_token_counts`

[Current source L428–431](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:428). **Source-matched prior reconstruction.**

**Input contract:** `_reported_token_counts(usage: dict[str, int] | None)`.

**Output contract:** `tuple[int | None, int | None]`. Explicit return shapes: `(None, None)`; `(usage.get('input_tokens'), usage.get('output_tokens'))`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `usage.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6771ea2dbe2d5fcee67844fca85610dbe0b4280a51d6f7f5c5bdc44a2d4e0b2d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-reported-token-counts-428).

### `_semantic_run_id`

[Current source L434–438](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:434). **Source-matched prior reconstruction.**

**Input contract:** `_semantic_run_id(request: SemanticTurnRequest)`.

**Output contract:** `str | None`. Explicit return shapes: `None if scope_id is None else str(scope_id)`.

**Process / meaning:** `preflight` uses exact renderer/schema character counts when available and rejects combined prompt-plus-schema above the frozen limit; it makes no contact. `_record` appends/sorts under lock (ordinal lambda) and calls the optional sink. `_inline_search_accounting` totals successful callback results and their request/result/tool digests/time. `_rendered_prompt_details` falls back to request JSON for a nonrenderer; otherwise requires a string prompt and uses provider payload JSON if supported. `_response_schema_characters` defaults to zero and validates the optional hook's nonnegative integer output. `_take_reported_usage` consumes an optional dict hook and filters exact nonnegative integer values. `_reported_token_counts` extracts input/output or unknown; `_semantic_run_id` reads scope identity without assuming every request shape has it.

**Direct call expressions:** `context.__dict__.get`; `request.__dict__.get`; `snapshot.__dict__.get`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c6b80d738bdf47ce687ddfe83d4b9f434dc6023b922ac30c56a0bbc3cf75592f`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-semantic-run-id-434).

### `_prompt_component_sizes`

[Current source L441–534](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:441). **Source-matched prior reconstruction.**

**Input contract:** `_prompt_component_sizes(request: SemanticTurnRequest, *, semantic_request_characters: int, rendered_prompt_characters: int, provider_projection_characters: int, provider_payload: object | None)`.

**Output contract:** `PromptComponentSizes`. Explicit return shapes: `_projected_prompt_component_sizes(provider_payload, rendered_prompt_characters=rendered_prompt_characters, provider_projection_characters=provider_projection_characters)`; `PromptComponentSizes(instructions=instructions, trigger=trigger, current_propositions=current_propositions, historical_propositions=historical_propositions, directly_affected_propositions=directly_affected_propositions, visible_evidence=visible_evidence, objects_and_sources=objects_and_sources, retrieval_metadata=retrieval_metadata, search_history=search_history, investigations=investigations, obj`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** `PromptComponentSizes`; `_json_characters`; `_projected_prompt_component_sizes`; `context_payload.get`; `context_payload.items`; `isinstance`; `max`; `payload.get`; `request.model_dump`; `sum`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8a8e8f517f5c867615a0a99b2a6b2ba21edf95949ed68bec70115f42f1c4e278`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-prompt-component-sizes-441).

### `_projected_prompt_component_sizes`

[Current source L537–598](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:537). **Source-matched prior reconstruction.**

**Input contract:** `_projected_prompt_component_sizes(payload: dict[str, object], *, rendered_prompt_characters: int, provider_projection_characters: int)`.

**Output contract:** `PromptComponentSizes`. Explicit return shapes: `PromptComponentSizes(instructions=instructions, trigger=trigger, current_propositions=0, historical_propositions=0, directly_affected_propositions=0, visible_evidence=0, objects_and_sources=0, retrieval_metadata=retrieval_metadata, search_history=search_history, capabilities_and_handles=capabilities_and_handles, other_request_structure=max(0, provider_projection_characters - attributed), provider_`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** `PromptComponentSizes`; `_json_characters`; `context_payload.get`; `context_payload.items`; `isinstance`; `max`; `payload.get`; `sum`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6a9b043c056927ab63a6336e8891312a5ff246ed6e076b1a85c44df2f17eb01d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-projected-prompt-component-sizes-537).

### `_json_characters`

[Current source L601–604](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:601). **Source-matched prior reconstruction.**

**Input contract:** `_json_characters(value: object)`.

**Output contract:** `int`. Explicit return shapes: `0`; `len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True))`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** `json.dumps`; `len`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 22 repository call-name candidates; roots `{'src': 22}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `984fe2347e5d4173416e2c25a7a40ba89cb1f072a18e5f7836ae93df3ebd3e7e`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-json-characters-601).

### `_failure_category`

[Current source L607–609](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:607). **Source-matched prior reconstruction.**

**Input contract:** `_failure_category(error: BaseException)`.

**Output contract:** `str | None`. Explicit return shapes: `category if isinstance(category, str) and category.strip() else None`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** `category.strip`; `getattr`; `isinstance`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `709b62edc9495a32d94a70b249dc9a583de12abefbade6c0e855a420be6a685e`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-failure-category-607).

### `_estimated_tokens`

[Current source L612–613](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:612). **Source-matched prior reconstruction.**

**Input contract:** `_estimated_tokens(characters: int)`.

**Output contract:** `int`. Explicit return shapes: `(characters + 3) // 4`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `44ff12c50da3018fc1b140037fd2a85f287cee0b59d5645a2ab78014b150246d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-estimated-tokens-612).

### `_usage`

[Current source L616–637](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:616). **Source-matched prior reconstruction.**

**Input contract:** `_usage(*, input_characters: int, output_characters: int, input_tokens: int, output_tokens: int, elapsed_ns: int, pricing: ModelPricing)`.

**Output contract:** `UsageAccounting`. Explicit return shapes: `UsageAccounting(physical_model_calls=1, input_characters=input_characters, output_characters=output_characters, input_tokens=input_tokens, output_tokens=output_tokens, latency_milliseconds=max(0, elapsed_ns // 1000000), cost_microusd=cost)`.

**Process / meaning:** `_prompt_component_sizes` attributes ordinary request instructions, trigger, propositions, Evidence, Objects/Sources, metadata, Search, investigations/dossiers/unresolved handles and remaining structure; record-catalog projections use `_projected_prompt_component_sizes` instead, with no double-counted proposition/Evidence fields. Both retain wrapper versus projected sizes; these are diagnostic character counts. `_json_characters` canonicalizes compact JSON (None zero); `_failure_category` returns a nonblank exception category; `_estimated_tokens` rounds characters up by four; `_usage` computes integer microusd from supplied rates/tokens and nonnegative millisecond latency.

**Direct call expressions:** `UsageAccounting`; `max`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0b2c15f271bb2abf915794643fa70b9b263ba358ce2f5f9d8b6b034b0fc6bc92`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-model-budget-usage-616).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `PhysicalCallLimitExceeded`

[Source L27–28](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:27); bases: `RuntimeError`.

The configured call allowance was exhausted before another call began.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `RenderedPromptLimitExceeded`

[Source L31–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:31); bases: `SemanticModelPreflightError`.

The rendered provider prompt exceeded the frozen pre-call quality limit.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `ModelPricing`

[Source L41–50](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:41); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| input_microusd_per_million_tokens | `int` | `0` |
| output_microusd_per_million_tokens | `int` | `0` |

### `PromptComponentSizes`

[Source L54–73](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:54); bases: none.

Character sizes of the trusted semantic-request components sent to a model.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| instructions | `int` | required / no declared default |
| trigger | `int` | required / no declared default |
| current_propositions | `int` | required / no declared default |
| historical_propositions | `int` | required / no declared default |
| directly_affected_propositions | `int` | required / no declared default |
| visible_evidence | `int` | required / no declared default |
| objects_and_sources | `int` | required / no declared default |
| retrieval_metadata | `int` | required / no declared default |
| search_history | `int` | required / no declared default |
| capabilities_and_handles | `int` | required / no declared default |
| other_request_structure | `int` | required / no declared default |
| provider_wrapper | `int` | required / no declared default |
| investigations | `int` | `0` |
| provider_projection | `int` | `0` |
| record_catalog | `int` | `0` |
| object_dossier_index | `int` | `0` |
| unresolved_evidence | `int` | `0` |

### `ModelCallRecord`

[Source L77–101](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:77); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| ordinal | `int` | required / no declared default |
| semantic_phase | `str` | required / no declared default |
| semantic_request_characters | `int` | required / no declared default |
| rendered_prompt_characters | `int` | required / no declared default |
| usage | `UsageAccounting` | required / no declared default |
| succeeded | `bool` | required / no declared default |
| token_counts_are_estimates | `bool` | required / no declared default |
| response_schema_characters | `int` | `0` |
| effective_input_characters | `int` | `0` |
| reported_input_tokens | `int &#124; None` | `None` |
| reported_cached_input_tokens | `int &#124; None` | `None` |
| reported_output_tokens | `int &#124; None` | `None` |
| reported_reasoning_output_tokens | `int &#124; None` | `None` |
| response_kind | `str &#124; None` | `None` |
| error_type | `str &#124; None` | `None` |
| failure_category | `str &#124; None` | `None` |
| prompt_component_sizes | `PromptComponentSizes &#124; None` | `None` |
| semantic_run_id | `str &#124; None` | `None` |
| inline_search_calls | `int` | `0` |
| inline_search_questions | `int` | `0` |
| inline_search_request_digests | `tuple[str, ...]` | `()` |
| inline_search_result_digests | `tuple[str, ...]` | `()` |
| inline_search_tool_result_digests | `tuple[str, ...]` | `()` |
| inline_search_elapsed_milliseconds | `int` | `0` |

### `_InlineSearchAccounting`

[Source L105–111](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:105); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| calls | `int` | required / no declared default |
| questions | `int` | required / no declared default |
| request_digests | `tuple[str, ...]` | required / no declared default |
| result_digests | `tuple[str, ...]` | required / no declared default |
| tool_result_digests | `tuple[str, ...]` | required / no declared default |
| elapsed_milliseconds | `int` | required / no declared default |

### `BudgetedModelAdapter`

[Source L114–368](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/model_budget.py:114); bases: none.

Hard-cap an explicitly supplied model and retain per-physical-call accounting.

Construction and inspection are provider-free. A physical call happens only when the caller
explicitly invokes ``deliberate``. The physical-call reservation is in memory; durable
completion sinks are not crash-safe reservation journals. Token estimates are labelled when
the delegate does not report usage, and do not enforce an in-flight inference-token ceiling.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `rendered_characters` | `RenderedPromptLimitExceeded.__init__` | 35 | unannotated here | Name |
| `limit` | `RenderedPromptLimitExceeded.__init__` | 36 | unannotated here | Name |
| `_delegate` | `BudgetedModelAdapter.__init__` | 137 | unannotated here | Name |
| `_physical_call_limit` | `BudgetedModelAdapter.__init__` | 138 | unannotated here | Name |
| `_pricing` | `BudgetedModelAdapter.__init__` | 139 | unannotated here | BoolOp |
| `_records` | `BudgetedModelAdapter.__init__` | 140 | unannotated here | Call |
| `_records_lock` | `BudgetedModelAdapter.__init__` | 141 | unannotated here | Call |
| `_charged_calls` | `BudgetedModelAdapter.__init__` | 142 | unannotated here | Call |
| `_record_sink` | `BudgetedModelAdapter.__init__` | 143 | unannotated here | Name |
| `_rendered_prompt_character_limit` | `BudgetedModelAdapter.__init__` | 144 | unannotated here | Name |
| `_charged_calls` | `BudgetedModelAdapter._recorded_deliberation` | 272 | unannotated here | Constant |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
