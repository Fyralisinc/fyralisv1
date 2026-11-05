# Miro MCP live qualification runner

This runner removes the interface blocker for one bounded, read-only Miro MCP qualification. It
reuses the existing team discovery/current-read connector, persistent shared MCP client and raw V3
custody. It does not qualify Miro live behavior by itself, perform OAuth authorization, write Miro,
activate a worker, publish canonical Evidence, call a model or change acquisition ownership.

The checked-in example is deliberately disabled. Copy it to a protected location outside the
repository and replace every placeholder only after written authorization identifies one exact
OAuth team, approved scopes, optional exact board/space/section exclusions, limits and external
artifact location. Pin the full live catalogue digest and the selected read-tool profile digest
after a separately reviewed catalogue-only observation. A changed catalogue or selected schema
requires a new config and acknowledgement; do not update a digest merely to make a run pass.

## Safety boundary

- The config must be a regular `0600` file outside the checkout. It contains only authority IDs,
  digests, limits and an environment-variable reference, never a token.
- The artifact root must be outside the checkout. The runner enforces `0700` directories, `0600`
  files, write-once identity conflicts and raw V3 custody before parsing.
- `authority.enabled` and `authority.mcp.enabled` both start `false` and must match. Enabling this
  local config does not activate any deployed source.
- The runner accepts only `https://mcp.miro.com`, exactly the existing `MIRO_READ_TOOLS`, one team
  and the exclusions hashed into the scope acknowledgement. Its wrapper rejects write/unknown
  tools and pins both the complete catalogue and selected profile/schema.
- The access token must be a short-lived token from the approved OAuth grant, supplied only through
  the named `FYRALIS_MIRO_*` environment variable. The runner does not print, persist or refresh it.
- Raw company responses stay under the protected external capture root. The qualification receipt
  contains counts and digests only; team and OAuth-scope values are represented by digests.
- Every confirmed V3 broker publication adds one immutable source-local call checkpoint. Restart
  replays that exact custodied prefix through the connector before lazily opening one provider
  session for only the missing suffix.

## Provider-free preflight

From the exact reviewed source commit, run only the affected checks:

```bash
uv run pytest \
  tests/scripts/test_miro_live_qualification.py \
  tests/connectors/test_miro_mcp_contracts.py \
  tests/connectors/test_miro_mcp_ingestion.py
uv run ruff check scripts/run_miro_live_qualification.py \
  tests/scripts/test_miro_live_qualification.py
uv run ruff format --check scripts/run_miro_live_qualification.py \
  tests/scripts/test_miro_live_qualification.py
git diff --check
```

These checks use frozen fixtures. They make no provider, credential, model, database, Kafka or S3
call and do not establish live correctness.

## Freeze the exact acknowledgement

Copy `miro-mcp-live-config.example.json` outside the repository, make it `0600`, fill the reviewed
values, set both enabled fields to `true`, and freeze `observed_at` for this attempt. Use a fresh
installation generation or output root for a different authority or observation time.

```bash
export FYRALIS_MIRO_CONFIG=/protected/path/miro-live-config.json
export FYRALIS_MIRO_OUTPUT=/protected/path/miro-qualification-attempt-1
chmod 600 "$FYRALIS_MIRO_CONFIG"

export FYRALIS_MIRO_SCOPE_SHA256="$(
  uv run python scripts/run_miro_live_qualification.py \
    --configuration "$FYRALIS_MIRO_CONFIG" \
    --print-scope-digest
)"
```

Review that config and digest against the written authority. Any team, exclusion, OAuth scope,
catalogue/profile digest or bound change produces a different acknowledgement.

## Run one approved read

Set the token without placing it in a command argument or file, then run:

```bash
export FYRALIS_MIRO_OAUTH_ACCESS_TOKEN='<short-lived approved OAuth token>'

uv run python scripts/run_miro_live_qualification.py \
  --configuration "$FYRALIS_MIRO_CONFIG" \
  --output-root "$FYRALIS_MIRO_OUTPUT" \
  --acknowledge-live-read "$FYRALIS_MIRO_SCOPE_SHA256"

unset FYRALIS_MIRO_OAUTH_ACCESS_TOKEN
```

Stop on catalogue/profile drift, team/scope escape, write selection, a cursor/depth/item/call/byte
bound, custody conflict or credential failure. A custodied inaccessible board receives an explicit
terminal disposition. A rate failure creates only a content-free failure disposition and never a
synthetic completeness receipt. Diagnostics never include provider bodies or exception text.

The complete receipt remains honest: cursor and recursive discovery exhaustion cover only the
admitted Miro surfaces; they are not provider-certified team inventory, deletion truth, history
coverage or production reliability. OAuth scopes are config-pinned, but provider enforcement
remains unverified until the live authorization evidence is reviewed.

## Provider-off replay and restart

After an interrupted capture, rerun the same live command with the same protected config, output
root, observation time and acknowledgement. The runner verifies the contiguous checkpoint chain,
replays every already-custodied exchange without constructing the provider client, then lazily opens
the approved provider session for the first missing call. It writes a content-free restart proof
with prefix/suffix counts and rejects changed plans, catalogues, scopes or bytes.

After a complete capture, remove the credential and replay the sealed exact exchanges:

```bash
unset FYRALIS_MIRO_OAUTH_ACCESS_TOKEN

uv run python scripts/run_miro_live_qualification.py \
  --configuration "$FYRALIS_MIRO_CONFIG" \
  --output-root "$FYRALIS_MIRO_OUTPUT" \
  --replay-only
```

Replay constructs no provider client, re-enters the same connector/parsers and V3 custody, and must
reproduce the qualification receipt byte-for-byte. It writes a content-free replay proof. Repeating
replay is the provider-off restart proof. Provider-free tests prove interrupted local prefix replay
and missing-suffix continuation against a stateful fake. Real-provider session renewal, cursor
acceptance and rate behavior after interruption remain live-only; do not call partial local custody
a completed run.

## Remaining live-only gates

The authorized operator still must retain protected external proof for real OAuth principal/team
identity, actual scopes, current catalogue/result shapes, pagination and recursive exhaustion,
inaccessible resources, daily quota and retry behavior, provider-off replay, interrupted recovery,
permission narrowing, representative load and safe logging. Local interrupted continuation is
provider-free proven, but the same recovery against the real provider is not. The report and machine
receipt remain `INCONCLUSIVE` for every unproved capability. Production activation, canonical
import, lifecycle or deletion inference, native comparison and ownership changes require separate
authorization and a separate reviewed change.
