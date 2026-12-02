# AWS grounding and pre-Think readiness — December 2

Requirement: an accepted current AWS observation must resolve its exact intrinsic ARN primary,
reach durable READY through fresh managed authority, and become unreadable/unclaimable immediately
when authority narrows or pauses, including while projectors are stopped. Explicit correction must
restore successful reads and admission; ordinary replay must not clear explicit revocation.

Before implementation the native test failed at aws-unconfigured-v1/PENDING_GROUNDING. The canonical
core alone was not readiness. The candidate now passes the full provider-free native boundary.
No AWS tenant/provider call, model call, deployment, live migration, source activation or grant
expansion was performed. The independently authorized GitHub worker continues unchanged.

## Producer → consumer → durable recovery inventory

- Existing managed acquisition/raw custody and aws-evidence-v2 observation writer are preserved.
  No raw/parser/wire identity, retry allowance or source resource limit changes in this slice.
- Native Evidence composition uses a shared AWS current-configuration/current-grant helper and
  source-owned observer. The observer validates the accepted envelope with the existing bounded
  adapter, exact ARN/source item/locator and current account/region/type/access contract before
  projecting existing installation/primary/item authorization and lifecycle heads transactionally.
  It revalidates authority after writes, rolls back on change, preserves same-generation denial
  and never interprets omission as removal. The former inline loader is replaced, not duplicated.
- New work uses aws-resource-v1. ExactGroundingWorker provisions only the validated intrinsic
  aws.resource.arn as ObjectKind.OTHER through the existing ObjectRegistry and resolves it using
  the existing exact grounding path. No speculative resource graph or new object subsystem.
- ManagedSourcePreThinkWorker and its actual environment composition now bind AWS to the same
  helper and projected accepted references. They use existing readiness/authorization/outbox owners;
  Think and route release remain disabled. Cold construction and repeated processing are idempotent.
- Authorization snapshots bind AWS's native role reference. Current database read/outbox guards
  require current generation/digest/lifecycle, canonical head, custody witness, authorization versions
  and current AWS account/region/type/role scope. Projector absence cannot leave stale authorization.
- Evidence get/get_many/visible_ids and outbox claim/claim_events execute those database fences.
  Raw normalization, canonical writes, identity projection and read/publication retain their distinct
  existing database roles. No permission was added to make a test pass.

## Replacement, schema and release lifecycle

Added aws_authority.py and forward-only idempotent connector_runtime/057_aws_current_authority.sql.
Modified existing grounding/coordinator/authorization/pre-Think/Evidence wiring and focused proof.
No new tables, columns, credentials, configuration keys, feature flags, dependencies or services.
The migration changes the existing function definition while preserving all other source branches,
ownership/signature/grants. The bundle manifest/hash lock and exact current-count tests advance
278→279. Every prior SQL byte/hash is preserved; no historical migration was edited or reordered.

Historical aws-unconfigured-v1 work remains unchanged and unqualified; there is no automatic
reclassification, redrive or reauthorization. No data, receipt or failed proof was deleted. No
compatibility flag or temporary duplicate runtime remains. Existing v2 writer semantics are unchanged.
Apply the new migration before promoting the matching consumer/identity runtime; no deployment was
performed here. An older code rollback must not be used to bypass the new current-authority guard;
AWS should remain fenced if its matching readiness owner is unavailable. Schema history rolls forward.

## Executed proof

31 focused checks pass, zero skips: tests/app/test_source_activation_aws.py,
tests/app/test_bounded_source_ingestion_capability.py and tests/connectors/test_aws_native.py.
The False parameter retains original acquisition assertions. The True path adds actual native
Evidence composition, observer, exact grounding, managed pre-Think environment composition,
PostgreSQL readiness and all read/claim boundaries. The nonowner wrapper repeats the operation
using existing source-runtime normalization, evidence-coordinator persistence, identity-repair-redrive
projection/grounding and assimilation reads/claims; each role proves NOSUPERUSER/NOBYPASSRLS.
Source controls and late-failure injection use the synthetic database owner. SDK/network, Kafka/S3
transports and the configuration loader are substituted; this is not live AWS or deployed Kafka proof.

Positive and hostile controls include wrong tenant/generation/role/scope/compartments, runtime and
lifecycle pause, cold reconstruction, advancing-clock custody retry, lost ACK/replay, older arrivals,
value reversion, prior normalized-version quarantine, successor denial, exact ARN identity, durable
READY/current reads, stopped-projector region/type/role narrowing denial, full projection rollback
when authority changes after writes, same-generation explicit revocation surviving replay, and a
reviewed successor plus fresh native custody restoring READY/readability. Both generic and selected
outbox claim methods deny stale authority; the corrected successor permits a synthetic native
claim. No Think execution or external release follows from that claim.

The migration is exercised fresh, against a reconstructed exact prior guard and a second direct
application; the upgraded function matches byte-for-byte and all unaffected branches survive.
Seven migration/package checks pass: immutable hash inventory, tamper/ordering mechanics,
reproducible wheel/exact bytes, installed-wheel execution outside checkout and exact CLI/release
inspection. Ruff/format and scoped whitespace pass. Static consolidation preservation passes after
explicit witness review: only the additive manifest fixture fingerprint and two count-dependent
witness bodies/assertions change. Every original assertion is retained with 278→279 substitution;
no witness, fixture, test target or guarantee is removed. Review script validates the complete
manifest delta and all prior SQL digests, rather than regenerating fingerprints to hide a mismatch.
No unrelated application/frontend or paid qualification suite was run.

Private receipts under /home/sarthak/fyralis-live-qualification/production-foundation-20261201:
aws-readiness-final-20261202.xml, aws-migration-package-20261202.xml and
review-aws-migration-witness-20261202.py. Original RED and intermediate receipts are retained.
An initial missing manifest entry, an incorrect comparison against the unhashed native credential
reference, absent/DSN-form test environment inputs and use of an authority-reader role for raw
locking/citation APIs were corrected. These fixture/refactor failures do not justify broader grants.

## Remaining gates

Provider-free AWS grounding/readiness is closed for this selected metadata profile. Actual AWS
cross-account consent, revocation/reconnect, representative pagination/load and deployment remain
unqualified. Source configuration must identify the reviewed generation/artifact; no old artifact
fallback is added. Migration/grant/role behavior is proved synthetically, not applied to a real
account or running onboarding deployment. Historical unconfigured work has no promotion claim.
Employee serving, cloud/domain, all-source readiness and Think/model search remain deferred.

Synthetic proof databases use empty schemas and existing local PostgreSQL. Fixtures check OID and
zero clients before retirement; final catalog check shows no remaining fyralis_test_* or
fyralis_pr1c_* databases. No full company copy or retained owned proof database was added. At final
observation free disk was8.1GiB; current qualification stores remain in active use.

GitHub read-only checkpoint at11:19:57UTC (17:04:57Nepal): generation2 HEALTHY; attempt36 RUNNING,
fresh lease/no failure;44,050cached inputs,56,735lexical chunks/0published vectors. This is progress,
not complete publication. Exact full input/vector/current-read audit and final managed restart
remain open. aws-readiness-cleanup-github-20261202.json preserves that observation and cleanup.
