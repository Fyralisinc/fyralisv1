# AWS MCP live qualification runner

This runner is a guarded, disabled-by-default interface for a later authorized AWS MCP read. It
reuses the V2 fixed-script collector, the shared MCP client and raw-custody V3. It does not activate
a worker, write canonical Evidence, contact a model, enable Think or change native/MCP ownership.

No live AWS call was made while implementing or provider-free testing this runner.

## Authority required before enablement

Obtain a written authorization reference naming the exact AWS accounts, managed-server endpoint
region, proxy profile names, allowed enabled regions or exclusions, IAM role, artifact location and
retention period. The IAM role and proxy must be read-only and must enforce the fixed-script
boundary independently. A read grant does not authorize mutation, production activation or model
egress.

Copy
[`docs/examples/aws-mcp-live-qualification-config.json`](../examples/aws-mcp-live-qualification-config.json)
outside the repository. Replace both zero digests with the reviewed complete live catalogue digest
and the selected `aws___get_tasks`/`aws___run_script` profile digest. Replace every authority
placeholder, set both `enabled` values to `true`, and protect the file with mode `0600`.

The configuration contains references only. `sigv4.mode` may be `ambient`, or `profile` with an
`sdk_profile_name`. In both cases `credential_reference` is an audit/vault reference and must equal
the generic MCP authority reference; it is never a credential value. Ambient credentials or the
named SDK profile are resolved only after all configuration, permission, enablement and exact
acknowledgement gates pass. The proxy `accounts[].profile_name` is separate: it selects the
preconfigured MCP proxy profile and is bound to exactly one expected account ID.

Prepare the runtime and protected external artifact root:

```bash
uv sync --frozen --extra ingestion-runtime
install -d -m 700 /protected/fyralis-aws-qualification/run-001
chmod 600 /protected/fyralis-aws-qualification/aws-config.json
```

Never put credential values, account captures or company content in Git, chat, command arguments,
the configuration example or the qualification report.

## Authorized live command

Only after owner review, run:

```bash
PYTHONPATH=src:. uv run --frozen --extra ingestion-runtime \
  python scripts/run_aws_mcp_live_qualification.py \
  --configuration /protected/fyralis-aws-qualification/aws-config.json \
  --output-root /protected/fyralis-aws-qualification/run-001 \
  --acknowledge-live-read \
  'I acknowledge this bounded read-only AWS MCP live qualification'
```

The acknowledgement must match byte-for-byte. Before constructing the client, the runner requires
an enabled protected configuration with an exact managed regional endpoint, explicit
profile/account pairs, a secret reference, bounded regions/exchanges/items/tasks/bytes, and pinned
complete-catalogue and selected-profile digests. The source-generated bootstrap and collector
scripts remain the only executable scripts. Every exact MCP exchange enters external raw-custody
V3 before the AWS parser sees it.

Access-denied operations are terminal `inaccessible` coverage, unsupported services are terminal
`unsupported`, and configured exclusions remain `excluded`. None is deletion evidence. The receipt
contains only digests, bounds and aggregate disposition counts; raw exchanges remain under the
protected output root.

## Provider-off replay and restart proof

Remove credential availability, then run:

```bash
PYTHONPATH=src:. uv run --frozen \
  python scripts/run_aws_mcp_live_qualification.py \
  --configuration /protected/fyralis-aws-qualification/aws-config.json \
  --output-root /protected/fyralis-aws-qualification/run-001 \
  --replay-only
```

Replay constructs neither SigV4 credentials nor an MCP client. It reruns the exact V2 orchestration
from custodied exchanges, revalidates every V3 receipt and produces the same content-free receipt
byte-for-byte. A missing exchange fails closed. An interrupted authorized run may be restarted with
the live command: already custodied exchanges replay first and only missing plans may reach the
provider. Prove the fully captured provider-off restart separately before accepting live evidence.

## Qualification evidence and remaining gates

After an authorized run, copy the shared report template and validate its sibling machine receipt
against the shared schema. Reference only sanitized content-free proof hashes. The runner receipt is
operational evidence, not a replacement for that capability report.

Live qualification must still prove the actual principal/account mapping, proxy profile injection,
IAM least privilege and condition keys, complete catalogue/result schemas, representative
multi-region collector coverage, pagination/truncation, task expiry, quota/rate/cost behavior,
permission narrowing, interrupted restart/load and native semantic comparison. Deployment,
canonical promotion, production activation and any ownership change require a separate decision.
