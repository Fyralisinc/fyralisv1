# Alpen alerting Goal — native incident replay

The local incident and its recovery are proved. The full Goal-to-Work trial is **not ready**:
three current runner/qualification files remain iCloud `compressed,dataless`; bounded ordinary
reads fail after two seconds. No model adapter was constructed or model request spent.
Company accounts remain disconnected; frontend and deployment remain deferred.

The company outcome is **restore reliable error alerts for Alpen testnet during unsupported RPC
traffic**. This qualification covers a representative local replay and an eventual staging
handover, not production achievement. The saved STR-4366 original is from September 3, 2026;
Alpen's deployed application/chart version and real release approver remain unverified.

## Requirement → affected boundaries → executed proof

Use real request routing, real log queries and real alert delivery, preserving useful failures
and healthy traffic. A completed code change alone cannot establish that alerting recovered.

| Boundary | Observed baseline | Observed local reference repair |
| --- | --- | --- |
| Real compiled eRPC / ignored RPC | 5,622 ms; two retries / nine hedges; no upstream dispatch | 1.08 ms; JSON-RPC -32601; no upstream dispatch or retry exhaustion |
| Captured request logs | 4,407 bytes, including duplicate nested failure records | 437 bytes: ordinary request record plus one concise failure explanation |
| Actual Loki, same expression / 32 KiB query limit | Repeated baseline logs cause HTTP 400: estimated 128 KiB read | Same 30-request replay with corrected logs returns HTTP 200 |
| Actual Grafana → local webhook | Healthy control delivers; flooded query loses the actual-error alert | Corrected replay delivers the actual-error alert |
| Routing controls | Healthy RPC before and after the faulty request succeeds | Healthy RPC, another ignored method, mixed upstream eligibility and a real transient 503 recovery succeed |

eRPC's official 0.2.0 binary independently reproduced the same failure at 5,615 ms / 4,394 bytes.
Its official asset checksum is verified; its embedded version says `dev`. The source build is
pinned to `8b87fa3387d043de4c157d62f140ae7182604f84`, built with the verified Go 1.27.4 toolchain.
The corrected build succeeds offline from the already acquired dependencies.

The native reference changes four files in an isolated public-source copy: identify zero
method-eligible upstreams before failsafe execution; retain the existing unsupported-method
cause; suppress the duplicate project failure record only for that condition; emit one concise
HTTP-layer explanation. Other error paths remain exercised. This is an authored native reference,
not a patch written by Work or an autonomous-model success; keep it outside eventual model input.

The noise is captured real eRPC output repeated for 30 requests. The real-error source actually
raises an exception and returns HTTP 500. Loki 3.7.10 executes the query; Grafana 13.3.1 evaluates
the rule and sends a real local webhook. This deliberately scaled, fixed-query-budget replay
does **not** reproduce Alpen's exact production OOM, resources, traffic or timing. A datasource
error notification is distinct from delivery of the missing `AlpenRealFault` alert.

## Evidence and remaining gate

- [Case and exact remaining work](../../artifacts/alpen-alerting-native-20261116/case.json).
- [Native receipts and hashes](../../artifacts/alpen-alerting-native-20261116/native-replay-proof.json).
- [Bounded current-source preflight](../../artifacts/alpen-alerting-native-20261116/preflight-result.json).
- [Exact native reference patch](../../artifacts/alpen-alerting-native-20261116/native-reference.patch).

Restore readable **current** runner sources; do not substitute an older snapshot. Then bind the
exact offline Go build/replay to a task-scoped Work tool and prove assessment → Next → authoring
→ exact local approval → Work → independent observations → reassessment → durable closure,
including an insufficient correction and restart. That native Goal lifecycle has not run for
this case. Existing onboarding proof does not qualify it. A fresh scenario-specific admission
proof and an announced finite budget are required before using the user's model authority.
No model budget or old allowance was opened.

## Setup failures and cleanup

Preserved failed probes: Grafana minimum interval rejected 1s; the network sandbox initially
blocked required local Unix IPC; Grafana could evaluate a rule while its notifier still used the
initial empty configuration until its 60s refresh. The corrected local fixture uses the supported
10s evaluation interval, local IPC and 1s configuration refresh, and requires actual webhook
delivery before flood testing. Loki's host-disk-percentage WAL throttle was explicitly disabled
for this tiny disposable replay; the query limit stays fixed in every alert case.

The initial `uv` launcher stalled before Python started. Direct stdlib Python works. Go's initial
VCS stamping traversed the enclosing dirty repository and stalled; `-buildvcs=false` avoids that
unrelated scan, with source/build identity recorded explicitly. Go then built successfully.
The bounded source preflight now catches unreadable qualification inputs before native company
setup or model spending. `brctl download` returned without hydrating the three required files.

