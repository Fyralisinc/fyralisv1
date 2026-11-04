# Founder feedback and existing worker maintenance — 2026-10-17

## Result and requirement

The missing backend continuation is implemented through the existing core. A founder's factual
reply, outcome report or committed Decision can now be discovered by explicitly admitted maintenance,
processed through ordinary shared identity/assimilation, and followed by shared Goal assessment and
Next maintenance. Existing accepted action expectations can be evaluated automatically after relevant
authorized changes or a typed Goal review date. No second understanding engine or person-specific
interpretation was added.

The native controlled story proves an initial personal need → corrected factual reply → original
attributed Evidence → ordinary identity/State publication → shared reassessment → removal of that
need from both Home and Ask. A subsequent factual correction restores it. This is successful native
workflow proof with controlled semantic output, not evidence that real Alpen semantic coverage or
production operation is complete.

Engineering plan: [scope, inventory and lifecycle](../plans/founder-feedback-maintenance-20261017.md).
Receipts: `artifacts/founder-feedback-maintenance-20261017-01/`.

## Why the loop was incomplete

`refresh-gaps` only invoked the derived worker; Learning maintenance invoked that worker and then
research. Neither discovered and processed pending human feedback. Clarifications and observations
are correctly held for native identity processing. Committed Decisions are already author-bound and
identity-ready, but still require assimilation. The ordinary assimilation worker cannot consume the
held identity routes. An explicit source-ID runner existed, but maintenance did not invoke it.

The outcome service already froze accepted expectations, evaluated observations, retained history
and fed results into shared assessments. It had no automatic maintenance invocation. Consequently,
successful persistence of a report was not proof that the next useful founder view would appear.

## Requirement → affected paths → executed proof

| Requirement | Existing affected boundaries and repair | Executed successful interaction |
| --- | --- | --- |
| Human replies reach shared understanding | Human clarification/outcome/Decision Evidence → native route outbox → new internal `GoalFeedbackMaintenance` → existing `SharedIdentityBatchRunner` → State/publication/acknowledgement | Native clarification, Decision and outcome correction sources are processed by the helper. Original human text/author are preserved; closed-Goal feedback does not reopen or revise intent. |
| A mistaken authorized reply can be corrected | Clarification service checks exact Goal read and write grant before classifying question membership; HTTP returns safe409 instructions | Unauthorized request stays generic403. Authorized wrong-question request receives409; explicit correction succeeds and replay returns the same Evidence. |
| Personal attention reflects the processed fact | Existing change routing/Gap worker → current/history/Focus → personal Home and saved deterministic Ask | Pending input suppresses old guidance. Processed confirmation removes the need in both readers; later correction restores it. Goal version/ownership stay unchanged; three assessment states remain readable. |
| Accepted action follow-up is evaluated automatically | Existing `GoalOutcomeService`, exact Next input-change fence and typed Goal review date → new internal outcome maintainer → existing worker/composition | A real native acceptance alone makes no call. Relevant source processing causes evaluation, shared Gap refresh and Next preparation. Later withdrawn measurements change the outcome to inconclusive and reopen the expectation. No parent achievement is invented. |
| Failures and restarts preserve dispatch identity and pauses | Native batch membership/leases; outcome command journal/follow-up; worker timer ordering; operator stop conditions | Complete-before-ack feedback recovers without inference. Unfinished State publication requires explicit exact native recovery. Completed outcome semantic journals/follow-ups recover without repeated inference. Unresolved/indeterminate outcome failures block later polls and leave the due timer untouched; an explicit successful correction allows maintenance to finish. |
| Scope, privacy and budget remain authoritative | Feedback principal/compartments/owner/Goal checks; outcome source fences/authorizer; shared provider budget; `run_current` explicit admission | Other principal, private source, ungranted owner and unrelated Goal cannot be consumed. An inaccessible pending outcome report cannot suppress public evaluation. A denied metadata page cannot hide a later eligible native expectation. A shared one-call operator budget refuses the second stage before transport. |

