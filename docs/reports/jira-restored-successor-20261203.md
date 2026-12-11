# Jira restored-grant successor qualification — December 3

## Requirement and current paths

A restored rotating-grant backup must reject stale credentials without reusing the old provider
refresh grant. Explicit reviewed replacement authorization must complete, remain usable after a
store/service restart and preserve refresh-retry ownership. The prior test proved old-generation
denial and generation-2 begin only; it did not qualify the intended corrected interaction.

This slice strengthens that proof without changing application behavior. Affected paths:

| Boundary | Existing owner exercised |
| --- | --- |
| Enrollment / issuance | Authenticated deployment enrollment, generation-bound OAuth begin and PKCE state |
| Offline restore | Real `jira_byoc_service` maintenance entrypoint and `JiraByocBroker.fence_restored_state` |
| Decoding / authorized reads | Native HTTP client, strict access-only lease decoder, generation/enrollment/site checks |
| Staging / publication | Fake provider exchange through actual local callback/handoff/redeem; encrypted SQLite commit before response |
| Refresh ownership | Revision-bound native token route and cached prior-revision retry |
| Durable recovery | Reopened encrypted store, fresh local server/client and stale-generation denial after replacement |
| Downstream boundary | Source-connection PostgreSQL/credential projection, canonical ingestion and pre-Think serving are not exercised here |

Standalone service wiring already exposes an operator-only offline `--fence-restored-state` mode.
The documented operational order is stop/quiesce, restore the database with its corresponding key,
run maintenance, then start normally and perform reviewed successor authorization. The flag is
not a supervised startup option. No automatic rollback detection or source reconnection is added.

## Changes, preservation and lifecycle

Extend only `test_cold_enrollment_reassignment_and_backup_restore_are_fenced` in the existing
native HTTP test module. Preserve the enrollment-reassignment denial, old-generation core denial,
repeated fencing/generation acceptance and no-refresh assertions. Add real fresh-process CLI
maintenance, original-request feedback, actual native successor completion/refresh and cold
HTTP/store recovery. The existing current `test-ingestion-http-admission` target still names this
module; the narrow node is executed directly rather than rerunning unrelated listeners.

Add no runtime code, schema/migration, configuration, source generation, credential, image, resource,
feature flag, service or compatibility path. No implementation/contract is superseded or retired;
only the earlier denial-only qualification limit is superseded for this broker path. Preserve all
historical receipts and their former narrower claims. No new architectural decision or reusable
engineering lesson is required, so `decisions.md` and `learnings.md` remain unchanged.

The original and copied encrypted SQLite stores are generated synthetic fixtures, not company
backups. The copy is isolated so fencing/replacement cannot change the original. Files are copied
while the controlled fixture has no in-flight requests/transactions; this is not proof of live
backup consistency under concurrency. CLI and local servers use only these files and fake secrets.
After all requests, joined server threads and test-store operations complete, preserve compact
logical/ciphertext/source receipts, then retire both owned stores and their key/config fixtures.
No original company database or managed key is read, copied, changed or retired.

## Executed proof

Command:
`.venv/bin/pytest -q tests/app/test_jira_byoc_http.py::test_cold_enrollment_reassignment_and_backup_restore_are_fenced`

**One scoped case passes, zero skips.** It proves:

- The real maintenance CLI runs twice in fresh Python processes against the synthetic restored
  encrypted store. Socket connect/connect_ex/bind are blocked: no provider contact or HTTP
  listener can be part of successful maintenance. Two further core retries retain generation 2.
- Generation-1 token/authorization requests receive native fresh-authorization feedback without
  fake provider exchange/refresh. Original enrollment-change and stale-generation denials remain.
- Explicit generation-2 authorization completes through local HTTP begin, callback, PKCE handoff
  and redeem, with a distinct grant ID and access-only lease. Native site access and refresh work;
  the new grant reaches revision 2.
- After shutting down that server and reopening the encrypted store behind a new server/client,
  replaying the earlier revision returns the exact current lease, site access succeeds and old
  generation-1 credentials still reject. Fake provider totals remain exactly two exchanges
  (original + successor) and one rotation, including the cold retry. No actual provider/model call.
- Persisted original head remains 1; the restored head is 2 with original/new grant revisions
  `(1,1)` and `(2,2)`. Stored files contain neither the synthetic private refresh marker nor
  plaintext access-token marker. Fixture/key/config retirement and final absence pass.

Scoped Ruff lint/format and whitespace checks pass. No other application/provider/PostgreSQL/
Kafka/browser suite is rerun: production code and other test setups are unchanged. This is
provider-free native CLI/HTTP/SQLite evidence, not live Atlassian consent, revocation or refresh
qualification. The fake provider is used for the positive HTTP interaction; the real provider
adapter is only constructed during the network-blocked maintenance entrypoint.

Private compact custody:
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201/jira-restored-successor-20261203`.
`proof-and-retirement-before.json` binds test/production source hashes, command/result, synthetic
logical summaries/ciphertext hashes, source/target identities and ownership. `retirement-after.json`
confirms both owned stores and all fake key/config files absent, no retained owned copy and
8,073,515,008 free bytes. Real tokens, keys and tenant bodies are not printed/committed.

## Current indexing and remaining limits

At 15:15:42 UTC target cache is **48,590/85,181**, missing 36,591, zero published vectors. Global
cache 95,354 is not target coverage. At 15:15:31 the pinned managed worker is Ready with zero
OOM/restarts observed, unchanged 2 CPU/2 GiB, unchanged source flags and all 56 explicit Think/
release flags false. No deployment or worker action.

Requirement → broker issuance/maintenance/HTTP/refresh/encrypted recovery paths → original denial,
explicit corrected completion and cold replay is qualified for this synthetic broker profile.
It does not protect an operator who serves an unfenced stale backup, revoke already copied bearer
tokens at Atlassian, or prove provider-side recovery. Real reconnection remains separately
authorized. Coordinated PostgreSQL/S3/Kafka/key/credential restore and fresh source projection,
other connectors, representative workload/history/retention and measured RPO/RTO remain open.
Full GitHub publication/input-vector/current-read/managed restart and production qualification
remain open. Think/release stay disabled; no paid calls or allowance changes.
