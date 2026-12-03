# Goal fresh coverage latency repair — 2026-11-02

## Requirement and measured result

Lower complete Goal host time on the same retained Alpen data and identical native work. Preserve
every fresh current/historical authorization, coverage fence, frozen input, admission, budget,
publication and recovery boundary. **Matched scripted host: 53.987s → 52.034s, 3.62% lower.**
This is a modest improvement; remaining host latency is substantial and is not called solved.

| Complete operation / nested callback | Before | After |
| --- | ---: | ---: |
| Complete native Goal refresh POST host | 53.987s | 52.034s |
| Search callbacks, including expected exact-Search rejection | 13.016s | 13.187s |
| Submission/save/Gap→Next handoff callbacks | 21.272s | 19.580s |
| Original source callbacks | 8.490s | 8.491s |
| Fresh coverage SQL, nested across all phases | 5.579s / 34 calls | 2.717s / 34 calls |

Rows are nested, not additive. Both sides execute the same 17 actual MCP operations, 33 complete
original pages and native independent commits. Entire saved Gap release/input closure and Next
JSON match exactly without normalization; native arguments, statuses, page bodies and positions
match. Independent canonical cold comparison has zero differences. Same fresh command, fixed
application clock and one consistent seed snapshot; no completed-command no-op is timed.

This measures the core Goal HTTP refresh through native MCP with the retained scripted author,
SQL timing and cProfile overhead. It excludes fresh CLI/model inference, outer app/static serving,
browser and adjacent focus GETs. One matched pair is not production p95 or a universal saving.
The retained author still has its known marketing-versus-research channel-label error; answer
equality is not a new semantic correctness result.

## Affected paths and exact change

The existing owner is `PostgresReconciliationStore._assimilation_coverage`. Its current and legacy
coverage consumers feed Goal/Question preparation, saved-input reauthorization, turn checks and
the before/after publication fences. Inspecting the complete trace found 34 fresh scans; ten
answer checks in submissions cross genuine model/save/handoff boundaries. None is deleted or
reused across a boundary.

The old query called current document visibility for each eligible Evidence section. The new
query deduplicates eligible Evidence and candidate document keys within that same fresh query,
checks each current document head and entitlement once, and uses one escaped JSON tuple-key map
to test current-revision membership. Shared Evidence retains ANY visible active membership.
Join visible Evidence back to the original processing units, preserving route/job/batch
multiplicity, cutoff, counts, changed timestamps, digest and recovered-failure suppression.

An enforced-equivalent nonnull reassessment-command predicate also exposes the existing partial
index. Its equivalence follows the migration 009 CHECK; it does not suppress independent failures.
Current coverage uses migration 010's current policy, rather than frozen Search's different policy.
The new native test binds the canonical function body and compares every candidate visibility
result plus complete current/legacy aggregates, including the zero-result case.

No migration, schema/index, public contract, settings/limits, persistent cache, helper service,
background worker, prompt, frontend/browser or Learning algorithm is added. Modify one existing
runtime owner, add one focused test module and Make gate, and retain all 82 previous preservation
obligations plus the 83rd `goal-current-coverage-work`. No temporary compatibility architecture.

## Executed proof and rejected work

Retained-data read-only plans: 4,664 eligible Evidence → 2,580 sections → 268 candidate document
head/ACL checks → one key map. Current SQL 154.768ms → 62.434ms; legacy 126.543ms → 63.791ms.
Exact aggregate/digest equality holds for full, one-Evidence and zero-Evidence inputs. These
component timings motivated the full comparison; they are not substituted for its smaller gain.

Six targeted database-native cases pass: the new canonical-policy/work-bound case and four
parameterizations plus the independent-child case of explicit recovery. They cover principal,
group, private, ANY shared membership, cutoff, irrelevant/zero-document work, revision/inactive
head changes, withdrawal/restoration, all job/batch recovery pairings and a later failed child.
The new fixture initially lacked native document-route acknowledgment; its failed receipt is
preserved and the fixture now claims/acknowledges the real outbox. Seven acquired fixture
names/OIDs were archived before bodies ran and independently found absent afterward.

After both complete native publications, fresh cold reads pass. On the owned after copy, revoke
one uncited shared dependency: both saved closures reject access, Gap becomes unavailable and
Next rejects with the existing raw historical-inquiry conflict. Restore the exact original rights
and reread the exact saved results. The conflict remains unmapped to `GoalNextDenied`; this proof
establishes access protection and successful restoration, not a repaired HTTP denial contract.
All provider attempts are forbidden; no reviewer or real model runs.

Scoped Ruff/runtime Mypy, API snapshot, static 83-obligation preservation mapping and whitespace
checks pass. Direct native execution is recorded in `native-coverage-02.xml`; this is six passing
cases, not seven, and does not imply unrelated suites or global Learning/architecture are green.

Rejected: the index predicate alone saved less than one second over the complete flow; plain
inlined policy still repeated 2,580 document checks; a materialized-head join produced 688,860
rejected comparisons; one correlated candidate-bound variant regressed to 1,001ms. None remains
as an alternate runtime. The tuple-key lookup is escaped and cannot conflate document identities.
The preservation metadata initially named the wrong owning class; the checker rejected it and
the mapping was corrected to the actual owner without weakening an assertion.

File-only follow-up profiling finds remaining submission time in fresh authorization (~7.7s),
inquiry authorization (~4.4s) and Next initial State (~2.6s). Initial State SQL also costs ~2.4s
during initial preparation. These distinct reads cannot simply be deleted. No additional narrow
replacement with evidenced full-flow savings above two seconds was established in this pass;
speculative ranking/query rewrites were not introduced.

## Custody, replacement lifecycle and remaining gaps

One consistent pg_dump from the active pilot seeded an analyzed before copy, then an idle template
clone seeded after before either operation. Original object owners/ACLs remain. Completed copies
OIDs 610030606/610124504 were independently rechecked, had zero client backends and were normally
dropped. Three owned-before autovacuum workers were explicitly recorded; standard DROP handles
background maintenance. No client was forced off or manually terminated. Final name/OID and
backend checks show both absent. Remove the 5,929,242,764-byte seed dump after preserving compact
failure/success/tool/cold receipts; a full restore copy is no longer retained. Free bytes after:
41,747,779,584. All seven empty fixture identities are independently absent, without this pass's
historical-identifier gap from the prior repair.

Original Alpen/pilot OIDs 603662453/608569204 remain. All 102 older ledger files, latest live-call
usage and the Alpen pause hash are unchanged. Zero real model calls/new batches/reviewers,
automatic Learning/Work or employee contact. Dirty consolidated work is preserved; no branch,
merge, commit, app restart or serving promotion. All 2,003 qualified files matched the frozen
after candidate before final documentation/artifact additions.

Removed now: repeated per-section current document checks and needless full reassessment scan
work. Preserved: every fresh fence, authorization/recovery policy, original unit identity/digest
and old implementation guarantees. Remaining: 52s host, model/interactive latency, live semantic
quality, known channel-label error, Next denial mapping and broader production qualification.
No agreed deferral or temporary compatibility path requires a TODO edit. Current/Journey and the
material Decisions/Learnings were updated; no unrelated records or runtime were changed.

[Compact proof](../../artifacts/goal-save-latency-repair-20261102/proof-summary.json).
Private evidence: `~/.local/share/fyralis/qualifications/goal-save-latency-repair-20261102-01/`.
