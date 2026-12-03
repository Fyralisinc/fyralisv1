# `src/fyralis/semantic_loop/capability_inquiries.py`

**Owner:** Targeted inquiry domain contract. **Scope:** shared_boundary.

Declare exact capability need, assessment and scoped result identity used by targeted native research.

Current source: [src/fyralis/semantic_loop/capability_inquiries.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:1). SHA256 `de0095d2f74bfb104741874afe9e6da907f8470b3de2243bf58ebd68510b936a`. Whole file 149 lines; 2 selected functions and 4 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L08](../03-removal-register.md#L08); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `CapabilityNeed.assessment_target`

[Current source L25–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:25). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityNeed.assessment_target(self, views: tuple[CapabilityView, ...])`.

**Output contract:** `CapabilityReference`. Explicit return shapes: `CapabilityReference(capability_id=self.capability.capability_id, version=max(versions))`.

**Process / meaning:** - `CapabilityNeed.assessment_target` selects the highest version actually issued for the same ID at or above requested version, rejecting when none was read. Two lambdas omit absent resume/answer provenance.

**Direct call expressions:** `CapabilityReference`; `ValueError`; `max`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 4 repository call-name candidates; roots `{'src': 2, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a11cbc9a1d0c74f5de135cd139ebc1037ec16b6eeb6ab166f434630700451db0`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_inquiries--capabilityneed-assessment_target).

### `validate_capability_need_result`

[Current source L66–149](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:66). **Source-matched prior reconstruction.**

**Input contract:** `validate_capability_need_result(context: 'LearningHypothesisRequest', output: 'LearningHypothesisOutput')`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_capability_need_result` rejects assessment/question when no need was issued. Search outputs may defer assessment. Otherwise assessment is required and must use the same ID's latest exact issued eligible version; retired capability can be only blocked/unknown, supported cannot retain conditions. It collects State entries from initial and Search trajectories and requires exact resolvable quotes for assessment and routing observations. A human question must accompany an investigation and select one missing condition. Current contexts require a routing observation linked to the issued recipient's State-responsibility nomination; historical contexts with question_recipients=None preserve original Person-owner eligibility. Merely owning State is not the current routing rule, and historical responsibility should be reconfirmed by the person.

**Direct call expressions:** `CapabilityReference`; `ValueError`; `any`; `entries.get`; `entries.values`; `need.assessment_target`; `resolve_learning_quote`; `routing_states.get`; `routing_states.setdefault`; `routing_states.setdefault(candidate.object_id, set()).update`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 16 repository call-name candidates; roots `{'src': 3, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `a09d75dfdd1808b017fdad609ec4aebdd12ea2d71c9ecec088cb794831fd74e5`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capability_inquiries--validate_capability_need_result).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CapabilityNeed`

[Source L18–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:18); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| capability | `CapabilityReference` | required / no declared default |
| requested_outcome | `Text` | required / no declared default |
| materiality | `Text` | required / no declared default |
| resume_investigation_id | `str &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |
| answer_evidence_id | `EvidenceId &#124; None` | `Field(default=None, exclude_if=lambda v: v is None)` |

### `CapabilityHumanQuestion`

[Source L40–47](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:40); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| question | `Text` | required / no declared default |
| condition | `Text` | required / no declared default |
| recipient_object_id | `ObjectId` | required / no declared default |
| routing_reason | `Text` | required / no declared default |
| routing_observations | `Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=8)]` | required / no declared default |

### `CapabilityQuestionRecipient`

[Source L50–55](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:50); bases: `Contract`.

Canonical Person grounded in issued State; nomination, not a current role claim.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| object_id | `ObjectId` | required / no declared default |
| object_name | `Text` | required / no declared default |
| state_entry_version_ids | `Annotated[tuple[str, ...], Field(min_length=1)]` | required / no declared default |

### `CapabilityRequestAssessment`

[Source L58–63](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capability_inquiries.py:58); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| capability | `CapabilityReference` | required / no declared default |
| status | `Literal['supported', 'conditional', 'blocked', 'unknown']` | required / no declared default |
| summary | `Text` | required / no declared default |
| missing_conditions | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| observations | `Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
