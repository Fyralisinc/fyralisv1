# `src/fyralis/providers/conversation_usage.py`

**Owner:** Physical invocation budget. **Scope:** learning_and_direct_collaborator.

Admit a bounded physical call and correlate its reported usage; missing or inconsistent usage remains held rather than inferred from native effects.

Current source: [src/fyralis/providers/conversation_usage.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:1). SHA256 `84400a0720f00e5105d51e1c1dc8c940aef95904ae7fca3e5830b651fe61c7b9`. Whole file 294 lines; 16 selected functions and 4 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L14](../03-removal-register.md#L14); [L18](../03-removal-register.md#L18). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `atomic_contact_minimum`

[Current source L7–9](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:7). **Source-matched prior reconstruction.**

**Input contract:** `atomic_contact_minimum(stage: str, *, goals: bool, correction: bool=False)`.

**Output contract:** `int`. Explicit return shapes: `2 if correction and stage == 'atomic-joint-batch' else 1`.

**Process / meaning:** `atomic_contact_minimum(stage, goals, correction)` returns two contacts only for correction of `atomic-joint-batch`; otherwise one. `stage_contact_minimum` additionally requires two for personal Goal preparation because independent review is mandatory. `goals` is accepted but does not alter these current results. These are feasibility requirements, not reservations.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'scripts': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `10bba35ce8ccb8b19c18c59c5f2e9a22ca890220ee58d2a50a9162d6ed9a53b8`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-atomic-contact-minimum-7).

### `stage_contact_minimum`

[Current source L12–16](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:12). **Source-matched prior reconstruction.**

**Input contract:** `stage_contact_minimum(stage: str, *, goals: bool=False, correction: bool=False)`.

**Output contract:** `int`. Explicit return shapes: `2`; `atomic_contact_minimum(stage, goals=goals, correction=correction)`.

**Process / meaning:** `atomic_contact_minimum(stage, goals, correction)` returns two contacts only for correction of `atomic-joint-batch`; otherwise one. `stage_contact_minimum` additionally requires two for personal Goal preparation because independent review is mandatory. `goals` is accepted but does not alter these current results. These are feasibility requirements, not reservations.

**Direct call expressions:** `atomic_contact_minimum`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 1, 'scripts': 3, 'tests': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e643989b3fdee5e8e511e1afd1cd25bb47da8b6336e89235b1804cd0677e3bc8`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-stage-contact-minimum-12).

### `ConversationAllowanceExceeded.__init__`

[Current source L40–44](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:40). **Source-matched prior reconstruction.**

**Input contract:** `ConversationAllowanceExceeded.__init__(self, message: str, *, error_code: str='conversation_allowance_exhausted')`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `ConversationUsage` carries cumulative physical calls, UTF-8 prompt/schema/MCP/output bytes, reported turn/token totals and per-call coverage counters. Optional token fields start unknown, not zero. `_Invocation` retains one reservation and whether any usage/input report has been seen. `ConversationAllowanceExceeded.__init__` adds the machine-readable hold code.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `97090eec5958a2d3c5130b91f3465b252ebb6b37ab63da8645b319b5d26637af`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationallowanceexceeded-init-40).

### `ConversationBudget.__init__`

[Current source L55–67](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:55). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.__init__(self, *, calls: int, input_bytes: int, input_tokens: int)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `ConversationBudget.__init__` requires positive call/byte/token allowances and creates a lock, pending invocation map, transport-ID binding map and host-only context-work ledger. `_hold` refuses unknown or inconsistent accounting (uncovered historical calls, mismatched in-flight/pending counts, impossible report counts, missing input total), then exhausted call count, prospective measured bytes, or reported-plus-reserved tokens. `_refuse` raises a reason-specific error; unknown usage explicitly requires an accounted handoff. `snapshot` returns a locked dataclass copy. `admission_status` exposes available/held reason, remaining calls and host-only delivered/cumulative context diagnostics; it explicitly labels these bytes as neither backend tokens nor a hard cap. Prior calls and unattributed MCP bytes make that diagnostic incomplete.

**Direct call expressions:** `ConversationUsage`; `Lock`; `ValueError`; `min`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a292aa0bd3a0d99174c472e743faff4e5d7736fb4a8307de94cd059010dcbb57`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-init-55).

### `ConversationBudget._hold`

