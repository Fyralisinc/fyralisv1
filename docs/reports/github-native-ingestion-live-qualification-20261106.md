# GitHub native-ingestion live qualification — 2026-11-06

## Result

The read-only GitHub App credential was valid and exposed exactly one active installation with
`repository_selection=all`. Native App bootstrap discovered 13 accessible repositories without
per-repository input. Their sorted provider-ID inventory has SHA-256
`9c7cfe32f63daf9d9e0929a8484ca4948b58bbfd515cf52048edc2906114849a`.

The final isolated durable run sealed 220 governed raw captures in the existing
MinIO/Kafka/PostgreSQL stack and delivered 881 normalization outputs. All 208 empty pages completed
as exact controls, 673 semantic deliveries reached `EVIDENCE_STORED_PENDING_GROUNDING`, and zero
deliveries were quarantined. The database contains 351 canonical Evidence items with 351
source-item identities for the final tenant/source. The run invoked no GitHub write operation,
model, Think path, or production activation.

The protected content-safe receipt is
`/home/prajwal-adhikari/.fyralis/native-ingestion-testing/github-native-live-qualification-20261106-v4.json`
and is mode `0600`; its SHA-256 is
`297ac051458de0a5d53d5330357508ff372047213b042cc4af49c02e90a4a9af`. Earlier failed-run
custody and receipts remain preserved separately: one attempt
exposed Kafka's default maximum-poll liveness limit, and a later attempt proved that 208 valid empty
pages needed a closed GitHub control plus shared coordinator admission. The final run used a fresh
tenant/source and fresh consumer positions, so neither failure contaminated its success balance.

## Requirement -> affected paths -> executed proof -> remaining gap

| Requirement | Affected paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Auto-discover all App authority | App JWT installation inventory, all-repository token exchange, installation repository pagination, frozen GitHub authority | One App-visible installation; read-only Contents/Issues/Metadata/Pull requests; 13 repositories; exact inventory digest above | Multi-installation Apps fail closed and require separate source-instance composition rather than silent collapsing |
| Preserve selected-installation behavior | Existing selected token request/response validation and repository allowlist discovery | Focused authentication/acquisition tests pass for both selected and all modes | None in the source-local contract |
| Exact authority during acquisition | Persistent installation row, typed GitHub authority row, current-authority reload, repository inventory drift check | Every provider read used generation 1 and the frozen 13-repository authority; `all` discovery rejects added or missing repositories | A later provider inventory change requires a new authority generation; not silently absorbed |
| Raw custody and durable delivery | Governed acquisition worker, MinIO raw object store, Kafka raw topic, PostgreSQL capture attempts | 220 completed captures and 220 normalization deliveries on the existing persistent stack | Historical migration-manifest drift in the shared database was preserved; only required relations were preflighted |
| Deterministic normalization | GitHub V3 normalizer and normalized/control Kafka topics | 881 outputs; 208 exact empty-page controls; direct credential-free replay of all 219 captures from the first complete attempt produced no parse rejection | The first attempt exposed Kafka max-poll liveness; the runner now sets and tests a one-hour bounded poll interval |
| Canonical Evidence | GitHub capability, Evidence coordinator, Evidence ledger and source-item mapping | 208 `CONTROL_COMPLETE`; 673 `EVIDENCE_STORED_PENDING_GROUNDING`; zero quarantine; 351 Evidence rows and 351 source-item rows | Grounding and downstream Think were deliberately not run |

## Fix lifecycle

- Added: App-level all-repositories bootstrap, explicit repository-selection authority, exact
  all-inventory drift check, empty-page control, guarded persistent live runner and focused tests.
- Modified: GitHub token minting, repository discovery, governed normalization and GitHub exports.
- Superseded: the selected-only token/authority assumption and empty-page no-outcome behavior.
- Retired or deleted: nothing; failed durable runs and raw custody remain evidence.
- Preserved: selected-repository mode, read-only permissions, current-authority fencing, native
  normalization, the sole canonical writer, historical migrations, model/Think disablement and all
  production gates.
- Cleanup completed: the shared coordinator admits only the exact four-field GitHub empty-page
  control, with malformed and extra-field controls rejected. The isolated rerun passed with zero
  quarantine outcomes. No temporary compatibility path or feature flag remains.

## Verification commands

The source-local tests cover all-repository bootstrap/token bytes, exact inventory drift rejection,
selected-mode preservation and empty-page control emission. Ruff and strict typing cover the changed
GitHub source files and runner. Application-wide tests were not broadened beyond affected GitHub
paths. PostgreSQL-backed unit fixtures were not run against the persistent shared volume because
they create disposable databases; the live runner instead exercised the existing persistent
services directly.
