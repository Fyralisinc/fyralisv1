# GitHub company-trial handoff

This runbook connects one or more explicitly approved GitHub Cloud Repositories from one App
installation to the existing Fyralis
Evidence, grounding, Level-1 code-graph and Think paths. It is a controlled company-data test, not
production deployment qualification. The commands never write to GitHub. Live Think is a separate,
explicitly acknowledged step because it sends selected Evidence and any model-requested bounded
code excerpts to the configured model provider.

For a controlled A/B on two independently composed identical databases, add
`--evidence-only-control` to one arm. The flag keeps the v52/v34 Evidence/Memory Think path but does
not register `search_code_v2`; all other live gates and composition inputs remain mandatory. Never run
both arms sequentially against one database because the first arm consumes the pending batch.
For a graph-value assay, add `--require-code-context` only to the code-enabled arm. That
evaluation-only switch fails closed if the model finalizes without using `search_code_v2`; it is
mutually exclusive with the control flag. Default company operation keeps code Search optional.

## Prerequisites

1. Create and install a GitHub App using
   `docs/runbooks/github-app-live-qualification-v1.md`.
2. Select the approved Repositories from one installation and grant only read-only Metadata,
   Contents, Issues and Pull requests permissions.
3. Store the App PEM outside this checkout with mode `0600`.
4. Prepare a migrated disposable/local PostgreSQL database and expose its URL through an environment
   variable. Do not place the URL in a committed file.
5. Clone the approved Repository outside this checkout using the tester's existing GitHub access.
   The trial command accepts only a clean checkout at the exact commit returned by GitHub. It will
   not index modified or untracked files.
6. Install the qualified parser extra with `uv sync --frozen --extra code-index`. The company-trial
   composition selects exact-pinned CocoIndex Core; a base installation without that extra fails
   closed when graph construction begins.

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
Run this step into a separate qualification directory for each approved Repository. Every receipt
must describe the same tenant, source instance, connector installation and installation generation.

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
`code_tree_sitter_complete=false`, blocks a claim that the structural graph was fully published.
New receipts state `code_extraction_profile=cocoindex_core_v1` and
`code_syntax_diagnostics_available=false`: successful chunking is not proof that every source file
is syntax-clean. Existing owned-profile receipts remain historical evidence and default to
`owned_tree_sitter_v1` with diagnostics available when read by current code.

The CocoIndex profile has a different exact generation identity. After upgrading from an older
owned-profile trial, use a fresh migrated disposable database and a fresh output directory. Do not
reuse an old composition receipt or PR overlay; rebuild the exact default generation first, then
rebuild any still-authorized overlays against that new base generation.

For several Repositories, repeat paired flags in the same order. The command verifies each pair,
then canonicalizes the aggregate by Repository ID:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose \
  --qualification-root '/protected/github-trial/repo-a/qualification' \
  --repository-root '/checkouts/repo-a' \
  --qualification-root '/protected/github-trial/repo-b/qualification' \
  --repository-root '/checkouts/repo-b' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --output-directory '/protected/github-trial/composed' \
  --assimilation-batch-size 10
```

Repeat every `--qualification-root` on preflight, scripted Think and live Think commands. Multi-
Repository composition imports work once under the shared installation authority, builds one exact
graph generation per Repository, and writes `github-multi-repository-composition-v1`. Duplicate,
missing, cross-installation or checkout-mismatched inputs fail closed.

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

The scripted stage is a real assimilation, not a nondestructive preview: it publishes the selected
route events. Do not run the later live command against that same database and preflight. For a
live run, provision a second empty migrated disposable database, repeat `compose` and
`think-preflight` from the identical protected qualification and exact checkout, verify the new
receipt digests and obtain approval for that new preflight's exact physical-call ceiling. Keep the
scripted database and its receipts as the zero-egress rehearsal artifact.

## 5. Run bounded live Think only after separate approval

Read `physical_call_ceiling` from the preflight receipt. After the company explicitly approves model
egress for this corpus and the exact ceiling, run against the separately composed live database:

```bash
COMPOSITION_SHA256="$(sha256sum '/absolute/protected/github-trial/composed/repository-composition-receipt.json' | cut -d' ' -f1)"

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py think-live-codex \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --preflight-receipt '/absolute/protected/github-trial/composed/think-preflight-receipt.json' \
  --preflight-receipt-sha256 "$PREFLIGHT_SHA256" \
  --composition-receipt '/absolute/protected/github-trial/composed/repository-composition-receipt.json' \
  --composition-receipt-sha256 "$COMPOSITION_SHA256" \
  --code-context-journal '/absolute/protected/github-trial/composed/code-context-receipts.jsonl' \
  --output '/absolute/protected/github-trial/composed/think-live-receipt.json' \
  --batch-limit 1 \
  --acknowledge-external-model-data-egress \
  --acknowledge-physical-call-ceiling '<exact-preflight-ceiling>'