[Current source L69–96](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:69). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget._hold(self, *, added: int=0, reservation: int=0)`.

**Output contract:** `str | None`. Explicit return shapes: `'conversation_unknown_input_usage'`; `'conversation_call_allowance_exhausted'`; `'conversation_input_bytes_exhausted'`; `'conversation_input_tokens_exhausted'`; `None`.

**Process / meaning:** `ConversationBudget.__init__` requires positive call/byte/token allowances and creates a lock, pending invocation map, transport-ID binding map and host-only context-work ledger. `_hold` refuses unknown or inconsistent accounting (uncovered historical calls, mismatched in-flight/pending counts, impossible report counts, missing input total), then exhausted call count, prospective measured bytes, or reported-plus-reserved tokens. `_refuse` raises a reason-specific error; unknown usage explicitly requires an accounted handoff. `snapshot` returns a locked dataclass copy. `admission_status` exposes available/held reason, remaining calls and host-only delivered/cumulative context diagnostics; it explicitly labels these bytes as neither backend tokens nor a hard cap. Prior calls and unattributed MCP bytes make that diagnostic incomplete.

**Direct call expressions:** `len`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `33846e94b741b01b7c3bd3b10e0fa56e7d3bba997c80b4f57743a7a96e334baf`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-hold-69).

### `ConversationBudget._refuse`

[Current source L98–106](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:98). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget._refuse(self, reason: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `ConversationBudget.__init__` requires positive call/byte/token allowances and creates a lock, pending invocation map, transport-ID binding map and host-only context-work ledger. `_hold` refuses unknown or inconsistent accounting (uncovered historical calls, mismatched in-flight/pending counts, impossible report counts, missing input total), then exhausted call count, prospective measured bytes, or reported-plus-reserved tokens. `_refuse` raises a reason-specific error; unknown usage explicitly requires an accounted handoff. `snapshot` returns a locked dataclass copy. `admission_status` exposes available/held reason, remaining calls and host-only delivered/cumulative context diagnostics; it explicitly labels these bytes as neither backend tokens nor a hard cap. Prior calls and unattributed MCP bytes make that diagnostic incomplete.

**Direct call expressions:** `ConversationAllowanceExceeded`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ConversationAllowanceExceeded`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3374d6f98175c28c6d9125ffb4578f77cb983cab4824b68c5fa1e34dbbf0a12d`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-refuse-98).

### `ConversationBudget.snapshot`

[Current source L108–110](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:108). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.snapshot(self)`.

**Output contract:** `dict[str, int | None]`. Explicit return shapes: `asdict(self.usage)`.

**Process / meaning:** `ConversationBudget.__init__` requires positive call/byte/token allowances and creates a lock, pending invocation map, transport-ID binding map and host-only context-work ledger. `_hold` refuses unknown or inconsistent accounting (uncovered historical calls, mismatched in-flight/pending counts, impossible report counts, missing input total), then exhausted call count, prospective measured bytes, or reported-plus-reserved tokens. `_refuse` raises a reason-specific error; unknown usage explicitly requires an accounted handoff. `snapshot` returns a locked dataclass copy. `admission_status` exposes available/held reason, remaining calls and host-only delivered/cumulative context diagnostics; it explicitly labels these bytes as neither backend tokens nor a hard cap. Prior calls and unattributed MCP bytes make that diagnostic incomplete.

**Direct call expressions:** `asdict`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 321 repository call-name candidates; roots `{'src': 4, 'scripts': 97, 'tests': 214, 'demo': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `da27b6824bc9629957ab887c813c93e1fd5cc0a4924385a651bee02773a1dbeb`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-snapshot-108).

### `ConversationBudget.admission_status`

[Current source L112–137](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:112). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.admission_status(self)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'dispatch': 'held' if reason else 'available', 'reason': reason, 'remaining_calls': max(0, self._calls - self.usage.physical_calls), 'token_enforcement': 'reported usage and reservations before dispatch; backend in-flight inference is not observable or hard-capped', 'native_context_work': {'scope': 'current_host_only', 'prior_calls_unmeasured': max(0, self.usage.physical_calls - len(self._context`.

