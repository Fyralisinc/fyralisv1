# Shaurya workspace local demo

For a private site with individual staff sign-in and daily Finance exports, use the [Collections pilot runbook](shaurya-collections-pilot.md).

Use the repository's Python development environment, the web dependencies and a local PostgreSQL
server with pgvector and permission to create disposable databases. Run these commands from the
repository root.

```sh
npm --prefix plugins/web/client run build
PYTHONPATH=.:src .venv/bin/python -m scripts.serve_shaurya_demo
```

Wait for the finance operator and Sales links. Both use automatic local sign-in and have separate
identities. The finance workspace includes six installed routines with accepted synthetic CSV revisions.
The finance link opens **Workflows**. Open **Payment collections** and select an invoice under
**Invoices to follow up**. Read its balance
and follow-up, expand **Sources** to inspect the original, or use **Open work**. **Back to Payment
collections** returns to the list. The **Invoices** tab includes the reviewed balances and payment
calendar. The Sales link opens an unanswered question addressed to that employee in the web inbox.

Start the executive demo with the same compiled build.

```sh
PYTHONPATH=.:src .venv/bin/python -m scripts.serve_shaurya_demo --ceo
```

The operator link opens **Morning brief**. Open a case and its original row, then select **Back to
morning brief**. To hand off Reed’s invoice or Rewa’s missing stock count, open its record,
select **Request follow-up**, choose an owner and due date, and send. Open that owner’s printed
inbox URL in a second tab. Opening the request leaves it pending. Choose
**Accept follow-up** to record ownership. The CEO can see the acceptance time on the original
record or under **Follow-ups you requested** in the brief. After accepting, the owner can use
**Post update** to report back. The CEO can read it under **View follow-up** or from the new
inbox notice. Payment postings and inventory counts still come from their reviewed exports.

In a three-person pilot, use the Finance account to issue the Collections follow-up, then open
its detail from **Needs my attention** and use **Share status** to choose the CEO. The CEO can open
the item under **Follow-ups shared with you** on the morning brief. Sales accepts from its own inbox.
The CEO sees the assigned employee, due date and acceptance time. The detail shows the overdue
balance and net posted amount when the CEO can read both current originals. Each original opens
under the CEO's own source permissions. If Finance imports a changed original, the shared detail
withholds the balance and the old link to that original becomes unavailable.
Finance can use **Revoke access** and **Share status** again after reviewing the current record.

To try Tuesday’s follow-up meeting, run the demo with `--follow-up-morning`. Its Monday requests
and Tuesday bank revision are separate signed records. In the CEO brief, check who missed the
Rewa D8 deadline and open the posting on Reed F-71. The new NPR 75,000 allocation leaves
NPR 200,000 overdue. In the Stores inbox, accept the D8 request and tell the CEO when to
expect an update. The original deadline stays on the request.

To open a second morning, run the same command with `--changed-morning`. This imports six revised exports. A larger overdue invoice and unsigned shipment appear, two earlier exceptions recover, and the CEO has a dispatch review timing question. Each launch uses an independent synthetic database.

For an authorized signed Shaurya team, set `shaurya_workspace` to `true` on the team roster and
`shaurya_morning_brief` to `true` on each designated operator. The host uses the operator's existing
workflow, decision, source and Ask permissions. Enable `shaurya_follow_up_issuer` for the designated
requester and enable `web_staff_questions` for the requester and each intended recipient. Follow-up
requests use the signed web inbox and its roster. Set each employee’s `staff_display_name`
to a recognizable name and team. The local CEO demo supplies fictional names and runs its clock
from 08:55 on December 7 in Kathmandu. Accepted requests, staff updates and question replies
show the operating date and time for that shift.

Pass `--fresh-collections` to start with the Collections exports present and its monitor inactive.
From **Payment collections**, review the source mapping and recipients, then confirm activation.
The runner uses native commands such as “Start collections” to prepare its sample routines without
a model. You can read saved **Conversations**. From a Management electricity case, **Draft assignment** opens a private draft and **View existing work** opens the linked investigation. **Unsent writing** restores a saved draft in the same browser. On a phone, open **More** to find it.
Open-ended answers, submission of new assignment drafts and external delivery are unavailable in this demo.

The runner binds to `127.0.0.1` and defaults to the `/tmp` PostgreSQL Unix socket. Use `--pg-socket`
for a different local socket directory, or `--assets` to serve a specific compiled web build.
The native worker polls for up to an hour. Stop with Ctrl+C. The runner then verifies and drops its
own temporary database. Each launch starts fresh.

To rerun the read-only navigation check, keep the compiled demo running. Set `FYRALIS_PLAYWRIGHT` to the installed Playwright package path and `FYRALIS_CHROMIUM_CHANNEL` to the installed browser channel. Supply the finance URL printed by the runner and a new receipt directory.

```sh
node tests/support/packaged_pilot/browser/shaurya_workflow_browse.mjs http://127.0.0.1:5279 /tmp/shaurya-workflow-browse
```

To check two executives opening the brief together, build with an explicit release ID, for example
`VITE_FYRALIS_RELEASE_ID=shaurya-local-ceo npm --prefix plugins/web/client run build`, then start the executive demo.
Set `FYRALIS_PLAYWRIGHT` to the installed Playwright package path and use installed Google Chrome.
Supply the demo's operator URL and the ID in the compiled `release-id.json`.

```sh
node tests/support/packaged_pilot/browser/shaurya_brief_first_open.mjs http://127.0.0.1:5279 "$(node -p 'require("./plugins/web/client/dist/release-id.json").release_id')"
```

The follow-up browser check runs against a release-labelled compiled build and a disposable database.
Set `FYRALIS_SHAURYA_FOLLOWUP_ASSETS` to the build directory and
`FYRALIS_SHAURYA_FOLLOWUP_RECEIPTS` to a new directory. With the same Playwright and Chrome
settings, run the signed three-person handoff.

```sh
PYTHONPATH=.:src .venv/bin/python -m pytest -q tests/support/test_shaurya_followup_browser.py
```

The receipts include the issued requests, explicit acceptances, screen captures and compiled asset
digests for both Reed’s invoice and Rewa’s missing count.

To repeat the overnight handoff, set `FYRALIS_SHAURYA_FOLLOWUP_MORNING_RECEIPTS` to a fresh
directory. Keep the same build, Playwright and Chrome settings. The check advances the sample
company clock, opens the matched bank evidence from Tuesday’s brief, accepts the overdue Stores
request and reads its dated update back as the CEO.

```sh
PYTHONPATH=.:src .venv/bin/python -m pytest -q tests/support/test_shaurya_followup_morning_browser.py
```

## GitHub pilot check

Pushing to `codex/shaurya-workspace` runs **Shaurya pilot** alongside **Current system**. The pilot job builds the pushed commit, exercises the signed roles against PostgreSQL and opens the overnight handoff in Chrome. Its `shaurya-signed-handoff` artifact contains the browser receipt and the commit served. Check both workflow outcomes when reviewing a release.

## Three-role Collections pilot

Use separate synthetic accounts for Finance, Sales and the CEO. Finance reconciles Reed F-71 to its matched allocation, assigns Sales a follow-up and shares its status with the CEO. Sales accepts the request. The CEO opens the shared status and reads the supporting originals using their own source grants.

The signed regression runs against disposable PostgreSQL with `FYRALIS_TEST_ADMIN_DSN`:

```sh
PYTHONPATH=src:. uv run pytest -q tests/product/test_shaurya_three_role_followup.py
```
