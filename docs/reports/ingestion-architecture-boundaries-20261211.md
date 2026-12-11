# Ingestion architecture repair for PR 30

The owner authorizes repair of the 78 unbaselined findings at PR 30 head `c9131f39`, including
SAP's dependency direction, without changing source behavior, existing tests or held runtimes.
Canonical base remains `codex/fyralisv1-consolidated@1ce464ad`.

## Requirement and retained ownership

The baseline architecture command fails with 78 findings: 73 private imports and five forbidden
SAP-to-connector dependency edges (some imports trigger both rules). After repair it passes with
zero unbaselined findings. The seven older baselined findings are unchanged: GitHub runtime (3),
GitHub scheduler (1), code-index composition (1), workflow Learning (1), Telegram transport (1).
Neither `architecture/dependencies.json` nor `dependency_violations.json` changes.

SAP's normalized authority, source identity, compartments, resource vocabulary and grounding
policy remain in `ingestion/sap_b1.py`. The resource Literal moves there byte-for-byte in meaning;
the existing connector type export retains the identical alias. Provider config validation,
V1/V2/V3 registration, extraction/projected decoding and snapshot semantics now have one owner,
`connectors/sap_b1/evidence.py`. Every moved function and class retains its complete original AST.

The app SAP capability supplies the exact adapter through the small typed SAP port. The shared
`IngestionCoordinator` still owns normalized parsing/version admission, independent command
rederivation, canonical append, fault/transaction boundaries, grounding work and durable recovery.
Its other source branches and all handoff/recovery method bodies remain unchanged. A correctly
versioned SAP delivery without composed decoding refuses before Evidence or delivery writes;
explicitly composing the native adapter accepts the same bytes and reconstructed composition
replays the same receipt.

## Affected paths and lifecycle

- Added: connector-owned SAP snapshot adapter module, typed ingestion adapter port, independent
  cold-import/dependency regression, native missing-wiring/correction/replay regression, reviewed
  API snapshot additions, plan and this report.
- Modified: SAP normalization and app authority, capability, grounding, attachments, cutover,
  projection upgrade, sync, onboarding, runtime/source composition; synthetic ERP normalization,
  authority and capability; shared Evidence worker import contracts; WhatsApp question/staff
  rendering, media exception and outcome record-contract imports. These use deliberate public
  component APIs. Existing gateway public prefixes and approved native bridges are preserved.
- Superseded/retired now: ingestion-owned provider decoding/config-bound authority implementations
  and their private cross-component imports. All current Python consumers, tests and local demo
  now use the retained lower contracts or the new connector owner. No compatibility shim,
  alternate writer, dual decoder, new generic registry or deferred compatibility cleanup.
- Preserved: every original test/fixture/helper/decorator/parameter/assertion and top-level test
  input, with import-owner changes and two explicitly reviewed historical upgrade fixtures
  retaining all original assertions, all 111 preservation obligations and incoming
  evidence,
  existing public exports, all 1,074 prior public contract schemas, all original SQL/migrations,
  deployment settings, source states, offsets, raw objects, historical receipts and proof bundles.
  Eleven existing contracts become public; four SAP authority validation/serialization schemas
  remain exactly equal to the pre-refactor code, including config-bound subclasses.
- No changes: schemas/migrations, runtime policy/configuration, credentials, limits, CI workflow
  permissions, frontend implementation or external installations. Original source worktree stays
  intact. Think and route release remain disabled; worker limit stays at 2 CPU/2 GiB. No source resume,
  provider/model call, inference, paid call, deployment or readiness/pilot restart.

The compact [preservation review](artifacts/ingestion-architecture-boundaries-20261211/preservation.json)
compares all affected code/test bodies and the reviewed input-pin updates. It retains every original
assertion, target, fixture identity and guarantee; no blanket fingerprint regeneration. Historic
SAP reports and installed-package pins remain historic evidence. Current plan owner tables point
to the new adapter and retained normalized contracts.

## Executed proof and limits

The [compact validation receipt](artifacts/ingestion-architecture-boundaries-20261211/validation.json)
records the executed boundaries; full logs, failed attempts and JUnit receipts remain privately at
`/home/sarthak/fyralis-live-qualification/architecture-boundaries-20261211`.

