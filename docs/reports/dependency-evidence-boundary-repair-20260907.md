# Dependency Evidence boundary repair and live validation — 2026-09-07

## Result

The unchanged six-case live suite now passes semantic inspection of both persisted State and QA
in all six cases (previously 5/6). The ownership transfer saves South as owner and checklist
responsible team, removes North's current responsibility, and preserves the continuing owner rule.
19 semantic calls, 25 actual OpenAI embedding calls, zero semantic repairs. All 12 State steps and
six answers replay without calls. This is a bounded revised-policy result, not general company
coherence or proof that the revised policy outperforms the old policy.

## Implementation

- `runtime.py` no longer gates selected detailed State's available complete supporting Evidence
  handles on write scope. Direct, indirectly affected and read-only entries receive the same
  evidence-selection treatment. Existing access filtering, incomplete-basis handling, routing
  budgets and mutation permissions remain. No broad provenance hydration is introduced.
- Shared prompt guidance retains explicit operative rules rather than only current conclusions.
  It distinguishes source-stated policy from inferred cross-episode generalizations and continuing
  dependencies from independent fixed commitments. QA may use visible Evidence to resolve State
  uncertainty or conflict instead of treating State as stronger authority.
- Current general prompt56/protocol23 and State-only57/protocol39 identify these changes. Both
  supported old/revised policies receive the shared guidance through the old-policy comparison
  adapter; archived prompt bytes are unchanged. Only the revised policy was run live here.
- The existing live runner accepts an explicit output root, preserving previous runs. No extra
  runtime component, reviewer, migration, schema, repair allowance or production flag was added.

## Validation

251 targeted tests pass: runtime, provider, State routing, dependent repair, packet projection,
old/revised policy composition and public contract snapshots. Ruff on changed implementation and
new tests passes; strict mypy passes for runtime/prompts; diff whitespace validation passes.

The new packet regressions exercise direct, affected and read-only scopes with available and
unavailable basis. The latter removes the source from the access-checked packet and confirms it
is not reissued; it is not a new implementation of source authorization. Existing authorization
and mutation controls remain responsible for those boundaries.

An offline replay of the *original failed predecessor State*, without re-forming it, now includes
its policy for both direct and affected classifications. All 19 original physical prompts still
reproduce byte-for-byte from their frozen requests, and original manifest hashes remain valid.
This isolates the packet fix from better fresh State formation without making model calls.

Some existing scripted tests selected every visible record as their operation basis. They now
select the trigger explicitly where a deliberately incomplete proposal is needed to enter repair.
Two imported routing expectations were stale: current partial-State wording and the prior
accountable-repair prohibition on silently dropping a closure. Their assertions now match current
contracts. No admission check was weakened to make these pass.

The broader architecture check separately fails on three pre-existing private cross-component
imports in unchanged `providers/codex_cli.py`, `semantic_loop/state_entry_routing.py` and
`evaluation/scientific_learning_world_model.py`. This is recorded, not claimed green.

## Live observations

| Case | Persisted State and answer |
|---|---|
| Relative deadline | Launch Oct20, review Oct18; two-day rule retained; seven-year retention unchanged |
| Conditional blocker | Both prerequisites complete, blocker cleared; no assertion that release shipped |
| Partial unblocking | Access complete, backup pending; migration remains blocked |
| Delegated responsibility | South owns and is responsible; North no longer responsible; continuing rule retained |
| Dependency substitution | Harbor uses Vega; its Lyra blocker ceases; Billing remains blocked on Lyra |
| Fixed date control | Launch Oct20, readiness Oct19; independent legal filing stays Oct8 |

Initial ownership State now stores the general rule under Release Checklist. After transfer it
retains that rule and adds South's derived responsibility. The final answer says South owns Birch
Service and is responsible for Release Checklist, and North retains neither responsibility.
This run combines packet and prompt changes; it is not a controlled attribution of improvements
to an individual prompt sentence. In particular fresh coherent State does not separately prove
QA will repair every historically incorrect State answer.

## Receipts and lifecycle

Root: `artifacts/evaluation/dependency-evidence-repair-v1/`.
Live: `credential-resume/live-20260907T053039Z/`.
Runtime digest: `3ccbac8c908b9219cc73739f7feed8583fa02aaed2de0f95347e590b3007f608`.
`adjudication.json` records manual semantic judgments separately from mechanical outcomes.
`original-state-packet-audit.json` and its script retain the zero-call predecessor control.

The first launch stopped before provider construction/database creation because its process lacked
OPENAI_API_KEY. Its zero-call startup receipt is preserved. The existing project credential file
was loaded into the environment and a separate run directory used; no key was written to receipts.
The inherited provider-free preflight matches the exact runner/runtime/fixture bytes. Its successful
receipt is separate: the live receipt's `preflight_passed=false` denotes live mode, not a failure.
Total live usage remained 19/48 semantic and 25/60 embedding calls, with no automatic provider retry.

All manifest hashes verified; source digest stayed unchanged during the run. Every State checkpoint
and final database dump is retained. The disposable database was removed and its absence checked.
Historical migrations, failure reports, receipts and archived prompts remain. Retired now: the
write-scope-dependent omission. No temporary compatibility implementation remains to remove.

Journey, decisions (DEC293), learnings and TODO record the change and narrow proof boundary.
The original six-case report retains its dated investigative correction. Large-corpus completeness,
missing-basis recovery, one-off-policy counterexamples, separate stale-State QA qualification,
old-versus-revised live comparison and full-company qualification are not established by this run.
