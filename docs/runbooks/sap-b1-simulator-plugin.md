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
There is no continuous-sync scheduler or SAP delta/history/deletion guarantee.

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

The destination must not exist. The command checks migration inventory/hash lock and actual selected
model metadata before creating owned infrastructure, pins sources, rejects skips and runs serial
isolated complete workloads. It records stage and whole-operation walls including setup/cleanup;
no production SLO or optimization claim follows. Changed shared acquisition/canonical paths also
require the current `make qualify-erp-core` candidate gate with its unchanged bounds. A local
simulator pass cannot be promoted to live SAP, deployment, production or SAP edge qualification.
