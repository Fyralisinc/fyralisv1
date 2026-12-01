# Alpen v156: repeated Object groups in State output

## Observed failure

V155 batch25 published all 13 records after two GPT-6 Sol/high calls and then
stopped for repair audit. The first response placed two independent OL State
questions in separate `objects` entries: external EE fullnode sequencer access
and STR-1936 mempool authorization. The wire parser rejected the duplicate
Object handle before semantic admission. The second response grouped the two
questions. Its other State and Goal content matches the first response after
that grouping, except a newly created Object's local reference was replaced
by its issued handle. The first identity result had accepted the local Object.
The second call added cost and latency without improving either OL fact.

## General cause and change

The wire format made presentation grouping an admission condition. Distinct
questions on one Object can be emitted in separate groups without a semantic
conflict. The parser now combines repeated *exact* Object handles, preserving
the order and bytes of each belief decision and removal. It then runs the
existing ownership, duplicate issued-belief, required-review, and State
admission checks on the combined group. Distinct handles resolving to one
Object and conflicting decisions remain rejected. No State or Goal text is
invented or rewritten.

## Proof and limits

- A focused regression accepts independent updates split across groups and
  rejects repeated decisions for the same issued belief. The relevant provider
  suites pass when two preexisting curiosity-contract failures are excluded;
  those two fail identically against untouched v155. Ruff and MyPy pass for
  the changed parser.
- Bounded original-source review of batch25 covers all 13 routes, 16 State
  versions and four Goals. It preserves the conditional Ledger vaults,
  ecosystem alternatives, EE prover plan and draft deployment state. Exact
  zero-call replay of the published batch passes. This does not prove every
  omission is absent or that full-corpus answers are useful.
- V156 clones v155's 25-complete-batch database. Full-row hashes match for
  26,351 Evidence, 415 published routes, 25 completed batches, 453 State
  versions, 76 Goal versions and 3,018 Objects. The original preflight SHA,
  1,313 membership batches, Sol/high, prompt v142/wire v56, 600-second
  deadline and budgets are unchanged. One of 536 frozen runtime files differs
  from v155: `src/fyralis/providers/codex_cli.py`.

## Lifecycle

Added: one parser regression and versioned v156 proof artifacts. Modified:
the parser's repeated-Object grouping and active run metadata. Superseded:
v155 as the live continuation after its batch25 audit. Retired: the parser's
rejection of disjoint decisions solely because their Object groups were split.
Preserved: all v155 and older databases, failed and accepted receipts, actual
reported token accounting, and unknown earlier timeout usage. No schema,
migration, configuration, public API, flag, dual-read path or compatibility
reader changes. The producer and semantic compiler still use the same output
contract; only its grouping normalization changed. No temporary cleanup path
was added. Full membership and later source-first and downstream answer gates
remain open.
