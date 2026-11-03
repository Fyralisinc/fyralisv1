# Google Calendar live qualification runner

This command performs one bounded, read-only, user-OAuth Google Calendar snapshot qualification.
For one exact subject it captures CalendarList once and Events plus readable ACL pages for every
explicitly selected calendar. Exact authority-bound bundles enter restartable local custody before
the capture is sealed. Event pages are then normalized from those bytes and replayed with Google
disconnected. The command does not write Calendar, Evidence or a database and does not invoke
Think.

## Prerequisites

Create an enabled `GoogleCalendarInstallationConfigV1` with:

- `api_url` exactly `https://www.googleapis.com`;
- `authorization_mode` set to `user_oauth` and exactly one selected subject;
- exact selected calendar IDs reviewed by that subject;
- the three exact `calendar.events.readonly`, `calendar.calendarlist.readonly` and
  `calendar.acls.readonly` scopes; and
- an environment reference such as `FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN`, never the token value.

The access token must be short-lived, read-only and issued for the selected subject. The subject
must be able to read the ACL of every selected calendar; an ACL denial fails the qualification
rather than inventing access state. Domain-wide delegation needs a subject-aware token broker and
remains a separate live composition. Protect the configuration as mode `0600` and use an external
mode-`0700` output directory.

## Capture and replay

```bash
export FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN='short-lived-readonly-access-token'
PYTHONPATH=src:. .venv/bin/python scripts/run_google_calendar_live_qualification.py \
  --configuration /home/operator/fyralis-calendar/calendar-installation.json \
  --output-root /home/operator/fyralis-calendar/qualification-001 \
  --acknowledge-live-read
```

An interrupted run resumes each CalendarList, Events or ACL resource from its last custodied page.
After success, remove the token and replay:

```bash
unset FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN
PYTHONPATH=src:. .venv/bin/python scripts/run_google_calendar_live_qualification.py \
  --configuration /home/operator/fyralis-calendar/calendar-installation.json \
  --output-root /home/operator/fyralis-calendar/qualification-001 \
  --replay-only
```

Replay must reproduce `qualification-receipt.json` byte-for-byte without constructing a Google
client. The receipt contains only authority, counts and digests and keeps Calendar writes, database
writes, model egress, Think and production qualification false.

This runner proves a full selected-calendar snapshot and deterministic event interpretation. It
does not prove incremental sync-token expiry/recovery against Google, watch registration/renewal,
domain-wide delegation, group/domain ACL expansion, live quota capacity, provider lifecycle
convergence or production operation. Those remain CAL-live/deployment gates.
