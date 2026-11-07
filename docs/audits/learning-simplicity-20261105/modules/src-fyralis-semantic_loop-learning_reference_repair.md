# `src/fyralis/semantic_loop/learning_reference_repair.py`

**Owner:** Bounded reference correction. **Scope:** learning_and_direct_collaborator.

Keep semantic content frozen while correcting only eligible issued references; an explicit correction is not permission to repeat uncertain effects.

Current source: [src/fyralis/semantic_loop/learning_reference_repair.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:1). SHA256 `b6f845a0c361770baaaf0772d9118399f7a1f20960f972a6aff7c19090bd7196`. Whole file 252 lines; 9 selected functions and 4 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L08](../03-removal-register.md#L08); [L09](../03-removal-register.md#L09). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `_source_quote_replacements`

[Current source L39–58](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:39). **Source-matched prior reconstruction.**

**Input contract:** `_source_quote_replacements(quote: str, statement: str)`.

**Output contract:** `tuple[str, ...]`. Explicit return shapes: `(quote,)`; `()`; `tuple(dict.fromkeys((match.group() for match in re.finditer(pattern, source) if len(match.group()) <= 2000)))`.

**Process / meaning:** Accept an ordinarily resolvable quote unchanged; otherwise require nonempty explicit ellipsis fragments and find ordered exact source spans, allowing only first-character case variation, deduplicated and at most 2,000 characters. No fuzzy semantic rewriting.

**Direct call expressions:** `' '.join`; `''.join`; `any`; `dict.fromkeys`; `first[0].lower`; `first[0].upper`; `len`; `match.group`; `part.strip`; `quote.split`; `re.escape`; `re.finditer`; `re.split`; `resolve_learning_quote`; `statement.split`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `96ec2fd010df3a8188ac083f761e1b31a1616470eaeb88568456752ee6e1790e`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-source-quote-replacements).

### `prepare_reference_repair`

[Current source L61–140](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:61). **Source-matched prior reconstruction.**

**Input contract:** `prepare_reference_repair(request: LearningHypothesisRequest, raw: bytes)`.

**Output contract:** `LearningReferenceRepair | None`. Explicit return shapes: `None`; `None`; `None`; `None`; `None`; `None`; `LearningReferenceRepair(rejected_response_json=raw.decode('utf-8'), issues=tuple(issues))`.

**Process / meaning:** Require parseable assessed unrepaired output. For every observation, offer exact source-supporting version/quote replacements; two-field repair needs a single unambiguous source/span unless unchanged quote supports an ID-only choice. Add issued related/owner/target choices; return None for unsupported quotes, empty alternatives or no issues. Freeze original bytes as decoded JSON text.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `LearningReferenceIssue`; `LearningReferenceRepair`; `_source_quote_replacements`; `candidates.items`; `candidates.values`; `check`; `enumerate`; `issues.append`; `iter`; `len`; `next`; `raw.decode`; `set`; `sorted`; `statements.get`; `statements.items`; `str`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 14 repository call-name candidates; roots `{'src': 2, 'scripts': 2, 'tests': 10}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `07e1ea3c5d105fa9f275951f011dbf106ef856cc3c45ce1c4357decac09d4dae`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-prepare-reference-repair).

### `prepare_reference_repair.check`

[Current source L79–88](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:79). **Source-matched prior reconstruction.**

**Input contract:** `prepare_reference_repair.check(path: str, value: str | None, issued: set[str])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Nested collector: record invalid non-null ID with sorted issued alternatives; if no alternatives exist, mark the entire repair unsafe. Null remains unchanged.

**Direct call expressions:** `LearningReferenceIssue`; `issues.append`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 95 repository call-name candidates; roots `{'src': 19, 'scripts': 1, 'tests': 75}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3926985305bf2ec3de037d1a42f651da3ea46d1af1a590497d4e873ac03252c0`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-prepare-reference-repair-check).

### `_set_reference`

[Current source L143–151](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:143). **Source-matched prior reconstruction.**

**Input contract:** `_set_reference(payload: dict[str, Any], path: str, replacement: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Navigate the host-issued slash path through dict/list indices and assign one replacement; the path is not a general untrusted JSON Patch operation.

**Direct call expressions:** `int`; `isinstance`; `path.strip`; `path.strip('/').split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3afe2c12fd6f995d2942b3c2a94baf8dc09c43fee2f4f57c8001ecc56cd2a9e4`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-set-reference).

### `_get_reference`

[Current source L154–164](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:154). **Source-matched prior reconstruction.**

**Input contract:** `_get_reference(payload: dict[str, Any], path: str)`.

**Output contract:** `Any`. Explicit return shapes: `node`.

**Process / meaning:** Read a dict/list slash path; convert structural/index/key errors into actionable frozen-content feedback rather than accepting an altered response shape.

**Direct call expressions:** `ValueError`; `int`; `isinstance`; `path.strip`; `path.strip('/').split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `91e16a2e381a41ba30f58b6e256a1c9a5cb971a4a2a10d93880dfbeae16cbd7f`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-get-reference).

