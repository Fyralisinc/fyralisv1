# Current ingestion integration against the consolidated branch — 2026-11-23

The requested base is `codex/fyralisv1-consolidated` at
`fc6e076bac6bce827c2af98d247b5b85028d1a1a`. It already contains ingestion tip
`53897a1bf013c3ada0979610e945914207d013ba` as an ancestor. Current ingestion was
checkpointed on `codex/design-partner-ingestion-v1` at `b98012f0`; reconciling that
checkpoint with consolidated requires 11 conflict paths, rather than the superseded
direct-pilot merge's 308. The older isolated pilot worktree and failed receipts remain intact.

## Replacement and preservation

- Added: the committed onboarding, Jira BYOC authorization service, source retrieval,
  GitHub code acquisition/embedding recovery and release-hardening delta, plus this review receipt.
- Modified: the combined retrieval reader, database inventory/policy pin, migration manifest/lock,
  release tests, dependency lock, public schema snapshot and four learning records.
- Superseded: direct integration against `codex/pilot-consolidation-20261120`; no worktree or
  historical migration was deleted. No compatibility runtime or feature flag was introduced.
- Preserved: consolidated product behavior, typed source correction, Notion identity/scope rules,
  independently appended Evidence tests, security-definer function verification, all source
  connections/generations, historical SQL bytes and the pinned 2-CPU workload. Think stays disabled.

The [conflict inventory](artifacts/consolidated-ingestion-pr-20261123/resolution-inventory.json)
records both sides of every conflicted hunk. Learning histories were unioned. Retrieval preserves
the target's implementation, modifying only `_exact_source_reads` to accept the actual native
Jira locator and issue-key attributes, retaining source-instance and current-access fences.
The independently appended Evidence recovery and empty/control tests remain whole.

Both donors' historical SQL files are byte-identical to their original commits:
[277 consolidated and 246 ingestion files checked](artifacts/consolidated-ingestion-pr-20261123/historical-sql-preservation.json).
The combined ordered bundle has 278 migrations: the target's 277 plus
`retrieval/012_github_pull_bases.sql`. No applied migration was rewritten or reordered.

The UV lock retains the target's media dependencies together with the ingestion security updates.
The public contract snapshot was regenerated for the combined model definitions; native colon-shaped
source references are covered by schema tests and authorized-reader tests.

## Executed proof and corrections

The [check receipt](artifacts/consolidated-ingestion-pr-20261123/checks.json) records outcomes,
including failures rather than replacing them with a success-only record. Full local receipts
are in `/home/sarthak/fyralis-live-qualification/consolidated-ingestion-pr-20261123`.

- Combined native retrieval: 43 passed, including native normalizer-to-canonical/current reads,
  ambiguity correction, source-instance binding, Notion aliases and thread/family paging.
- Release/authentication/contract checks: 122 passed; the initial installed-wheel check failed
  because core CLI startup eagerly imported optional Discord transports.
- Correction: import local role composition only for the `role` command. Role run/probe behavior
  and shutdown handling remain covered; existing tests now patch the owning composition module.
  The unchanged installed-wheel test exercises core CLI commands outside the checkout with only
  core dependencies, including packaged migration and policy inspection. Final installed-wheel
  rerun passed. The preceding role/packaging run passed all other 29 cases; its remaining release
  inspection failure used the earlier unsorted policy bytes and is retained in the receipts.
- Fresh non-owner database rehearsal: all three database policy/history tests pass. The first
  configured rehearsal exposed `whatsapp_gateway_repair_requests`, already present in the target's
  historical SQL and gateway producer/consumer, but missing from its approved object inventory.
  Registered that exact table and repinned policy bytes. Principal grants and SQL are unchanged;
  unapproved views/functions and migration-history violations remain rejected.
- `make consolidation-check`: passed after reviewed witness updates. All 109 named guarantees and
  existing assertions remain. [Witness review](artifacts/consolidated-ingestion-pr-20261123/witness-review.json)
  limits fixture repins to the reviewed Makefile release recipes, native retrieval reader/types and
  append-only migration manifest; migration-count assertions move from 277 to 278 without dropping
  byte-for-byte wheel/lock checks.
- `make test-consolidation-behaviors`: executed; 13 passed before the existing author-guidance
  assertion failed. Its policy, provider, test and fixture are
  [byte-identical to the target](artifacts/consolidated-ingestion-pr-20261123/unchanged-author-guidance.json).
  The expected phrase “The host rechecks mechanical admission and atomic publication” is absent.
  This is an open target-side gate, not an ingestion success claim; no unrelated prompt or assertion
  was changed to conceal it. Keep the PR draft pending that gate's resolution and CI.

## Limits and rollout

This PR packages and reconciles engineering progress; it does not mark every source production-ready.
Full default-branch GitHub embedding completion/restart qualification, model-issued `search_code`,
remaining live source/Drive qualifications, cloud release/deployment and public events retain their
existing open status. Employee access and domain/Cloudflare remain deferred. No provider credentials,
customer data, deployments, source permissions or model allowances were changed by this integration.

Push only `codex/design-partner-ingestion-v1` and open the requested draft PR against consolidated;
no direct target/main push, force-push or PR merge. Deploying the combined release requires separate
qualification against its actual built bytes; the currently running pinned images are unaffected.