## Implemented orchestration and admission

- `--process-feedback` explicitly admits canonical source processing in existing `refresh-gaps` or
  `learn` maintenance with owner scope. It defaults off and does not grant `GOAL` edits. Only the
  three existing attributed native human-feedback source families are discovered. Every related
  current Goal and the original Evidence are reauthorized.
- The helper processes one source at a time with stable native batch membership. Already identity-ready
  Decision routes use the existing frozen-route entry point. It never writes State directly or marks
  processing complete without the native runner's publication/acknowledgement.
- Existing outcome-owner authority explicitly enables `maintain_outcomes=True` on the shared worker.
  Old direct worker invocations remain assessment-only. The same service instance is composed into
  the runtime and worker. Owner scope must be a subset of the maintained Gap owner scope.
- Feedback precedes outcome/Gap/Next work. Pending feedback defers later stages; failed or ambiguous
  native batches stop for attention. Outcome evaluation runs before timer consumption and Gap/Next.
  Outcome failure stops later derived spending and, in Learning mode, independent research.
- Existing watch mode now also supports `refresh-gaps`, with the existing five-second interval,
  operator stop behavior, refresh limit and shared invocation spending ledger. New feedback arriving
  after startup is discovered. No new queue, daemon platform or scheduler was added.
- Outcome commands derive stable identities from the expectation, exact authorized change IDs and
  existing typed review date. Pending human reports wait for published native routing. Failed or
  indeterminate attempts are not silently redispatched. A completed semantic journal or pending
  follow-up can finish without a new model result. New relevant evidence can create a new generation
  after a known terminal failure; indeterminate provider work still requires explicit attention.
- Candidate metadata uses keyset pages, avoiding a false idle result behind an inaccessible prefix.
  Model attempts retain the explicit per-poll limit; total authorization/read work scales with the
  scoped expectation count. This is not a total read-count or latency guarantee.

## Proof receipts and limits

- `feedback-core/native-corrected.xml`:13 controlled native cases, including the complete Home/Ask
  correction cycle, Decision path and interrupted processing. `closed-native-author.xml` adds the
  later closed-Goal case. Compact original/source/batch/assessment receipts are retained beneath
  `feedback-core/native-proof-corrected/`; see `feedback-core/proof.md` for exact boundaries.
- `operator/operator.xml`:24 scoped operator checks for explicit admission/default denial, watch
  discovery, successful ordering, pending/failure/pause handling, shared budget and owner limits.
  `operator/closed-feedback.xml` proves the native closed-Goal processing case. Operator doubles
  alone are not the native source-processing proof.
- `outcomes/final-native.xml`:18 cases for the new outcome maintainer, worker failure/timer ordering, and directly
  affected Next change/authorization checks. `outcomes/source-helper-flow.xml` proves original outcome
  report processing/interrupted exact recovery, automatic evaluation, then corrected report processing
  through the new helper and reevaluation. Earlier source-flow and failed-fixture receipts remain.
- `native-correction-and-worker.xml`: actual HTTP wrong-question → explicit correction → successful
  persistence plus native worker failure → corrected retry → stored assessment.
- Ruff, scoped changed-module type checking and public contract snapshot checks pass. The broader
  transitive type check reports13 errors in seven files outside this change; script-wide mypy also
  retains two provider protocol mismatches. They were not repaired or used as blockers. No claim of
  repository-wide type correctness, frontend browser qualification or normal Vitest success is made.
- No paid model calls ran. All semantic test output is controlled; native PostgreSQL, authorization,
  identity tools, State publication, assessment storage and read boundaries are real.

## Failed approaches and retained corrections

1. Treating an issued human author as necessarily a State write target was too strong. The correct
   gate proves the canonical Person is issued and original custody is preserved; a human author does
   not have to receive a belief mutation.
2. Checking `identity_ready` after source publication incorrectly withheld outcome evaluation: native
   published routing is the processing completion boundary. The real source/recovery test caught this.
