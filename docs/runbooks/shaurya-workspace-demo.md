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
Open a case, inspect its original source and open the associated Work. The Sales link opens an
unanswered question addressed to that employee through the native web inbox.

Pass `--fresh-collections` to start with the Collections exports present and its monitor inactive.
From Collections, review the source mapping and recipients, then confirm activation. In Ask, the
built-in commands such as “Start collections” run without a model. Open-ended model answers and
external delivery are unavailable in this demo.

The runner binds to `127.0.0.1` and defaults to the `/tmp` PostgreSQL Unix socket. Use `--pg-socket`
for a different local socket directory, or `--assets` to serve a specific compiled web build.
The native worker polls for up to an hour. Stop with Ctrl+C. The runner then verifies and drops its
own temporary database. Each launch starts fresh.
