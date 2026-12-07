# All-branch and pull-request consolidation — 2026-12-07

The requested destination is `codex/fyralisv1-consolidated`, initially `33141422`.
The isolated integration branch is `feat/consolidate-all-branches-20261207`.
This report records the concrete preservation review and local verification; it does not
promote the application to production or qualify real SAP/model/performance behavior.

## Sources and disposition

The initial inventory covers 37 local branches, 10 actual remote heads (plus the remote HEAD
alias) and all 26 GitHub pull-request heads. Exact SHAs, PR states and per-local-branch patch
inventories are in [source-inventory.json](artifacts/fyralis-all-branch-20261207/source-inventory.json).
The PR enumeration was repeated with the explicit repository query; there are no open PRs.
All 26 fetched PR-head SHAs match GitHub metadata. Closed unmerged PRs 1, 2, 3, 12 and 19 remain
closed unmerged; incorporating retained work does not change their GitHub status.

- `codex/fyralis-saurya` `2645a479`: merge the current, already-pushed SAP and prior five-branch
  integration. The first merge changed no application bytes relative to that source.
- `main` `bf56e806`: retain its integration ancestry through an ordinary merge. Its tree exactly
  equals already-integrated parent `e668d7cd`; this adds no duplicate implementation.
- `codex/shaurya-live-pilot-preflight` `15dd9224`: integrate four newer commits `fbeedc74`,
  `e35d83ca`, `69b915d9`, `15dd9224`. These add shared inquiry/warehouse follow-ups, signed
  Collections sharing, bounded queued evidence release and signed-record browser waiting.
- Other remote branch heads and all PR heads were already ancestors of the current Saurya input.
  Preserve their reviewed current owners and historical receipts; do not resurrect retired
  acquisition/MCP/prototype implementations solely because their commits are older.
- Of 37 local branches, six tips were already ancestral. The other 31 contain 111 distinct
  patch-equivalent commits and 34 distinct commits requiring semantic review. The latter are
  mapped individually in [local-donor-dispositions.json](artifacts/fyralis-all-branch-20261207/local-donor-dispositions.json).
  The review compares changed definitions and substantive assertions, including extracted helpers,
  exact stream receipts, atomic rollback/retry, corrected authority receipts and HANA pin grammar.
  No changed Python definition from these donors is absent without an identified current owner.
  Reapplying initial partial activation or incorrect fixtures would reverse later accepted fixes.

The source inventory is a frozen review input, not an assertion that every obsolete historical
implementation must remain active. Existing source branches, PR statuses and `main` are preserved.

## Conflicts, behavior and lifecycle

Twenty files initially conflicted. Python stages were normalized with exact AST equality before
three-way merging. TypeScript stages were normalized with the installed formatter. All original
stages and review diffs are retained privately outside Git. Remaining code conflicts were resolved
by combining independent imports/facades, preserving the loop callback's captured list, and using
consistent local Ask variable names. Both dated documentation histories were retained.

The shared runtime inventory includes inquiry issuance/decoding, named-recipient disclosure,
signed reply provenance and source dependencies, workflow observation publication, exact original
reads, saved Ask reopening, source-permission rechecks, queued document routing, and cold/retry
recovery. Composition roots include the pilot worker, signed team launcher, product runtime,
ordinary Learning and native WhatsApp intake. The new UI includes Business understanding and the
morning-brief conversation/source return path. These use existing evidence, inquiry, Work and
artifact owners rather than another facts store or canonical ingestion writer.

All 109 guarantee IDs and every concrete witness target from both manifest inputs survive. The
incoming lexical-original permission regression is retained in addition to prior witnesses. Its
SQL-work assertion changes deliberately distinguish scalar and batched fresh authorization; the
old document visibility/authority/rollback requirements remain. Full reviewed test/setup/input
pins are retained. Input fingerprint updates apply only to reviewed source changes and the exact
combined migration manifest; they do not erase guarantees or establish scale/live qualification.
See [preservation-review.json](artifacts/fyralis-all-branch-20261207/preservation-review.json).