**Process / meaning:** `ConversationBudget.__init__` requires positive call/byte/token allowances and creates a lock, pending invocation map, transport-ID binding map and host-only context-work ledger. `_hold` refuses unknown or inconsistent accounting (uncovered historical calls, mismatched in-flight/pending counts, impossible report counts, missing input total), then exhausted call count, prospective measured bytes, or reported-plus-reserved tokens. `_refuse` raises a reason-specific error; unknown usage explicitly requires an accounted handoff. `snapshot` returns a locked dataclass copy. `admission_status` exposes available/held reason, remaining calls and host-only delivered/cumulative context diagnostics; it explicitly labels these bytes as neither backend tokens nor a hard cap. Prior calls and unattributed MCP bytes make that diagnostic incomplete.

**Direct call expressions:** `len`; `max`; `self._contexts.values`; `self._hold`; `sum`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 14 repository call-name candidates; roots `{'scripts': 3, 'tests': 11}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d614019be1a39b431b922f96c0b10c2ddb7ebd44a19cafd453350616f789b965`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-admission-status-112).

### `ConversationBudget.require_calls`

[Current source L139–151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:139). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.require_calls(self, minimum: int, stage: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `require_calls` checks current holds and minimum remaining contacts without charging/resetting/reserving. `begin_call` rejects noninteger/negative token reservations, checks prospective prompt UTF-8 plus schema bytes, then atomically charges an ordinal, reservation and in-flight entry and starts its context-work total. `_finish` removes only that pending ordinal, decrements in-flight and marks unknown input if unreported; `finish_call` locks this idempotent settlement. Reservations are released on a valid input report, not merely on process exit. `check_observed_input_bytes` stops further local work if already observed bytes or reported tokens exceed allowance; the packet/inference that caused excess has already happened.

**Direct call expressions:** `ConversationAllowanceExceeded`; `self._hold`; `self._refuse`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ConversationAllowanceExceeded`.

**Connections:** 10 repository call-name candidates; roots `{'scripts': 3, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `caba8e945e47dd1266fc0bba9d66dd47aa758fbca170575387c8f631aabfcab2`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-require-calls-139).

### `ConversationBudget.begin_call`

[Current source L153–170](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:153). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.begin_call(self, prompt: str, schema: bytes, *, input_token_reservation: int=0)`.

**Output contract:** `int`. Explicit return shapes: `usage.physical_calls`.

**Process / meaning:** `require_calls` checks current holds and minimum remaining contacts without charging/resetting/reserving. `begin_call` rejects noninteger/negative token reservations, checks prospective prompt UTF-8 plus schema bytes, then atomically charges an ordinal, reservation and in-flight entry and starts its context-work total. `_finish` removes only that pending ordinal, decrements in-flight and marks unknown input if unreported; `finish_call` locks this idempotent settlement. Reservations are released on a valid input report, not merely on process exit. `check_observed_input_bytes` stops further local work if already observed bytes or reported tokens exceed allowance; the packet/inference that caused excess has already happened.

**Direct call expressions:** `ValueError`; `_Invocation`; `len`; `prompt.encode`; `self._hold`; `self._refuse`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 73 repository call-name candidates; roots `{'scripts': 20, 'tests': 53}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `00da6668e9d1ce9cd9a4885cee2479b7337d76877f5a349a85c841b9c48d155c`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-begin-call-153).

### `ConversationBudget._finish`

[Current source L172–177](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:172). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget._finish(self, ordinal: int)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `require_calls` checks current holds and minimum remaining contacts without charging/resetting/reserving. `begin_call` rejects noninteger/negative token reservations, checks prospective prompt UTF-8 plus schema bytes, then atomically charges an ordinal, reservation and in-flight entry and starts its context-work total. `_finish` removes only that pending ordinal, decrements in-flight and marks unknown input if unreported; `finish_call` locks this idempotent settlement. Reservations are released on a valid input report, not merely on process exit. `check_observed_input_bytes` stops further local work if already observed bytes or reported tokens exceed allowance; the packet/inference that caused excess has already happened.

