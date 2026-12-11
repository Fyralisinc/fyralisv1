# Local work consolidation — 11 December 2026

Owner request: collect local work and push it to `codex/fyralisv1-consolidated`.
The isolated `chore/local-work-consolidation-20261211` checkout starts at fetched
`edc79a3e`. The owner explicitly authorizes this normal destination push; no PR,
main update, force push, deployment or pilot resumption is requested.

## Inputs and dispositions

[Source inventory](artifacts/local-work-consolidation-20261211/source-inventory.json)
records all 50 original local branches, ten source worktrees and their dirty state.
[Per-ref dispositions](artifacts/local-work-consolidation-20261211/per-ref-dispositions.json)
classify every positive unmerged commit, not merely the newest file snapshot.
The historical 34-donor behavior review is retained verbatim as structured evidence.
Patch-equivalent commits and the corrected gateway integration `ec66b92b` are
accounted for without reinstating older partial gateway implementations.

The new donor histories are SAP expansion/check fixes (`8eb814d9`, `b1dfa01f`),
readable six-workflow WhatsApp messages/installed binding (`dd794d83`, `214e6341`),
and signed inquiry actions, linked dealer orders, inquiry containment and the
brief-led UI (`3e23a6bb`, `3cd7973c`, `e87e4798`). Remote versioned Collections and
workflow reads, Finance projection, HANA budgets and delayed authority replay stay
in the integration's ancestry and active owners.

The three standalone frontend investigation documents are preserved under
`artifacts/local-work-consolidation-20261211/frontend-proposal/`; the five reviewed
fictional UI screenshots are retained in the adjacent `ui-review/` directory. The original
uncommitted lockfile delta is preserved byte-for-byte as `npm-peer-metadata.patch`.
It only changes npm peer metadata, so it remains unapplied with no active manifest
or dependency change. The original dirty source file is untouched. Credentials,
ignored caches, runtime databases and private pilot logs are outside the Git scope.

## Integration decisions and failures

SAP Service Layer, V2 native profiles and V3 have different resource inventories
and key spellings. The combined transport catalog includes InventoryPostings;
its Service Layer key is DocumentEntry, while the workflow native key is DocEntry.
V3 remains the donor's fixed 34-resource manifest. A new regression first exposed
that the broader shared type admitted the unsupported resource to V3 configuration;
V3 now validates against its own approved manifest. All 34 donor cases remain.

Retain payment field minimization and the keyed-only InternalReconciliations
collection refusal. Incoming fixture payment UDF/account data therefore needed a
permitted payment shape; the underlying native custody/replay assertions remain.
Preserve both early configuration refusal and the low-level read-boundary guard.
Keep core V2's exact reviewed lossless V3 upgrade, while rejecting unqualified
workflow/Collections profile transitions and V3/Service Layer semantic equivalence.
The merged C# work ledger preserves profile-specific V2 limits and explicit V3
limits, and packages all three V2 manifests plus V3 resources. HANA time budgets,
Finance projection and delayed authority replay survive the clean merges.

Initial scoped execution also exposed missing PostgreSQL configuration and a
same-basename pytest collection collision. Use the existing isolated PostgreSQL
runner and importlib collection for combined app/gateway files; neither requires
weakening application controls. Test-owned databases are retired by their fixtures,
and the runner verifies unchanged role/database catalogs and stops only a cluster
it started when no other clients remain.

Six frontend conflicts are formatting-only: formatting base/current/incoming
identically before a fresh three-way merge resolves them without choosing a side.
The canonical frontend stays `plugins/web/client`; incoming linked-order and
fictional preview modules move there. The incoming damaged-bag browser rehearsal now defaults to the canonical
`plugins/web/client/dist` assets; its environment override stays intact. The
verified build contains `dist/index.html`. The host fixture preserves both compartment
restriction inputs and separately authorized field observations. CI retains its
branch filters, workflow permissions and canonical paths while adding the incoming
containment and linked-order tests. No paused CI is resumed.

