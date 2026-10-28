# Cloud development source baseline — 2026-10-28

Selected branch: `codex/cloud-consolidated-20261028`. Input: `09154c36` on
`codex/company-harness-20261023`, plus the captured current working source. This is a preserved
development starting point, not a claim that every historical/experimental branch has been merged
or that cloud execution is already qualified. The original working checkout remains intact.

## Requirement → affected paths → proof → remaining gaps

| Requirement | Affected paths | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Carry the intended current app | 99 modified tracked paths and 127 new source/doc/test/fixture paths captured before preparation | Exact source hashes and named test functions are checked by the saved snapshot verifier; one unrelated Word report is intentionally retained locally | Source equality preserves this input; it does not prove independent unmerged candidates are superseded |
| Preserve independent work | 152 local branch refs, including 69 ancestral and 83 non-ancestral refs at inventory time | Exact branch revisions and explicit dispositions are saved in `branches.json`; no valid branch is deleted or overwritten | Non-ancestral feature integration is not claimed; see the candidate inventory below |
| Reproduce dependencies/contracts | `pyproject.toml`, `uv.lock`, `web/package-lock.json`, public API snapshot | Fresh `uv sync --locked --all-groups`, `npm ci --ignore-scripts`, public-contract check, TypeScript check and production build pass | Linux installation and the actual CLI-backed cloud interaction have not executed |
| Preserve Work/Ask/teaching presentation | Eight focused frontend test files | 55 component tests pass; build emits `index-D14iIRlp.js` and `index-DAIB7Trj.css` | This is component/build proof; no new browser or live-model qualification |
| Check native saved-work, teaching and related source paths | 68 selected backend files, 280 named test functions before parametrization | Bounded native run: 79 passed before interruption after 375.71s; complete non-PostgreSQL selection: 250 passed, 2 failed, 155 deselected | Five focused native saved-read, explicit correction, trial and second-employee reuse cases pass in 338.14s; two inherited CLI assertions still fail |
| Preserve honest gate status | Existing Makefile and source/test inventory | `make consolidation-check` fails because the target/checker/manifest are absent; 23 inherited declared test file paths are also absent | No claim that the complete assimilation/current gate passes; this task does not replace absent behavior checks with unrelated assertions |
| Publish only the chosen source branch | Existing private `Fyralisinc/fyralisv1` repository | Source checkpoint `9cb20413` pushed successfully; independent remote readback matches exactly and main remains `e376cb59` | A final metadata-only receipt commit follows on the same branch; no cloud resources are provisioned |

## Existing backend assertion gaps

The complete non-PostgreSQL selection retains two failures in `tests/providers/test_codex_cli.py`:
`test_codex_cli_provider_runs_scientific_learning_stages` expects the phrase `never raw Evidence`;
`test_current_learning_wire_cannot_emit_the_saved_missing_dimension_failure` expects wire v4 while
the current schema identifies itself as v6. The failing assertions, hypothesis renderer/provider
functions and wire source are unchanged from input base `09154c36`, as recorded in
`baseline-failure-provenance.json`. Neither assertion is removed or loosened. This publication
does not resolve the underlying Learning contract/test mismatch or claim a fully passing backend.
The wider 68-file native run was deliberately bounded after 79 completed cases, including actual
wrong-source/handoff and candidate/qualification correction through native completion. Its
interruption and all executed case results remain in `pytest.xml.gz` and `pytest.log.gz`.

The focused native follow-up passes all five cases: database-enforced saved reads and restored
authority, lost-issuance recovery of the same selected method, incorrect pointer/check feedback
followed by a successful native repository trial, and promotion/restart plus a second employee
using a distinct authorized local binding. These are authored/provider-free native proofs, not
fresh model judgment. Exact outputs are preserved in `pytest-native.log.gz` and
`pytest-native.xml.gz`; `verification.json` separates every cohort and incomplete gate.

## Separate candidates, not silent retirement

The full [branch catalog](artifacts/cloud-source-baseline-20261028/branches.json) records every
inventoried local ref. The catalog deliberately does not label historical branches equivalent
solely because of ancestry or date. The following important separate candidates remain explicit:

- `codex/alpen-harness-live-loop-20261024` / `3bdd37ce`: current canonical-inquiry propagation,
  later identity integration and frozen-run storage/operator changes. Some routing/harness files
  are already represented in the captured current source, but full behavior equivalence is not
  established. Its production-resume records do not authorize resuming a paused run here.
- `codex/alpen-identity-core-20261025` / `2f6618d3`: native identity/provenance, rename/privacy,
  merge continuity and writer fencing. Its `c0c3179f` patch does not apply cleanly to this input's
  Object registry and current records. No partial patch was applied. Integrating it requires
  preserving both source-local binding semantics and its incoming regression assertions.
- Learning/recovery/storage/program candidates and older archived experiments remain on their
  original branches. The inventory records them as separate, not as obsolete or proven retained.
  This publication does not assert that every unmerged fix is available in the cloud baseline.

## Preservation and operational findings

Before preparation, the tracked binary diff and source copies were saved outside the repository
at `/tmp/fyralis-cloud-consolidation-20261028-01`. The source manifest captures 226 paths; the
runtime/test/configuration bytes are unchanged, while this task deliberately adds the new report,
plan/receipts and dated learning records. The unrelated untracked expert-review `.docx` remains
only in the original checkout. Over 16,000 raw artifact paths remain local; 54 small historical
JSON receipts supporting the carried current reports are included. Full artifacts and original
failed receipts are not deleted; some historical report links still refer to local-only bundles.

The malformed ref file `refs/heads/codex/outcome-feedback 2` blocked fetch. Its bytes are saved,
and its existing commit `ba76f088` is preserved under
`codex/recovered-outcome-feedback-copy-20261028` before the invalid filename is removed. The
legitimate `codex/outcome-feedback` ref is unchanged. No garbage collection or history rewrite
is performed. Fetch's subsequent all-ref object walk was bounded and stopped; remote refs and
push authorization were independently read using `ls-remote`, the connector and push dry-run.
The initial real push was bounded in a slow loose-object `__mmap` walk; a non-sparse attempt
enumerated the object set, counted slowly, then packed 4,251 objects / 11.35 MiB and failed with
RPC HTTP 400. Remote readback showed no branch. Original stacks/progress are preserved.
A temporary local Git publisher copies the required objects with buffered I/O and reuses untouched
historical objects through a read-only alternate. This preserves commit IDs/history and changes
only the publication transport. The retry uses command-local HTTP/1.1 and a 50 MiB post buffer;
no global Git setting is changed. The source push succeeds and exact `9cb20413` readback passes.
Its owned cache is retired after the final metadata-only head also passes remote SHA verification.

A fresh comparison of all 226 captured paths in the original checkout reports zero changed
source paths. The original branch stays `codex/company-harness-20261023`.

The actual Fyralis executable resolves to the Mac app's bundled `0.165.0-alpha.1.2`; the shell's
CLI is `0.147.0`. Their equality cannot be assumed when preparing Linux. No authentication file,
database dump, environment credential or newly provisioned infrastructure is part of this push.
The selected new-source secret-prefix scan has no matches. `npm ci` reports five inherited
dependency advisories; no dependency or lockfile is changed by this publication task.

No existing database, serving host, worker, paid-model allowance or human pause is changed.
Owned resources are this managed source checkout and its ignored dependency/build caches, retained
for the cloud-development handoff. Test fixtures create empty owned databases and retire them
through the existing OID/client-checked fixture cleanup. The final catalog has zero `fyralis_test_%`
databases. Free space is recorded in `verification.json`; no full company copy was created.

Records changed: this plan/report and compact inventory/proof receipts; current position, dated
journey, material source-selection decision and executable-selection lesson. TODO statuses are
unchanged: separate candidates retain their prior scope, and no new postponement is agreed here.

Removed now: only the backed-up malformed duplicate ref filename, after its commit was recovered.
No runtime path, contract, migration, assertion, valid branch, company data or original artifact
is retired by this task. Future candidate integration and cloud qualification remain visible gates.