**Direct call expressions:** `self._pending.pop`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0268050a66790ee2290ff1e89119e384e682e837000e8af56a968de2bc4fc27b`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-finish-172).

### `ConversationBudget.finish_call`

[Current source L179–182](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:179). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.finish_call(self, ordinal: int)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `require_calls` checks current holds and minimum remaining contacts without charging/resetting/reserving. `begin_call` rejects noninteger/negative token reservations, checks prospective prompt UTF-8 plus schema bytes, then atomically charges an ordinal, reservation and in-flight entry and starts its context-work total. `_finish` removes only that pending ordinal, decrements in-flight and marks unknown input if unreported; `finish_call` locks this idempotent settlement. Reservations are released on a valid input report, not merely on process exit. `check_observed_input_bytes` stops further local work if already observed bytes or reported tokens exceed allowance; the packet/inference that caused excess has already happened.

**Direct call expressions:** `self._finish`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 20 repository call-name candidates; roots `{'scripts': 3, 'tests': 17}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a1c9a1db92ef931b22dcd0787f853b21c31933c941807db6ca180dc1f57ee968`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-finish-call-179).

### `ConversationBudget.check_observed_input_bytes`

[Current source L184–208](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:184). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.check_observed_input_bytes(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `require_calls` checks current holds and minimum remaining contacts without charging/resetting/reserving. `begin_call` rejects noninteger/negative token reservations, checks prospective prompt UTF-8 plus schema bytes, then atomically charges an ordinal, reservation and in-flight entry and starts its context-work total. `_finish` removes only that pending ordinal, decrements in-flight and marks unknown input if unreported; `finish_call` locks this idempotent settlement. Reservations are released on a valid input report, not merely on process exit. `check_observed_input_bytes` stops further local work if already observed bytes or reported tokens exceed allowance; the packet/inference that caused excess has already happened.

**Direct call expressions:** `ConversationAllowanceExceeded`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ConversationAllowanceExceeded`.

**Connections:** 5 repository call-name candidates; roots `{'scripts': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0e1f6562d28ed1eaf0ff1fe79b33f6500af3fa9049a5b424c3ccb1b89bbf2d36`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-check-observed-input-bytes-184).

### `ConversationBudget._ordinal`

[Current source L210–233](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:210). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget._ordinal(self, event: dict[str, object])`.

**Output contract:** `int | None`. Explicit return shapes: `ordinal`; `None`; `self._transport_ordinals[call_id]`; `ordinal`; `None`; `next(iter(self._pending))`; `None`.

**Process / meaning:** `_ordinal` binds an explicit valid ordinal first, otherwise a known transport call ID; an old sequential transport may bind its ID only at `process_started` with exactly one pending call. A foreign completion or invalid explicit identity cannot settle another call; anonymous historical events work only with one unambiguous pending call. `record_output` counts byte length. `observe` adds valid MCP body bytes, attributes them to that call or the unattributed bucket, and counts current visible context once per completed MCP tool ID. It accepts token totals once per pending call from `turn.completed`/`provider_completed`, only nonnegative exact integers, releases only that call's reservation when input is reported, and settles the matching terminal event. Duplicate, ambiguous or late reports cannot silently erase unknown usage.

**Direct call expressions:** `event.get`; `isinstance`; `iter`; `len`; `next`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c9f3e37370b7369faa8543676eb121ddd25a49ef4fef0bbc7898fd3b34c2172f`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-ordinal-210).

### `ConversationBudget.record_output`

