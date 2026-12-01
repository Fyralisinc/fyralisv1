# `src/fyralis/semantic_loop/capabilities.py`

**Owner:** Capability domain contract. **Scope:** learning_and_direct_collaborator.

Represent bounded operating abilities/programs, episodes, providers, prerequisites, support and lifecycle without treating description as causal proof.

Current source: [src/fyralis/semantic_loop/capabilities.py](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:1). SHA256 `df59bdcbaae0c374e1d111b7bfd36d2c29fb42fc72af3586e776b63155f2f0f3`. Whole file 892 lines; 16 selected functions and 20 selected classes. Shared-file exclusions are intentional, not claimed reviewed.

**Applicable component findings:** [L08](../03-removal-register.md#L08); [L10](../03-removal-register.md#L10); [L12](../03-removal-register.md#L12). These are component-level decisions; they do not classify each helper as deletable.

**Reconstruction custody:** The whole file matches the earlier source-semantic reconstruction.

## Functions

Declared contracts and direct syntax are extracted; semantic process descriptions are authored prior reconstruction or explicit current-delta review. Calls omit nested function bodies (those have separate entries). Raise lists omit exceptions propagated by callees. SQL names are literal-string candidates, not a complete query/transaction graph. Basename caller counts are navigation, not resolved reachability.

### `CapabilityPublicationRejected.__init__`

[Current source L29–31](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:29). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityPublicationRejected.__init__(self, message: str, *, issues: tuple[dict[str, Any], ...]=())`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `CapabilityPublicationRejected.__init__` stores structured issue tuple and the exception message; only known authored-input/admission failures should be converted into it, not arbitrary operational faults.

**Direct call expressions:** `super`; `super().__init__`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 133 repository call-name candidates; roots `{'src': 40, 'scripts': 11, 'tests': 77, 'fyralis_evaluation': 4, 'demo': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3b7dc736263db2a49adf5aeafe55eb5cbec1ac0a4b8da584ff15f23a241f0456`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capabilitypublicationrejected-__init__).

### `CapabilitySupport.legacy_observation`

[Current source L46–49](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:46). **Source-matched prior reconstruction.**

**Input contract:** `CapabilitySupport.legacy_observation(cls, value: Any)`.

**Output contract:** `Any`. Explicit return shapes: `value.model_dump()`; `value`.

**Process / meaning:** - `CapabilitySupport.legacy_observation` converts an existing LearningObservation to its dictionary before typed validation; other input is untouched. The support quote lambda omits None. Record/publication/authored-publication read_coverage lambdas similarly omit absent coverage to preserve legacy shape.

**Direct call expressions:** `isinstance`; `model_validator`; `value.model_dump`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `8180d6e5d74b42b7c099d62caab19d8582a561cc342a2e23cdec4d6d4d3e85ca`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capabilitysupport-legacy_observation).

### `CapabilityDefinition.valid_program`

[Current source L109–118](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:109). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityDefinition.valid_program(self)`.

**Output contract:** `'CapabilityDefinition'`. Explicit return shapes: `self`.

**Process / meaning:** - `CapabilityDefinition.valid_program` rejects duplicate step keys, nonexistent handoff endpoints and self-handoff; it does not assert semantic entailment or ordering beyond those edges.

**Direct call expressions:** `ValueError`; `len`; `model_validator`; `set`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3e772775b929d4f94947d67ffac36d66dfd736aeef127f1063357cdba88c5040`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capabilitydefinition-valid_program).

### `CapabilityChange.authored_episode`

[Current source L189–192](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:189). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityChange.authored_episode(cls, value: CapabilityEpisode | None)`.

**Output contract:** `CapabilityEpisode | None`. Explicit return shapes: `value`.

**Process / meaning:** - `CapabilityChange.authored_episode` refuses a host-versioned episode passed as authored input; definition_version belongs to the host.

**Direct call expressions:** `ValueError`; `field_validator`; `isinstance`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 0 repository call-name candidates; roots `{}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `0eeb37a7e2387ad0a661ed49699a19503db8c0b9bc2264c1425cc8ac0f60c632`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capabilitychange-authored_episode).

### `normalize_capability_publication`

[Current source L286–326](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:286). **Source-matched prior reconstruction.**

**Input contract:** `normalize_capability_publication(payload: dict[str, Any], views: tuple[CapabilityView, ...])`.

**Output contract:** `CapabilityPublication`. Explicit return shapes: `CapabilityPublication(command_id=authored.command_id, changes=tuple(changes), read_coverage=authored.read_coverage)`.

**Process / meaning:** - `normalize_capability_publication` validates the authored union, preserves canonical flat changes, turns Create into canonical change, and resolves every operation-specific target against exact issued ID/version (not DB head). Missing target raises structured capability_target_not_issued with JSON pointer. Existing provider/expected version bind from issued record; output is canonical publication.

**Direct call expressions:** `CapabilityAuthoredPublication.model_validate_json`; `CapabilityChange`; `CapabilityPublication`; `CapabilityPublicationRejected`; `change.model_dump`; `change.target.model_dump`; `changes.append`; `enumerate`; `isinstance`; `issued.get`; `json.dumps`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityPublicationRejected`.

**Connections:** 10 repository call-name candidates; roots `{'src': 2, 'tests': 8}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `c40717c49228de322285778785e8533bb41709c000c1d172826654b2591ae58f`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--normalize_capability_publication).

### `capability_model_schema`

[Current source L329–346](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:329). **Source-matched prior reconstruction.**

**Input contract:** `capability_model_schema(*, legacy: bool=False)`.

**Output contract:** `dict[str, Any]`. Explicit return shapes: `schema`.

**Process / meaning:** - `capability_model_schema(legacy=False)` returns authored schema, removes host command_id and legacy flat alternative for current model authoring, and describes host graph/identity ownership. Legacy=True retains the saved wire.

**Direct call expressions:** `CapabilityAuthoredPublication.model_json_schema`; `alternative.get`; `schema['required'].remove`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `d3b1a3c73dda221fa52f24719cbe71482dce74477bbcba19bdf5bcc577aaccce`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capability_model_schema).

### `normalize_native_capability_publication`

[Current source L349–373](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:349). **Source-matched prior reconstruction.**

**Input contract:** `normalize_native_capability_publication(payload: dict[str, Any], views: tuple[CapabilityView, ...], *, read_coverage: LearningReadCoverage | None=None)`.

**Output contract:** `CapabilityPublication`. Explicit return shapes: `publication.model_copy(update={'command_id': command_id})`.

**Process / meaning:** - `normalize_native_capability_publication` normalizes with temporary host-pending ID, sorts changes by key using its lambda, fills optional host read coverage, and hashes all normalized meaning except command_id into native-capability identity. Equal authored graph with reordered independent changes replays the same command; changed meaning or issued version changes it.

**Direct call expressions:** `hashlib.sha256`; `hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest`; `json.dumps`; `json.dumps(content, sort_keys=True, separators=(',', ':')).encode`; `normalize_capability_publication`; `publication.model_copy`; `publication.model_dump`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 1, 'tests': 5}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `5287909902541ec0896c743d806e4b6cb11d5f4dd9cfe09a91c12154b7430ad0`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--normalize_native_capability_publication).

### `validate_capability_support`

[Current source L376–438](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:376). **Source-matched prior reconstruction.**

**Input contract:** `validate_capability_support(publication: CapabilityPublication, statements: Mapping[str, str])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_capability_support` runs local dependency/order checks and scans assessment/step/handoff/episode supports. Every selected entry must exist in issued statements; an optional quote must resolve to that State text. Errors carry structural/support/view-mismatch codes and exact field paths; omitting quote selects State directly. This cheap gate does not check current rights or CAS.

**Direct call expressions:** `CapabilityPublicationRejected`; `_ordered_capability_changes`; `enumerate`; `refs.extend`; `resolve_learning_quote`; `statements.get`; `str`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `CapabilityPublicationRejected`.

**Connections:** 5 repository call-name candidates; roots `{'src': 2, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `44790d0ed9fb47ce49e315278b425abac85cf5547ead6306cd02324412324ddd`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--validate_capability_support).

### `CapabilityReview.from_committed`

[Current source L450–479](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:450). **Source-matched prior reconstruction.**

**Input contract:** `CapabilityReview.from_committed(cls, writes: tuple[CapabilityReference, ...], views: tuple['CapabilityView', ...])`.

**Output contract:** `'CapabilityReview | None'`. Explicit return shapes: `None`; `cls(disposition='published', capabilities=writes, observations=refs, reason='Reports the exact committed publications. Their immutable assessments retain the authored operating account, scope and limits; publication does not certify current availability or execution readiness.')`.

**Process / meaning:** - `CapabilityReview.from_committed` returns None without writes; otherwise requires exact write references among views and derives a published receipt report using first assessment observation of each write, order-deduplicated. It reports committed partial/historical truth without implying operational suitability. `capability_observations` returns descriptive observations directly or flattens scientific-case observations for old records.

**Direct call expressions:** `CapabilityReference`; `CapabilitySupport`; `ValueError`; `capability_observations`; `cls`; `dict.fromkeys`; `records.keys`; `set`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 6 repository call-name candidates; roots `{'src': 3, 'tests': 3}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `afeca4502300b2183cfe06cce4e81ec8f4c63be9f4b7174fb03ce71eb69cbf01`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capabilityreview-from_committed).

### `capability_observations`

[Current source L482–487](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:482). **Source-matched prior reconstruction.**

**Input contract:** `capability_observations(assessment: CapabilityGrounding | LearningMeaningAssessment)`.

**Output contract:** `tuple[CapabilitySupport | LearningObservation, ...]`. Explicit return shapes: `assessment.observations`; `tuple((ref for case in assessment.cases for ref in case.observations))`.

**Process / meaning:** - `CapabilityReview.from_committed` returns None without writes; otherwise requires exact write references among views and derives a published receipt report using first assessment observation of each write, order-deduplicated. It reports committed partial/historical truth without implying operational suitability. `capability_observations` returns descriptive observations directly or flattens scientific-case observations for old records.

**Direct call expressions:** `isinstance`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 6 repository call-name candidates; roots `{'src': 5, 'tests': 1}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `f9196202fbae4909c0f4000b464b95b534e868625652f339170d45c0b989a307`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--capability_observations).

### `validate_capability_review`

[Current source L490–545](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:490). **Source-matched prior reconstruction.**

**Input contract:** `validate_capability_review(review: CapabilityReview | None, *, statements: Mapping[str, str], views: tuple[CapabilityView, ...], writes: tuple[CapabilityReference, ...])`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `validate_capability_review` requires a review, checks ordinary observations against current issued State and quotes, except exact host-derived committed support may retain its historical publication basis. Published needs writes and names only committed references. Retained needs at least one exact active issued view without outstanding review. Not_supported cannot name capabilities or coexist with writes. Review and scientific inquiry completion remain separate.

**Direct call expressions:** `CapabilityReference`; `CapabilityReview.from_committed`; `ValueError`; `resolve_learning_quote`; `set`; `sorted`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 17 repository call-name candidates; roots `{'src': 2, 'tests': 15}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `2c21a14d27cce69f9ea636ea01983ebc9ae36d68374c4ba646836cee04ee75e1`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--validate_capability_review).

### `_ordered_capability_changes`

[Current source L548–591](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:548). **Source-matched prior reconstruction.**

**Input contract:** `_ordered_capability_changes(publication: CapabilityPublication)`.

**Output contract:** `tuple[CapabilityChange, ...]`. Explicit return shapes: `tuple(ordered)`.

**Process / meaning:** - `_ordered_capability_changes` rejects duplicate change keys and repeated existing targets. Nested `visit` recursively follows only new:<key> components; they must point to CREATE in this batch at v1. It rejects local cycles and returns stable sorted, child-before-parent order.

**Direct call expressions:** `ValueError`; `len`; `set`; `sorted`; `tuple`; `visit`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `3136ded986bb831ab8c7608e5c96e8463dacda6b2aa1c855ba4aa27c3afad33b`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--_ordered_capability_changes).

### `_ordered_capability_changes.visit`

[Current source L563–587](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:563). **Source-matched prior reconstruction.**

**Input contract:** `_ordered_capability_changes.visit(key: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `_ordered_capability_changes` rejects duplicate change keys and repeated existing targets. Nested `visit` recursively follows only new:<key> components; they must point to CREATE in this batch at v1. It rejects local cycles and returns stable sorted, child-before-parent order.

**Direct call expressions:** `ValueError`; `changes.get`; `dependencies.add`; `ordered.append`; `ref.capability_id.startswith`; `set`; `sorted`; `visit`; `visited.add`; `visiting.add`; `visiting.remove`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 38 repository call-name candidates; roots `{'src': 28, 'scripts': 3, 'tests': 7}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `95601dffc91206434eed8e1dc2fa9a557867dd42720ff5fdd9bbc537d42006d5`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--_ordered_capability_changes-visit).

### `apply_capability_changes`

[Current source L594–782](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:594). **Source-matched prior reconstruction.**

**Input contract:** `apply_capability_changes(publication: CapabilityPublication, *, publication_id: str, current: Mapping[str, CapabilityRecord], issued: Mapping[str, CapabilityRecord], statements: Mapping[str, str], owner_ids: frozenset[ObjectId])`.

**Output contract:** `tuple[CapabilityRecord, ...]`. Explicit return shapes: `tuple(result)`.

**Process / meaning:** - `apply_capability_changes` receives publication identity, current/issued record maps, issued statements and owner set. CREATE gets a deterministic publication/key ID and no expected version; all other operations require exact issued current active record, expected version and immutable provider. Provider must be an issued owner; each ID changes once. Episode-only preserves definition/assessment. Bare retirement preserves all historical meaning/episodes. Other changes require descriptive grounding and definition or retained prior definition; authored observations require issued support. Documented programs need explicit unknowns/exclusions separating design from unproven operation. New/revised steps bind components to exact issued active children or earlier batch-created children; nested `check_composition` recursively requires their full exact active component closure and rejects cycles back to root or visited path. Omitted definition retains its historical support without relabeling it newly authored. Definition version increments only on changed definition; record version always increments. Episode keys replace matching prior episode, step statuses must belong to the selected definition, and host binds its definition_version. New step/handoff/episode support is checked against issued State. It emits typed active/retired CapabilityRecord including inherited/new coverage and makes each result available by permanent ID and new:<change key> for later parents. This routine writes no SQL and no partial publication survives its caller's transaction failure.

**Direct call expressions:** `CapabilityEpisodeVersion`; `CapabilityRecord`; `CapabilityReference`; `ValueError`; `_ordered_capability_changes`; `change.episode.model_dump`; `check_composition`; `current.get`; `definition.model_copy`; `dict`; `episodes.append`; `f'{publication_id}:{change.key}'.encode`; `hashlib.sha256`; `hashlib.sha256(f'{publication_id}:{change.key}'.encode()).hexdigest`; `int`; `isinstance`; `list`; `resolve_learning_quote`; `resolved.get`; `result.append`; `set`; `step.model_copy`; `steps.append`; `support.extend`; `tuple`; `written.add`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 14 repository call-name candidates; roots `{'src': 1, 'tests': 13}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `623fefae854ab2a27304cd211d050fac4b25d062f8255f1b26c1509dea6dbbe5`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--apply_capability_changes).

### `apply_capability_changes.check_composition`

[Current source L702–724](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:702). **Source-matched prior reconstruction.**

**Input contract:** `apply_capability_changes.check_composition(candidate: CapabilityRecord, seen: set[str], root_id: str)`.

**Output contract:** `None`. No valued return expression in this body; effects, exceptions or nested callbacks may be its result.

**Process / meaning:** - `apply_capability_changes` receives publication identity, current/issued record maps, issued statements and owner set. CREATE gets a deterministic publication/key ID and no expected version; all other operations require exact issued current active record, expected version and immutable provider. Provider must be an issued owner; each ID changes once. Episode-only preserves definition/assessment. Bare retirement preserves all historical meaning/episodes. Other changes require descriptive grounding and definition or retained prior definition; authored observations require issued support. Documented programs need explicit unknowns/exclusions separating design from unproven operation. New/revised steps bind components to exact issued active children or earlier batch-created children; nested `check_composition` recursively requires their full exact active component closure and rejects cycles back to root or visited path. Omitted definition retains its historical support without relabeling it newly authored. Definition version increments only on changed definition; record version always increments. Episode keys replace matching prior episode, step statuses must belong to the selected definition, and host binds its definition_version. New step/handoff/episode support is checked against issued State. It emits typed active/retired CapabilityRecord including inherited/new coverage and makes each result available by permanent ID and new:<change key> for later parents. This routine writes no SQL and no partial publication survives its caller's transaction failure.

**Direct call expressions:** `ValueError`; `check_composition`; `resolved.get`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** `ValueError`.

**Connections:** 2 repository call-name candidates; roots `{'src': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `74f5e1f0f5c9324e6bb2fd371d16aabaf643fe2d3ee5315692788cb348e82d6c`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--apply_capability_changes-check_composition).

### `bind_legacy_episode_versions`

[Current source L785–818](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:785). **Source-matched prior reconstruction.**

**Input contract:** `bind_legacy_episode_versions(record: CapabilityRecord, history: tuple[CapabilityRecord, ...])`.

**Output contract:** `CapabilityRecord`. Explicit return shapes: `record.model_copy(update={'episodes': tuple((episode if isinstance(episode, CapabilityEpisodeVersion) else origins.get(episode.key, episode) for episode in record.episodes))})`.

**Process / meaning:** - `bind_legacy_episode_versions` sorts immutable history by record version using its lambda, considers only same capability through selected version, and tracks first appearance of an equal episode in its latest uninterrupted payload run. Existing versioned provenance wins. A new write can bind legacy episodes to recovered definition versions; missing origin stays unversioned/unknown. Historical receipts are never rewritten.

**Direct call expressions:** `CapabilityEpisodeVersion`; `episode.model_dump`; `isinstance`; `origins.get`; `origins.items`; `previous.get`; `record.model_copy`; `sorted`; `tuple`.

**Persistent relation candidates:** None in literal SQL in this body; delegated storage is possible. No literal SQL mutation detected in this body.

**Local explicit raises:** None detected; callee exceptions still propagate.

**Connections:** 3 repository call-name candidates; roots `{'src': 1, 'tests': 2}`. Dynamic callbacks, inheritance and same-named unrelated methods need manual resolution. See `evidence/caller-candidates.json`.

**Body fingerprint:** `e228e6fac87fcdf3108f69250ebeb1b7d4c4a5aa9eb89a58a842287ea09b71d3`. [Prior detailed dossier](../../../system-reconstruction/semantic/10-semantic-domain.md#capabilities--bind_legacy_episode_versions).

## Declared classes and fields

The owner above owns the component contract; individual fields retain the declaring type below. Defaults and annotations do not prove every field is model-authored, persisted or applicable in every phase. See dynamic/generic schema distinction in the coverage report.

### `CapabilityPublicationRejected`

[Source L26–31](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:26); bases: `ValueError`.

Known input/admission rejection before any new capability rows are written.

No class-body annotated fields. Constructor/member state, parameters and closures may still carry state; see the next section.

### `CapabilitySupport`

[Source L34–49](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:34); bases: `Contract`.

Exact issued observed-State selection; old quoted support stays unchanged.

A reference establishes provenance, not entailment. Scientific observations keep
their independent mandatory quotation/case admission contract.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| entry_version_id | `Reference` | required / no declared default |
| quote | `Text &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |

### `CapabilityReference`

[Source L52–54](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:52); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| capability_id | `Key` | required / no declared default |
| version | `Annotated[int, Field(ge=1)]` | required / no declared default |

### `CapabilityStep`

[Source L57–72](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:57); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | required / no declared default |
| action | `Text` | `Field(description='Underlying work performed or described, not a retelling of its evidence. Use reporting when producing a report is itself the supported work.')` |
| role | `Text` | required / no declared default |
| inputs | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| outputs | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| component | `CapabilityReference &#124; None` | `Field(default=None, description="Use null for a local action. For separately useful supported sub-work, reference its exact issued capability/version. To compose new capabilities in one batch, name its change with capability_id='new:<child change key>', version=1. A macro may be partial; its outcome need not complete a Goal.")` |
| support | `Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]` | required / no declared default |

### `CapabilityHandoff`

[Source L75–81](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:75); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| source_step | `Key` | required / no declared default |
| target_step | `Key` | required / no declared default |
| condition | `Text` | required / no declared default |
| transferred | `Text` | `Field(description='Source-supported resource, information or decision connecting these operating steps; shared actor/date alone establishes no handoff.')` |
| support | `Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]` | required / no declared default |

### `CapabilityDefinition`

[Source L84–118](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:84); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| name | `Text` | `Field(description='Name the supported operating function and terminal output. Keep dated reports in the episode and evidence status in grounding. Preserve design-only boundaries; submission/request is not acceptance or fulfillment.')` |
| outcome | `Text` | `Field(description='Output of performing this work, not a retrospective episode summary. Stop at the last source-supported step; do not imply downstream fulfillment.')` |
| inputs | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| outputs | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| conditions | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `Field(default=(), description='Preserve source-specific deployment, mode, compatibility and admission prerequisites here, not only in the working explanation or grounding limits.')` |
| exclusions | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `()` |
| unknowns | `Annotated[tuple[Text, ...], Field(max_length=12)]` | `Field(default=(), description='Specific unverified facets after reconciling known partial progress. Preserve that progress in the episode; missing full validation does not erase it.')` |
| steps | `Annotated[tuple[CapabilityStep, ...], Field(min_length=1, max_length=24)]` | required / no declared default |
| handoffs | `Annotated[tuple[CapabilityHandoff, ...], Field(max_length=32)]` | `()` |

### `CapabilityEpisode`

[Source L121–129](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:121); bases: `Contract`.

Authored episode; unversioned immutable legacy records have unknown provenance.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | required / no declared default |
| summary | `Text` | `Field(description='Dated actions and material later progress, attributed to their actual actors. Distinguish reported progress, verified results and unproven causal/accepted handoff links; do not turn them into a reusable procedure.')` |
| step_status | `dict[Key, Literal['reported_done', 'blocked', 'unknown']]` | required / no declared default |
| support | `Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]` | required / no declared default |

### `CapabilityEpisodeVersion`

[Source L132–135](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:132); bases: `CapabilityEpisode`.

Host-bound definition used by this episode, never the current head by inference.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| definition_version | `Annotated[int, Field(ge=1)]` | required / no declared default |

### `CapabilityGrounding`

[Source L138–148](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:138); bases: `Contract`.

Descriptive evidence, not a scientific claim of recurrence or reliability.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| basis | `Literal['reported_action', 'reported_practice', 'documented_program']` | `Field(description='reported_action: attributed performed work; reported_practice: explicitly reported operating practice; documented_program: described design/procedure whose operation is unproven. A design document alone does not establish performed work.')` |
| scope | `Text` | required / no declared default |
| observations | `Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=64)]` | required / no declared default |
| limits | `Annotated[tuple[Text, ...], Field(min_length=1, max_length=12)]` | required / no declared default |

### `CapabilityRecord`

[Source L151–165](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:151); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| read_coverage | `LearningReadCoverage &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| capability_id | `Key` | required / no declared default |
| version | `Annotated[int, Field(ge=1)]` | required / no declared default |
| definition_version | `Annotated[int, Field(ge=1)]` | required / no declared default |
| provider_object_id | `ObjectId` | required / no declared default |
| status | `Literal['active', 'retired']` | required / no declared default |
| definition | `CapabilityDefinition` | required / no declared default |
| assessment | `CapabilityGrounding &#124; LearningMeaningAssessment` | required / no declared default |
| episodes | `Annotated[tuple[CapabilityEpisodeVersion &#124; CapabilityEpisode, ...], Field(max_length=32)]` | `()` |

### `CapabilityChange`

[Source L168–192](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:168); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | `Field(description='Unique change key. Later changes in this batch may reference a created capability as new:<key> at version 1; the host returns its permanent ID.')` |
| operation | `Literal['create', 'revise', 'episode', 'retire']` | required / no declared default |
| capability_id | `Key &#124; None` | `None` |
| expected_version | `Annotated[int, Field(ge=1)] &#124; None` | `None` |
| provider_object_id | `ObjectId` | required / no declared default |
| definition | `CapabilityDefinition &#124; None` | `None` |
| assessment | `CapabilityGrounding &#124; None` | `None` |
| episode | `CapabilityEpisode &#124; None` | `Field(default=None, description='Dated execution/progress is distinct from the reusable definition. Include an initial episode in the SAME create change when supported; no second publication is needed. Later episode-only updates preserve the definition.')` |

### `CapabilityPublication`

[Source L195–208](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:195); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| read_coverage | `LearningReadCoverage &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| command_id | `Key` | required / no declared default |
| changes | `Annotated[tuple[CapabilityChange, ...], Field(min_length=1, max_length=8, description='Atomic graph: reference a child created in this batch with new:<child key> at version 1. The host orders dependent writes.')]` | required / no declared default |

### `CapabilityCreateInput`

[Source L211–225](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:211); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | `Field(description='A local change name; parent components reference this new capability as new:<key> at version 1; the host returns its permanent ID.')` |
| operation | `Literal['create']` | required / no declared default |
| provider_object_id | `ObjectId` | required / no declared default |
| definition | `CapabilityDefinition` | required / no declared default |
| assessment | `CapabilityGrounding` | required / no declared default |
| episode | `CapabilityEpisode &#124; None` | `Field(default=None, description='Dated execution/progress is distinct from the reusable definition. Include an initial episode in the SAME create change when supported; no second publication is needed. Later episode-only updates preserve the definition.')` |

### `CapabilityReviseInput`

[Source L228–234](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:228); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | required / no declared default |
| operation | `Literal['revise']` | required / no declared default |
| target | `CapabilityReference` | required / no declared default |
| definition | `CapabilityDefinition &#124; None` | `None` |
| assessment | `CapabilityGrounding` | required / no declared default |
| episode | `CapabilityEpisode &#124; None` | `None` |

### `CapabilityEpisodeInput`

[Source L237–241](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:237); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | required / no declared default |
| operation | `Literal['episode']` | required / no declared default |
| target | `CapabilityReference` | required / no declared default |
| episode | `CapabilityEpisode` | required / no declared default |

### `CapabilityRetireInput`

[Source L244–247](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:244); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| key | `Key` | required / no declared default |
| operation | `Literal['retire']` | required / no declared default |
| target | `CapabilityReference` | required / no declared default |

### `CapabilityAuthoredPublication`

[Source L250–271](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:250); bases: `Contract`.

Small authored operations normalize into the existing canonical publication.

The final alternative deliberately preserves already-issued flat authoring wire;
it is not a second writer or an on-disk contract replacement.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| read_coverage | `LearningReadCoverage &#124; None` | `Field(default=None, exclude_if=lambda value: value is None)` |
| command_id | `Key` | required / no declared default |
| changes | `Annotated[tuple[CapabilityCreateInput &#124; CapabilityReviseInput &#124; CapabilityEpisodeInput &#124; CapabilityRetireInput &#124; CapabilityChange, ...], Field(min_length=1, max_length=8)]` | required / no declared default |

### `CapabilityUse`

[Source L274–277](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:274); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| capability | `CapabilityReference` | required / no declared default |
| step_keys | `Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]` | required / no declared default |
| application | `Text` | required / no declared default |

### `CapabilityView`

[Source L280–283](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:280); bases: `Contract`.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| record | `CapabilityRecord` | required / no declared default |
| needs_review | `bool` | `False` |
| review_reasons | `tuple[str, ...]` | `()` |

### `CapabilityReview`

[Source L441–479](/Users/rachinkalakheti/.codex/worktrees/fyralis-consolidated-20261030/fyralisv1/src/fyralis/semantic_loop/capabilities.py:441); bases: `Contract`.

Operating-understanding judgment, independent of the question's research effect.

| Field | Expected type | Default / constraints |
| --- | --- | --- |
| disposition | `Literal['published', 'retained', 'not_supported']` | required / no declared default |
| reason | `Text` | required / no declared default |
| observations | `Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=64)]` | required / no declared default |
| capabilities | `tuple[CapabilityReference, ...]` | `()` |

## Instance-state assignment sites

These are writes to `self.member` inside selected function spans. They expose state placement, not a complete mutation/alias analysis. A default expression is deliberately not copied.

| Member | Function | Line | Annotation | RHS kind |
| --- | --- | --- | --- | --- |
| `issues` | `CapabilityPublicationRejected.__init__` | 30 | unannotated here | Name |

## Explicit mutable closure state

No explicit `nonlocal` declarations in selected bodies. Mutable objects captured without `nonlocal` are not excluded by this result.
