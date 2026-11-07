# `src/fyralis/semantic_loop/learning_inquiry_repair.py`

**Owner:** Inquiry basis correction. **Scope:** learning_and_direct_collaborator.

Correct missing/invalid observed inquiry basis through the existing bounded repair contract.

Current source: [src/fyralis/semantic_loop/learning_inquiry_repair.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_repair.py:1). SHA256 `eff363ab868abe81e98fc9cf7081b30bfdb45d9ccffed972425f65b99f70e30d`. Whole file 51 lines; 2 selected functions and 1 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L09](../03-removal-register.md#L09); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `prepare_inquiry_basis_repair`

[Current source L18–34](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_repair.py:18). **Source-matched prior reconstruction.**

**Input contract:** `prepare_inquiry_basis_repair(request: LearningHypothesisRequest, raw: bytes)`.

**Output contract:** `LearningInquiryBasisRepair | None`. Explicit return shapes: `None`; `None`; `LearningInquiryBasisRepair(rejected_response_json=raw.decode())`.

**Process / meaning:** Decode raw response only if its structure is valid, no repair already exists, decision is investigation, an assessment exists and no case has observations. Return a frozen original-response repair or None.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `LearningInquiryBasisRepair`; `any`; `raw.decode`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 2, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `1e5026bcd2ce17f56762c1550726da8e9972cc20e95f0c4b8d0c2d17160b7d47`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-inquiry-repair-prepare-inquiry-basis-repair).

### `validate_inquiry_basis_repair`

[Current source L37–39](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_repair.py:37). **Source-matched prior reconstruction.**

**Input contract:** `validate_inquiry_basis_repair(output: LearningHypothesisOutput)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Permit only investigation or no_candidate on the missing-basis correction; reject belief promotion and other decisions. Other unchanged-content restrictions are guidance, not enforced here.

**Direct call expressions:** `ValueError`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 1 repository call-name candidates; roots `{'src': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `48d48abe591b03698f571d64b73fa844789a749543bf51ff4215e0c5b7d0df0a`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-inquiry-repair-validate-inquiry-basis-repair).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningInquiryBasisRepair`

[Source L13–15](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_repair.py:13); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| code | `Literal['inquiry_observed_basis_missing']` | `'inquiry_observed_basis_missing'` |
| rejected_response_json | `str` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
