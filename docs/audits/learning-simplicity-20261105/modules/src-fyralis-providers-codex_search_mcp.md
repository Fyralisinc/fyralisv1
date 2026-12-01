# `src/fyralis/providers/codex_search_mcp.py`

**Owner:** Authenticated tool transport. **Scope:** shared_boundary.

Validate tool requests, dispatch only issued native operations and return bounded material/continuations/feedback; do not independently decide durable research completion.

Current source: [src/fyralis/providers/codex_search_mcp.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1). SHA256 `8c11b689c16817349cff68b6dbdc063215e8e75d00fa3024c89bed31aa260536`. Whole file 3211 lines; 74 selected functions and 2 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L03](../03-removal-register.md#L03); [L07](../03-removal-register.md#L07); [L08](../03-removal-register.md#L08); [L13](../03-removal-register.md#L13). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_ReadContinuations.__init__`

[Current source L82–87](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:82). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.__init__(self)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_ReadContinuations.__init__()` creates the random nonce and empty maps/scopes.

**Direct call expressions:** `secrets.token_hex`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1950d81e194ec7f0df54fbc56073ab4185d7381751338c58896231b439e71981`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-82-87).

### `_ReadContinuations.issue`

[Current source L89–98](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:89). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.issue(self, kind: str, resource: tuple[str, ...], cursor: int | None, *, commit: bool=True)`.

**Output contract:** `str | None`. Explicit return shapes: `None`; `token`.

**Process / meaning:** - `_ReadContinuations.issue(kind,resource,cursor,commit)` returns None at end; otherwise derives read:# from nonce+exact kind/resource/cursor and optionally registers it. Trial sizing can generate choices without issuing them.

**Direct call expressions:** `(self._nonce + repr(identity)).encode`; `hashlib.sha256`; `hashlib.sha256((self._nonce + repr(identity)).encode()).hexdigest`; `repr`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 189 repository call-name candidates; roots `{'src': 60, 'scripts': 2, 'tests': 127}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ce686ae75f16273a5e9bc7eae24ed2509ebdf54bf6d979b1ced0603c34e1285d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-89-98).

### `_ReadContinuations.resolve`

[Current source L100–110](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:100). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.resolve(self, kind: str, resource: tuple[str, ...], choice: str | None)`.

**Output contract:** `int`. Explicit return shapes: `0`; `selected[2]`.

**Process / meaning:** - `_ReadContinuations.resolve(kind,resource,choice)` defaults to first position zero, otherwise requires exact issued kind/resource and returns the host cursor; stale/foreign choices yield restart/copy-issued feedback.

**Direct call expressions:** `ToolError`; `self._choices.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 541 repository call-name candidates; roots `{'src': 48, 'scripts': 325, 'tests': 163, 'fyralis_evaluation': 2, 'demo': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `09bf8dd6447154d6f1ce7f5d336187fe951cd9c643e945fb648f673eecd489c1`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-100-110).

### `_ReadContinuations.query`

[Current source L112–134](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:112). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.query(self, kind: str, scope: str, query: dict[str, Any])`.

**Output contract:** `tuple[dict[str, Any], tuple[str, ...]]`. Explicit return shapes: `({**supplied, 'offset': 0}, resource)`; `({**original, 'offset': cursor}, resource)`.

**Process / meaning:** - `_ReadContinuations.query(kind,scope,query)` binds a first query's sorted JSON and scope at offset0; continuation restores its original query/cursor and forbids changed supplied filters. It accepts continuation-only or the exact original query, never scope drift.

**Direct call expressions:** `ToolError`; `json.dumps`; `json.loads`; `query.get`; `query.items`; `self._choices.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2b833ecde64baa3635c844ba382957fd403ac0dd1359cad38a80ea6721f18f22`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-112-134).

### `_ReadContinuations.page`

[Current source L136–139](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:136). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.page(self, kind: str, resource: tuple[str, ...], view: dict[str, Any], next_field: str)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{**view, 'continuation': self.issue(kind, resource, view.get(next_field))}`.

**Process / meaning:** - `_ReadContinuations.page(kind,resource,view,next_field)` appends an issued continuation for the canonical next cursor.

**Direct call expressions:** `self.issue`; `view.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'src': 13, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e6d7531e972a270d69a56825594d11a9d1da63eec5c3d4147cb029b0bcce767f`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-136-139).

### `_ReadContinuations.material`

[Current source L141–181](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:141). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.material(self, view: dict[str, Any], *, seed_scope: str | None=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `_ReadContinuations.material(view,seed_scope)` deep-copies prepared material (including nested first question), records delivered entry→Object associations, and reissues saved history/source page and continuation choices, including cold-session progress. Only eligible entries can identify a history resource; standalone scope can explicitly be empty.

**Direct call expressions:** `copy.deepcopy`; `isinstance`; `next`; `progress.get`; `result.get`; `row.get`; `rows.append`; `self._entries.get`; `self.issue`; `self.material`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b8273f39aebe02c4476da6f65ec2e374f33b042f90c0f175fb6e0c7d586b5751`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-141-181).

### `_ReadContinuations.pending`

[Current source L183–194](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:183). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.pending(self, view: dict[str, Any], seed: str='')`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `_ReadContinuations.pending(view,seed)` deep-copies pending read descriptions and binds their saved history/source cursor to this session's opaque choices.

**Direct call expressions:** `copy.deepcopy`; `pending.get`; `result.get`; `self.issue`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 44 repository call-name candidates; roots `{'src': 5, 'scripts': 1, 'tests': 38}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `990580a51f0efdf53af1de86b19e2bb295af1090136048a2beca66b20d0f3fc3`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-183-194).

### `_ReadContinuations.goal_resource`

[Current source L196–197](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:196). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.goal_resource(self, source: str)`.

**Output contract:** `tuple[str, ...]`. Explicit return shapes: `(source, self._goal_scopes.get(source, ''))`.

**Process / meaning:** - `_ReadContinuations.goal_resource(source)` pairs source with its latest host read-scope string.

**Direct call expressions:** `self._goal_scopes.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0e416313cd336119d9d8330110f819c86db5185f3561d8e374bdfb0246485ab4`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-196-197).

### `_ReadContinuations.goal_sources`

[Current source L199–228](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:199). **Source-matched prior reconstruction.**

**Input contract:** `_ReadContinuations.goal_sources(self, view: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `_ReadContinuations.goal_sources(view)` deep-copies Goal responses, binds current context-page scope/view and continuation, recursively processes context_update and issues exact source continuations from cards/read_scope. Page pointers remain distinct from delivered facts.

**Direct call expressions:** `card.get`; `copy.deepcopy`; `isinstance`; `result.get`; `self.goal_resource`; `self.goal_sources`; `self.issue`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 5 repository call-name candidates; roots `{'src': 3, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4e3cb8550e06d43bdb5c431531c4af2e2e678d08d3f96c4df37c5b1401a7eff4`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-199-228).

### `_learning_source_unavailable_feedback`

[Current source L267–276](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:267). **Source-matched prior reconstruction.**

