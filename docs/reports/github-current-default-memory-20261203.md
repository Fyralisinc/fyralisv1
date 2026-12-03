# Current-default indexing memory repair — December 3

The requirement is complete native indexing of the retained current default snapshot within the
unchanged 2 CPU/2 GiB worker, preserving data, source authority, model/input identity, checkpoints,
atomic publication and recovery. Think and route release remain disabled. The exact operation,
workload pins and acceptance gates are in
[the memory repair plan](../plans/github-current-default-memory-20261203.md).

## Baseline and allocation attribution

The prior native failures are preserved. A serial diagnostic Job reused the existing native role
harness, original image, model and data. Only the code Deployment was technically stopped; its
original desired replica 1 and full specification were saved. Other roles and source state stayed
unchanged. No second model owner or company database copy was created. Observation-only service/
embedder logging retained counts, elapsed time, RSS and cgroup memory without source content.

Baseline starts with 58,130 global cache rows, 6,721 inventory files, 6,566 selected files, 85,181 chunks,
37,547 symbols and 367,833 edges. The exact target contains 85,181 unique canonical embedding inputs,
118,691,876 characters, 11,366 exact cached matches and 73,815 missing inputs. The global cache count
is not current-target coverage. Native capture/custody/job/authority owners and maximum resource
settings remain the same; no code coverage or model length was reduced.

The resident model/role compose uses about 514 MB. Inventory/materialization reaches about 911 MB current
cgroup memory. Cached analysis decoding grows toward 2 GiB; graph reconstruction ends at 2,121,441,280
bytes current memory. Graph digest streaming itself adds little retained memory. Whole-target input
preparation retains another 118.7 million characters. The first model batch begins near the cap;
four inputs finish, then the fifth (760 tokens, exact digest retained privately) causes exit 137.
The failure occurs before any vector checkpoint: the cache remains 58,130. This is a failed complete
operation, not a model failure inferred only from a lease or a successful component probe.

At the same 6,501-file decode checkpoint, baseline current cgroup memory is 2,146,996,224 bytes.
The larger retained graph consists of many repeated nested CodeNodeReferenceV1 values. Cache JSON
decoding creates distinct frozen nested models per edge occurrence, and generation rebinding does
so again. In the executable fixture, 1,276 occurrences represent only 258 distinct node values.
These are the measured/reproduced allocation owners addressed here; unprofiled ONNX/internal peaks
are not claimed fully attributed. Baseline logs, Job/Pod state and input digest order remain intact.

## Minimal implementation and affected paths

_analysis_from_json still fully validates every cached chunk/symbol/edge through the same strict
contracts. It now shares an exact frozen node-reference value within one analysis, keyed by its
complete (kind,key) value. rebind_structural_analysis_v1 independently shares the freshly rebound
references within its generation/file. No value is mutated. No process-global interning, authority
cache, compatibility mode, altered wire identity or alternate graph writer is introduced.

A second measured avoidable allocation was the whole-target canonical-text map. It now retains
references to the already frozen chunks, then renders exactly the current model batch. Input
normalization, digests, missing-input sort order, eight-item checkpoints, model/token contract and
SQL publication remain unchanged. A native weak-reference lifetime test fails before this change
(24 live text inputs) and passes at the unchanged eight-input bound, delivering each exact digest
once and retaining no canonical text after completion.

Cold Python/multi-language/CocoIndex analyzers, the existing analysis JSON writer, cached decoder
and generation rebinder were inventoried. Canonical graph hashing, optional SCIP/dependency paths,
input derivation, model/cache checkpoints, transactional files/analysis/graph/vector staging,
current-head CAS, native job recovery and authorized lexical/semantic readers keep their existing
contracts and owners. Only duplicate in-memory reference objects are superseded; historical rows,
model bytes, receipts, metadata and source coverage are preserved. Cold analyzer output is not
redefined as globally interned. No schema/migration/dependency/model/input/budget change is needed.

Added: two executable cached/rebound reference-bound cases, the focused build-memory Make target,
private native profile/candidate receipts and this plan/report. Modified: only the cache decoder, rebinder and bounded-input preparation in the same two runtime modules, scoped tests and reviewed gate input fingerprints. No permanent
profiling API, background observer, feature flag or new persistence subsystem is added. Temporary
profile Jobs/ConfigMaps and the technical stop must be retired/restored explicitly at handoff.

