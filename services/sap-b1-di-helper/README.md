# Bounded SAP B1 DI helper — OFFLINE engineering

This helper and Python `di_api` reader add a single private local acquisition boundary.
They preserve existing native leases, attempts, exact extraction, custody, cursor,
canonical ingestion, grounding and authorized application reads. No existing runtime,
contract, migration or historical Service Layer implementation is replaced or retired.
No compatibility bridge, scheduler, source business write or network listener is added.

Build in this directory with the isolated official .NET SDK pinned by `global.json`:
`dotnet build --nologo`. There are no NuGet or SAP references. `bin/` and `obj/` are
local ignored build output. The caller pins both executable and DLL SHA-256 before
credentials or process creation. The wheel includes these sources; see [COM-V2.md](COM-V2.md)
and the source repository's `docs/runbooks/sap-b1-alternate-runtime.md` for installed build and pins.

Python entry: `read_di_api_page(config, cursor, resolve_credential, *, check_authority,
helper_command)`; composition supplies a frozen `DiApiHelperCommand` containing an
absolute argv, artifact path, artifact hash, executable hash and hashes of the exact
`.runtimeconfig.json` and `.deps.json` siblings. Direct apphost execution is refused;
managed development probing files are refused. The child receives a minimal environment
with no inherited central credentials, startup hooks or additional dependency paths. No source config can
supply an executable, free-form setting, SQL string, object name or method name.

Protocol v1 uses four-byte unsigned big-endian frame lengths and strict UTF-8 JSON.
Exactly one `readItems` request precedes strictly sequenced parent permits for connect,
identity, enumeration, up to eight indexed reads, then cleanup. Fake fixture bytes are
opened and parsed only after the Connect permit; Ready does not access the provider.
Fake execution requires `immutable_fixture`; COM composition requires
`owner_stable_extract`. Permission is freshly
checked before credentials and every source phase. Cleanup is permitted after a denied
source phase. Unknown operations, duplicate fields and wrong sequence are rejected.
No Add/Update/Remove or arbitrary SDK dispatch exists.

Bounds: initial request 16 KiB; permit 1 KiB; individual output frame 64 KiB; aggregate
stdout 128 KiB; aggregate input 32 KiB; stderr 8 KiB, never retained or returned; JSON
depth 16. Each source phase is at most two seconds including property access and
serialization. Work ends within 26 seconds and termination/reaping within 28 seconds.
The parent uses bounded pipe queues and kills a hung child. A helper-owned 28-second
watchdog also terminates a hung owner if parent IPC is lost. Lost or malformed IPC after
connect performs teardown once on the owning thread; a hung owner is never released
from the watchdog thread. There is no retry. If reaping itself fails, the parent does
not wait on buffered stream locks during finalization.

A page has connect/identity/enumeration/cleanup once and at most eight object reads:
12 top-level operations. Nested property/iterator/release work remains bounded within
the owning phase and has a content-free trace. Counts are SDK operations, not network
packets or evidence of hidden SDK reconnect behavior. Windows sets a dedicated thread
STA before starting it; Linux fake execution claims only serialized ownership.

`--fake <absolute fixture>` is explicitly OFFLINE. The literal 32-Item fixture company
is independent of requested company. Its immutable bounded JSON preparation uses no
SAP interop. SQL2019 ordering is exact UTF-16LE bytes; HANA fake ordering is UTF-16BE.
Case, trailing spaces, Unicode keys and hostile literal keys stay distinct. Four full
pages plus terminal empty page have 52 operations. Nested work is counted separately:
32 candidates are inspected on each of five enumeration calls (160 iterator steps and
160 key property reads); 32 object lookups each scan all 32 candidates for uniqueness
(1024 lookup steps and 1024 lookup key reads). The selected 32 records have 192 actual
projected field accesses and 32 projection serializations; five session releases remain
separate. Before explicit projection, exact field count and unique names reject extra,
missing or duplicate provider fields; this preserves the earlier raw-record rejection.
Earlier receipts reporting only 32 enumeration steps are undercounted and
retained as invalidated nested-work evidence; their 52 top-level operation count stands. JSON numeric tokens avoid .NET
Double/Decimal conversion; Python validates the exact Decimal38 typed projection.

The scoped Python test file requires `FYRALIS_DI_TEST_DOTNET` to identify the isolated
SDK executable and a previously built helper DLL. It executes the actual compiled
helper, including framing, command closure, safe faults, hung processes, cleanup,
fresh fences, pinning and explicit corrected success. It supplies no SDK qualification.

The historical V1 fabricated Items profile has no COM backend. A trusted `--com` command with the required
`owner_stable_extract` consistency receives `di_profile_unsupported` before credential
resolution or process creation. Corrected immutable fake composition remains usable.
SAP `AvgStdPrice` is Double, so the current
exact Decimal38/null contract cannot be claimed from COM properties. HANA's real server
address and SQL named instances also exceed the admitted host-only endpoint profile.
Actual profile readiness must refuse unsupported exact mappings. SDK/REAL remain
pending independently from OFFLINE helper and native proof. No XML route is approved.


