# Google Workspace MCP live qualification v1

> Retired on 2026-11-06. This runbook is historical evidence; its source-MCP scripts have been
> removed. Do not execute the commands below. Use the native Gmail, Calendar and Drive qualification
> runbooks and preserve the shared Workspace DWD authority. Native acquisition restoration does not
> establish a live DWD grant or authorize new provider reads.

Use this runbook only with the populated disposable Google Workspace account. The runners are
qualification tools, not production ingestion or an ownership cutover. They make no provider,
database, Evidence, model or Think writes.

## Fixed provider boundary

The runners use Google's official Developer Preview Streamable HTTP services:

| Source runner | Official endpoint(s) | Credential variable | Exact requested scopes |
| --- | --- | --- | --- |
| Gmail | `https://gmailmcp.googleapis.com/mcp/v1` | `FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN` | `gmail.readonly`, `userinfo.email` |
| Calendar | `https://calendarmcp.googleapis.com/mcp/v1` | `FYRALIS_GOOGLE_CALENDAR_MCP_ACCESS_TOKEN` | `calendar.calendarlist.readonly`, `calendar.events.freebusy`, `calendar.events.readonly`, `userinfo.email` |
| Drive/Docs/Sheets/People | `https://drivemcp.googleapis.com/mcp/v1`, `https://docsmcp.googleapis.com/mcp/v1`, `https://sheetsmcp.googleapis.com/mcp/v1`, `https://people.googleapis.com/mcp/v1` | `FYRALIS_GOOGLE_DRIVE_MCP_ACCESS_TOKEN` | `documents.readonly`, `drive.readonly`, `spreadsheets.readonly`, `userinfo.email`, `userinfo.profile` |

Create a dedicated Google agentic OAuth client. The configuration must set
`agentic_oauth_client` to `true`, name the exact credential variable above, bind the expected
disposable-account email and use only the exact scope tuple. The runner submits the access token
to Google's HTTPS token-info endpoint in the request body, verifies the principal and rejects any
additional write-capable scope. It does not persist the token.

## Protected configuration

Start from the corresponding provider-free MCP installation authority already exercised by the
connector tests. Keep every official endpoint, selected read tool, source identity, installation
generation and expected tool-profile digest explicit. Add a `live` object containing:

```json
{
  "agentic_oauth_client": true,
  "credential_variable": "FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN",
  "expected_principal_email": "disposable-account@example.com",
  "expected_scopes": [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email"
  ],
  "comparison_join_key": "<same random 64-character hex value used by the native receipt>"
}
```

The top-level object is `{"authority": ..., "live": ...}`. Save it outside version control and
set mode `0600`. The output directory must be outside the repository; the runner sets directories
to `0700` and files to `0600`. Never place tokens in the configuration.

## Stages

Choose one script:

- `scripts/run_gmail_mcp_live_qualification.py`
- `scripts/run_google_calendar_mcp_live_qualification.py`
- `scripts/run_google_drive_mcp_live_qualification.py`

Run `discover` first. Discovery records the full catalog plus selected profile digests and still
rejects tools not annotated read-only or marked destructive. It deliberately reports a candidate
profile even when the configured pin is stale; it does not approve that candidate for content
reads. Discovery contacts only the authenticated MCP catalog endpoints; principal and scope
verification starts at preflight.

```bash
PYTHONPATH=src:. python scripts/run_gmail_mcp_live_qualification.py discover \
  --configuration /protected/google-gmail-mcp.json \
  --output-root /protected/captures/google-gmail-mcp
```

Review `discovery.json`, update the protected authority pin only after the catalog is accepted, and
then run `preflight`. Preflight enforces the exact pin, principal and scopes and writes a
content-free receipt; it does not call source-content tools.

```bash
PYTHONPATH=src:. python scripts/run_gmail_mcp_live_qualification.py preflight \
  --configuration /protected/google-gmail-mcp.json \
  --output-root /protected/captures/google-gmail-mcp-preflight
```

Capture requires a fresh empty output root and explicit acknowledgement:

```bash
PYTHONPATH=src:. python scripts/run_gmail_mcp_live_qualification.py capture \
  --configuration /protected/google-gmail-mcp.json \
  --output-root /protected/captures/google-gmail-mcp-capture \
  --acknowledge-live-read
```

Replay requires neither a token nor a network connection. It verifies every sealed exchange,
object receipt, broker receipt and the byte-identical content-free qualification receipt:

```bash
env -u FYRALIS_GOOGLE_GMAIL_MCP_ACCESS_TOKEN \
  PYTHONPATH=src:. python scripts/run_gmail_mcp_live_qualification.py replay-only \
  --configuration /protected/google-gmail-mcp.json \
  --output-root /protected/captures/google-gmail-mcp-capture
```

Use the equivalent script and credential variable for Calendar or Drive.

## Honest coverage and stop conditions

Gmail does not claim attachment bytes, complete MIME fidelity or lifecycle completeness. Calendar
does not claim ACL, recurrence-lifecycle or sync-token completeness. Drive does not claim complete
inventory or lifecycle coverage, and large-file content may be incomplete. The Drive runner does
exercise the official People, Drive, Docs and Sheets endpoints under one explicitly scoped token.

Stop before capture if the principal, scope tuple, endpoint, selected tool set or profile digest is
wrong; if a selected tool is not read-only; or if discovery returns pagination that the current
input contract cannot consume. Preserve failed artifacts as private evidence.

For Gmail, copy the native qualification's exact selected label IDs into the MCP source authority.
The runner resolves those IDs from `list_labels`, searches by the resolved label names and verifies
label membership independently on each hydrated message. Do not substitute a free-form Gmail
query. For Calendar, keep exactly the native selected calendar IDs; do not add the principal's
primary calendar merely to enable MCP search. For Drive, preselect representative resources already
inside the qualified native root.

Compare the sealed native and MCP receipts only when their `comparison_join_key`, disposable
principal and intended scope/window match. A successful comparison is evidence for a later
ownership decision, not an ownership activation.
