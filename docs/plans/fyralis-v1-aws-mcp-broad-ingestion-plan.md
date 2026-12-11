# Fyralis V1 broad AWS MCP ingestion plan

December 2 readiness continuation: the provider-free native path now proves exact ARN grounding,
current authorization, managed pre-Think composition, stopped-projector read/claim denial and
reviewed successor recovery under existing nonowner roles. Migration057/bundle279 and package
proof pass. Historical unconfigured work and real cross-account/deployment qualification remain
unpromoted. See [readiness proof](../reports/aws-prethink-readiness-20261202.md).

December 2 native core: latest-observed tagged-resource ordering and actual Evidence composition
now have positive provider-free native canonical/replay/reversion proof. This supersedes the older
claim that acquisition/normalization alone established end-to-end composition. Grounding/pre-Think,
nonowner release and live cross-account qualification remain open. See
[core proof](../reports/aws-observation-core-20261202.md).

> Superseded by native cross-account AWS acquisition. On 2026-11-08 the reviewed selected-region,
> selected-resource-type Tagging API core was composed into production polling and normalization
> with PostgreSQL checkpoints, botocore pre-parse object custody, workload-identity AssumeRole and
> custody-first restart. The remaining work is generated IAM/CloudFormation onboarding, broader
> provider-derived discovery where safely permitted, live cross-account lifecycle qualification and
> target-deployment recovery—not MCP source acquisition.

- **Date:** 2026-11-04
- **Status:** provider-free implementation complete; live qualification deferred
- **Purpose:** replace the obsolete selected-CloudFormation AWS MCP prototype with the broadest
  safe account/profile-scoped read boundary supported by the current managed AWS MCP server.

## Current evidence

The committed V1 source pins `aws___call_aws`, selected regions and selected CloudFormation stacks.
AWS deprecated that tool on 2026-07-15 and removed it from the managed server on 2026-08-31. The
current server exposes eight tools; authenticated API access is now performed through
`aws___run_script`, with `aws___get_tasks` for a long-running result. `run_script` supplies a
sandboxed `call_boto3` function, auto-paginates service calls up to the provider bound and returns an
API-call audit alongside the script result.

AWS documents that the managed server forwards the caller's IAM authority to downstream services.
The source must therefore require SigV4 through an explicitly configured profile, proxy read-only
filtering and a least-privilege read role. Those controls complement rather than replace the
source-owned fixed-script allowlist.

## Smallest broad executable core

One disabled installation contains an explicit, bounded set of profile/account pairs. It does not
contain selected resources. For each pair the connector:

1. runs a fixed identity/region discovery script and rejects a different account;
2. discovers every enabled commercial partition region returned by the account, minus optional
   exact exclusions;
3. runs fixed collector scripts for global and regional data families;
4. verifies the returned API-call audit contains exactly the service/operation/region calls named
   by the script result;
5. places every exact `run_script`/`get_tasks` exchange into raw V3 custody before parsing;
6. retains every successful provider result as a generic AWS observation without guessing a
   cross-service schema; and
7. emits a terminal receipt that distinguishes observed, excluded, inaccessible and unsupported
   collectors. Absence and access denial are never deletion evidence.

The initial built-in collector manifest covers identity; Organizations/IAM governance; Resource
Explorer, Config and tag inventory; compute, networking, storage, databases, application runtimes,
security findings, observability/audit, data/AI and cost metadata through safe List/Describe/Get/
Search/Lookup operations. The manifest is source-owned and versioned. Optional service/region
exclusions may narrow it; callers cannot add scripts or operations.

## Deliberate data boundary

Included: resource inventories, configuration, relationships, tags, policies, posture/findings,
deployment state, audit history, log and metric metadata, cost/usage summaries and object metadata.

Excluded even when IAM could read them: secret values, decrypted secure parameters, credentials,
session tokens, KMS plaintext, S3 object bodies, database/table rows, snapshots, container layers,
presigned URLs and arbitrary file payloads. Public AWS documentation and skills may qualify the
manifest but are not tenant data and are not ingested.

Some services expose detail only after a list call yields an identifier. V2 admits only a named
collector whose fixed script performs that exact list-to-read sequence. It does not infer arbitrary
API calls from operation-name prefixes. New AWS services or schemas remain a named catalogue gap
until a fixed safe collector is added and proved.

## Bounds and failure semantics