[Current source L235–237](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:235). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.record_output(self, value: bytes)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_ordinal` binds an explicit valid ordinal first, otherwise a known transport call ID; an old sequential transport may bind its ID only at `process_started` with exactly one pending call. A foreign completion or invalid explicit identity cannot settle another call; anonymous historical events work only with one unambiguous pending call. `record_output` counts byte length. `observe` adds valid MCP body bytes, attributes them to that call or the unattributed bucket, and counts current visible context once per completed MCP tool ID. It accepts token totals once per pending call from `turn.completed`/`provider_completed`, only nonnegative exact integers, releases only that call's reservation when input is reported, and settles the matching terminal event. Duplicate, ambiguous or late reports cannot silently erase unknown usage.

**Direct call expressions:** `len`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 22 repository call-name candidates; roots `{'scripts': 20, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3139abd851c9713e878697e4a32da9f96ce8b6b31afeed1109e201083547c9b7`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-record-output-235).

### `ConversationBudget.observe`

[Current source L239–294](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:239). **Source-matched prior reconstruction.**

**Input contract:** `ConversationBudget.observe(self, event: dict[str, object])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** `_ordinal` binds an explicit valid ordinal first, otherwise a known transport call ID; an old sequential transport may bind its ID only at `process_started` with exactly one pending call. A foreign completion or invalid explicit identity cannot settle another call; anonymous historical events work only with one unambiguous pending call. `record_output` counts byte length. `observe` adds valid MCP body bytes, attributes them to that call or the unattributed bucket, and counts current visible context once per completed MCP tool ID. It accepts token totals once per pending call from `turn.completed`/`provider_completed`, only nonnegative exact integers, releases only that call's reservation when input is reported, and settles the matching terminal event. Duplicate, ambiguous or late reports cannot silently erase unknown usage.

**Direct call expressions:** `event.get`; `getattr`; `isinstance`; `reported.get`; `self._completed_tool_ids.add`; `self._finish`; `self._ordinal`; `self._pending.get`; `setattr`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 90 repository call-name candidates; roots `{'src': 10, 'scripts': 23, 'tests': 57}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `619ee633d59abe20b9a59a9b289bd7002d33364b8be3c0cc953d30266fa53688`. [Prior detailed dossier](../../../system-reconstruction/semantic/11-provider-physical.md#call-conversation-usage-conversationbudget-observe-239).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `ConversationUsage`

[Source L20–34](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:20); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| physical_calls | `int` | `0` |
| prompt_bytes | `int` | `0` |
| response_schema_bytes | `int` | `0` |
| mcp_response_bytes | `int` | `0` |
| output_bytes | `int` | `0` |
| reported_turns | `int` | `0` |
| input_tokens | `int &#124; None` | `None` |
| cached_input_tokens | `int &#124; None` | `None` |
| output_tokens | `int &#124; None` | `None` |
| reasoning_output_tokens | `int &#124; None` | `None` |
| reserved_input_tokens | `int` | `0` |
| reported_input_calls | `int` | `0` |
| in_flight_calls | `int` | `0` |
| unknown_input_calls | `int` | `0` |

### `ConversationAllowanceExceeded`

[Source L37–44](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:37); bases: `RuntimeError`.

An invocation allowance refused dispatch before any provider contact.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `_Invocation`

[Source L48–51](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:48); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| reservation | `int` | required / no declared default |
| usage_seen | `bool` | `False` |
| input_reported | `bool` | `False` |

### `ConversationBudget`

[Source L54–294](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/conversation_usage.py:54); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `error_code` | `ConversationAllowanceExceeded.__init__` | 44 | unannotated here | Name |
| `usage` | `ConversationBudget.__init__` | 58 | unannotated here | Call |
| `_calls` | `ConversationBudget.__init__` | 59 | unannotated here | Tuple |
| `_bytes` | `ConversationBudget.__init__` | 59 | unannotated here | Tuple |
| `_tokens` | `ConversationBudget.__init__` | 59 | unannotated here | Tuple |
| `_lock` | `ConversationBudget.__init__` | 60 | unannotated here | Call |
| `_pending` | `ConversationBudget.__init__` | 61 | dict[int, _Invocation] | Dict |
| `_transport_ordinals` | `ConversationBudget.__init__` | 62 | dict[str, int] | Dict |
| `_contexts` | `ConversationBudget.__init__` | 64 | dict[int, int] | Dict |
| `_context_work` | `ConversationBudget.__init__` | 65 | unannotated here | Constant |
| `_completed_tool_ids` | `ConversationBudget.__init__` | 66 | set[tuple[int, str]] | Call |
| `_unattributed_context_bytes` | `ConversationBudget.__init__` | 67 | unannotated here | Constant |
| `_pending` | `ConversationBudget.begin_call` | 167 | unannotated here | Call |
| `_contexts` | `ConversationBudget.begin_call` | 168 | unannotated here | Name |
| `_context_work` | `ConversationBudget.begin_call` | 169 | unannotated here | Name |
| `usage` | `ConversationBudget._finish` | 175 | unannotated here | Constant |
| `usage` | `ConversationBudget.record_output` | 237 | unannotated here | Call |
| `usage` | `ConversationBudget._finish` | 177 | unannotated here | Constant |
| `_transport_ordinals` | `ConversationBudget._ordinal` | 226 | unannotated here | Name |
| `usage` | `ConversationBudget.observe` | 272 | unannotated here | Constant |
| `_transport_ordinals` | `ConversationBudget._ordinal` | 216 | unannotated here | Name |
| `usage` | `ConversationBudget.observe` | 245 | unannotated here | Name |
| `_context_work` | `ConversationBudget.observe` | 259 | unannotated here | Subscript |
| `usage` | `ConversationBudget.observe` | 284 | unannotated here | Constant |
| `usage` | `ConversationBudget.observe` | 287 | unannotated here | Attribute |
| `_contexts` | `ConversationBudget.observe` | 248 | unannotated here | Name |
| `_unattributed_context_bytes` | `ConversationBudget.observe` | 250 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
