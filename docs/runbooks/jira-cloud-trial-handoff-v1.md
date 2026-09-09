# Jira Cloud trial handoff — Project-scoped provider and provider-free flow

- **Implemented boundary:** JIRA-T1 through JIRA-T5: protected credential/discovery, bounded
  issue/comment capture, V2 normalization, canonical import, exact grounding, Think preflight and
  provider-free scripted Think, plus a controlled synthetic scale rehearsal
- **Live-provider status:** small owner-sandbox canary passed through read-only discovery, sealed
  capture/normalization, canonical import, exact grounding and provider-free Think
- **Current stop:** one of nine frozen batches completed with zero external calls and zero State
  effects; bulk import/capture remains unrun and no live-model command is exposed here. See
  `docs/reports/jira-owner-sandbox-canary-v1-20260908.md`.

Use a dedicated Atlassian account that has read access only to the Projects approved for the trial.
Fyralis receives exactly that account's visibility. Never paste the API token or vault passphrase
into chat, a repository file, a command argument, shell history, logs, or an issue.

For the fixed disposable `ATL`/`OPS` owner sandbox, populate and verify Jira first with
[`jira-owner-sandbox-population-v1.md`](jira-owner-sandbox-population-v1.md). Population uses no
credential and does not authorize the later live read.

Jira may return CSV-imported comments with `author: null`. Fyralis preserves those unrestricted
comments as Evidence grounded to their exact Project and issue, but creates no Person Object or
actor binding for them. It never substitutes the importing account or an `Anonymous` pseudo-user.

## 1. Obtain an Atlassian API token

1. Sign in to the Atlassian account that will authorize the controlled Jira Cloud trial.
2. Open the Atlassian account security page and create an API token for this controlled trial.
3. Copy the token once. Do not place it in a source configuration: only the encrypted vault stores
   it.
4. Record the account email and exact Jira Cloud site origin, for example
   `https://example.atlassian.net`. The site must be HTTPS, end in `.atlassian.net`, and contain no
   path, query, fragment, user information, or non-default port.

API-token authentication is temporary trial machinery. A distributable Fyralis integration must
later use the separately qualified OAuth flow.

## 2. Store the token through hidden input

Choose an absolute protected directory outside the repository:

```bash
install -d -m 700 /home/tester/fyralis-jira-trial

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py store \
  --provider jira \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py check \
  --provider jira \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg
```

The prompt does not echo the token or passphrase. A successful check reports only
`jira=available`; the encrypted vault remains mode `0600` under a mode-`0700` directory.

## 3. Discover visible Projects

The following command makes read-only calls to the exact Jira Cloud site. Run it only after the
owner of that site has approved this account and provider read:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py discover \
  --site-url https://example.atlassian.net \
  --account-email tester@example.com \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg \
  --output-directory /home/tester/fyralis-jira-trial/discovered \
  --acknowledge-live-provider-read
```

This verifies the current account, paginates every Project visible to it, and writes the protected,
token-free `jira-inventory.json`. Review only its Project IDs, keys, names and types. Do not infer
that Projects absent from this inventory were deleted or do not exist.

## 4. Select exact Project IDs

Repeat `--project-id` for each approved ID from the inventory:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py configure \
  --inventory /home/tester/fyralis-jira-trial/discovered/jira-inventory.json \
  --project-id 10001 \
  --tenant-id tenant-company-trial \
  --account-email tester@example.com \
  --output-directory /home/tester/fyralis-jira-trial/selected
```

Selection outside the discovered inventory and an account email different from discovery fail
closed. The resulting `jira-installation.json` is protected and `enabled=false`.

## 5. Activate and diagnose the reviewed selection

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py activate \
  --input /home/tester/fyralis-jira-trial/selected/jira-installation.json \
  --output-directory /home/tester/fyralis-jira-trial/active \
  --acknowledge-company-read

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py doctor \
  --configuration /home/tester/fyralis-jira-trial/active/jira-installation.json \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg
```

The doctor reports only active/protected configuration, encrypted credential availability, provider
kind and selected Project count. It does not contact Jira, display the email/token, capture company
content, or prove live Jira compatibility.

## 6. Capture and normalize the exact selection

This is the first command that reads issue and comment content. For a real Jira site, run it only
after the JIRA-T6 company/site/account/Project/history and data-processing approvals are recorded.
Use absolute protected paths outside the repository:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py capture-normalize \
  --configuration /home/tester/fyralis-jira-trial/active/jira-installation.json \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg \
  --capture-root /home/tester/fyralis-jira-trial/capture \
  --spool-root /home/tester/fyralis-jira-trial/spool \
  --acknowledge-company-read

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py doctor \
  --configuration /home/tester/fyralis-jira-trial/active/jira-installation.json \
  --credential-vault /home/tester/fyralis-jira-trial/credentials.gpg \
  --capture-root /home/tester/fyralis-jira-trial/capture \
  --spool-root /home/tester/fyralis-jira-trial/spool
```

