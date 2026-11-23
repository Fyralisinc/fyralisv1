# `src/fyralis/providers/codex_transport.py`

**Owner:** CLI physical process lifecycle. **Scope:** learning_and_direct_collaborator.

Own start, deadline, event collection, process-group cleanup and exact exception propagation; native publication cannot substitute for physical settlement.

Current source: [src/fyralis/providers/codex_transport.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:1). SHA256 `a22cec96e4ab502915036ac04c67470276bef5df0d58763a75c4d1e363273161`. Whole file 669 lines; 20 selected functions and 6 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L14](../03-removal-register.md#L14); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The file differs from the earlier reconstruction. Changed function bodies are explicitly described below; unchanged descriptions are reused with that limitation.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_default_codex_executable`

[Current source L25–33](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:25). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_default_codex_executable()`.

**Output contract:** `str`. Explicit return shapes: `str(bundled)`; `'codex'`.

**Process / meaning:** `_default_codex_executable` chooses the first executable ChatGPT-bundled CLI path, otherwise `codex` on PATH. `CodexCliConfig` freezes model/effort, 120-second default call and 1000-second Learning→Goal timeout, 100,000 native characters, 128 tools and 1,000,000 response bytes. `__post_init__` requires nonblank model/executable, one of low/medium/high/xhigh, finite positive deadlines, at least 256 context characters and positive exact integer tool/response bounds. This constructor is configuration validation, not permission to dispatch.

**Direct call expressions:** `Path`; `bundled.is_file`; `os.access`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `066ee78ec8611464bb828095a4be59f8eadf7af864fb4e45b2ccdd99c56279b8`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-default-codex-executable-25).

### `CodexCliProviderError.__init__`

[Current source L41–44](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:41). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `CodexCliProviderError.__init__(self, message: str, *, failure_category: str | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CodexCliProviderError.__init__` sets an optional failure category; subclasses distinguish unavailable executable, timeout (constructor retains diagnostics), execution and protocol failure (constructor retains optional diagnostic response bytes). `_command` constructs ephemeral JSON `codex exec` with ignored user config/rules, read-only sandbox, no approvals/web/shell/apps/multi-agent, explicit model/effort, temporary workspace, strict output schema and final-message file, and stdin prompt. The runner itself still inherits host environment unless overridden; CLI shell inheritance is separately disabled.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a208773cc300929986ee235136ebd5abaa05ff6eec1ee3d79e6447c52170b580`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-codexcliprovidererror-init-41).

### `CodexCliTimeout.__init__`

[Current source L58–66](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:58). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `CodexCliTimeout.__init__(self, message: str, *, failure_category: str | None=None, diagnostics: dict[str, object] | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CodexCliProviderError.__init__` sets an optional failure category; subclasses distinguish unavailable executable, timeout (constructor retains diagnostics), execution and protocol failure (constructor retains optional diagnostic response bytes). `_command` constructs ephemeral JSON `codex exec` with ignored user config/rules, read-only sandbox, no approvals/web/shell/apps/multi-agent, explicit model/effort, temporary workspace, strict output schema and final-message file, and stdin prompt. The runner itself still inherits host environment unless overridden; CLI shell inheritance is separately disabled.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d87c1d32ad4b054a415c300a4f1f637ec91eb6f4a7e07bac5db96be348e2b960`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-codexclitimeout-init-58).

### `CodexCliProtocolError.__init__`

[Current source L80–88](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:80). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `CodexCliProtocolError.__init__(self, message: str, *, failure_category: str | None=None, diagnostic_response_bytes: bytes | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `CodexCliProviderError.__init__` sets an optional failure category; subclasses distinguish unavailable executable, timeout (constructor retains diagnostics), execution and protocol failure (constructor retains optional diagnostic response bytes). `_command` constructs ephemeral JSON `codex exec` with ignored user config/rules, read-only sandbox, no approvals/web/shell/apps/multi-agent, explicit model/effort, temporary workspace, strict output schema and final-message file, and stdin prompt. The runner itself still inherits host environment unless overridden; CLI shell inheritance is separately disabled.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `55b662fd492aeef32e1c07ad13ea3a19069e3b9391ac7f7c75b34a8215a33080`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-codexcliprotocolerror-init-80).

### `CodexCliConfig.__post_init__`

[Current source L104–123](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:104). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `CodexCliConfig.__post_init__(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_default_codex_executable` chooses the first executable ChatGPT-bundled CLI path, otherwise `codex` on PATH. `CodexCliConfig` freezes model/effort, 120-second default call and 1000-second Learning→Goal timeout, 100,000 native characters, 128 tools and 1,000,000 response bytes. `__post_init__` requires nonblank model/executable, one of low/medium/high/xhigh, finite positive deadlines, at least 256 context characters and positive exact integer tool/response bounds. This constructor is configuration validation, not permission to dispatch.

**Direct call expressions:** `', '.join`; `ValueError`; `any`; `isfinite`; `self.executable.strip`; `self.model.strip`; `sorted`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `24a3eae42a686f3f5df2b4417f4b07f50ebcf43250c6f0ef5bca47fd9f4f2f66`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-codexcliconfig-post-init-104).

