# Jagadamba synthetic staging

Use an isolated host with PostgreSQL 16, pgvector, a locked Python environment, and the sealed Jagadamba release. The runner creates and owns a fresh database. It binds the installed app to loopback HTTPS and trusts only its generated certificate. It uses five distinct executive identities and a separate importer. All records, workspace originals, and signed sessions are synthetic.

Run from the verification checkout with the Python executable staged for the archive. Choose a new output directory on durable storage.

```sh
PYTHONPATH="$release/src:$release:$fork" \
  "$python" "$fork/scripts/qualify_jagadamba_soak.py" "$release" "$output" --preflight
```

The preflight runs an installed analytics round and restores a PostgreSQL dump with the exact ERP workspace files into a fresh database. It verifies signed historical Ask readback and a source grant withdrawn before the checkpoint. The `--smoke` option uses only the invoice workflow and works with the earlier invoice-only release.

Run the same command without `--preflight` for the full 72-hour traffic run. The clock starts after the host, native inputs, and replacement drill pass. The runner probes Overview, queries and Ask each minute. It publishes and observes revisioned synthetic ERP data every five minutes. It takes backups every ten minutes and keeps the initial drill backup plus the most recent periodic backup. A free-space guard protects the host and limits rotation to directories created in that run.

Read `status.json` for current elapsed time and p95 measurements. The fsynced `events.jsonl` links each entry to the previous entry's SHA-256 and records actual elapsed seconds. `verify_journal()` in the soak support module verifies the complete entries. A failed process or missing probe cadence leaves the run unqualified. Wait for the terminal receipt after 72 actual hours. The runner records which build, fixture inputs, and host served the traffic and retires its own synthetic databases.

The traffic run measures the installed signed product over loopback TLS. It has no continuous WhatsApp pairing or service transport, media or session recovery, provider timeout, release rollback, public HTTPS, or production infrastructure checks. Keep their separate evidence tied to the staging candidate. If the previous version requires a different migration inventory, rehearse its rollback in a separate environment with its own pre-upgrade backup.
