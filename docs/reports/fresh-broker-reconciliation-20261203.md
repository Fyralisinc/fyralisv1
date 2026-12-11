# Fresh broker reconciliation and proposed recovery namespace — December 3

Fresh's active delivery namespace cannot represent its current log and retained historical receipts
at the same positions. The native conflict rejection is correct. All 389 complete raw captures in
a pinned read-only snapshot remain byte-verifiable. The existing namespace-isolation contract now
has focused native PostgreSQL proof across both control and normalized Evidence paths. No live
namespace, broker, receipt, offset or source state is changed by this investigation.

## Requirement and affected paths

An endpoint correction must not reinterpret a different message at an acknowledged position.
Preserve original authority, custody, canonical publication, pending handoff and recovery identity.
The active producers are existing Jira/Slack acquisition and raw normalizers; their consumers are
Evidence controls/snapshots/authority transitions, document projection/aggregation and durable
pre-Think processing. Source poll, raw and Evidence effective configuration all select the same
existing receipt namespace; this was checked rather than inferred from one deployment's env.

The scoping contract is FYRALIS_KAFKA_CLUSTER_ID → EvidenceCoordinatorRuntimeConfigV1.cluster_id →
EvidenceCoordinatorWorker and NormalizedDeliveryV1 → pipeline_delivery_receipts and
normalized_delivery_receipts. Control completion/quarantine and normalized canonical handoff both
use that scope. The source generation, authority loaders and canonical command identities are
separate controls and must not change to repair transport positioning. Existing schemas/configuration
already support distinct receipt namespaces; no new abstraction, schema, migration or flag is needed.

## Executed read-only investigation

Fresh has 116 Jira control receipts (offsets 0–115), 261 Slack control receipts (0–260) and two
normalized Slack pipeline receipts (0–1) in the active logical namespace, committed Nov 18–23.
The exact active namespace was checked across poll/raw/Evidence and matches every inventoried
pipeline receipt. Prior different-bytes comparisons therefore did not mix unrelated namespaces.

The retained broker startup log at Dec 3 04:17:07 loads Jira raw/control and Slack normalized state
at offset 0, before the approved endpoint correction. Partition metadata remains from Nov 18;
current raw/control logs contain only post-recovery records. The actual configured log directory
is the retained mounted directory; the alternate Kafka data directory is empty. These observations
narrow the discontinuity but do not establish its cause or the time old bytes disappeared.
The recent 5,000-line log tail contains no matching corruption/deletion event; that bounded absence
is not proof such an event never occurred. Historical Nov 18/23 Docker log ranges are unavailable.

Read-only comparison across the original Fresh, Slack and GitHub brokers finds different bytes at
Fresh's current Jira control offsets 0–2, an empty Slack Jira control range, and GitHub Jira control
range [461,461). No retained old bytes were found in those sampled ranges. Fresh's historical
consumer offsets are absent on the other two brokers; current Fresh raw offsets have advanced,
while its Evidence controls remain uncommitted. No alternate historical routing or data-loss cause
is inferred from absent/expired group metadata. Probes used direct assignment/offset fetch with
no join, auto commit, offset storage, publication or topic creation.

At 09:50:21–09:50:26 UTC the native raw audit pins all 389 capture attempts, all complete. Existing
native receipt/command decoders and message serializers reproduce each raw wire digest; receipt
hashes match durable hashes. With existing scoped Evidence raw-read credentials,
S3RawObjectStore.read_verified checks required metadata, length and full byte digest for every
object: 389 verified, 49,821 bytes, zero failures. Original container IDs/mounts and unchanged Secret
UID/data pins are checked. Content is read for verification and discarded, not exported or printed.
The audit is bounded to 1,024 attempts, 1 MiB and 90 seconds. All records fit and complete.

There are eight raw topic/partition/offset positions each associated with two distinct retained
payloads (Jira 0–3 and Slack 0–3). This independently confirms position reuse across histories;
raw custody remains intact for this snapshot. It does not prove all canonical outcomes, current
replay eligibility, complete Kafka reconstruction, future retention or the accepted zero-loss
recovery target. No matching Fresh broker archive was located in the named retained qualification
files; this is not an exhaustive machine backup search or proof no backup exists.

## Small executable recovery core

Added two focused tests; runtime code is unchanged. The existing native receipt conflict test and
the new control test pass together (2 passed, no skips). The new normalized test passes separately
(1 passed, no skips). The control test proves original-scope changed bytes are rejected without
acknowledgment, a new scope still checks current authority and durably quarantines denial, and an
explicitly corrected new record completes/replays with exact acknowledgment. A final changed-byte
replay still rejects. Old complete and denied receipts remain unchanged.

