# Learning operational-invariant hardening — 2026-10-30

This implements the mapped source-continuity, contract-delivery and accounting fixes using
existing owners. It does not establish a zero-repair model, a successful two-million-token
Learning pass, a hard in-flight token ceiling or production readiness. No paid/company calls
or original Alpen continuation are part of this work.

The integrated candidate passes `make test-learning-audit`: 285 tests, 7 warnings, 445.81 seconds.
`candidate-gate-match.json` compares 1,682 executable candidate files with zero drift for that run.
A later scoped fix removes redundant original authorization. Its 11 reference-control cases pass,
followed by 62 affected native/publication/recovery/replay cases with no failures or skips in
209.90 seconds. `candidate-final.json` shows the same 1,682-file inventory differs from the
integrated candidate only in `codex_cli.py`, the append-only reference test module and the
reviewed manifest. The final source change does not inherit an unexecuted full-gate result.

## Why the prior audit missed the failure

The earlier tests checked useful component properties but supplied a helpful action policy.
They reread current handles in each Goal phase, checked that support IDs entered a request
before source packing, and proved token-overrun interruption rather than affordable successful
completion. Those actors bypassed the actual failed transition: already read Gap support,
optional capability-source pressure, then immediate Next using the former source handles.

The new oracle names the three required canonical sources independently of the packer's
selection. The native actor uses emitted records and deliberately performs no Next Search/read
to repair the host's handoff. Mutation checks restore the old source order or old reader only
inside separate proof processes; both fail the corresponding continuity witness without a model.
This closes those observed blind spots, not every possible semantic discovery or budget failure.

## Requirement → affected paths → executed proof → remaining gap

| Requirement | Existing affected owners | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| R1: required Goal support survives optional-source growth | `GoalNextService.prepare`, bounded Goal preparation, source fitting, native catalog | Two full native cases publish a capability with 13 canonical source IDs, then preserve the 3 known Gap sources in immediate Next at the unchanged 10-source/60,000-character bound. Restoring optional-first order fails the new witness before helpful rediscovery. Actual Alpen read-only preparation delivers all 3 known sources. | A required set that itself exceeds the existing bound is not made universally addressable. |
| R2: fully read immutable originals remain usable across Gap→Next | Answering original reauthorization, Goal session, native read state, current packet aliases, parser, current authority and canonical writers | Eleven final reference-control cases prove reuse, partial cursor continuation, foreign/changed/revised sources, unread support, invalid-packet rollback, source-local work and authority withdrawal/restoration with successful correction. Full native cases publish and cold replay; one withdraws current source authority and restores it before completion. | This is a bounded set of observed transitions, not every ACL/concurrency policy or real-model decision. |
| R3: unchanged contracts are not resent, but changed/fresh contracts arrive | Learning combined selection/preparation, publication-review preparation, native schema delivery | Resource tests cover actual SDK schema delivery, unchanged repetition, changed capability-review requirement, publication-review repetition and first delivery in a new session. | Less delivered schema text does not establish a full-model token or semantic-quality bound. |
| R4: work diagnostics do not replace actual token accounting | `ConversationBudget`, production `AskCalls`, local subprocess transport and saved usage replay | Exact 133-event replay preserves 3,726,386 input tokens, including 3,601,920 cached tokens, without duplicate charge. Local-process success/overrun tests retain charges and block retry. Resumed and parallel unattributed context work is explicitly incomplete/current-host-only. | Backend usage arrives at contact completion; exact per-inner-request usage, hard in-flight enforcement and actual completion below 2M remain unproved. |
| R5: actual native Learning→capability→Gap→immediate Next completes and cold replays | Native MCP callbacks, current capability/Goal writers, release receipts, fresh-process recovery | Two actual native integration cases complete expected correction, capability and Goal publication, then replay research, capability, Gap and Next in a fresh process with no providers/writes and 143 unchanged scopes. | Injected native decisions prove mechanics and preservation, not live-model quality, production reliability or complete-operation latency. |

