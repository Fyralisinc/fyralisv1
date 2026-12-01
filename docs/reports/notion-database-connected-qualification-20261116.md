# Notion connected table qualification — 2026-11-16

Status: the reviewed Task List table reaches current canonical pre-Think delivery, survives an
aggregate restart with unchanged identities/counts, and delivers the separate post-backfill N4 edit
as one new revision of the same existing row. This does not close full Notion, all-source or cloud readiness. Think and route release
remain false; employee serving and domain/Cloudflare remain deferred.

## Operating scope

The human authorized the existing customer-owned application, selected one table through the
grouped UI, explicitly classified it company-wide, ran the bounded canary, reviewed and activated
successor generation6. No individual task page is separately selected. Table membership includes
rows added after scope approval; new tables are not silently included. Discovery is an indexed
shared-resource search, not proof of complete workspace inventory. Company-wide classification is
Fyralis audience metadata, not a blanket provider grant or proof of employee access.

The implementation verifies bot/workspace identity and selected-resource access. This run does not
independently prove the human's workspace-wide administrator role, enterprise APIs or general app
distribution approval. Existing app credentials were provisioned through protected deployment
configuration; customer self-service app creation/credential bootstrap was not qualified here.

## Requirement → affected paths → executed proof

| Requirement | Affected paths | Executed evidence |
| --- | --- | --- |
| Actual table acquisition uses the production endpoint | Data-source governed configuration, managed page/table router, activation factory and deployed poll | Activation initially produced two seeds/raw0 and poll restarts: the table config still accepted only loopback while the page sibling allowed production. The exact `https://api.notion.com` allowlist now matches both families, retaining remote/userinfo/path/query/fragment/explicit-port rejection.47 focused construction/factory checks pass. Poll-only v16 uses the same approved artifacts, credentials and checkpoints. |
| Consumer delivery waits for durable producer state | Source-private command/receipt validation, visibility observer, managed aggregate's held delivery and acknowledgement | Kafka may deliver after publish but before the producer records custody/advances. Valid PREPARED captures now wait without acknowledgement or another poll; positive publication waits for COMPLETE. Verified recorded negative points/fenced historical captures can be acknowledged without canonical publication. Unknown/mismatched/foreign contexts remain hard errors. Four native interleave/fencing cases and15 focused components pass. Aggregate-only v17 fixes the observed restart loop. |
| Full captured window is actually normalizable | Exact native managed authority, approved pair, completed acquisition window, raw objects, property preparation and document adapter/normalizer | An independent read-only diagnosis verifies32 complete captures/SHA checks and prepares10 complete positive rows into13 normalized sections. No additional schema/adapter failure is found in this actual window; no ledger publication is performed by the diagnostic. Its first final guard had an observer-only KeyError; corrected guard and failed receipt/trace are retained. |
| Canonical and structural pre-Think delivery | Actual aggregate, document ledger/normalizer, ObjectRegistry binding, native service reads and document/Evidence outboxes | Ten current row documents and13 sections are readable consistently through manifest/single/bulk/visible-ID surfaces, with13 exact DOCUMENT binding sections and13 current pending pre-Think routes. N1, N2 and N3 are current. The historical one-page manifest is retained but denied. |
| New row after approval stays within table scope | Live-lane query and dynamic resource registration under unchanged generation6 | N3 was created after canary/activation and entered raw/canonical delivery without another resource selection. N2 also arrived after activation. Both were captured during the repaired initial backfill; this is not independent proof of a post-backfill revision. N4 is requested for that final distinction. |
| Managed restart/checkpoint continuity does not duplicate canonical state | Kubernetes v17 aggregate restart, existing Kafka group, immutable document/section/revision and route identities | Before/after metadata identity hashes and counts agree:10 current heads,13 sections,11 historical revisions and14 total route rows. Post-restart Kafka reaches offset219/end219/lag0 with an active member. N1/N2/N3 remain readable. Raw captures progress99→150; all99 before and a bounded100-object sample afterward pass SHA checks. Do not claim all150 were checked by the latter sample. |

## Deployment and preservation

