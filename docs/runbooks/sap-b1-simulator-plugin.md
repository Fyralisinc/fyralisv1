# SAP Business One plugin: local simulator qualification

This is the selected four-resource Service Layer snapshot plugin. Its evidence is against a strict
local simulator, not a real SAP release, HANA/SQL engine, hoster, production installation or edge.
See the [support matrix](../reports/sap-b1-plugin-20261126.md) before interpreting its results.
No live SAP credentials/calls, write-back or deployment is authorized by these instructions.

## Existing approval and configuration boundary

Use the existing native installation/resource approval owner first. The command below does not
register an installation, expand permissions, reset budgets or repair a paused installation.
The public JSON file contains exactly `installation` (AcquisitionInstallationV1) and `configs`
(a nonempty set of SapB1ConfigV1 resources from the same approved company/endpoint/credential ref).
The installation has source_type `sap_b1`, an approved opaque `source_instance_id` (for example `sap-fixture-source-a`), and the SHA-256
returned by `sap_b1_authority_digest(config)`. Approved resource IDs preserve SAP case; their raw
wire kinds are lowercase. A backfill resource uses its explicitly approved separate native lane.

A configuration example, excluding credentials:

```json
{
  "service_root": "https://127.0.0.1:50000/proxy/b1s/v2",
  "company_db": "FIXTURE_ALPHA",
  "resource": "Items",
  "credential_ref": "secret://sap-b1",
  "database_engine": "hana"
}
```

The mounted credential file has exactly credential_reference, CompanyDB, UserName and Password.
Use fabricated simulator credentials for local proof. It must be a regular non-symlink mode0600
file of at most16KiB. The public file is at most64KiB. Credential resolution occurs inside the
existing fresh native acquisition fence, after approval/generation/lease checks.

## Public application command

Set the existing FYRALIS role settings with Think and route release disabled, the existing raw
Kafka/S3 settings, and the appropriate database principal. The same settings and immutable native
owners used by the other sources apply; see source_poll_runtime_environment.py and the declared
release database-access policy. Evidence coordination requires a distinct authority principal.
Actual local admin fixtures are not proof of deployment least privilege.

```sh
PYTHONPATH=src .venv/bin/python -m fyralis.app.sap_b1_runtime \
  --role poll-backfill --config /absolute/path/approved.json \
  --credential-file /absolute/path/mounted-secret.json \
  --ca-file /absolute/path/simulator-ca.pem --once
```

`--once` runs one bounded page. Without it the existing role loop progresses approved resources
and idles at terminal state. It never automatically starts another snapshot cycle. A later
explicit `--refresh` starts the first selected completed live resource once per invocation,
retaining the old checkpoint until new page custody/CAS. It cannot restart completed backfill.
That role loop has no scheduler or SAP delta/history/deletion guarantee. The explicit local demo
`sync` command below composes repeated scans and automatic native grounding.

The two downstream roles use the same public config and their existing central transports; they
receive neither mounted SAP credentials nor provider CA/network access:

```sh
PYTHONPATH=src .venv/bin/python -m fyralis.app.sap_b1_runtime \
  --role raw-normalizer --config /absolute/path/approved.json
PYTHONPATH=src .venv/bin/python -m fyralis.app.sap_b1_runtime \
  --role evidence-coordinator --config /absolute/path/approved.json
```

## Action-required outcomes and recovery

One logical page uses at most Login, GET and Logout (three contacts), with no implicit retry or
session refresh. An exhausted native read slot stays exhausted across process restart. Correct
configuration/credentials and explicitly approve a successor generation through the native owner;
SAP cannot use the fabricated synthetic retry-reset operation. Keep old failed receipts intact.

A successful page followed by failed Logout is retained with
`attempt.provider_condition=sap_session_cleanup_required`. Cursor completion, pause/fence and its
content-free operator event are atomic. The poll command emits only source, condition, capture ID
and cursor version. Resolve the session condition explicitly, then use the existing native operator
resume. No automatic credential use continues while paused.

If downstream consumes during that pause, current authority still rejects/quarantines the delivery.
After authorized resume, replay original retained raw broker delivery through the existing raw
normalizer (a deliberate operator replay consumer group), then process fresh normalized deliveries
through the same canonical owner. No provider refetch, alternate canonical writer or history edit
is required. Keep the original quarantine and custody evidence; complete duplicate replay must not
clear a later cursor's budget. The named native cleanup node exercises this path against actual
TLS PostgreSQL, S3-KMS and Kafka.

## Reproducible acceptance command

```sh
make qualify-sap-b1 SAP_B1_OUTPUT=docs/reports/artifacts/sap-b1-plugin-20261126/new-candidate
```