## Executed component and provider-free native proof

Both new cases fail before the fix, retaining 1,276 reference objects for 258 node values. The
candidate retains one object per distinct value and preserves exact reviewed original/rebound
canonical digests. Frozen-value mutation and invalid nested-enum rejection remain enforced.
Nine component memory/identity checks and the initial 11 focused native PostgreSQL cases pass with zero skips.
The native cases cover Python/multi/CocoIndex builds, cache replay/rebind, same-generation integrity
conflict, failed-stage atomicity/corrected retry, interrupted checkpoints, lexical visibility until
complete upgrade, revocation, selected SCIP and approved manifest dependency composition.
An added negative fixture initially assumed node-key path validation that the existing reference
contract does not promise; it was corrected to test the actual strict enum guard. No runtime
validation was weakened to satisfy that failed fixture. Earlier failed receipts remain preserved.

The existing test_build_memory.py gates and native test bodies remain intact. Five targeted native
embedding cases pass after batch-bounded text, including the new lifetime case, generation-bound
semantic/cache reuse, both checkpoint/correction paths and unchanged batch size. Two overlap the
initial 11; these are 14 distinct native cases, not 16 independent results. The initial v2 Make target
selects the nine component and 14 native cases. Matching executed proof is reused for unchanged
paths; the entire larger aggregate is not repeated for a test-count claim. No unrelated source/frontend suites were run. The native fixtures use
empty owned PostgreSQL databases; final absence is checked separately at closeout. No company data
copy is involved. Scoped Ruff/format/mypy and the static preservation gate pass.

Adding the focused target preserves every existing Makefile byte/recipe when that exact block is
removed. The 168 full-Makefile input hashes/review links across 14 existing guarantees are reviewed
accordingly; every other manifest field is unchanged. make -n validates node selections. The
complete v2 23-case aggregate is not redundantly rerun merely because a wrapper was added.
The private makefile-review.json names each affected guarantee and the byte-preservation proof.

## Native candidate qualification

A local development image copies only service.py/tree_sitter.py over the exact original base.
Host image config/rootfs match the live containerd base; every original layer, image setting,
dependency and pinned model byte remains. Candidate source-module digests and image IDs are
retained separately in candidate-v1/image-pins.json and candidate-v2/image-pins.json. No signing/cloud/whole-release security claim follows.

The candidate repeats the native profile serially with the same starting 58,130 cache entries and
2 CPU/2 GiB. At 6,501 decoded files current memory is 1,831,591,936 bytes versus baseline 2,146,996,224.
This is a measured phase reduction only. Full profile/checkpoint, managed-owner restoration and
complete-operation qualification results must be recorded below before closing their gates.

Private root: /home/sarthak/fyralis-live-qualification/production-foundation-20261201/
current-default-memory-20261203. It retains baseline-pins/deployment-before, observation sources,
baseline-native.log, baseline-pod/result/parent-memory, component RED/corrected and native XML,
image pins and separate candidate profile artifacts. A retired-by-kubelet parent cgroup is recorded
as unavailable, not zero. Do not overwrite earlier failed, pending or successful receipts.

## Controlled candidate stages (full gate still open)

The node-sharing-only native candidate passed the original 760-token failing input and wrote
checkpoints under the same original cache state. Its early log captures 20 batches; the controlled
asynchronous shutdown ultimately preserves 216 new cached vectors (58,346 total), without deleting
any checkpoint. It still approached the cap during model work while retaining whole-target text,
so this is bounded live evidence, not full-operation qualification or safe sustained headroom.

Candidate v2 adds batch-bounded canonical text and uses the same image base/model/dependencies,
worker resources, exact target and source permissions. Its starting cache 58,346 intentionally
includes the preceding durable progress. Therefore do not describe v2's total timing as a matched
speed comparison against the original 58,130 baseline. Native resource/profile and managed-owner
restoration results must be recorded at closeout; complete publication/audit/restart remains open.

Candidate v2 reconstructs the graph at 1,845,477,376 bytes current memory, prepares inputs at
1,855,504,384 without the 118.7-million-character retained copy, and reaches real model checkpoints.
The saved trace completes 400 inputs/50 batches, including a 902-token input; the parent cgroup
peaks at 2,128,371,712 bytes with max/oom/oom_kill/oom_group_kill all zero and zero restarts. This
is close to the cap and does not prove all remaining shapes or sustained operation. The diagnostic
Job was deliberately stopped for serial worst-input characterization, preserving its checkpoints.

