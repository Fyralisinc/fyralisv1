# `scripts/serve_company_preview.py`

**Owner:** Local pilot composition and persisted usage. **Scope:** physical_pilot_composition.

Wire current local app and persist invocation-correlated allowance/usage receipts; historical unknown/held ledgers are preserved.

Current source: [scripts/serve_company_preview.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:1). SHA256 `917295d413f930b67fb7e3c25eccfccf0bfb14995b306817dd270be4e5db354d`. Whole file 865 lines; 11 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L14](../03-removal-register.md#L14); [L15](../03-removal-register.md#L15); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `AskCalls.__init__`

[Current source L69–113](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:69). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.__init__(self, directory: Path, *, calls: int, runner: Any=_run_process, resume: bool=False, input_bytes: int=20000000, input_tokens: int=2000000)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Creates a fresh bounded ConversationBudget and exclusive filesystem host lease. A resume must keep the exact allowance, valid nonnegative saved usage and a complete per-dispatch request plus response/failure receipt sequence; unsettled dispatch refuses restart. Initializes separate short dispatch and reentrant receipt locks, persisting allowance/usage only for a fresh identity.

**Direct call expressions:** `(directory / 'allowance.json').read_text`; `(directory / 'usage.json').read_text`; `(directory / f'call-{ordinal:04d}-request.json').exists`; `(directory / f'call-{ordinal:04d}-{kind}.json').exists`; `ConversationBudget`; `ConversationUsage`; `Lock`; `RLock`; `ValueError`; `any`; `directory.glob`; `directory.mkdir`; `fcntl.flock`; `json.loads`; `len`; `os.fdopen`; `os.open`; `range`; `self.close`; `self.save`; `self.save_budget`; `sorted`; `type`; `usage.values`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5a34dfea56352e4b679dc77f265b81a5383633a1458a54a40925a74fd9068c6a`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.close`

[Current source L115–116](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:115). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.close(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Closes the lease file, releasing the host's exclusive filesystem lock. It does not settle missing usage or delete receipts.

**Direct call expressions:** `self._lease.close`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 168 repository call-name candidates; roots `{'src': 30, 'scripts': 20, 'tests': 117, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `fd1a88e94f889a68ba598bf335e49db67a283cba79f048701021521198e185f2`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.save`

[Current source L118–128](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:118). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.save(self, name: str, value: Any)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Writes one private JSON receipt under the receipt lock through a0600 temporary file, flush/fsync and atomic rename. It does not overwrite a historical ledger under a new identity or authorize dispatch.

**Direct call expressions:** `json.dump`; `os.fdopen`; `os.fsync`; `os.open`; `os.replace`; `path.with_suffix`; `stream.fileno`; `stream.flush`; `stream.write`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 485 repository call-name candidates; roots `{'src': 7, 'scripts': 416, 'tests': 31, 'fyralis_evaluation': 26, 'demo': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `504593c2199fc9091078a7c2f366f10324022a02b84ab86db9ba6ad6fca68678`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.save_budget`

[Current source L130–133](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:130). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.save_budget(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Persists the current budget usage snapshot and admission-status projection under the receipt lock. The admission projection is derived from usage; it is not an independent reconciliation source.

**Direct call expressions:** `self.budget.admission_status`; `self.budget.snapshot`; `self.save`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'scripts': 21}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `cedee46193bd77b9abd32134b2377d2be65c795c0f77bb12264c1b6684b3083a`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.event`

[Current source L135–143](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:135). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.event(self, value: dict[str, Any])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Feeds one event to the budget observer, appends its exact JSON diagnostic/interaction record and persists refreshed usage/admission under the receipt lock. Invocation correlation is supplied by invoke; native results alone do not invent usage.

**Direct call expressions:** `json.dumps`; `os.fdopen`; `os.open`; `self.budget.observe`; `self.save_budget`; `stream.write`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'scripts': 4, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2a36755a5839077e718e12ef445fd40cadffc04db36b6dadb826297143edcc49`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.stage_preflight`

[Current source L145–148](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:145). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.stage_preflight(self, stage: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Requires the existing stage-specific minimum feasible contacts before starting that stage. Preview assimilation is State-only; conditional corrections are not automatically charged as mandatory minima.

**Direct call expressions:** `self.budget.require_calls`; `stage_contact_minimum`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4b55787b6e96809388df7ed7608bd29ad3c3b3c00ac8589b68c029512ac21bec`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.invoke`

[Current source L150–217](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:150). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.invoke(self, command: Any, prompt: str, workspace: Path, timeout: float, environment: Any=None, abort: Any=None)`.

**Output contract:** `Any`. Explicit return shapes: `self.runner(command, prompt, workspace, timeout, child_environment=child_environment, abort=check_abort, diagnostic_sink=event, interaction_sink=event)`.

**Process / meaning:** Under short dispatch/receipt locks reads the emitted schema, reserves the physical invocation before contact, persists request/usage and removes the Goal API token from child environment. Runs the CLI with invocation-correlated event and abort callbacks. Preserves the primary error and failure receipt; finally finishes the call accounting, records available final output and saves usage. Missing reports remain held by ConversationBudget; a saved response is not a usage report.

**Direct call expressions:** `Path`; `Path(command[command.index('--output-schema') + 1]).read_bytes`; `command.index`; `dict`; `error.add_note`; `json.loads`; `output.decode`; `primary_error.add_note`; `response.exists`; `response.read_bytes`; `self.budget.begin_call`; `self.budget.finish_call`; `self.budget.record_output`; `self.runner`; `self.save`; `self.save_budget`; `str`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 755 repository call-name candidates; roots `{'src': 15, 'scripts': 22, 'tests': 717, 'fyralis_evaluation': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1a60619f989161747eb83a588dd3e4864b81fd342a1099cb25996e67f8541c32`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.invoke.event`

[Current source L175–176](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:175). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.invoke.event(value: dict[str, Any])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Adds the exact reserved physical_call_ordinal to each runner event before forwarding it to persistent event/budget observation. This binds usage to the current invocation rather than to an untrusted order guess.

**Direct call expressions:** `self.event`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'scripts': 4, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9469e48fc74bdd52f24982b839fd61db60dceefcdc12aec90da4b1575423a6e2`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.invoke.check_abort`

[Current source L178–181](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:178). **Current function directly inspected for this audit.**

**Input contract:** `AskCalls.invoke.check_abort()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Runs the caller's abort check when present and then enforces observed input-byte accounting. It adds no retry, extra model call or larger allowance.

**Direct call expressions:** `abort`; `self.budget.check_observed_input_bytes`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `94fb02b08a8425afe5c81e10a1d54f292cda6bba91c0833ba4488ec948c20410`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `AskCalls.invoke_response`

[Current source L219–281](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:219). **Source-matched prior reconstruction.**

**Input contract:** `AskCalls.invoke_response(self, body: dict[str, Any], send: Any)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** Reserve durably under the lock; independent HTTP calls may then overlap.

**Direct call expressions:** `body.get`; `error.add_note`; `input_details.get`; `isinstance`; `json.dumps`; `json.dumps(body).encode`; `json.dumps(body['text']['format']['schema']).encode`; `json.dumps(result).encode`; `len`; `output_details.get`; `primary_error.add_note`; `result.get`; `self.budget.begin_call`; `self.budget.finish_call`; `self.budget.record_output`; `self.event`; `self.save`; `self.save_budget`; `send`; `str`; `time.perf_counter`; `type`; `usage.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 9 repository call-name candidates; roots `{'tests': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7474fc5744ea16e14c6682039b60c57ac6aa56608abea6b55b2d6bc9b3802d3a`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

### `main`

[Current source L455–861](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:455). **Current function directly inspected for this audit.**

**Input contract:** `main()`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** The local preview composition root validates explicit Ask/Work/company/capability/automation options and bounded allowance requirements; creates a read-only-by-default database pool; validates schema, actor and owner scope; constructs policy/settings and optional authorized CLI/embedding/Work adapters; preserves exact restart host settings; wires native services and dependency authorizers; conditionally starts only explicitly enabled automation/Work; serves loopback HTTP and closes workers, embeddings, leases and pool. Shared frontend serving and unrelated product internals are boundary context, not an audit authorization to launch them. This entry does not execute during the audit.

**Direct call expressions:** `(args.receipts / 'host.json').read_text`; `AskCalls`; `CodexCliConfig`; `CodexWorkModel`; `CodexWorkflowAuthoringModel`; `ConnectionPool`; `EmbeddingReceipts`; `FiniteWorkLoop`; `GoalHostPolicy`; `NoModel`; `ObjectId`; `OpenAIEmbeddingTransport`; `PilotAutomationLoop`; `PrincipalContext`; `PrincipalId`; `ProductAskCliProvider`; `ProductGoalBrowserHttpApp`; `ProviderSettings`; `ReviewedCompanyWork`; `RuntimeSettings`; `RuntimeSettingsService`; `SecretStr`; `SemanticExecutionConfig`; `TenantId`; `WorkSettings`; `active_settings.model_dump`; `argparse.ArgumentParser`; `args.embedding_receipts.exists`; `args.token_file.read_text`; `args.token_file.read_text().strip`; `assert_preview_schema`; `automatic.close`; `automatic.start`; `bool`; `calls.close`; `calls.save`; `compose_runtime`; `connect`; `connection.execute`; `connection.execute('SELECT object_kind FROM objects.objects WHERE tenant_id=%s AND object_id=%s', (args.tenant, args.actor_object_id)).fetchone`; `frozenset`; `json.loads`; `logging.basicConfig`; `map`; `max`; `parser.add_argument`; `parser.error`; `parser.parse_args`; `policy.principal.model_copy`; `pool.close`; `pool.wait`; `preview_host`; `question_embeddings.close`; `read_work_config`; `reviewed_work.bind`; `runtime.answering._question_index.warm`; `signal_type_catalog`; `sorted`; `uvicorn.run`; `worker.close`; `worker.start`.

**Persistent relation candidates:** `objects.objects`, `semantic_runs.goal_versions`. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 349 repository call-name candidates; roots `{'scripts': 193, 'tests': 155, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ae6d71420471ac0a621cad6e3e5aa462bee72aa5fcf9e7cc37b0e706035e698a`. [Prior detailed dossier](../../../system-reconstruction/semantic/42-scripts.md#company-preview).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `AskCalls`

[Source L66–281](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/scripts/serve_company_preview.py:66); bases: none.

Fresh, bounded preview allowance; every dispatch is reserved before contact.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `budget` | `AskCalls.__init__` | 73 | unannotated here | Call |
| `_lease` | `AskCalls.__init__` | 79 | unannotated here | Call |
| `directory` | `AskCalls.__init__` | 109 | unannotated here | Tuple |
| `runner` | `AskCalls.__init__` | 109 | unannotated here | Tuple |
| `_dispatch_lock` | `AskCalls.__init__` | 110 | unannotated here | Tuple |
| `_receipt_lock` | `AskCalls.__init__` | 110 | unannotated here | Tuple |
| `budget` | `AskCalls.__init__` | 90 | unannotated here | Call |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