The separate V2 implementation in [COM-V2.md](COM-V2.md) provides the production
Windows late-bound COM activation/session path and an offline automation facade using
the same algorithm. V2 uses the real four-resource manifest and fixed SELECT casts to
text before the COM numeric boundary. Actual Windows activation, SDK query syntax,
SDK precision/null fidelity, licensing and real-company access remain **NOT RUN**.
V1 remains separate and retains its static COM refusal and five-page fixture proof.

Python V2 exposes `DiApiHelperCommandV2` (the same six pinned artifact fields),
`read_di_api_page_v2(config,cursor,resolve_credential,*,check_authority,helper_command)`
and `verify_local_helper_artifacts_v2(config,command)`. The last checks only local
executed artifacts and argv/profile binding; it opens no SDK registration/provider
payload, starts no child and resolves no credentials. Source acquisition fences before
artifact I/O, starts public preflight, validates Ready, then fences credential resolution
and secret transfer separately. Native code owns custody, evidence, storage and cursors.
V2 has fourteen source operations at most and thirty-two seconds total including two
seconds termination; V1 retains twelve operations and twenty-eight seconds.

Build with `--output <private-owned-directory>` to retain previously pinned binaries.
The explicit tests accept `FYRALIS_DI_TEST_ARTIFACT` (V1) and
`FYRALIS_DI_TEST_OUTPUT` (V2) for these isolated outputs. Installed builds set the
`SapB1ProjectionManifest` MSBuild property to the installed exact reviewed JSON path.
No SAP SDK binaries or interop packages are redistributed.

After every record ACK is validated and encoded, cleanup transport recovery may return
that exact candidate with `session_cleanup_required`. Only local frame-boundary EOF or
confirmed local pipe loss qualifies; the child is stopped/drained before acceptance.
Malformed/truncated frames or JSON, unexpected/trailing output and stderr overflow
remain rejection. A fresh cleanup authority denial permits teardown but propagates
and publishes no candidate. An explicitly unsent cleanup permit counts zero source/
logout contacts and is separately marked attempted, preventing a retry. A successfully
queued permit without ACK is conservatively an attempted contact; it does not prove
an SDK call, successful logout, network packet or hidden reconnect behavior. Retained
receipt replay and native cleanup pause/resume remain the native owner's separate gate.

The offline child-sort telemetry maximum is1536 key reads (512filter candidates plus
512primary and512secondary sort getters), including a failed129-row overflow response.
This corrects the earlier770 valid-page-only bound within the unchanged512-row local
fixture input. Source row/cell/contact/capture/native budgets are unchanged.

### Expanded fixed V3 Recordset profile

`read_di_api_page_v3` uses `--com-v3` or the provider-free `--automation-v3`
facade and the explicit `sap-b1-expanded-schema-v3` /
`sap-b1-expanded-fixed-v3` / `sap-b1-expanded-select-v3` profile. The helper
embeds `expanded_schema_v3.json` and fixed `expanded_metadata_v3.json`; both
Python and the helper verify the projection digest. An installed source build
finds the adjacent projection manifest, or accepts the trusted build property
`SapB1ExpandedProjectionManifest`. Source configuration never contains SQL.

V3 reads through SAP's native read-only `Recordset.DoQuery` path, including
service-only resource families; it makes no `GetBusinessObject`/`GetByKey`
claim. V2 keeps its historical four-object protocol and budgets. SDK registration
preflight, Windows identity/bitness, pinned binaries, same-company identity,
STA ownership, string/null materialization, exact decimals and release accounting
remain enforced before/through each source phase. A source/schema/permission
mismatch refuses the read; there is no alternate endpoint or SQL fallback.

One V3 page selects at most nine header rows (eight captured, one lookahead),
then up to five independently permitted child-table reads. Each child read has a
129-row sentinel, at most128 captured rows and16 rows per parent. Oversized
families fail explicitly instead of silently dropping children. All named child
collections are present, including empty arrays; foreign-key relationships and
native composite primary keys are validated separately. Native source columns
retain their original spelling and nulls. `omitted_standard_fields` lists the
unselected standard fields; all UDFs are excluded by the explicit V3 policy.
Batch/serial allocation references preserve native identifiers; this profile does
not join OBTN/OSRN to manufacture human serial or batch numbers.

V3 permits at most10 physical contacts (connect, identity, schema, headers, up
to five children, cleanup), each with fresh authority and a two-second limit.
The process watchdog is32 seconds; local credential-free extraction is bounded
at1MiB. COM limits are4096 rows/moves,4104 EOF checks,524288 field cells/releases
and8 result sets. These are finite refusal bounds, not throughput promises.
`BankStatements` uses OBNH/OBNK/BNK1, rather than incorrectly treating BankPages
as a statement header. InventoryCountings uses OINC/INC1. Actual SAP patch,
licensing, country-specific BankStatements activation and database/SDK permission
qualification remain installation-specific and were not exercised by offline tests.
