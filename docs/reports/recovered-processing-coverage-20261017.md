# Successful reassessment and saved-goal recovery — 2026-10-17

## Result and requirement

**The two withdrawn Alpen assessments are readable again on the isolated preview at
http://127.0.0.1:5188/. Insurance retains its exact existing assessment and Simanta action.**
This fixes shared current-processing accounting; it does not regenerate or manually edit a conclusion.
Zero new model calls, company-data writes, database copies or paused-run continuations.

Requirement: an explicitly linked, successfully processed and acknowledged source reassessment
must stop its original terminal failure counting as unfinished work. Preserve the failure receipt,
unrelated/pending work, source privacy and all other saved-answer authorization. Existing saved
assessments must remain readable under the corrected accounting without invalidating unchanged
Question replay or weakening new issuance.

The [preceding audit](founder-agenda-coverage-audit-20261017.md) identified exactly one added unsettled
unit in the isolated copy: the failed original historical-source reply batch. Its explicit replacement
had already completed. No new founder reply or decision is claimed in this repair.

## Affected paths and smallest implementation

| Boundary | Existing producer/consumer | Change or preservation |
| --- | --- | --- |
| Explicit recovery issuance | `app/source_reassessment.py:stage_source_reassessment` | Preserved: only visible original unguarded Assimilation routes; immutable same-Evidence ancestry |
| Native processing | Singleton jobs, plural batches/members, route acknowledgement; `SharedIdentityBatchRunner` | Preserved: existing status, retries, leases, membership and receipts; no new writer or worker |
| Current coverage | `workflows/reconcile.py:PostgresReconciliationStore` | Exclude only original failed job/batch units with exact published replacement ancestry and complete replacement job/batch processing |
| Original accounting | The same access-filtered coverage query | Temporary `legacy_coverage` read for immutable version1 receipts; no second writer |
| Fresh Question release | `answering/service.py:_ask` and `QuestionReleaseReceipt` | Explicit receipt version2; existing fingerprint format and strict start/final coverage fences preserved |
| Saved Question authorization | `QuestionAnsweringService.reauthorize`, both coverage fences | Version1 may match corrected current coverage or the exact original accounting scope; version2 requires corrected current coverage; unknown versions rejected |
| Derived consumers | Gap publication/current/history; Next/current/accepted/historical; Outcome/evaluation; clarification validation; saved Question consumers | All continue through the shared complete-input authorizer. Their historical `require_current_coverage=False` behavior stays unchanged |
| Product wiring | Goal Focus, actor-filtered personal Home and saved-attention Ask | Unchanged frontend/native contracts; qualify by real HTTP saved reads |

An acknowledged original alone is insufficient. A pending, retryable or failed replacement cannot
clear it. A complete replacement without native acknowledgement cannot clear it. A failed later
child on the same Evidence remains unfinished. The original must itself be terminal failed;
unrelated/running/retryable original work is not erased. Current document/source authority and
compartment filtering remain in the native visible-unit boundary.

All complete input/source/Object/State/snapshot/answer-digest/Goal-history checks remain. Compatibility
compares the entire access-filtered coverage object, including scope hash, pending IDs, complete flag
and note. Matching a generic note alone is never sufficient. No person name or company-specific
condition occurs in application code.

## Correction caught before publication

The first unpublished proposal put a v2 prefix on Question coverage fingerprints. Saved reads
passed, but an added native **unchanged-context old Question replay** failed with
`SemanticRunConflict`: the format change altered frozen semantic input identity.

Use the already-existing release receipt version instead. Fresh receipts explicitly use2;
missing/historical versions still decode as1. The fingerprint format and semantic journal remain
unchanged. The exact failed replay now completes without another controlled provider turn. The
original proposal, frozen source and failed gate remain in the root artifact bundle; only the
separate `v2/runtime` was published.

This also preserves both real historical cases: audit/mainnet match corrected coverage, while
insurance was issued with the old extra-failure scope and needs the exact original-accounting
read. Simply subtracting the recovered failure would have withdrawn insurance.

## Executed proof

### Controlled native mechanics

- All four original-job/batch → replacement-job/batch combinations: failed original → staged
  pending replacement → retryable error → explicit second attempt → complete before acknowledgement
  → acknowledged success. Coverage clears only at the successful end; original receipts compare equal.
- A private-source variant leaves public corrected and original-accounting scopes unchanged.
  A later failed child on the same Evidence remains unfinished. The existing acknowledged-failure
  and retryable/private-batch gate also passes.
- Actual `SharedIdentityBatchRunner` completes a staged replacement through native identity/State
  publication and route acknowledgement; current coverage clears, the original failed batch stays
  equal and idle replay makes no new controlled provider turn.
- Real Question issuance under old accounting produces both historical receipt cases. Both recover;
  fresh version2 is strict. Source revoke → rejection → restore → successful same saved read passes.
  A genuinely new pending source inserted during authorization is caught at the second coverage
  fence, then blocks all affected saved reads. Version/answer/principal/source-descriptor controls pass.
