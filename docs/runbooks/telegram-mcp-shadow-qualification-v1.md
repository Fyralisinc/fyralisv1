# Telegram MCP shadow qualification V1

This runbook compares the reviewed community MCP server with the existing disposable-account TDLib
qualification. It does not activate MCP, write Telegram, create Evidence or invoke a model.

## Fixed boundary

- Server: `https://github.com/chigwell/telegram-mcp`
- Git commit: `0246df8c3c99818d68f50e8591b2d3dda8363f81`
- Release: `2.0.1`
- Transport: `http://127.0.0.1:<private-port>/mcp`
- Protocol: standard MCP `initialize` followed by `tools/list`
- Tools: `get_me`, `list_chats`, `get_messages`, `get_messages_after`, `wait_for_events`
- Chat allowlist: exactly the selected chat IDs in the protected native Telegram configuration

Do not install `telegram-mcp` by PyPI name. That name is also used by a different project.

## One-time Telethon authorization

TDLib session files cannot be reused. Clone the reviewed commit outside the Fyralis repository,
create an isolated environment from its lock, and run its `telegram-mcp-generate-session` command.
Authorize the same disposable Telegram account by QR or phone/code/2FA. Store the resulting session
string in a mode-0600 secret file outside Git; do not paste it into shell history, configuration,
receipts or chat.

The server process receives Telegram API ID/hash and the protected session through its environment.
It must also receive:

```text
TELEGRAM_EXPOSED_TOOLS=read-only
TELEGRAM_ALLOWED_CHAT_IDS=<exact comma-separated selected IDs>
TELEGRAM_TRANSCRIBE=off
MCP_TRANSPORT=http
MCP_HOST=127.0.0.1
MCP_PORT=<private loopback port>
```

Start it from the reviewed checkout. Never expose the HTTP port to another host; this server has no
independent production authorization boundary and the Telegram session retains account authority.

## Comparison order

1. Do not mutate the selected Telegram chats.
2. Run a fresh native TDLib qualification and provider-off replay.
3. Create a protected `TelegramMcpInstallationAuthorityV1` using the same native configuration,
   account, selected chats and generation, the loopback URL, source commit and selected-profile
   digest from `telegram_mcp_source_lock_v1.json`.
4. Run discovery:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_telegram_mcp_live_qualification.py discover \
  --configuration /protected/telegram-mcp-authority.json \
  --output-root /protected/telegram-mcp-qualification \
  --server-checkout /protected/chigwell-telegram-mcp
```

5. Run bounded capture and comparison:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_telegram_mcp_live_qualification.py capture \
  --configuration /protected/telegram-mcp-authority.json \
  --output-root /protected/telegram-mcp-qualification \
  --server-checkout /protected/chigwell-telegram-mcp \
  --native-output-root /protected/fresh-tdlib-qualification \
  --acknowledge-live-read
```

Each capture output root is single-use. If capture fails after custody, preserve that directory as
failed evidence and choose a fresh output root; never append a retry to sealed exchanges.

6. Stop the MCP server and remove all Telegram/MCP credential variables. Run the same command with
   stage `replay-only` and without `--acknowledge-live-read`. It must reproduce the receipt without
   opening a client.

## Decision rule

The receipt is capability-specific. Matching selected chats and message coordinates can support a
later bounded-read decision, but cannot transfer raw provider custody or lifecycle ownership.
The comparison converts only valid TDLib server message IDs to their MTProto representation by
shifting right 20 bits; a TDLib local/non-server ID fails closed.
`wait_for_events` remains only a wake-up hint because its sequence log is process-local and contains
no edit/delete/revocation truth. TDLib stays active until a separate reviewed cutover explicitly
changes one operation. If the live comparison is incomplete or worse, delete the shadow path and
keep TDLib.

## Live edit/delete canary result

On 2026-11-05, a separate synthetic canary used the existing seeder bot to create one new message in
the selected disposable People Ops group while the pinned MCP server remained read-only. The canary
then edited and deleted only that message.

- creation emitted one `wait_for_events` event and was visible through `get_messages_after`;
- editing emitted no event, but an exact reread returned the revised text and a non-null `edited`
  timestamp;
- deletion emitted no event, and an exact reread returned no record for the message; and
- no deletion tombstone, deletion time or deletion actor was returned.

This proves that polling can reconcile current edited content, but the MCP event feed cannot wake a
worker for edits. A missing message after deletion is not authoritative deletion truth because the
same absence can result from access loss, incomplete traversal or history behavior. TDLib therefore
retains edit/delete lifecycle ownership. The protected receipt is outside Git at
`telegram/mcp-shadow/lifecycle-001/lifecycle-receipt.json`, SHA-256
`dd9adc47e67ca1aaed5e8d4fb3db50cec0da4d7c02b8ed76f4f585bd4e3fb4bd`.
