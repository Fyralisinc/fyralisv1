# Batch 100: resolve an issued Object handle in a source-specific identity match

2026-09-29. V19 retried V18's timed-out batch 100 on an isolated clone. Its
first model call completed in 348 seconds, then the identity wire converter
rejected one `match` target as not a source-specific candidate selector. The
target is an Object handle visible in the same native request. At the frozen
snapshot it resolves exactly to candidate `S7/C5`, which was issued for that
source. This is a reference-shape mismatch, not an ungrounded identity choice.
The rejection returned only a generic error with no selected row, so an
unfixed run would ask for broad repair. V19 stopped before that second call;
all 12 routes remain pending. No model answer quality was reviewed.

## Smallest correction

At identity wire conversion, accept a global Object handle only when it is
present in the current model-visible Object catalog **and** resolves to an
Object already offered as a candidate for that same source. Convert it to the
candidate's canonical Object ID, as the source-specific selector already does.
Do not allow a handle for an unrelated source, a hidden Object, or an invented
handle. Preserve the original identity action and run all existing identity
admission checks.

For a genuinely invalid target, emit the exact source/proposal/target path so
the existing local path-repair machinery can replace that proposal without
rereading sibling identity and State/Goal decisions. Keep the one-call stop
rule: this case should replay V19's saved first proposal with zero new calls.

## Lifecycle and proof

- Modify: active shared identity wire conversion, its focused validator tests,
  current-position and closeout records.
- Supersede: rejection of a globally issued Object handle that denotes an
  already issued candidate on the same source, and generic feedback for an
  invalid target.
- Preserve: frozen identity decisions, candidate issuance, canonical identity
  admission, State/Goal validation, batch membership, one-call stop rule and
  all V04–V19 bundles/databases/receipts.
- Add no schema, migration, public API, persistence path, product
  configuration, feature flag or compatibility path. No cleanup is deferred.

Gate: focused tests for the issued same-source handle and rejection of hidden
or other-source handles; replay the saved V19 proposal in an isolated V20
clone with zero provider calls and require exact 12/12 publication before
continuing. Report mechanical proof only.

## Gate result

The focused atomic validator and provider suites passed (49 tests), along
with Ruff and diff checks. Commit `9d7b1217` was merged to local main. V20
replayed V19's saved proposal with zero provider calls, completed batch 100
in 90.400 seconds and published exactly 12/12 routes before advancing to
batch 101. V04–V19 evidence remains preserved. No model answer was reviewed.
See the [report](../reports/alpen-batch100-timeout-and-identity-20260929.md).
