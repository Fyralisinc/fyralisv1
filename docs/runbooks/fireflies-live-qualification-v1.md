# Fireflies live qualification runner

Native GraphQL principal verification, bounded discovery and transcript hydration are the sole
Fireflies acquisition path after the 2026-11-06 restoration. The native signed-webhook and poll
recovery contracts remain unchanged. Source-MCP qualification and onboarding preview are retired;
historical MCP receipts and failed completeness evidence remain preserved.

This runbook executes one bounded, read-only Fireflies capture and deterministic replay. It is a
qualification tool, not a deployed connector or production-readiness claim. It does not write to
Fireflies, a database, canonical Evidence or Think, and it makes no model call.

## Human prerequisites

An authorized Fireflies administrator must provide:

1. an API token with the intended read authority;
2. the independently recorded Fireflies user ID that the token must represent;
3. the honest coverage mode: `principal_accessible`, or
   `enterprise_super_admin_team` only after that exact capability has been proven; and
4. an approved half-open UTC capture window `[from-date, to-date)`.

Do not put the token in the repository or configuration file. The configuration names an
environment variable; the process resolves that variable only at runtime. The trusted
`expected_user_id` is deliberately configured before the read so a token for the wrong principal
cannot silently redefine source authority.

## Prepare protected configuration

Create a file outside the repository, for example
`/home/operator/fyralis-fireflies/fireflies-installation.json`:

```json
{
  "tenant_id": "tenant-approved",
  "source_instance_id": "fireflies:approved-account",
  "connector_installation_id": "fireflies-installation-approved",
  "installation_generation": 1,
  "enabled": true,
  "api_url": "https://api.fireflies.ai",
  "credential_reference": {
    "variable_name": "FYRALIS_FIREFLIES_API_TOKEN"
  },
  "expected_user_id": "trusted-fireflies-user-id",
  "coverage_mode": "principal_accessible"
}
```

Protect it and the output parent:

```bash
install -d -m 700 /home/operator/fyralis-fireflies
chmod 600 /home/operator/fyralis-fireflies/fireflies-installation.json
export FYRALIS_FIREFLIES_API_TOKEN='paste-token-in-this-shell-only'
```

Use an approved secret injector instead of `export` where one is available. Never pass the token
as a command argument.

## One-command capture and normalization

From the repository root:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_live_qualification.py \
  --configuration /home/operator/fyralis-fireflies/fireflies-installation.json \
  --output-root /home/operator/fyralis-fireflies/qualification-001 \
  --from-date 2026-10-01T00:00:00Z \
  --to-date 2026-11-01T00:00:00Z \
  --acknowledge-live-read
```

The command verifies the configured provider principal before capture. It then stores every exact
transcript-index response before advancing its cursor, hydrates each discovered transcript into
exact custody, seals the capture, normalizes meeting dossiers from those sealed bytes and writes a
content-free `qualification-receipt.json`. A restart resumes completed index and transcript
resources rather than fetching them again.

The output root must be outside the repository and is forced to owner-only permissions. Treat its
`capture/` and `normalized/` children as company-confidential source material.

## Provider-off replay

Remove the credential from the environment and replay the same sealed capture:

```bash
unset FYRALIS_FIREFLIES_API_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_fireflies_live_qualification.py \
  --configuration /home/operator/fyralis-fireflies/fireflies-installation.json \
  --output-root /home/operator/fyralis-fireflies/qualification-001 \
  --from-date 2026-10-01T00:00:00Z \
  --to-date 2026-11-01T00:00:00Z \
  --replay-only
```

Replay must not construct a provider client. It must reproduce the existing receipt byte-for-byte.
Changing the configuration bytes, authority, window, custodied content or normalized output fails
closed instead of overwriting the prior artifacts.

## Passing result

A local qualification passes when:

- the command reports `credential_logged=false`;
- the receipt counts match the approved meeting window;
- exact capture and normalized digests are present;
- human transcript sections and Fireflies-generated analysis remain separately counted; and
- provider-off replay reproduces the receipt exactly.

The receipt explicitly leaves `fireflies_write`, `database_write`, `model_egress`,
`think_activation` and `production_qualified` false. Live provider qualification must still record
the actual plan, rate-limit, retention, privacy/share, revision and access-narrowing behavior.
Webhook/public endpoint operation and deployed raw-to-document lifecycle remain separate gates.
