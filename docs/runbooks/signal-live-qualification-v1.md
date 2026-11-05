# Signal unofficial linked-device qualification runner

This runbook covers one bounded qualification of Fyralis's explicitly unofficial `signal-cli`
0.14.x linked-device source. It is native, not MCP, and is not official Signal support. The runner
only receives an exact operator-declared number of post-link JSON-RPC notifications through a local
Unix socket. It does not link a device, download attachments, enable automatic read receipts, write
canonical Evidence, call a model or activate production.

## Hard external gate

Do not run this against Signal until the named account owner has approved the exact account ACI,
linked-device side effects, event window, protected state/artifact locations and participating
content. Use a disposable consenting account for first qualification. The command acknowledgements
record operator intent; they do not create consent or make the independent bridge official.

Receiving on a linked device can update local bridge state and may emit protocol delivery receipts.
It can also consume messages from Signal's bounded offline delivery horizon. A failed or interrupted
run therefore cannot be restarted as if the provider stream had a durable cursor.

## Protected configuration and state

Create one mode-`0600` `SignalNativeAuthorityV1` JSON file. It remains disabled by default until the
owner reviews it. It must bind exactly one owner-approved account ACI, owner principal, source and
installation generation, exact `signal-cli` 0.14.6-or-newer 0.14.x version and executable SHA-256,
local Unix socket, hard event/byte bounds, and an environment-variable reference to the already-
linked bridge state. The lower bound is required because this runner selects the single account by
ACI. The file contains no state path contents, account keys, link URI or other secret value.

Representative shape:

```json
{
  "schema_version": "signal-native-authority-v1",
  "enabled": false,
  "tenant_id": "tenant-approved",
  "source_instance_id": "signal:owner-approved-account",
  "connector_installation_id": "signal-owner-approved-account",
  "installation_generation": 1,
  "account_aci": "11111111-1111-4111-8111-111111111111",
  "account_owner_principal_id": "principal:approved-owner",
  "account_wide_collection_approved": true,
  "bridge_kind": "unofficial_signal_cli_json_rpc",
  "bridge_version": "0.14.9",
  "bridge_executable_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "unix_socket_path": "/run/user/1000/fyralis-signal/signal-cli.sock",
  "local_state_directory_reference": {
    "variable_name": "FYRALIS_SIGNAL_STATE_DIRECTORY"
  },
  "receive_mode": "manual_subscription",
  "attachment_policy": "metadata_only",
  "bridge_attachment_downloads_disabled": true,
  "automatic_read_receipts_disabled": true,
  "protocol_delivery_receipts_may_be_emitted": true,
  "include_view_once_content": false,
  "include_story_content": false,
  "maximum_event_bytes": 1048576,
  "maximum_events_per_run": 100
}
```

Replace every synthetic identity and digest, review the exact bytes, then set `enabled` to `true`.
Keep the bridge-state directory, socket parent and output root outside the checkout at mode `0700`.
The configuration and emitted JSON artifacts must be mode `0600`. The socket path must not already
exist; the supervised daemon must create it at mode `0600`.

## Provider-free preflight

From the repository root, with no Signal state reference exported, run:

```bash
uv run pytest -q \
  tests/scripts/test_signal_live_qualification.py \
  tests/connectors/test_signal_native_ingestion.py
uv run ruff check \
  scripts/run_signal_live_qualification.py \
  tests/scripts/test_signal_live_qualification.py
uv run mypy --strict scripts/run_signal_live_qualification.py
```

The runner tests use only checked-in synthetic receive notifications. They prove that missing
acknowledgements, disabled/unprotected configuration, mismatched executable digest and an unsealed
restart boundary construct no live daemon/client. They do not prove real bridge compatibility.

## One bounded live capture

Prepare the already-linked state and capture roots without putting either in the repository:

```bash
install -d -m 700 /home/operator/fyralis-signal/state
install -d -m 700 /home/operator/fyralis-signal/results/qualification-001
install -d -m 700 /run/user/1000/fyralis-signal
chmod 600 /home/operator/fyralis-signal/signal-authority.json
export FYRALIS_SIGNAL_STATE_DIRECTORY=/home/operator/fyralis-signal/state
```

Replace `1000` with the approved operator UID and make the configured socket match that protected
runtime directory. The configured Unix socket must be under `/run` or `/var/run`. Then request an
exact finite event count:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_signal_live_qualification.py \
  --configuration /home/operator/fyralis-signal/signal-authority.json \
  --executable /home/operator/fyralis-signal/runtime/signal-cli \
  --output-root /home/operator/fyralis-signal/results/qualification-001 \
  --event-count 10 \
  --acknowledge-unofficial-signal-cli \
  --acknowledge-linked-device-side-effects \
  --acknowledge-live-read
```

Only after every gate passes, the runner verifies the executable digest and reported version,
constructs a scrubbed supervised daemon with manual receive mode, waits for the protected Unix
socket, and subscribes for the one configured ACI. Its fixed command disables attachment, avatar,
sticker and story downloads, suppresses receive stdout and never supplies
`--send-read-receipts`. Each exact notification enters protected external checkpoint custody and
the existing raw V3 custody/parser boundary before normalized output is written.

The runner emits only safe status text. Raw and normalized event artifacts contain approved content
and remain under the protected external root. `qualification-receipt.json` contains only identities
as digests, counts, event kinds/digests, explicit false completeness claims and false activation,
write, model and Think claims.

## Fail-closed restart and provider-off replay

`signal-cli` Unix-socket receive notifications do not supply a durable provider cursor, and daemon
restart can lose its in-memory delivery horizon. If a run stops after any event is custodied but
before the capture is sealed, preserve that root as failure evidence and start the next live attempt
with a new output root. The runner rejects reuse before state lookup, process construction or socket
construction. This is an explicit fail-closed restart boundary, not resume support.

For a sealed run, remove state availability and replay without constructing the executable, daemon
or socket:

```bash
unset FYRALIS_SIGNAL_STATE_DIRECTORY
PYTHONPATH=src:. .venv/bin/python scripts/run_signal_live_qualification.py \
  --configuration /home/operator/fyralis-signal/signal-authority.json \
  --executable /home/operator/fyralis-signal/runtime/signal-cli \
  --output-root /home/operator/fyralis-signal/results/qualification-001 \
  --event-count 10 \
  --replay-only
```

Replay verifies the sealed capture, strictly reparses the custodied bytes and must reproduce the
normalized artifacts and content-free receipt byte-for-byte.

## Passing result and remaining live-only gates

Provider-free readiness passes when the focused tests, strict type/lint checks and replay fixture
prove the guarded construction order, protected modes, fixed privacy command, raw-before-parse
custody, fail-closed interrupted boundary and deterministic provider-off replay.

Actual linking is deliberately outside this runner. A later explicitly authorized live test must
still prove exact 0.14.x compatibility, account identity, real socket permissions/readiness,
message/edit/delete/reaction/quote/receipt/group behavior, offline loss, unlink/revocation, daemon
failure, rate/load behavior and sealed-sender observations. Pre-link history, provider/account
inventory, deletion completeness, contact/profile inventory, group-membership inventory, attachment
content, durable restart, canonical promotion, deployment and production operation remain false or
unqualified.