**Input contract:** `_learning_source_unavailable_feedback()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `{'status': 'rejected', 'code': 'source_unavailable_in_snapshot', 'reason': 'source_unavailable_in_snapshot: the requested source is unavailable in this authorized snapshot. Use an exact locator from delivered source metadata, search for another available source, or retain the evidence gap in your qualified result.'}`.

**Process / meaning:** - `_learning_source_unavailable_feedback()` emits the shared authorized-snapshot unavailable code with exact-locator/search/retain-gap next actions, without echoing rejected locators.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c3aa0e61eea9808aa62ebe87c5c5871c842c3d12f7b80f674baf3d185ab8862c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-267-276).

### `_learning_argument_issues`

[Current source L279–329](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:279). **Source-matched prior reconstruction.**

**Input contract:** `_learning_argument_issues(errors: list[Any], outer: list[dict[str, Any]])`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `list({json.dumps(x, sort_keys=True): x for x in found}.values())[:16]`.

**Process / meaning:** - `_learning_argument_issues(errors,outer)` converts union/schema errors to ≤16 deduplicated coordinate issues, favoring compatible operation branches and never copying instance values.

**Direct call expressions:** `collect`; `found.extend`; `issue`; `json.dumps`; `list`; `{json.dumps(x, sort_keys=True): x for x in found}.values`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `896f0dd9d90b88538182eb8f34435c7f9c6275dfe30ebd7088ab81a83d7d151f`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-279-329).

### `_learning_argument_issues.issue`

[Current source L287–289](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:287). **Source-matched prior reconstruction.**

**Input contract:** `_learning_argument_issues.issue(path: list[Any], code: str, **details: Any)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'path': pointer, 'code': code, **details}`.

**Process / meaning:** - `_learning_argument_issues.issue(path,code,**details)` escapes JSON-pointer segments and returns safe path/code/declared-constraint details.

**Direct call expressions:** `'/'.join`; `str`; `str(p).replace`; `str(p).replace('~', '~0').replace`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 189 repository call-name candidates; roots `{'src': 60, 'scripts': 2, 'tests': 127}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1dd46a78f32b6be82df4d0c44434a86d0fc43be05f084c12dfbe1780b62e6aae`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-287-289).

### `_learning_argument_issues.collect`

[Current source L291–325](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:291). **Source-matched prior reconstruction.**

**Input contract:** `_learning_argument_issues.collect(error: Any)`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `[issue([*path, 'operation'], 'required', allowed=allowed)]`; `min(candidates, key=len) if candidates else []`; `[issue([*path, key], 'required') for key in error.validator_value if key not in error.instance]`; `[issue([*path, key], 'extra_forbidden') for key in sorted(error.instance) if key not in error.schema.get('properties', {})]`; `[issue(path, str(error.validator), **details)]`.

**Process / meaning:** - `_learning_argument_issues.collect(error)` groups nested union errors by schema branch, prefers a matching operation/non-null object and smallest compatible issue set, expands missing/extra fields, and includes expected type/enum/const only from schema.

**Direct call expressions:** `collect`; `enumerate`; `error.instance.get`; `error.schema.get`; `groups.items`; `groups.setdefault`; `groups.setdefault(child.schema_path[0], []).append`; `groups.values`; `isinstance`; `issue`; `list`; `min`; `o.get`; `o.get('properties', {}).get`; `options[i].get`; `sorted`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 2, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a5331760e20d86aee6d0ab675950c9a6c1c1f8f8d1b54d0399ed3302e6f11cba`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-291-325).

### `_StrictSearchArguments.__init__`

[Current source L387–417](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:387). **Source-matched prior reconstruction.**

**Input contract:** `_StrictSearchArguments.__init__(self, rejected: Callable[[str], None])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_StrictSearchArguments.__init__(rejected)` initializes callback hooks, default32-call budget, optional reserved controls, result labels, async delivery lock and counters; no allowance is enabled automatically.

**Direct call expressions:** `asyncio.Lock`; `frozenset`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b1a510fabc061c638f7ad60a0f08b8d0ed6cf0941e2ad6ba35f4eabe02adbd05`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-387-417).

### `_BearerAuthApp.__init__`

[Current source L701–711](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:701). **Source-matched prior reconstruction.**

**Input contract:** `_BearerAuthApp.__init__(self, app: Callable[..., Awaitable[None]], token: str, rejected: Callable[[str], None], response_bytes: Callable[[int], None])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_BearerAuthApp.__init__(app,token,rejected,response_bytes)` stores exact app/token/callbacks.

**Direct call expressions:** None in this body.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d614c6c59aa11f6ca98b50bf2527749d083c286bd8974b1ab9e2994d2e95f629`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-701-711).

### `_BearerAuthApp.__call__`

[Current source L713–748](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:713). **Source-matched prior reconstruction.**

**Input contract:** `_BearerAuthApp.__call__(self, scope: dict[str, Any], receive: Callable[..., Awaitable[dict[str, Any]]], send: Callable[..., Awaitable[None]])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_BearerAuthApp.__call__(scope,receive,send)` checks HTTP authorization with constant-time digest comparison; failure emits rejection and a 401 JSON body without invoking app. Non-HTTP/later authorized traffic delegates through measured send.

**Direct call expressions:** `expected.encode`; `headers.get`; `hmac.compare_digest`; `key.decode`; `key.decode('latin-1').casefold`; `scope.get`; `self._app`; `self._rejected`; `send`; `supplied.encode`; `value.decode`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1abb612b4b14d25eac51c986903fb7578d5512fa741ba4fb15be7f1539c10667`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-713-748).

### `_BearerAuthApp.__call__.measured_send`

[Current source L743–746](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:743). **Source-matched prior reconstruction.**

**Input contract:** `_BearerAuthApp.__call__.measured_send(message: dict[str, Any])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_BearerAuthApp.__call__.measured_send(message)` forwards first, then reports actual HTTP body byte count, so failed sends are not counted as delivered.

**Direct call expressions:** `len`; `message.get`; `self._response_bytes`; `send`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `167363bc939ef1398738345cff29ed5a8bc925d7c69d5c3d2448176ea3586e0f`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-743-746).

### `CodexSearchMcpServer.__init__`

[Current source L754–1220](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:754). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__(self, execute_search: InlineSearchExecutor | None, *, refresh_context: Callable[[], dict[str, Any]] | None=None, evidence_navigation: EvidenceNavigation | None=None, event_sink: McpEventSink | None=None, tool_result_sink: McpEventSink | None=None, event_context: dict[str, object] | None=None, apply_identity: Callable[[IdentityModelOutput], dict[str, object]] | None=None, lookup_identity: Callable[[tuple[str, ...]], dict[str, object]] | None=None, learning_search: Callable[..., dict[str, object]] | None=None, submit_learning: Callable[[object], dict[str, object]] | None=None, learning_read_history: Callable[..., dict[str, object]] | None=None, learning_read_source: Callable[..., dict[str, object]] | None=None, learning_submission_schema: dict[str, object] | None=None, learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None=None, learning_pass_publication_review: bool=False, goal_reasoning_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None=None, learning_budget_checkpoint: Callable[[str, dict[str, Any]], dict[str, object]] | None=None, discovery_schema: dict[str, object] | None=None, identity_batch_tools: dict[str, Callable[..., dict[str, object]]] | None=None, state_review_tools: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] | None=None, state_review_schema: dict[str, Any] | None=None, lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None=None, lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None=None, goal_lookup_batch_enabled: bool=False, read_document_sections: Callable[[tuple[str, ...]], dict[str, Any]] | None=None, identity_review: IdentityReviewSession | None=None, goal_review: GoalReviewSession | None=None, person_goals: PersonGoalSession | None=None, person_goals_review: bool=False, references: AssimilationHandles | None=None, tool_call_limit: int=_LEARNING_PASS_TOOL_LIMIT)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CodexSearchMcpServer.__init__(...)` validates positive integer limit and mutually exclusive maintenance, identity-batch, standalone-Learning/pass/Search surfaces. It creates secret token/environment name/session ID, execution/event/defect/budget/material state and local MCP server, wires strict contracts/reference maps and optional Learning delivery/admission/checkpoint hooks, then conditionally registers actual tools. Shared batch owns lookup/application; maintenance owns its read-only review surface. Registration does not start a listener or execute callbacks except the optional material-limit configuration read. The callbacks' exact implementations are injected and cannot be determined from this module alone.

**Direct call expressions:** `Event`; `Lock`; `ValueError`; `WithJsonSchema`; `_ContractMcpServer`; `_ReadContinuations`; `_StrictSearchArguments`; `all`; `any`; `bool`; `cast`; `config`; `dict`; `evidence_navigation.selection_schema`; `frozenset`; `int`; `learning_pass_tools.get`; `secrets.token_hex`; `secrets.token_hex(8).upper`; `secrets.token_urlsafe`; `self._material_tools.get`; `self._mcp.tool`; `self._mcp.tool(name='read_evidence', structured_output=True, description='Read issued Evidence with start/full or a passage choice. Batch offered State beliefs, each with up to eight originals and its own opaque continuation. Original source access is rechecked.')`; `self._register_goal_reasoning`; `self._register_goals`; `self._register_identity_batch`; `self._register_identity_lookup`; `self._register_identity_submission`; `self._register_investigations`; `self._register_learning_hypothesis`; `self._register_learning_pass`; `self._register_search`; `self._register_state_review`; `sum`; `type`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `410a0632d8e194576fffcf4cf395d270f3eb17f790ba901432b7823d3fe09d96`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-754-1220).

### `CodexSearchMcpServer.__init__.refresh_state_draft`

[Current source L901–906](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:901). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.refresh_state_draft()`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `state_review_tools['refresh']({})`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.refresh_state_draft()` executes native refresh under lock; host defects abort the session rather than returning a retryable model error.

**Direct call expressions:** `self._abort_host_defect`; `state_review_tools['refresh']`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b79f23d6f059d487551c05022cfd35f5e729cc4034ab6795d6f0450407e6dd26`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-901-906).

### `CodexSearchMcpServer.__init__.search_goal_context`

[Current source L922–926](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:922). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.search_goal_context(goal: str, query: str)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.search_goal_context(goal,query)` delegates GoalReviewSession contextual search under lock and records full optional result receipt.

**Direct call expressions:** `goal_review.search_context`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `af880076c74b8e5b2dc8318b482ea56a05ac0d88446c8151fc16b2bbbbf72122`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-922-926).

