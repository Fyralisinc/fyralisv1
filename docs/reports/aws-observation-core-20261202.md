# AWS observation ordering and native canonical intake — December 2

Requirement: selected AWS tagged-resource observations must survive custody retry and normalized
replay, advance a usable canonical head, preserve value reversions and reject stale authority.
The human accepted latest-observed metadata semantics; this does not claim provider change time,
complete AWS history, absence-as-deletion or complete pre-Think readiness.

The native RED first exposed missing Evidence composition, then an existing writer declaring total
ordering with revision_order=None. The ledger correctly stored a revision conflict without a head
or grounding work. An advancing-clock retry additionally exposed recomputation of prepared
next_eligible_at: the existing custody guard rejected changed cursor intent. Preserve these failures;
the initial test environment lacked its admin DSN, and one proof query used an incorrect table name.
Neither is evidence of a runtime defect. Private failed/corrected receipts remain retained.

## Affected paths and lifecycle

- Producer: connectors/aws/native.py now emits aws-evidence-v2. Ordering is exact integer UTC
  microseconds from the raw receipt's retained captured_at, never normalization/replay time.
  Revision identity combines observation order and content digest, so A→B→A can advance. Repeated
  observations at distinct times are distinct retained revisions; exact replay is duplicate-safe.
  Attributes explicitly identify acquisition observation time; source_updated_at remains unknown.
  Equal-time different content remains a conflict; clock reversal cannot overwrite a newer head.
- Managed acquisition: source_activation_aws.py reuses a prepared attempt's next-eligible time
  rather than computing a new intent on retry. Capture command/time and original bytes remain.
- Consumers/composition: the existing native Evidence root now registers AWS using the existing
  bounded capability, persisted raw normalizer, descriptor owner and coordinator. It requires the
  authority database and checks tenant/source/generation, protected artifact, current lifecycle,
  reviewed role/scope/credential reference and the exact current acquisition grant, including its
  digest, enabled and pause flags. No SDK/provider calls occur in this consumer.
- Poll and raw roots already use the same AWS worker/normalizer, so the writer correction reaches
  those active producers without a second writer. Standalone capture_next and disabled canaries
  retain custody and control-only behavior. Parser aws-tagged-resource-v1 and raw V3 are unchanged.
- Active aws-evidence-v1 writing/acceptance is superseded; the new native consumer explicitly
  quarantines old-version normalized frames. No automatic historical redrive or data rewrite.
  Historical raw/normalized receipts, conflicts and migrations are preserved. Public class/API
  names remain because the acquisition/parser contracts are unchanged; no dual runtime is added.
- No schema, migration, dependency, configuration key, service, feature flag, model budget or
  deployment changed. No AWS source was activated, and no real AWS tenant was contacted.

## Executed proof and limits

Thirty focused checks pass with zero skips in tests/app/test_source_activation_aws.py,
tests/app/test_bounded_source_ingestion_capability.py and tests/connectors/test_aws_native.py.
The original acquisition test/assertions survive in the False parameter; True adds actual native
composition, PostgreSQL lifecycle/ledger/coordinator and persisted checkpoint normalization.
SDK/Kafka/object transports and the environment config loader are substituted. This is not a
nonowner production-grant rehearsal or live-account qualification.

The native path proves failed publication→later retry without another provider read, retained
observation time, missing-authority-database rejection, artifact/role/scope/compartment/tenant/
generation drift rejection, runtime pause and lifecycle pause rejection, explicit resume/activation
and cold reconstruction, durable outcome before lost ACK followed by duplicate-safe replay,
newer-before-older delivery, historical retention, A→B→A head advancement, old-version quarantine
and successor-generation denial. Control records complete through the actual coordinator. Existing
connector gates retain empty/control-only behavior and real SDK preparse custody with substituted
HTTPS send. Four observations yield four immutable Evidence items, with only three routed arrivals;
the late observation cannot move the head.

All three grounding rows remain PENDING_GROUNDING with aws-unconfigured-v1. AWS grounding/current
catalog/authorization and pre-Think worker wiring remain unimplemented; this positive canonical
core is the prerequisite for deciding those layers, not proof of READY or authorized retrieval.
Nonowner composition, real account lifecycle/load and exact release deployment also remain open.

Scoped Ruff/format, whitespace and static consolidation preservation checks pass. No unrelated
application/frontend suite is used as confidence evidence. Exact private final XML:
/home/sarthak/fyralis-live-qualification/production-foundation-20261201/aws-observation-grant-final-20261202.xml.
Synthetic test databases use empty schemas on the existing local PostgreSQL, not company copies;
fixture retirement checks exact OID/clients and final catalog absence. No persistent copy added.

Rollout must deliver the v2 consumer before its producer; this change was not deployed. Old consumers
reject v2, so rolling only the producer is not qualification. Do not roll back normalized semantics
by relabelling frames as v1; preserve custody and roll forward. No temporary compatibility owner or
cleanup flag is needed; no historical data or evidence was removed.

Final cleanup receipt aws-core-cleanup-and-indexing-20261202.json confirms zero remaining
fyralis_test_* databases; filesystem free8.2GiB at observation. No owned proof copy retained;
existing qualification stores remain in active use and were not deleted or modified by AWS tests.
The independently authorized GitHub attempt36 continues, cache42,050 with0publishedvectors at
10:18:53UTC; this AWS change neither restarts that worker nor qualifies its publication.
