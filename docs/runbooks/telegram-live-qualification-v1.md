# Telegram live qualification runner

This runbook covers one bounded, read-only Telegram qualification using Fyralis's digest-pinned
official TDLib owner. The capture command is one command after the account's one-time TDLib session
has been authorized and the selected-dialog installation has been reviewed. It is not a bot, an
ad-hoc export, a model route or a production claim.

## Hard external gate

Do not run this against Telegram until the named tester has current Telegram terms authority for
the test and the participating human account has explicitly consented. Company content additionally
requires the plan's continued-consent/legal decision. The command flags record an operator's
acknowledgement; they do not manufacture that authority.

The live command never activates Evidence, indexes or Think. It reads only the finalized selected
dialogs and writes protected local qualification artifacts.

## One-time prerequisites

1. Build/export the pinned Linux AMD64 `libtdjson.so` using
   `deploy/telegram/tdlib/Dockerfile` and `deploy/telegram/tdlib/lock.json`. Its digest/version must
   match `deploy/telegram/tdlib/native-pin-linux-amd64.json`.
2. Create a Telegram API application at `my.telegram.org` and obtain its numeric API ID and API
   hash.
3. Create three secret values outside the repository: API ID, API hash and a high-entropy database
   encryption key. Expose them only through the environment variable names recorded in the
   configuration.
4. Write one mode-`0600` `TelegramOnboardingAuthorityV1` JSON file containing tenant/source/install
   generation, owner principal and the three environment-variable references. It contains no
   secret values.
5. Run the loopback onboarding command below. Keep its session root private and persistent.

## One-command onboarding

Expose the three referenced secrets only to the process, then start the local operator page:

```bash
PYTHONPATH=src:. .venv/bin/fyralis telegram-onboarding \
  --authority /home/operator/fyralis-telegram/telegram-authority.json \
  --library /home/operator/fyralis-telegram/runtime/libtdjson.so \
  --native-pin deploy/telegram/tdlib/native-pin-linux-amd64.json \
  --session-root /home/operator/fyralis-telegram/session \
  --output /home/operator/fyralis-telegram/telegram-installation.json \
  --application-version fyralis-v1-qualification
```

Open `http://127.0.0.1:8789`, connect with QR or phone/code/2FA, review the exact human account and
visible dialog inventory, then select chats. Groups, supergroups, channels and archived chats are
selected by default; DMs are off until explicitly authorized and secret chats cannot be selected.
Every selected non-private dialog requires an audience principal. Activation also requires an
explicit acknowledgement of current Telegram terms/participant authority.

The browser status endpoint redacts the ephemeral QR login link. The no-cache operator page exposes
that link only while Telegram is waiting for QR authorization. The output is created mode `0600`,
contains only secret references and cannot overwrite different bytes. A changed account, scope or
generation therefore requires a new reviewed output path.

The resulting installation is a mode-`0600` JSON serialization of
`TelegramInstallationConfigV1`. It contains references such as:

```json
{
  "api_id_reference": {"variable_name": "FYRALIS_TELEGRAM_API_ID"},
  "api_hash_reference": {"variable_name": "FYRALIS_TELEGRAM_API_HASH"},
  "session_encryption_key_reference": {"variable_name": "FYRALIS_TELEGRAM_SESSION_KEY"}
}
```

It also binds the trusted account user ID, owner principal, selected dialog IDs/kinds, explicit DM
consent and non-private dialog audiences. Do not place secret values in that file.

## One-command capture

Prepare protected external paths and inject the three referenced secrets:

```bash
install -d -m 700 /home/operator/fyralis-telegram/session
install -d -m 700 /home/operator/fyralis-telegram/results
chmod 600 /home/operator/fyralis-telegram/telegram-installation.json
export FYRALIS_TELEGRAM_API_ID='numeric-api-id'
export FYRALIS_TELEGRAM_API_HASH='api-hash'
export FYRALIS_TELEGRAM_SESSION_KEY='high-entropy-session-key'
```

Then run from the repository root:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_telegram_live_qualification.py \
  --configuration /home/operator/fyralis-telegram/telegram-installation.json \
  --library /home/operator/fyralis-telegram/runtime/libtdjson.so \
  --native-pin deploy/telegram/tdlib/native-pin-linux-amd64.json \
  --session-root /home/operator/fyralis-telegram/session \
  --output-root /home/operator/fyralis-telegram/results/qualification-001 \
  --application-version fyralis-v1-qualification \
  --max-pages 100000 \
  --acknowledge-telegram-terms \
  --acknowledge-live-read