The destination must not exist. The named target defaults to the current team's versioned
`agent-runtime-selection-v2.json`; `SAP_B1_RUNTIME_EVIDENCE` can explicitly select that manifest.
The command checks migration inventory/hash lock and actual selected session IDs, agent paths and
every complete model/effort context before creating owned infrastructure, pins sources, rejects skips and runs serial
isolated complete workloads. It records stage and whole-operation walls including setup/cleanup;
no production SLO or optimization claim follows. Changed shared acquisition/canonical paths also
require the current `make qualify-erp-core` candidate gate with its unchanged bounds for a shared-core
qualification claim. The owner deferred core scheduling optimization and capacity reruns on2026-11-27:
the core remains incomplete at3.507275s against the unchanged2s target. SAP-local qualification is
reported separately. A local simulator pass cannot be promoted to live SAP, deployment, production
or SAP edge qualification.

## Explicit continuous local synchronization

Create a fresh named topology for this runtime. The older `sap-b1-inspection-v2` supervisor remains
alive with its original immutable receipts; it cannot load new commands into its running process.
The fresh topology uses the same native TLS harness, without a database copy or new service.

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py start --name sap-b1-sync-inspection-v2
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py sync --name sap-b1-sync-inspection-v2 --cycles 1 --interval-seconds 5
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py app --name sap-b1-sync-inspection-v2
```

Omit `--cycles` to poll in the foreground until Ctrl-C/SIGTERM. Each scan has at most64pages per
approved resource, at most256pages per cycle and at most8records/page. Repeated cycles retain native
provider budgets and checkpoints; a lifetime cursor-version count does not stop future scans.
The foreground path uses plain native consumers/workers: finite qualification's RecordedConsumer
and NativeSapTrace histories are not constructed. The retained simulator keeps only its latest256
content-free contacts with a separate monotonic total/ordinal; sessions are capped at8 and fixture
replacement remains bounded512records/64KiB per resource. Durable observation/outbox history remains
in native storage and is not purged when Think is disabled. This bounds the identified in-memory
collectors; it is not sustained-operation or whole-process memory qualification.
One foreground process holds the local sync lock. It retains only the latest bounded receipt and
cumulative counters in protected private state. No polling process is detached by `sync`.
The infrastructure supervisor stays alive for inspection; `stop` below owns its retirement.
Protected state includes the existing PostgreSQL and S3 effective authentication/CA material needed
by a clean foreground process; no shell credential inheritance is required. A failed invocation
replaces the latest sync receipt with content-free `action_required`, returns nonzero and exposes
the explicit correction/rerun action under `status`. It preserves native cursors, budgets and bytes;
a successful explicit rerun replaces that condition. Provider error payloads are not printed.

Each captured page crosses exact raw custody, confirmed normalization and durable canonical receipt
before ordinary exact grounding and fresh AuthorizationCoordinator evaluation. A transient empty
Kafka poll is not completion: the drain awaits the latest exact raw page's expected durable records
(or empty-page control), with a finite60s wait and finite delivery counts. Resource affinity preserves
order. Startup drains the stable retained-name consumer groups and pending grounding first, so a
process stop between acquisition, canonical commit and grounding retains recoverable native work.
No manual ready mark, legacy policy replan, fault redrive, allowance reset, semantic worker or outbox
claim/ACK occurs. A parked/faulted current head fails with an action-required condition. Correct it
through the existing native owner before explicitly rerunning; pause never resumes automatically.

New scans preserve the existing observation semantics: unchanged source content can create a new
observation revision. Exact capture replay stays idempotent. Full mutable offset scans do not prove
source history, deletion, delta completeness or point-in-time snapshots. Fresh application reads
still enforce current native authority. `app` returns at most128current source heads and
`next_after_evidence_id`; pass it with `--after-evidence-id` to read the next page. Historical custody
remains native and is not loaded in full by the app helper.

To change this fabricated simulator deliberately between scans, prepare a JSON array containing
replacement resource records (at most512 and64KiB), preserving each resource's native key. Then:

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py mutate --name sap-b1-sync-inspection-v2 --resource Items --records-file /absolute/path/fabricated-items.json
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py sync --name sap-b1-sync-inspection-v2 --cycles 1
```

This mutates only the independent loopback fixture; it is not SAP write-back. Automatic grounding
makes the changed/new source heads readable by `app`, without a separate `ground` call. Keep source
mutation outside an active scan. After inspection, stop foreground sync with Ctrl-C, close external
SQL clients, then run `stop --name sap-b1-sync-inspection-v2`; exact OID/client/catalog checks apply.

The named current source/runtime-pinned qualification is:

```sh
PYTHONPATH=src:. .venv/bin/python scripts/qualify_sap_b1_sync.py --output-dir docs/reports/artifacts/sap-b1-plugin-20261126/new-sync-candidate
```

It uses the actual v4 GPT-6.1 high/medium/medium rollout contexts, migration preflight and serial
native TLS harness. It covers changed/new records, unchanged observations, exact replay, cold stable
consumer recovery, automatic grounding, paged native application reads, explicit pause/correction,
more than64cumulative pages and per-scan64restart enforcement. No Think/model/embedding/paid/live SAP
or core capacity command runs. The2s core gate remains open at3.507275s, with reruns deferred.
Local simulator passage does not qualify real SAP, deployment, sustained operation or production.

## Retained local simulator and database inspection

