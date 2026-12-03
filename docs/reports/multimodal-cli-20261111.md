# CLI media correction — 2026-11-11

User requirement: media inference uses the existing authenticated Codex CLI. The API adapter
introduced in `3b815cb1` violated the established CLI preference and is removed, including its
key loader, direct HTTP requests and API-shaped test transports. Its historical commit/report
and proof remain evidence; there is no runtime fallback or compatibility alias to that adapter.

The replacement uses the same `CodexCliConfig` executable/model/effort and existing CLI login.
The bundled executable is `0.167.0-alpha.3.2`, already logged in through ChatGPT. The ordinary
`exec` command exposes images; the installed app-server's generated `UserInput` schema also
exposes `localAudio`. Media therefore uses a bounded app-server stdio turn, without a separate
credential or direct HTTP client. Current company authors continue using their existing exec
transport. This is a deliberate file-input interface difference, not a second semantic engine.

Original recordings/images become typed local inputs. PDFs are rendered locally into ordered
page images with pixel/page bounds, preserving the exact original and per-page citation mapping.
No speech model download, external transcription service or separate reviewer is introduced.
CLI schema support is a capability claim only; actual speech fidelity still needs the live probe.

## Requirement, affected paths and acceptance

- Added: `providers/codex_media.py` for bounded CLI protocol/usage/cleanup and
  `app/media_reading.py` for captured-byte preparation and typed interpretation.
- Modified: the existing media probe, scoped qualifier and focused tests. Public provider and
  connector exports are additive. `pypdfium2` is pinned in the existing optional media extra.
- Removed: `connectors/openai_media.py`, its `OPENAI_API_KEY` admission requirement and every
  active producer/consumer import. Direct HTTP tests are replaced with CLI request/protocol
  checks; format/byte/meaning-provenance/correction/authority/replay assertions remain covered.
- Preserved: media/document contracts, raw custody, original bytes, native writer/entitlements,
  schema history, existing company authors, old reports/receipts, allowances and pauses.
- Unchanged: SQL/migrations, production composition roots, upload/worker/Slack/frontend paths.
  No temporary compatibility or dual-write path requires later cleanup.

Acceptance traverses actual typed local-file requests, a real stdio child with a synthetic
server, native interpretation and PostgreSQL document publication, correction after rollback,
access withdrawal/restoration and cold replay. Protocol failures do not retry. Source-bound
checks continue to precede live dispatch. The synthetic server is not a real model.

## Preservation

Executable AST checks compare the connector/provider packages to exact `3b815cb1`: only the
media import/exports are added. All preexisting imports, statements and exports are unchanged.
No existing witness-file hash binds these two packages, so no preservation manifest refresh was
needed. Earlier ingestion contract/export preservation and every substantive unrelated assertion
remain intact. This mapping is not a claim to have rerun unrelated Learning scenarios.

## Model authority and scope

The user already approved the six-contact synthetic reading probe and then explicitly selected
CLI. That approval remains bounded to six CLI media turns, ten minutes, at most 60 audio seconds,
two images, four PDF pages and a 100k reported-input-token threshold. No earlier allowance is
reopened. The original six source files stay unchanged, expected answers stay outside model
inputs, and every model contact requires the fresh passing source-bound gate. No State/Learning,
employee, customer-source or deployment operation is part of this probe.

Actual API-key access is no longer an admission dependency for this feature.

## Executed proof and remaining limit

The [initial CLI native gate](artifacts/media-cli-20261111/native-proof.json) passed before the
authorized run. Its first recording turn stopped after the CLI acknowledged the submitted
`userMessage`: the consumer incorrectly treated that normal lifecycle item as an action. The
same receipt showed that an empty MCP table merges with global settings, so unrelated MCPs
started. No usable reading was returned. This is a transport/protocol failure, not an observed
speech recognition or company-meaning result.

The fix admits ordinary input/plan/compaction lifecycle items while retaining action rejection.
It explicitly disables configured integration/plugin names instead of copying or changing their
credentials/settings, and rejects unexpected integration startup. Fake stdio servers now emit
the observed input acknowledgement; nested TOML overrides and leaked-integration denial are
executable regressions. The native writer loop uses the real stdio client against that synthetic
server, then completes correction, rollback, entitlement withdrawal/restoration and cold replay.

The [final source-bound gate](artifacts/media-cli-20261111/native-proof.cli-fix.json) passes all six
checks, including 42 focused cases. A [real CLI session preflight](artifacts/media-cli-20261111/session-preflight.json)
then passes with the expected model, read-only sandbox, `never` approval and zero active integrations.
It sends initialize/initialized/thread-start only: **zero model turns**, not a media-reading result.
The local [preflight script](artifacts/media-cli-20261111/session-preflight.py) preserves that procedure.

The [failed-turn summary](artifacts/media-cli-20261111/failed-attempt.json) records one initiated
CLI turn, 3.50 seconds and unreported token usage. Unreported is not zero. Its allowance is closed,
five unused contacts are retired, and no further model turn was started. The original failed
bundle, originals, full native requests/events and closed ledger remain unchanged under
`.fyralis-local/media-cli-20261111/live-01/`. No old allowance or pause was reopened.

Actual audio/image/PDF reading quality therefore remains unqualified after the native repair.
A fresh explicitly authorized bounded probe is needed to complete the source-fidelity gate;
the full upload/inquiry/Slack/UI feature remains downstream of that gate. No phone/browser,
company understanding or production-readiness result is claimed.

Current, journey, decisions and learnings record this correction. TODO is unchanged because no
work was explicitly human-deferred. No SQL migration, retained database, deployment or Git
publication occurred.
