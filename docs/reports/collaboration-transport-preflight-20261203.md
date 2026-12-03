# Collaboration transport recovery preflight — December 3

The violated requirement is that active ingestion consumers must reach their original durable
PostgreSQL, broker and object-store owners. December 3 inventory found stale Docker addresses in
the Slack and Fresh qualification namespaces. This preflight prepares the existing recovery CLI's
exact proposed change; it applies nothing and does not qualify successful recovery.

## Proposed change and affected paths

For each of fyralis-slack-onboarding and fyralis-fresh-onboarding, change only:

- FYRALIS_DATABASE_URL host in onboarding-runtime, poll-runtime, raw-runtime, evidence-runtime,
  prethink-runtime, notion-aggregate-runtime and document-routes-runtime (seven fields).
- FYRALIS_RAW_S3_ENDPOINT_URL host and LOCAL_KAFKA_IP in transport-runtime (two fields).

The proposed operation replaces eight Slack deployments: collaboration-onboarding, poll, raw,
evidence, notion-aggregate, document-routes, prethink and webhook. Fresh has these same eight plus
collaboration-document-projection. The helper resolves both envFrom and explicit secretKeyRef
consumers, including init containers. No fields beyond these nine per namespace are proposed.

These paths span existing source onboarding/authorized reads, acquisition, raw custody, Evidence/
document staging and canonical publication, and durable pre-Think handoff/recovery. Restarting the
existing pollers could resume provider reads for already healthy, enabled, unpaused generations.
Slack also retains action_required state; endpoint repair must not clear it. Disconnected/paused
states, scope/credentials, source generations, captures/cursors and receipts must remain intact.
No new consent, source activation or provider reconnect is included.

## Executed proof

The native CLI ran without --apply for both namespaces. All six original dependency containers
(PostgreSQL/Kafka/S3 per namespace) were running and matched historical Docker IDs and mount tuples.
The existing CLI additionally matched each object store's full ID/mounts against a private identity
receipt, and HEADed the original bucket with the existing explicit scoped credentials. Both passed.
It enumerated the nine changed fields and the exact eight/nine consumers above. No source-provider
or model call occurred; the HEAD was against existing local storage only.

Before/after Secret and ConfigMap data hashes/UIDs and Deployment spec hashes/UIDs matched exactly.
No credentials or full runtime snapshots were printed or committed. Private dry-run and preservation
receipts are under /home/sarthak/fyralis-live-qualification/production-foundation-20261201/
collaboration-transport-recovery-20261203. Original historical identity evidence is preserved.
No schema, migration, runtime code, test, image, resource limit or policy was changed. No database
copy, observer or temporary runtime resource was created; no data/resource was retired or deleted.
Application tests were not repeated for this unchanged helper/documentation-only preparation;
executed proof is the actual native dry-run and before/after preservation, not simulated recovery.

## Authorization boundary and post-apply gate

Application remains pending explicit approval: the original user handoff says “No paid calls,
allowance increases, paused-run continuation, source reconnection or release publication is
implicitly authorized.” Prior native recovery approval named GitHub, not these namespaces. The
proposed endpoint correction/restart could resume existing provider polling. The stopped
local-qualification database is outside this proposal and must remain stopped.

After approval, recheck original container identity/address, Secret/deployment pins and retained
source states; stop for any mismatch or newly paused source. Apply only the enumerated fields using
the existing CLI; compare all other Secret/ConfigMap values, resource limits, flags and lifecycle/
installation state. Observe every affected replacement role, repeat dry-run for no remaining edits,
and prove current authorized custody/handoff/read through existing native boundaries. Do not clear
provider/authentication failures to obtain readiness. Record partial/unavailable stages honestly.
No failure injection or source generation reset is part of endpoint recovery. Successful endpoint
repair alone does not pass the one-hour restore, zero-loss or 15-minute freshness targets.

At 07:41:00 UTC current-default GitHub coverage is 18,038/85,181 cached canonical inputs, 67,143
missing and zero published vectors. Fresh authority is unchanged. At 07:40:50 the managed v3 worker
is Ready with zero OOM/restarts, 2 CPU/2 GiB and all 56 explicit Think/release settings false. Full
publication/current-read/restart and sustained-memory gates remain open. This preflight does not
restart or otherwise change GitHub. Journey/TODO record the preparation; decisions/learnings need
no new entry because no behavior/policy choice or new reusable finding was introduced.