3. Returning idle on an unchanged failed outcome allowed subsequent polls to consume the review date
   and continue spending. Unresolved failure now remains a stop across polls. An actual explicit
   corrected evaluation must release the stop; rejection alone is not the recovery proof.
4. An initial fixed metadata prefix could hide later eligible expectations, repeating the existing
   denied-bootstrap-prefix failure family. Keyset metadata paging plus a native first-denied/later-
   eligible test now gates this path. Exact Next authorization/change bounds remain unchanged.
5. Test-fixture mistakes (frozen-scope observation widening, then a missing original source locator)
   were corrected using a native inaccessible ledger fixture. The actual observation endpoint retains
   its frozen-scope rejection. These are retained proof failures, not relaxed runtime rules.

## Replacement and cleanup lifecycle

- **Added:** two internal maintenance helpers and focused native/operator tests; this report/plan
  and compact proof receipts.
- **Modified:** existing runtime composition, Gap worker/result counters, `run_current` maintenance,
  shared Next change enumeration, clarification conflict classification/HTTP response, affected tests
  and the public API snapshot. Existing Next acceptance retains its first-visible-change short circuit.
- **Superseded/removed now:** the feedback-enabled operator's derived-only invocation; manual-only
  automatic outcome invocation gap; unusable authorized wrong-question403 classification; fixed-prefix
  candidate truncation and silent failed-outcome idle behavior in the initial implementation.
- **Preserved:** all existing evaluator/read APIs, default assessment-only worker behavior, source
  custody, authority, exact heads, budgets, native pauses/recovery, historical migrations, failed receipts,
  frozen previews/campaigns and other dirty-checkout work. There is no new persistence schema or migration,
  external API route, frontend asset, source adapter, background queue or compatibility subsystem.
- **Compatibility:** `--process-feedback` and explicit outcome maintenance are ongoing authority
  boundaries, not temporary dual architectures. Existing explicit source/outcome APIs remain deliberate
  operator/recovery boundaries. No obsolete producer or consumer was silently left on a replacement
  contract; maintenance callers and exported result snapshot are aligned.
- **Remaining cleanup:** no new temporary runtime or continuation database was created. Existing local
  preview retention uses its already recorded owner/gate; current active closures and all receipts remain.

## Remaining activation and product gaps

1. The running Alpen preview remains the frozen read-only host on5176, PID35123. This task does not
   enable canonical feedback writes or start a real maintenance worker. Activating the loop requires
   an explicitly scoped host/worker policy and a fresh bounded spending allowance. The closed six-of-
   eight assessment campaign cannot be reused; Ask's separate three remaining calls cannot be borrowed.
2. Real saved assessment coverage and the insurance compact-progress/mainnet intervention omissions
   remain as documented in the prior repair. Controlled output cannot qualify live interpretation or
   complete company coverage. No real-company correction/backfill was performed.
3. This is one configured operator/principal and invocation ledger. Multi-user service supervision,
   durable cross-invocation spending admission and a broad production reliability claim are unproved.
   Unfinished native batches retain explicit recovery because the receipt cannot distinguish a crash
   from a human pause.
4. Natural-language evaluation horizons remain semantic context, not parsed automatic schedules.
   Automatic timing uses only existing typed Goal review dates; external message delivery and durable
   handoff tracking remain outside this change.
5. Shared blocker understanding, durable handoff tracking and historical Person–Goal participation
   correction remain the user's explicit separate deferrals. No new subsystem is introduced for them.

`preservation.json` rechecks the exact Alpen database OID and complete Goal/State version hashes,
every saved Ask allowance/receipt file, the closed assessment budget and unchanged preview process.
All match the before receipt. No real worker activation, paid calls or held-run resumption occurred.

## Records

Updated current position and appended journey, decisions and reusable lessons. Existing TODO
qualification entry records that this engineering continuation does not resume the closed live
campaign. Historical entries and explicit deferrals remain intact.
