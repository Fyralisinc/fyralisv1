# V2 COM engineering boundary

The new `Com*` files add the production automation facade and shared bounded row
materializer. The same materializer runs with the console test automation facade.
The V1 entrypoint and protocol are preserved. The shared ComSession now performs connection, independent company/version checks,
selected metadata checks, header lookahead, bounded children and explicit identity-only
GetByKey reads. The private V2 entrypoint and supervised Python reader implement the
sequenced acquisition protocol described below. Linux compilation and the portable tests do not qualify Windows
activation, SDK SQL syntax, COM marshaling, licensing or a company installation.

A closed `sap-b1-sdk-registration-v2` manifest binds the fixed Company ProgID, exact
CLSID, local DLL path/hash, numeric file version, SDK/Windows profile labels, observed
OS version, bitness, apartment model, approved Windows identity reference and SID.
The actual token SID is checked locally before secrets and again before activation;
only the trusted hashed registration manifest supplies the expected SID. Actual SIDs
are never returned in diagnostics or Ready frames. Its exact byte hash must match the approved
source SDK profile. Preflight reads the corresponding registry view without invoking
CLSIDFromProgID or activating SAP. The native DLL remains open without write/delete
sharing until worker completion. Registry redirection, per-user overrides, AppID or
remote/local-server activation settings and reparse paths are refused. Registration,
DLL hash, file version, architecture and path checks run again immediately before
activation. Registry inspection and activation are not atomic: a trusted local
installation/service identity and trusted host administrators remain prerequisites.
No atomic registry authorization or whole-SDK dependency qualification is claimed.

The V2 query namespace is an explicit narrow profile condition: SQL Server uses only
literal `dbo`; HANA uses exactly the approved `company_db` schema. Selected schema,
types and keys must match there. There is no schema discovery, fallback or named-schema
option; another installation schema is unsupported by this profile. The shared frozen
manifest bytes are unchanged by this condition.

The Windows factory activates the approved CLSID on its owning STA thread. All
operations and releases enforce that thread. The facade exposes only Company
connection, fixed internal queries, the four approved GetByKey identities, and cleanup.
The connection uses documented SLD-managed company credentials, `UseTrusted=false`,
and no database credential fallback. No business write dispatch or SAP binary/package
is supplied. SQL Recordset caches each ordinal Field wrapper once after the exact
column-count check; HANA uses RecordsetEx ordinal values. Every owned RCW release
consumes the shared cap, including failed release attempts; unresolved cleanup is
never reported as successful. Alias RCW identities are rejected rather than released
twice. Actual SDK caching/identity behavior remains an SDK qualification obligation.

The console tests prove portable manifest/snapshot refusals and correction, exact
Variant-string/null-tag handling, bounded row work and release-budget mechanics.
They do not exercise Microsoft registry APIs or actual RCW release on Linux.

Primary requirements:

- [Company.Connect](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~Company~Connect.html)
- [Company.Version](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~Company~Version.html)
- [GetLastError codes](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~Company~GetLastError.html)
- [RecordsetEx](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~RecordsetEx.html)
- [Registry views](https://learn.microsoft.com/en-us/windows/win32/sysinfo/32-bit-and-64-bit-application-data-in-the-registry)
- [CLSIDFromProgID side effect](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-clsidfromprogid)
- [FinalReleaseComObject](https://learn.microsoft.com/en-us/dotnet/api/system.runtime.interopservices.marshal.finalreleasecomobject)

The manifest is the single shared resource for business fields and fixed business and
metadata SELECT templates; C# embeds the exact same bytes consumed by Python. Local
embedded-manifest input has a separate 128 KiB limit. It does not increase 64 KiB capture
or IPC budgets. SQL schemas are never discovered. The installed source build passes
`-p:SapB1ProjectionManifest=<absolute installed package manifest>`; no manual map copy.

V2 header queries read at most nine rows, validate the sentinel header too, select eight,
and mark has-more only for the ninth. Exactly 32 records normally finish in four pages;
the historical V1 five-page/empty-terminal fixture remains unchanged. Document pages
read at most 129 child rows and refuse overflow, foreign membership, duplicate/order
errors or missing required lines. One business RCW is reused for up to eight GetByKey
calls; False is checked before any identity getter because SDK properties remain stale.
Metadata has nine columns including generated-column denial. The actual SQL wrapper
maximum is 58 RCWs with this one-object reuse, within the unchanged cap of 64.

HANA identity uses fixed `SELECT DATABASE_NAME, CURRENT_SCHEMA FROM SYS.M_DATABASE` and verifies the approved tenant catalog plus company schema before metadata or header queries. SQL identity remains `DB_NAME()`; CompanyDB and Company.Version readbacks remain required. The extra HANA identity column makes the maximal SQL-style wrapper release ledger 59, within 64. SDK execution remains unqualified.

V2 projection and private framed responses use validated scalar UTF8 JSON strings. Built-in .NET encoders still escape supplementary-plane characters; `ComJson` explicitly escapes quotes, backslashes and JSON controls, preserves valid Unicode scalars, and rejects invalid UTF16 before encoding. This avoids inflating a valid dense Unicode page beyond the unchanged64KiB capture/frame and128KiB stdout bounds. V1 keeps its original serializer. The production-session proof retains dense Unicode positive and true overflow negative controls.

### Private V2 entrypoint

`dotnet <pinned-helper.dll> --com-v2 <sdk-registration.json>` selects Windows automation. `--automation-v2 <public-sdk-fixture.json> <provider-directory>` selects the offline activation facade, with the same production `ComSession`, fixed query renderer, row materializer and projection. Both allow only optional `--trace <absolute-file>`; no SQL, method names or arbitrary settings are accepted. Public SDK fixture root has exactly `registration` (the13-field SDK manifest, digest binds its exact JSON bytes) and `observation` (clsid,dll_path,dll_sha256,file_version,os_version,process_bitness,dll_bitness,threading_model,per_user_override,redirected,reparse_path,windows_identity_sid). This is OFFLINE evidence, never SDK qualification.

Prepare contains only public typed configuration, resource, native cursor key and the embedded projection manifest digest. Ready binds backend, projection digest and SDK registration digest before credentials are requested. The credentials frame has no acknowledgement; every source operation then requires the exact next numbered permit. Lost/malformed IPC cleans up once on the owner; the process watchdog terminates an unresponsive owner within32seconds. V1 keeps28seconds and its existing protocol.

Offline provider input is exactly the selected `Items.json`, `BusinessPartners.json`, `Orders.json` or `Invoices.json`. It opens only after Connect permission, holds a read-only file handle through cleanup, rejects reparse paths, and caps local input4MiB/32headers/512lines. Exact root: company_db,tenant_database,company_version,metadata,headers,children. Metadata has9 direct ordinal string cells. Header/child arrays retain SDK value/nullflag pairs and original Variant kinds. Fixture preparation/candidate/lookup/key work is separately counted; resultset rows/cells and source contacts retain production bounds. No provider payload is read during artifact readiness or public SDK preflight.
