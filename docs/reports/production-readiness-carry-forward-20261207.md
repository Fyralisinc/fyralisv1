# Production-readiness branch: SAP carry-forward review — December 7

## Current position

Audited `fix/ingestion-production-foundation` at **e0873b6f**, against consolidated base
`codex/fyralisv1-consolidated` **3ae54d25**. The starting working tree was clean. The branch adds
**33 commits, 121 changed files: 24 runtime Python files, 39 test files, 42 documentation files
and 16 other files**. Runtime diff: 990 added/91 removed lines. Most additions are tests and records.

Production-readiness and other-source work are now held for SAP. Phase 4 recovery/operations was
active; Phase 3 indexing, exact release and external qualification remained unfinished. The last
recorded runtime observation is **December 4**, not today: GitHub 72,590/85,181 cached inputs,
zero published vectors, worker 2 CPU/2 GiB. No fresh runtime check or shutdown was performed.
This audit changes documentation only; Think/release remain the required disabled policy.

## What this branch actually adds

| Area | Addition or correction | Carry into an SAP-focused product? |
| --- | --- | --- |
| Shared operator security | Password-hash login; bounded attempts; idle/absolute session expiry, logout/replacement/restart recovery; runtime validation and Helm Secret wiring | **Yes**, including composition, Helm/validator wiring and tests. |
| Shared HTTP boundary | Common connection cap and absolute admission deadline; complete headers/body admission; integrated into admin, webhook, broker, trial/device and health listeners | **Yes**, with listener wiring and correction/rejection tests. |
| Shared raw custody | Close acquired S3 response bodies on success and rejected/error reads; same correction for code snapshot objects | **Yes** for raw S3; code-object fix if retained. Not promoted to the running GitHub image. |
| Shared database recovery | Backup-only SELECT RLS policies without BYPASSRLS; exact visibility admission and locks; complete 12-schema backup inventory; policy-bound schema digest; exact PostgreSQL/vector restore pins | **Yes**: access policy, recovery tool and tests together. Qualified on synthetic databases. |
| Shared Kafka recovery | Validate the whole archive, topology, ordered offsets, binary fields and inactive/uncommitted target groups before mutation; preserve exact post-restore checks | **Yes** if Kafka remains; recovery tooling, not a new Kafka runtime. |
| Deployment/operations | Reject malformed rendered environments before bundle normalization; original-storage identity and credential preflight before local transport repair | Keep the validator and recovery principles; lab addresses/names are historical. |
| Shared reliability evidence | Nonowner upgrade/restore, custody/log/SQL consistency, stale-authority fences, explicit correction, commit-before-ACK process death, managed role integration and shared-service restart | **Yes**: preserve harnesses/assertions; port Jira fixtures if removing Jira. |
| AWS source completion | Observation ordering by acquisition time, current authority, native canonical intake, ARN grounding and pre-Think readiness; one new AWS migration | Optional implementation/reference; not generic SAP support. |
| GitHub code indexing | Reduced retained text/raw-byte/graph-reference allocations; native current-default recovery at unchanged 2 CPU/2 GiB | Conditional on retaining `code_index`; full publication/restart still open. |
| Slack/Fresh and Jira operations | Endpoint recovery, explicitly scoped current-log receipt namespace, Slack decoder promotion, credential/successor/managed polling recovery proofs | Keep shared assertions/lessons; exclude live grants and source-specific state. |

**This is significant shared hardening, not merely connector tweaks.** Equally, the raw custody
protocols, checkpoints, normalization/DLQ/redrive, canonical idempotency, tenant/source authority,
Evidence/outbox and grounding framework largely existed at the base. Their recovery guarantees
were exercised and strengthened here. `ingestion/coordinator.py` changes by one AWS policy entry;
`connectors/runtime/kafka.py`, `normalization.py` and the Evidence implementation are unchanged.

