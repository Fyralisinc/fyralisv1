# Authenticated local Goal API and bounded worker

This is a single-operator loopback host, not an employee SSO service or remote deployment.
Select an isolated database containing approved company originals and migrated current schema.
Set FYRALIS_DATABASE_URL privately. Never place database credentials or bearer secrets in Git,
request JSON, command arguments, or shared receipts. Original company databases remain preserved.

Set FYRALIS_GOAL_API_TOKEN to a randomly generated bearer secret of at least 32 ASCII token bytes.
The host binds only 127.0.0.1, ignores proxy identity headers, accepts no cookie authentication and
uses the exact server-configured tenant/principal/compartments/policy version. Do not expose this
listener remotely without a separately configured TLS and identity boundary.

Example once the actual IDs are established (variables are operator-supplied, not inferred):

```bash
export PYTHONPATH=src:.
python scripts/run_current.py serve-goals \
  --authorize-live --tenant "$PILOT_TENANT" --principal "$PILOT_PRINCIPAL" \
  --goal-actor-object-id "$PILOT_PERSON_OBJECT" \
  --declare-goal-owner-object-id "$PILOT_OWNER_OBJECT" \
  --clarify-goal-owner-object-id "$PILOT_OWNER_OBJECT" \
  --gap-owner-object-id "$PILOT_OWNER_OBJECT" \
  --max-calls 8 --max-input-tokens 600000 --port 8788 \
  --receipts "$PRIVATE_RECEIPTS/api-01"
```

Use an actual accessible Person Object for attribution. Each owner allowlist is independent and
empty by default: declaring/revising intent, submitting factual clarification, and spending inference
on refresh do not grant one another. Omit the corresponding flags to deny those writes. Reads still
obey current Evidence/Goal permissions. Include matching --compartment and --policy-version options
where the selected access scope requires them. JSON cannot supply or override an authenticated actor.

The host mounts POST /goals plus existing /goals/{id} gap/history/refresh/clarification/revision routes.
Send Authorization: Bearer with the secret from the environment. GET never starts inference; normal
declaration is zero-model; POST refresh queues work. Explicit resume may spend the host's bounded
allowance. The host credential is blanked in provider child environments. Receipts contain scope and
usage, never the bearer secret. Read the detailed payloads in ../reports/goal-gap-usage.md.

Run the independent worker for the exact same reader scope, with an explicit owner allowance:

```bash
python scripts/run_current.py refresh-gaps \
  --authorize-live --tenant "$PILOT_TENANT" --principal "$PILOT_PRINCIPAL" \
  --gap-owner-object-id "$PILOT_OWNER_OBJECT" --max-gap-refreshes 1 \
  --max-calls 8 --max-input-tokens 600000 \
  --receipts "$PRIVATE_RECEIPTS/worker-01"
```

This is one bounded invocation, not a newly installed daemon. A host scheduler can invoke it later
under a separately approved operational allowance. Different principal/access scopes produce
different gap views. API and worker processes have separate invocation budgets; do not add them
together and claim a shared eight-call ceiling. For the first pilot, permit paid refresh only through
the worker and use at most eight calls total; the API's ordinary create/read/queue paths remain free.

## Real-company pilot gate

Confirm the workspace, one declared Goal, approved source originals and access scope first. Freeze
six to twelve originals including a real later update; preserve source attribution. Use normal
automatic identity/assimilation, actual Search over omitted material, a reviewed first gap, then the
actual update and targeted reassessment. Record usefulness, latency, tokens and zero-call replay.
Do not call imported/exported originals proof of a live connector capture, or use synthetic Rook
fixtures as a substitute. Current discovery found the configured company database empty; legacy
Alpen data has neither verified real provenance nor current-schema compatibility. The user subsequently delegated selection: the internal Fyralis project pilot uses verified local
repository originals in an isolated database. See ../reports/goal-internal-pilot-20260916.md for its
actual outcome. This does not qualify external customer access or source-account capture.