### `CodexSearchMcpServer.__init__.read_goal_source`

[Current source L929–941](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:929). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.read_goal_source(source: str, continuation: str | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.read_goal_source(source,continuation)` resolves exact Goal-review source continuation, delegates page read under lock, reissues next choice and records result.

**Direct call expressions:** `goal_review.read_source`; `self._emit_tool_result`; `self._mcp.tool`; `self._read_continuations.goal_resource`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `899c196963e2ae4fe8ab426ac075bec023e5ac7f0b71f1000a4c0918297a9f55`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-929-941).

### `CodexSearchMcpServer.__init__.submit_goal_review`

[Current source L944–954](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:944). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.submit_goal_review(result: Annotated[dict[str, Any], WithJsonSchema(GoalReviewSession.submission_schema())])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `receipt`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.submit_goal_review(result)` uses the session's exact submission schema and delegates read-only review nomination/submission; emits diagnostic arguments and receipt. Review source calls reserve two submit/correction controls.

**Direct call expressions:** `GoalReviewSession.submission_schema`; `WithJsonSchema`; `goal_review.submit`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `60bf168349e7092f40ab267b9a88554db93aaf515179a32c0d34de6b75811789`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-944-954).

### `CodexSearchMcpServer.__init__.read_person_goal`

[Current source L967–971](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:967). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.read_person_goal(goal: str)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.read_person_goal(goal)` delegates issued personal Goal read and receipt under lock.

**Direct call expressions:** `person_goals.goal`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `29ca7465545f4904036d7a830a0c5eebbec5beda21c0400be5d6f61d56219f6c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-967-971).

### `CodexSearchMcpServer.__init__.read_person_source`

[Current source L974–986](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:974). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.read_person_source(source: str, continuation: str | None=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.read_person_source(source,continuation)` binds person-source page scope, delegates exact source offset and returns opaque continuation.

**Direct call expressions:** `person_goals.source`; `self._emit_tool_result`; `self._mcp.tool`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2300b18e7211233ec6317f5350a53185e450b49dd5e68bcf0c96e14739758c18`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-974-986).

### `CodexSearchMcpServer.__init__.search_person_sources`

[Current source L989–993](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:989). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.search_person_sources(query: str)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.search_person_sources(query)` delegates authorized personal source Search and records result.

**Direct call expressions:** `person_goals.search`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a1321d47100fefa8e61aa59b6ad7a8465def07b050f0562d66f2ce2f9fd7de94`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-989-993).

### `CodexSearchMcpServer.__init__.review_person_goal_coverage`

[Current source L998–1012](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:998). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.review_person_goal_coverage(result: Annotated[dict[str, Any], WithJsonSchema(person_goal_schema(PersonGoalCoverageReview))])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `receipt`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.review_person_goal_coverage(result)` exists only for coverage-review profile and delegates typed PersonGoalCoverageReview to check_coverage.

**Direct call expressions:** `WithJsonSchema`; `person_goal_schema`; `person_goals.check_coverage`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1e49753f0fb446c70c3dfc264eef822b0f767be52a7bed4b581208737611a7a7`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-998-1012).

### `CodexSearchMcpServer.__init__.submit_person_goals`

[Current source L1017–1031](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1017). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.submit_person_goals(result: Annotated[dict[str, Any], WithJsonSchema(person_goal_schema(PersonGoalUnderstanding))])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `receipt`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.submit_person_goals(result)` exists in the alternate personal understanding profile and delegates PersonGoalUnderstanding to submit; it is not interchangeable with coverage review.

**Direct call expressions:** `WithJsonSchema`; `person_goal_schema`; `person_goals.submit`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `96d2af4c3d993ba83858b61fbd8d69c2c5ea7df6eec7b5475c4d3ee314acded9`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1017-1031).

### `CodexSearchMcpServer.__init__.search_identity_evidence`

[Current source L1044–1048](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1044). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.search_identity_evidence(pair: str, query: str)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.search_identity_evidence(pair,query)` delegates identity-review Evidence search for an issued pair under lock.

**Direct call expressions:** `identity_review.search_evidence`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `64c4533a5de3175fa64cd3f671d0d3189203d2d73fd1ee913635b7b727ed7c10`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1044-1048).

### `CodexSearchMcpServer.__init__.read_identity_source`

[Current source L1051–1065](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1051). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.read_identity_source(source: str, continuation: str | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.read_identity_source(source,continuation)` binds identity-source offset/next choice and delegates original read.

**Direct call expressions:** `identity_review.read_source`; `self._emit_tool_result`; `self._mcp.tool`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8218d7ec886481ffc47483fd6f882af55c377b6e93892f8953a9fcfd4acfeaf5`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1051-1065).

### `CodexSearchMcpServer.__init__.submit_identity_review`

[Current source L1068–1082](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1068). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.submit_identity_review(result: Annotated[dict[str, Any], WithJsonSchema(IdentityReviewSession.submission_schema())])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `receipt`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.submit_identity_review(result)` delegates the exact IdentityReviewSession submission contract and records receipt; maintenance review grants no identity writes.

**Direct call expressions:** `IdentityReviewSession.submission_schema`; `WithJsonSchema`; `identity_review.submit`; `self._emit_tool_result`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d458857d85f2e362ea6f6d7f7d1cfc6fb80a2084c52750adae02335abfeab6cd`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1068-1082).

### `CodexSearchMcpServer.__init__.read_evidence`

[Current source L1113–1138](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1113). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.read_evidence(reads: list[dict[str, Any]])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`; `result`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.read_evidence(reads)` delegates navigation.read_selected under lock with the navigation's actual selection schema. Safe ValueError feedback becomes evidence_read_rejected including structured range facts; success records actual reads. Rejected arguments are not copied into diagnostics.

**Direct call expressions:** `evidence_navigation.read_selected`; `getattr`; `self._emit_tool_result`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `70c125fb4c0d2ad467782fd0f9518c0f547b0966518b43a9ce52be3c9b51173c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1113-1138).

### `CodexSearchMcpServer.__init__.document_sections`

[Current source L1164–1186](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1164). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.__init__.document_sections(evidence: Annotated[list[str], Field(min_length=1, max_length=8)])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `read_document_sections(tuple(evidence))`; `{'error': 'document_read_rejected', 'code': getattr(error, 'code', 'document_read_unavailable'), 'path': '/evidence', 'message': 'Document continuation requires currently issued, authorized Evidence in the frozen revision.', 'next_action': 'Use unique issued Evidence handles. If access or the snapshot changed, refresh the run; do not guess section handles.'}`.

**Process / meaning:** - `CodexSearchMcpServer.__init__.document_sections(evidence)` delegates 1..8 issued handles to frozen-revision neighbor reads, aborts host defects and converts native/value failures into fixed currently-authorized-Evidence feedback. It consumes no Search round and cannot prove whole-document completeness.

**Direct call expressions:** `Field`; `getattr`; `read_document_sections`; `self._abort_host_defect`; `self._mcp.tool`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `df0a2bec836db2fb64f0ea732076d3cf290101eb3da7852f1e46a83b3595655c`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1164-1186).

### `CodexSearchMcpServer._material_size`

[Current source L1223–1228](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1223). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._material_size(response: CallToolResult)`.

**Output contract:** `int`. Explicit return shapes: `max((len(json.dumps(response.model_dump(mode='json', by_alias=aliases), ensure_ascii=False)) for aliases in (False, True)))`.

**Process / meaning:** - `CodexSearchMcpServer._material_size(response)` measures the larger of actual MCP alias and decoded serialization sizes, including metadata/notice.

**Direct call expressions:** `json.dumps`; `len`; `max`; `response.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3f132708e55911eaae93b74719f893b042ca4fd7833ee5782bb141da69f49437`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1223-1228).

### `CodexSearchMcpServer._learning_admission`