A tokenizer-only native-authority scan streams all 85,181 exact target inputs, using the unchanged
pinned tokenizer, special-token/padding/truncation settings. Minimum/maximum length is 63/925 tokens.
It makes zero model/provider calls and retains only the eight largest private canonical inputs in
the diagnostic workspace. Digests/counts and full histogram are retained privately; no source text is
committed. The following full-graph diagnostic executes those eight inputs with the actual model
before resuming the native missing-input batch. Those extra local model calls test observed shapes;
they are not a matched timing benchmark or a substitute for successful complete publication.

The first worst-input diagnostic assumed the workspace survived between Jobs. Actual PodSpec uses
emptyDir, so native build attempt failed FileNotFoundError before any of the extra model calls.
That diagnostic setup failure is preserved in missing-handoff-native.log and handoff-correction.json.
The correction streams the same current head under fresh nonowner authority, reproduces all eight
reviewed digests and privately delivers the canonical inputs into the actual diagnostic Pod. The
existing native CodeIndexWorker.retry records the explicit corrected-diagnostic request; no direct
job-table edit or scheduler failure-policy change is made. The original failed attempt remains.
The canonical eight-input file is retained privately outside the ephemeral Pod, with no source text
in ConfigMaps, repository artifacts or tool output. This setup correction does not qualify runtime
behavior by itself; the repeated actual model calls/checkpoints are the positive proof.

## Third measured owner: inventory source bytes

The v2 worst-input run completes all eight shapes and one durable native batch, with finite nonzero
768-dimensional vectors and no OOM/restart. Its parent reaches the 2,147,483,648-byte limit and records
106 max-pressure events. This does not pass the diagnostic pressure promotion gate. Max-pressure
reclaim is not itself an OOM; no claim of an OOM kill is made for this run. Original failed OOM and
this bounded pressured result are both preserved.

The native retained selected-file metadata totals 102,316,234 source bytes (6,566 files, maximum
995,940 bytes). CodeInventoryEntryV1 still owns those bytes after all analysis; the selected list
and final loop variable also retain entries. Affected inventory consumers were inspected: manifest
and structural analysis execute before release; canonical graph hashing, receipt counts/enrichment
metadata and file staging use only entry.file afterward. No later content consumer is changed.

Candidate v3 deletes the temporary selected list, releases the final loop entry and rebuilds the
same frozen file-metadata inventory with content=None after analysis. It preserves every selected/
excluded metadata value and stored source byte, performs no reread and introduces no public contract.
Two cold/cached native weak-reference tests fail before the change and pass afterward, proving
original content-owning entries are dead before graph hashing/model work and metadata matches
exactly. Fifteen directly affected native cases pass after this change: all prior profile/build/
fault/retry/revocation/SCIP/manifest cases, both new lifetime cases and both affected embedding
lifetime/reuse cases. The unchanged model batch-size case retains its prior matching proof. Nine
component canonical-value/digest/memory checks pass again for the changed inventory boundary.
The final named target contains 25 cases: nine component and 16 distinct native cases. No larger
unrelated aggregate is run.

Candidate v3 still copies only the same two source modules over the original image; model,
dependencies, image configuration and original layers match. Its source/image pins are private in
candidate-v3/image-pins.json. Source-specific Ruff/format/mypy pass. The final additive Make target
is independently reviewed against d5bb995b, preserving all original Makefile bytes and every other
manifest field; 168 input records across the same 14 guarantees receive only the new Makefile hash/
review link. makefile-review-v3.json and consolidation-v3.txt preserve this review/static pass.
The complete-operation publication/current-vector/read/restart gate remains open until executed.

## Candidate v3 bounded live result and limits

The trace confirms 102,316,234 retained raw source bytes before release and zero afterward. RSS is
essentially unchanged at that immediate boundary: freed allocator pages remain resident. This is
object-lifetime proof, not a claim of a 102 MB RSS improvement. The initial v3 cgroup also charges
more reclaimable file cache than v2 (compose about 728 MB versus 514 MB with similar process RSS),
so total current/peak memory is not a matched anonymous-memory comparison.