```

The parent process accepts only an official-owner handshake matching the native pin. It checks that
the encrypted session is already `ready`, verifies the exact configured human account, drains one
bounded update batch and the complete selected history of every configured dialog, and checkpoints
each exact authority-bound raw page before moving its cursor. A restart resumes completed pages.
It then seals the capture, normalizes only from those bytes and writes a content-free receipt.

The session and output roots must be outside the repository and mode `0700`. Captured and normalized
files contain company content and must remain protected.

## Provider-off replay

After capture, remove the secrets and replay without starting TDLib:

```bash
unset FYRALIS_TELEGRAM_API_ID FYRALIS_TELEGRAM_API_HASH FYRALIS_TELEGRAM_SESSION_KEY
PYTHONPATH=src:. .venv/bin/python scripts/run_telegram_live_qualification.py \
  --configuration /home/operator/fyralis-telegram/telegram-installation.json \
  --library /home/operator/fyralis-telegram/runtime/libtdjson.so \
  --native-pin deploy/telegram/tdlib/native-pin-linux-amd64.json \
  --session-root /home/operator/fyralis-telegram/session \
  --output-root /home/operator/fyralis-telegram/results/qualification-001 \
  --application-version fyralis-v1-qualification \
  --replay-only
```

Replay verifies the seal and must reproduce `qualification-receipt.json` byte-for-byte without a
credential lookup, TDLib owner or Telegram request.

## Passing result and remaining gates

A provider test passes this runner gate only when the official session starts/restarts, the trusted
account matches, every selected history reaches a terminal page, the receipt counts/digests match
the approved selection, normalization succeeds and provider-off replay is identical. The command
prints `credential_logged=false` and the receipt keeps Telegram writes, database writes, model
egress, Think and production qualification false.

Separately test edits, deletes, topics, replies, albums/media, reactions/polls and access narrowing
through the already implemented lifecycle/retrieval gates. Current terms, rate/flood-wait behavior,
session revocation and real provider completeness remain TG-test-live facts. No Telegram content may
reach Think until the stronger legal/continued-consent gate is explicitly satisfied.

## Native restoration verification — 2026-11-06

Official pinned TDLib remains the sole Telegram acquisition boundary. The frozen source contains
no Telegram source-MCP runner/runtime/configuration to retire; the separately preserved MCP
reference branch and all historical reports, receipts and migrations remain evidence. No runtime,
schema, configuration or deployment pin changed in this verification. The source-local native-only
regression guard rejects source-MCP and alternate client imports in Telegram source/app/scripts/tests.

The focused Telegram suite and Linux AMD64 build-contract tests produced 81 passes, zero assertion
failures and 11 PostgreSQL setup errors. The missing prerequisite is the local PostgreSQL socket or
`FYRALIS_TEST_ADMIN_DSN`; governed durable recovery, lifecycle heads, entitlement/context and
canonical projection cases remain unverified in this checkout. Authorization, bounded inventory
and history, exact custody, native new/edit/delete translation, process/session-path restart, media
identity and parking pass provider-free. Both native edit update forms now explicitly prove exact
update plus rehydrated `getMessage` custody. Credential-off replay now explicitly removes all three
credential references and rejects credential lookup or owner creation.

The final changed-test/build-contract rerun passes 16 tests; scoped Ruff and affected strict mypy
pass (27 files, `MYPYPATH=src:. --explicit-package-bases --follow-imports=silent`). Ordinary mypy
import traversal remains non-green on existing shared/helper errors and missing `docx` stubs.
The three build-contract tests validate the qualified Linux AMD64 recipe and exact artifact pin;
they do not rebuild the image or execute the real library. The historical native build and bounded
live qualification remain separate records. No live credential/provider/model call was made here,
and no production/deployment execution or multi-OS claim follows from this run.

See [the native Telegram plan, section 19](../plans/fyralis-v1-telegram-ingestion-plan.md#19-native-restoration-verification--2026-11-06)
for the complete requirement/path/proof and preservation inventory. Shared learning records and
global MCP cleanup belong to the integration owner (`SHARED-SEAM`); no shared runtime edit is needed
for this source.
