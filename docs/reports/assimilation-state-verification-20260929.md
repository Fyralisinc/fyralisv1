# Assimilation state verification — 2026-09-29

## Purpose and limits

The user paused Alpen and requested a systematic check of system states rather
than another cycle of live failure, narrow patch, and restart. This work uses
synthetic responses and saved checkpoints. It does not review model answers,
make new provider calls, or resume the live worker or heartbeat.

An unbounded language system has infinitely many possible inputs. The executable
boundary here is finite contracts and transitions: valid work must finish;
invalid or unauthorized work must stop without partial writes; interrupted work
must resume without duplicate effects or avoidable inference. Passing this gate
is not a guarantee of perfect model judgments, no infrastructure failures, or
zero future repairs.

## Why earlier verification missed problems

1. **The tests did not consistently exercise the connection between components.**
   Batch 87 fixed the first catalog page to 50, while the later host completion
   lookup retained its default of 20. Each function could pass in isolation;
   batch 104 failed when 27 entries crossed that mismatch.
2. **Host knowledge and model delivery were treated as equivalent.** Exact Object
   lookup loaded existing State into the host, but the native MCP lookup result
   omitted the refreshed context. The model could finish without seeing it.
3. **Repair tests covered small examples.** The repair schema and host limited
   edits to eight even when more affected rows had already been selected. A Goal
   ADD with new same-owner context was forced into a revision even when the
   model judged it a distinct pursuit.
4. **Partial integrations and stale tests accumulated.** Committed callers used
   retired constructor arguments; a lazily imported helper was missing from the
   package; an unused alternate batch mode depended on an absent module. Some
   tests still demanded removed semantic heuristics and old protocol fields.
5. **The proof claim exceeded the gate.** Focused passing tests established the
   specific fix. They did not establish that all other combinations or active
   composition paths were correct. Live batches consequently served as costly
   integration discovery.

These are engineering and verification gaps. Additional prompt wording would
not fix the catalog, delivery, import, SQL, or recovery problems.

## Corrections

| Confirmed issue | Change and proof |
| --- | --- |
| Complete catalog followed by a smaller host lookup | Host completion requests the existing 50-item page; real PostgreSQL catalog/lookup/admission tests cross 0, 1, 19, 20, 21, 27, 49, 50, 51 |
| Object lookup withholds already loaded State | MCP lookup attaches the existing context delta before returning; real native-tool tests update or preserve State in one scripted session, retain read-only identity lookup, and avoid repeated context |
| Eight-row local repair ceiling | Schema and host use the selected row set; 1/7/8/9/20-row cases, identity locators through 100, and 100 generated edit sets preserve all unselected rows |
| New same-owner Goal context forces an ADD to become a revision | Local review may retain the ADD or revise an issued same-owner Goal; foreign targets/owners still reject and full admission follows |
| Current entry points use a removed batch constructor argument | Update CLI, qualification scripts and integration fixtures; native command and duplicate-replay tests exercise the current constructor |
| Missing question-selection helper and unavailable alternate runtime | Include the existing helper required by current callers; remove the unused incomplete `rebased` mode and its sole provider entry point; static local-import and source type checks detect this class earlier |
| Document outbox conflicts do not match its partial unique index | Use migration 009's index predicate; document ingestion and idempotence tests exercise actual PostgreSQL |
| Learning advertises callbacks and arguments absent from its core | Restore its current single-round Search contract; remove the unsupported explanation tool, Search arguments and obsolete prompt keywords; typed callbacks and actual MCP integration checks cover the adapter |
| Local MCP initialization/cleanup can leak its listener or mask the original failure | Load configuration before the readiness deadline; retain the primary failure and always release the listener; fault tests and actual local MCP sessions cover both sides |
| Default prompt identifier and public snapshot lag the active wire | Match the existing compact envelope version; refresh the current public snapshot and verify package installation outside the checkout |

## State and transition coverage

The detailed inventory is in
[the plan](../plans/fyralis-v1-assimilation-state-verification-20260929.md).
The following tests are executable evidence, not a claim of exhaustive natural
language coverage.

| State family | Expected invariant | Primary coverage |
| --- | --- | --- |
| Empty/duplicate/oversized/mismatched input | Reject before model calls, batch creation or identity work | `test_invalid_batch_membership_stops_before_provider_or_durable_work`; frozen-membership/order tests |
| Existing/new/ambiguous/unresolved identity and reference forms | Use only authorized issued candidates; mechanically equivalent issued references need no repair; preserve uncertainty | atomic joint validator, identity repair prevention, source passages and native wire suites |
| Candidate/catalog paging and threshold crossings | Retain prior issued items; completeness is scoped to the actual page/name; no false review credit | real catalog composition suite; namesake paging at 66/129; shared lookup past 128 |
| Lookup exposes existing State | Deliver that State before either an update or no-change decision | `test_existing_state_precedes_even_no_change_judgment` through real MCP |
| Late direct/indirect State or Goal context | Review affected saved decisions only; preserve siblings and retain canonical validation | atomic context review and native joint repair suites |
| Invalid identity/State/Goal/Investigation proposal | Exact diagnostics; no unauthorized or partial joint publication | atomic validator, semantic repair, Goal safety and Investigation suites |
| Small/large/mixed local repairs | Only selected rows change; ordering does not affect the result; duplicates/unselected edits reject | `test_joint_repair_gate.py`, including deterministic Hypothesis cases |
| Crash at publication boundaries, including repeated crashes | Roll back identity, State, Goals and routes; reuse the saved proposal | atomic fault tests; `test_system_soundness.py`; repeated saved-candidate recovery |
| Expired/replaced ownership and worker-thread callbacks | Renew only current ownership; a stale owner cannot publish or release its replacement | real PostgreSQL ownership and host-sleep tests |
| Access revocation and hidden references | Reauthorize context and receipt replay; reject unavailable support | shared-context revocation, Goal lookup/replay, identity privacy suites |
| Provider unavailable, malformed output, timeout, lost acknowledgement | Preserve diagnostics/checkpoints, bound retries, do not silently duplicate inference | provider and workflow recovery suites; actual MCP lifecycle tests |
| Completed replay | Same durable effects and routes, no new model call | native current command, atomic batch and saved-checkpoint replay checks |