```

Do not add either acknowledgment speculatively. A failed or retryable batch is not a successful
company trial even when a receipt exists.

## Current graph boundary

The compose stage builds and aligns the exact-commit Level-1 structural graph. During the live
State-only v53/v35 turn, the model receives its normal Evidence/State context first. It may call the
private `search_code_v2` tool at most twice per model session. Each of its one to four bounded
questions must cite opaque Evidence handles already visible in that frozen turn. Candidate queries
are bounded, questions receive fair shared-budget coverage, and no excerpt can exceed 6,000
characters. Source and operator paths rank ahead of test/benchmark paths when otherwise relevant.
Fyralis—not the model—resolves the handles, selects the currently readable Repository and either its
exact default composition or one active unmerged PR effective view, searches lexical and exact
symbols, expands one hop through proven structural edges, and returns actual cited excerpts. The
model cannot submit a tenant, Repository, branch, pull request, commit, path, SQL filter or result
limit.

Every excerpt carries Repository ID, exact commit, graph generation, path, line range and digest.
For each successful V2 call, the journal contains one atomic source-text-free V4 use record binding
that exact excerpt provenance and each need's default-versus-PR-overlay selection to semantic run,
provider attempt and tool-call ordinal. It contains neither search questions, Evidence handles nor
source text. Code remains noncanonical interpretation context; it cannot independently justify a
State mutation, and existing State operations still require issued Evidence handles.

The controlled command registers every supplied default-branch Repository composition and keeps
every result tied to its own Repository, commit and generation. Search runs only across the subset
readable by the Think principal. It does not infer relationships between Repositories.
Only a previously captured, indexed and actively registered PR overlay is eligible for unmerged
base-minus-changed plus head-changed retrieval. PR base/head custody remains the exact comparison
path for branch-specific inspection. This
runbook must not be used to claim precise Rust/Go call graphs, automatic impact analysis, complete
cross-file semantics or production readiness.

## Exact-PR comparison preparation and verification

The provider-free registration command starts from already sealed PR custody; it does not contact
GitHub or create either checkout. Prepare private (`0600`) canonical JSON files for the exact
`GitHubInstallationAuthorityV1` used to seal custody and its
`GitHubPullCodeContextCustodyReceiptV1`. Preserve their SHA-256 values. Use separate clean detached
checkouts at the provider-recorded base and head commits, then run:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose-pr-overlay \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --acquisition-authority '/absolute/protected/github-trial/pull/acquisition-authority.json' \
  --acquisition-authority-sha256 '<exact-sha256>' \
  --pull-custody-root '/absolute/protected/github-trial/pull/custody' \
  --pull-custody-receipt '/absolute/protected/github-trial/pull/custody-receipt.json' \
  --pull-custody-receipt-sha256 '<exact-sha256>' \
  --base-repository-root '/absolute/github-trial/repository-base' \
  --head-repository-root '/absolute/github-trial/repository-head' \
  --composition-receipt '/absolute/protected/github-trial/composed/repository-composition-receipt.json' \
  --composition-receipt-sha256 '<exact-sha256>' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --output '/absolute/protected/github-trial/pull/overlay-composition-receipt.json' \
  --overlay-output '/absolute/protected/github-trial/pull/github-pull-code-overlay.json'
```

The command resolves the authored PR Evidence and current open provider-lifecycle Evidence from the
canonical database; it has no Evidence-ID, lifecycle, changed-path, Repository, commit or generation
override. It builds only provider-listed nonremoved head files as a ready graph and registers the
effective base-minus-changed plus head-changed view.
Its success receipt contains no source or code and reports zero model calls and Think runs.
The separate overlay output is private authority material containing canonical Evidence IDs; keep
it mode `0600`, digest-pin it for comparison preparation and never publish it as a content-free
receipt.
GitHub's Issues and Pull Requests API row IDs may differ for one PR; composition joins them only by
the exact trusted Repository/PR locator and then revalidates native signal type, pull number,
source-primary Repository commitment, readiness and open lifecycle.

With separately authorized exact Repository/PR read access, acquire and seal one open PR using the
same authority identifiers as the default qualification:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_pull_overlay_live_qualification.py \
  --tenant-id '<local-company-id>' \
  --source-instance-id 'github:<installation-id>' \
  --connector-installation-id 'github-installation-<installation-id>' \
  --installation-generation 1 \
  --app-id '<app-id>' \
  --installation-id '<installation-id>' \
  --account-id '<organization-or-user-id>' \
  --account-type organization \
  --repository-id '<repository-id>' \
  --pull-number '<pull-number>' \
  --private-key-path '/absolute/protected/github-app-private-key.pem' \
  --output-root '/absolute/protected/github-trial/pull' \
  --acknowledge-live-read
```

The output directory must be new and private. Preserve `acquisition-authority.json`,
`custody-receipt.json`, `qualification-receipt.json` and `capture/` together. The success receipt
contains no source content and explicitly claims no database write, GitHub write, model egress,
Think activation or production qualification. The wrapper rejects closed PRs and fork heads. It
does not create the exact base/head checkouts or write canonical Evidence; those remain independent
GH-K21 prerequisites. Do not manually synthesize custody from a PR page or use this live component
proof to claim end-to-end or production compatibility.

After registration, use the following comparison-plan command only with the matching frozen V3
Think preflight. Preparing the plan makes zero model calls:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/verify_github_exact_pr_comparison.py prepare \
  --preflight '/absolute/protected/control/think-preflight-receipt.json' \
  --preflight-sha256 '<exact-sha256>' \
  --overlay '/absolute/protected/shared/github-pull-code-overlay.json' \
  --overlay-sha256 '<exact-sha256>' \
  --model '<approved-model>' \
  --reasoning-effort '<approved-effort>' \
  --acknowledge-physical-call-ceiling '<approved-per-arm-ceiling>' \
  --output '/absolute/protected/shared/exact-pr-comparison-plan.json'
```

The later authorized run uses separate disposable databases restored from identical composition:
the control uses `--evidence-only-control`; the candidate uses `--require-code-context`. Each uses
`--batch-limit 1`, the same preflight bytes, model settings and approved per-arm ceiling. Preserve
an empty control journal rather than reusing the candidate journal.

After both arms finish, run `verify` with the exact plan, control receipt, candidate receipt, empty
control journal and candidate V4 journal plus every file's SHA-256. The output proves only that the
pair is eligible for semantic quality adjudication. State-effect counts, code calls and excerpts do
not by themselves prove quality improvement.
