# Synthetic ERP edge qualification artifact

This image runs only the fabricated ERP fixture. It is not a provider connector or a deployed
customer agent. The central qualification process uses the candidate's Python 3.12 environment;
the distinct edge image uses the cached digest-pinned Python 3.11 base and the exact dependency
versions already present in `uv.lock`.

Build from the repository root:

```sh
docker build --pull=false -f deploy/local/erp-core/edge/Dockerfile \
  -t fyralis-erp-edge:local-proof .
docker run --rm --network none fyralis-erp-edge:local-proof probe
```

The Dockerfile selects the original assignment, page, HTTP, spool and edge source files plus
foundation contracts. Build-only empty parent initializers prevent the central connector exports
from importing PostgreSQL. `/app/source-hashes.json` binds the selected files to the candidate.
The `probe` role imports the actual edge module, verifies central client packages are absent,
and verifies inherited central database/object/broker environment settings have been cleared.
The image has neither PostgreSQL, S3 nor Kafka client dependencies.

## Agent configuration

The `agent` role receives a mounted JSON configuration file. Required fields are:

- `company_id`: one fabricated company;
- `resources`: at most eight exact resource IDs (`kind` or `kind:live` / `kind:backfill`);
- `max_pages`: at most 64 accepted pages in this operation;
- `workers`: one or two resource workers in the same process;
- `gateway`, `ca`, `certificate`, `private_key`: verified HTTPS and the company-bound gateway
  client identity; this identity must not authenticate to the native broker;
- `provider`: the strict synthetic endpoint; private execution permits only verified HTTPS at
  `erp-provider.test`;
- `configuration_reference`: `synthetic://<company>/semantic` or `/capacity`;
- `provider_credential`, `spool_key`: paths to protected local files, never credential values;
- `spool`: the shared encrypted spool directory; and
- optional `events_file`: bounded, content-free stage/age/capacity records.

The source fixture is served by the `provider` role with its frozen manifest, server certificate,
private key, health receipt path and explicit `initial_concurrency` of one or four. Capacity uses
the same initial four-request barrier in both profiles, bounded by one second inside the unchanged
two-second provider request timeout. Semantic comparison uses no barrier.

For mixed lane IDs, the launcher gives twelve fresh live capture dispatches per backfill
opportunity. Captured startup uploads consume no fresh-read quota; an uncaptured reservation
still counts. Bare resource IDs retain FIFO order for the matched semantic proof. Both lanes
remain bounded by the operation's page/worker limits.

A completion request can remain connected for40s across the approved30s interruption plus an
engineering10s response grace; the other gateway routes remain10s. Provider requests remain2s,
native publication retains its30s deadline and assignments expire after60s. A timed-out response
retains encrypted bytes for matching-ACK recovery. These are synthetic qualification choices,
not provider allowances or a production availability guarantee.

## Durable behavior

A process flock and thread lock protect one AES-GCM spool. A durable capacity reservation precedes
provider I/O. Exact captured bytes are atomically encrypted, fsynced and retained across process
termination. Recovery uploads those bytes before reading that resource again. A matching central
raw custody acknowledgement removes captured bytes; a matching durable failure-condition
acknowledgement can remove only an uncaptured reservation. Full capacity stops before local secret
resolution or provider reads.

The gateway validates the authenticated company, exact current native lease/generation, cursor,
expiry and numeric bounds. A bounded native SHARE permit serializes generation replacement and
lease takeover while the edge reads the provider. Central completion releases the permit before
native state writes, reuses current V3 custody and advances only after confirmed publication.
Completed matching uploads can recover a lost acknowledgement after expiry, under fresh current
generation checks, without another provider read. Conflicting bytes remain rejected.

The shared qualification helper is `tests/support/erp_private_topology.py`. It gives the provider
only an internal private network, the actual central cloud/gateway process only the native gateway
network, and the edge both networks. It checks actual denied central connections to the provider
IP, then the successful edge path. Its owned containers/network are retired on exit. Claims require
executed receipts; component tests alone do not establish private-network, outage or capacity
qualification.
