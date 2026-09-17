# Outcome Feedback company migration preparation

Prepared only. The synthetic live semantic gate passed with operator-assisted recovery; no company
migration was performed. Use the reviewed candidate only after its commit is merged. Preserve the
company database and historical migrations. This change adds `semantic_runs/051_goal_outcomes.sql`
after the existing Next migration; the migration runner applies the complete ordered bundle and
checks historical bytes. Do not cherry-pick SQL files or change old migrations.

## Application sequence after release approval

1. Record the selected commit, database identity and existing migration inventory privately.
   Take a restorable database snapshot before applying the forward bundle. Configure
   `FYRALIS_DATABASE_URL` privately for the intended company database; never paste it into receipts.
2. From that checkout run:

   ```bash
   PYTHONPATH=src:. uv run --no-sync python scripts/migrate.py
   ```

   Repeating the same command verifies idempotent application. Keep both receipts privately.
3. Start the existing loopback Goal host with server-owned tenant/principal/access scope and
   a real accessible Person actor. Supply the existing secret through `FYRALIS_GOAL_API_TOKEN`.
   Add only the required independent owner allowlists:
   `--next-owner-object-id`, `--outcome-owner-object-id`,
   `--outcome-observation-owner-object-id`, and `--goal-actor-object-id`.
   Gap refresh requires its separate `--gap-owner-object-id` grant. Declaration and inquiry
   acceptance require their own existing grants. See [host setup](goal-api-local-v1.md).
4. Verify authenticated GET/history without inference, then one explicitly budgeted company
   observation/evaluation. Acceptance records an expectation; it does not execute business work.
   Observation submission records attributed original Evidence; ordinary ingestion must process
   it before evaluation. Preserve configured batch size 20 and Learning's five-batch cadence.
5. Inspect all three outcome layers and citations, then exact-command replay. Keep automatic
   outcome evaluation disabled by absence: no scheduler for it is implemented or required.

On a failed migration, stop and preserve its receipt; do not delete ledger rows or edit applied
SQL. On an application failure after migration, stop the affected host and preserve the new tables
and receipts. Any restore or code rollback must use the recorded snapshot/compatible commit as a
separately reviewed operation. This preparation does not authorize data deletion or deployment.
