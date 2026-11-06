# Fireflies MCP live qualification (historical)

> Superseded on 2026-11-06. The source-MCP runner referenced below has been retired under the
> [native ingestion restoration](../plans/fyralis-v1-native-ingestion-restoration-plan.md).
> Use the [native Fireflies qualification runner](fireflies-live-qualification-v1.md).
> Commands and configuration below retain the historical qualification contract and are no longer
> executable instructions for the current runtime.

This command performs a bounded read-only qualification against the official Fireflies MCP server.
It does not write Fireflies, canonical Evidence or a database, and it does not invoke a model or
Think. Native GraphQL and webhook paths remain active owners.

## Protected configuration

Create a mode-`0600` file outside the repository. The source and MCP authority identities must
match. The first `discover` configuration may set `expected_tool_profile_digest` to `null`; all
later stages require the reviewed digest printed by discovery.

```json
{
  "schema_version": "fireflies-mcp-qualification-config-v1",
  "source": {
    "tenant_id": "tenant-approved",
    "source_instance_id": "fireflies:approved-account",
    "connector_installation_id": "fireflies-installation-approved",
    "installation_generation": 1,
    "enabled": true,
    "api_url": "https://api.fireflies.ai",
    "credential_reference": {"variable_name": "UNUSED_NATIVE_TOKEN_REFERENCE"},
    "expected_user_id": "independently-recorded-user-id",
    "coverage_mode": "principal_accessible"
  },
  "mcp": {
    "enabled": true,
    "tenant_id": "tenant-approved",
    "source_instance_id": "fireflies:approved-account",
    "connector_installation_id": "fireflies-installation-approved",
    "installation_generation": 1,
    "source_type": "fireflies",
    "protocol_mode": "modern",
    "server_url": "https://api.fireflies.ai/mcp",
    "credential_reference": "secret://environment/FYRALIS_FIREFLIES_MCP_TOKEN",
    "allowed_tool_names": [
      "fireflies_get_summary",
      "fireflies_get_transcript",
      "fireflies_get_transcripts",
      "fireflies_get_user"
    ],
    "expected_tool_profile_digest": null
  }
}
```

Protect the containing directory and inject the bearer token without putting it in command history
or configuration:

```bash
install -d -m 700 /home/operator/fireflies-mcp
chmod 600 /home/operator/fireflies-mcp/config.json
export FYRALIS_FIREFLIES_MCP_TOKEN='token-from-approved-secret-injector'
```

## 1. Discover

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_mcp_live_qualification.py \
  --configuration /home/operator/fireflies-mcp/config.json \
  --output-root /home/operator/fireflies-mcp/discover-001 \
  --stage discover
```

Review `selected-tool-profile.json`, verify that all four selected tools are read-only, and copy the
reported `tool_profile_digest` into the protected configuration. Do not approve experimental or
write tools.

## 2. Preflight

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_mcp_live_qualification.py \
  --configuration /home/operator/fireflies-mcp/config.json \
  --output-root /home/operator/fireflies-mcp/preflight-001 \
  --stage preflight
```

Preflight custodies only the authenticated user exchange and requires it to match
`expected_user_id`. It reads no meeting inventory.

## 3. Capture

Use the same approved whole-day UTC window as the native qualification. Fireflies MCP accepts date
filters; Fyralis additionally rejects any returned timestamp outside the exact half-open window.

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_mcp_live_qualification.py \
  --configuration /home/operator/fireflies-mcp/config.json \
  --output-root /home/operator/fireflies-mcp/capture-001 \
  --stage capture \
  --from-date 2026-10-01T00:00:00Z \
  --to-date 2026-11-01T00:00:00Z \
  --acknowledge-live-read
```

The capture stores every exact MCP exchange before parsing, resumes completed resources after an
interruption, keeps transcript and summary exchanges separate, writes protected typed observations,
and emits only content-free terminal output and `qualification-receipt.json`.

## 4. Provider-off replay

```bash
unset FYRALIS_FIREFLIES_MCP_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_mcp_live_qualification.py \
  --configuration /home/operator/fireflies-mcp/config.json \
  --output-root /home/operator/fireflies-mcp/capture-001 \
  --stage replay-only \
  --from-date 2026-10-01T00:00:00Z \
  --to-date 2026-11-01T00:00:00Z
```

Replay must reproduce the observation files and receipt byte-for-byte without constructing a
credential, MCP client or network connection.

## Passing boundary

Provider-free runner readiness requires exact profile pinning, expected-principal proof, sealed
exchange custody, bounded offset completion, split transcript/summary observations, content-free
receipt and credential-free replay. It does not prove Fireflies result-schema fidelity, workspace
completeness, webhooks, deletion, access narrowing, native parity, production readiness or MCP
ownership. Those remain part of the single authorized live native/MCP comparison.
