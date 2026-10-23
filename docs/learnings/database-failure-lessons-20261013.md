# Database and run failure lessons — 2026-10-13

The user asks to save what the failed database/run experiments taught us, then aggressively remove
database copies outside actual recent working use. Save the lessons and original evidence pointers;
do not create another full backup of every obsolete copy. Preserve the existing run bundles,
requests, responses, reviews, failure logs and closed ledgers. This record consolidates observed
failure families; it does not claim that every experiment failed or that every historical failure
has a known root cause.

## Storage and operations

1. **A continuation clone is a full database copy.** Ordinary Alpen windows were changed to reuse
   their working database, but independent evaluations and restore verifiers still accumulated.
   An ancestry prune returning zero candidates does not mean the entire cluster is bounded.
   Inventory all copy families and retire completed copies. See the
   [first retention diagnosis](../plans/alpen-continuation-database-retention-20261006.md) and
   [October 12 retirement](../reports/database-cleanup-20261012.md).
2. **A full backup of every retired clone also consumes substantial storage.** October 12 removed
   122 databases containing 61.88 GiB but created 19.77 GiB of compressed copies; active experiments
   continued creating more databases. Under the new instruction, keep compact failure evidence
   and lessons, existing model/tool receipts and the small set of working datasets. Historical
   checkpoint names alone are no longer grounds to retain physical copies.
3. **File age, vacuum and administrative reads are not active use.** Frozen semantic clocks are
   also not wall-clock activity. Use current process configuration, current operators, recent
   actual run receipts and unfinished work. Protect the current MAIN import/source, its qualified
   dataset, the live preview and recent working Learning checkpoints. Check exact OID and clients
   immediately before PostgreSQL performs a deletion; never remove cluster files directly.
4. **Cloud-file stalls can turn maintenance into another storage/time problem.** Repository
   package and historical report reads stalled. Use the established offline environment, save
   metadata indexes before optional content reads, and avoid broad hydration of old files. Stop
   only the stalled maintenance process. A missing/unread source remains an explicit evidence gap.

## Recovery, authority and compatibility

5. **A process crash does not reset its consumed calls or Searches.** Reserve and fsync before
   transport; count unfinished physical calls conservatively across exact ancestry. Preserve the
   original request, frozen membership/context and failed arguments. Resume through native claim,
   admission and publication within the remaining original allowance. Do not relaunch an already
   attempted immutable bundle or repeat a successful native operation because an outer observer
   failed. Current import resumption preserves the batch1008 unfinished call and two consumed
   Search rounds. See the [current resumption plan](/Users/rachinkalakheti/fyralis-company-trial-alpen/alpen-customer-resumption-20261013-01/runtime-source/docs/plans/alpen-customer-resumption-20261013.md).
6. **A frozen runtime does not inherit later repairs.** Verify actual source hashes, active
   composition, migration/profile versions and rendered inputs before blaming the model or
   testing a repair. Original native Goal receipts needed explicit reconstruction for the current
   dedicated-customer format; missing frozen resources also caused qualification failure. Preserve
   the original evidence and versioned conversions. See
   [reconciliation recovery](../reports/reconciliation-live-20261013.md).
7. **Rejection proves containment, not successful use.** Issued handles, complete reads, current
   explanations, cited recommendation bases and access must remain valid. Expected mistakes need
   actionable feedback, explicit correction, accepted publication and exact replay within the
   authorized allowance. Preserve authorization/budget rejection controls. A scripted correction
   or one recovered batch does not establish lower failure incidence.

## Semantic quality and useful company understanding

8. **Accepted output can still omit a consequential mechanism.** Stage H preserved native
   mechanics but lost the DA delivery/watcher/ordered-submission lead in B1/H2. Generating a valid
   output is insufficient to establish its delivery or liveness. The observed trace shows lead
   selection and scope-preservation loss; it does not establish internal attention, context overload
   or a causal effect of the host optimization. See the
   [matched result](../reports/learning-redesign-stage-H-20261012.md) and
   [exact source/decision trace](../reports/learning-stage-H-dependency-trace-20261012.md).
9. **Contextual similarity does not establish identity.** B2 categorically mapped an ambiguous
   `deposit_requests` TODO to EIP identity without the historical definition/producer/call-site
   bridge. Preserve the plausible alternatives and missing evidence. Likewise, Object registry
   consolidation needs explicit State/history continuity, not name similarity alone. See
   [identity acquisition and its limits](../reports/learning-identity-evidence-seeking-20261013.md).
10. **Original source support must reach the actual model boundary.** Optional recall crowded out
    Goal author evidence in the founder-brief screen. Reserving existing bootstrap capacity for
    original support fixed that delivery boundary, but did not qualify the full live founder
    workflow. See [the source-starvation failure](../reports/goal-brief-live-20261013.md).
11. **Review the source before attributing a model error.** The August31 assessment date was
    prematurely rejected from creation time alone; its August31 edit supported the date. Unnecessary
    clarification calls followed. A later 500-character position ended mid-word, and Next failed
    `goal_next_basis_not_cited_in_answer` when its recommendation cited Evidence absent from its
    factual explanation. Keep the failed attempt visible; do not publish the rejected proposal.
    Sentence/citation correction tests do not prove successful live Next. See
    [the eight-call follow-up and explicit amendment](../reports/goal-brief-live-followup-20261013.md).
12. **More activity, shorter tool replies or faster SQL are not semantic or economic success.**
    A split-conversation candidate repeated work and timed out; Stage H host time improved while
    its full usage proxy stayed flat and quality floors failed. Cached context can dominate repeated
    input. Hold depth, model, data and budgets fixed; measure actual whole-pass tokens/time and
    semantic outcomes. Keep pricing proxies separate from actual billing. Preserve useful wallet,
    M2 and delivery findings in their saved accounts without promoting unqualified candidates.
13. **Ordinary uncertainty is not a workflow failure.** A qualified no-candidate account, missing
    source bridge or provisional inquiry can be useful. Completing a call or exhausting its budget
    does not resolve an inquiry. The model judges whether the underlying uncertainty is answered;
    the host checks authority, support, reads, publication and durability. Preserve the distinction.

## Proof and productivity

14. **Verify the change's actual boundaries and then stop.** Backend maintenance does not require
    unrelated UI enhancements, browser/Vitest work or infrastructure repairs. Documentation needs
    text/diff checks. Storage cleanup needs identity/client checks, saved evidence, catalog absence
    and intended reads of retained working data. Component tests, provider-free correction,
    live-model quality and production operation remain separate claims.

## Evidence retained before the October 13 cleanup

The compact inventory is stored in
`/Users/rachinkalakheti/fyralis-company-trial-alpen/database-cleanup-20261013-01/`:

- `failure-evidence-index.json`: database references, original failure/incident/semantic-review
  receipt paths and hashes, plus existing report paths. Completed and expected-fault tests are
  not treated as operational failure incidence.
- `database-failure-records.jsonl` and `native-repair-journals.jsonl`: readable current failure
  metadata and correction journals, without copying complete databases or embeddings.
- `archived-database-failure-records.jsonl`: selected failed attempt fields extracted directly from
  yesterday's dump copies without creating a restore database.
- Capture summaries explicitly record unavailable/nonconnectable sources. Older October1/6
  temporary deletion receipts are no longer present; their saved historical reports remain.

Full original tool/model/quality receipts stay in their existing bundles. This is a consolidation
of available evidence and reusable lessons, not an exhaustive new semantic audit of every old
transcript. Redundant database and dump removal receipts identify exactly which physical copies
are no longer available.
