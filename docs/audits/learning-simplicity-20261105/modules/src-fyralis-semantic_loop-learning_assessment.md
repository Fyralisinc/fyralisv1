# `src/fyralis/semantic_loop/learning_assessment.py`

**Owner:** Assessment and clause admission. **Scope:** learning_and_direct_collaborator.

Resolve exact observation clauses and declared comparison roles; distinguish structural evidence admission from factual entailment or independence.

Current source: [src/fyralis/semantic_loop/learning_assessment.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:1). SHA256 `f042fc85a1e3f6cabced1b56721d6da959ab4da6ccbf0a3874acffdb08abe6db`. Whole file 221 lines; 3 selected functions and 5 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L12](../03-removal-register.md#L12); [L13](../03-removal-register.md#L13). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `resolve_learning_quote`

[Current source L29–48](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:29). **Source-matched prior reconstruction.**

**Input contract:** `resolve_learning_quote(quote: str, statement: str)`.

**Output contract:** `str | None`. Explicit return shapes: `None`; `candidate`; `span`; `None`.

**Process / meaning:** Normalize whitespace, try exact substring with original/lower/upper initial character, then allow terminal period in place of an existing semicolon/comma/colon; return the exact normalized source wording or None.

**Direct call expressions:** `' '.join`; `any`; `candidate.endswith`; `quote.split`; `quote[:1].lower`; `quote[:1].upper`; `statement.split`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 21 repository call-name candidates; roots `{'src': 9, 'tests': 12}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0cfdf5d443839ba490d9f71f23e412f1990eade90515d2a28584e4197eff3b06`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-assessment-resolve-learning-quote).

### `LearningAssessedCase.coherent_case`

[Current source L64–70](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:64). **Source-matched prior reconstruction.**

**Input contract:** `LearningAssessedCase.coherent_case(self)`.

**Output contract:** `'LearningAssessedCase'`. Explicit return shapes: `self`.

**Process / meaning:** Counterexample must be a falsification test; reject duplicate literal (entry version, quote) pairs within one case. Separate cases are canonicalized by the assessment function.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `872bc96ba0050240d30f80b01e5565cc7c259198a80b497d895b0d8412fd97e2`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-assessment-learningassessedcase-coherent-case).

### `assess_learning_meaning`

[Current source L91–172](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:91). **Source-matched prior reconstruction.**

**Input contract:** `assess_learning_meaning(assessment: LearningMeaningAssessment, *, observed_statements: Mapping[str, str], related_entry_ids: frozenset[str], owner_ids: frozenset[ObjectId], operation: Literal['add', 'revise', 'close'], target_entry_version_id: str | None=None, target_owner_id: ObjectId | None=None, include_assessed_provenance: bool=True)`.

**Output contract:** `LearningAssessmentResult`. Explicit return shapes: `LearningAssessmentResult(assessed_grounding_case_count=grounding_count, basis_entry_version_ids=tuple(sorted(basis)), rejection_reasons=tuple(sorted(set(reasons))))`.

**Process / meaning:** Check operation versus claim_change, issued related/observation/owner/target references and exact clauses; deduplicate grounding by canonical clause sets, collect all assessed provenance when enabled, require establishing/contrary basis and falsification. New/retained/strengthened need two declared grounding sets; revise needs positive grounding; add rejects existing target/represented contribution; close can rely on contrary support. Return sorted basis/reasons and declared count, without writes or entailment judgment.

**Direct call expressions:** `LearningAssessmentResult`; `any`; `basis.add`; `canonical_refs.add`; `fingerprints.add`; `frozenset`; `observed_statements.get`; `reasons.append`; `resolve_learning_quote`; `set`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 10 repository call-name candidates; roots `{'src': 3, 'scripts': 2, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0bc137ef14a34a8bcb433abfa3310d3484dfe4f9daa09714b5a8d877efc69d3e`. [Prior detailed dossier](../../../system-reconstruction/semantic/09-semantic-learning.md#learning-assessment-assess-learning-meaning).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `LearningReadCoverage`

[Source L18–26](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:18); bases: `Contract`.

Authored scope intent, not a claim that the host can judge entailment.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| mode | `Literal['bounded', 'selected_scopes']` | `Field(description='Omission preserves exhaustive selected-scope completion. Bounded uses only delivered complete records and must state unread scope/claim limits; it cannot certify absence, persistence, or exhaustive coverage. selected_scopes requires all selected pages.')` |
| limits | `Annotated[tuple[Text, ...], Field(min_length=1, max_length=12)]` | required / no declared default |

### `LearningObservation`

[Source L51–53](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:51); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| entry_version_id | `Reference` | required / no declared default |
| quote | `Text` | required / no declared default |

### `LearningAssessedCase`

[Source L56–70](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:56); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| scope | `Text` | required / no declared default |
| observations | `Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]` | required / no declared default |
| grounding | `bool` | required / no declared default |
| falsification_test | `bool` | required / no declared default |
| counterexample | `bool` | required / no declared default |

### `LearningMeaningAssessment`

[Source L73–82](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:73); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| claim_change | `Literal['new', 'retained', 'narrowed', 'strengthened', 'retired']` | required / no declared default |
| comparison_unit | `Text` | required / no declared default |
| cases | `Annotated[tuple[LearningAssessedCase, ...], Field()]` | required / no declared default |
| case_separation | `Text` | required / no declared default |
| contribution | `Literal['additional_understanding', 'already_represented']` | required / no declared default |
| contribution_explanation | `Text` | required / no declared default |
| related_entry_version_ids | `Annotated[tuple[Reference, ...], Field(max_length=64)]` | required / no declared default |
| owner_object_id | `ObjectId &#124; None` | required / no declared default |
| owner_reason | `Text` | required / no declared default |

### `LearningAssessmentResult`

[Source L85–88](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/learning_assessment.py:85); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| assessed_grounding_case_count | `int` | required / no declared default |
| basis_entry_version_ids | `tuple[str, ...]` | required / no declared default |
| rejection_reasons | `tuple[str, ...]` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