All eight observed largest inputs (maximum 925 tokens) complete under the original model and input
contract, producing finite nonzero 768-dimensional vectors. The saved v3 trace also records seven
ordinary eight-item checkpoint batches. At controlled stop, zero restarts and zero parent oom/
oom_kill/oom_group_kill events are recorded. Parent peak reaches the 2 GiB cap, with 770 max-pressure
events; current anonymous memory is 1,863,745,536 bytes, file cache 244,482,048 (233,750,528 inactive),
and kernel 39,026,688. Reclaim/pressure remains visible; this is not a pressure-free result.
The original zero-OOM/restart complete-operation acceptance gate is unchanged and remains open.

The additional zero-max diagnostic signal did not pass and is not reported as passed or substituted
for the full gate. File-cache accounting explains why max events alone do not identify an OOM or
permanent graph growth. Bounded local candidate promotion restores the managed owner for continued
qualification, not a declaration that sustained memory behavior or complete indexing is proved.
The original exit-137 failure, both intermediate candidates, setup correction and all native
checkpoint progress remain preserved. No model allocator/token/identity/resource settings changed.

## Managed handoff, current progress and cleanup

The technical profiling stop ends with exactly one original code Deployment/Ready Pod restored on
candidate v3. The guarded patch changes only its image and replicas 0 back to the saved intent 1;
UID, every other spec field, source state, secrets, resource requests/limits and disabled flags match.
Actual installed service/tree_sitter hashes match candidate-v3/image-pins.json; model logs confirm
two inference threads. No other deployment is changed. The native scheduler reclaims the preserved
model job as attempt 11; no direct job SQL, source activation or policy change is used.

At 06:11:46 UTC the managed Pod is Ready with zero restarts and parent max/oom/oom_kill/oom_group_kill
all zero. A fresh retained qualifier passes current authority, exact target capture, strict worker
resources and all 12 retired-view denial reads. It reports 85,181 current chunks, zero published
vectors, 59,002 global cache rows and pending default:model. The exact canonical-input scan at
06:13:03 UTC measures 12,238 current-target cached inputs and 72,943 missing out of 85,181; global
cache size alone would overstate coverage. This preserves 872 new durable cache entries relative
to the 58,130 baseline. All 56 explicit Think/route-release settings remain false. Complete current
publication/input-vector/native-current-read/final-restart and sustained capacity remain OPEN; no
managed restart is performed before publication and no production-readiness completion is claimed.

All six owned diagnostic Job and ConfigMap names are verified absent after exact saved-data/spec/
UID and consumer checks. Failed baseline/intermediate logs, Pod/Job specs, corrected handoff/native
retry receipts, image/source/model pins, private eight canonical inputs and successful checkpoint
evidence are retained outside the ephemeral workspaces. The diagnostic emptyDir workspaces retire
with their Pods; original data and receipts are not deleted. No observer/automation remains. No
company database copy was made. Final native catalog check finds no fyralis_test_* or fyralis_pr1c_*
fixture database; free space is 7,772,614,656 bytes at that check. No new owned database is retained.
Only duplicate transient object/text/content ownership and owned diagnostic runtime objects are
removed. Historical migrations, original cache/source rows, failed evidence and pinned historical
qualification bundles are deliberately preserved; no compatibility cleanup path remains active.

The final exact-target scan at 06:15:50 UTC measures 12,302 cached/72,879 missing inputs, still
85,181 unique canonical inputs and zero published vectors. Global cache is 59,066: the managed
worker itself has saved 64 new entries after the 59,002 handoff, establishing actual managed
progress rather than only a diagnostic prefix. At 06:15:57 UTC the same Ready attempt 11 has
59,082 global entries, zero restarts and zero parent OOM counters; max-pressure count is 564.
Current/peak cgroup charge is 2,137,972,736/2,147,667,968 bytes (a transient peak can exceed the
configured hard max); memory.max remains 2,147,483,648. Anonymous/file charges are
1,852,932,096/244,834,304 bytes. This keeps reclaim pressure explicit and does not establish sustained
memory qualification. All 56 disabled flags and source state still match; no owned fixture DB
remains and free space at the final check is 7,782,256,640 bytes. Subsequent model work is the
existing authorized managed campaign, not a new observer or changed source scope.