| Requirement | Affected paths and executed proof | Result / remaining gap |
| --- | --- | --- |
| Correct dependency direction | Architecture scanner, independent cold imports, strict SAP/synthetic boundary checks | 78 findings resolved; zero new violations; seven old baseline entries unchanged |
| Preserve contracts and implementation | Complete moved-body AST review, public export inventory, schema snapshots and four SAP authority validation/serialization comparisons | All original bodies/assertions, 1,074 public schemas and 111 obligations retained; 11 existing models newly public |
| Versioned source semantics and canonical recovery | V1/alternate/V2/V3 normalization/replay, native authority/grounding/resource access/attachments, shared coordinator transaction/restart and actual source-role composition | 198 current native targets accounted for across executed receipts and explicitly corrected fixture reruns; zero uncovered targets |
| Keep correction and upgrade paths usable | `make test-gateway-source-sap`, including uncomposed-adapter correction/replay and both original historical upgrade functions | 33 passed; source method selection, native slots, exact bytes, cutover/correction, grounding/app reads and cleanup retained |
| Keep changed consumers usable | SAP/synthetic adapters, shared worker imports, WhatsApp staff messages/outcomes/media | 278 Python checks passed; compiled DI helper and unavailable Node edge fixture remain explicit gaps below |
| Preserve installability | Existing installed-product wheel/package command outside checkout | Passed; runtime source unchanged since this receipt |
| Preserve existing operational state | Exact PostgreSQL catalog comparison, fixture OID/client-safe retirement, unchanged deployment/migration/config paths | Original four database and 16 role identities restored; zero owned test databases remain; onboarding PostgreSQL remains stopped |

The 198-target inventory reuses successful native receipts and runs only missing or corrected
paths. The earlier historical-tail, public factory-fixture and cross-component security-prefix
failures remain recorded; they are not labeled passing runs. Imported historical test functions
in the named source gate are verified to be the exact original functions, with the same database
fixture. No assertion, original target or original SQL is removed to obtain a pass.

`make consolidation-check` passes before the current source gate, with all 111 obligations and
53 reviewed witness-input pin updates. No complete Learning/model, external S3-stack, unrelated
frontend suite, performance or production campaign is run by this repair. Prior foundation and
canonical reports remain evidence for their separately executed scopes, not new qualification.

The initial component cohort executes 266 passes, one compiled-helper skip and one unavailable
WhatsApp edge-fixture failure before stopping. Its 12 remaining Python checks subsequently pass.
The edge-specific test first exposes a DSN lacking a password field; supplying the existing trusted
local server's fabricated fixture password reaches the actual missing compiled Node artifact.
No runtime or test assertion is changed to bypass it. The optional compiled DI helper is skipped
because `FYRALIS_DI_TEST_DOTNET` is not configured. These remain explicit proof gaps, not passes.

Cold-ingestion import against the unmodified prior source reproduces the real connector/ingestion
cycle. The candidate's three independent import orders pass. An attempted eager public export of
an approved app bridge also exposes a cold-import cycle during development; retain that explicit
native bridge at its original owner and require executable cold imports instead of broad exports.

The native continuation also detects a test fixture still patching private transport factories.
Update only its import owner to the actual public factories consumed by SAP composition; all
factory fakes, callback/cleanup assertions, authority checks and inputs remain identical. Existing
private patches for the unchanged local demo retain their own actual owner. No transport factory
or runtime behavior is replaced to accommodate the test. The failed receipt remains evidence.

The historical resource-audit upgrade fixture had assumed 064 was the final connector migration.
Pin its exact historical prefix, retain both original prefix/count assertions and every event,
reapply and constraint check, then apply all current migrations and compare the complete ledger.
The original failure and successful correction are retained separately; no migration is edited.
The synthetic ERP guard fixture also combined a historical connector prefix with newer security
032, which requires later WhatsApp tables. Reuse the already established SAP guard witness's
security boundary, retain every OID/INVOKER/body/idempotence assertion, then apply the full current
bundle and verify its ledger and retained ERP block. Both historical witnesses now run from
`make test-gateway-source-sap` through their original test functions; original targets remain.

Scoped lint adds zero findings relative to 97 inherited findings in the same files. Strict typing
checks 26 affected source files and retains only the reproduced existing optional-tuple error in
`app/whatsapp_questions.py` (unchanged function body). Those unrelated debts are not repaired by
this architecture task. Do not interpret provider-free/native synthetic proof as actual SAP,
SQL Server/HANA/Windows SDK, live-model, production, scale or latency qualification.
