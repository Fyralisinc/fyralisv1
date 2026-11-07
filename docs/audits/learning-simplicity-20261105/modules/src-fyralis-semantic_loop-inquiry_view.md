# `src/fyralis/semantic_loop/inquiry_view.py`

**Owner:** Inquiry display projection. **Scope:** learning_and_direct_collaborator.

Project inquiry knowledge for reasoning without promoting notes/unknowns into new observations.

Current source: [src/fyralis/semantic_loop/inquiry_view.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_view.py:1). SHA256 `491d9717976ac8dcc1d303c92370b13d91aa1be89050c42f1c411212e5cba42d`. Whole file 42 lines; 1 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L07](../03-removal-register.md#L07); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `current_inquiry`

[Current source L9–32](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_view.py:9). **Source-matched prior reconstruction.**

**Input contract:** `current_inquiry(value: Mapping[str, Any])`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `result`.

**Process / meaning:** - `current_inquiry(mapping)` copies an already-authorized record, moves opening materiality/resolution_need into historical opening, prioritizes terminal closure reason for closed working_state then existing working_state then opening materiality. Open next_needed prioritizes current then opening resolution need; closed next_needed is None. It neither authorizes nor mutates raw canonical/receipt data.

**Direct call expressions:** `dict`; `opening.get`; `result.get`; `result.pop`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `efe14ac4d1a8b21f1c8012660a223205cfee0c4066fd5530414c7516dd8d7446`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_view--current_inquiry).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CurrentInquiry`

[Source L35–42](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_view.py:35); bases: `Contract`.

Derived authorized present meaning; never replaces an as-assessed receipt.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| investigation_id | `str` | required / no declared default |
| status | `Literal['open', 'resolved', 'rejected', 'expired', 'superseded', 'unavailable']` | required / no declared default |
| question | `str &#124; None` | `None` |
| working_state | `str &#124; None` | `None` |
| next_needed | `str &#124; None` | `None` |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
