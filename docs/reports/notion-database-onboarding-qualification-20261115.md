# Notion database onboarding and lifecycle checkpoint — 2026-11-15

Status: implementation and local deployment qualified; actual database successor scope awaits human
review and activation. This does not close Notion, all-source ingestion or cloud readiness. Think
and route release remain false. Employee serving and domain/Cloudflare remain human-deferred.

The new UI groups discovered tables by database and keeps standalone pages separate. A table covers
its rows, including future rows within reviewed bounds; future tables are not silently added. Blank
classification and overlapping page/table selections receive actionable feedback with retained
inputs. The bounded sample reports visited versus unvisited scope and seals its review before
approval. It does not certify every row merely because one sample passed.

## Requirement → affected paths → executed proof

| Requirement | Affected paths | Executed evidence and limit |
| --- | --- | --- |
| One reviewed mixed scope | Managed V2 configuration/authority, native issuance/current SQL036, activation and poll factories | Exact-role native page plus two-data-source publication, same-provider-revision correction from old page representation, future row, current read, structural identity and durable pre-Think handoff. Existing V1 contracts/keys remain readable; managed rows have an explicit namespaced key. |
| Usable database onboarding | Bounded discovery, database-name joins, grouped HTML, classification/overlap validation, immutable canary review, native approval | Actual native operator HTTP correction/restart, seven resources with a two-item sample, tamper fencing and separately reviewed successor recovery. No IDs or API-version entry is required. This is synthetic-provider/native proof until the human completes the deployed flow. |
| Removal and restoration | Governed page/table acquisition, typed status/parent observations, verified complete query, aggregate visibility owner and native current policy | Archive/trash200, resource403/404, query absence and actual parent move withdraw the old document without fabricated deletion. Permitted peers continue; fresh stable captures restore the same identities. Malformed identities/foreign query rows remain hard errors. Known-row scans use the existing reviewed row bound. |
| Durable recovery | Capture preparation/custody/resume, aggregate receipts, latest-generation loader and broker acknowledgement | Actual native faults after preparation and custody resume without provider refetch. Old generations are fenced without dropping malformed, unknown, future or foreign authority messages. Raw history and offsets are retained. |
| Transient outages recover | Shared HTTP exhaustion, Notion/Jira/Slack SDK wrappers, explicit supervisor classifier/backoff | Loopback plus real nonowner worker/supervisor proofs for all three sources. HTTP503/validated429 retry; Notion tick9.9 performs no early work before Retry-After10. Recovery reaches HEALTHY and canonical delivery. Auth, authority, malformed response, invalid retry header, size/budget and unknown outer errors remain terminal. No cause/message heuristic or allowance increase. Restart-after-recovery is covered; persistent retry deadlines across a crash during backoff are not newly certified. |
| Guided signed webhook setup | Operator UI, DB nonce, dedicated signing custody/projection, common production HTTP factory, audit envelope | Native authenticated setup, CSRF/generation rejection, mounted-key retry, explicit no-store reveal, provider-confirmation assertion, signed pin review, duplicate/restart and pause checks pass. Signals are audit-only; polling owns content. Row-page hints without trusted current-parent evidence are denied. Public/event-triggered canonical delivery is not claimed. |
| Least-privilege packaging | Optional default-off Helm bundle and local signing Role/token/private-state mounts | Scoped render and closed-bundle mutation controls pass. Actual local RBAC allows only named-signing-Secret PATCH and rejects OAuth/other-signing PATCH, Secret reads and creation. Actual source state is read-only, its setup subdirectory is private/writable, and API token mounts only in the main receiver. Optional setup remains disabled while public origin is deferred. |

## Deployed evidence before the database handoff

All eight collaboration workloads run the same verified v15 candidate. Its1199 source/script/
migration/release inputs match the built image. The running container configuration and rootfs match
that candidate. Docker reports an OCI index digest while Kubernetes reports its image-configuration
digest; these are distinct identities, not a direct digest-equality test.

- Candidate index: `sha256:f29ac02568bb5474a972b202b7f10954aa3f72b8dc29e94f4ed4d04dba37e181`.
- Running config: `sha256:2705fc17907f47a9abb3b9186c3282f0592b7a3127612b9764edc607937df70e`.
- A consistent PostgreSQL archive and restore listing were verified before forward036. Applied
  migrations230→231 preserve all prior checksums;5079 raw attempts across nine generation groups
  remain, with no count decrease. This is not a coordinated Kafka/S3 restore qualification.
- Notion aggregate was upgraded and ready before the new poll producer. Older aggregates ignore
  the new observation kinds and must not be rolled back into their queues without a reviewed
  recovery plan. No cursor, checkpoint or credential-version reset was used.
- After rollout, Jira2 retains four current ready heads and204 SHA-verified raw witnesses. Slack5
  retains two current ready heads, two SHA-verified witnesses and the recorded A3 marker. Its first
  observer used the old primary marker and returned waiting with no violations; selecting the
  already-recorded A3 marker produced the qualified result without a product change.
- Existing Notion4 remains HEALTHY with N1 currently readable, one eligible section,68 SHA-verified
  raw objects and one pending pre-Think route. Earlier forced real credential1→2 rotation is
  confirmed; this does not prove natural expiry or live revocation.

An initial rollout observer returned an unlocalized assertion before a finite follow-up passed all
checks. A separate image inspection incorrectly treated a configuration blob as a manifest and
failed with KeyError; checking its actual structure established matching configuration/rootfs.
Neither diagnostic failure was repaired by changing the product or resetting runtime state.

## Credential incident

A proof-preparation text read exposed three local DB-role passwords in tool output. All three were
rotated in PostgreSQL, protected host DSNs, the private role manifest and Kubernetes Secrets,
preserving transports and privileges. Each new login succeeds and each old password is rejected;
the affected workloads restarted ready. Provider credentials, source scopes and onboarding were
unchanged. Temporary plaintext rotation progress was removed after the finite receipt. Credential
files must be parsed in-process and emit only allowlisted metadata, never text-range dumps.

## Replacement, preservation and remaining work

Added explicit managed resource/adaptation contracts, forward036, source-attested status/actual
parent metadata handling, guided optional webhook custody and narrowly typed unavailable errors.
Modified active issuance, SDK, worker, selection/review and native current-read consumers. Retired
lossy transport wrapping in the known affected Notion/Jira/Slack paths. No new canonical owner,
queue, DB grant or employee model was introduced. Historical migrations, raw bytes, failed receipts,
credential versions, offsets and supported V1 readers remain. Unrelated legacy Jira urllib transport
and unconfigured Miro are preserved. Old V1 compatibility belongs to ingestion/root until supported
callers migrate with native replay parity; immutable evidence is never a cleanup target.

The next live gate is reviewed Task List table selection and activation, followed by an actual row
update/new row through complete capture, canonical/current read and pre-Think handoff. Live provider
revoke/reconnect and post-successor restart/fencing remain unqualified. Row-only webhook parent
witness/event-triggered reconciliation and public delivery are not certified by audit custody.
Cloud admin authentication, managed secrets/workload identity, security, restore, representative
load and release review remain shared work. Public domain setup and employee serving remain deferred.

See the [finite checkpoint](artifacts/notion-database-native-deployment-checkpoint-20261115.json),
[updated source matrix](artifacts/design-partner-source-readiness-20261115-prethink-v12.json) and
[earlier one-page live proof](notion-managed-connected-qualification-20261115.md).
