# GitHub PR-base and embedding completion follow-through — 2026-11-20

Current result (updated 2026-11-21): all five real PR bases are captured/indexed under reviewed
coverage limits, and all five canonical-linked overlays are active. PR3's exact head/model job
is COMPLETE with two chunks/two real published vectors. Full default/base/head vector publication
remains unfinished and is currently blocked by local disk capacity. Native reads/fencing pass;
model-issued search_code is deferred. See the disk-capacity incident below.

The single code worker stays at 2 CPUs/default 2 threads and 2 GiB, Think/release disabled.
Same-owner lease expiry after host suspend was corrected and the pre-fix failed default job
was recovered through verified native RETRY. Existing connections/scopes/generations/credentials
are preserved. No full code-index or design-partner production-completion claim.

## Requirement → affected paths → executed proof

The managed code role must register and serve exact PR bases using its approved permissions.
The first completed real base exposed missing deployed SELECT grants for native authorization data.
The policy already declared those reads. The lab credential was missing eight approved SELECT grants;
reconciling them did not change policy definitions, role attributes, canonical-write/DDL denial,
provider configuration or source lifecycle. The current authority function and its checks were kept.

A new applied-nonowner PR test then exposed a grant-engine bug: `_function_privileges` considered
schema/wildcard entries but ignored the already-declared named function. Both application and
inspection shared that lookup, so inspection could agree with the wrong grants. The helper now
requires the function name; function application, inspection and schema-USAGE decisions honor the
named entry before schema/wildcard rules. Public APIs/policy format/digest are unchanged. No new
migration, feature flag, queue, compatibility reader, model policy or budget was introduced.

Executed gates:

- Existing native PR/base lifecycle helper reused under the applied nonowner code role, with
  canonical issuance remaining under the ingestion owner: positive capture/custody/index/canonical
  registration/vector-upgrade flow, corrected base relationship, closure/reopen and denial controls.
  The new test and its four existing parameter cases pass. The initial permission-failure XML remains.
- Full applied-role database test passes across all existing principals. Independent server queries
  prove the code role can execute only the named native-authority function, not an unrelated function.
  Revoking it makes inspection fail; reapplying the same policy corrects it and inspection passes.
  Canonical-write and public-schema CREATE rejection remain. This guards against a mirrored lookup
  bug appearing green in both apply and inspect.
- Live nonowner reads: PR1 returns3 base/3 head hits; PR2 returns3 base/2 head hits, each pinned to the
  exact registered commit and current canonical authority. Both bases differ from the current default.
  Old-generation reads are rejected and the current default head is unchanged. No administrator
  connection substitutes for these serving reads.
- One privilege-failed model job was requeued through `CodeIndexWorker.retry` after current authority
  and corrected prerequisites verified. Native control/failed-attempt history remains; no SQL queue
  reset, lifecycle reactivation or automatic retry of authority failures was added.
- New whole-wheel artifact contains the fixed grant engine, matches794 current Python modules and
  preserves migration bytes. Native runtime-command/model smoke and actual SBOM/vulnerability gates
  pass. It remains an unsigned working-tree artifact; signed CI/target-cloud gates are unchanged.
- Scoped lint/type/diff checks pass. A broader existing declaration-snapshot assertion failed on
  three unchanged Figma/Fireflies/raw-custody mappings. The policy JSON/digest was not modified in this
  work. That unrelated snapshot was not repaired or used to block these scoped applied-role gates;
  no whole-repository test-pass claim is made.

## Live coverage and completion boundary

| PR | Capture under reviewed limits | Base lexical graph | Canonical-linked overlay | Full real vectors |
| --- | --- | --- | --- | --- |
|1|829/829 steps;729 acquired files;2 oversized exclusions|READY;9,874 chunks|Active;nonowner reads verified|Pending|
|2|835/835 steps;733 acquired files;1 oversized exclusion|READY;11,129 chunks|Active;nonowner reads verified|Pending|
|3|2,665/2,665 steps;2,603 acquired files;19 oversized exclusions|READY;33,667 chunks|Active;nonowner reads verified|Head complete:2/2; base pending|
|12|7,004/7,004 steps;7,016 acquired files;6 oversized exclusions|READY;79,177 chunks|Active;nonowner reads verified|Pending|
|19|6,984/6,984 steps;6,993 acquired files;7 oversized exclusions|READY;77,990 chunks|Active;nonowner reads verified|Pending|

