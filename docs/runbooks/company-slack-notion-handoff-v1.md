# Company Slack/Notion trial handoff

This is the complete operator path for one isolated company-data trial: credentials, inventory,
reviewed scope, sealed Slack/Notion capture, canonical Evidence and actor/container grounding,
Think preflight, and an optional full live Think drain. The onboarding web UI is not required.

The path is ready for a controlled trial, not production serving. It has no mutable access overlay,
continuous sync, delete/edit reconciliation, multi-tenant database, hosted secret manager, or
automatic data deletion. Company consent, workspace access, model-data-egress permission and the
credentials described below are inputs the repository cannot manufacture.

For the short human-only credential procedure, give the tester
`docs/runbooks/tester-slack-notion-credentials-v1.md`. The remainder of this runbook is for the
operator or automation agent.

## 1. What the tester must obtain

The tester needs all of the following before capture:

1. Written authority to read the selected Slack conversations and Notion pages and, before Think,
   to send their contents to the configured model provider.
2. Permission to create/install a Slack app in the target workspace, or help from a Slack owner or
   admin who has that permission.
3. A Slack **User OAuth Token** beginning with `xoxp-`. A bot token beginning with `xoxb-` is not
   sufficient for the requested private-channel and DM path. This token sees only conversations the
   consenting Slack user can see; it does not grant administrator-wide access to other users' DMs.
4. Notion Workspace Owner access to create an internal connection, or an installation access token
   provided privately by that owner. The connection needs `Read content`; user information without
   email is recommended so actor labels can be read. It does not need Insert or Update content.
5. The Notion pages/databases shared with that connection. Sharing a parent grants the connection
   access to its children, but select the actual pages to ingest from Fyralis's discovered inventory.
6. Docker, GPG, Python 3.12 and `uv` on the test host. A live Think drain additionally requires an
   installed and authenticated `codex` CLI account that is authorized for the company data and
   model spend.
7. Enough protected local disk for raw replies, normalized spools, receipts and database storage.
   The doctor defaults to 20 GiB free; raise the requirement when the export/corpus is larger.
8. A retention deadline and authority to delete the disposable database and trial directory.