The2026-11-27 handoff already has a completed retained run named `sap-b1-inspection-v2`.
Use `status`, `sql`, or `stop` below with that name to inspect or retire it. Use a fresh name
with `start`/`run` only when deliberately creating another local run; existing names are refused.

Run these commands from the repository with its existing virtual environment. Docker must be
available. `start` returns once the private detached supervisor has prepared the existing native
TLS PostgreSQL, S3-KMS and mTLS Kafka harness and the fabricated HTTPS simulator. `run` performs
one bounded scan of FIXTURE_ALPHA: Items, BusinessPartners, Orders and Invoices, four pages of
eight records each. It invokes the configured SAP poll CLI and the existing raw/evidence workers.
There is no real SAP connection, automatic refresh, model call, grounding or route release.

### Deterministic grounding and normal app reads

The later2026-11-27 authorization adds explicit `ground` and `app` operations over the same
retained records. Keep all Think execution disabled. `ground` corrects untouched historical
`sap_b1-unconfigured-v1` work through the source owner's audited replan, registers only approved
collection contexts through ObjectRegistry's public API, and runs the ordinary exact worker.
The separate AuthorizationCoordinator evaluates fresh authority. It can establish
`READY_FOR_THINK` handoff eligibility; no Think run or semantic worker executes and the retained
outbox remains unconsumed. Grounding never manually sets readiness or seeds primary decisions.

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py ground --name sap-b1-inspection-v2
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py app --name sap-b1-inspection-v2
```

Each command opens a fresh process against existing private state. Neither command re-fetches SAP
or restarts the topology. The bounded operation covers at most128 existing issued records; an exact
repeat claims no new grounding work. `app` invokes the registered native `fyralis.evidence.read`
tool through ToolDispatcher with explicitly issued Evidence IDs and a local service-principal
read grant. It returns original canonical content after the existing fresh authorization fence.
This proves an application's native source-read boundary, not employee SSO, SAP employee-specific
permissions, a new frontend or semantic interpretation. Preserve the original immutable raw,
normalized-delivery receipts, Evidence IDs and source heads.

Wrong/unissued reads and withdrawn native authority receive rejection with feedback. Correct the
approved scope/authority through its native owner before retrying. Paused, stale-generation,
disabled-resource or malformed primary work must not be forced ready. A parked/faulted grounding
item needs its explicit existing worker redrive after the underlying condition is corrected;
the demo does not automatically redrive faults or resume paused sources.

The separate focused acceptance command is:

```sh
PYTHONPATH=src:. .venv/bin/python scripts/qualify_sap_b1_grounding.py \
  --output-dir docs/reports/artifacts/sap-b1-plugin-20261126/new-grounding-candidate
```

Its new destination must not exist. It checks current migration inventory, source pins and actual
v3 High/Medium/Medium agent metadata, then runs only affected components and serial native
grounding/app cases in the existing encrypted harness. Native proof includes denied/corrected
reads, fresh claim/ACK rejection, actual raw replay after grounding, unchanged original IDs/lineage
and a new interpreter's app read. Fixture-only handoff ACK proves publication fencing without
executing Think; the user's retained records remain pending in the outbox. No core capacity test,
paid/model/embedding call, semantic Assimilation/Reconciliation run or production operation is
part of this command. The unchanged2s requirement remains deferred at3.507275s.

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py start --name sap-b1-inspection
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py run --name sap-b1-inspection
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py status --name sap-b1-inspection
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py sql --name sap-b1-inspection
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py sql --name sap-b1-inspection --lineage
```

Successful native completion leaves16 completed capture attempts,128 Evidence items,128 source
heads and128 `EVIDENCE_STORED_PENDING_GROUNDING` durable delivery receipts. The lineage query shows
actual Evidence IDs, source keys, normalized broker coordinates/digests and exact raw lineage.
`sql --query 'SELECT ...'` accepts one prepared statement using a SELECT-only inspection principal
in a read-only transaction; results are capped at256 rows and a10s server statement timeout.
The status output identifies the database, local ports, simulator endpoint and approved source.
The configured API-shaped profile is v2; it does not certify a HANA/SQL engine or SAP patch.

Private runtime state is under `~/.local/state/fyralis/sap-b1-demo/<name>` with directories0700
and files0600, outside Git. Keep credentials, TLS private keys and `private.json` private. The safe
status and SQL commands resolve the connection without displaying passwords. `proof.json` holds
fabricated public identifiers, native receipts, counts and lineage; `trace` retains the
content-free exact boundary trace. A name is never overwritten, and a complete run cannot silently
spend another read cycle. Certificates are intentionally valid for two days; this is a local
inspection topology, not an unattended deployment or restart service.

The current inspection consumer owns retention. After inspection, explicitly retire that exact run:

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/sap_b1_demo.py stop --name sap-b1-inspection
```

Stop rechecks the recorded database OID and all active clients immediately before DROP, never
disconnects a client, verifies catalog absence, and exits the original harness context to retire
only its label-owned containers/network. An identity mismatch or active client refuses cleanup
and keeps the topology available. Close the inspection connection and retry stop. Compact receipts
survive; no source database copy, unrelated database or historical qualification receipt is deleted.
