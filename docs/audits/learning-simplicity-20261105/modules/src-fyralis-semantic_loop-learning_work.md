# `src/fyralis/semantic_loop/learning_work.py`

**Owner:** Fair work selection. **Scope:** learning_and_direct_collaborator.

Select bounded oldest maintenance/subject opportunities without starving either kind or silently dropping required work.

Current source: [src/fyralis/semantic_loop/learning_work.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_work.py:1). SHA256 `f056ccce0a32f37a0e373b19ebde1c6e15aad27196180a14d5817d00791b13e5`. Whole file 35 lines; 1 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `select_learning_work`

[Current source L15–35](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_work.py:15). **Source-matched prior reconstruction.**

**Input contract:** `select_learning_work(work: tuple[LearningWork, ...], capacity: int=4)`.

**Output contract:** `tuple[LearningWork, ...]`. Explicit return shapes: `tuple(ordered[:1])`; `tuple(selected)`.

**Process / meaning:** Reject nonpositive capacity or duplicate work keys; sort by (first_sequence,key). Capacity one selects globally oldest; larger capacity reserves one subject slot when available, selects oldest maintenance up to remaining space, then fills with oldest subjects. Return selection only; caller retains the rest.

**Direct call expressions:** `ValueError`; `len`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 8 repository call-name candidates; roots `{'src': 1, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e0b16893bf8d77b6a942166a9bd87259a61d2353ae787c8f23e3857dac3d84d5`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-work-select-learning-work).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningWork`

[Source L8–12](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_work.py:8); bases: none.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `str` | required / no declared default |
| kind | `Literal['maintenance', 'subject']` | required / no declared default |
| first_sequence | `int` | required / no declared default |
| through_sequence | `int` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