"Sealed" means complete under the reviewed file/byte policy. It does not mean excluded oversized
bodies were ingested. The receipt correctly reports `content_complete_for_repository=false` for
these captures. Source acquisition, syntax selection, lexical readiness and vector promotion have
different denominators. Default lexical/minimal-tree coverage remains56,735 unique embedding inputs;
the sanitized receipt records exact cache coverage and published vector rows separately.

The initial model run used unchanged 2 GiB / 2 CPU, single-input inference and configured
source request/cadence limits. A45-second live profile added40 vectors and completed34 capture steps.
This supports progress, not a completion ETA or lower long-term failure incidence. No smaller
corpus, cheaper substitute model, remote inference, extra worker or allowance increase was used.
A cached subset or two active overlays cannot establish full default/base/head embedding completion.

## Recovery, lifecycle and cleanup

The interruption stopped the original database/Kafka containers cleanly. They were restarted with
retained volumes and identical endpoints; no Secret/endpoint patch, provider reinstall or authorization
was needed. All seven GitHub Deployments recovered. The active code worker remains on its existing
scanned image: the application change affects provisioning/inspection APIs, while the worker uses
the reconciled grants immediately. It was kept running during artifact qualification to preserve
its model progress. Desired Deployment specs in other namespaces were not changed.

Added scoped tests and versioned qualification artifacts; changed the grant engine and operator
read projection. Retired schema-only interpretation of an approved named-function entry and the
incomplete lab reads. Preserved schema/wildcard grants, policy digest, source states, secrets,
migrations, custody, cache, attempt/control history and prior failed scans/receipts. The rebuilt
artifact is the fixed provisioning implementation for subsequent clean release builds. No obsolete
lookup remains in current source call sites; historical development artifacts remain evidence.
Release maintainers own their cleanup after the already-recorded signed parity gate.

Records updated: journey, decisions, learnings, TODO and completion plan. Protected receipts/scripts
are under `/home/sarthak/fyralis-live-qualification/github-code-completion-20261120`; the
[sanitized receipt](artifacts/github-code-completion-20261120.json) contains current measurements.
Follow the existing native job/capture checkpoints to finish the remaining bases and full vector
promotion. Clean-tag OIDC publication, cloud qualification and nonowner cloud UI composition remain
open; employee access/public domain remain deferred. No design-partner production-readiness claim.

## Approved temporary 4-CPU qualification continuation

The user explicitly approved one local code worker at 4 CPUs / 4 intra-op threads, retaining the
2 GiB limit, one inter-op thread, single-input execution, pinned model and source request/cadence
budgets. The constructor and native composition accept only 2 or 4 threads; existing callers and
the governing deployment keep the 2-thread / 2-CPU default. Fourteen scoped constructor/native
composition/health checks pass, as do scoped Ruff/mypy checks. No schema, migration, authority,
source credential, model identity, batching policy or production chart default changed.

The code deployment shut down natively during a sequential 2/4/2-thread comparison, so no second
model owner competed. Twelve real representative inputs produced bit-identical vectors: 4 threads
took 10.68 seconds versus 12.09 and 14.07 seconds at 2 threads (about 22% faster than their mean).
That is a bounded inference comparison, not a full-pipeline speedup or completion ETA. Private
source inputs remain in protected local evidence, not repository artifacts.

A two-module, unsigned development overlay of the previously qualified dependency image was
loaded into kind. Only its code image, CPU limit and inference-thread environment setting changed.
All seven GitHub roles are ready; other deployment fields/namespaces and provider lifecycle/flags
remain unchanged. The worker resumed its native queued job and cache without a new provider login.
The private workspace is UID65532/mode0700. Repeated live nonowner exact base/head reads and
old-generation rejection still pass for PR1/2.

Nine live samples over 366 seconds, including workspace recovery and resident inference, added
168 cached vectors and completed 165 acquisition steps. Peak cgroup memory was 1,862,127,616 bytes
(about 1.73 GiB), with zero OOM kills and zero pod restarts. This passes the bounded resident-profile
gate; it does not qualify every future input or complete the corpus. The sanitized receipt records
the latest exact default-cache denominator and remaining PR3/12/19 capture checkpoints separately.
Current lexical-generation vector rows remain zero until the complete model generation promotes.