[Current source L1230–1273](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1230). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._learning_admission(self, params: CallToolRequestParams)`.

**Output contract:** `CallToolResult | None`. Explicit return shapes: `None`; `None`; `None`; `CallToolResult(content=[TextContent(type='text', text='Finish the started material read; see structuredContent')], structured_content={'status': 'rejected', 'code': 'pending_material_read', 'acknowledged': False, 'pending_material': self._pending_material(), 'instruction': 'Complete the issued pages of the started read, or explicitly declare read_coverage mode=bounded with its actual limits. No pu`.

**Process / meaning:** - `CodexSearchMcpServer._learning_admission(params)` applies only to capability publication/result submission. Started source/history/material views with undisclosed body units block effects unless authored or native retained read_coverage explicitly declares bounded mode with actual limits. It returns pending choices and acknowledged:false, never performs publication.

**Direct call expressions:** `CallToolResult`; `TextContent`; `any`; `arguments.get`; `authorize`; `authorize({'seed_id': seed}).get`; `coverage.get`; `isinstance`; `proposed.get`; `self._material_tools.get`; `self._material_views.values`; `self._pending_material`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `463306d8c28e029daa89e1c657ed504132dd6a226714198791149bec00a87038`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1230-1273).

### `CodexSearchMcpServer._pending_material`

[Current source L1275–1290](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1275). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._pending_material(self, *, excluding: str='')`.

**Output contract:** `list[dict[str, Any]]`. Explicit return shapes: `[{'seed_id': v['seed'], 'source_tool': v['tool'], 'continuation': self._read_continuations.issue('material', (v['seed'], scope, str(self._material_limit)), v['position'], commit=False), 'remaining_fields': material_remaining_fields(v['units'], v['position'])} for scope, v in self._material_views.items() if scope != excluding and v['position'] < len(v['units'])]`.

**Process / meaning:** - `CodexSearchMcpServer._pending_material(excluding)` describes unfinished views with seed/source tool, noncommitting next material selector and remaining-field counts; it does not advance or issue trial positions.

**Direct call expressions:** `len`; `material_remaining_fields`; `self._material_views.items`; `self._read_continuations.issue`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 7 repository call-name candidates; roots `{'src': 2, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b952aa9146f138b243c6cca7e63e74a0cbf0a82881d6589873e15b1c066e5410`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1275-1290).

### `CodexSearchMcpServer._material_page`

[Current source L1292–1376](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1292). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._material_page(self, scope: str, offset: int, limit: int, budget: dict[str, float] | None=None, *, replay: bool=True)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `page`; `page`.

**Process / meaning:** - `CodexSearchMcpServer._material_page(scope,offset,limit,budget,replay)` frames one stored authorized producer response as MaterialPage. Ordinary retries of already delivered nonerror pages return reuse guidance and first unfinished continuation; explicit restore redelivers. Fitting preserves whole records and includes full response overhead. Only actually sent page/continuation/pending choices are committed, and stored position advances monotonically.

**Direct call expressions:** `fit_material_page`; `frame`; `len`; `max`; `self._material_views.items`; `self._read_continuations.issue`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4639c65fbd4ac1356b8e3caabe5a7ea59d741dd2eb020a57e1492a472294a31e`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1292-1376).

### `CodexSearchMcpServer._material_page.frame`

[Current source L1305–1330](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1305). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._material_page.frame(fields: dict[str, Any], end: int)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `MaterialPage(seed_id=view['seed'], source_tool=view['tool'], source_is_error=response.is_error, fields=fields, page=cast(str, self._read_continuations.issue('material', resource, offset, commit=False)), continuation=self._read_continuations.issue('material', (view['seed'], scope, str(self._material_limit)), end if end < len(view['units']) else None, commit=False), complete=end == len(view['units']`.

**Process / meaning:** - `CodexSearchMcpServer._material_page.frame(fields,end)` constructs typed page metadata with original tool/error flag, seed, page/continuation, completion/remaining fields and current budget; generated trial choices are not yet issued. - `CodexSearchMcpServer._material_page` measurement lambda constructs the actual nonerror MCP page envelope with the standard notice and measures both aliases, so metadata cannot escape the delivery limit.

**Direct call expressions:** `MaterialPage`; `MaterialPage(seed_id=view['seed'], source_tool=view['tool'], source_is_error=response.is_error, fields=fields, page=cast(str, self._read_continuations.issue('material', resource, offset, commit=False)), continuation=self._read_continuations.issue('material', (view['seed'], scope, str(self._material_limit)), end if end < len(view['units']) else None, commit=False), complete=end == len(view['units']), remaining_fields=material_remaining_fields(view['units'], end), pending_material=tuple(self._pending_material(excluding=scope)), session_time_budget=budget).model_dump`; `cast`; `len`; `material_remaining_fields`; `self._pending_material`; `self._read_continuations.issue`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 88 repository call-name candidates; roots `{'src': 3, 'tests': 85}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `65e44dbf6c5895255030b3e942ddea2792f8e8558e46a1308f0d79b8e8889c58`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1305-1330).

### `CodexSearchMcpServer._read_material_page`

[Current source L1378–1409](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1378). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._read_material_page(self, seed_id: str, choice: str, *, restore: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `checked`; `self._material_page(resource[1], offset, int(resource[2]), cast(dict[str, float] | None, checked.get('session_time_budget')), replay=restore)`.

**Process / meaning:** - `CodexSearchMcpServer._read_material_page(seed_id,choice,restore)` requires an issued material choice for that seed and retained view, invokes native _material_authorize with exact binding, returns budget pause as-is, rejects changed snapshot binding and replays/suppresses page according to explicit restore. Saved bytes never substitute for fresh permission.

**Direct call expressions:** `SemanticHostDefect`; `ToolError`; `authorize`; `cast`; `checked.get`; `int`; `self._material_page`; `self._material_tools.get`; `self._material_views.get`; `self._read_continuations._choices.get`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticHostDefect`, `ToolError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `46bc0078d8527a3a30f6861da9730a2aee98408213928d601785cf394342af8a`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1378-1409).

### `CodexSearchMcpServer._finalize_learning_response`

[Current source L1411–1504](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1411). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._finalize_learning_response(self, response: CallToolResult, tool: str, *, seed_id: str | None=None, limit: int | None=None)`.

**Output contract:** `CallToolResult`. Explicit return shapes: `response`; `response`; `response`; `response.model_copy(update={'structured_content': page, 'content': [TextContent(type='text', text='Learning material page; see structuredContent')]})`.

**Process / meaning:** - `CodexSearchMcpServer._finalize_learning_response(response,tool,seed_id,limit)` leaves fitting responses intact; oversized unstructured/control/page output is a host defect. Oversized ordinary structured output requires native seed+authorization owner, hashes exact binding/semantic packet/tool/error into a view, partitions complete units and emits its first page. Reissuing a producer view restarts delivery; page retry does not. Failed page construction removes a new view or restores prior position. This is delivery rollback, not rollback of a callback's durable effects.

**Direct call expressions:** `SemanticHostDefect`; `TextContent`; `authorize`; `hashlib.sha256`; `hashlib.sha256(json.dumps([seed, tool, binding, semantic, response.is_error], sort_keys=True, ensure_ascii=False).encode()).hexdigest`; `isinstance`; `json.dumps`; `json.dumps([seed, tool, binding, semantic, response.is_error], sort_keys=True, ensure_ascii=False).encode`; `material_page_units`; `packet.get`; `packet.items`; `response.model_copy`; `self._abort_host_defect`; `self._material_page`; `self._material_size`; `self._material_tools.get`; `self._material_views.pop`; `self._material_views.setdefault`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 1, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `71e2b2e42d2db69f6f91450a68c275497d2afa1292c104025c8c465a48022992`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1411-1504).

### `CodexSearchMcpServer.learning_initial_view`

[Current source L1506–1517](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1506). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.learning_initial_view(self, packet: dict[str, Any], seed_id: str, limit: int)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result.structured_content or {}`.

**Process / meaning:** - `CodexSearchMcpServer.learning_initial_view(packet,seed_id,limit)` subjects initial discovery to the same lossless boundary before model dispatch and returns structured content.

**Direct call expressions:** `CallToolResult`; `self._finalize_learning_response`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9ac62ef86be87a6bed0535d85de40f73ebbe32ea493fd8f4790cbfc5adedb7fc`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1506-1517).

### `CodexSearchMcpServer._register_investigations`

[Current source L1824–1933](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1824). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_investigations(self, lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None, strict_arguments: _StrictSearchArguments, *, host_owned_page_size: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CodexSearchMcpServer._register_investigations(lookup,strict,host_owned_page_size)` registers optional reuse/activated-selection lookup; current schema omits authored limit, explicit qualification schema retains it.

**Direct call expressions:** `WithJsonSchema`; `self._mcp.tool`; `self._mcp.tool(name='lookup_investigations', structured_output=True, description='Equivalent-inquiry lookup before opening a new one. Use question and resolution_need, with optional focus_objects. ' + ('The host supplies the configured page size. ' if host_owned_page_size else 'LEGACY_QUALIFICATION_ONLY callers may supply limit. ') + 'Continue or retry with query={continuation:<issued choice>}; scope is restored. Stable IDs authorize reuse only. During batch assimilation, select an existing inquiry for updating with select_investigation_id, evidence_handles (issued trigger Evidence) and reason. Read the returned context and use its exact update handle; selection itself does not publish a decision. Other contexts remain reuse-only.')`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7b6a269bd9443dca0f23e63a00938aa0c264c1b4a0602ecf0fb23f9169c1182e`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1824-1933).

### `CodexSearchMcpServer._register_investigations.lookup_investigations_tool`

