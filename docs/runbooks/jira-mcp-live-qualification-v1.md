# Jira MCP live qualification runner

This is the guarded tester boundary for one bounded Jira Cloud MCP issue/comment/changelog read.
It reuses the tenant OAuth vault created by `fyralis jira-mcp-onboarding`, the existing strict Jira
MCP adapters and raw-custody V3. It does not write Jira, publish canonical Evidence, activate a
worker, call a model, enable Think, change acquisition ownership or retire the native baseline.

No provider call is authorized by this runbook alone.

## Required written authority

Before OAuth or any live command, obtain a written authorization reference naming:

1. the exact Atlassian principal and Jira Cloud site;
2. every approved immutable Project ID and the issue/comment/changelog history boundary;
3. whether restricted comments, employee identities or private Project content are included;
4. the exact core read scopes, protected artifact location and retention period; and
5. that Jira writes, canonical import, production activation, model egress and Think are false.

Use a disposable Jira Cloud Free site or explicitly approved representative tenant. The MCP runner
is a shadow acquisition path. For comparison, use the existing native trial runner against the same
Projects and declared window, with a distinct artifact root and no dual canonical write.

## Obtain and protect the OAuth credential

Run the existing loopback onboarding command only after authorization. Set a strong vault
passphrase through `FYRALIS_JIRA_MCP_DEMO_VAULT_PASSPHRASE`, choose an absolute external vault path,
complete Atlassian consent, select the approved site/Projects/modules and let the bounded onboarding
cycle finish. The browser never receives the stored token.

```bash
uv run fyralis jira-mcp-onboarding \
  --host 127.0.0.1 \
  --port 8788 \
  --tenant-id tenant-approved \
  --vault-path /protected/fyralis-jira/jira-mcp-credentials.gpg
```

The onboarding UI is credential issuance and an initial bounded compatibility check. The protected
qualification runner below produces the replayable evidence used by the shared report.

## Protected configuration

Copy `docs/examples/jira-mcp-live-qualification-config.json` outside the repository and make it mode
`0600`. Replace every placeholder with the reviewed tenant, source/install generation, derived
tenant vault key, exact principal, cloud ID, Project IDs, catalogue digest, selected-profile digest,
bounds and authorization reference. Set both enabled fields to `true` only after review.

The credential reference and vault key must match the key derived by
`jira_mcp_vault_key_v1(tenant_id)`. They are references, not secret values. Keep the GPG vault,
configuration and output root outside Git and chat. The vault and configuration must be `0600`; the
output root must be `0700`.

Run the provider-free focused checks before credentials:

```bash
uv run pytest -q \
  tests/connectors/test_jira_mcp_ingestion.py \
  tests/app/test_jira_mcp_onboarding.py \
  tests/scripts/test_jira_mcp_live_qualification.py
uv run ruff check \
  src/fyralis/connectors/jira/mcp_ingestion.py \
  src/fyralis/connectors/jira/qualification.py \
  scripts/run_jira_mcp_live_qualification.py \
  tests/scripts/test_jira_mcp_live_qualification.py
uv run mypy --strict \
  src/fyralis/connectors/jira/mcp_ingestion.py \
  src/fyralis/connectors/jira/qualification.py \
  scripts/run_jira_mcp_live_qualification.py
```

These checks make no provider, credential, database, model or Think call.

## Freeze and acknowledge the exact scope

```bash
export FYRALIS_JIRA_CONFIG=/protected/fyralis-jira/jira-qualification.json
export FYRALIS_JIRA_OUTPUT=/protected/fyralis-jira/run-001
chmod 600 "$FYRALIS_JIRA_CONFIG"

export FYRALIS_JIRA_SCOPE_SHA256="$(
  uv run python scripts/run_jira_mcp_live_qualification.py \
    --configuration "$FYRALIS_JIRA_CONFIG" \
    --output-root "$FYRALIS_JIRA_OUTPUT" \
    --print-scope-digest
)"
```

Review the digest and exact config against the written authority. Any change to principal, site,
Project IDs, modules, generation, catalogue/profile, bounds, vault reference or authorization
reference requires a new output root and acknowledgement.

## One approved MCP read

With the vault passphrase available only through the approved secret mechanism:

```bash
uv run python scripts/run_jira_mcp_live_qualification.py \
  --configuration "$FYRALIS_JIRA_CONFIG" \
  --output-root "$FYRALIS_JIRA_OUTPUT" \
  --acknowledge-live-read "$FYRALIS_JIRA_SCOPE_SHA256"
```

The runner checks enablement, external paths, exact acknowledgement, tenant-derived vault key,
official endpoint, complete catalogue digest, selected schemas/profile and explicit read-only hints
before an issue read. It custodies identity, site, Project, issue, comment and changelog exchanges in
external raw V3 before parsing. Returned content outside the selected Project authority fails closed.
The operational receipt contains only hashes, counts, limitations and false write/model/production
claims; raw and normalized provider content stays under the protected root.

If interrupted, rerun the identical command and output root. Already custodied exchanges replay
first; only the missing suffix may reach Atlassian. A changed scope, catalogue, plan or byte sequence
fails closed.

## Provider-off replay

Remove vault-passphrase availability and replay the sealed capture:

```bash
unset FYRALIS_JIRA_MCP_DEMO_VAULT_PASSPHRASE
uv run python scripts/run_jira_mcp_live_qualification.py \
  --configuration "$FYRALIS_JIRA_CONFIG" \
  --output-root "$FYRALIS_JIRA_OUTPUT" \
  --replay-only
```

Replay constructs no vault, credential or provider client. It must reproduce the protected run and
content-free receipt byte-for-byte. A missing or ambiguous exchange fails instead of inventing
completion.

## Evidence and remaining limits

Complete the shared report and machine receipt capability by capability. Compare the same Projects
and window with the native Jira trial runner where executable. Record pagination terminals,
provider-off replay, interrupted recovery, access narrowing, rate behavior and safe logging. Keep
unproved capabilities `INCONCLUSIVE`.

A successful bounded run does not establish scheduled convergence, deletion truth, production
refresh rotation, representative load, optional Jira modules, canonical Evidence promotion,
deployment or native retirement. Absence is never deletion. Any ownership change remains a separate
reviewed decision under `TODO-20261104-133`.
