# Architecture decisions

## Resumed real-schema V2 decisions — 2026-12-06

Preserve all historical SL/synthetic V1 contracts and use explicit V2 configs, manifest and wire
versions on the existing method ingress names. One literal manifest binds queries/types and Python/
helper package bytes. Native DB column names retain all three amount bases; UDF omission is explicit
`exclude_all_v2`. Selected metadata allows extra unselected columns and nonkey storage nullability;
keys require exact unique identity. Required semantic enum nulls fail value validation.

Same production COM algorithm is tested behind a narrow automation interface; no alternate fake
business algorithm qualifies it. Actual activation/SDK fidelity stays separate. Actual HANA client
installation/import is held for license review; OFFLINE API mocks do not accept SAP license rights.
[Current integration/lifecycle](remaining-engineering.md).

Final extension acceptance at production `f8990f1c` retains these decisions. Fresh cached canonical
and observer effects share the existing native guard; operator and automatic cleanup pauses take
its exclusive counterpart. Cutover audits exact retained outputs while paused and binds receipt
stream plus digest, requiring canonical/control/grounding drain. Its ephemeral declarations hash
scope/approval/target extract/cutoff/corpus/losses and carry no remote qualification.

Activation reuses existing registrar/resource/pause methods with one connection and outer
transaction; nested method transactions become savepoints. The state factory annotation accepts
its actual context-manager interface; ordinary connection factories and global effect guards are
unchanged. No duplicate SQL or new persistence is added. Failed staging fully rolls back, and the
same assessment retries after explicit correction. Rollback is a newly approved higher generation.
Larger-history and Windows file-role profiles remain explicit limits; the defined OFFLINE profile
is accepted separately from CLIENT_IMPORT/ENGINE/SDK/REAL.


2026-12-06: master-approved A0 core shape, before implementation.

1. Keep existing Service Layer V1 config, authority digest, codec and snapshots unchanged. Add closed
   discriminated method bindings and versioned DB/DI typed extraction bytes. Explicit new ingress/
   producer/decoder registration reuses native raw V3/custody/canonical owners.
2. Alternate installation authority hashes exclude only `resource`, matching existing multi-resource
   installation ownership. Exact resource is still bound in extraction bytes, native grants/leases
   and handoff. Shared query/projection/control/visibility versions remain part of the authority hash.
3. Initial approved OFFLINE projection: Items `ItemCode`, nullable `ItemName`, `Valid`, nullable
   `UpdateDate`, nullable `UpdateTime`, nullable exact-decimal `AvgPrice`. Required native tags and
   strict bounded serialization preserve selected values. This is a declared fabricated contract,
   not qualified actual SQL/SDK mapping or permission to truncate richer Service Layer records.
4. Reuse one durable native SAP provider slot per cursor. DB/DI operation budgets differ from the
   old three-contact Service Layer budget. DB proposal: connect/identity/schema/query/cleanup each
   at most once, 2s/contact, 12s total. DI proposal: connect/identity/enumerate/cleanup once and at most
   eight object reads, 2s/contact, 28s total including bounded termination. Serialization/iteration/
   COM-release operations must be separately bounded/traced, never hidden as free SDK work.
5. Raw V3 owns tenant/source/generation; the extraction envelope binds exact config/company/resource/
   extract/query/mapping and native typed keys. Every native pre-I/O/handoff fence remains required.
6. No migration requirement demonstrated. Existing provider-slot constraint is protocol-independent;
   its old three-contact statement is adapter policy. Any actual SQL constraint failure is a review
   event requiring explicit approval of a forward migration, never editing historical SQL.

Remaining per-reader interfaces, optional drivers, helper build/runtime packaging and new native
dispatch changes require master review before dependent work. No broad plugin framework, persistent
coverage projection, scheduler or outbound-agent topology is selected.

## A0 review and approved native integration

Contract commits `e4eaaad5` / `10cb0312` preserve old V1 and bind HANA company identity to the
company schema rather than the distinct tenant database. Master review reproduced 11 strict
typing errors, then the corrected three source files passed. Native extraction now accepts an
explicit expected cursor-before context; acquisition must compare it before custody. Codec tests
also reject DEL keys and coerced SDK bitness. Public-owner commit `02f6e636` exposes the exact
method adapter and removes the new app's private connector import. Five public-boundary/contract
cases, scoped architecture/types/lint/format pass; facade Ruff debt is exactly 93 unchanged findings.

Native specialist's approved design:

- Extend the existing executor with a closed config union and an injected alternate page reader;
  preserve the original Service Layer branch. Re-decode returned bytes under the exact config and
  requested cursor rather than trusting callback digest/cursor fields. Keep current leases, one
  native read slot, raw V3, custody, receipt-first recovery and cursor-last completion.
- Add only explicit method/ingress/connector/parser/normalizer/decoder registrations. Existing
  normalization output/replay stays exact. Alternate formats never pass through OData decoding.
- The existing capability and coordinator each accept one normalizer version per source. Add a
  narrow explicit accepted-version set, retaining singleton defaults for every old source. SAP's
  bounded registered set is followed by exact trusted method-specific checks, never a global waiver.