[Current source L1834–1897](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:1834). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_investigations.lookup_investigations_tool(query: Annotated[dict[str, Any], WithJsonSchema({'type': 'object', 'additionalProperties': False, 'properties': {'seed_id': {'type': 'string'}, 'question': {'type': 'string'}, 'resolution_need': {'type': 'string'}, 'focus_objects': {'type': 'array', 'items': {'type': 'string'}}, 'limit': {'type': 'integer', 'minimum': 1}, 'continuation': {'type': ['string', 'null']}, 'select_investigation_id': {'type': 'string'}, 'evidence_handles': {'type': 'array', 'items': {'type': 'string'}}, 'reason': {'type': 'string'}}})])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer._register_investigations.lookup_investigations_tool(query)` distinguishes selecting an existing inquiry (no continuation) from paged equivalent-inquiry lookup with restored original scope. Learning pages require an issued seed; canonical next offsets become choices and result retains seed owner. Safe errors return actual-ID/issued-handle feedback. Stable IDs authorize reuse only; native selection returns a separate activated update handle.

**Direct call expressions:** `ToolError`; `ValueError`; `WithJsonSchema`; `canonical.get`; `copy.deepcopy`; `lookup_investigations`; `query.get`; `self._abort_host_defect`; `self._emit_tool_result`; `self._read_continuations.page`; `self._read_continuations.query`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`, `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `675796aebaa418277e158e9fd2cc9ff75b632800945c0c733f10762760d9c3b4`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-1834-1897).

### `CodexSearchMcpServer._register_learning_hypothesis`

[Current source L2010–2183](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2010). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis(self, learning_search: Callable[..., dict[str, object]] | None, submit_learning: Callable[[object], dict[str, object]] | None, strict_arguments: _StrictSearchArguments, submission_schema: dict[str, object] | None=None, read_history: Callable[..., dict[str, object]] | None=None, read_source: Callable[..., dict[str, object]] | None=None)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis(search,submit,strict,schema,read_history,read_source)` registers standalone Learning Search/submission and optional exact reads; this profile is separate from a shared Learning pass.

**Direct call expressions:** `WithJsonSchema`; `learning_hypothesis_schema`; `self._mcp.tool`; `self._mcp.tool(name='submit_learning_result', structured_output=True, description='Submit the final Learning assessment to trusted code. Returns acceptance or a precise rejection. Submission may publish a learned belief or Investigation when connected to a writer.')`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0c64fa9c53246d70e9343efc1580a3169cc5fa62cff13dd7ffa5ca4fa8dff68d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2010-2183).

### `CodexSearchMcpServer._register_learning_hypothesis.learning_call`

[Current source L2021–2059](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2021). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.learning_call(name: str, action: Callable[[], dict[str, object]])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.learning_call(name,action)` serializes one callback, records ordinal/timing/digest/result and reissues pending read choices. Host defects abort; source-unavailable is recognized only for Search/source read and becomes ToolError after safe receipt; ValueError becomes rejected reason.

**Direct call expressions:** `ToolError`; `_digest`; `_learning_source_unavailable_feedback`; `action`; `round`; `self._abort_host_defect`; `self._emit`; `self._emit_tool_result`; `self._read_continuations.pending`; `str`; `time.monotonic`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `338dca0a5e10eb174d93020a9dbfe8a84a9972e75b0d00c63ca13637a0b49f8d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2021-2059).

### `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission`

[Current source L2061–2069](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2061). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission(envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `learning_call('submit_learning_result', action)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission(envelope,issues,schema)` routes malformed envelope through the same native submit owner so its correction budget/history remain authoritative.

**Direct call expressions:** `learning_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `b0390b4b866776669a4612c62fb2b3ac2992da89778946e7c513421680644cdf`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2061-2069).

### `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission.action`

[Current source L2064–2068](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2064). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission.action()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.invalid_standalone_submission.action()` submits raw envelope and augments only submission_format_invalid feedback with safe schema coordinates.

**Direct call expressions:** `result.get`; `submit_learning`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4404277683124120f00dad4083dc0a537af8d2984f4b9c58bb1b442e888eec3e`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2064-2068).

### `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history`

[Current source L2074–2098](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2074). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history(entry_version_id: str, continuation: str | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `learning_call('read_learning_history', action)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history(entry_version_id,continuation)` invokes its nested action through learning_call; current access/read work remains the native reader's responsibility.

**Direct call expressions:** `learning_call`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8a1c114fadc2c9d84a1a48fb4350c381496afaceb5ec1c317f98460586b8f00d`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2074-2098).

### `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history.action`

[Current source L2080–2097](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2080). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history.action()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `self._read_continuations.page('history', ('', entry_version_id), MaterialHistoryRead.model_validate_json(json.dumps(value)).model_dump(mode='json'), 'next_after_sequence')`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.read_learning_history.action()` resolves empty-standalone-scope history cursor, delegates read, validates MaterialHistoryRead and issues next sequence; invalid emitted host view raises SemanticHostDefect.

**Direct call expressions:** `MaterialHistoryRead.model_validate_json`; `MaterialHistoryRead.model_validate_json(json.dumps(value)).model_dump`; `SemanticHostDefect`; `json.dumps`; `read_history`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticHostDefect`.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3a6914d9f8e3fb38c661111292bfb3ee913b8e06fb60e61b3b5b5555e4037f95`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2080-2097).

### `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source`

[Current source L2102–2126](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2102). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source(source_locator: Annotated[str, Field(min_length=1, max_length=1000)], continuation: str | None=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `learning_call('read_learning_source', action)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source(source_locator,continuation)` invokes exact source read through the same owner, with nonempty locator≤1000.

**Direct call expressions:** `Field`; `learning_call`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `207cb9e18a27febf11ac95daed8fae039a30c4b0bac0a70b392b0aed5bc2e199`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2102-2126).

### `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source.action`

[Current source L2108–2125](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2108). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source.action()`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `self._read_continuations.page('source', ('', source_locator), SourceReadPage.model_validate_json(json.dumps(value)).model_dump(mode='json'), 'next_offset')`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.read_learning_source.action()` resolves source cursor, delegates exact offset read, validates SourceReadPage and issues next offset; malformed host output is fatal host defect.

**Direct call expressions:** `SemanticHostDefect`; `SourceReadPage.model_validate_json`; `SourceReadPage.model_validate_json(json.dumps(value)).model_dump`; `json.dumps`; `read_source`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `SemanticHostDefect`.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `383d0dfdaf92597d03b8dbef85ada4154b5789a514515d1fb4a90a10f4e6b2f9`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2108-2125).

### `CodexSearchMcpServer._register_learning_hypothesis.search_state_history`

[Current source L2143–2165](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2143). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.search_state_history(questions: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...], Field(min_length=1, max_length=3)], rationale: str | None=None, source_reads: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...], Field(max_length=3)]=(), expand: bool=False)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `learning_call('search_state_history', lambda: learning_search(questions, **kwargs))`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.search_state_history(questions,rationale,source_reads,expand)` accepts1..3 questions and≤3 exact source scopes. It forwards rationale/source reads only when supplied and expansion only when explicitly true, through learning_call; natural language cannot widen a supplied comment locator. - `CodexSearchMcpServer._register_learning_hypothesis.search_state_history` lambda invokes the captured native Search with those exact kwargs; it is deferred until under the common execution/receipt owner.

**Direct call expressions:** `Field`; `kwargs.update`; `learning_call`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3bf2be257ed4815bdeda09375eedc1586b89d63990faa769a253c2f45c993ff1`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2143-2165).

### `CodexSearchMcpServer._register_learning_hypothesis.submit_learning_result`

[Current source L2167–2170](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2167). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_hypothesis.submit_learning_result(result: Any)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `learning_call('submit_learning_result', lambda: submit_learning({'result': result}))`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_hypothesis.submit_learning_result(result)` submits only the canonical `{result:...}` envelope through learning_call using issued hypothesis/submission schema. - `CodexSearchMcpServer._register_learning_hypothesis.submit_learning_result` lambda constructs that one envelope for the native submit callback; it does not call another transport.

**Direct call expressions:** `learning_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9bb34cd37ff7adb7ad98bf3235a3ba4f4ea91aa5ead9a388fdaeabd56dda6660`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2167-2170).

### `CodexSearchMcpServer._register_learning_pass`

