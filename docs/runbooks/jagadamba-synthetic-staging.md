# Jagadamba synthetic staging

Use an isolated host with PostgreSQL 16, pgvector, a locked Python environment, and the sealed Jagadamba release. The runner creates and owns a fresh database. It binds the installed app to loopback HTTPS and trusts only its generated certificate. It uses five distinct executive identities and a separate importer. All records, workspace originals, and signed sessions are synthetic.

Run from the verification checkout with the Python executable staged for the archive. Choose a new output directory on durable storage.

```sh
PYTHONPATH="$release/src:$release:$fork" \
  "$python" "$fork/scripts/qualify_jagadamba_soak.py" "$release" "$output"
```

The default advances the application clock through 72 simulated hours in six-hour steps, with one round at the start and one at each step. The runner imports and verifies fresh ERP revisions each round. Five concurrent signed executives exercise Overview, queries, Ask and the cited originals over HTTPS. It takes checkpoints at simulated hours 24 and 48. At hours 0 and 72 it restores a PostgreSQL dump and the ERP workspace into a fresh database. The replacement serves the saved Ask answer and the checkpoint’s invoice and preserves a source withdrawal until access is restored explicitly.

Add `--preflight` for a single analytics round with the initial replacement drill. Add `--smoke` for the invoice-only check supported by the earlier release. The optional `--real-time` mode measures continuous service over 72 actual hours, with probes every minute, revisioned ERP refreshes every five minutes, and backups every ten minutes. A free-space guard limits checkpoint rotation to directories owned by the run.

Read the terminal `status.json` for elapsed time, measured p95 latency and recovery times. `simulation_passed` records the simulated duration separately from actual elapsed time. Continuous service qualification has its own `duration_and_samples_passed` status. The fsynced `events.jsonl` links each entry to the previous entry’s SHA-256 and records the actual and simulated clocks. `verify_journal()` in the soak support module verifies the chain. The runner records which build, fixtures and host served the traffic and retires its synthetic databases.

The traffic run measures the installed signed product over loopback TLS. It has no continuous WhatsApp pairing or service transport, media or session recovery, provider timeout, release rollback, public HTTPS, or production infrastructure checks. Keep their separate evidence tied to the staging candidate. If the previous version requires a different migration inventory, rehearse its rollback in a separate environment with its own pre-upgrade backup.