Defaults cap one run at 32 accounts, 40 regions per account, 5,000 MCP exchanges, 250,000 provider
items, 8 MiB per exact result and 256 MiB total exact exchanges. A working task may be polled at
most 20 times. Repeated task IDs, changed task identity, malformed/duplicate API-call audit entries,
unknown record shapes, unexpected operations, account/region escape, quota exhaustion and any
bound crossing fail the run rather than silently sample it.

Access-denied and unavailable-service results produce terminal inaccessible/unsupported coverage;
they are not empty inventories. The source cannot certify AWS-wide completeness because IAM,
service enablement, provider pagination ceilings and unsupported identifier-dependent APIs constrain
visibility.

## Significant-change lifecycle accounting

### Add

- V2 profile/account authority, fixed collector manifest and generated `run_script` plans;
- task-poll planning and result parsing;
- generic account observation and current coverage receipt;
- focused fixtures/tests for drift, fixed scripts, account/region fencing, task replay, custody,
  bounds, access narrowing and candidate admission.

### Modify

- `src/fyralis/connectors/aws/` and its focused tests/fixtures;
- the five-source cross-source test only where it imports the superseded AWS public contract;
- the existing five-source plan and current learning records at closeout.

### Supersede, retire and delete

- supersede `AwsMcpAuthorityV1`, selected stacks/statuses and CloudFormation-only record semantics;
- delete `aws___call_aws`, CLI-command planning, V1 fixtures and V1 public exports;
- provide no V1/V2 dual path because V1 is disabled, unactivated and targets a removed tool.

### Deliberately preserve

- Git history and the committed V1 plan/decision/journey evidence;
- shared MCP transport and raw V3 custody;
- the existing inert `fyralis.v1.raw.aws` topic;
- every native AWS-related path and all other connectors;
- schemas, migrations, receipts, failed-run artifacts and the unrelated untracked reports.

### Explicit no-change categories

- **Schemas/migrations:** none.
- **Configuration/deployment:** no secrets, CLI, Helm, application role or worker activation.
- **Canonical contracts:** no shared normalizer registration or Evidence write.
- **Models/Think/routes:** none.
- **Compatibility:** no temporary path or feature flag.

## Provider-free gates

- exact current tool profile (`run_script`, `get_tasks`) and schema drift failure;
- endpoint, profile, account and region authority fencing;
- byte-identical source-generated scripts and rejection of caller code, presigned URLs, removed
  tools and write/secret/bulk operations;
- automatic all-enabled-region planning with exact optional exclusions;
- exact API-call audit reconciliation and strict generic result preservation;
- V3 custody before parse for immediate and task-polled results;
- replay, repeated-task, hostile-shape, access-narrowing and all bound failures;
- current terminal coverage required before an in-memory Evidence candidate;
- focused/shared/cross-source/architecture/public-snapshot/Ruff/mypy/diff/broader regression.

## Deferred live gate

Provider credentials, live catalogue capture, real account/profile/region discovery, IAM denial
proof, service quotas, task expiry, load/restart, semantic comparison, scheduling, deployment and
canonical promotion remain deferred. Live qualification must retain the exact tool catalogue and
prove a representative multi-region account before any worker or canonical writer is authorized.

## Implementation closeout

The provider-free V2 boundary is complete. Its built-in manifest contains 12 collector families,
114 named read operations and 65 AWS services. The implementation replaces the removed V1 tool and
CloudFormation-specific contract completely; no compatibility path, deployed worker, provider
credential, live AWS call or canonical write was introduced.

Proof remains deliberately narrower than live-provider qualification:

- 15 focused AWS and cross-source checks pass;
- the 57-check affected shared gate completes with 54 passes and three explicit Kafka environment
  skips;
- the 1,029-check connector suite exits successfully with only its existing environment-gated
  skips;
- all three public-contract snapshot checks pass;
- the architecture boundary has 18 passes and one known unrelated failure caused by four
  pre-existing imports in `src/fyralis/app/jira_mcp_onboarding.py`;
- repository-wide Ruff lint, strict mypy over 431 source files and diff hygiene pass; and
- every affected file is formatted. The repository-wide formatter still reports the unchanged
  baseline of 119 unrelated files requiring formatting, with 975 files already formatted.

Closeout records changed because the provider tool removal materially changed the architecture:
`journey.md` records the current position and proof, `decisions.md` records the full V1 replacement,
`learnings.md` records the reusable contract-replacement lesson, and `todo.md` assigns all live
qualification and activation work to TODO-20261104-134. No schema, migration, configuration,
runtime-composition or deployment record required a change.