Six concrete integration repairs are included:

1. Public `REPORTS_RESOURCE` had two different owners. Preserve invoice `REPORTS_RESOURCE` and
   export `WORKFLOW_REPORTS_RESOURCE` separately. Update the workflow preset consumer, preserving
   invoice authoring, team validation and native report destinations. A public-owner regression
   checks both exact owners and values. No blanket re-export suppression.
2. The retained WorkUnderstanding component imported missing typed validators. Restore the original
   schema/type exports from `382d47bc` in its existing API module; the native `/understanding`
   producer and existing component test are preserved. No extra screen or duplicated runtime is added.
3. The SAP V2 mapper loaded its manifest with a filesystem-only path, breaking wheel zip imports.
   Load the same immutable resource bytes through `importlib.resources`. The schema JSON, mappings,
   SDK embedded manifest and selected four-resource contracts remain exact. The existing package
   gate and mapping suite cover this boundary; real SAP remains unqualified.

4. Incoming media facade tests required exact historical duplicate imports and export ordering.
   Review verified all original exported names and every defining object, including 120 ingestion,
   688 connector and 52 provider export entries. The reviewed release contains 14 ingestion media
   bindings for seven unique owners and nine connector media bindings for six unique owners.
   Preserve deduplication and intentional sorting: compare complete name/binding sets, still reject
   last-binding rebinding, check actual runtime object identity, require unique current media
   declarations, and retain/add removal/rebinding mutation cases. No assertion is replaced by a
   mere count. Initial three failures and the corrected complete 15-case media module are retained.

5. The domain unit fixture now supplies an explicit undated cutoff policy rather than `None`
   to the typed subscription reader. All eleven original domain assertions/tests remain. The
   lexical visibility witness pins migration 031 and the renamed 029 wrapper as well as all older
   layers. Its thirteen assertion ASTs are unchanged; the complete body/input pin has an explicit
   reviewed mapping. The full two-module rerun passes fourteen cases.
6. Historical upgrades exposed a schema difference: two WhatsApp tables lacked the generic
   tenant policy that fresh installs already had, and `learning_pending_receipts` lacked the
   fresh installation's RLS enablement/policy. WhatsApp already had its own FORCE RLS and custom
   tenant policies; those protections were not absent and are preserved. New idempotent forward
   migration `security/032_consolidated_tenant_policy_convergence.sql` converges all three.
   Reconcile the release's stale exact function inventory with the reviewed current migration
   functions, including the existing migration 027 lease-only marker optimization and 028–031
   source/reply guards. Preserve every role definition, existing object entry, runtime-table grant and fixed
   privileged search path; explicitly enumerate eighteen already-existing Work/intake tables
   and sequences missing from the release inventory. Existing backup SELECT covers these
   enumerated objects, while runtime roles gain no access to the private Work/intake objects. The coordinator
   also needs one exact EXECUTE grant on the existing immutable text-only GitHub-reference
   parser to maintain the evidence INSERT expression index. The real non-owner append failed
   without it; no schema-wide function grant or privileged-function allowance is added; do not allow arbitrary function bodies. Update the contract's exact
   literal inventory and digest. A new non-owner read/write/unbound-tenant regression covers
   pending receipts, alongside historical checks and actual managed-role application.

Five incoming migrations and one new convergence migration are added, with no existing SQL edit,
reordering or deletion. All 613
per-source SQL comparisons passed. The combined bundle has 315 unique migrations. Preserve old
migration histories and refresh the release hash lock to the exact combined bundle. No existing
company/deployment database is migrated. The public snapshot is generated from combined owners:
no prior snapshot keys are removed, and all 12 SAP public schemas remain equal to the Saurya input.

