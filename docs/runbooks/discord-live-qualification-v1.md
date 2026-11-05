# Discord native live-qualification handoff

- **Implementation branch:** `qualification/discord-live-runner-20261104`
- **Starting commit:** `9d6786ba52338bc7e8ee2d4d05af8b821ea6c270`
- **Provider boundary:** official Discord bot/application REST API and Gateway; Discord is not MCP
- **Current status:** provider-free runner readiness only; no live Discord call has been made
- **Not authorized:** self-bots, source writes, DMs, production activation, canonical writes,
  deployment, model egress, Think, or acquisition-ownership changes

## Required authority

Before a live run, obtain written read-only authorization naming the exact application, bot user,
single guild, admitted channel IDs, Gateway intents, history boundary, artifact location/retention
and authorization reference. Privileged `GUILD_MEMBERS` and `MESSAGE_CONTENT` intents must be
separately approved in Discord and in the written authority. Do not infer channel access from guild
membership and do not add a discovered channel to the admitted set.

Discord Gateway intents are guild-wide rather than channel-filtered. The written authority must
therefore separately approve bounded raw Gateway observation for the named guild and exact intents.
A delivered frame outside the admitted channel set is custodied before its envelope can be checked,
then rejected from normalization and Evidence; exact channel IDs constrain REST reads and semantic
admission, not what Discord may deliver on the authorized Gateway session. Do not run this combined
qualification if that bounded guild-wide raw observation is not approved.

Copy `discord-live-qualification-config.example.json` outside the repository. Keep it mode `0600`,
leave `enabled` false until its exact IDs and scopes are reviewed, and use only the environment
secret reference. Never put the token value in the file, command line, report or Git. The output
root must be outside the repository and is forced to mode `0700`; files are mode `0600` and
write-once except for the monotonic Gateway cursor.

The runner accepts only official bot authentication. Its REST catalogue is a finite GET-only map;
it has no write endpoint. Gateway output is limited to protocol identify, resume and heartbeat
controls. A user token or self-bot is unsupported.

Live exact-scope mode reads each admitted channel by ID. It does not call guild-wide channel or
active/archived-thread discovery; every admitted thread therefore needs its own explicit ID. Guild
identity, roles, optionally authorized members/events and optionally authorized audit logs remain
guild-scoped facts under the separate one-guild authority.

## Provider-free preflight

```bash
uv sync --frozen
uv run pytest -q \
  tests/connectors/test_discord_native_contracts.py \
  tests/connectors/test_discord_native_ingestion.py \
  tests/scripts/test_discord_live_qualification.py
uv run ruff check src/fyralis/connectors/discord \
  scripts/run_discord_live_qualification.py \
  tests/scripts/test_discord_live_qualification.py
uv run mypy --strict src/fyralis/connectors/discord \
  scripts/run_discord_live_qualification.py
```

A failure blocks live use. Passing proves only local guard, custody, replay and restart behavior.

## Authorized live command

Set the configured secret-reference environment variable through the approved secret mechanism.
Then, only after reviewing the exact config and authorization, run:

```bash
uv run python scripts/run_discord_live_qualification.py \
  --configuration /protected/discord-qualification.json \
  --output-root /protected/discord-qualification-output \
  --acknowledge-live-read
```

Without `--acknowledge-live-read`, the runner stops before secret lookup or REST/Gateway client
construction. Disabled, broad-permission, in-repository, symlinked or malformed inputs also stop
before provider construction.

The runner replays any custodied REST prefix, makes only missing reads and seals the snapshot. It
then resumes or identifies one bounded Gateway session. Every REST body and every Gateway control
or dispatch frame enters raw V3 custody before strict parsing. REST permission failures become
explicit inaccessible dispositions where permitted; absence is not deletion. A 429 remains a
typed retry observation and does not advance the REST journal. Gateway cursor advancement occurs
only after custody and parsing. Restart reuses completed REST custody and rebuilds the Gateway
cursor from exact frames before provider continuation.

## Provider-off replay

Remove the secret from the environment and run:

```bash
uv run python scripts/run_discord_live_qualification.py \
  --configuration /protected/discord-qualification.json \
  --output-root /protected/discord-qualification-output \
  --replay-only
```

Replay constructs no provider client. It must reproduce the normalized REST result and Gateway
cursor exactly and leave the content-free receipt byte-identical. Raw provider content remains only
in the protected external root. The receipt contains hashed identities, profile/configuration
digests, counts, disposition totals and negative claims; it contains no token, company content or
provider display names.

## Stop conditions and remaining live gates

Stop on identity, guild, channel, intent, profile/configuration, byte, cursor or sequence mismatch;
unexpected opcode/event; permission broadening; provider writes; credential/content logging; or
artifact conflict. Preserve the protected failure bundle.

A bounded successful run does not prove provider-wide inventory, history before the admitted
window, inaccessible resources, attachment/media bodies, complete deletion truth, sustained
Gateway ownership, load/capacity, production secret rotation, deployment, canonical Evidence
promotion or operational reliability. Record live permissions, schemas, actual rate headers,
reconnect/resume behavior and permission narrowing in the shared report/receipt format. Any durable
runtime composition or ownership change requires a separate reviewed change.