[Current source L2352–2964](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2352). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass(self, learning_pass_tools: dict[str, Callable[[dict[str, Any]], dict[str, object]]] | None, discovery_schema: dict[str, object] | None, strict_arguments: _StrictSearchArguments, publication_review: bool=False)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass(tools,discovery_schema,strict,publication_review)` enables the one finite shared limit and optional durable budget checkpoint, per-question effective contracts and native pass tools. Dynamic return annotations use RootModel to preserve raw union objects on MCP wire; they are not an extra result envelope.

**Direct call expressions:** `Field`; `WithJsonSchema`; `capability_publication_schema`; `cast`; `learning_effect_schema`; `learning_publication_review_schema`; `self._mcp.add_tool`; `self._mcp.tool`; `self._mcp.tool(name='prepare_learning_question', structured_output=True)`; `self._mcp.tool(name='publish_learning_capabilities', structured_output=True)`; `self._mcp.tool(name='read_learning_capabilities', structured_output=True)`; `self._mcp.tool(name='read_learning_material', structured_output=True)`; `self._mcp.tool(name='search_state_history', structured_output=True)`; `self._mcp.tool(name='submit_learning_result', structured_output=True)`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `27367fa4d2876d1e87f1c707aeb20f1f0d37a84b1b77b476a7f32f49908cba38`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2352-2964).

### `CodexSearchMcpServer._register_learning_pass.current_learning_contract`

[Current source L2365–2390](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2365). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.current_learning_contract(name: str, arguments: dict[str, Any], contract: dict[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `contract`; `contract`; `contract`; `effective`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.current_learning_contract(name,arguments,contract)` obtains exact per-seed research/publication schema from native owner before strict admission, inlines it into the argument field and leaves registered legacy/qualification schema only when callback/seed/current schema is absent. Native ValueError becomes ToolError; model cannot select its own phase.

**Direct call expressions:** `ToolError`; `arguments.get`; `callback`; `copy.deepcopy`; `inline_schema`; `isinstance`; `learning_pass_tools.get`; `str`; `{'submit_learning_result': ('learning_submission_schema', 'result'), 'publish_learning_capabilities': ('capability_publication_schema', 'publication')}.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `81a7a71785c8546db7d9155e436096fe2f2452306d0f9c62c67cc4dae7c37596`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2365-2390).

### `CodexSearchMcpServer._register_learning_pass.pass_call`

[Current source L2394–2461](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2394). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.pass_call(name: str, payload: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.pass_call(name,payload)` locks, charges one native call, records exact opt-in arguments, invokes callback and adds native-resolved seed ownership for nonterminal views. Selection restores first prepared-question read choices; pending reads rebind to session. It classifies only expected source-unavailable/value failures; non-JSON host result aborts. Receipts/digests are emitted before returning.

**Direct call expressions:** `(result.get('prepared_question') or {}).get`; `SemanticHostDefect`; `ValueError`; `_digest`; `_learning_source_unavailable_feedback`; `copy.deepcopy`; `datetime.now`; `datetime.now(UTC).isoformat`; `learning_pass_tools[name]`; `payload.get`; `result.get`; `self._abort_host_defect`; `self._emit`; `self._emit_tool_result`; `self._read_continuations.material`; `self._read_continuations.pending`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 9 repository call-name candidates; roots `{'src': 9}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `ca885ecccec8a0b111e842dbebf6812fc6ff0e1d8ff20fb753020be3a2ba3f61`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2394-2461).

### `CodexSearchMcpServer._register_learning_pass.select_learning_questions`

[Current source L2463–2470](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2463). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.select_learning_questions(result: Any)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('select_learning_questions', {'result': result})`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.select_learning_questions(result)` forwards discovered selection; native owner returns seed IDs/first preparation, preserves acknowledged selection on preparation error and avoids preparing repeatedly.

**Direct call expressions:** `pass_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f0d7dc71f09a0a0ae096ae8d33995586b4488ca5c9f74d435ca4ef9ab0780616`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2463-2470).

### `CodexSearchMcpServer._register_learning_pass.invalid_pass_submission`

[Current source L2478–2490](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2478). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.invalid_pass_submission(envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('submit_learning_result', payload)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.invalid_pass_submission(envelope,issues,schema)` passes raw malformed input, safe argument issues and registered/effective schema to native submit, retaining any nonblank fresh explanation so invalid effect does not discard understanding.

**Direct call expressions:** `envelope.get`; `explanation.strip`; `isinstance`; `pass_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `7d48fd883af068c0afad590af927ce4187c10f1ba05613ffbe4f0201dd9c321a`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2478-2490).

### `CodexSearchMcpServer._register_learning_pass.material_call`

[Current source L2494–2498](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2494). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.material_call(name: str, payload: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `result`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.material_call(name,payload)` uses pass_call and raises ToolError for rejected read views; acknowledgements retain native result shapes.

**Direct call expressions:** `ToolError`; `pass_call`; `result.get`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `47c80ca708a467e344f7383ec93538387e85b34789def9c155d5403174509765`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2494-2498).

### `CodexSearchMcpServer._register_learning_pass.phase_control`

[Current source L2500–2512](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2500). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.phase_control(view: dict[str, object])`.

**Output contract:** `LearningPhaseControl | None`. Explicit return shapes: `None`; `None`; `LearningPhaseControl.model_validate_json(json.dumps(view))`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.phase_control(view)` recognizes only durable budget pause or standalone research-reserved control, not a full seed-bearing context. It strictly constructs LearningPhaseControl; invalid host control terminates the session.

**Direct call expressions:** `LearningPhaseControl.model_validate_json`; `SemanticHostDefect`; `json.dumps`; `self._abort_host_defect`; `view.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 6}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `066fd2c658739bafd7800b0ecdff464fc23e799e5f4f3e3c03c3ed25ea31b027`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2500-2512).

### `CodexSearchMcpServer._register_learning_pass.prepare_learning_question`

[Current source L2514–2559](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2514). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.prepare_learning_question(seed_id: str, view: Literal['changes', 'restore']='changes', continuation: str | None=None)`.

**Output contract:** `MaterialContext | PublicationReviewView | MaterialPage | LearningPhaseControl`. Explicit return shapes: `phase_control(page) or MaterialPage.model_validate(page)`; `control`; `validated.model_copy(update={field: tuple(projected[field]) for field in ('history_read_receipts', 'source_read_progress')})`; `validated`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.prepare_learning_question(seed_id,view,continuation)` follows issued material pages with fresh authorization when continuation is given. Otherwise it calls native preparation (restore only when explicit), returns control or typed MaterialContext/PublicationReviewView and projects saved history/source choices. Invalid host preparation is fatal. Restore resends presentation without resetting reads, correction or publications.

**Direct call expressions:** `MaterialPage.model_validate`; `SemanticHostDefect`; `isinstance`; `json.dumps`; `material_call`; `model.model_validate_json`; `phase_control`; `self._abort_host_defect`; `self._read_continuations.material`; `self._read_material_page`; `tuple`; `validated.model_copy`; `validated.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `6163228b735447e5865a52054a2b25554aa0a7333e8badc13a245df6420bda03`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2514-2559).

### `CodexSearchMcpServer._register_learning_pass.material_read`

[Current source L2572–2595](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2572). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.material_read(seed_id: str, entry_version_ids: list[str], bind_support: bool=False)`.

**Output contract:** `MaterialRead | LearningPhaseControl`. Explicit return shapes: `control`; `MaterialRead.model_validate(view)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.material_read(seed_id,entry_version_ids,bind_support)` constructs native read payload, includes compatibility bind_support only when true, returns phase control or validated MaterialRead and aborts malformed host output.

**Direct call expressions:** `MaterialRead.model_validate`; `SemanticHostDefect`; `material_call`; `phase_control`; `self._abort_host_defect`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `37483f5fe9cfd1defb533cfaf2718b737c23c0c4a9cc4724c9035d0b697222c4`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2572-2595).

### `CodexSearchMcpServer._register_learning_pass.read_learning_material`

[Current source L2600–2609](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2600). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.read_learning_material(seed_id: str, entry_version_ids: Annotated[list[str], Field(min_length=1, max_length=6)])`.

**Output contract:** `MaterialRead | LearningPhaseControl`. Explicit return shapes: `material_read(seed_id, entry_version_ids)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.read_learning_material(seed_id,entry_version_ids)` is current1..6 complete-record reader; support is selected later at result/publication with fresh authority.

**Direct call expressions:** `Field`; `material_read`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4ef4230a698a402d9712c455a58fef18a658d28ace6da7b6c1a44d158b1925e7`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2600-2609).

### `CodexSearchMcpServer._register_learning_pass.legacy_read_learning_material`

[Current source L2614–2624](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2614). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.legacy_read_learning_material(seed_id: str, entry_version_ids: Annotated[list[str], Field(min_length=1, max_length=6)], bind_support: bool=False)`.

**Output contract:** `MaterialRead | LearningPhaseControl`. Explicit return shapes: `material_read(seed_id, entry_version_ids, bind_support)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.legacy_read_learning_material(seed_id,entry_version_ids,bind_support)` is explicitly qualification-only optional immediate support binding; current schema-owner callbacks select the current reader instead.

