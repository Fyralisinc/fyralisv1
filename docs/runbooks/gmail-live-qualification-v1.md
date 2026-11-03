# Gmail live qualification runner

This command performs one bounded, read-only, user-OAuth Gmail snapshot qualification. It verifies
the configured mailbox, stores every exact discovery page and hydrated message/attachment bundle in
restartable local custody, seals the capture, normalizes from those bytes and proves provider-off
replay. It does not write Gmail, Evidence or a database and does not invoke Think.

## Prerequisites

Create an enabled `GmailInstallationConfigV1` with:

- `api_url` exactly `https://gmail.googleapis.com`;
- `authorization_mode` set to `user_oauth` and exactly one selected mailbox;
- exactly the `https://www.googleapis.com/auth/gmail.readonly` scope; and
- an environment reference such as `FYRALIS_GMAIL_ACCESS_TOKEN`, never the token value.

The access token must be short-lived, read-only and issued for that exact mailbox. Domain-wide
delegation needs a subject-aware token broker and remains a separate live composition; do not reuse
one access token across subjects. Protect the configuration as mode `0600` and use an external
mode-`0700` output directory.

## Capture and replay

```bash
export FYRALIS_GMAIL_ACCESS_TOKEN='short-lived-readonly-access-token'
PYTHONPATH=src:. .venv/bin/python scripts/run_gmail_live_qualification.py \
  --configuration /home/operator/fyralis-gmail/gmail-installation.json \
  --output-root /home/operator/fyralis-gmail/qualification-001 \
  --acknowledge-live-read
```

An interrupted run reuses already hydrated message bundles. A discovery cursor advances only after
all messages on that page have exact custody. After success, remove the token and replay:

```bash
unset FYRALIS_GMAIL_ACCESS_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_gmail_live_qualification.py \
  --configuration /home/operator/fyralis-gmail/gmail-installation.json \
  --output-root /home/operator/fyralis-gmail/qualification-001 \
  --replay-only
```

Replay must reproduce `qualification-receipt.json` byte-for-byte without constructing a Google
client. The receipt contains only authority, counts and digests and keeps Gmail writes, database
writes, model egress, Think and production qualification false.

This runner proves a full read snapshot and deterministic message/attachment interpretation. It
does not prove long-running Gmail History convergence, Pub/Sub watch registration/renewal,
domain-wide delegation, filtered-history correctness, live quota capacity or production operation;
those remain the GM-live/deployment gates.