Official setup references: [Slack OAuth and user tokens](https://api.slack.com/authentication/oauth-v2),
[Slack token types](https://api.slack.com/concepts/token-types), and
[Notion internal connections](https://developers.notion.com/guides/get-started/internal-connections).

## 2. Prepare the repository and protected workspace

Run from the repository root:

```bash
unset VIRTUAL_ENV
command -v uv
uv sync --frozen --all-groups
install -d -m 700 /home/tester/fyralis-company-trial
```

Install `uv` from its [official installation documentation](https://docs.astral.sh/uv/getting-started/installation/)
if `command -v uv` prints nothing.
Unsetting a virtualenv inherited from another checkout is required: otherwise `uv build` can select
that foreign environment even though this repository's `.venv` is complete.

Replace `/home/tester/fyralis-company-trial` everywhere below with an absolute directory owned only
by the tester and outside the Git checkout. Do not use a synced/shared folder. Do not put any token,
client secret, database URL, company export, capture, or receipt in the repository.

## 3. Create the Slack app and obtain the Slack token

1. Open `https://api.slack.com/apps`, choose **Create New App**, then **From an app manifest**.
2. Select the target company workspace and paste
   `docs/examples/slack-company-trial-app-manifest.json`.
3. Review the ten read-only **User Token Scopes**. The manifest creates no bot scope, event
   subscription, Socket Mode connection, slash command or write permission.
4. Choose **Install to Workspace** (or **Reinstall to Workspace** after any scope change) and approve
   as the consenting tester.
5. In **OAuth & Permissions**, copy the **User OAuth Token** beginning `xoxp-`. Do not copy a Bot User
   OAuth Token. If Slack policy requires admin approval, the workspace owner must approve this exact
   app and scopes before the token exists.

No bot invitation is required. Public channels are available according to the user-scope behavior;
private channels and DMs are limited to those visible to the consenting user. A single consenting
user cannot expose DMs between other employees.

## 4. Create the Notion connection and obtain the Notion token

1. In the target Notion workspace, press **Ctrl+K** (or **Cmd+K** on macOS), search for
   **Connections**, open it, and choose **New connection**. Name it `Fyralis Company Trial` and
   select the target workspace when prompted.
2. In **Configuration**, enable only **Read content** and the minimum approved user-information
   capability. Copy the **Installation access token**.
3. In the connection's **Content access** tab choose **Edit access**, then add the approved root
   pages/databases. Alternatively, on each root page use **••• → Connections / Add connections** and
   select `Fyralis Company Trial`. A newly created connection has no page access until this is done.

The connection is Notion's bot identity, but the tester never creates or invites individual users.
Sharing one approved parent covers descendants. Do not share an entire workspace unless that exact
scope is approved.

## 5. Paste tokens into hidden prompts, not files

The following commands echo neither token. They encrypt provider tokens with GPG/AES-256 into one
mode-0600 vault. Choose a strong vault passphrase; it is prompted and is never written by Fyralis.

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py store \
  --provider slack \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py store \
  --provider notion \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py check \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg
```

Never pass provider tokens as CLI arguments, paste them into chat, put them in JSON/`.env`, or commit
the vault. If a token was exposed, revoke/refresh it at the provider and create a fresh vault and
installation generation.

## 6. Discover and select exact resources

Discovery is read-only and writes protected, token-free inventories:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_company_trial_handoff.py discover \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg \
  --output-directory /home/tester/fyralis-company-trial/inventory \
  --acknowledge-live-provider-read
```

Review `inventory/slack-inventory.json` and `inventory/notion-inventory.json` with the company
representative. Copy only approved Slack `conversation_id` values and Notion `page_id` values into
the next command. Repeat each ID option as needed. `1.000000` requests all API-visible Slack history;
use `<unix-seconds>.000000` for an approved later boundary.

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_company_trial_handoff.py configure \
  --slack-inventory /home/tester/fyralis-company-trial/inventory/slack-inventory.json \
  --notion-inventory /home/tester/fyralis-company-trial/inventory/notion-inventory.json \
  --slack-conversation-id C_APPROVED_ONE \
  --slack-conversation-id D_APPROVED_DM \
  --notion-page-id aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa \
  --tenant-id company-trial-unique-name \
  --slack-oldest-timestamp 1.000000 \
  --output-directory /home/tester/fyralis-company-trial/selected
```

The generated configurations are deliberately disabled. Review their exact workspace IDs,
conversation/page allowlists and tenant. Then activate immutable copies:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_company_trial_handoff.py activate \
  --slack-input /home/tester/fyralis-company-trial/selected/slack-installation.json \
  --notion-input /home/tester/fyralis-company-trial/selected/notion-installation.json \
  --output-directory /home/tester/fyralis-company-trial/active \
  --acknowledge-company-read
```

Configuration defaults are the large-corpus values: four independent Slack workers, two
independent Notion-root workers, one shared 350 ms minimum Notion request interval, and the existing
contract maxima of 10,000,000 Slack messages and 10,000,000 Notion blocks/requests. Pagination
within each resource stays sequential. These bounds fail closed rather than silently truncate; they
are resource-safety ceilings, not trial sampling or model-call limits.

## 7. Start and migrate the disposable database

Use this exact locally qualified image. Choose an unused loopback port and a new container name.

```bash
docker run --detach \
  --name fyralis-company-trial-db \
  --publish 127.0.0.1:55432:5432 \
  --tmpfs /var/lib/postgresql/data:rw,noexec,nosuid,size=40g \
  --env POSTGRES_USER=fyralis_trial \
  --env POSTGRES_PASSWORD=synthetic-local-only \
  --env POSTGRES_DB=fyralis_trial \
  pgvector/pgvector:0.8.6-pg16-bookworm@sha256:eac621400b7b7ff52493883e41e930e3d104695fea5b68cc0c42370cf7880067

export FYRALIS_TRIAL_DATABASE_URL='postgresql://fyralis_trial:synthetic-local-only@127.0.0.1:55432/fyralis_trial'
FYRALIS_DATABASE_URL="$FYRALIS_TRIAL_DATABASE_URL" \
  PYTHONPATH=src:. .venv/bin/python scripts/migrate.py
```

This tmpfs database disappears when the container is removed. Increase the tmpfs size for a larger
corpus; the host must actually have that memory/swap capacity. For a disk-backed disposable run,
use an approved encrypted volume instead.

## 8. Run the handoff doctor

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_company_trial_handoff.py doctor \
  --slack-configuration /home/tester/fyralis-company-trial/active/slack-installation.json \
  --notion-configuration /home/tester/fyralis-company-trial/active/notion-installation.json \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --trial-root /home/tester/fyralis-company-trial/data \
  --minimum-free-gib 20 \
  --require-live-think
```

Proceed only when the single JSON result contains `"status":"ready"`. The doctor proves exact
migrations, pgvector 0.8.6, an empty database, official provider origins, both encrypted credentials,
protected storage, disk headroom and the requested model executable. Provider identity and selected
resource access are then proven by capture itself.

## 9. Capture Slack and Notion

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py capture-normalize \
  --source slack \
  --configuration /home/tester/fyralis-company-trial/active/slack-installation.json \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg \
  --capture-root /home/tester/fyralis-company-trial/data/slack-capture \
  --spool-root /home/tester/fyralis-company-trial/data/slack-spool

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py capture-normalize \
  --source notion \
  --configuration /home/tester/fyralis-company-trial/active/notion-installation.json \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg \
  --capture-root /home/tester/fyralis-company-trial/data/notion-capture \
  --spool-root /home/tester/fyralis-company-trial/data/notion-spool
```

Each command is restartable. Rerun it after success: a sealed rerun verifies custody/spool bytes and
makes no provider request or credential lookup.

### Large Slack-history fallback

If Slack's app/rate tier makes API backfill impractical, request an authorized Slack export from the
company. Extract it beneath the protected trial directory; do not alter its `channels.json`, channel
directories or day files. The existing allowlist still controls which channels enter custody:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py capture-normalize-slack-export \
  --configuration /home/tester/fyralis-company-trial/active/slack-installation.json \
  --export-root /home/tester/fyralis-company-trial/slack-export \
  --capture-root /home/tester/fyralis-company-trial/data/slack-capture \
  --spool-root /home/tester/fyralis-company-trial/data/slack-spool
```

Use a fresh Slack capture/spool root when switching between API and export authority. Standard
exports may omit private channels or DMs; record that coverage limitation instead of claiming a full
workspace history.

## 10. Import both frozen sources and verify replay

Do not run Think or import one source early. Import the two completed spools together:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py import \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --input /home/tester/fyralis-company-trial/data/slack-capture /home/tester/fyralis-company-trial/data/slack-spool \
  --input /home/tester/fyralis-company-trial/data/notion-capture /home/tester/fyralis-company-trial/data/notion-spool \
  --output /home/tester/fyralis-company-trial/data/import.json \
  --max-observations 10000000 \
  --max-evidence 20000000 \
  --cohort-size 25 \
  --assimilation-batch-size 5 \
  --import-workers 4
```

Do not provide a grounding catalog unless the company has approved exact, unambiguous business
entities. Container and source-scoped actor Objects are created without it. Repeat the exact import
before Think and require identical receipt bytes. Never repeat import after a route has published.

## 11. Freeze the full Think plan

```bash
IMPORT_SHA256="$(sha256sum /home/tester/fyralis-company-trial/data/import.json | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py think-preflight \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --import-receipt /home/tester/fyralis-company-trial/data/import.json \
  --import-receipt-sha256 "$IMPORT_SHA256" \
  --output /home/tester/fyralis-company-trial/data/think-preflight.json \
  --batch-size 5 \
  --prompt-character-limit 60000
```

Preflight covers every pending route and fails before model calls if any exact batch cannot fit. It
contains a conservative `physical_call_ceiling` for the full plan. A partial or resumed execution
continues to acknowledge that same frozen-plan ceiling while its receipt records the smaller
maximum possible for that particular run. There is no trial-only 1/5/25
stage limit in the active handoff path.

## 12. Run full live Think only after company/model approval

Authenticate the `codex` CLI using the tester's approved account before this step. Do not run a
provider-free `no_change` batch on company data: it would deliberately publish that batch without
semantic State. Instead, review the complete preflight, confirm cost/data-egress authority, then
acknowledge its exact worst-case ceiling:

```bash
PREFLIGHT_SHA256="$(sha256sum /home/tester/fyralis-company-trial/data/think-preflight.json | cut -d' ' -f1)"
PHYSICAL_CALL_CEILING="$(PYTHONPATH=src:. .venv/bin/python -c 'import json; print(json.load(open("/home/tester/fyralis-company-trial/data/think-preflight.json"))["physical_call_ceiling"])')"

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py think-live-codex \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --preflight-receipt /home/tester/fyralis-company-trial/data/think-preflight.json \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --output /home/tester/fyralis-company-trial/data/think-live.json \
  --acknowledge-external-model-data-egress \
  --acknowledge-physical-call-ceiling "$PHYSICAL_CALL_CEILING"
```

Omitting `--batch-limit` processes every pending frozen batch through the repository's existing
fixed-count Think workflow. `--batch-limit N` is an optional operator-requested partial drain, not a
hidden product cap; when used or when resuming, continue to acknowledge the unchanged full-plan
`physical_call_ceiling` from preflight. The execution receipt separately reports the smaller
maximum for batches selected in that invocation. A failed,
retryable or unaccounted batch stops with a content-free receipt and restartable database state.

## 13. Handoff success and cleanup

The test is complete only when both captures are sealed with reviewed coverage, import/replay match,
preflight is accepted, and the live receipt accounts for every selected batch/call and reports zero
remaining planned batches. Preserve content-free receipts needed for review. At the retention
deadline, remove the exact disposable container and protected trial directory under the company's
approved destruction procedure; do not reuse credentials or the tenant database for another company.

For recurring/production use, replace this encrypted local vault and operator lane with the approved
hosted OAuth applications, managed secret store, production S3/Kafka custody, access overlays,
continuous reconciliation and deployed Think roles. This handoff deliberately does not claim those
production gates.
