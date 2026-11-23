# Local worker recovery — 2026-11-23

Requirement: restore existing local ingestion/code workers after host restart without changing
provider connections, checkpoints, 2CPU/2GiB code profile or Think-disabled state. Full GitHub
embedding publication remains unfinished; this report does not call the ingestion backbone complete.

## Affected paths and executed correction

- Host reset inotify instances to128; kube-proxy failed EMFILE. User reapplied the prior temporary
  1024 setting. Replaced only the failed proxy through its controller; CoreDNS recovered.
- Docker reassigned kind-network IPs. Extended the existing recovery helper's named lab bindings
  to original GitHub and shared-source labs. Database host fields and Kafka-proxy/S3 endpoints
  change; database credentials, provider secrets, transport policy and source state are preserved.
- Inventory now includes explicit env references, envFrom and init containers. GitHub onboarding
  was missed by the first env-only inventory; its existing controller was restarted after correction.
- Original shared PostgreSQL container was stopped: started that exact retained container, no new
  database or volume. Original provisioning evidence identifies its shared Kafka as
  fyralis-github-live-kafka. Initial inferred Compose-broker binding was wrong and could not reach
  the proxy port; corrected it, preserved the failed receipt, removed the temporary extra network
  attachment and gated the exact mapping. Broker data, policies and offsets were not reset.

## Requirement → paths → proof → remaining gaps

| Requirement | Paths | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Correct infrastructure without credential/state reset | Local recovery helper and four namespace runtime Secret consumers | Five scoped address/credential-preservation/no-op/environment-style/exact-broker checks; Ruff and mypy pass. Actual correction followed by no-change replay. | Docker IPs remain dynamic; host sysctl temporary. Runbook requires revalidation after reboot. |
| Successful native recovery rather than rejection only | Existing PostgreSQL/Kafka/S3, code and ingestion roles | GitHub7/7 and shared9/9 Ready; original broker topic inventory present. Native all-five PR overlay base/head/current-canonical reads and old-generation denial pass; source flags match saved review targets. | Ready status and reads are not a fresh full source-to-canonical campaign or cloud proof. |
| Preserve durable code work and resources | Single native code worker and existing acquisition/job/cache owners | Default attempt34 reclaimed; no failed jobs; exact pinned model ready at2threads/2CPU/2GiB. Cache36890→36922(+32) in bounded native observation after initial stationary samples. | Full ten remaining model targets still unpromoted; initial stationary samples did not pass progress assertion and are not claimed successful. |
| Honest completion monitoring | Existing bounded full-publication checker and atomic receipts | Archived interrupted checker log/launch; same saved target checker active with five sealed base captures. Atomic report updates preserve historical evidence. | One-shot checker is not host-restart supervised. Full vector/input audit, promotion and post-completion recovery still required. |
| Retrieval-dependent source audit | Slack/Jira normalizers, document adapters, native retrieval consumer/tests | Code-level producer→consumer inventory in selected-source audit report, including Jira locator mismatch and adapter proof gaps. | No Jira retrieval fix/native failing reproduction or model/Think qualification executed. |

## Lifecycle accounting

Added: named legacy lab mappings, environment-binding inventory and minimal executable gates,
versioned recovery/audit receipts and report. Modified: existing recovery script/tests/runbook and
current position/TODO/learning records. Superseded: env-only restart detection and two-lab-only
address repair coverage. Preserved: all active provider/source generations, credentials apart from
infrastructure host fields, failed attempts, migrations, custody, offsets and cache. Removed only
one temporary extra network attachment introduced during this recovery; no image/data/volume
cleanup. No schema/migration/policy/model or production role change, new worker or compatibility
architecture. Existing design decisions remain applicable; no empty decision edit.

Only affected recovery checks and existing native overlay reads were run. Historical unrelated
working-tree changes remain unstaged. [Sanitized receipt](artifacts/local-worker-recovery-20261123.json).