The temporary profile remains on the same managed worker for this existing capture/vector
qualification. Root/ingestion maintainers own restoring the governing 2-CPU / default 2-thread
profile after that qualification, or immediately if a profile gate fails; a protected restoration
manifest and exact gate are recorded. No second worker, paid service, source-budget increase or
production resource-default change was introduced. The development overlay is not a new signed
release or a fresh whole-image security qualification. Prior whole-image scan receipts remain
historical dependency-base evidence. Think/route release remain disabled. Full default/base/head
vectors and three base captures remain unfinished; no design-partner completion claim is made.

## Continued native backfill and executable completion boundary

The remaining run is healthy and computationally long. Latest measured default coverage is
21,496 / 56,735 exact inputs cached, with zero published vector rows in the current lexical graph.
PR3 is at 1,910/2,665 acquisition steps; PR12 at 1,875/7,004; PR19 at 1,860/6,984. These are timestamped
observations, not completion percentages for the whole default/base/head workload. Native ingestion
continues independently in its existing managed pod. No runtime application defect was observed in
this continuation; no application, schema, migration, source permission or ingestion budget changed.

A protected one-shot lab helper now observes the five reviewed PRs and current default. It requires
all five base captures sealed under the unchanged file policy, exact reviewed commits, complete
model receipts and actual per-generation vector rows for every chunk. It then audits every promoted
chunk input digest against its model/cache entry, checks stored vector equality and graph counts,
and exercises applied-nonowner lexical and actual cached-vector semantic reads plus current
canonical authority and old-generation denial. Cached-query replay creates no second model owner
and is not a fresh natural-language model call. Only after these proofs may a resource-version
conditioned patch restore 2 CPUs and remove the temporary thread setting. The qualified image,
2 GiB memory, requests, flags, replica intent and source credentials remain unchanged. Recovery
requires the 2-thread startup witness and repeated unchanged-generation read/fencing proofs.

Five scoped checks pass, reusing the existing detached-base/nonowner native fixture. Its vectors
are synthetic: this proves the qualification harness, not live model completion. The positive
fixture caught two incorrect harness assumptions before launch: an all-changed PR can have an empty
base view, and `embedded_chunks` counts new work while `reused_chunk_embeddings` counts checkpoint
reuse. Corrected checks accept the intended complete native flow, compare their sum with actual
published rows, and preserve missing-target, partial-vector, wrong-model, unsealed-capture and
old-generation rejection. Native types/composition/trial consumers already use that partition
correctly; source runtime behavior did not need changing. Initial harness failures/receipts remain.
The server accepted the CPU/thread-only patch in dry-run mode; the live deployment was unchanged.

The helper runs once, with a 24-hour observation bound, no source/job retries or model invocations,
and guarded CPU cleanup on qualification failure. It is a local qualification process, not a
scheduled assistant automation or new production role. It is not supervised across host reboot.
Keep this machine running for the native workload and helper to finish. The old read-only watcher
was stopped; all seven GitHub roles are ready and other namespaces/source lifecycle flags remain
unchanged. Think/route release remain off. No provider authorization is needed.

Current actual state: 4 CPUs / 4 threads remain in use; full publication and actual 2-CPU restoration are
**pending**. Completion authority is the protected `full-code-qualification-complete.json` receipt,
which is written only after the complete before/after-restart proofs. On failure, inspect
`completion-finisher-failed.json` and the protected log; no successful completion is asserted.
The current launch/progress/guard receipts are in the same qualification directory and summarized
in the sanitized artifact. Root/ingestion maintainers own reviewing final proof and any host-restart
relaunch. Temporary resource cleanup remains open until observed; unsigned-image retirement stays
under the earlier signed-release parity gate. Historical custody, receipts and failed attempts are
preserved. No cloud, signed-release or full design-partner completion claim is made.

## Real PR3 handoff and continued backfill

PR3 completed all 2,665 capture steps under the unchanged policy: 2,603 files acquired and
19 oversized bodies excluded from an inventory of 2,622 files / 215,526,990 bytes. This is complete
within that policy, not complete repository body coverage. Its native lexical job is COMPLETE and
its detached base graph READY. Independent SQL counts match the receipt: 33,667 chunks, 7,632
symbols and 121,223 edges. No runtime fix, source reauthorization or budget change was required.

The real cooperative boundary executed successfully: default model attempt 28 yielded for
`lexical_priority`, the ordinary tick sealed/indexed PR3, and default attempt 29 resumed in the
same pod. Cached vectors increased from 23,592 at yield to 23,720 after resume; nothing was reset or
retried manually. Default commit remained unchanged. PR3 has no active overlay yet because its
head/model job is queued. An applied-nonowner native read of this unregistered READY base is
correctly denied. Existing PR1/2 exact base/head reads, canonical validity and old-generation
denial were repeated successfully. This does not qualify PR3 end to end or close full vectors.

