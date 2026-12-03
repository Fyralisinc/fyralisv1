# `src/fyralis/semantic_loop/learning_inquiry_review.py`

**Owner:** Inquiry novelty correction. **Scope:** learning_and_direct_collaborator.

Constrain review/reuse decisions over issued inquiry context without inventing semantic equivalence or evidence.

Current source: [src/fyralis/semantic_loop/learning_inquiry_review.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:1). SHA256 `278534bf6f31657c787699ae687613b2bf6f60b44b0117428c8958be16bf5766`. Whole file 139 lines; 3 selected functions and 2 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L02](../03-removal-register.md#L02); [L09](../03-removal-register.md#L09); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `complete_learning_inquiry_review`

[Current source L20–39](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:20). **Source-matched prior reconstruction.**

**Input contract:** `complete_learning_inquiry_review(context: LearningHypothesisRequest, output: LearningHypothesisOutput)`.

**Output contract:** `LearningHypothesisOutput`. Explicit return shapes: `output`; `output.model_copy(update={'proposal': output.proposal.model_copy(update={'reviewed_investigation_ids': tuple(dict.fromkeys(delivered))})})`.

**Process / meaning:** For an inquiry proposal, replace its reviewed IDs with ordered deduplicated IDs actually delivered through this context or its issued review repair. Other decisions pass through unchanged; final admission intersects current candidates.

**Direct call expressions:** `dict.fromkeys`; `isinstance`; `output.model_copy`; `output.proposal.model_copy`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `45d67821aaa5848a418a4311a741c31c63bf21fac6be4b97de70f3050471f2e3`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-inquiry-review-complete-learning-inquiry-review).

### `apply_publication_review_decision`

[Current source L57–79](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:57). **Source-matched prior reconstruction.**

**Input contract:** `apply_publication_review_decision(repair: LearningInquiryReviewRepair, decision: LearningPublicationReviewDecision)`.

**Output contract:** `LearningHypothesisOutput`. Explicit return shapes: `result`.

**Process / meaning:** Decode immutable original inquiry research, change only novelty reason/reuse identity/host-delivered review IDs, run frozen-content and canonical inquiry review validation, return the effective output.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `ValueError`; `original.model_copy`; `original.proposal.model_copy`; `tuple`; `validate_inquiry_review_repair`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 4, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0dd0daf5e298e59f9c13dff283fc21ca80a22a83b126863c031986667e6fcd81`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-inquiry-review-apply-publication-review-decision).

### `validate_inquiry_review_repair`

[Current source L92–123](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:92). **Source-matched prior reconstruction.**

**Input contract:** `validate_inquiry_review_repair(repair: LearningInquiryReviewRepair, output: LearningHypothesisOutput)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** Restore allowed review-only fields to their original values and require full output equality; then call review_inquiry_opening with exact issued candidates, all delivered IDs, novelty/reuse decision and access compartments.

**Direct call expressions:** `LearningHypothesisOutput.model_validate_json`; `ValueError`; `getattr`; `output.model_copy`; `output.proposal.model_copy`; `review_inquiry_opening`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 8 repository call-name candidates; roots `{'src': 4, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a8d775bd6a673906c77a10290b6f92d1577e85669a79fe960663b1e981d7fb9b`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-inquiry-review-validate-inquiry-review-repair).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningInquiryReviewRepair`

[Source L42–46](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:42); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| code | `Literal['inquiry_review_required']` | `'inquiry_review_required'` |
| rejected_response_json | `str` | required / no declared default |
| candidates | `tuple[InvestigationLookupItem, ...]` | required / no declared default |
| access_compartments | `tuple[str, ...]` | required / no declared default |

### `LearningPublicationReviewDecision`

[Source L49–54](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_inquiry_review.py:49); bases: `Contract`.

The only model-authored delta allowed after research acknowledgement.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| decision | `Literal['review_inquiry_publication']` | required / no declared default |
| novelty_reason | `Annotated[str, Field(min_length=1, max_length=2000)] &#124; None` | required / no declared default |
| reuse_investigation_id | `Annotated[str, Field(min_length=1, max_length=500)] &#124; None` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