### `_command`

[Current source L135–182](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:135). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_command(config: CodexCliConfig, workspace: Path, schema_path: Path, response_path: Path)`.

**Output contract:** `tuple[str, ...]`. Explicit return shapes: `(config.executable, 'exec', '--ephemeral', '--json', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check', '--sandbox', 'read-only', '--color', 'never', '--enable', 'code_mode', '--enable', 'code_mode_only', '--disable', 'shell_tool', '--disable', 'unified_exec', '--disable', 'apps', '--disable', 'multi_agent', '--config', 'approval_policy="never"', '--config', 'web_search="disabled"'`.

**Process / meaning:** `CodexCliProviderError.__init__` sets an optional failure category; subclasses distinguish unavailable executable, timeout (constructor retains diagnostics), execution and protocol failure (constructor retains optional diagnostic response bytes). `_command` constructs ephemeral JSON `codex exec` with ignored user config/rules, read-only sandbox, no approvals/web/shell/apps/multi-agent, explicit model/effort, temporary workspace, strict output schema and final-message file, and stdin prompt. The runner itself still inherits host environment unless overridden; CLI shell inheritance is separately disabled.

**Direct call expressions:** `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 44 repository call-name candidates; roots `{'src': 27, 'tests': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `50a37395e076f978c9df8a9ad131ababeb3f4dd780d1f367508dbf8e1862c550`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-command-135).

### `_run_process`

[Current source L185–443](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:185). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process(command: tuple[str, ...], prompt: str, workspace: Path, timeout_seconds: float, *, child_environment: dict[str, str] | None=None, diagnostic_sink: Callable[[dict[str, object]], None] | None=None, abort: Callable[[], None] | None=None, interaction_sink: Callable[[dict[str, object]], None] | None=None)`.

**Output contract:** `subprocess.CompletedProcess[str]`. Explicit return shapes: `subprocess.CompletedProcess(command, process.returncode if completion_returncode is None else completion_returncode, stdout=routing, stderr=stderr)`.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `CodexCliProtocolError`; `CodexCliTimeout`; `Draft202012Validator`; `Path`; `TemporaryFile`; `_output_diagnostics`; `_terminate_process_group`; `abort`; `command.index`; `completed_response`; `deque`; `emit`; `json.dumps`; `json.loads`; `list`; `max`; `min`; `observe`; `process.communicate`; `process.poll`; `prompt_input.seek`; `prompt_input.write`; `record_interaction`; `response_stamp`; `round`; `schema_path.read_text`; `str`; `subprocess.CompletedProcess`; `subprocess.Popen`; `suppress`; `time.monotonic`; `type`; `uuid4`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CodexCliProtocolError`, `CodexCliTimeout`.

**Connections:** 61 repository call-name candidates; roots `{'src': 1, 'scripts': 25, 'tests': 34, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `94b3795195a666b73c8d75b93f328e49a41b075269d0da36bc1954d5883b6b02`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-185).

### `_run_process.response_stamp`

[Current source L218–224](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:218). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process.response_stamp()`.

**Output contract:** `tuple[int, int, int] | None`. Explicit return shapes: `(stat.st_ino, stat.st_mtime_ns, stat.st_size)`; `None`.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `response_path.stat`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6f2fcce0726bf9be88cb1cf0c421b626b96950171d9a3cb3084a6501b1cf4a77`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-response-stamp-218).

### `_run_process.completed_response`

[Current source L232–249](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:232). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process.completed_response()`.

**Output contract:** `bytes | None`. Explicit return shapes: `None`; `raw`; `None`.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `json.loads`; `response_path.read_bytes`; `response_stamp`; `response_validator.is_valid`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6dd358d95dc9a15b6f25518b7314e92fc17d3973208c8bde4ba006d2af14f87c`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-completed-response-232).

### `_run_process.emit`

[Current source L251–262](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:251). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process.emit(kind: str, **fields: object)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `datetime.now`; `datetime.now(UTC).isoformat`; `diagnostic_sink`; `round`; `time.monotonic`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 12 repository call-name candidates; roots `{'src': 8, 'scripts': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5aba209a1dc25484f28eee551d0094cc2a7364b71f3eed870fda92d7f6d9740d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-emit-251).

### `_run_process.record_interaction`

[Current source L264–275](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:264). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process.record_interaction(kind: str, **fields: object)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `datetime.now`; `datetime.now(UTC).isoformat`; `interaction_sink`; `suppress`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c1de8ab656dd1e611a650f667a9c233fc4b72932b3d1b6939c6ac97498274d73`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-record-interaction-264).

### `_run_process.observe`

[Current source L279–312](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:279). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_run_process.observe(output: str | bytes | None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_run_process` starts a new process group with a private complete prompt stream and EOF, buffers stdout/stderr in `communicate`, polls at most one second, checks the host abort before/after calls, and emits bounded diagnostics plus optional authorized interaction receipts. Its nested `response_stamp` observes inode/mtime/size or missing; `completed_response` requires current turn completed, no failed turn, a changed response artifact and schema-valid JSON. `emit` adds call/stage/time metadata to the diagnostic sink; `record_interaction` suppresses receipt-hook errors and includes authorized request/tool/agent content only in the opt-in channel. `observe` consumes only newly newline-complete output, tracks turn/thread identity, captures opt-in completed tool/agent items, and retains a 32-event tail; ordinary progress emits only the first 128 events, with terminal usage still emitted.

**Direct call expressions:** `UUID`; `_output_bytes`; `_safe_progress_event`; `emit`; `event.get`; `isinstance`; `item.get`; `json.loads`; `raw.rfind`; `raw[offset:end].splitlines`; `record_interaction`; `round`; `str`; `suppress`; `tail.append`; `time.monotonic`; `value.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 90 repository call-name candidates; roots `{'src': 10, 'scripts': 23, 'tests': 57}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a44be3b6da644820d85c9e4350dcfa6f365592c67e14fa1f6fef2199d5c9670d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-run-process-observe-279).