Acquisition checkpoints also continued beyond one hour in the unchanged pod, with zero restarts.
The native credential getter executes before each acquisition tick and mints near expiry. This
is continuation evidence across the refresh window, not an independently inspected token-expiry
or rotation receipt; no token values were inspected.

The cgroup peak after handoff/resume reached 2,087,374,848 bytes (about 1.94 GiB), with zero OOM/max
events or pod restarts under the unchanged 2 GiB limit. A later memory snapshot records 1,762,775,040
bytes anonymous and 182,829,056 bytes file memory; that is a current breakdown, not the breakdown
at peak. Record the smaller margin honestly. Larger remaining captures, full vector publication
and target-cloud resource headroom remain unqualified; the earlier 1.73 GiB bounded sample is not
a capacity guarantee for all later work. No memory allowance was raised.

Latest audited default cache coverage is recorded in the sanitized receipt, with current lexical
generation vector rows still 0. PR12/19 captures and the remaining model jobs continue automatically
in the managed worker. The tested one-shot completion checker remains active with no failure
receipt. 4 CPUs / 4 threads are still temporary; actual 2-CPU restoration remains gated on full proof
or its failure-cleanup path. Think/release stay off and existing connections/scopes are preserved.

Updated journey, TODO, completion plan and these qualification records. Decisions and learnings
were not edited: this exercises the already-recorded cooperative scheduling, exact-authority,
cache-accounting and resource-profile rules. Only new protected proof scripts/receipts and
documentation were added; no application/schema/migration/configuration changes or broad tests.

## 2026-11-21: interrupted host recovery and restored baseline

The host stopped before backfill completed. The last interrupted qualifier sample was 24,840 cached
vectors, and the retained database contained 24,872 after recovery; no overnight completion receipt
exists. The original database exited 0 and Kafka 143 during clean host shutdown. The code pod's
previous termination was 255/Unknown, not an observed OOM. Preserve this distinction. The same
containers/volumes recovered at the same addresses; no provider Secret/endpoint patch or source
reconnect was needed. Both original transport containers now use unless-stopped instead of no
restart policy. Future reboot recovery of that policy is not independently qualified.

Retired the interrupted temporary 4-CPU / 4-thread override: the same development image now runs at
2 CPUs/default 2 threads, 2 GiB. Startup explicitly reports `inference_threads=2`. Compared all existing
application Deployment fields and five namespaces against the saved baseline: only the previously
qualified code image differs; CPU/env/memory/requests/replicas/source flags are preserved. All seven
GitHub roles recovered Ready. Source installation lifecycle/generation/enabled/paused state matches
the baseline; Think/route release remain false. This completes temporary CPU cleanup without
claiming the corpus complete. No second model owner or increased source/memory budget.

Two further recovery blockers were resolved. The private qualifier's enqueued-only PR inventory
could omit a saved PR during routine refresh. Its constructor now queries latest observed metadata
under the exact tenant/source/connector/generation, still requiring equality with the original
saved commits and lifecycle flags. The originally failing check-only request now completes with
a pending result. Five scoped qualifier/native-fixture checks pass; partial/full/source-change
rejection gates remain. No production runtime/schema/migration changed. Old helper and failed
constructor receipts remain in `recovery-20261121`, with the interrupted launch/log/partial receipts.

The restored host also exhausted its 128 inotify-instance setting. Kube-proxy crashed with
`failed complete: too many open files` despite a 1048576 descriptor limit; CoreDNS was unsynced.
Inside the code pod, GitHub and Kubernetes service DNS failed. Native acquisition remained in
transient unavailable/retry state with checkpoints retained. The user ran the requested temporary
`sudo sysctl -w fs.inotify.max_user_instances=1024`. The value is verified on host and kind node.
Replaced failed proxy/DNS pods through existing controllers, without changing their specs or
provider configuration. Proxy and both DNS pods became Ready; both names resolve again. The failed
onboarding pod recovered using its same configuration/PVC. The kernel change is temporary and
will need rechecking after another reboot; no persistent host file was written. Exact operator
recovery commands and boundaries are in the local GitHub README.

