# Shaurya workspace local demo

Use the repository's Python development environment, the web dependencies and a local PostgreSQL
server with pgvector and permission to create disposable databases. Run these commands from the
repository root.

```sh
npm --prefix web run build
PYTHONPATH=.:src .venv/bin/python -m scripts.serve_shaurya_demo
```

Wait for the finance operator and Sales links. Both use automatic local sign-in and have separate
identities. The finance workspace includes six installed routines with accepted synthetic CSV revisions.
Open **Payment collections** and select an invoice under **Invoices to follow up**. Read its balance
and follow-up, expand **Sources** to inspect the original, or use **Open work**. **Back to Payment
collections** returns to the list. The **Invoices** tab includes the reviewed balances and payment
calendar. The Sales link opens an unanswered question addressed to that employee in the web inbox.

Pass `--fresh-collections` to start with the Collections exports present and its monitor inactive.
From Collections, review the source mapping and recipients, then confirm activation. In Ask, the
built-in commands such as “Start collections” run without a model. Open-ended model answers and
external delivery are unavailable in this demo.

The runner binds to `127.0.0.1` and defaults to the `/tmp` PostgreSQL Unix socket. Use `--pg-socket`
for a different local socket directory, or `--assets` to serve a specific compiled web build.
The native worker polls for up to an hour. Stop with Ctrl+C. The runner then verifies and drops its
own temporary database. Each launch starts fresh.

To rerun the read-only navigation check, keep the compiled demo running. Set `FYRALIS_PLAYWRIGHT` to the installed Playwright package path and `FYRALIS_CHROMIUM_CHANNEL` to the installed browser channel. Supply the finance URL printed by the runner and a new receipt directory.

```sh
node tests/support/packaged_pilot/browser/shaurya_workflow_browse.mjs http://127.0.0.1:5279 /tmp/shaurya-workflow-browse
```
