# Jira Cloud trial handoff — credential and Project discovery

- **Implemented boundary:** JIRA-T1 credential/discovery plus the JIRA-T2 provider-free
  issue/comment capture and V2 normalization library
- **Live-provider status:** not qualified; do not claim that this repository has contacted a Jira
  site merely because the mock-server tests pass
- **Current stop:** this operator workflow discovers and activates scope. JIRA-T2's capture and
  normalization code is qualified only against sanitized loopback fixtures and is not yet exposed
  as a tester command. This runbook does not import Evidence, ground Objects, or run Think.

Use a dedicated Atlassian account that has read access only to the Projects approved for the trial.
Fyralis receives exactly that account's visibility. Never paste the API token or vault passphrase
into chat, a repository file, a command argument, shell history, logs, or an issue.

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
content, or prove Jira compatibility.

Stop here until JIRA-T3 implements canonical import/grounding and JIRA-T4 composes the operator
workflow. Do not call the lower-level JIRA-T2 library against company data, improvise issue export,
or feed Jira content into the Slack/Notion importer.
