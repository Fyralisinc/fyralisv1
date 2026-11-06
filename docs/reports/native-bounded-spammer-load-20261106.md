# Native HiBob/Ashby provider-free scale qualification — 2026-11-06

## Requirement and lifecycle inventory

Exercise the actual fixed-origin native source clients against the explicitly selected disposable
spammer run `8634deeb-dedd-57ab-92f8-eed335cc40da`, crossing native acquisition batches/pages and
retaining deterministic raw replay. Do not weaken production origins or infer live/deployed proof.

- Added: `scripts/qualify_bounded_spammer.py`, a test-only ASGI opener bridge; spammer HiBob
  metadata/selected-field responses; Ashby all-source scale helper and focused regression gates.
- Modified mock producers: HiBob people search honors explicit machine-field selection; Ashby
  responses echo the supported pinned API version; deterministic Ashby seed IDs are RFC UUID-v4;
  jobs carry a stable non-null UUID brand. Default expanded HiBob responses remain supported.
- Modified mock wiring: explicit all-source scale seeding invokes `ensure_scale_jobs`, adding 130
  deterministic openings while preserving original candidates, applications, interviews and offers.
  Ordinary Ashby seeding does not add these scale openings.
- Superseded: mock behavior that ignored explicit HiBob fields, omitted its metadata route,
  omitted the Ashby response version, or emitted invalid UUID bits/null job brand.
- Retired/deleted: exactly 342 disposable Ashby entities for the selected run were replaced with
  the corrected deterministic seed, again 342 entities, before adding 130 scale openings. They were
  generated fixtures, recoverable through reseeding; no other source data was deleted.
- Preserved: production Fyralis client origins, parsers, validation, rate/page/response budgets,
  custody, normalizers, canonical adapters/writers, authority and historical evidence.
- No change: production runtime, contracts, schemas/migrations, credentials/configuration, feature
  flags, compatibility readers, live-provider or deployment activation. No cleanup is deferred.

The affected native consumers are `HiBobReadOnlyClientV1.metadata/people`, `capture_next`,
`HiBobRawNormalizerV1`, `AshbyClientV1.jobs_page`, `capture_raw_page_v3` and
`AshbyRawNormalizerV1`. The source clients construct their unchanged HTTPS provider URLs; only the
qualification script's injected opener executes those requests through the actual DB-backed ASGI
apps. It asserts the expected original origin before dispatch. The bridge preserves methods,
bodies, headers, errors and response bytes. No provider network request is made.

## Executed proof

The gate runs HiBob and Ashby concurrently and exits nonzero if either fails. It uses the selected
spammer database and run, current native authorities, real native HTTP request construction, real
raw capture and normalizers, and in-memory object/broker implementations. Each page is normalized
twice from the identical custodied bytes, with identical outputs; each snapshot is decoded through
the strict normalized-envelope contract.

| Source | Native selection | Custodied pages | Snapshots | Raw bytes | HTTP requests |
| --- | --- | ---: | ---: | ---: | ---: |
| HiBob | All 131 explicitly selected employee IDs, batches of 50 | 4 (metadata + 3 profile batches) | 131 | 16,067 | 4 |
| Ashby | Jobs at the native default page size 100 | 2 (100 + 32 jobs) | 132 | 125,071 | 3 |

Ashby's third request reuses the terminal sync token and verifies an empty incremental page with
no inferred deletion. The 0.627-second observed parallel gate is an in-process functional result,
not provider throughput: the HiBob pacing sleeper is intentionally injected as a no-op and ASGI
bypasses sockets. Native request/page/byte guards remain active.

Focused spammer suites: **35 passed** (`test_hibob.py`, `test_ashby.py`, `test_native_scale.py`).
New gates cover authenticated metadata, exact selected fields and filters, unknown/duplicate field
rejection, deterministic valid UUIDs, version echo, scale idempotency and missing-row restoration,
unchanged non-job funnel counts, and real default-size 100-record pagination. Scoped Ruff passes
for the new runner, scale helper and regression test.

The initial qualification failure is retained here: HiBob already passed, while Ashby raised
`AshbySchemaError`. Direct native-model validation identified null `brandId` and non-RFC UUID bits
in job, hiring-team, department, location, interview-plan and posting identities. Correcting the
mock seed, rather than relaxing native validation, resolved the failure.

## Reproduction and boundaries

Run `scripts/qualify_bounded_spammer.py --run-id 8634deeb-dedd-57ab-92f8-eed335cc40da` with
`SPAMMERS_DB_URL` pointing to the disposable seeded database. Python must see the Fyralis `src`,
spammer source root, and both projects' runtime dependencies (`asyncpg`, `httpx`, FastAPI,
Pydantic and Fyralis native-core dependencies). The script does not load credentials or `.env`
files itself and prints only counts, timing and safe native failures.

This proves native HTTP construction → DB-backed provider-shaped mock → raw custody → deterministic
strict snapshot normalization for the bounded selections. It does **not** run Kafka, MinIO,
PostgreSQL canonical persistence, onboarding activation, real provider authentication, live rate
limits, fault/restart recovery of deployed infrastructure, wider HR/recruiting surfaces, model
quality or production operation. The broader backbone proof is separately owned by
`ingestion-backbone-load-20261106.md`.

Main journey/current-position and reusable learnings are integrated by the backbone task owner.
No new architecture decision or explicit deferral was made, so this source-only gate does not
require separate decisions/TODO entries.