Actual recovery is stronger than readiness: native default model attempt 30 reclaimed the expired
lease, cache grew beyond 24,872, and PR12/19 steps advanced beyond 3,310/3,290. No SQL job reset,
manual retry of authority failure or credential replacement was used. Repeated applied-nonowner
PR1/2 base/head reads/current canonical validity and old-generation rejection pass at the restored
baseline. The one-shot qualifier is active again against the unchanged saved targets, with its
bounded observation window and no source job/authority retry. It remains unsupervised across host
shutdown and cannot create a completion receipt from a partial cache.

Remaining work: PR12/19 complete capture, queued PR head/model jobs and complete default/base/head
publication/read proof. CPU restoration is now complete and is no longer waiting for full vectors.
This continuation changes local transport restart policy, approved host setting, controlled failed
pod recovery, private qualification query and records only. Removed the temporary CPU/thread
override; preserved images, migrations, caches/custody, historical proof and source connections.
No full-corpus, signed-release, cloud-capacity or design-partner production claim.

Updated journey/TODO/learnings/plan/report/sanitized artifact and local recovery documentation.
Existing decisions already govern the interruption cleanup and saved-target proof, so no empty
decision edit. Detailed versioned receipts are under the existing qualification root's
`recovery-20261121` directory.

### Baseline continuation check — 2026-11-21

Read-only native inspection confirmed continued capture/inference at 2 CPUs/default 2 threads and
2 GiB: PR12 at 3,381/7,004 steps, PR19 at 3,370/6,984, and 25,032 cached vectors at the sample timestamp.
The exact default-input coverage check and published-generation denominator remain separate in the
sanitized receipt. Default attempt 30 is RUNNING with no current FAILED jobs. Seven GitHub roles
are Ready; the single code pod has zero restarts/OOM kills, peak 1,859,321,856 bytes. Source
lifecycle/generation/enabled/paused flags match the preserved baseline; Think/release are off.
The same bounded one-shot qualifier is alive with no failure or completion receipt.

No new blocker or runtime/operational change was observed, so no code edits, budget changes,
restarts or repeated application tests were justified. Managed backfill continues between chat
turns; another “continue” message is not required for processing. PR12/19 and full model publication
remain pending; do not infer completion from these counts. Updated this report and sanitized
observation receipt only; journey's current position remains accurate, and no new decision,
lesson or deferral warrants another learning-record entry.

### Continued capture/vector observation and model-call boundary

The latest read-only observation after continued monitoring confirmed PR12 at 5,050/7,004,
PR19 at 5,040/6,984 and 28,160 cached vectors. Neither capture has sealed yet.
Eight jobs are COMPLETE, three QUEUED and one RUNNING; none FAILED, and no acquisition is failed.
The current code pod remains at 2 CPUs/default 2 threads, 2 GiB, zero restarts/OOMs, cgroup peak 1,886,564,352
bytes. Both capture checkpoints and cache advanced from the previous recorded baseline. Source
lifecycle/generation/flags are unchanged, and the qualifier runs the tested source with no failure
receipt. No new runtime blocker justified code edits, restarts or repeated application suites.

User explicitly agreed to qualify model-issued `search_code_v2` only after this pre-Think closure.
No model search/evaluation/Think execution occurred. Actual full generation publication remains
pending; cache coverage is not semantic-publication completion. The protected observation receipt
and sanitized artifact record current counts. TODO and plan capture the explicit sequencing
agreement; journey's current implementation position and existing decisions/learnings remain
accurate and needed no additional entry for another healthy progress sample.

## 2026-11-21: remaining captures complete; large-base OOM corrected

Requirement: the complete reviewed bases must reach native index publication within the existing
2-CPU/2-GiB worker. PR12/19 finished all 7,004/6,984 capture tasks. Their inventories are 7,022/7,000
files, of which 7,016/6,993 bodies were acquired. Six/seven oversized bodies are explicitly excluded.
`content_complete_for_repository=false` remains honest; complete under policy is not every byte.

The handoff caused a real OOMKilled 137 in the managed code pod. Source/capture/cache/attempt history
remained durable. Only the code workload was stopped to avoid a crash loop; other roles and source
state were preserved. The earlier streaming JSON encoder still received a second whole-repository
projection of typed analysis objects. It bounded the output string, but retained a full graph of
dumped dictionaries. The service now projects/hashes one file at a time, reproducing the exact
sorted canonical bytes and all existing identity/files/analysis/SCIP/dependency fields.

