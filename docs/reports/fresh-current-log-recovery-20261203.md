# Fresh current-log recovery and decoder promotion preparation — December 3

Applied the explicitly approved current-log receipt namespace. Fresh is 9/9 Ready and Jira control
processing survives a cold Evidence restart. Historical receipts/raw captures/Evidence and source
states are preserved. Slack controls remain quarantined because the deployed decoder omits their
already implemented contract. A narrowly qualified local candidate is prepared, not deployed.
Historical Kafka restoration, full source qualification and production readiness remain OPEN.

## Requirement, paths and lifecycle

Distinct payload histories cannot share one delivery-position identity. The approved change sets
only transport-runtime FYRALIS_KAFKA_CLUSTER_ID to
fyralis-fresh-onboarding-20261203-recovery-1. Six consumers roll: collaboration-poll, raw, evidence,
webhook, notion-aggregate and document-projection. Onboarding, document-routes and prethink are
outside this rollout. Authority/generation/scope, raw custody, canonical command identities,
grounding pointers, migrations, schema and limits remain unchanged. There is no broker rebuild,
offset reset, message skip, source reconnection or replay of terminal receipts.

Added a local decoder candidate and six regression parameters; modified the single approved runtime
field and learning records. No application source implementation changes: the decoder fix already
exists in the checkout. Candidate adds only that existing Slack branch to the active v53 module.
No configuration/contract/schema/migration/dependency/feature-flag/dual-write addition. Six old pods
are superseded by ordinary rollouts; one same-image Evidence restart supplies cold proof. Preserve
historical data, quarantines, original images, all failure receipts and current recovery references.
The old receipt scope is retained data, not an active second writer. No data is deleted.

## Applied operation and preservation proof

Original PostgreSQL/Kafka/S3 IDs, normalized full mount objects and current addresses match retained
identity. Before application, proposal Secret/ConfigMap/Deployment pins and source states match;
no installation is paused. An atomic JSON patch tests Secret UID/resourceVersion/old value and
replaces only the approved key. Field-by-field hashes prove every other Secret field unchanged;
ConfigMaps match and all Deployment specs match except restart markers. Source lifecycle,
generations and enabled/paused flags remain exact. The stopped local database stays stopped.

Before mutation, pinned full-row hashes cover 379 historical pipeline receipts, four normalized
delivery receipts, four Evidence rows and 393 complete captures. All remain exact after application
and later observations. A separate before-cold snapshot includes 394 pipeline rows (including
new-scope outcomes) and 396 captures; those rows also remain unchanged after cold restart. These
metadata preservation checks complement the prior 389-capture full-byte audit; they do not extend
that earlier byte verification to newly arriving objects automatically.

At 10:13:36 UTC all nine Fresh deployments are Ready. Eighteen new-scope receipts match every exact
current Kafka message digest across Jira/Slack control topics on the original physical broker:
nine Jira CONTROL_COMPLETE and nine Slack QUARANTINED invalid_control_record. The read-only probe
never joins or commits to the source group, stores offsets, creates topics or publishes messages.
An initial zero-row observation is not positive receipt proof; the diagnostic now explicitly
requires a nonempty receipt set for its completion flag.

At 10:13:31 the cold replacement Evidence pod is Ready, role restarts zero, with pinned rows/source
states unchanged. One new accepted Jira control and one quarantined Slack control committed after
the restart request. Earlier post-restart observations had no accepted successor yet; they are
retained separately rather than reported as passing successor proof. No old offset or receipt was
rewritten to get this result. Native consumers advance offsets normally after durable outcomes.

The four retained grounding and route-readiness rows are READY_FOR_THINK. Think and route release
remain disabled. No new live Evidence snapshot, full canonical/current serving qualification or
Think operation follows from empty-page control progress.

## Slack failure inventory and exact deployed/candidate difference

The actual queued message is slack-resource-normalization-control-v1 with reason empty_page. Its
bytes are rejected by deployed v53 and accepted by the checkout. The current governed Slack
normalizer emits this five-field family for empty/unsupported text or files, attachment/media
custody, size limits and unavailable read scope. Evidence control admission, durable quarantine/
completion and broker acknowledgment consume it; no canonical Evidence publication is requested
by these diagnostic controls. Source authorization and content guards remain distinct.

This recurs in the November 6 native Slack report, which preserved invalid-control quarantines and
proved provider-off correction, and the November 19 worker report, which explicitly left existing
invalid-control outcomes unqualified. Those receipts are retained. Current tests now cover all ten
closed admitted reasons, retaining original four cases and adding six missing cases including the
observed empty_page. Only the six newly added parameter cases ran (all pass); unrelated suites and
unchanged namespace-core tests were not repeated. Ruff/format/whitespace pass. Static preservation
(make consolidation-check) passes. No preservation manifest or Makefile edit is needed.