- Unchanged-context old Question replay, current receipt replay and JSON roundtrip/exact source
  descriptor recheck pass. Controlled providers prove mechanics, not model interpretation quality.

Executed gates: `scoped.xml` for unchanged workflow coverage; `receipt-version-replay.xml` and
`final-authority.xml` for the final service. The final workflow module is byte-identical to the
one exercised by the workflow gates. Selected-source mypy (three files), Ruff (five files) and
scoped whitespace checks pass. No unrelated suites, frontend build, Vitest or browser pass was run.

### Actual retained Alpen data, with enforced read-only connections and NoModel

| Goal | Exact existing assessment | Final native and HTTP result |
| --- | --- | --- |
| Audit | `gga_80cc6c5d60c10d6150d501b4f8faf35d6d307208` | Current and readable; same assessment |
| Insurance | `gga_757db3de8efefcbe2a368075e73964c1fde3c940` | Current; full body and Simanta confirm action exactly equal the prior qualified result |
| Mainnet coordination | `gga_3c3282c178c27f03e9acea2362912d869792bd17` | Current and readable; same assessment |

Corrected isolated processing scope equals the original dataset's current scope
`assimilation-coverage-2d6c33d3ecd58ab60acb9af1`. Original accounting still gives
`assimilation-coverage-6ad37e88d2cd39507af3b692`. Both remain **incomplete** because the genuine
historical backlog remains; this fix does not claim an all-clear.

Cookie/CSRF HTTP reads return200 for all three Goal briefs and match native saved payloads exactly.
Personal Home returns the same one insurance intervention; saved-attention Ask returns the same
Goal and exact saved reason. Mutations return403 `read_only_preview`. Served static hashes match
the prior build. Single HTTP samples: audit9.27s, insurance2.12s, mainnet2.50s, Home4.35s,
saved-attention Ask4.62s. The audit read remains slow; no latency reliability claim is made.

Native read proof hashes the same saved records before/after and preserves failed/complete recovery
history. Original/isolated database identities and Goal/State roots, every separate Ask receipt and
closed campaign ledger hash remain equal. No inferred new Simanta obligation was created.

## Lifecycle, publication and cleanup

- Added: one native recovery test module, scoped Question gates, dated plan/report and versioned
  proof/frozen runtime artifacts. Modified: shared coverage, Question release/authorization and the
  receipt-version explanatory comment. No schema/migration/configuration/permission/budget change.
- Superseded/retired now: only old isolated serving process33916. Final read-only NoModel host96941
  serves the existing static UI on5188 using `artifacts/recovered-processing-coverage-20261017-01/v2/runtime`.
  Original5176 process35123 is untouched. No source receipt, company record or historical closure deleted.
- Preserved: original preview, isolated database OID525972573, canonical Goal/State, all failed
  attempts, prior runtimes and static build, Ask, spending guards and human pauses. No full copy means
  no continuation-database lineage was created or pruned by this change.
- Temporary compatibility owner: **core/root**. Remove `legacy_coverage` and only its version1
  original-accounting fallback after an inventory of all active/current Gap, Next, Outcome and
  cached Question consumers proves none requires that fallback. Keep immutable version1 decoding,
  historical receipts/frozen runtimes and exact-source authorization. The old-issuance producer scan
  finds only the shared constructor, now explicitly version2; no active dual issuance remains.
  No calls or receipt rewrites are authorized for cleanup. Tracked in `docs/learnings/todo.md`.
- Existing preview cleanup remains owned by core/root: retain the active closure/copy until review
  or replacement; recheck exact database OID, connected clients and bundle consumers before any later
  retirement. Preserve compact failure/publication/usage evidence. No database cleanup was done here.

Records changed: current position and dated journey; material receipt-version/recovery decision;
reusable replay/compatibility lesson; explicit temporary compatibility cleanup. Earlier audit and
qualification reports remain historical evidence.

## Remaining gaps

This is saved-read recovery for the existing three assessments, not new live semantic qualification
or a complete founder agenda. Broad assessment coverage, canonical goal quality/person relevance,
the1,023-input/8-seed Inquiry contract, and authorized maintained operation remain open as recorded
in the agenda audit. Existing assessments' semantic omissions are not repaired by making them
readable. Shared blockers and durable handoff remain deferred. No held run resumes.

Evidence: [final native proof](../../artifacts/recovered-processing-coverage-20261017-01/v2/native-release-proof.json),
[final HTTP proof](../../artifacts/recovered-processing-coverage-20261017-01/v2/http-release-proof.json),
[final replay gate](../../artifacts/recovered-processing-coverage-20261017-01/receipt-version-replay.xml),
[retained failed proposal](../../artifacts/recovered-processing-coverage-20261017-01/replay-first.xml).