The resource modules pass 12 focused cases; the final reference module passes 11; the composed native
module passes 2. The integrated gate passes 285 cases on the matched candidate. After the final
scoped authorization change, 62 affected cases pass, including both support-pressure/authority
composition cases and cold replay, standalone/shared SDK Goal flows, original prerequisites,
unified/pending Goal callbacks, transaction rollback and lost acknowledgements. Its five warnings
are distinct from the earlier integrated run's seven warnings; neither run has failures or skips.
These overlapping runs are not added into a claimed distinct test total.

The two new source-local tests first fail in 0.36 seconds, then all 11 reference cases
pass in 0.72 seconds after the fix. The prior seven test functions/helpers remain byte-identical;
the final module adds only the new two-source fixture and work-count/correction cases.

## What was removed and what remains necessary

- Required Goal/feedback sources precede optional capability sources in current Next preparation.
  The current writer is Next v14; v13 saved inputs remain decodable and are not rewritten.
- Prior original reads are retained by canonical Evidence ID, immutable content and progress.
  A valid current packet binds the old reference to its currently issued handle. A prior token
  alone grants no access. New/changed identities, content or revisions require the appropriate
  fresh read; partial reads retain their exact cursor.
- Unchanged publication schemas are not repeated in ordinary or publication-review preparation.
  Changed schemas and the first contract in a fresh session are delivered before authoring.
- Existing accounting now reports host-local cumulative context work separately from charged
  usage. The saved trace has 989,497 visible bytes but 23,129,807 cumulative tool-context bytes;
  neither value is substituted for actual reported tokens or used to raise an allowance.

The final independent review also found an avoidable authorization chain: each original page
freshly checked all earlier read originals and then checked the requested original again.
For N sequential originals that adds N(N−1)/2 unrelated prior-source checks; later pages repeat
the same broad checks. An unrelated previously read source's revocation could block reading a
different still-authorized source. The scoped replacement now reuses the current
validated read view; freshly authorize the requested page; on submission, freshly authorize actual
factual/structured support and mandatory human feedback. Cross-scope identity binding remains fresh.

That is not permission to remove full dependency validation. Canonical admission/release and
saved receipt reauthorization retain the full recorded input closure, including relevant uncited
read dependencies, current versions, source rights, State and existing-Goal comparisons, atomic
writes/acknowledgements, correction and rollback. Reading one permitted page is a different
boundary from admitting or releasing the complete answer.

No service, reviewer, cache framework, dependency registry, SQL schema/migration, frontend,
feature flag, second writer or token-allowance change is added. The source read ledger and aliases
remain conversation-local. Scientific stored protocol remains v50; current instructions are v71.

## Consolidation and native gate

All 53 guarantee IDs and all 350 prior target/assertion/rejection/setup/finding mappings survive.
The existing `learning-audit-closure` guarantee now has 91 witnesses, with 379 across the manifest.
The reviewed changes to old native test helpers retain delivered immutable source text and follow
host-issued aliases instead of rereading completed originals. Their old assertions are identical.
Repeated-selection assertions retain exact seed acknowledgements and the existing time-budget
metadata; empty/error cases retain exact elapsed/remaining checks. The original authorization
test port now returns canonical `EvidenceId` rather than `None`.

`make test-learning-audit` retains every previous path and adds the four invariant modules plus
the changed original-prerequisite module. Its type checks add the two changed typed boundaries.
`make consolidation-check` and the scoped whitespace check pass. That check is static preservation;
the separate `audit.xml`/`audit.log` record the 285-case integrated execution. No unrelated suite is
repeated to qualify the later source-authorization boundary change.

The final scoped type check passes all seven changed runtime modules. Scoped Ruff passes the
six selected runtime files and eight affected test files. Whole `runtime.py` lint separately
reports eight diagnostics that exactly match the before-bytes, with zero new diagnostics;
`runtime-lint-comparison.json` records that comparison. They are not silently called a green
whole-file lint result or repaired as unrelated work.

## Existing-data proof and custody