- Keep `TrustedSapB1AuthorityV1` unchanged. A new alternate subclass holds the approved config and
  exact producer binding; construct it only after the unchanged fresh current-authority check and
  exact config digest/credential binding. No raw message can select its own trusted method.
- Extend replay/coverage through the registered codec. Retain independent controls, native attempt/
  receipt integrity and final all-resource freshness; alternate stable-extract controls must match
  the approved extraction identity. SQL authority's persisted installation/digest shape is unchanged.

The new native seam and ALT-02/03 actual handoff/cold normalization are not yet accepted by these
component results. No database or DI reader implementation starts until that A0 exit passes.

## A1 and DI review decisions

A0 native proof and independent QA have now passed; the earlier component-only limitation above
is historical. Preserve the original Service Layer key order. DB scans/coverage use declared
SQL UTF-16LE/HANA UTF-16BE byte ordering and exact native cursor context. Source driver operations
are bounded top-level phases, never mislabeled wire-packet counts. Validate credentials before
child creation and pin the optional Python driver bridge before importing it.

The DI fake helper is a separate, explicitly immutable-fixture profile. It cannot qualify actual
COM. Master review requires authority before pin I/O, no provider open before Connect grant,
owner-thread cleanup on IPC loss, independent process watchdog, complete .NET support-file pins,
a minimal child environment and bounded stderr/reaping. Native custody may only see exact decoded
bytes from the approved helper. The first implementation is not accepted until these corrections
and independent QA pass.

Actual SAP SDK numeric properties often expose Double, while the synthetic core promises exact
Decimal/null semantics. Actual OITM fields also differ from the six-column fixture. Do not add
unreachable COM business code behind an unconditional refusal and call it implemented. A future
closed, versioned actual profile must prove exact mapping (potential fixed Recordset SELECT with
numeric-to-text/null flags plus GetByKey identity) and actual SDK behavior. This remains an
engineering gap distinct from missing Windows/SDK infrastructure.

Independent DI QA confirmed an actionable-readiness defect: the known unimplemented COM path
resolved a credential and launched the fake-only helper, then reported a generic protocol error.
`1886a37a` statically refuses it as `di_profile_unsupported` before credentials or process creation.
Original 43-pass/1-failure QA evidence, the strengthened failing startup and corrected focused
executions remain separate. QA runtime-path and interpreter-receipt corrections preserve originals.

Master subsequently found a trace-accounting defect: the fake helper's LINQ enumeration scans all
32 candidates per page and its Single lookup scans the fixture, while iteration counters reported
selected keys. The 52 top-level operations are correct; the nested-work claim is invalidated until
actual candidate/lookup counters and affected executable assertions are corrected. Do not optimize
or relabel the metric merely to preserve the old count. A2 native acceptance waits for this repair.

Trace repair integrated at `d265e557`: five affected both-engine/drift cases passed with actual
160 candidate iterations, 1024 lookup iterations, 32 selected keys, 192 selected getters and 32
serializations. Exact field multiplicity rejects extra/missing/duplicate fields before projection.
Original trace-red/native-sanity and component receipts are retained with explicit invalidation.

Read-only A3 inventory found a blocking canonical resource-binding defect: a forged Orders envelope
with the correct alternate producer tuple could adapt under an approved Items config when native
grants included both resources. Raw normalization already rejects it; canonical acceptance must
independently enforce exact approved profile resource. A minimal alternate-only adapter check,
zero-effect native denial and corrected Items success for both methods are required before final
acceptance. Existing Service Layer policy is preserved. A2 Items workload itself is unaffected.

The same canonical-profile review also requires strict typed content validation for alternate Items,
not just ItemCode and canonical JSON. Reuse one public pure `decode_projected_record_v1` seam over
the existing extraction `_json`/`_record`, with 64 KiB UTF-8 bound and canonical equality. It must
preserve integer-valued Decimal tokens by using the extraction numeric parser. Master-approved
proposal; implementation/native denial/correction and independent QA are pending. Do not duplicate
field schemas or alter legacy Service Layer full-record semantics.

## Final accepted implementation

The proposed strict codec is wired through exact public aliases into both alternate observer and
canonical adapter. Exact decoded ItemCode also binds metadata identity before I/O. Independent
original eleven-case challenges per method now produce zero Evidence/metadata and corrected
integer-decimal originals succeed. Typed-content, source-key and numeric errors retain fixed
conditions; old SL matching/parsing is unchanged. All demonstrated initial-profile defects are closed.

Normalization may decode retained raw while paused; it grants no authority. Actual reader-pause
interleavings demonstrate fresh canonical denial and same-byte corrected delivery. Actual object
registration/finalization pause denies grounding completion, then explicit redrive completes the
same object/work and app read. These deterministic witnesses preserve the existing sole owners.
Final master3 native cases and common handoff4 pass; QA Lead accepts initial OFFLINE Items core.
[Final engineering report](executive-implementation-report.md) records narrower support and cleanup.