The final flag is an explicit acknowledgment that this command may read the reviewed company's Jira
content; without it, the command stops before constructing a client or making an HTTP request. The
capture authenticates the configured account, enforces exact Project IDs, bounds and paginates
issues/comments, and seals content-addressed raw custody before deterministic normalization. A
restart reuses verified durable pages. Restricted comments, empty bodies and unsupported ADF are
counted instead of guessed or partially admitted. The second doctor remains provider-free and must
report `capture=sealed` and `normalized=sealed`.

## 7. Prepare PostgreSQL and import canonical Evidence

Use an isolated trial database. This path needs the repository migrations, including pgvector:

```bash
export FYRALIS_TRIAL_DATABASE_URL='postgresql://fyralis_trial@127.0.0.1/fyralis_trial'

FYRALIS_DATABASE_URL="$FYRALIS_TRIAL_DATABASE_URL" \
  PYTHONPATH=src:. .venv/bin/python scripts/migrate.py

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py import \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --capture-root /home/tester/fyralis-jira-trial/capture \
  --spool-root /home/tester/fyralis-jira-trial/spool \
  --output /home/tester/fyralis-jira-trial/import.json \
  --assimilation-batch-size 10
```

The import re-verifies the sealed spool, writes one canonical Evidence item per admitted issue or
unrestricted comment, and creates exact source-scoped Jira Project, issue and account-ID actor
bindings. It writes a content-free V3 receipt. Repeating the command is idempotent. Keep the import
and preflight batch size identical and at least 2; configured size 1 is deliberately rejected before
Think can claim a route.

## 8. Freeze and review the Think preflight

```bash
IMPORT_SHA256=$(sha256sum /home/tester/fyralis-jira-trial/import.json | cut -d' ' -f1)

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py think-preflight \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --import-receipt /home/tester/fyralis-jira-trial/import.json \
  --import-receipt-sha256 "$IMPORT_SHA256" \
  --output /home/tester/fyralis-jira-trial/preflight.json \
  --batch-size 10 \
  --bootstrap-max-characters 20000
```

Preflight is provider-free and does not claim routes. It selects only the receipt's exact Jira
source instance, requires both resolved Project and issue commitments for every Evidence item,
checks mandatory bootstrap size, freezes exact batch membership and records the worst-case call and
token ceilings. It contains identifiers and counts but no issue/comment bodies. Review it before
running Think. The bootstrap default is 20,000 characters. If preflight reports that mandatory
context does not fit, do not bypass it or reduce captured content silently. Select an explicit
value no greater than the typed 100,000-character maximum, rerun preflight, and review the new
receipt. The owner-sandbox scale corpus required 25,000; that is evidence for that corpus, not a
new default.

## 9. Run provider-free scripted Think

```bash
PREFLIGHT_SHA256=$(sha256sum /home/tester/fyralis-jira-trial/preflight.json | cut -d' ' -f1)

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_handoff.py think-scripted \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --preflight-receipt /home/tester/fyralis-jira-trial/preflight.json \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --output /home/tester/fyralis-jira-trial/think-stage-1.json \
  --batch-limit 100
```

This exercises the real State-only assimilation/bootstrap path with a local deterministic
`NoChange`; `model_calls_external` is always zero and no State effect is permitted. It can process
at most 100 frozen batches per invocation. If `remaining_planned_batches` is nonzero, repeat with a
new receipt filename until it reaches zero. Published batches must remain an exact prefix, so a
restart cannot silently regroup Evidence.

Stop after the provider-free receipt. A real-site capture still needs JIRA-T6 approval, and a live
model batch needs separate data-egress and spend authorization. This trial does not satisfy the
production Kafka/S3, access-overlay, readiness-promotion, deployment, recovery or security gates.

## 10. Run the optional provider-free scale rehearsal

This command never contacts Jira and uses only generated synthetic records. It requires a fresh
artifact directory and an isolated migrated PostgreSQL database. The default corpus is two
Projects, 1,000 issues and 10,000 comments, including a long ADF body, mixed ADF structures,
pagination anomalies, retries and restart. Expect substantial local filesystem and database work.

```bash
export FYRALIS_JIRA_SCALE_DATABASE_URL='postgresql://fyralis_scale@127.0.0.1/fyralis_scale'

FYRALIS_DATABASE_URL="$FYRALIS_JIRA_SCALE_DATABASE_URL" \
  PYTHONPATH=src:. .venv/bin/python scripts/migrate.py

PYTHONPATH=src:. .venv/bin/python scripts/run_jira_trial_scale_rehearsal.py \
  --database-url-env FYRALIS_JIRA_SCALE_DATABASE_URL \
  --artifact-root /home/tester/fyralis-jira-scale/artifacts \
  --receipt /home/tester/fyralis-jira-scale/receipt.json
```

The receipt contains counts, sizes, timings and a corpus digest but no source content or
credentials. It proves local/provider-free behavior only. Do not substitute it for the JIRA-T6
company/site/account/Project approval or a live throughput qualification.

The accepted local result and its limitations are recorded in
[`../reports/jira-trial-scale-rehearsal-v1-20260908.md`](../reports/jira-trial-scale-rehearsal-v1-20260908.md).
