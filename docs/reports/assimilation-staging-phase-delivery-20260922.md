# Assimilation staging contract phase delivery — 2026-09-22

## Result

Validated shared native Assimilation no longer includes the complete State staging schema in its
initial prompt. Identity lookup and application run under the existing identity and semantic rules.
When `apply_identity_decisions` establishes `state_ready`, its structured result supplies the exact
`staging_submission_schema` alongside the newly authoritative State context. The model therefore
has the full submission contract before State staging without carrying it through earlier identity
rounds.

The canonical schema also requires `identity_batch:null`. Its unreachable terminal identity
creation definitions and local `S1/N1` references are absent. Identity creation still occurs through
the existing identity tool before State judgment. Noncanonical joint terminal finalization retains
the previous inline schema and terminal identity grammar.

No semantic instruction was shortened. State meaning, authority, claim strength, source review,
Goal, uncertainty, Search, Investigation and grounding guidance are byte-unchanged apart from the
canonical instruction naming the schema returned by identity application.

## Measured envelope effect

The immutable focused-Search Alpen request had a 102,244-character initial prompt, including a
13,592-character inline staging schema and its 27-character marker. Deterministic projection through
the new contract produces:

- initial prompt: 88,652 characters, down 13,592 (13.29%);
- just-in-time canonical schema: 11,656 characters, 1,936 fewer than the old schema (14.24%);
- observed five-continuation path: projected schema-context carriage falls from 68,095 to 35,190
  characters, saving 32,905 cumulative characters.

The last figure assumes the observed sequence `lookup_objects`, `apply_identity_decisions`,
`lookup_investigations`, `stage_state_changes`, then final continuation. It is a character projection,
not a token or latency measurement. No model call was made, so live semantic, token and latency parity
remain unqualified. The measurement receipt is
[`size-comparison.json`](../../artifacts/assimilation-staging-phase-20260922/size-comparison.json).

## Verification

165 focused provider, MCP, source-review, Goal, recovery, prompt-version, source-trial and command
contract tests pass. Ruff formatting/checks and focused mypy pass. The tests establish that:

- canonical initial prompts omit the staging schema;
- successful identity application returns the complete schema before staging;
- canonical staging accepts only `identity_batch:null` and issued handle forms;
- terminal identity creation remains available in the noncanonical path;
- staging, rejection, amendment, draft recovery and historical prompt readability remain intact.

A broader exploratory set also surfaced three failures outside the changed path: two existing Goal
receipt-replay equality assertions and one Scientific Learning composition assertion. The changed
files do not participate in those assertions, and they are not counted as passing qualification.
An existing command test also expects a different shared-runner error string from the current dirty
checkout. This change does not alter those behaviors.

## Lifecycle

- Added: phase-delivered `staging_submission_schema`, canonical null-only identity schema test and
  measurement receipt.
- Modified: shared native provider prompt assembly, identity batch schema construction, native prompt
  version and historical readable-version registry.
- Superseded: v107 for new native execution and initial delivery of canonical staging grammar.
- Retired: unreachable terminal identity definitions and local-creation reference forms from the
  canonical staging contract only.
- Preserved: v107 receipt readability, noncanonical joint finalization, all semantic guidance,
  Evidence/State/Goal/Search/Investigation contracts, identity authority, runtime admission, failed
  receipts and paused Alpen databases.
- Schemas/migrations/configuration/background work: no persisted schema, migration, configuration,
  provider, feature flag or background process changed.

