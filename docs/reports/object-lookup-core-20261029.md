# Object lookup and history demand — 2026-10-29

## Requirement and cause

Object lookup must reuse common identity preparation within the operation, preserve each source's
permissions and candidate-page semantics, and prepare history only when the owner's actual evidence
or inquiry requires it. This change must retain native correction, atomic publication, rollback and
cold replay. The complete observed non-LLM Alpen operation must be measured against 45 seconds.

The earlier 5.459-second native lookup contained 17 name requests across 12 sources, rather than one
Object read. Each name independently prepared common identity material. Subsequent State preparation
treated a direct current-State read as a demand for history, using all batch text to select it. A
positive new-binding test also exposed a second history selection after the State reader had already
refreshed it. These are separate repetitions across the lookup and semantic preparation boundaries.

## Change and ownership

- The existing identity reader now handles a tuple of independent requests in one invocation. Its
  short-lived operation shares raw candidate, source and support metadata; source-specific eligibility
  remains separate. Single reads use the same core. There is no persistent cache or new service.
- The native session batches independent names, retaining separate per-name limits and output order.
  Repeated source items finish sequential waves so continuation exclusions include the previous page.
  One transaction covers receipts and recovery roots; failures restore the corresponding session state.
- History demand and query text now follow actual owner bindings, original reads and focused inquiries.
  A plain current-State lookup no longer requests history. Company fallback retains batch-wide demand.
  A changed binding performs one existing fresh selection instead of selecting twice.

Identity readers retain current source/alias/support permission checks. The session owns issued
references, source selectors and paging. Semantic preparation owns relevant current State, history,
Goal and inquiry comparisons. Canonical admission and atomic writers retain current support, record
versions, required read-only dependencies, knowledge preservation, receipts and acknowledgements.
No writer, schema, migration, provider policy, frontend, configuration or budget was replaced.
Existing historical migrations, failed proofs, compatibility receipts and frozen candidates remain.
There is no new temporary dual path to retire.

## Executed proof

The focused native gate passes 16 checks in 14.373 seconds after consolidation-check preserves all
51 guarantees. It exercises actual native 17-name lookup with one batched identity preparation;
same-source 64/64/23 paging; receipt and State-root failure with database/session rollback, explicit
retry, interruption and fresh-app recovery; correction, publication and cold replay. It also checks
source-specific withdrawal/restoration and relevant versus unrelated history demand. The first gate's
invalid compact fixture referred to unissued S2; a second real held trigger repaired the fixture
without changing runtime bounds or weakening the assertion. Failed receipts remain.

Separate owner-history gates pass 11 focused and five actual-database checks, including newly bound
relevant history, current/previous originals, unchanged-head history mutation, current ACL/version
checks, retained facts, historical lineage and replay. The positive binding case found and removed
the duplicate selection. Root app integration passes ten affected checks; identity parity and
compatibility checks retain exact serial outputs and source-specific authority.

On the isolated 1,239-complete Alpen copy, the identical 17 source/name pages take 0.766 seconds
batched, followed by 1.202 seconds serially on the same current code. Complete returned Contexts are
equal. The batch runs first; the serial run benefits from warmed data. This is an identity-boundary
measurement, not a whole native lookup, historical comparison or proof of the complete 45-second target.

Exact command/exit/XML and current source hashes are recorded in
`artifacts/assimilation-object-lookup-core-20261029/native-gate-source-receipt.json`.
The live candidate matches 345 recorded source hashes; its manifest binds 716 frozen files. The
earlier unexecuted candidate is preserved separately. Test fixtures and production source are frozen
before the live dispatch. No current code is edited during that qualification.

## Live qualification and closeout

The single authorized fresh-model trial used gpt-6-sol/high in
`~/.local/share/fyralis/qualifications/alpen-object-lookup-live-20261029-01`, with a new owned copy,
fresh linked routes and a separate two-contact allowance. It published on the first batch attempt,
acknowledged all 30 routes and used one actual model contact: zero repair calls, protocol corrections
or rejected noncanonical calls. Initial staging passed immediately; the model then voluntarily
amended two company beliefs to three, retaining both existing questions and adding one supported
fact. Both drafts settled. Staging took 0.250 seconds and the amendment 0.115 seconds. Publication
saved five State effects/nine entry versions and three Goal versions.

| Measured boundary | Seconds |
| --- | ---: |
| Complete entry through CLI completion | 281.726 |
| Model/transport/idle remainder, excluding observed host work | 235.230 |
| Complete observed non-LLM host operation | **46.496** |
| Initial batch preparation, included above | 8.193 |
| All native tools, included above | 15.828 |
| Canonical admission/publication span, included above | 14.862 |
| Other host work, included above | 7.612 |
| Batch runner alone, excluding outer entry/import/CLI work | 44.969 |

The complete 45-second target **fails by 1.496 seconds**. The inner runner's result must not be
substituted for the complete operation. Before/after model-process host work is 15.323/15.209 seconds;
overlapping phase spans are unioned, not added twice. Native Object lookups took 0.280–1.376 seconds
in this model-selected interaction. Different model choices mean this is not an exact speedup ratio
against the older 68.390-second saved-choice flow. Copy/migration/freezing, post-run readback and
cold replay are outside assimilation timing. The model-process remainder is not pure inference.

Fresh-process completed replay passed with zero provider calls and no canonical/history writes.
Readback preserves every previously hashed immutable/history row and every hold. Compact custody
includes all 30 trigger sources, all 63 issued/canonical support sources and the 219 referenced
Objects. All company execution/provider tables remain empty. Original checks preserve 25 source
scopes, 14,195 protected files and four paused databases/97 scopes; original frozen runtimes,
allowances, data and budgets match. The new finite allowance is closed with no contact in flight.
The owned database is retired only after compact custody, completed replay, exact OID and zero-client
checks, with final catalog absence and free space recorded in `database-closeout.json`.

Native correction and successful additive live amendment are proved. This run did not exercise a
naturally rejected live proposal, a paid correcting contact, autonomous repair of arbitrary mistakes,
every semantic omission or production operation. Search reports its remaining bounded-recall
omissions explicitly. The complete 45-second target and comprehensive semantic reliability remain
unproven; no additional model run is dispatched to improve the result.

Current, Journey, Decisions and Learnings record the change and outcome. No existing TODO corresponded
to this new repair and no new postponement was agreed, so TODO is unchanged. Only the evidenced
per-name preparation, incidental history demand and duplicate refresh are removed; required authority,
versions, read-only comparisons, admission, atomic effects/receipts/acknowledgements and replay remain.