**Direct call expressions:** `Field`; `material_read`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2da7248100262f5b33cb0a6fe17c705042f5dc472580b02f10adc3ef95048d26`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2614-2624).

### `CodexSearchMcpServer._register_learning_pass.read_learning_history`

[Current source L2634–2669](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2634). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.read_learning_history(seed_id: str, entry_version_id: str, continuation: str | None=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `control.model_dump(mode='json')`; `self._read_continuations.page('history', (seed_id, entry_version_id), MaterialHistoryRead.model_validate_json(json.dumps(view)).model_dump(mode='json'), 'next_after_sequence')`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.read_learning_history(seed_id,entry_version_id,continuation)` resolves exact seed/entry history sequence, invokes native reader and validates complete chronological MaterialHistoryRead; every page retry rechecks native access.

**Direct call expressions:** `MaterialHistoryRead.model_validate_json`; `MaterialHistoryRead.model_validate_json(json.dumps(view)).model_dump`; `SemanticHostDefect`; `control.model_dump`; `json.dumps`; `material_call`; `phase_control`; `self._abort_host_defect`; `self._mcp.tool`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `445ab906ff208c3b85c1db3de1fc0ba7d4d3abaf3f8aba619986b20b2fe3e280`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2634-2669).

### `CodexSearchMcpServer._register_learning_pass.read_learning_source`

[Current source L2672–2709](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2672). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.read_learning_source(seed_id: str, source_locator: Annotated[str, Field(min_length=1, max_length=1000)], continuation: str | None=None)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `control.model_dump(mode='json')`; `self._read_continuations.page('source', (seed_id, source_locator), MaterialSourceRead.model_validate_json(json.dumps(view)).model_dump(mode='json'), 'next_offset')`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.read_learning_source(seed_id,source_locator,continuation)` resolves exact seed/source offset, invokes native complete-scope read, validates MaterialSourceRead and issues continuation. Document/issue/comment scope remains exact and cannot expand from prose.

**Direct call expressions:** `Field`; `MaterialSourceRead.model_validate_json`; `MaterialSourceRead.model_validate_json(json.dumps(view)).model_dump`; `SemanticHostDefect`; `control.model_dump`; `json.dumps`; `material_call`; `phase_control`; `self._abort_host_defect`; `self._mcp.tool`; `self._read_continuations.page`; `self._read_continuations.resolve`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `9b4c9d867c5a8a469f537eb71575cade80bb530d6eda34fdceb0bc1aa880e313`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2672-2709).

### `CodexSearchMcpServer._register_learning_pass.pass_search_state_history`

[Current source L2711–2760](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2711). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.pass_search_state_history(seed_id: str, questions: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...], Field(min_length=1, max_length=3)], rationale: str | None=None, source_reads: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...], Field(max_length=3)]=(), expand: bool=False)`.

**Output contract:** `MaterialContext | LearningPhaseControl`. Explicit return shapes: `control`; `validated.model_copy(update={field: tuple(projected[field]) for field in ('history_read_receipts', 'source_read_progress')})`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.pass_search_state_history(seed_id,questions,rationale,source_reads,expand)` forwards explicit scope/breadth to native Search, returns control or strictly validated MaterialContext with rebound saved progress. Malformed emitted Search view is host defect.

**Direct call expressions:** `Field`; `MaterialContext.model_validate_json`; `SemanticHostDefect`; `json.dumps`; `material_call`; `phase_control`; `self._abort_host_defect`; `self._read_continuations.material`; `tuple`; `validated.model_copy`; `validated.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a1be909472e7990a15f36339ffff472d4f75dcf10ca533e2e6a45dae3c276be2`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2711-2760).

### `CodexSearchMcpServer._register_learning_pass.finish_learning_explanation`

[Current source L2770–2785](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2770). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.finish_learning_explanation(seed_id: str, explanation: Annotated[str, Field(min_length=1)])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('finish_learning_explanation', {'seed_id': seed_id, 'explanation': explanation})`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.finish_learning_explanation(seed_id,explanation)` stores one full nonempty research account through native owner and returns small acknowledgement; this optional checkpoint does not itself unlock publication.

**Direct call expressions:** `Field`; `pass_call`; `self._mcp.tool`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d4176fc6bb567613ba5e7a6b32126c45f4bdc72c44c553ad6a2201fbaf76c9ea`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2770-2785).

### `CodexSearchMcpServer._register_learning_pass.pass_submit_learning_result`

[Current source L2787–2801](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2787). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.pass_submit_learning_result(seed_id: str, result: Any, explanation: Annotated[str | None, Field(min_length=1)]=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('submit_learning_result', payload)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.pass_submit_learning_result(seed_id,result,explanation)` forwards compact effect and optionally fresh account; omission retains saved account for correction. Exact phase contract comes from current native owner, or explicit legacy/publication schema profile.

**Direct call expressions:** `Field`; `pass_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `274250e5e1fdf0c3a5b8260f0c55350e67047630f309dea0f1f84a7c158db87b`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2787-2801).

### `CodexSearchMcpServer._register_learning_pass.read_learning_capabilities`

[Current source L2823–2847](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2823). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.read_learning_capabilities(seed_id: str, query: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('read_learning_capabilities', {'seed_id': seed_id, 'query': canonical})`; `self._read_continuations.page('capabilities', resource, view, 'next_offset')`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.read_learning_capabilities(seed_id,query)` distinguishes exact references from catalog query. Exact reads reject catalog continuation; catalog continuations restore saved query/offset. Current schema uses issued C selectors and host page size; qualification uses canonical ID/version and optional limit.

**Direct call expressions:** `ToolError`; `pass_call`; `query.get`; `query.items`; `self._read_continuations.page`; `self._read_continuations.query`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ToolError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `40dc984a4bf25783ee9632a8be0c0aee76656d694eb43f120bbb370421ca3b50`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2823-2847).

### `CodexSearchMcpServer._register_learning_pass.invalid_capability_publication`

[Current source L2911–2928](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2911). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.invalid_capability_publication(envelope: object, issues: list[dict[str, Any]], schema: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('publish_learning_capabilities', payload)`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.invalid_capability_publication(envelope,issues,schema)` sends malformed publication plus raw envelope/schema/coordinates and optional nonblank account to the native bounded correction owner, preserving prior research.

**Direct call expressions:** `envelope.get`; `explanation.strip`; `isinstance`; `pass_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `799d94fbc5f84345ea630047cb304930bf09e2f4ef11ae158b4e816c79878223`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2911-2928).

### `CodexSearchMcpServer._register_learning_pass.publish_learning_capabilities`

[Current source L2934–2957](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2934). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._register_learning_pass.publish_learning_capabilities(seed_id: str, publication: Any, explanation: Annotated[str | None, Field(min_length=1)]=None)`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `pass_call('publish_learning_capabilities', {'seed_id': seed_id, 'publication': publication} | ({'explanation': explanation} if explanation is not None else {}))`.

**Process / meaning:** - `CodexSearchMcpServer._register_learning_pass.publish_learning_capabilities(seed_id,publication,explanation)` forwards one atomic authored capability graph with optional saved account. Native host orders new:/issued-C dependencies and replay identities. Capability publication does not settle the research question; ordinary effect submission remains required.

**Direct call expressions:** `Field`; `pass_call`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d3cdf9477f74e65b6c3678bd9312720ce73d76f74ba127f62ea9c2d115c5d96b`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2934-2957).

### `CodexSearchMcpServer.learning_material_view`

[Current source L2966–2970](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:2966). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.learning_material_view(self, view: dict[str, Any], *, standalone: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `self._read_continuations.material(view, seed_scope='' if standalone else None)`.

**Process / meaning:** - `CodexSearchMcpServer.learning_material_view(view,standalone)` exposes saved authorized preparation progress as this session's read choices, explicitly using empty seed scope only for standalone profile.

**Direct call expressions:** `self._read_continuations.material`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5d8c6f76b99d4d5ca34182cf9e48a87d15f56ed36f595c9001c07ed817493e1e`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-2966-2970).

### `CodexSearchMcpServer.checkpoint_learning_timeout`

