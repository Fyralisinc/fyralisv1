# Tester-only Slack and Notion credential setup

This page contains only the steps the human tester must perform. Fyralis or the test operator can
handle discovery, scope configuration, ingestion and Think after these steps are complete.

Never paste a provider token or the vault passphrase into chat, an issue, a repository file, a
command-line argument or shell history. If a token has already been exposed, revoke it before
continuing.

## 1. Create the Slack app and obtain the Slack token

1. Sign in as the consenting Slack user who has access to the company conversations approved for
   the test.
2. Open <https://api.slack.com/apps>, select **Create New App**, and then select
   **From an app manifest**.
3. Select the target company workspace.
4. Copy the contents of `docs/examples/slack-company-trial-app-manifest.json` from this repository,
   paste the manifest into Slack, and review it before creating the app.
5. Select **Install to Workspace** and approve the requested read-only user permissions. If Slack
   requires administrator approval, ask a workspace owner or administrator to approve this exact
   app and its scopes.
6. Open **OAuth & Permissions** and copy the **User OAuth Token** beginning with `xoxp-`.

Do not use a Bot User OAuth Token beginning with `xoxb-`. The private-channel and direct-message
test requires the consenting human user's `xoxp-` token. Fyralis can read only conversations that
this user can access; it cannot read private conversations between other employees. The app does
not need to be invited to every channel.

## 2. Create the Notion connection and obtain the Notion token

1. Open the target Notion workspace.
2. Press **Ctrl+K** on Windows/Linux or **Cmd+K** on macOS.
3. Search for **Connections**, open it, and select **New connection**.
4. Name the connection `Fyralis Company Trial` and select the target workspace if prompted.
5. In **Configuration**, enable only **Read content** and the minimum approved user-information
   capability. Do not enable Insert or Update content.
6. Copy the **Installation access token**.
7. Give the connection access to the approved content. In its **Content access** section, select
   **Edit access** and add the approved root pages or databases. If that option is unavailable, open
   each approved root page, select **••• → Connections** or **Add connections**, and add
   `Fyralis Company Trial`.

A new Notion connection cannot read any page until it has been given content access. Sharing an
approved parent page normally includes its descendants; do not share the entire workspace unless
the company explicitly approved that scope.

## 3. Store both tokens in the encrypted Fyralis vault

Run these commands from the Fyralis repository root. Replace
`/home/tester/fyralis-company-trial` with an absolute private directory outside the repository.

```bash
install -d -m 700 /home/tester/fyralis-company-trial

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py store \
  --provider slack \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py store \
  --provider notion \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_credentials.py check \
  --credential-vault /home/tester/fyralis-company-trial/credentials.gpg
```

The commands prompt invisibly for the token and vault passphrase; pasted characters will not appear
on screen. The first command also asks you to confirm the new vault passphrase. Use the same
passphrase for Slack, Notion and the final check.

A successful check prints:

```text
credential vault check: slack=available notion=available values_logged=false
```

## 4. Hand off to the test operator

Tell the authorized operator or LLM only:

- `Slack and Notion credential vault ready`;
- the absolute vault path, such as
  `/home/tester/fyralis-company-trial/credentials.gpg`; and
- which Slack workspace and Notion root pages were approved for the test.

Do not send either provider token. Keep the vault passphrase separate. Either remain available to
enter it into later hidden terminal prompts or make it available to the authorized test process
through the host's approved secret mechanism under `FYRALIS_TRIAL_VAULT_PASSPHRASE`. Never provide
the passphrase through chat or as a command-line value.
