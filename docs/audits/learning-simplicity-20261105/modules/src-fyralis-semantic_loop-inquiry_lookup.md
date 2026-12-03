# `src/fyralis/semantic_loop/inquiry_lookup.py`

**Owner:** Inquiry lookup delivery. **Scope:** learning_and_direct_collaborator.

Retrieve bounded eligible inquiry candidates and explicit continuations; delivery does not decide equivalence or settlement.

Current source: [src/fyralis/semantic_loop/inquiry_lookup.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:1). SHA256 `2dccff9af46392ca83e818111cdd6c6bba557e72ceaf6c9fa2e0024666a40aff`. Whole file 156 lines; 5 selected functions and 4 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L07](../03-removal-register.md#L07); [L11](../03-removal-register.md#L11). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `inquiry_review_coverage`

[Current source L40–45](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:40). **Source-matched prior reconstruction.**

**Input contract:** `inquiry_review_coverage(delivered: tuple[str, ...], candidates: tuple[InvestigationLookupItem, ...])`.

**Output contract:** `tuple[str, ...]`. Explicit return shapes: `tuple((item.investigation_id for item in candidates if item.investigation_id in issued))`.

**Process / meaning:** - `inquiry_review_coverage` preserves current candidate order but includes only IDs actually delivered.

**Direct call expressions:** `set`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `696c4c5e31d807398f7b9bd91ab9a041c09969da6d14a471faf3e7b2d83da835`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_lookup--inquiry_review_coverage).

### `rank_open_inquiries`

[Current source L87–110](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:87). **Source-matched prior reconstruction.**

**Input contract:** `rank_open_inquiries(items: tuple[InvestigationLookupItem, ...], question: str, resolution_need: str, focus_object_ids: tuple[ObjectId, ...])`.

**Output contract:** `tuple[InvestigationLookupItem, ...]`. Explicit return shapes: `tuple((row[-1] for row in sorted(ranked, key=lambda row: row[:-1])))`.

**Process / meaning:** - `rank_open_inquiries` ignores nonopen items; nested `terms` casefolds regex words and removes stop words. It selects empty-query, normalized exact-question or at-least-two-term-overlap candidates; sorts exact question first, then decreasing lexical overlap, decreasing focus overlap and stable ID using its sorting lambda. Similarity nominates possibilities, never equivalence.

**Direct call expressions:** `' '.join`; `item.question.casefold`; `item.question.casefold().split`; `len`; `question.casefold`; `question.casefold().split`; `ranked.append`; `set`; `sorted`; `terms`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 8 repository call-name candidates; roots `{'src': 3, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5ee28104f2cf47a31acaacb2fd52173c3aabc1096f427073ffeb6fa0910289d9`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_lookup--rank_open_inquiries).

### `rank_open_inquiries.terms`

[Current source L95–96](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:95). **Source-matched prior reconstruction.**

**Input contract:** `rank_open_inquiries.terms(text: str)`.

**Output contract:** `set[str]`. Explicit return shapes: `set(re.findall("[\\w'-]+", text.casefold())) - _STOP`.

**Process / meaning:** - `rank_open_inquiries` ignores nonopen items; nested `terms` casefolds regex words and removes stop words. It selects empty-query, normalized exact-question or at-least-two-term-overlap candidates; sorts exact question first, then decreasing lexical overlap, decreasing focus overlap and stable ID using its sorting lambda. Similarity nominates possibilities, never equivalence.

**Direct call expressions:** `re.findall`; `set`; `text.casefold`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 11 repository call-name candidates; roots `{'src': 2, 'tests': 7, 'fyralis_evaluation': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c34cf28eaaba694881091ca627d25ff683b6a17102fd0048e503c67fbfe78a40`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_lookup--rank_open_inquiries-terms).

### `review_inquiry_opening`

[Current source L113–145](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:113). **Source-matched prior reconstruction.**

**Input contract:** `review_inquiry_opening(candidates: tuple[InvestigationLookupItem, ...], *, reviewed_ids: tuple[str, ...], novelty_reason: str | None, reuse_id: str | None, access_compartments: tuple[str, ...])`.

**Output contract:** `str | None`. Explicit return shapes: `reuse_id`; `None`.

**Process / meaning:** - `review_inquiry_opening` requires all reviewed IDs currently available. Reuse requires an explicitly reviewed same-access candidate. New opening with same-scope candidates requires at least one such candidate reviewed plus nonblank distinct-resolution novelty rationale. It returns the chosen reuse ID or None; semantic equivalence remains authored judgment.

**Direct call expressions:** `InquiryReviewRequired`; `novelty_reason.strip`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `InquiryReviewRequired`.

**Connections:** 16 repository call-name candidates; roots `{'src': 3, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `14888511adb0e66bd21dbcf08190c275a3e71defe0806fbb6eea09e0f5e1f755`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_lookup--review_inquiry_opening).

### `validate_inquiry_supersession`

[Current source L148–156](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:148). **Source-matched prior reconstruction.**

**Input contract:** `validate_inquiry_supersession(source: InvestigationLookupItem, canonical: InvestigationLookupItem)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_inquiry_supersession` requires two different open inquiries with exactly equal access scope. It does not declare the unknown answered.

**Direct call expressions:** `ValueError`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 5 repository call-name candidates; roots `{'src': 1, 'tests': 4}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `32aaaf69bfceda6c21a9d9f45455e0f4c8243d5edbae828b8f6c5c2d1bc74fb6`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#inquiry_lookup--validate_inquiry_supersession).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `InquiryReviewRequired`

[Source L11–12](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:11); bases: `ValueError`.

Current inquiry candidates need an explicit, scoped reuse/novelty decision.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `InvestigationLookupItem`

[Source L15–21](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:15); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| investigation_id | `str` | required / no declared default |
| question | `str` | required / no declared default |
| resolution_need | `str` | required / no declared default |
| focus_object_ids | `tuple[ObjectId, ...]` | required / no declared default |
| access_compartments | `tuple[str, ...]` | `()` |
| status | `str` | `'open'` |

### `InvestigationLookupPage`

[Source L24–29](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:24); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| items | `tuple[InvestigationLookupItem, ...]` | required / no declared default |
| total | `Annotated[int, Field(ge=0)]` | required / no declared default |
| next_offset | `int &#124; None` | `None` |
| reference_authority | `str` | `'reuse_only'` |

### `InquiryLookupDelivery`

[Source L32–37](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/inquiry_lookup.py:32); bases: `Contract`.

Host record of candidates returned for one question and resolution need.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| question | `str` | required / no declared default |
| resolution_need | `str` | required / no declared default |
| investigation_ids | `tuple[str, ...]` | required / no declared default |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| none detected | — | — | — | — |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