Poll runs immutable v16 (`sha256:53b2dc3cff5af355f6ff916705c5a0b5d664d7c8d6300c0bdc78e158064184c3`);
aggregate runs v17 (`sha256:5dfcc361e06f2634d6f009612f6be3dcabd3bf6fddcc2cb52b9c5b6ea64ee8e1`).
Each image matches1199 captured source/script/migration/release inputs. The other six roles remain
v15 deliberately: neither correction changes their runtime paths, raw wire format or configuration.
Onboarding was not restarted during this repair, preserving the human session and consent.

Added a narrowly typed pending-custody state/reader and one retained delivery. Modified the table
origin validator and managed observer/fenced-delivery/commit wiring. Superseded the false missing-
custody error for a verified in-progress capture and the extra-poll behavior while it is pending.
Preserve COMPLETE-only canonical family getters, all mismatch/authority guards, historical V1
readers/migrations, raw objects, failed receipts, Kafka offsets and credential versions. There is no
new table, migration, DB grant, queue, request allowance, model call or provider permission.

Ingestion/root owns image alignment at final verified release after live handoffs finish. This
intentional patch-level image split introduces no alternate canonical owner or raw contract. Do not
roll an old consumer back into queues containing observation kinds it ignores. No raw/cursor/offset
reset was used to recover either failure.

## Remaining gates

- N4 post-backfill update is now qualified; retain this bounded scope rather than generalizing to unsupported content.
- Ordinary-body crash before durable receipt, historical PREPARED without receipt, and logical
  capture replay at different Kafka offsets are not newly certified. Historical PREPARED without
  receipt remains pending and is active internal recovery work.
- Known unsupported blocks/columns can block documents; row attachment acquisition and actionable
  resource-specific coverage/correction remain internal work. See the
  [content audit](notion-content-coverage-audit-20261115.md). A partial canary is not full compatibility.
- Signed webhook audit is not a current row-parent witness or event-triggered canonical pipeline;
  public delivery also awaits the explicitly deferred domain.
- Live remote token revocation/reconnect, self-service BYOC app bootstrap and target-cloud admin
  identity/secrets/workload identity/security/restore/load/release qualification remain separate.
  Employee access remains explicitly deferred; no external blocker is used to disguise internal work.

Observers use exact nonowner read-only source/aggregate/projection roles and make no provider calls
or DB writes. Their local snapshot/receipt writes are explicit. Raw proof is resource-correlated;
it does not claim an exact canonical receipt-URI lineage unavailable in the current contract.

See the [finite proof](artifacts/notion-database-connected-prethink-proof-20261116.json),
[v13 source matrix](artifacts/design-partner-source-readiness-20261116-prethink-v13.json) and
[prior native/deployment checkpoint](notion-database-onboarding-qualification-20261115.md).


## Post-backfill N4 and local recovery

The human appended N4 after the existing N3 version was canonical. After restoring the existing
local backing services, N4 is present in SHA-verified raw custody and the current canonical read.
N3 and N4 belong to the same single document key: its revision count is exactly2, while current
rows stay10 and sections stay13. Historical revisions increase11→12; one superseded-only Evidence
item is denied. Current structural bindings and pre-Think eligible routes remain13, with consistent
single/bulk/manifest/visible-ID reads. The historical standalone page remains denied. The final raw
count is229; the bounded100-object sample passes SHA checks, not an assertion about all229 objects.

The first verifier rejected the new N4 input because v1 only allowed labels N1–N3. A versioned private
v2 helper adds N4 explicitly; the failed receipt is preserved. The next observer stopped because the
local environment had restarted with PG/Kafka stopped and forwarding inactive. Existing containers
and volumes were started, and verified Docker DNS replaced a stale PG IP in seven Secret references.
Connection-only pod probes and all-eight readiness passed. Passwords, roles/options, host observer
DSNs, scope/credential versions, data and checkpoints were preserved. No credential/bootstrap or
migration recreation, provider reauthorization, cursor or Kafka offset reset was used. This is
manual local recovery, not unattended machine-boot or production-cloud qualification.

See the [post-backfill proof](artifacts/notion-post-backfill-live-proof-20261116.json) and
[v14 source matrix](artifacts/design-partner-source-readiness-20261116-prethink-v14.json).
