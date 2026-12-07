# Explicit SAP B1 runtime composition

The configured foreground entrypoint uses the existing native roles and custody owners:

```sh
python -m fyralis.app.sap_b1_runtime --role poll-backfill --config approved.json \
  --adapter-file local-artifacts.json --credential-file mounted-secret.json --once
```

`approved.json` retains the existing `installation` and `configs` keys. Existing Service Layer
V1 entries are unchanged; an explicit `{"method":"service_layer","config":{...}}` wrapper is also
accepted. Alternate V1 and real-schema V2 entries carry their exact `method` and `schema_version`.
One installation accepts one config type, one authority digest and one credential reference, with
up to four unique explicitly approved resources. Config validation never falls back to another
method or version. V1 synthetic profiles remain distinct from V2 real-schema profiles.

The local adapter file is a regular bounded JSON file with exactly these keys:

```json
{
  "schema_version": "sap-b1-local-adapter-v1",
  "method": "database",
  "engine": "sqlserver",
  "parameters": {
    "driver_path": "/absolute/approved/msodbcsql18.so",
    "bridge_sha256": "<approved installed pyodbc SHA256>",
    "ca_ref": "approved:system-ca",
    "system_ca_sha256": "<approved system CA bundle SHA256>"
  }
}
```

The optional Linux extra `fyralis[sap-b1-sqlserver]` pins `pyodbc==5.5.0` (MIT-0;
[official distribution](https://pypi.org/project/pyodbc/5.5.0/)). It installs the Python bridge;
the approved Microsoft ODBC18 native driver is supplied separately. No database connection is made
by installing or importing the bridge. Existing Service Layer/Linux installations need no extra.
HANA client and SAP SDK materials are not core dependencies or automatic extras.

The source config separately pins the native driver version and hash. An adapter file is a trusted
local composition input; it grants no resource, company, method or generation authority. Do not
put passwords or arbitrary connection strings in it. The reader owners enforce the actual pins,
TLS and fixed queries at every new read.

Native S3/Kafka roles also require the existing `ingestion-runtime` extra. The SQL Server extra
provides only its Python bridge; neither extra installs a vendor database driver or SAP SDK.

For HANA, use `engine: "hana"` and the exact factory parameters `package_pins` (a list of
`[relative_package_member, sha256]` pairs), `ca_ref`, `trust_store_path`, `trust_store_sha256`,
`key_store_path`, and `key_store_sha256`. Members are exactly `__init__.py`, `dbapi.py`, `resultrow.py` and safe single-file
`__pycache__/*.pyc` names relative to the pinned package root; absolute paths, traversal and
backslashes are refused. Trust/key-store paths remain absolute. The complete installed package layout and native client
must match the reviewed HANA profile. No HANA client is installed or imported by packaging or this
runbook. Actual client license review and CLIENT_IMPORT qualification remain separate.

For DI API, use `method: "di_api"`, `engine: null`, and exactly `argv`, `artifact_path`,
`artifact_sha256`, `executable_sha256`, `runtimeconfig_sha256`, and `deps_sha256` in parameters.
All executable and helper paths are absolute. V2 production arguments are
`[dotnet, helper.dll, "--com-v2", sdk_registration_manifest]`; OFFLINE automation uses
`[dotnet, helper.dll, "--automation-v2", sdk_public_fixture, provider_directory]`. The command owner
validates the closed argument grammar and executable pins. The SDK registration manifest hash is
`config.sdk_profile.approved_manifest_sha256`; it is distinct from the projection/query manifest.
No SAP SDK DLL is included in the Fyralis package.

The mounted credential file retains exactly `credential_reference`, `CompanyDB`, `UserName` and
`Password`. On the supported Linux configured-role profile it must be a regular, nonsymlink,
mode0600 file, at most16KiB. Replace its contents through the approved secret rotation procedure;
resolution rereads it under the native source fence. Windows Python role ACL handling is not
qualified by this POSIX file policy. The Windows helper receives its bounded credentials through
private subprocess input and does not receive central transport credentials.

Adapter files and credentials are loaded only when the existing executor needs a fresh source
read. Raw and evidence roles receive approved bindings without provider credentials or drivers.
Pending receipt handoff and retained-byte recovery do not need an adapter file or SDK/client.
Neither absence nor failure triggers another acquisition method. Foreground SIGINT/SIGTERM closes
owned transport handles; durable pending attempts remain with the native recovery owners.

An explicit local inspection is available without role execution:

```sh
python -m fyralis.app.sap_b1_runtime --role poll-backfill --config approved.json \
  --adapter-file local-artifacts.json --check-provider-readiness
```

Its only positive result is `local_artifacts_verified: true`. It never resolves credentials,
connects to a database, imports the optional client, launches a helper, activates COM or establishes
SDK/ENGINE/REAL qualification. Source and native authority checks still run during actual reads.
The ordinary role readiness callback remains separate so missing provider files cannot prevent
native pending recovery. No scheduler, outbound agent, VPN or production activation is added.

## Installed helper source build

The wheel includes exactly the reviewed C# source files, project, SDK-version declaration and
helper documentation under `fyralis/sap_b1_helper`. It includes no `bin`/`obj` tree, compiled helper,
SAP SDK DLL, native database client or .NET SDK. Supply the independently pinned .NET10.0.404 SDK
and inspect its license/provenance before executing it. The projection manifest is the installed
`fyralis/connectors/sap_b1/real_schema_v2.json`, not a hand-maintained copy.

Build from an installed wheel outside the source checkout. Set an absolute
`SapB1ProjectionManifest` property for both restore and build, and keep intermediate/output files
outside the installed package. For example, with explicitly approved absolute paths:

```sh
dotnet restore /installed/fyralis/sap_b1_helper/SapB1DiHelper.csproj \
  --configfile /proof/NuGet.Config --packages /proof/nuget \
  -p:SapB1ProjectionManifest=/installed/fyralis/connectors/sap_b1/real_schema_v2.json \
  -p:BaseIntermediateOutputPath=/proof/obj/
dotnet build /installed/fyralis/sap_b1_helper/SapB1DiHelper.csproj --no-restore \
  --configuration Release --output /proof/helper-bin \
  -p:SapB1ProjectionManifest=/installed/fyralis/connectors/sap_b1/real_schema_v2.json \
  -p:BaseIntermediateOutputPath=/proof/obj/
```

The proof's NuGet configuration clears all package sources; the helper has no SAP interop package.
Hash the resulting managed DLL, `.runtimeconfig.json`, `.deps.json` and approved `dotnet` executable
before use, then install that artifact and its matching local adapter pins together. A different
build may legitimately have different assembly metadata and hashes. Never reuse a different build's
pins. Successful OFFLINE automation exercises the production session algorithm, while actual Windows
registration, licensed company login, SDK marshaling and source permissions remain separate gates.

## Explicit method cutover and rollback

Trusted operators use `fyralis.app.sap_b1_cutover.assess_sap_b1_cutover_v2` and
`activate_sap_b1_cutover_v2` with the existing native connection factory and approved executors.
Neither function contacts SAP or resolves credentials; assessment reads retained raw custody. Finish raw, normalized
control/canonical and grounding work, then explicitly pause the current installation. If assessment
reports pending work, explicitly resume/drain/pause and reassess; passive eligible model-route rows
are retained and never consumed to satisfy this gate.

Supply a disabled, strictly higher-generation successor, exact target configs and bounded independent
target records for every resource, exact approved loss paths, scope-equivalence/approval references
and explicit target extract/cutoff references. V2 references must equal the typed target profile;
Service Layer references are separately declared. Richer SL fields require exact loss consent when
switching to the narrower native projection. Declarations are not observed SAP identity/visibility/
consistency or customer/Finance approval. Synthetic alternate V1 is not reinterpreted as real V2.

Assessment validates all existing aliases and retained custody, regenerates outputs and checks exact
stream-bound completed effects plus semantic membership. The lab audit refuses more than12aliases,
256captures/16MiB or512proposed members/resource, and never partially approves, deletes history or
resets slots. Keep its returned frozen assessment for activation. Any intervening native operator
event, resource/cursor or predecessor change invalidates it and requires a fresh assessment.

Activation validates operator/clock before mutation, CASes the predecessor and stages all existing
grants through the existing owners in one backend transaction. Failure rolls back to the original
paused generation/token; after correcting the cause, the SAME assessment can retry. Success records
the digest/approval in existing pause/resume audit events and returns the enabled successor. Apply
its approved target bindings through the normal configuration process before restarting source
roles. Old workers/raw/canonical/app releases remain fenced; capture and ground the newly approved
generation before expecting current originals. Rollback also requires a newly approved higher
generation, including a return to richer SL; old history and logical source keys persist.

This runbook's file-based Python roles target Linux. The actual Windows helper/backend is provided
as source with its versioned reader API; Windows Python file ACL/CLI/service installation and an
outbound agent are not implemented by this profile. Actual SDK/company execution requires its
authorized Windows deployment and qualification; POSIX file checks are not silently disabled.