### `_terminate_process_group`

[Current source L446–480](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:446). **Current delta reviewed.**

**Input contract:** `_terminate_process_group(process: subprocess.Popen[str])`.

**Output contract:** `tuple[str, str]`. Explicit return shapes: `reaped`; `process.communicate(timeout=1)`; `reaped`; `process.communicate()`.

**Process / meaning:** Signals/reaps the CLI group. A denied signal is accepted only when the child is normally reaped with exit zero and the entire group is independently absent. Live/unverified groups and nonzero/genuine failures remain errors; original OS policy/timing is not proved fixed.

**Direct call expressions:** `process.communicate`; `signal_group`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `166a8ba3acf4b10987322db9a4eb09b16bb219dfa6e0062d7873d18ca7713052`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-terminate-process-group-446).

### `_terminate_process_group.signal_group`

[Current source L449–470](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:449). **Current delta reviewed.**

**Input contract:** `_terminate_process_group.signal_group(number: int)`.

**Output contract:** `tuple[str, str] | None`. Explicit return shapes: `output`; `None`.

**Process / meaning:** Attempts the group signal, tolerates a genuinely absent group, and handles PermissionError only under the parent helper's verified normal-exit and whole-group-absence conditions. It does not suppress a live permission failure.

**Direct call expressions:** `os.killpg`; `process.communicate`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `denied`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `adbf33125be4873d7fd0e34a87c54029be0a547b878244eaed4585a9783869b6`.

### `_output_bytes`

[Current source L483–484](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:483). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_output_bytes(output: str | bytes | None)`.

**Output contract:** `bytes`. Explicit return shapes: `output.encode('utf-8') if isinstance(output, str) else output or b''`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `isinstance`; `output.encode`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1b70378f8e06042691d0f511153dcc2fac8e8aa08a4903b9dfbaff1b2caf4a4e`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-output-bytes-460).

### `_redacted_diagnostic_text`

[Current source L487–502](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:487). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_redacted_diagnostic_text(value: str)`.

**Output contract:** `str`. Explicit return shapes: `value[-2000:]`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `re.sub`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 4, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4894b5d52b4e46c6c711f5bfbc130cacf37f053ac8b670c27f9edb034d6bb827`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-redacted-diagnostic-text-464).

### `_output_diagnostics`