The UI donor changes 497 preservation-manifest leaves, all file SHA pins. Its
requirement IDs, body/setup witnesses and assertion targets are unchanged. Retain
all 111 destination guarantees, including the two absent from the older UI base.
Only explicitly reviewed changed source/input files receive combined-file pins.
The static gate additionally identified Makefile and semantic runtime inputs. The
Makefile adds two containment checks without removing existing nodes. The runtime
keeps an independently valid State write when an unavailable inquiry opening is
rejected; valid grounding, permission, seed budgets and fault controls remain.
The incoming containment test proves both retained State publication and the
explicit rejected opening. No witness body/setup/assertion hash was refreshed.
The operational-invariant fixture grows from 57 to 79 distinct assertions: three
old assertions are replaced by action-aware question text and per-phase contact
checks; existing repair, conditional/single and superseded cases remain, with new
bounded-work reply, same-inquiry, budget-pause and no-repeat checks. This is an
input/behavior mapping, not blanket fingerprint regeneration.

## Lifecycle and limits

Added: donor V3 modules/helper resources, readable message renderer, signed inquiry
and linked-order features, brief-led UI, source/disposition artifacts and combined
profile regression. Modified: existing composition, version dispatch, source keys,
consumer tests and reviewed preservation input pins. Superseded: older partial
implementations only where their named corrected owners already exist. Removed:
one duplicate SAP type import; no source branches/worktrees, historical evidence, migration SQL or approval gates.
No temporary runtime compatibility architecture, flags or cleanup jobs are added.
Existing V1/V2 and V3 contracts deliberately coexist as separate approved profiles.

This integration makes no new live-model, real SAP/SDK, latency, browser pilot or
production qualification claim. Historical failures and human holds remain in the
source reports. In particular, the UI branch records an inherited HomeRefinement
expectation for “Needs you” while the featured surface says “Also needs you”.


## Contract and architecture review

The merged snapshot retained the incoming inquiry contracts but had 17 stale SAP
schema leaves: resource enums, versioned profile/query/projection enums, and one
budget description. The reviewed delta is retained in
`artifacts/local-work-consolidation-20261211/public-api-review-delta.json`.
The snapshot now matches actual versioned contracts; the contract gate passes.

The full architecture gate initially failed with 79 violations; after removing a duplicate merged type import,
it remains failing with 78 violations. Independent
source checks found 44 on remote `edc79a3e`, 78 on SAP donor `b1dfa01f`, and 45 on
WhatsApp donor `214e6341`; the UI donor's gate passes. Every remaining combined failing import
maps to an existing donor import in `architecture-inherited-violations.json`.
Keep these inherited source debts explicit; the dependency allowlist/baseline is
unchanged. This consolidation does not claim an architecture-clean repository.


The first combined WhatsApp run recorded 54 successful cases out of 56 collected,
but terminated before a final pytest/cleanup receipt. Keep this execution marked
incomplete. Its exact test-owned database was retired after an OID and zero-client
check; role/database catalogs matched the pre-run state and the owned cluster
stopped normally. A detached serialized runner avoids interrupting longer checks.
The initial preservation invocation also split a space-containing JUnit output
path in PYTEST_ADDOPTS and collected no tests; quoting the path corrected the
runner without changing application code or test assertions.


Changed-file Ruff checking covered 91 Python files. It caught the duplicate SAP
resource import introduced by combining the facade and V3 imports; that duplicate
is removed and the file's lint check passes. Fifteen formatting, export-placement
and lambda-style findings remain in incoming/current files; this integration does
not claim a green repository-wide lint gate. Eight manually reconciled SAP and
WhatsApp modules passed focused mypy checking. Credential-pattern review found no
new credentials or private keys in the incoming material; the one phone-pattern
match is unchanged in every source revision and the fetched destination.


## Executed verification

