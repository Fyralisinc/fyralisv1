# Google Drive live qualification runner

This command performs one bounded, read-only Google Drive snapshot qualification for explicitly
selected My Drive or Shared Drive roots. It verifies the configured provider permission principal,
captures a change-fenced root inventory, classifies every member, and reads supported Google Docs,
Sheets, PDFs and text files through metadata and permission fences. Exact provider bytes enter a
restartable local raw-object store before deterministic normalization. Folders and shortcuts remain
control records; unsupported MIME types and PDF outcomes such as OCR-required remain explicit.

The command does not write Google Drive, Evidence or a database and does not invoke Think. Its
deterministic local confirmation ledger exercises the existing raw-custody receipt contract but is
not Kafka and makes no deployed-delivery claim.

## Prerequisites

Create an enabled `GoogleDriveProviderFreeConfigV1` with:

- `drive_base_url` exactly `https://www.googleapis.com`;
- `docs_base_url` exactly `https://docs.googleapis.com`;
- `sheets_base_url` exactly `https://sheets.googleapis.com` when Sheets are selected;
- the exact provider permission ID returned for the authorized Google user;
- explicit selected root file IDs, their optional Shared Drive ID and tenant-bound access ceiling;
  and
- conservative crawl, response-byte, file, page, depth and permission-page limits.

Use a short-lived user OAuth token with `https://www.googleapis.com/auth/drive.readonly`. Put only
the token in `FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN`; never put it in the configuration, command line,
chat or Git. Protect the configuration as mode `0600` and use an external mode-`0700` output
directory. The connector verifies the configured provider permission ID before accepting content.

## Capture and replay

```bash
export FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN='short-lived-readonly-access-token'
PYTHONPATH=src:. .venv/bin/python scripts/run_google_drive_live_qualification.py \
  --configuration /home/operator/fyralis-drive/drive-installation.json \
  --output-root /home/operator/fyralis-drive/qualification-001 \
  --acknowledge-live-read
```

An interrupted run reuses matching root, content, permission and raw-object custody. After success,
remove the token and replay:

```bash
unset FYRALIS_GOOGLE_DRIVE_ACCESS_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_google_drive_live_qualification.py \
  --configuration /home/operator/fyralis-drive/drive-installation.json \
  --output-root /home/operator/fyralis-drive/qualification-001 \
  --replay-only
```

Replay must reproduce `qualification-receipt.json` byte-for-byte without constructing a Google
client. The receipt contains authority, family/outcome counts and digests; it does not contain file
content or credentials. Drive writes, database writes, model egress, Think and production
qualification remain false.

This runner proves one stable selected-root snapshot and deterministic supported-content
interpretation. It does not prove long-running change-feed convergence, OAuth refresh/rotation,
domain-wide delegation, group directory resolution, live quota capacity, watch operation,
S3/Kafka deployment, provider lifecycle recovery or production operation. Those remain the Drive
live/deployment gates.