The narrow Alpen proof runs actual current `GoalNext.prepare`→initial answering preparation on
the retained existing copy under server-enforced read-only access. It has 23 source candidates,
delivers 10 bodies including all 3 independently known required IDs, and completes in 5.818 seconds
with 706 statements, no row locks, providers or writes. It does not run a semantic pass, publication
or complete-operation performance qualification. Tiny fixture timing also does not prove scale.

No new full Alpen copy is created. The native cases use tiny owned fixtures and fresh-process
replay. Final custody confirms all 62 logged owned fixture names and every `fyralis_test_` prefix
target are absent. Original
data, retained failed evidence, frozen runtimes, held/exhausted budgets and human pauses remain
protected. `protected-after.json` rehashes all 10,238 previously protected existing files with
zero drift in 1.722 seconds. The separate `source-preservation-after.json` verifies all 25 source
scopes and 14,195 unique older protected files, and `pauses-after.json` verifies 97 table scopes
across four paused databases. These are separate preservation comparisons, not an inferred
combined unique-file count or a replacement for final-candidate runtime proof.

`final-custody.json` additionally compares all 1,682 final executable candidate files with zero
drift. Its catalog check is server-read-only, with zero DDL/providers. The retained databases have
their same OIDs and zero clients:

| OID | Current use and retention basis |
| --- | --- |
| 590918131 | Paused original Alpen source; the human's unchanged-data/pause constraint remains. |
| 599826063 | Existing failed qualification evidence, retained under the original-data constraint and its recorded per-run cleanup gate. |
| 600738351 | Existing failed qualification evidence, retained under the original-data constraint and its recorded per-run cleanup gate. |
| 601329092 | Actual saved citation/accounting reproduction used for this work; preserve the failed qualification and its existing retirement gate. |

The receipt records their exact names/sizes and 10,776,870,912 free bytes (about 10.04 GiB).
This task does not create a backup or authorize retirement of those protected existing copies.

## Explicit open requirements

1. Actual full real-model completion within the unchanged 2M input allowance and first-attempt
   semantic publication. No model call was authorized for this work.
2. Hard in-flight token enforcement or precise inner-request attribution when only terminal
   backend usage is observable. Context bytes cannot supply either guarantee.
3. Universal addressability when required support alone exceeds 10 originals/60,000 characters.
   Ordinary Search may rediscover some omitted sources; there is no guaranteed direct catalog
   for all omitted required sources. No fake preview body or new registry is introduced.

The named provider-free implementation/proof work is complete. This does not close the three
live-model, token-observability and required-source capacity requirements above.

## Proof artifacts

All paths below are under `artifacts/learning-invariant-hardening-20261030/`:

- `reference-agent/receipt.json`, `receipt-v2.json`, `work-red.log`/`work-fixed.log` and
  `mutation-legacy.log`: source/authority/correction cases, exact source-local work and old-reader
  negative control. The two-case supplement is separate from the earlier integrated run.
- `resource-agent/proof.json`: schema delivery, saved counters, actual local process accounting,
  resume and parallel diagnostic-coverage cases.
- `native-agent/proof.json` and `priority-mutation-proof.json`: complete native composition,
  independent canonical source oracles, cold replay and optional-first negative control.
- `alpen-read-proof.json`: the actual existing-data read-only source-selection measurement.
- `consolidation-mapping.json`, `consolidation-final-mapping.json`, `gate-makefile.patch` and
  `review-agent.md`: exact reviewed assertion/fixture mapping, append-only two-case supplement,
  preserved gate paths and independent limits.
- `protected-after.json`: zero drift across 10,238 previously protected existing files.
- `source-preservation-after.json` and `pauses-after.json`: source/older-file and paused-database
  equality; `runtime-lint-comparison.json` distinguishes eight unchanged lint diagnostics.
- `final-custody.json`: final 1,682-file equality, 62 retired fixture names, no remaining fixture
  prefix, exact retained database identities/current use and free space.
- `audit.xml`, `audit.log` and `candidate-gate-match.json`: 285 integrated cases on the matched
  1,682-file candidate.
- `final-native.xml`, `final-native.log` and `candidate-final.json`: final 62-case affected native
  proof and the three deliberate changes relative to the integrated candidate.