The model/product packages (`answering`, `semantic_loop`, `workflows`, `providers`, `retrieval`,
`memory`, `objects`, `execution`, `tools`, `product`, `foundation`) and `evidence` have **no branch
diff**. Carry their existing base implementation too: this readiness diff alone is not Fyralis.
No new Think/model-quality qualification is established.

## Minimum carry-forward packet

1. **Implementation with wiring:** `app/source_admin_password.py`, `source_onboarding_admin_http.py`,
   `source_onboarding_runtime.py`, relevant CLI/Helm settings; `app/bounded_ingestion_http.py` and
   retained listener integrations; `connectors/runtime/s3.py`; `app/database_access.py` together
   with `scripts/rehearse_deployment_recovery.py` and its access-policy inventory; Kafka restore
   admission in `scripts/local_kafka_restore_state.py`; `scripts/check_deployment.py`.
2. **Matching proof:** operator/session and HTTP admission tests; S3 close/correction tests;
   RLS backup/restore and migration-prefix witnesses; Kafka admission/replay tests; managed
   transport and commit-before-ACK recovery tests. Preserve named behavior mappings in
   `scripts/consolidation_guarantees.json`, its existing checker and relevant Make targets.
   Do not delete a Jira fixture and silently lose the shared guarantee it witnesses.
3. **History and reproducibility:** migration files/manifest/hash lock, access policy, dependency
   locks/build settings, accepted decisions and compact failure/proof references. Preserve private
   receipts in controlled custody; do not commit or transplant real tenant content/secrets, local
   database/object/cache copies, provider grants, live namespace state or old credential mounts.

Useful implementation anchors: operator `89054168`; shared listener `bbd588b8`, `a96350a7`,
`d5bb995b`, `ef9aa521`; rendered-env `2d2642ad`; database recovery `81be44f0`, `1da7cc01`;
Kafka recovery `e81000e8`; S3 lifetime `fe34da3e`. These are audit locators, **not a claim that
isolated cherry-picks have no dependencies**. Memory work `ad038aac` is conditional on code indexing.

## Recommendation for the possible new repository

Use the audited full snapshot **e0873b6f** as the preservation baseline, then remove unwanted
provider behavior in an explicit, checked extraction. This preserves independent security/recovery fixes; repository creation or source disconnection
has not been performed.

“Fyralis minus existing sources” is not currently a directory deletion. Shared Kafka source lists,
observation unions, normalized/authority adapters, coordinator grounding policies, onboarding
catalog, app composition roots, database policies/migrations and tests contain provider coupling.
Inventory and replace those boundaries together; keep historical migrations intact. SAP is absent
from the inspected connector/ingestion/catalog implementation. Its source identity, authorization,
record/revision/deletion semantics, scope, grounding and runtime registrations need explicit design.
Do not assume the AWS timestamp policy or Jira object model applies to SAP.

Retain the model/product implementation and its existing gates; first prove one bounded SAP
acquisition → raw custody → normalization → canonical/current Evidence → grounding/read path,
including pause/revocation and correction/replay, before pursuing wider SAP coverage or renewed
production qualification. Removal and SAP-specific implementation remain future work; no plugin framework or model rewrite is proposed.

Evidence: [foundation](ingestion-production-foundation-20261201.md),
[HTTP admission](ingestion-listener-admission-20261203.md),
[RLS recovery](rls-backup-boundary-20261203.md),
[Kafka recovery](kafka-restore-admission-20261203.md),
[S3 response lifetime](object-stream-and-restore-20261203.md),
[upgrade/artifact limits](runtime-alignment-and-prefix-upgrade-20261203.md),
[managed transport/restart](managed-transport-service-restart-20261204.md).
Evidence limits: component/native/local recovery results are not production qualification. The
15-minute freshness/zero acknowledged-loss/one-hour recovery targets remain unpassed. Exact image
promotion, coordinated credential/key restoration and representative recovery remain open. This
audit used Git diffs, source wiring and retained reports; no application tests or runtime actions.
