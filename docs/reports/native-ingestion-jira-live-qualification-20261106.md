# Jira native live qualification — 2026-11-06

Branch: `codex/native-ingestion-live-testing`. This is one credentialed Jira Cloud
qualification against the existing persistent local PostgreSQL/Kafka/MinIO stack. It is not a
production deployment, sustained-runtime, complete lifecycle, or model-quality claim. No Think or
model run occurred.

## Requirement and affected paths

Requirement: automatically discover every Project visible to the supplied Jira credential, verify
the credential identity, capture Jira issues and unrestricted comments through native REST, seal
exact raw responses before checkpoint advancement, deliver through Kafka, normalize under durable
typed authority, and append canonical Evidence through the sole shared writer.

Affected producers/consumers and treatment:

| Boundary | Path | Treatment |
| --- | --- | --- |
| Credential/discovery | `connectors/jira/discovery.py` | Reused; all returned Project IDs become the authority without per-Project selection |
| Live native acquisition | `connectors/jira/types.py`, `governed.py` | Admit only an exact validated Jira Cloud origin; require and re-check the discovered account ID before Project reads |
| Raw custody/delivery | existing S3 V3 custody, Kafka raw topic, PostgreSQL acquisition state | Reused unchanged; object → broker receipt → checkpoint ordering remains authoritative |
| Normalization | `connectors/jira/normalizer.py` | Admit only observed official Jira transport metadata omitted from frozen fixtures; unknown fields remain rejected |
| Canonical adaptation | `ingestion/jira.py` | Accept the Jira normalizer's already-declared Ticket and Message Evidence kinds; Event/Document remain rejected |
| Composition/proof | `scripts/run_jira_native_live_qualification.py` | Add one guarded source-local runner using current authority, normalizer and sole Evidence coordinator |

The original violations were executable, not hypothetical. The governed client rejected every
non-loopback provider origin. After that was corrected, the live response showed documented Jira
metadata absent from the provider-free fixture. The first complete delivery then proved a separate
contract mismatch: the normalizer emitted comments as Message snapshots while the Jira adapter
accepted Ticket snapshots only, quarantining all comments.

## Lifecycle accounting

- Added: one source-namespaced live runner, focused live-shape/account tests, this report and one
  protected content-safe receipt outside Git.
- Modified: Jira source configuration, account verification, source normalizer and Jira canonical
  adapter only.
- Superseded: loopback-only governed execution, fixture-exact rejection of observed Jira transport
  metadata, and ticket-only Jira snapshot admission.
- Retired/deleted: nothing. No migration, historical receipt, failed capture or provider-free
  fixture was removed.
- Preserved: native discovery, authorization fences, S3/Kafka/PostgreSQL custody, V2 replay,
  lifecycle controls, source descriptor semantics, sole Evidence writer, raw bodies and both failed
  live attempts.
- No change: schemas, migrations, dependencies, deployment configuration, MCP/Search, models,
  Think, grounding, publication or production activation.

## Executed live proof

The successful run used a fresh tenant identity and a Kafka consumer positioned at the current end
before publication, preventing older topic records from entering the balance. The credential
automatically exposed **1 Project**. This is the complete visible set for this credential at capture
time; it is not a Jira-site completeness claim.

Content-safe balance:

| Stage | Count |
| --- | ---: |
| Discovered visible Projects | 1 |
| Raw Project issue pages | 1 |
| Raw issue-comment pages | 24 |
| Complete PostgreSQL capture attempts | 25 |
| Unique MinIO raw objects | 25 |
| Total raw bytes under custody | 600,291 |
| Normalization deliveries | 25 |
| Normalized publications | 144 |
| Durable Evidence outcomes | 144 |
| Canonical Ticket Evidence | 24 |
| Canonical Message Evidence | 120 |
| Quarantined successful-run records | 0 |
| Canonical source items | 144 |

The protected receipt is
`/home/prajwal-adhikari/.fyralis/native-ingestion-testing/jira-native-live-receipt-v3.json`, mode
`0600`, 795 bytes, SHA-256
`983398ad57cd092f8d4aa8c87ca1f98b3a6e0a3cd00846edc98c6b4456158481`. It contains counts and
digests only: no credential, provider body, Project ID, issue key, comment body or account ID.

Two failed attempts remain preserved as useful evidence. The first stopped at a historical migration
manifest mismatch before acquisition state changed; the persistent database was not rewritten. The
second retained 25 raw captures, 24 Ticket Evidence rows and 120 quarantined Message snapshots,
which exposed the adapter mismatch. Neither failed attempt was deleted or represented as success.

## Requirement → proof → remaining gap

| Requirement | Executed proof | Remaining gap |
| --- | --- | --- |
| Credential and native discovery | Live `/myself` plus exhaustive Project search; governed reads repeat the discovered account-ID check | Enterprise OAuth/service-account authority and production secret delivery are not qualified |
| Automatic full visible scope | Every Project returned by discovery was registered; no per-object selection argument exists | One Project was visible, so multi-Project live pagination was not exercised |
| Exact raw custody before checkpoint | 25/25 complete attempts, 25 unique MinIO objects, confirmed Kafka receipts and advanced durable cursors | Sustained polling, provider rate-limit behavior and deployed restart are not requalified here |
| Deterministic normalization | 25 deliveries produced 144 publications; observed optional metadata is covered and unknown metadata remains rejected | Richer ADF node families not present in this tenant remain unqualified |
| Durable canonical delivery | 144/144 `EVIDENCE_STORED_PENDING_GROUNDING`, 144 source items, zero successful-run quarantine | Native changelog pages remain raw-only and have no approved canonical revision/event mapping |
| Safety boundaries | Account mismatch stops before Project reads/cursor advance; Event remains unsupported; older Kafka records are excluded | Live permission narrowing, move/delete and revocation behavior were not mutated in this run |

This closes the assigned current-snapshot issue/comment raw-to-Evidence path for the visible live
scope. It does not close Jira historical revision reconstruction, provider-authoritative deletion,
continuous lifecycle convergence, production reliability, grounding, publication, Think or model
quality.