Removed now: the accidental facade constant overwrite. Restored: the missing typed schema exports.
Retired implementations and failed/old proof receipts are preserved as history, not reactivated.
No new feature flag, temporary compatibility runtime, dual writer, release, deployment or version
bump is introduced. Only the new integration worktree and its temporary dependency links are to be
retired after publication; all pre-existing branches, worktrees and private SAP proof bundles remain.

## Verification and remaining gates

Executed commands, exit codes and compact summaries will be recorded in the adjacent check receipt.
All functional PostgreSQL checks use isolated fabricated-data databases in the owned PG17 lab;
fixtures check exact OIDs and active clients before dropping their own databases. No company copy,
Docker topology, source credential or paid/live-model contact is used. Lab-only JIT compilation was
temporarily disabled for subsequent functional-test connections and is restored at closeout;
these runs make no performance claim.

Initial failures are retained: frontend typecheck (missing schema/type exports) and package import
(filesystem-only SAP resource access). Corrected frontend production build and wheel package import
pass. The changed-screen selection passes 87 tests and the restored component passes its original
read/original/recovery test. Mapping/public-seam selection passes 66 tests. The changed-source
architecture comparison adds no path/message multiplicity: 131 prior findings become 48, with no
new finding; this is not an all-repository clean-architecture claim. The repository-wide architecture
command still fails on 41 inherited findings beyond its older checked-in baseline. Source Ruff debt is compared
against both input revisions: 123 reviewed files have 176 inherited findings and zero added
findings before the final media-test formatting. The media module itself passes Ruff after its
reviewed correction. Do not weaken baselines to conceal inherited findings.

CI remains skipped under the owner's earlier instruction. Existing ERP complete-operation latency,
Learning/model allowance pauses, Windows SDK/company, real SQL Server/HANA, licensed HANA client,
partner access, real-source/real-model and production qualification remain separate gates. No
performance or real SAP support claim is enlarged by this consolidation.

## Git closeout

Publication and final source-drift verification are recorded after local verification. The requested
consolidated branch is advanced normally; source branches and `main` are not rewritten. No PR is
opened, merged, closed or otherwise modified. No force push, tag, release or deployment is used.

### Final local check receipt

[checks.json](artifacts/fyralis-all-branch-20261207/checks.json) retains commands, exit codes,
initial failed/skipped nodes, reviewed source hashes and cleanup. The required consolidation
behavior gate passes **253 tests**. All **201** cases in the affected selection are accounted for
by executed unchanged passes and passing targeted corrections; the initial full command itself
recorded 176 passes, 21 failures and 4 skips, and was not represented as a green rerun. Its four
role checks were subsequently executed against real disposable PostgreSQL logins. All original
failures have passing correction receipts. The 9-case migration/history set and the final 15-case
role/contract set pass, including non-owner insertion and original denial controls. The complete
media module passes 15 cases, domain/retrieval 14, migration/package/preservation mutations 41,
SAP mapping/public owners 66, affected frontend 87 and restored Understanding 1. Frontend build,
final wheel packaging, contract snapshot and static preservation gates pass.

The owned lab has only its three default databases and original lab role left. All test databases
were retired through exact-OID/client checks. The temporary role JIT override was restored and the
owned cluster was smart-stopped. Twelve generated fixture-readback files were retained outside Git;
no tracked history, original company copy or pre-existing Docker topology was removed.

The integration's Git base is `origin/codex/fyralisv1-consolidated` `33141422`. Its orchestration
commits are `d56f123e` (plan), `909334b6` (current Saurya merge), `36b74f1d` (main ancestry) and the
merge commit containing this report (latest preflight plus reviewed reconciliation). Incoming
commit IDs and source dispositions are in the source ledger. Publication uses a normal fast-forward
push to the owner-selected branch; the final chat supplies the verified published SHA. No PR is
opened or modified. Records updated: current, journey, decisions, learnings and todo. Owner actions
needed for consolidation: none. Separate real SAP, performance, model, CI and production gates,
and the inherited repository architecture/lint debt, remain explicitly unresolved.
