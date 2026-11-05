# Figma MCP live qualification runner

This command is the guarded tester boundary for the existing Figma known-root connector. It may
read only the exact approved Design and FigJam file roots in a protected configuration, uses no
caller-selected node, and delegates traversal, selected-tool validation, bounds, parsing and V3
custody to `fyralis.connectors.figma`.

It does not discover workspace files, qualify workspace completeness, write to Figma, follow
temporary assets, call `use_figma`, write canonical Evidence, call a model, activate Think, change
acquisition ownership or enable production. A successful run is evidence only for the exact OAuth
principal, roots, catalogue/profile and provider state tested.

## Human prerequisites

Before creating the configuration, obtain written authorization naming:

1. the consenting Figma OAuth principal and workspace/account class;
2. every approved Design or FigJam file key and its exact Fyralis compartment;
3. any explicit page/node exclusions (exclusions only narrow a known root);
4. the approved read-only MCP scopes and retention period for protected captures; and
5. that Figma writes, model egress, Think, canonical import and production activation are false.

Use a disposable or explicitly approved representative corpus. Keep the OAuth access token only in
an environment variable whose name starts with `FYRALIS_FIGMA_OAUTH_`. Never put the token, OAuth
code, refresh token, private file content or file names in Git, chat, command arguments or the
content-free receipt.

## Protected configuration and catalogue pin

Create a mode-`0600` JSON file outside the checkout conforming to
`FigmaLiveQualificationConfigV1`. It contains references and authority, never credentials or
captured content:

- `enabled` is explicitly `true` for the reviewed run (the default is `false`);
- `authorization_reference` points to the written approval;
- `authority` is the existing `FigmaMcpInstallationAuthorityV1`, with the official endpoint,
  `protocol_mode: "modern"`, exact known roots, no node selections, hard call/item/depth/byte bounds,
  an environment secret reference and an exact selected-profile digest; and
- `expected_catalog` is the complete reviewed `McpToolCatalogV1` whose selected Design/FigJam tool
  schemas produce that profile digest. Every selected tool must advertise `readOnlyHint: true`.

Do not guess a live schema. On the first authorized attempt, the runner stores the negotiated full
catalogue as protected `catalog.json` before the connector admits any tool read. The discovered
full-catalogue digest must equal `expected_catalog.digest`; any addition, removal or schema change
stops before tool execution. Review a changed catalogue, create a new versioned
configuration/output root and obtain a fresh exact-scope acknowledgement before retrying.

The configuration and output must both be outside the repository. Protect them before use:

```bash
install -d -m 700 /absolute/protected/fyralis-figma
chmod 600 /absolute/protected/fyralis-figma/figma-qualification.json
```

Print the exact acknowledgement digest locally without contacting Figma:

```bash
PYTHONPATH=src:. .venv/bin/python - <<'PY'
from pathlib import Path
from fyralis.connectors.figma.qualification import FigmaLiveQualificationConfigV1

path = Path("/absolute/protected/fyralis-figma/figma-qualification.json")
configuration = FigmaLiveQualificationConfigV1.model_validate_json(path.read_bytes(), strict=True)
print(configuration.scope_digest)
PY
```

The digest binds the authorization reference, source/install generation, exact file roots and
exclusions, compartments, endpoint, selected tools and schemas, profile, all traversal/call/byte
bounds and the expected full-catalogue digest. Changing any of them requires a new acknowledgement.

## Bounded live read

Set the token only in the configured environment variable, then pass the printed digest exactly:

```bash
export FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN='set-in-this-shell-only'
PYTHONPATH=src:. .venv/bin/python scripts/run_figma_live_qualification.py \
  --configuration /absolute/protected/fyralis-figma/figma-qualification.json \
  --output-root /absolute/protected/fyralis-figma/run-001 \
  --acknowledge-live-read EXACT_SCOPE_SHA256
```

Missing/mismatched acknowledgement, disabled/malformed/broad-permission or in-repository
configuration, wrong endpoint, write/unselected tool, any full-catalogue drift or unavailable
credential fails before file reads; acknowledgement is checked before secret lookup or client
construction. Directories are mode `0700`; files are mode `0600` and write-once.

`capture/objects/raw/v3/` contains exact MCP exchanges and is company-confidential. The shared V3
custody message and receipt artifacts sit beside it. `captured-run.json` also contains provider
content. `qualification-receipt.json` contains only counts, digests, surface names, disposition
counts and fixed limitations; file keys are represented only by SHA-256 digests.

If a run is interrupted, rerun the same command with the same output root. Its fixed run state and
V3 object/message identities reuse an already-custodied exact exchange and call the provider only
for a missing exchange. A sealed completed run automatically takes the provider-off path and does
not construct a provider client. If every exchange reached V3 custody but final run/receipt
publication failed, `--replay-only` reconstructs and seals those missing artifacts without a
provider client; an actually missing exchange still fails provider-off replay rather than inventing
completion.

## Provider-off replay

After a successful capture, remove the token and replay the exact protected artifacts:

```bash
unset FYRALIS_FIGMA_OAUTH_ACCESS_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_figma_live_qualification.py \
  --configuration /absolute/protected/fyralis-figma/figma-qualification.json \
  --output-root /absolute/protected/fyralis-figma/run-001 \
  --replay-only
```

Replay constructs no HTTP/OAuth client. It re-executes the existing known-root connector against
the exact captured catalogue/exchanges, revalidates V3 custody and coverage, and requires the
captured run plus content-free receipt to reproduce byte-for-byte. Missing, ambiguous, changed or
cross-scope artifacts fail closed.

## Passing evidence and remaining gates

Provider-free readiness requires the focused runner and connector tests to pass with zero provider
calls. A later live read is bounded evidence only when the official endpoint negotiates the pinned
selected schemas, every configured root has an explicit terminal coverage result, inaccessible
targets remain visible, all bounds hold, restart/replay is deterministic, and logs/receipts contain
neither credentials nor company content.

Even then, record workspace inventory as incomplete and absence as non-deletion. Live permission
narrowing, OAuth identity, representative Design/FigJam behavior, provider pagination/rates,
catalogue drift, interruption before completion, sustained load, lifecycle, libraries/shaders,
canonical semantic equivalence, deployment and any acquisition-ownership decision remain separate
gates under `TODO-20261104-135`.
