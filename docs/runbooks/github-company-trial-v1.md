# GitHub company-trial handoff

This runbook connects one explicitly approved GitHub Cloud Repository to the existing Fyralis
Evidence, grounding, Level-1 code-graph and Think paths. It is a controlled company-data test, not
production deployment qualification. The commands never write to GitHub. Live Think is a separate,
explicitly acknowledged step because it sends selected Evidence to the configured model provider.

## Prerequisites

1. Create and install a GitHub App using
   `docs/runbooks/github-app-live-qualification-v1.md`.
2. Select exactly one approved Repository and grant only read-only Metadata, Contents, Issues and
   Pull requests permissions.
3. Store the App PEM outside this checkout with mode `0600`.
4. Prepare a migrated disposable/local PostgreSQL database and expose its URL through an environment
   variable. Do not place the URL in a committed file.
5. Clone the approved Repository outside this checkout using the tester's existing GitHub access.
   The trial command accepts only a clean checkout at the exact commit returned by GitHub. It will
   not index modified or untracked files.

The local checkout is a temporary company-test custody mechanism. Production must replace it with
an immutable, versioned snapshot acquired under the GitHub installation authority; do not describe
the checkout path as production custody.

## 1. Capture and normalize the approved Repository

Use fresh external directories and the non-secret IDs recorded during App installation:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_live_qualification.py \
  --tenant-id '<local-company-id>' \
  --source-instance-id 'github:<installation-id>' \
  --connector-installation-id 'github-installation-<installation-id>' \
  --installation-generation 1 \
  --app-id '<app-id>' \
  --installation-id '<installation-id>' \
  --account-id '<organization-or-user-id>' \
  --account-type organization \
  --repository-id '<repository-id>' \
  --private-key-path '/absolute/protected/github-app-private-key.pem' \
  --output-root '/absolute/protected/github-trial/qualification' \
  --acknowledge-live-read
```

Keep the generated `qualification-receipt.json`, `capture/` and `normalized/` together. The next
stage verifies every normalized artifact against the receipt and current authority values.

## 2. Check out the exact qualified commit

Read `repository.commit_sha` and `repository.full_name` from the content-free qualification receipt:

```bash
git clone 'git@github.com:<owner>/<repository>.git' '/absolute/github-trial/repository'
git -C '/absolute/github-trial/repository' checkout --detach '<qualified-commit-sha>'
git -C '/absolute/github-trial/repository' status --short
```

The final command must print nothing. The compose command independently verifies the checkout root,
HEAD, modified files and untracked files before reading code.

## 3. Import work and build the Level-1 graph

```bash
export FYRALIS_GITHUB_TRIAL_DATABASE_URL='postgresql:///fyralis_github_trial'

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --repository-root '/absolute/github-trial/repository' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --output-directory '/absolute/protected/github-trial/composed' \
  --assimilation-batch-size 10
```

This produces:

- `work-import-receipt.json`: Evidence, exact Repository/actor grounding and readiness proof;
- `repository-composition-receipt.json`: aligned work corpus and exact-commit Level-1 graph proof.

Neither receipt contains source content or code. A nonzero `code_failed_files`, or
`code_tree_sitter_complete=false`, blocks a claim that the structural graph is complete.

## 4. Freeze and rehearse Think without model egress

Calculate the exact import receipt digest, then freeze batches with the same batch size used during
composition:

```bash
IMPORT_SHA256="$(sha256sum '/absolute/protected/github-trial/composed/work-import-receipt.json' | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py think-preflight \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --import-receipt '/absolute/protected/github-trial/composed/work-import-receipt.json' \
  --import-receipt-sha256 "$IMPORT_SHA256" \
  --output '/absolute/protected/github-trial/composed/think-preflight-receipt.json' \
  --batch-size 10

PREFLIGHT_SHA256="$(sha256sum '/absolute/protected/github-trial/composed/think-preflight-receipt.json' | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py think-scripted \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --preflight-receipt '/absolute/protected/github-trial/composed/think-preflight-receipt.json' \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --output '/absolute/protected/github-trial/composed/think-scripted-receipt.json' \
  --batch-limit 1
```

The scripted stage makes zero external model calls. Use it before considering a live run.

## 5. Run bounded live Think only after separate approval

Read `physical_call_ceiling` from the preflight receipt. After the company explicitly approves model
egress for this corpus and the exact ceiling, run:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py think-live-codex \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --preflight-receipt '/absolute/protected/github-trial/composed/think-preflight-receipt.json' \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --output '/absolute/protected/github-trial/composed/think-live-receipt.json' \
  --batch-limit 1 \
  --acknowledge-external-model-data-egress \
  --acknowledge-physical-call-ceiling '<exact-preflight-ceiling>'
```

Do not add either acknowledgment speculatively. A failed or retryable batch is not a successful
company trial even when a receipt exists.

## Current graph boundary

The compose stage builds and aligns the exact-commit Level-1 structural graph. Think currently uses
the GitHub work Evidence; it does not automatically place arbitrary code chunks into the model
prompt. Graph-assisted model context remains the next measured boundary and must retain exact commit,
path, line and access provenance. This runbook must not be used to claim precise Rust/Go call graphs,
automatic impact analysis or production readiness.