Affected paths: scheduler capture/custody/lexical handoff, native worker cached/new analysis build,
graph digest, atomic file/analysis/graph/vector staging, replay/complete-only promotion and downstream
registry/read selection. Changed only graph projection; optional-profile values and all staging,
authority, cancellation/lease, integrity and publication guards remain. No schema/migration, model
identity/batching, resource/source budget, coverage or permission change. Global consumer search
confirms current graph construction uses the new function; repository-wide `graph_value` allocation
is removed. The small generic canonical helper remains as the exact reference in scoped parity
tests, not a second runtime index path. Existing working-tree changes are preserved.

Seven core cases pass, including exact canonical parity with Unicode/empty/SCIP/dependency values
and a bounded temporary-allocation regression test that projects the graph incrementally. Eight
selected native PostgreSQL cases pass: build/replay/incremental reuse, changed-content integrity
rejection, staged-fault atomic rollback, CocoIndex/multi-language/SCIP/dependency profiles and
embedding-checkpoint recovery. Scoped Ruff/mypy/diff checks pass. Prior failed OOM/qualifier receipts
remain; no unrelated test suites were run.

A single native Kubernetes qualification Job used the corrected one-module development overlay
with the pinned model resident and the same 2-CPU/2-GiB limits. Continuous Deployment remained stopped,
so no second model owner competed. Two scheduler ticks indexed both actual sealed bases and exited 0.
Independent SQL counts match complete native receipts:

|Base|Chunks|Symbols|Edges|State|
|---|---:|---:|---:|---|
|PR12|79,177|28,481|319,736|READY|
|PR19|77,990|27,724|313,523|READY|

Both overlays registered against current canonical authority. Applied-nonowner exact base/head reads
pass for PR1/2/12/19, as do old-generation rejection and unchanged default commit. PR3's base remains
READY but its head/model work is queued, so its overlay is still not claimed active. Vector-complete
receipts are false; the large-base gate proves lexical publication, not full learned retrieval.

The qualification cgroup reported peak 2,147,598,336 bytes (about 2 GiB, approximately 112 KiB above its
nominal counter boundary), while the Job exited successfully at its unchanged 2 GiB limit. The second
sequential build had very little margin. Preserve the exact counter rather than round it into a
claim of safe headroom. This is bounded local completion for these two builds, not target-cloud
capacity or a full remaining-vector workload qualification. No memory allowance was increased.

Archived the one-shot Job spec/status/log and then deleted that Job. Deployed the exact tested
service overlay and resumed the single managed code owner at 2 CPUs/default 2 threads/2 GiB. All seven
roles are Ready; source lifecycle/flags and other application Deployment specifications match the
saved baseline. The old stopped/failed qualifier receipts are archived and the existing complete
publication checker has been relaunched against unchanged saved targets. The same development
image's dependency/model bytes remain unchanged; this unsigned overlay is not a new whole-image
security qualification, clean release or cloud deployment.

Lifecycle: added incremental graph projection plus scoped tests and protected native proofs;
removed whole-graph dumped-dictionary materialization; retired the one-shot diagnostic Job after
archival. Preserved old migrations, source connections, custody/cache, attempts, failed OOM and
previous images/receipts. Deployment cleanup is complete; release-overlay retirement remains under
the earlier signed-source parity gate owned by release maintainers. Remaining work is full
default/base/head vectors and PR3 head/model delivery; Think and model-issued search qualification
remain off/deferred. Journey, TODO, learnings, plan and these reports updated. No new behavior or
architecture decision changed the accepted canonical identity, so no empty decision entry.

Post-rollout native proof: default model attempt 31 resumed; cached vectors advanced from 31,816
to 31,856, with zero restarts/OOMs in the managed pod at the restored baseline. Its sampled peak
was 2,014,367,744 bytes. This proves resumed checkpoint progress, not full vector publication.

## 2026-11-21: PR3 head completion and expired-owner recovery

PR3's original exact head/model job completed after host resume. Its active head generation has
two chunks and two real pinned-model vectors with embedding_complete=true. A temporary lexical
head revision remains inactive; the registered model head is active. Audited both input digests,
cache/vector equality and graph counts; applied-nonowner lexical and actual cached-vector semantic
reads return two hits, with old-generation denial before embedding access. Current canonical
authority and exact base/head reads pass for PR1/2/3/12/19. This is native stored-vector replay,
not a new query inference, Think turn or model-issued search_code qualification. PR3 base vectors
and the full other default/base/head vector corpus remain pending.

