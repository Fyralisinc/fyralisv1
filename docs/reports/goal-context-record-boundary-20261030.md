# Goal pages finish the record crossing their target — 2026-10-30

The user explicitly superseded the strict page cap: when five records total80k and the next
adds40k, deliver all six, then continue with the seventh on another page. A first record larger
than the target must also be delivered intact. This changes the context-page size policy only.

## Requirement → affected paths → proof

The existing `context_page` packer now checks its measured response before appending another
whole field/catalog/list record. After the appended record reaches or crosses the target, it
stops. The indivisible-record rejection is removed. Nothing splits or truncates that crossing
record, and the continuation advances past exactly the delivered records. An exactly full page
also stops. A schema/instruction-only base that cannot fit still fails; it is not a record.

Runtime changes are confined to this existing packer and its continuation instruction. The Goal
provider factory, MCP issuer/decoder, current-turn/read-progress freshness, emitted-only delivery
accounting, original source permissions/completion and canonical admission/writers are byte-exact
with the preceding pagination fix. Both shared Learning and standalone Goal sessions use that
same owner. Source-content readers retain their own existing section/page limits. State working-
brief selection/fitting remains a separate policy. No new schema/migration, service, cache,
registry, configuration, flag or UI. Overall tool/time/token allowances, budget files, original
company data, frozen runtimes and human pauses are unchanged.

The native pagination gate passes **47 cases**, including:

- Five16k records plus a40k crossing record: all six delivered, seventh only on the next page.
- One140k record: delivered whole despite a100k target, followed by the next record later.
- Exact target: do not add another record. The independent test oracle rejects an appended
  seventh record after the target was already crossed.
- Actual MCP SDK delivery of a120k-character Unicode Object record with37 sources/55 Objects:
  full name preserved, record delivered once, continuation retry byte-equivalent and later
  unchanged read empty. No real Alpen data was edited to produce this synthetic record.
- Saved Alpen two-Search overflow playback preserves all three selected State entries and the
  complete working catalog, including restore/retry/interrupted restore and permission controls.
- Explicit citation correction through the actual SDK, canonical Gap/Next publication and
  fresh-process cold replay. The separate Next-delivery fault preserves committed Gap/recovery.
  These are synthetic SQL publication proofs, not actual Alpen/model publication.

Wire assertions now enforce the requested stronger rule: an oversized page is valid only when
removing its final complete record brings it below the target. They do not merely allow any
oversized result. Reviewed old strict-byte assertions map to this rule; all other substantive
assertions survive. The multipage field fixture adds a third field so it still tests continuation
after the second field crosses. All61 consolidation requirements remain; nine affected witnesses
have explicit input/body/assertion mappings in `preservation-review.json`. New exact/crossing/SDK
cases are pinned to the existing pagination guarantee. `make test-goal-context-pagination` runs
the preservation check before the affected native cases. Scoped lint, typing and diff checks pass.

## Lifecycle, protection and limits

Removed the crossing-record rejection, replaced strict context-page byte assertions with the
record-boundary invariant and added four focused cases. Existing pagination/delivery machinery is
retained, with no compatibility branch or later cleanup service. Earlier failed-run evidence and
the prior strict-policy proof remain historical; this report supersedes that policy and its
single-record limitation. Current/Journey/Decision/Learnings record the user-authorized change.
TODO requires no new status: no new deferral, runtime resumption or paid qualification is agreed.

No paid, company API or embedding call; no Alpen database write/copy/resume. Protected original
files, frozen08 and call/budget/pause evidence are checked against the prior preservation receipt.
Owned test databases are empty synthetic fixtures; exact OIDs/retirement/catalog absence and free
space are recorded in the new protection receipt. No new retained data copy is needed. Existing
stopped08 remains its prior incomplete callback/diagnosis consumer.

The target is deliberately not a hard maximum: one arbitrarily large complete record can exceed
it. This does not override actual transport/model context ceilings or the unchanged whole-session
resource limits. No paid live-model behavior, total Learning token/latency qualification or broad
production reliability is proven. Retrieval relevance and the two previously recorded unrelated
architecture import violations are unchanged; no broader architecture gate was rerun.
