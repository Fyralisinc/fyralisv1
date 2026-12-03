# Ingestion reconciliation with consolidated — 2026-12-01

The user authorized resolving the six overlaps between ingestion `c2b12c8b` and consolidated
`e668d7cd`, retaining both branches, scoped checks, pushing the existing ingestion branch and
opening a draft PR into `codex/fyralisv1-consolidated`. No target push or PR merge is authorized.
The prior integration report remains [historical evidence](consolidated-ingestion-pr-20261123.md).

## Requirement and affected paths

The combined release must preserve guided onboarding, Jira broker authorization, GitHub code
acquisition/PR bases/embedding recovery, typed source retrieval and release hardening alongside
the target's canonical CI, formatter output and independent current-behavior assertions.

- Database policy: keep ingestion's GitHub installation-authority INSERT/SELECT and read-only
  code-progress metadata grants, approved existing WhatsApp repair table and pinned policy bytes.
  Keep consolidated's equivalent function-grant inspection/application cleanup. No grant widened
  beyond the already committed ingestion policy; no security-definer validation removed.
- Preservation manifest: retain all 109 required IDs, full test bodies, parameters, setups and
  assertion mappings from the deliberately combined manifest. Review the conflicting Makefile
  and retrieval fixture hashes against actual combined bytes, rather than refreshing blindly.
- Learning records: retain both dated histories; add the current reconciliation position and
  resumed publication status. Prior failed receipts and incomplete qualifications remain.
- Clean overlaps: inventory all ingestion-modified Python files, not just conflict markers.
  Only database policy has an incoming semantic change. Other ingestion Python ASTs survive the merge;
  the Makefile differs from the latest target only in the existing model/signature release recipes.

See [resolution inventory](artifacts/ingestion-consolidated-reconciliation-20261201/resolution-inventory.json),
[full-witness review](artifacts/ingestion-consolidated-reconciliation-20261201/witness-review.json)
and [preservation proof](artifacts/ingestion-consolidated-reconciliation-20261201/preservation-proof.json).

## Added, changed, retired and preserved

Added this review and compact proof receipts; changed the six resolved paths plus five narrowly
formatted ingestion files required by the incoming canonical format gate. The five formatting
changes have [identical Python ASTs](artifacts/ingestion-consolidated-reconciliation-20261201/format-review.json).
Updated fixture pins for those exact reviewed bytes. Superseded the stale merge preview against
`fc6e076b`; preserved its report and all historical failures. No runtime path, compatibility layer, feature flag or serialized contract was introduced or
retired by the reconciliation. The canonical architecture gate exposed four pre-existing
ingestion imports that bypassed public package boundaries. Corrected the scheduler and Jira
configuration consumer to use public package exports; exposed the existing CodeEmbeddingModelV1
protocol and GitHubAcquisitionUnavailable exception through those packages. Class implementations,
authorized reads, queue/capture publication, checkpoint/recovery owners and transport controls
are unchanged. Existing native scheduler and Jira onboarding/refresh/restart tests cover the
affected consumers; no extra facade or runtime indirection was added.

Both donors' historical migration SQL bytes are preserved: ingestion 278 and consolidated 277,
with the existing combined 278-migration manifest unchanged. Effective database policy JSON is
byte-identical to ingestion `c2b12c8b`. No migration, dependency, schema or provider configuration
was newly introduced by this reconciliation. The PR still contains the previously committed
GitHub PR-base migration and authorization/configuration features described in the prior report.

The new-worktree attempt stopped on disk capacity without changing the source branch. Reused the
existing clean isolated worktree instead. Pruned unused package caches and, after explicit human
authorization, old Docker build cache and 21 obsolete collaboration image tags after checking every
Docker container and Kubernetes workload/controller reference. Containers, volumes, current and
rollback references, original databases and source/qualification evidence were preserved. The
private cleanup receipt retains the exact image list and space result.

## Executed proof

[Compact test receipt](artifacts/ingestion-consolidated-reconciliation-20261201/checks.json).
Detailed local logs: `/home/sarthak/fyralis-live-qualification/ingestion-consolidated-20261201`.

- Database policy contracts, three real disposable non-owner/history rehearsals, source-poll
  composition and CLI role handling: 39 passed, zero skipped.
- Native source retrieval, complete source reads, reference grammar, migration bundle,
  reproducible wheel/fresh core install and release contracts: 58 passed, zero skipped.
- Scoped Ruff lint passed across all 85 Python paths in the proposed PR. Five formatting-only
  corrections preserve ASTs; final format and preservation checks pass.
- Initial `make consolidation-check` passed after deliberate witness review. The final fixture
  repin changes only the AST-identical formatted native retrieval file; every test body still matches.

- Public-import consumer checks: 26 passed in the first 27-case scheduler/Jira run. One test
  completed its non-owner pipeline/RLS assertions, then the shared disposable-database teardown
  observed one backend connection instead of zero. The same isolated case passed on the unchanged
  parent and on the candidate rerun. Preserve the initial failure; no fixture assertion was removed,
  retry policy introduced, client forcibly disconnected or runtime reliability improvement claimed.
  Native Jira broker authorization, refresh, successor and cold service restart checks passed.
- Contracts passed without regenerating the snapshot. Architecture passed against the unchanged
  532-occurrence reviewed baseline after public-import correction; no baseline entries were added.
- The completed fresh-wheel test environment was retired after retaining its passing receipt,
  wheel artifact/digest and checking for active executable consumers. Original qualification
  evidence and running environments remain. This reclaimed additional space without deleting data.

- Mandatory `make test-consolidation-behaviors`: 249 passed, zero failures/skips, including the
  preservation mutation controls. The previous November 23 author-guidance failure remains
  historical evidence; today’s combined target fixtures and runtime pass this named gate.
- Final preservation checker, scoped lint/format, dependency-lock consistency and whitespace
  checks pass. No frontend tests or live/paid/scale qualification were run for this backend merge.
- All 38 Kubernetes workload-spec digests match the pre-work snapshot. The single completed
  synthetic helper database left by the teardown assertion was identified by exact local OID,
  checked for the expected completed synthetic job and zero clients, then retired without forced
  disconnections after the matching rerun passed. Its final helper catalog is empty; private
  receipts preserve the failure, cleanup checks and resulting free space. Original source databases
  and all current workloads remain untouched. Generated provider-free gate output was preserved
  outside the checkout rather than committed as live evidence.

No new architectural decision was needed: public-package imports follow the existing rule. Both
branches’ decision/learning histories are preserved; journey and TODO add this resumed task and
actual proof. No duplicate lesson or empty decision entry was added.

## Qualification and rollout limits

This is a reconciled engineering draft, not an all-source production-readiness or performance claim.
Full default-branch embedding completion, model-issued `search_code`, remaining live source/Drive
checks, cloud release/deployment and public ingress remain separately open. Employee access and
domain/Cloudflare remain deferred. Think remains disabled; no model contact, provider mutation,
source authorization change, worker restart, image rollout or deployment-spec mutation is part
of this work. Existing 2-CPU workload limits are unchanged.

CI and owner review remain separate gates after PR publication. No release or tag is created.
Deploying or reverting application code requires the existing release process; historical schema
is retained and any later schema correction must roll forward.