A six-hour system suspend is recorded in the host journal, approximately 08:33–14:36 UTC. The same
code pod resumed without OOM/restart. Its default job attempt 31 could not renew an expired lease,
then _finish_interrupted converted that reclaimable work into permanent FAILED/lease_lost. The
complete-publication qualifier stopped on that failure. Cached work and all source state survived.

Affected paths inventoried: worker claim/reclaim/heartbeat, embedding checkpoints and continue
guard, interrupted finish, attempt history, cancel/retry controls, native scheduler/composition,
current authority/head checks, atomic complete-only publication and qualification reader. A narrow
CAS now returns RUNNING→QUEUED only for the same tenant/job/owner/attempt with an expired lease.
It records FAILED/lease_expired for that attempt, clears the owner and never renews or publishes
through the expired lease. A fresh claim rechecks authority/head. Cancellation and successor-owner
paths retain their terminal/fencing behavior; corrupt snapshots and authority failures retain
FAILED. There is no blanket lease_lost retry whitelist and no automatic FAILED/CANCELLED replay.

Eight selected native PostgreSQL cases pass: the new full inference-checkpoint/clock-expiry/cache
resume completes without duplicate model inputs; cancellation stays cancelled; revoked authority
fails before model access; successor owner/attempt survives the stale process; existing cold
reclamation, cancellation-after-death, lexical yielding and exact-head-revert gates pass. These
are provider-free native tests with fixture vectors, not a repeated live host suspend. Scoped
Ruff/mypy/whitespace checks pass. No schema/migration/model/profile/budget change.

Verified current source authority and the exact expected lexical head before issuing one audited
CodeIndexWorker.retry for the pre-fix FAILED default job. No SQL job reset or source lifecycle
edit. Preserve the original failed attempt and qualifier log. Deployed the tested one-module
unsigned development overlay through Recreate/native shutdown; the interrupted PR2 job requeued
its checkpoint. New default attempt 32 starts from retained work at unchanged 2 CPUs/default 2 threads/
2GiB. All seven roles are Ready; source lifecycle/flags and other Deployment specs match baseline.
The same complete-publication checker was relaunched against unchanged saved targets.

Lifecycle: added the narrow expired-owner CAS and scoped tests; retired permanent failure for
the unchanged expired RUNNING attempt. Preserved terminal cancellation, successor fencing,
current-head/source authorization, all migrations, cache/custody and failed receipts. Prior
lease_lost/FAILED evidence remains archived; one native control receipt records its correction.
No second owner, queue/schema, compatibility mode or resource increase. Old development images
remain historical; release maintainers own their retirement at the existing clean signed parity
gate. A new source module does not make this a fresh whole-image security or cloud qualification.

Updated journey, decisions, TODO, learnings, completion plan and sanitized receipt. Detailed proofs
are under the protected `lease-recovery-20261121` directory. No full-vector completion or improved
failure-incidence claim is made; the real automatic suspend/wake path has not been replayed.

Post-rollout progress is verified: default model attempt 32 resumed; native cache grew beyond
32,482 with zero OOMs/restarts in the new 2-CPU pod. The bounded observation receipt retains the
exact sample. Full publication remains pending; no second forced suspend was performed.

## 2026-11-21: disk capacity blocks full vector completion

The final consolidated evidence write hit ENOSPC on the 98-GiB host root filesystem. Database
inspection then showed the default job FAILED/DiskFull and another PR-head job FAILED/OSError;
checkpoint cache rows survived. The qualifier also stopped and its last failure write was empty.
Do not describe it as active or full embeddings as complete. The code Deployment remains at 2 CPUs/
2GiB with Think/release disabled; PR3 head proof remains valid and all base captures stay complete.

Cleared only unused Docker build cache, reporting approximately 1.85 GB reclaimed. No image, volume,
source file or original qualification receipt was removed. About 2 GiB usable host space remains.
Prepared a concrete cleanup manifest for 11 obsolete `fyralis-github-qualification:managed-code`
images v10–v15 and v18–v22, verified unreferenced by Kubernetes workloads and Docker containers.
Current/rollback images, volumes, source and receipts are excluded. Historical-image retirement
was deliberately held behind the earlier signed-release parity gate, so an explicit one-time
user exception is pending before removing these exact tags from host/kind image caches. No
exception is inferred from elapsed time and no historical image has been removed.