The normalized test reproduces the original mistaken same-position/different-lineage rejection,
then uses an explicit isolated namespace. Two new coordinator instances replay the result without
duplicating Evidence, canonical command, route or grounding work; both delivery receipts and the
original raw recovery pointer survive. This is native PostgreSQL worker/coordinator proof with a
fake broker acknowledgment adapter and synthetic authority, not a real broker/administrator-flow
or production qualification. It does not authorize reusing revoked grants or historical publication.

The standard test-all selection includes these tests; no Makefile or preservation manifest change.
Ruff/format and scoped whitespace checks pass. Static preservation (make consolidation-check) passes. No unrelated/provider/model/load suite is run. Temporary empty synthetic fixture databases
are not company copies; fixture cleanup checks exact OID/active clients, drops without force and
verifies absence. Before/after owned database catalogs are empty; free bytes after final native proof
are 8,078,422,016. No retained qualification copy or observer is added.

Diagnostic failures remain visible: BusyBox lacks GNU find -printf; a raw audit receipt writer
initially shadowed datetime and required a corrected full bounded audit; one normalized test query
initially named a nonexistent cluster column and was corrected to the actual raw recovery_pointer.
Failed proof output is retained separately; final passing output does not overwrite it. Initial
admin setup also incorrectly assumed a POSTGRES_PASSWORD variable; the existing local trust setup
was then used without changing authentication. No failed result is counted as passing proof.

## Concrete proposal, not applied

I recommend an explicit current-log recovery namespace, subject to approval:

- Change only transport-runtime FYRALIS_KAFKA_CLUSTER_ID from
  fyralis-fresh-onboarding-20261118 to fyralis-fresh-onboarding-20261203-recovery-1.
- Replace its six actual consumers: collaboration-poll, raw, evidence, webhook,
  notion-aggregate and document-projection. Other Fresh deployments and other namespaces stay out
  of the rollout. Preserve every other Secret field, ConfigMap, resource limit and source state.
- Keep old receipt/capture/canonical data unchanged. No Kafka offset reset, topic deletion, message
  skip, broker rebuild, source reconnection or historical replay is part of this operation.
- Before application, recheck configuration/credential-field pins, original physical owners,
  source states and current broker continuity. Afterward, verify new-scope receipts against actual
  current broker bytes, old receipts unchanged, current authority/denials and corrected native
  handoff; observe all affected roles and cold restart only within the approved scope.

The private proposal includes the exact single-field patch, source/spec/credential pins and six
consumer names. It is unapplied. This is an operator-declared reconciliation boundary for the
current log, not a claim that the physical broker is new or historical logs are restored. Historical
389-capture disposition/canonical completeness and full restore qualification remain separate open
gates. Changing receipt identity is outside the earlier approval's enumerated endpoint fields;
it needs an explicit behavioral decision before application. Keeping Fresh blocked pending a
complete historical log restoration is the alternative, with no known complete archive yet bound.

## Lifecycle and remaining gates

Added two regressions, this report and learning records; modified no production runtime, schema,
migration, contract, image, credential, namespace or resource. Superseded only the untested
namespace-core assumption; original receipt fences, failures and all data remain. No compatibility
path, cleanup flag, dual write or deferred deletion is introduced. Decisions are unchanged pending
human choice; TODO tracks the still-open live correction, full historical reconciliation and
capacity/restore gates. No component/native success is promoted to live operation.

Private evidence and read-only scripts are under /home/sarthak/fyralis-live-qualification/
production-foundation-20261201/fresh-broker-reconciliation-20261203, including raw-custody-audit.json,
active-receipt-namespaces.json, broker metadata/history probes, recovery-namespace-native and
normalized-recovery-namespace-final receipts/XML, preserved failed native output, and the unapplied
recovery-namespace-proposal.json/patch.json. Source content/credentials are excluded from git.
GitHub, Think/release and the stopped local-qualification database are unchanged by this proposal.

At 09:58:05 UTC GitHub has 28,742/85,181 target inputs cached, 56,439 missing, zero published
vectors and fresh authority unchanged. Managed check at 09:57:52 reports Ready, zero OOM/restarts,
2 CPU/2 GiB, all 56 explicit Think/release flags false and no owned fixture databases. Complete
index publication/input-vector/current-read/restart and sustained memory qualification remain open.
