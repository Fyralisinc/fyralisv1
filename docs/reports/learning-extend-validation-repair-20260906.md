# Learning EXTEND support validation repair — 2026-09-06

Implemented on `codex/assimilation-world-model-prompt`, based on `e8dc17cf`.

## Failure and repair

Both frozen story arms failed because `_validate_synthesized_entry_basis` selected only seven
observed-entry fields. `_entry_support_closure` therefore defaulted missing `support_mode` to
REPLACE, rejecting inherited Evidence that Learning correctly included (candidate 12 vs 6;
baseline 10 vs 6). The runtime repair is one query change to `SELECT *`, supplying support mode,
predecessor and identity/dimension fields required by the existing closure helper.

The validator still enforces exact Evidence/Object support, visibility, observed formation,
access scope, and Person authorization. No prompt, registry, schema, migration, configuration,
provider, or helper-default change. No new abstraction, compatibility path or retired runtime.
The incomplete SQL projection is the only superseded runtime behavior.

## Validation

Extended the existing PostgreSQL synthesized-State lifecycle test with ADD-only,
ADD→EXTEND→EXTEND and ADD→EXTEND→REPLACE→EXTEND observed lineages. It uses real Evidence,
observed State writes, Learning admission/writer, synthesized ADD/REVISE/CLOSE, and recovery
from a crash after State commit before Learning acknowledgement. It checks the closure size
and rejects missing or unrelated Evidence against real stored bases.

Before the repair: original case passed; both new lineage cases failed with exactly
`synthesized State Evidence does not match its State bases`.
After the repair: all 57 tests across these modules pass:

- `tests/semantic_loop/test_object_states.py`
- `tests/semantic_loop/test_learning_runtime.py`
- `tests/semantic_loop/test_scientific_learning.py`

Ruff passes for changed Python files. Runtime module mypy passes. The test module has six
existing mypy errors; running mypy against its HEAD version reproduced the same six errors,
so they are not introduced by this patch.

Audited every `_entry_support_closure` consumer in object_states, learning and scientific_learning:
other callers already obtain full entry rows (`*` or `entry.*`). There is no additional partial
projection to replace for this helper.

## Evidence and remaining gate

No provider calls and no writes to either retained failed-run database. Original paired-story
artifacts, dumps, manifests and rejection proofs remain intact; historical results are unchanged.
This proves the persistence regression repair, not live full-story completion or prompt superiority.
A separately authorized continuation must preserve the failed Learning proposal/checkpoint and
must not skip the unfinished Learning work merely because observed State has already committed.

Journey, learning lesson, TODO status and the Scientific Learning plan were updated. Decisions
remain unchanged: this restores accepted EXTEND semantics rather than introducing a design choice.
No cleanup remains from this repair; prior qualification deferrals remain open.