| Boundary | Result |
| --- | --- |
| `make consolidation-check` | Pass; all 111 requirements and named witnesses retained |
| `make test-consolidation-behaviors` | 253 passed; 18 existing JUnit record-property warnings |
| Combined SAP profiles and source contracts | 280 passed, including the new fixed-inventory regression |
| SAP native ingestion, replay, Finance projection and compiled V3 helper | 195 passed |
| Shared production C# V2 automation/session proof | 28 passed offline; no Windows/real SDK qualification |
| Inquiry actions, signed work, linked orders, Learning and readable WhatsApp/confirmation boundaries | 80 passed |
| TypeScript and production build | Pass; existing large-chunk warning retained |
| Preview client | Pass; zero model calls and real data writes |
| API contract snapshot | Pass after reviewed 17-leaf SAP schema correction |
| Migration custody | All 320 prior SQL byte sequences and relative order unchanged; incoming 111 exact |
| Focused mypy | Eight reconciled SAP/WhatsApp modules pass |
| Full architecture / changed-file lint | 78 inherited architecture violations and 15 remaining style/export-placement findings; no baseline widened |

The isolated PostgreSQL receipts for the completed native runs report unchanged
role/database catalogs, no other clients and successful owned-cluster smart stop.
Compact JUnit/build/client receipts are retained in the adjacent `checks/` folder.

### Affected frontend test review

The initial 27-file UI run collected 309 cases: 254 passed and 55 failed. Fifteen
failures match the pre-existing test baseline. The other 40 are now accounted for:

- Twenty-eight hit stale button/accordion expectations after the inherited catalog
  redesign used a native filter dropdown, or the requests label had both responsive
  spellings in its accessible name. Tests now select the actual filter values and
  keep their source, search, focus, approval and navigation assertions. The request
  navigation button explicitly exposes “Delivery requests” to assistive technology.
  The additional runtime-settings consumers are updated too. The four-file rerun
  reports 43 passes and three failures: two existing baseline cases and one remaining
  old “More filters” interaction. That last interaction is corrected and its exact
  filter/focus case passes separately.
- Two were integration input/timing mismatches. The deliberately partial catalog
  fixture now excludes Atlas from both `/api/goals` and `/api/company/cards`, rather
  than returning a complete inventory through the newer native read. Returning from
  an unavailable feature waits for the visible Home result while retaining its exact
  state/permission assertion. All three selected paging/Home cases pass, including
  both unavailable-feature parameters.
- Five additional failures reproduce on untouched UI donor `e87e4798`: three timed
  Ask/follow-up cases and two saved-request/awareness cases. The source comparison
  preserves these as unresolved donor behavior, not newly accepted baseline rows.
- Five Work recovery cases stop at old teaching/tool accordion selectors. The
  production WorkHub is byte-identical to fetched remote `edc79a3e`, and its
  representative recovery test fails on an untouched remote archive at the same
  first selector. Their old assertions remain intact as existing remote consumer
  debt; this consolidation does not redesign Work recovery.

`checks/frontend-comparison-review.json` preserves case names and compact reasons.
No existing baseline is widened and no meaningful business/authority assertion is
deleted to make a suite green. Successful unchanged broad-run cases are reused;
targeted reruns cover the corrected boundaries. No final all-frontend green claim,
new live browser/WhatsApp send, production deployment, real SAP or held performance
qualification is made.


The proof-only fail-fast fixture directory generated by this run is retained in
the private consolidation proof directory, outside Git. Source worktrees, original
runtime resources and historical committed artifacts are not removed. Final
static preservation and whitespace checks pass after the frontend corrections.

## Git closeout

Integration branch: `chore/local-work-consolidation-20261211`, based on fetched
`origin/codex/fyralisv1-consolidated` at `edc79a3e`. Code consolidation commits:

- `3419093f` — frozen source inventory and integration plan;
- `0aeadc63` — merge independent SAP histories;
- `be4bff51` — merge readable WhatsApp workflows;
- `caa99506` — reject resources outside the approved native V3 manifest;
- `519486de` — merge signed workflow/brief-led UI work, reviewed consumer repairs
  and integration evidence.

Seven independent donor commits are now ancestors. The separate closeout commit
adds only this final record and `final-source-audit.json`. All ten original source
worktree heads and full Git statuses still match the frozen inventory, including
the original pending lockfile delta. The isolated integration is clean after its
closeout commit. Original local branches/worktrees remain available; the requested
remote destination is advanced normally, with no force push, main update, PR,
pilot restart or deployment. The actual pushed SHA is checked against the remote
and reported in the chat closeout. Existing architecture, lint and UI debt remains
explicit above and in `docs/learnings/todo.md`; no failure baseline is widened.