The local candidate is fyralis-fresh-evidence:slack-control-20261203-v1. Preparation first confirms
that the protected base v53 Docker module exactly equals the active pod module. It copies only the
existing Slack admission branch, leaving original imports and every other module/function intact.
The local base image ID is checked before/after build; no dependency installation or package
upgrade occurs. Candidate module SHA256:
4c0545a3798cfb1538dff24114606ee86b030e7adb57ff1a3c250998b14793b0.

## Native candidate proof and custody

On the exact deployed base, the actual message reproduces invalid_control_record through the native
worker and PostgreSQL store. An in-process candidate function then completes a corrected new
record and replays it, retaining the original quarantine. The actual built candidate image repeats
cold completion/replay against that same isolated store. Six malformed/duplicate-key variants and
changed bytes at an existing position remain rejected; no canonical publication callback runs.
A separate network-disabled actual-image probe accepts all ten closed reason contracts. These are
provider-free native/artifact proofs with an in-memory broker acknowledgment adapter, not live
Kafka correction or full profile/release qualification. No source-provider/model requests are made
by these isolated probes. Existing live pollers continue separately under the prior authorization.

Fresh empty synthetic databases on the existing GitHub PostgreSQL cluster hold only test receipt
metadata; they are not copies of company data. Both owned targets are retired after exact OID and
zero-active-client checks, without force, with final absence checks. The failed first image build
and its native core receipt remain: BuildKit interpreted a local config ID as a registry name and
its metadata request was denied. No candidate or packages were downloaded in that failed attempt.
The final build uses the verified existing local base tag. A fresh isolated fixture repeated the
core only to establish the cold actual-artifact proof. No failed build is counted as qualification.

The image is loaded but unreferenced by Deployments. Docker image ID is
sha256:4ede70366035f362d9b128b7540b9d4c4dd591d8abe5b13d2009c8a5abebf7bd;
the imported node ID is
sha256:8cdba9960229bbb39a7b6d1f42b651eb80dbde8217008bb9a5ad8a7df356626c.
The initial ID-equality check refused these distinct representations. Full rootfs diff-ID sequences
and runtime Env/Cmd/Entrypoint/User/WorkingDir then match exactly; both identifiers are pinned.
A future promotion must also verify the actual pod's candidate module hash. This is a bounded local
qualification artifact, not a signed/scanned cloud release or Learning/runtime performance promotion.

## Prepared next action, not applied

The exact proposal changes only collaboration-evidence's role image from v53 to the qualified local
candidate. One replica, existing 2 CPU/1 GiB Evidence limits and every other spec/Secret/source field
remain. GitHub worker stays 2 CPU/2 GiB; Think/release stay disabled. The existing current-log receipt
namespace is retained. Do not reclassify/rewrite terminal quarantines; prove the next eligible Slack
control completes, then cold current-broker/durable preservation. Broader historical redrive is out
of scope. This image change is outside the previously approved one-field namespace operation and
awaits explicit promotion approval.

Local maintainer owns the one prepared image/node reference while this review is pending. If
approved, it becomes the active Evidence artifact; retain v53 because other live consumers still
use it. If declined/superseded, retire only the candidate's unreferenced local/node image reference
after checking all current workload/container references, preserving compact build/proof receipts.
No compatibility runtime or scheduler is introduced. No automatic deletion is scheduled.

Private evidence/scripts: /home/sarthak/fyralis-live-qualification/production-foundation-20261201/
fresh-broker-reconciliation-20261203, approved-epoch before/patch/preservation/check/cold receipts
and slack-decoder-candidate/{pins,native-qualification-final,node-image-pin,reason-coverage,
promotion-proposal,promotion-patch}.json. Failed diagnostics/build output remain separate. No source
content, credentials, private tenant IDs or raw logs are committed. Journey/decisions/TODO/learnings
record the accepted choice, actual operation and remaining promotion/historical/recovery gaps.

At 10:14:32 UTC GitHub has 29,534/85,181 exact target inputs cached, 55,647 missing, zero
published vectors and fresh authority unchanged. Managed check at 10:14:19 reports Ready, zero
OOM/restarts, all 56 explicit Think/release flags false, unchanged 2 CPU/2 GiB and no owned fixture
databases. Free host bytes are 8,061,022,208. Full indexing/read/restart and sustained memory remain
open. This operation neither restarts nor promotes the GitHub worker.
