# Slack/Notion source trial — provider-free Think control

This runbook covers only the implemented provider-free TRIAL-4 control. It never contacts Slack,
Notion, Codex or another model provider. It expects a fresh disposable V1 PostgreSQL database and
the content-free canonical-import receipt produced by TRIAL-3.

It is not authorization to use company data, external credentials or paid model calls. The
provider-free drain exercises the real fixed-count assimilation workflow with a local model fake
that always records `no_change`; it intentionally creates no Object-State effects.

## Preconditions

- Use a fresh one-company database with all V1 migrations applied.
- Finish canonical import with the same batch size that will be used here.
- Keep the database connection string in an environment variable. Never place it directly on the
  command line or in a receipt.
- Calculate receipt SHA-256 values locally and pass the exact digest to the next stage.
- Keep all receipts outside the source tree and on the same protected trial volume as the capture.

Example with synthetic names only:

```bash
export FYRALIS_TRIAL_DATABASE_URL='postgresql://synthetic-user:synthetic-password@127.0.0.1/trial'
IMPORT_SHA256="$(sha256sum /protected/trial/import.json | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py think-preflight \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --import-receipt /protected/trial/import.json \
  --import-receipt-sha256 "$IMPORT_SHA256" \
  --output /protected/trial/think-preflight.json \
  --batch-size 10 \
  --prompt-character-limit 60000 \
  --maximum-stage-batches 25
```

The preflight performs no route claim and no semantic run. Inspect its content-free counts, exact
Evidence/route batch membership, corpus digest, trigger sizes, maximum search/repair configuration,
physical-call ceiling, rendered-prompt ceiling and estimated input-token ceiling.

Then run a bounded provider-free stage:

```bash
PREFLIGHT_SHA256="$(sha256sum /protected/trial/think-preflight.json | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py think-scripted \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --preflight-receipt /protected/trial/think-preflight.json \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --output /protected/trial/scripted-stage-1.json \
  --batch-limit 1
```

Use a new output path for every stage. A later invocation resumes at the first completely pending
frozen batch. A batch may never be partly pending and partly published, and published batches must
remain an exact prefix of the frozen plan. Digest mismatch, changed membership, a leased/partial
batch, prompt overflow or physical-call exhaustion fails closed.

The only currently accepted stage ceilings are one, five or 25 batches. A frozen ceiling is a
maximum: for example, a 25-batch preflight can execute one batch and later five batches. Repeated
bounded invocations can account for a larger provider-free corpus.

## Explicit stop before external Think

This command contains no external-provider selector and cannot invoke Codex. Do not substitute a
live model into this path yet. External Think requires a separate implementation and owner action
covering data egress, model/provider, reasoning effort, pricing/call ceiling, the one/five/25 canary
ladder, result review and the exact company-approved cohort.

TRIAL-5 still owns the complete acquisition/normalization/import command sequence and spammer E2E
rehearsal. Production Kafka/S3, access overlays and the production readiness route remain separate.