Every owned eRPC/Loki/Grafana process and plugin is stopped and reaped; stalled owned readers
were terminated. No PostgreSQL copy was created. Keep the pinned runtimes, caches, source,
reference, configurations, failed probes and result receipts for continuation; retire redundant
verified download archives. [Cleanup receipt](../../artifacts/alpen-alerting-native-20261116/cleanup.json):
585,748,206 bytes reclaimed, about 13.2 GiB free, no owned runtime/plugin remains active. No Fyralis runtime, schema, migration,
frontend, company account or prior run state changed.

## Restoration attempt — 2026-11-16

The three runner files still cannot be read. Apple's Foundation download API accepts each
request and reports `NotDownloaded` / `isDownloading=true`; coordinated reading times out
after12s, and the final ordinary read times out after3s. Restarting the verified user iCloud
Drive provider and file-provider coordinator did not make the content available. Account
settings and company connections were not changed. This is an observed macOS file-materialization
blocker, not a demonstrated Goal/Work logic failure; its internal cloud-service cause is unknown.

Attempted isolated reconstruction from this chat's saved edits. All three candidate SHA256s
differ from the retained current native manifest, so **none was applied**. Preserve those
diagnostics; an incomplete edit history is not an authoritative replacement. The same issue
affects additional runtime/tooling files, including the local Ruff executable and psycopg
source. A small environment/import smoke is required immediately after source restoration,
before building another fixture around unavailable dependencies.

[Bounded restoration evidence](../../artifacts/alpen-alerting-native-20261116/restoration/status.json).
A Finder download of only the three named runner files has been requested from the user.
Do not materialize the entire repository/artifact history. No Go Work binding or native Goal
case was added; no model allowance/request or PostgreSQL copy was opened. Existing local
incident/recovery proof remains separate and unchanged. Stop dependent work at this first
unresolved prerequisite; company accounts stay disconnected and frontend stays deferred.

## Runner files restored — environment gate still blocked

The user restored all three runner files. Fresh SHA256s exactly match the retained native
manifest; no reconstructed candidate was used. The immediate10s import smoke still times out.
Direct metadata confirms that core ToolBinding/repository modules, the installation/requester
fixtures, psycopg and pyproject.toml remain cloud-only. Requested Keep Downloaded for only code,
migrations, architecture and environment/lock files, excluding artifacts and database history.
[Exact gate result](../../artifacts/alpen-alerting-native-20261116/restoration/environment-readiness.json).
Go binding/native Goal integration remains unstarted, with zero model requests. Recheck imports
before implementation as soon as the required downloads complete.


## Native Goal attempt — 2026-11-16

Current runner sources were downloaded and matched the saved hashes. Finder Keep Downloaded
was applied to the scoped source/environment folders, excluding artifact/database history.
The missing local contents were iCloud placeholders; the initiating eviction event remains
unidentified. Storage pressure is a possible explanation, not a proved initiator. Exact locked
Python dependencies were installed offline in a resident temporary environment; bytecode and
pytest caches were kept outside iCloud. No original source was reconstructed or replaced.

Added task-scoped native support in `tests/support/alpen_alerting_runtime.py`,
`tests/support/alpen_alerting.py` and `tests/execution/test_alpen_alerting_goal.py`.
No Fyralis production runtime, schema, migration or frontend behavior changed. The fixed offline
Go build and actual RPC probes pass. Actual sandbox canaries permit scoped reads/writes and
the nominated loopback port while denying sibling private-file reads/writes and another port.
This is the tested local boundary, not a claim of comprehensive hostile-code isolation.

The full native test completed two exact-approved writes with an intervening installation
restart. Actual independent acceptance results were1→1→0: short-circuiting improved RPC latency
but left duplicate logs and a400 Loki query with no alert; the second correction yielded a200
query and delivered the real-fault alert. Semantic planning and patches were scripted native
controls. They do not establish autonomous model behavior.

The test **failed** at final reassessment after314.43s: `Required Goal originals exceed the
assessment packet (required=8, result_limit=10, character_limit=30000)`. Canonical Goal closure,
final cold read and scenario-specific model admission are unproved. The evidence-count guard
is not the failing bound in this case; character capacity is. The earlier run was interrupted
while its captured output was quiet; its stack was in active PostgreSQL work. There is no
proof that pytest cache caused that run to stall. The diagnostic rerun exposed actual progress
and the exact terminal failure without further speculative environment changes.

[Retained result and source hashes](../../artifacts/alpen-alerting-native-20261116/native-goal-first-failure/result.json),
[actual test log](../../artifacts/alpen-alerting-native-20261116/native-goal-diagnostic.log),
[sandbox canaries](../../artifacts/alpen-alerting-native-20261116/sandbox-canary.json).
Both owned native-test databases are confirmed absent and all owned incident processes/plugins
have stopped. Compact checkpoints, both source-edit journals, native measurements and logs are
retained. No model allowance or paid/company contact was opened. Earlier receipts remain
historical evidence; none admits a model run for this unfinished case. The new fixture files
remain work in progress, including outstanding style cleanup; no implementation-complete claim.