## Repeatable verification

`make test-assimilation-gate` runs source type checking, architecture/import
checks, public contracts, and the focused cross-component pytest suite. Test
processes refuse to launch the live Codex executable. Each PostgreSQL test gets
an independent disposable database cloned from a session-local migrated schema;
upgrade tests still build their requested historical schema from empty storage.

The existing CI already runs the broader `make check`. Updated tests now cover
the current contract instead of requiring retired source-type classification,
literal lexical grounding, mandatory pairwise review acknowledgements or the
removed 1,980-character State ceiling. Negative tests for actual authorization,
issued handles, ownership, support completeness and atomicity remain. This work
does not reintroduce those removed semantic rules.

`scripts/verify_assimilation_checkpoint.py` replays one saved proposal in a new
uniquely named database with inference forbidden. It checks exact route changes,
unchanged effects on duplicate replay, and an unchanged source checkpoint. The
original bundles, databases and all successful/failed verification receipts are
preserved. Semantic-review requirements are not waived to get a green result.

## Saved-case proof

Artifacts are outside the repository in
`/Users/rachinkalakheti/fyralis-company-trial-alpen/assimilation-state-gate-20260929`.
The reports include runtime hashes, code/diff identity, source checkpoint digest,
provider-call count, publication and duplicate-replay results.

| Saved case | Result | Provider calls | Wall time |
| --- | --- | ---: | ---: |
| V21 batch 104, final runtime | Exact 12/12; source and duplicate replay unchanged | 0 | 163.959 s |
| V19 batch 100 | Exact 12/12; source and duplicate replay unchanged | 0 | 119.884 s |
| V16 batch 87 | Exact 16/16; source and duplicate replay unchanged | 0 | 107.239 s |
| V15 batch 80 | Exact 12/12; source and duplicate replay unchanged | 0 | 100.317 s |
| V20 batch 103 negative control | Correctly refuses to waive new semantic context | 0 | Preflight only |

The final batch-104 replay is in `replay-104-final/report.json`. It also records
zero attempted provider calls. Its runtime file hashes identify the final source
candidate; the earlier replay and all diagnostics remain preserved.

The focused gate passed **289 tests in 336.52 seconds**, including source type,
architecture and public-contract checks. The installed wheel passed its check
outside the checkout (`package-qualified.log`). Ruff formatting/lint and Git's
whitespace check passed.

All **2,510 current tests** have passing receipts across the complete run and
targeted correction rerun. The three full-suite shards ran concurrently, with
the longest taking 925.86 seconds: 2,508 passed and two test defects surfaced.
The Search fixture expected the old prompt and omitted the now-required prior
State evidence; it now checks the actual delivered evidence and searches for a
separate comparison record. The UTF-8 diagnostic test mistook `caf` in a random
correlation ID for leaked `café`; it now forces that ID and checks the complete
private value. Both corrected tests, together with the other 18 provider
diagnostic cases, passed. No runtime code changed after the full suite started.

`final-regression/qualification-summary.json` records all 2,510 unique cases,
the original failures and final passing receipts. `qualified-code-manifest.json`
records the resulting source/test hashes. The final replay's runtime hashes
match that candidate exactly. These results do not claim a single clean initial
full-suite invocation or a live semantic-quality test.
The final local-main commit and tree are recorded in `closeout.json` beside
these qualification artifacts.

## Lifecycle and operating state

Added: focused/generative composition tests, local-import detection, provider
launch guard, provider-free replay command, the missing current helper, and these
verification records. Modified: the demonstrated runtime boundaries and their
active CLI/test consumers. Retired: the unused incomplete alternative batch
mode, unrelated eight-row repair ceiling, obsolete constructor calls and stale
assertions for retired semantic heuristics. Preserved: current native saved-batch
contract, frozen membership, access and canonical admission, historical SQL,
failed bundles, model responses and receipts. No new migration, product flag,
background service or deferred compatibility path was introduced.

No change to `todo.md` is needed: no implementation cleanup has been explicitly
deferred. Current position, journey, decisions and engineering lessons record the
new verification boundary. Alpen and its monitor remain paused. The qualification
clones are not new continuation workers.