[Current source L505–532](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:505). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_output_diagnostics(stdout: str | bytes | None, stderr: str | bytes | None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'stdout_bytes': len(_output_bytes(stdout)), 'stderr_bytes': len(raw), 'stderr_excerpt': _redacted_diagnostic_text(raw.decode('utf-8', errors='replace')), 'stderr_category': _failure_category(normalized), 'stderr_markers': [marker for marker in ('reconnecting', 'retrying', 'stream disconnected', 'timeout', '401', '429', 'rate limit', 'invalid_json_schema', 'connection', 'network') if _diagnostic_m`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `_diagnostic_marker_present`; `_failure_category`; `_output_bytes`; `_redacted_diagnostic_text`; `len`; `raw.decode`; `raw.decode('utf-8', errors='replace').lower`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ac7f77814875a813f745060fe2f80742f014116010b95d05dacda00f06795724`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-output-diagnostics-482).

### `_safe_progress_event`

[Current source L535–634](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:535). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_safe_progress_event(line: bytes)`.

**Output contract:** `dict[str, object] | None`. Explicit return shapes: `None`; `None`; `None`; `result`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `'\n'.join`; `_output_diagnostics`; `_redacted_diagnostic_text`; `block.get`; `error.get`; `isinstance`; `item.get`; `json.loads`; `re.fullmatch`; `structured.get`; `tool_result.get`; `type`; `usage.get`; `value.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 11 repository call-name candidates; roots `{'src': 2, 'tests': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2951e3ddce2c932628bcd8dcdc7c4d7ea7cd0044440d6bb97384ba4d8a3d7965`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-safe-progress-event-512).

### `_diagnostic_marker_present`

[Current source L637–640](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:637). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_diagnostic_marker_present(text: str, marker: str)`.

**Output contract:** `bool`. Explicit return shapes: `re.search('(?<![\\w./-])' + marker + '(?![\\w/-]|\\.\\d)', text) is not None`; `marker in text`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `re.search`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f883c2b813f2717976a7de69aba4ce9a3206bc571280321ef14a0caa365be588`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-diagnostic-marker-present-614).

### `_failure_category`

[Current source L643–669](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:643). **Unchanged function body in a changed module; prior reconstruction reused.**

**Input contract:** `_failure_category(stderr: str | None)`.

**Output contract:** `str`. Explicit return shapes: `'response_schema'`; `'authentication'`; `'model_unavailable'`; `'rate_limit'`; `'network'`; `'configuration'`; `'unclassified'`.

**Process / meaning:** `_output_bytes` normalizes text/bytes/None. `_redacted_diagnostic_text` removes ANSI, authorization credentials, secret assignment/token patterns, URL userinfo/query secrets and keeps the last 2000 characters. `_output_diagnostics` reports sizes, redacted excerpt, category/markers and omitted-raw flag. `_safe_progress_event` accepts known JSON event kinds, bounded identifier syntax, selected item status/type/tool identity, redacted tool rejection/error details and nonnegative reported token fields; arbitrary event content is discarded. `_diagnostic_marker_present` uses token boundaries for 401/429 to avoid timestamp/path false positives. `_failure_category` prioritizes response-schema, authentication, unavailable-model, rate-limit, network and configuration markers, else unclassified.

**Direct call expressions:** `(stderr or '').lower`; `_diagnostic_marker_present`; `any`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e9ef64d551688608feff74d8e4f15c9070490635d24d9dc234912e277bf76535`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-codex-transport-failure-category-620).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CodexCliProviderError`

[Source L36–44](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:36); bases: `RuntimeError`.

Base failure for the Codex CLI process transport.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CodexCliUnavailable`

[Source L47–50](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:47); bases: `CodexCliProviderError`.

The configured Codex CLI executable could not be started.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CodexCliTimeout`

[Source L53–66](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:53); bases: `CodexCliProviderError`.

The Codex CLI did not finish within the configured deadline.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CodexCliExecutionError`

[Source L69–72](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:69); bases: `CodexCliProviderError`.

The Codex CLI exited without a usable final response.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CodexCliProtocolError`

[Source L75–88](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:75); bases: `CodexCliProviderError`.

The Codex CLI final response violated the Semantic Model contract.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CodexCliConfig`

[Source L92–123](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_transport.py:92); bases: none.

Frozen settings for one explicitly selected Codex CLI model lane.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| model | `str` | `'gpt-6-sol'` |
| reasoning_effort | `str` | `'medium'` |
| timeout_seconds | `float` | `120.0` |
| executable | `str` | `field(default_factory=_default_codex_executable)` |
| native_context_characters | `int` | `100000` |
| native_tool_calls | `int` | `128` |
| response_bytes | `int` | `1000000` |
| learning_goal_timeout_seconds | `float` | `1000.0` |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `diagnostics` | `CodexCliTimeout.__init__` | 66 | unannotated here | BoolOp |
| `diagnostic_response_bytes` | `CodexCliProtocolError.__init__` | 88 | unannotated here | Name |
| `failure_category` | `CodexCliProviderError.__init__` | 44 | unannotated here | Name |

## Explicit mutable closure state

- L280 `_run_process.observe` declares nonlocal `offset`, `event_count`, `conversation_id`, `turn_completed`, `turn_failed`.