The failed direct aggregate write truncated the consolidated public JSON to 0 bytes. Exact old
aggregate bytes cannot be recovered; underlying private receipts and narrative history survive.
Archived the empty failed write and reconstructed the aggregate from 18 original receipt files,
recording their hashes and the reconstruction boundary. Subsequent aggregate writes use a
complete temporary JSON file, fsync and atomic replacement. The private qualifier now uses the
same atomic pattern for review targets, progress, memory, patch, success and failure receipts.
Three scoped tests pass: failed-startup cleanup still records failure; synthetic ENOSPC preserves
the old valid receipt and removes the partial temp file; successful replacement yields complete
JSON. No production source/schema/model policy was changed by this evidence-write repair.

After adequate capacity recovery, inspect each affected job's actual typed fault/current scope
and exact head before an audited native RETRY; do not add a generic OSError retry whitelist or
edit lifecycle/queue rows with SQL. Full generation publication, repeat reads/restart qualification
and remaining base/head vectors remain open. Decisions/TODO/learning/current journey now record
this interruption; no source, authority or model-issued search activation occurred.

### 2026-11-21 approved storage recovery

Removed only the eleven user-approved obsolete debug tags, reclaiming 802,881,536 bytes.
Current/rollback images, volumes and receipts retained. Exact authority/head checks permitted
native RETRY of default DiskFull and PR1 head OSError; no error whitelist or lifecycle edits.
Retained container trace confirms ENOSPC during snapshot mkdir. The checker refused the old
pod's restart, so a clean managed restart is used for subsequent observation at 2 CPUs/2 GiB.
Full embedding publication remains incomplete. No production capacity or model-search claim.

Post-restart: code pod Ready, zero restarts, default attempt33 RUNNING; no failed jobs remain.
Interrupted head returned to QUEUED/worker_shutdown. Original installation/lifecycle baseline
matches exactly; checker active with five complete captures and ten pending model targets.

Post-storage-restart native reads pass for all five overlays: exact base/head lexical hits,
current canonical authority, unchanged branch heads and old-generation rejection. Pinned model
ready at two threads; observed peak about1.50GB with zero OOMs in the fresh pod. Default cache
coverage is32,072/56,735; actual full-generation vector publication still pending.

### 2026-11-21 sustained progress check

At unchanged2CPU/2GiB, native observation advanced33,562→33,602 cached vectors (+40), with no
FAILED jobs, pod restart or OOM event. Saved source flags unchanged; Think off. Scheduler model
upgrade eligibility includes active PR bases and heads. Ten target publications remain pending;
full checker remains active. This is bounded progress proof, not full embeddings/model search.

### 2026-11-23 local restart recovery

Recovered host proxy/DNS and Docker infrastructure address drift through the extended existing
recovery helper, including envFrom consumers and original shared broker binding. All four labs
Ready; source flags preserved, code2CPU/2GiB/2threads, Think/release off. Default attempt34, cache
36,962 with bounded +32 proof and no FAILED jobs. Native all-five overlay current/base/head reads
and old-generation fences pass. Same saved-target checker active; ten model publications pending.
See local-worker-recovery-20261123.md and its sanitized receipt; full embeddings remain unfinished.

### 2026-11-23 full-target scheduling observation

All11 saved targets are accounted for through exact model generation derivation and current
acquisition/job association. PR3 head complete; default running, three other heads queued, five
bases/PR12head eligible for existing upgrade scheduling. No failed/orphan target found. Native
bounded cache37,682→37,714(+32); separately sampled default coverage36,232/56,735 inputs,
0published vectors in its current lexical generation. Ten model publications pending.2CPU/2GiB,
source state and Think-off preserved; no new runtime fix or unrelated suite. See
[observation receipt](artifacts/github-embedding-observation-20261123.json). Full completion and
final promotion/input/vector/restart gates remain open; cloud/domain remain deferred.

### 2026-11-23 explicit scope change after provider closure

All five qualification PRs were closed on GitHub. User chose finish the default branch and prove
closed-PR retirement. Earlier eleven-target/ten-pending statements are historical; that campaign
is incomplete and superseded, not passed. Native12view denials and three audited queued-job CANCELs
qualified; custody/history/source flags preserved. Default-only bounded checker reuses full
input/vector/native gates and requires actual managed restart/re-audit after publication.
Default37,008/56,735cached inputs at sampled checkpoint,0published vectors in current lexical
head; full default completion pending.2CPU/2GiB/Think-off and cloud/domain deferrals preserved.
See [scope/retirement report](github-default-and-pr-retirement-20261123.md).