[Current source L3042–3046](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:3042). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer.checkpoint_learning_timeout(self, timeout_seconds: float)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CodexSearchMcpServer.checkpoint_learning_timeout(timeout_seconds)` checks host defect, settles/checkpoints provider_deadline through native callback after provider termination and rethrows durable pause/defect for native recovery.

**Direct call expressions:** `self._checkpoint_learning_budget`; `self.raise_if_host_defect`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `59a8c633d2908c8ff6e901777533f1088752e97e00e513fe60aab14c0ad913cc`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-3042-3046).

### `CodexSearchMcpServer._checkpoint_learning_budget`

[Current source L3048–3061](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:3048). **Source-matched prior reconstruction.**

**Input contract:** `CodexSearchMcpServer._checkpoint_learning_budget(self, name: str, payload: dict[str, Any])`.

**Output contract:** `dict[str, object]`. Explicit return shapes: `self._learning_budget_receipt`.

**Process / meaning:** - `CodexSearchMcpServer._checkpoint_learning_budget(name,payload)` acquires execution lock and invokes checkpoint owner once, retaining exact receipt and emitting it; repeated calls return the same receipt rather than repeat effects.

**Direct call expressions:** `self._emit_tool_result`; `self._learning_budget_checkpoint`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4bc41c33fb978dee7f1148fd127dd11696e32addbc14956899f9c9b94f66632b`. [Prior detailed dossier](../../../system-reconstruction/semantic/12-provider-wire-mcp.md#codex_search_mcp-3048-3061).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `_ReadContinuations`

[Source L79–228](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:79); bases: none.

Bind model choices to exact pages; never cache an authorized read result.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `_BearerAuthApp`

[Source L700–748](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/providers/codex_search_mcp.py:700); bases: none.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `_nonce` | `_ReadContinuations.__init__` | 83 | unannotated here | Call |
| `_choices` | `_ReadContinuations.__init__` | 84 | dict[str, tuple[str, tuple[str, ...], int]] | Dict |
| `_entries` | `_ReadContinuations.__init__` | 85 | dict[str, str] | Dict |
| `_goal_scopes` | `_ReadContinuations.__init__` | 86 | dict[str, str] | Dict |
| `_goal_context_scope` | `_ReadContinuations.__init__` | 87 | tuple[str, str] &#124; None | Constant |
| `_rejected` | `_StrictSearchArguments.__init__` | 388 | unannotated here | Name |
| `references` | `_StrictSearchArguments.__init__` | 389 | AssimilationHandles &#124; None | Constant |
| `invalid_learning_submit` | `_StrictSearchArguments.__init__` | 390 | Callable[[object, list[dict[str, Any]], dict[str, Any]], dict[str, object]] &#124; None | Constant |
| `invalid_learning_capability_publish` | `_StrictSearchArguments.__init__` | 393 | Callable[[object, list[dict[str, Any]], dict[str, Any]], dict[str, object]] &#124; None | Constant |
| `pass_budget_enabled` | `_StrictSearchArguments.__init__` | 396 | unannotated here | Constant |
| `tool_contracts` | `_StrictSearchArguments.__init__` | 397 | Callable[[], Awaitable[list[Any]]] &#124; None | Constant |
| `expose_shared_budget` | `_StrictSearchArguments.__init__` | 398 | unannotated here | Constant |
| `pass_calls` | `_StrictSearchArguments.__init__` | 399 | unannotated here | Constant |
| `pass_tool_limit` | `_StrictSearchArguments.__init__` | 400 | unannotated here | Constant |
| `pass_control_tools` | `_StrictSearchArguments.__init__` | 401 | frozenset[str] | Call |
| `pass_control_reserve` | `_StrictSearchArguments.__init__` | 402 | unannotated here | Constant |
| `result_label` | `_StrictSearchArguments.__init__` | 403 | unannotated here | Constant |
| `budget_label` | `_StrictSearchArguments.__init__` | 404 | unannotated here | Constant |
| `checkpoint_budget` | `_StrictSearchArguments.__init__` | 405 | Callable[[str, dict[str, Any]], dict[str, object]] &#124; None | Constant |
| `contract_override` | `_StrictSearchArguments.__init__` | 406 | Callable[[str, dict[str, Any], dict[str, Any]], dict[str, Any]] &#124; None | Constant |
| `refresh_state_draft` | `_StrictSearchArguments.__init__` | 409 | Callable[[], dict[str, Any]] &#124; None | Constant |
| `learning_delivery_boundary` | `_StrictSearchArguments.__init__` | 410 | Callable[[dict[str, Any]], dict[str, Any]] &#124; None | Constant |
| `learning_response` | `_StrictSearchArguments.__init__` | 411 | Callable[[CallToolResult, str], CallToolResult] &#124; None | Constant |
| `learning_admission` | `_StrictSearchArguments.__init__` | 414 | Callable[[CallToolRequestParams], CallToolResult &#124; None] &#124; None | Constant |
| `_delivery_lock` | `_StrictSearchArguments.__init__` | 417 | unannotated here | Call |
| `_response_bytes` | `_BearerAuthApp.__init__` | 708 | unannotated here | Name |
| `_app` | `_BearerAuthApp.__init__` | 709 | unannotated here | Name |
| `_token` | `_BearerAuthApp.__init__` | 710 | unannotated here | Name |
| `_rejected` | `_BearerAuthApp.__init__` | 711 | unannotated here | Name |
| `_tool_call_limit` | `CodexSearchMcpServer.__init__` | 792 | unannotated here | Name |
| `token` | `CodexSearchMcpServer.__init__` | 847 | unannotated here | Call |
| `token_environment_variable` | `CodexSearchMcpServer.__init__` | 848 | unannotated here | JoinedStr |
| `session_id` | `CodexSearchMcpServer.__init__` | 849 | unannotated here | JoinedStr |
| `_read_continuations` | `CodexSearchMcpServer.__init__` | 850 | unannotated here | Call |
| `_navigation` | `CodexSearchMcpServer.__init__` | 851 | unannotated here | Name |
| `_refresh_context` | `CodexSearchMcpServer.__init__` | 852 | unannotated here | Name |
| `_execute_search` | `CodexSearchMcpServer.__init__` | 853 | unannotated here | Name |
| `_event_sink` | `CodexSearchMcpServer.__init__` | 854 | unannotated here | Name |
| `_tool_result_sink` | `CodexSearchMcpServer.__init__` | 855 | unannotated here | Name |
| `_event_context` | `CodexSearchMcpServer.__init__` | 856 | unannotated here | Call |
| `_execution_lock` | `CodexSearchMcpServer.__init__` | 857 | unannotated here | Call |
| `_host_defect` | `CodexSearchMcpServer.__init__` | 858 | SemanticHostDefect &#124; None | Constant |
| `_host_defect_reported` | `CodexSearchMcpServer.__init__` | 859 | unannotated here | Constant |
| `_learning_budget_checkpoint` | `CodexSearchMcpServer.__init__` | 860 | unannotated here | Name |
| `_learning_budget_receipt` | `CodexSearchMcpServer.__init__` | 861 | dict[str, object] &#124; None | Constant |
| `_closed` | `CodexSearchMcpServer.__init__` | 862 | unannotated here | Call |
| `_call_ordinal` | `CodexSearchMcpServer.__init__` | 863 | unannotated here | Constant |
| `_material_views` | `CodexSearchMcpServer.__init__` | 864 | dict[str, dict[str, Any]] | Dict |
| `_material_tools` | `CodexSearchMcpServer.__init__` | 865 | unannotated here | BoolOp |
| `_material_limit` | `CodexSearchMcpServer.__init__` | 867 | unannotated here | IfExp |
| `_socket` | `CodexSearchMcpServer.__init__` | 868 | socket.socket &#124; None | Constant |
| `_server` | `CodexSearchMcpServer.__init__` | 869 | Server &#124; None | Constant |
| `_thread` | `CodexSearchMcpServer.__init__` | 870 | Thread &#124; None | Constant |
| `_mcp` | `CodexSearchMcpServer.__init__` | 873 | unannotated here | Call |
| `_mcp` | `CodexSearchMcpServer.__init__` | 890 | unannotated here | Name |
| `_choices` | `_ReadContinuations.issue` | 97 | unannotated here | Name |
| `_goal_context_scope` | `_ReadContinuations.goal_sources` | 204 | unannotated here | Tuple |
| `_mcp` | `CodexSearchMcpServer.__init__` | 892 | unannotated here | Constant |
| `_material_views` | `CodexSearchMcpServer._finalize_learning_response` | 1484 | unannotated here | Constant |
| `_entries` | `_ReadContinuations.material` | 152 | unannotated here | Subscript |
| `_goal_scopes` | `_ReadContinuations.goal_sources` | 224 | unannotated here | Subscript |
| `_learning_budget_receipt` | `CodexSearchMcpServer._checkpoint_learning_budget` | 3052 | unannotated here | Call |
| `_call_ordinal` | `CodexSearchMcpServer._register_learning_hypothesis.learning_call` | 2025 | unannotated here | Constant |
| `_call_ordinal` | `CodexSearchMcpServer._register_learning_pass.pass_call` | 2396 | unannotated here | Constant |
| `_material_views` | `CodexSearchMcpServer._finalize_learning_response` | 1491 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