### `apply_reference_repair`

[Current source L167–184](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:167). **Source-matched prior reconstruction.**

**Input contract:** `apply_reference_repair(repair: LearningReferenceRepair, patch: LearningReferenceRepairOutput)`.

**Output contract:** `LearningHypothesisOutput`. Explicit return shapes: `LearningHypothesisOutput.model_validate_json(json.dumps(payload))`.

**Process / meaning:** Require exactly once each issued invalid path, decode/canonicalize original output, reject replacement outside that path's issued choices, patch only those fields and reconstruct the strict output contract.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `LearningHypothesisOutput.model_validate_json(repair.rejected_response_json).model_dump`; `ValueError`; `_set_reference`; `json.dumps`; `len`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 10 repository call-name candidates; roots `{'src': 2, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2cd405aabcb0906ec5dadec2e7c5e17b9a8682ecb8c0254064f5e987226d0475`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-apply-reference-repair).

### `validate_repair_preserves_content`

[Current source L187–200](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:187). **Source-matched prior reconstruction.**

**Input contract:** `validate_repair_preserves_content(repair: LearningReferenceRepair, output: LearningHypothesisOutput)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Extract replacements from candidate output and reapply them to the frozen original; require full typed equality, thereby rejecting any semantic or unrelated structural delta.

**Direct call expressions:** `LearningReferenceRepairOutput`; `LearningReferenceReplacement`; `ValueError`; `_get_reference`; `apply_reference_repair`; `output.model_dump`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 1, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `4767dbcc174538ebd07561c55cee8b8c0697fae2029ebeb78134ae10ddded800`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-validate-repair-preserves-content).

### `reference_repair_schema`

[Current source L203–227](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:203). **Source-matched prior reconstruction.**

**Input contract:** `reference_repair_schema(repair: LearningReferenceRepair)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `{'type': 'object', 'additionalProperties': False, 'required': ['replacements'], 'properties': {'replacements': {'type': 'array', 'minItems': len(repair.issues), 'maxItems': len(repair.issues), 'items': {'type': 'object', 'additionalProperties': False, 'required': ['path', 'replacement'], 'properties': {'path': {'type': 'string', 'enum': [i.path for i in repair.issues]}, 'replacement': {'type': 'st`.

**Process / meaning:** Build closed object/array schema with exact replacement count, issued path enum and union of issued replacements; per-path membership and uniqueness are enforced by apply_reference_repair.

**Direct call expressions:** `len`; `sorted`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c24d5b9c1ea41750ba6cbe535d1b05c693b020b305a4eecd799e6b0471203f3a`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-reference-repair-schema).

### `unsupported_quote_feedback`

[Current source L230–252](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:230). **Source-matched prior reconstruction.**

**Input contract:** `unsupported_quote_feedback(request: LearningHypothesisRequest, output: LearningHypothesisOutput)`.

**Output contract:** `list[dict[str, str]]`. Explicit return shapes: `[]`; `issues`.

**Process / meaning:** Compare each issued observation quote against its already delivered State body; return path/version/rejected quote/full source statement/reason only for unsupported quotes. No read, repair or source grant occurs.

**Direct call expressions:** `enumerate`; `issues.append`; `resolve_learning_quote`; `statements.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `782bf29ffd139f370139a496f0db8519cc1ac86f4395336995f4c9b8b9e5f0de`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-reference-repair-unsupported-quote-feedback).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningReferenceIssue`

[Source L19–22](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:19); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| path | `str` | required / no declared default |
| rejected_reference | `str` | required / no declared default |
| issued_references | `tuple[str, ...]` | required / no declared default |

### `LearningReferenceRepair`

[Source L25–27](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:25); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| rejected_response_json | `str` | required / no declared default |
| issues | `Annotated[tuple[LearningReferenceIssue, ...], Field(min_length=1)]` | required / no declared default |

### `LearningReferenceReplacement`

[Source L30–32](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:30); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| path | `str` | required / no declared default |
| replacement | `str` | required / no declared default |

### `LearningReferenceRepairOutput`

[Source L35–36](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_reference_repair.py:35); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| replacements | `tuple[LearningReferenceReplacement, ...]` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

- L80 `prepare_reference_repair.check` declares nonlocal `unrepairable`.
