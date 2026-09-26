# GitHub company-trial handoff

This runbook connects one or more explicitly approved GitHub Cloud Repositories from one App
installation to the existing Fyralis Evidence, grounding, minimal code-retrieval graph and Think
paths. It is a controlled company-data test, not production deployment qualification. The commands
never write to GitHub. Live Think is a separate,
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
6. Install the qualified parser and local code-embedding extras with
   `uv sync --frozen --extra code-index --extra code-embeddings`. The company-trial composition
   selects exact-pinned CocoIndex Core and, when explicitly configured, an exact-pinned local ONNX
   embedder. A base installation without the applicable extra fails closed.
7. For hybrid lexical/vector retrieval, download the public Apache-2.0 model artifacts outside the
   checkout from the exact immutable revision below. This is an explicit operator setup step; the
   Fyralis runtime never downloads model code or artifacts:

```bash
MODEL_ROOT='/absolute/protected/models/jina-embeddings-v2-base-code-516f4baf'
MODEL_REVISION='516f4baf13dec4ddddda8631e019b5737c8bc250'
MODEL_BASE="https://huggingface.co/jinaai/jina-embeddings-v2-base-code/resolve/${MODEL_REVISION}"
install -d -m 700 "${MODEL_ROOT}/onnx" "${MODEL_ROOT}/1_Pooling"
for MODEL_FILE in \
  'onnx/model_quantized.onnx' \
  'tokenizer.json' \
  'tokenizer_config.json' \
  'special_tokens_map.json' \
  'config.json' \
  '1_Pooling/config.json' \
  'README.md'
do
  curl --fail --location --silent --show-error \
    "${MODEL_BASE}/${MODEL_FILE}?download=true" \
    --output "${MODEL_ROOT}/${MODEL_FILE}"
done
chmod -R go-rwx "${MODEL_ROOT}"

PYTHONPATH=src:. .venv/bin/python - "${MODEL_ROOT}" <<'PY'
import sys
from pathlib import Path
from fyralis.code_index import PinnedJinaCodeEmbedderV1

model = PinnedJinaCodeEmbedderV1(Path(sys.argv[1]))
print(f"verified pinned local code model: digest={model.model_digest} dimensions={model.dimensions}")
PY
```

The constructor verifies all seven SHA-256 digests, exact dependency versions, ONNX input/output
shape and local CPU inference configuration. Treat any failure as a stop condition. The model path
is configuration, not a credential, but it must remain an absolute nonsymlink directory outside the
Repository. Omit all `--code-embedding-model-root` flags below only when intentionally running the
lexical/exact-symbol control path.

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

### Refresh an existing qualification

Never overwrite a prior capture. For a later poll, use a fresh output directory and provide the
protected prior receipt plus its exact digest:

```bash
PREVIOUS_RECEIPT='/absolute/protected/github-trial/qualification/qualification-receipt.json'
PREVIOUS_SHA256="$(sha256sum "${PREVIOUS_RECEIPT}" | cut -d' ' -f1)"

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
  --previous-qualification-receipt "${PREVIOUS_RECEIPT}" \
  --previous-qualification-receipt-sha256 "${PREVIOUS_SHA256}" \
  --output-root '/absolute/protected/github-trial/qualification-refresh-1' \
  --acknowledge-live-read
```

Refresh re-reads every open issue/PR and reads closed work updated since the prior capture began.
It verifies the exact same tenant, source, installation generation and Repository before contacting
GitHub. If the prior cursor is outside the approved history window, perform a new initial capture.
Absence never creates deletion Evidence. After checking out the newly qualified exact commit, run
composition with the refreshed qualification and a new output directory. Composition writes
`overlay-reconciliation-receipt.json`; it may deactivate an old unmerged-PR code overlay that is no
longer in the complete open inventory, but it does not delete Evidence or explain why the PR is
absent.

## 2. Check out the exact qualified commit

Read `repository.commit_sha` and `repository.full_name` from the content-free qualification receipt:

```bash
git clone 'git@github.com:<owner>/<repository>.git' '/absolute/github-trial/repository'
git -C '/absolute/github-trial/repository' checkout --detach '<qualified-commit-sha>'
git -C '/absolute/github-trial/repository' status --short
```

The final command must print nothing. The compose command independently verifies the checkout root,
HEAD, modified files and untracked files before reading code.

## 2.5 Verify local readiness before composition

Run the read-only doctor with the exact qualification/checkout pairs and migrated database intended
for composition:

```bash
export FYRALIS_GITHUB_TRIAL_DATABASE_URL='postgresql:///fyralis_github_trial'

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py doctor \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --repository-root '/absolute/github-trial/repository' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --code-embedding-model-root "${MODEL_ROOT}"
```

Omit `--code-embedding-model-root` for an intentional lexical-only composition. Repeat both root
flags in matching order for several Repositories. Continue only when the single JSON line reports
`"status":"ready"`, the expected Repository/commit pairs, exact migration-set digest, pgvector
`0.8.6`, and the requested lexical or hybrid mode. The doctor makes no GitHub request, database
write, external model call or Think run. It is a point-in-time prerequisite check, not reusable
authority: `compose` independently repeats every exact receipt and checkout validation.

## 3. Import work and build the graph plus local vectors

```bash
export FYRALIS_GITHUB_TRIAL_DATABASE_URL='postgresql:///fyralis_github_trial'

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --repository-root '/absolute/github-trial/repository' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --output-directory '/absolute/protected/github-trial/composed' \
  --assimilation-batch-size 10 \
  --code-embedding-model-root "${MODEL_ROOT}"
```

This produces:

- `work-import-receipt.json`: Evidence, exact Repository/actor grounding and readiness proof;
- `repository-composition-receipt.json`: aligned work corpus and exact-commit minimal retrieval-
  graph proof; and
- `overlay-reconciliation-receipt.json`: current open-PR inventory and count of optional PR code
  overlays retired under the exact installation authority.

Neither receipt contains source content or code. A nonzero `code_failed_files`, or
`code_tree_sitter_complete=false`, blocks a claim that the structural graph was fully published.
For a hybrid build, also require `code_embedding_enabled=true`, `code_embedding_complete=true`, and
`code_embedded_chunks + code_reused_chunk_embeddings = code_chunk_count`. Composition rejects a
partial vector generation. Embeddings are computed locally; this stage performs no model-provider
egress and no Think run.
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
  --assimilation-batch-size 10 \
  --code-embedding-model-root "${MODEL_ROOT}"
```

Repeat every `--qualification-root` on preflight, scripted Think and live Think commands. Multi-
Repository composition imports work once under the shared installation authority, builds one exact
graph generation per Repository, and writes `github-multi-repository-composition-v1`. Duplicate,
missing, cross-installation or checkout-mismatched inputs fail closed.

### Publish lexical search first, then build hybrid search in the background

On CPU-only machines, prefer the progressive command. It completes the vector-free CocoIndex graph
first and publishes it as the current exact-commit generation. Only after that succeeds does it
launch the existing resumable hybrid composition as a detached job:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py \
  compose-progressive-background \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --repository-root '/absolute/github-trial/repository' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --lexical-output-directory '/absolute/protected/github-trial/composed-lexical' \
  --hybrid-output-directory '/absolute/protected/github-trial/composed-hybrid' \
  --assimilation-batch-size 10 \
  --code-embedding-model-root "${MODEL_ROOT}" \
  --job-directory '/absolute/protected/github-trial/compose-hybrid-job' \
  --timeout-seconds 7200
```

The command prints the completed lexical composition summary before the queued hybrid job state.
While that job is `queued` or `running`, use the lexical composition receipt without passing a code-
embedding model to the Think command. Lexical, exact-symbol and structural-neighbor retrieval are
available; semantic vector retrieval is not.

When `compose-job-status` reaches `succeeded`, switch new Think runs to the hybrid composition
receipt and pass the exact model root. The complete hybrid generation atomically becomes current and
the lexical generation becomes retired. A stale lexical receipt then fails current-generation
checks; it must not be reused. If the hybrid job fails, times out or is cancelled, the lexical
generation remains current and usable, while retry reuses any durable embedding checkpoints.

For a multi-Repository command, every hybrid generation is staged as `ready` first. Repository
heads switch together in one database transaction only after all builds succeed and the replacement
composition receipt is sealed. A failure in the last Repository therefore leaves the complete
earlier lexical set current; Fyralis never exposes a mixed lexical/hybrid aggregate between the two
receipts. A receipt left by a failed final promotion is not authority to proceed: only a `succeeded`
job state and current-generation checks authorize its use.

Keep the two output directories separate. Their receipts describe different immutable generation
identities and readiness levels for the same Repository commit. The command performs no provider
read, external model call, SCIP/language-server work or Think run. SCIP and live language servers
are outside the GitHub V1 completion path; do not add their experimental commands or artifacts to
this workflow.

### Run the same composition as a bounded local background job

On a CPU-only host, the first vector build can take tens of minutes. Use `compose-background` when
the terminal must return immediately. It persists only path/configuration values and the database
environment-variable **name** in a private external job directory; it never persists the database
URL. The child runs the exact `compose` command above, at a lower operating-system scheduling
priority, under an explicit wall-clock deadline:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose-background \
  --qualification-root '/absolute/protected/github-trial/qualification' \
  --repository-root '/absolute/github-trial/repository' \
  --database-url-env FYRALIS_GITHUB_TRIAL_DATABASE_URL \
  --output-directory '/absolute/protected/github-trial/composed' \
  --assimilation-batch-size 10 \
  --code-embedding-model-root "${MODEL_ROOT}" \
  --job-directory '/absolute/protected/github-trial/compose-job' \
  --timeout-seconds 7200
```

Choose the deadline for the named local test; `7200` is an example, not a production SLO. Inspect,
cancel or retry that exact job with:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose-job-status \
  --job-directory '/absolute/protected/github-trial/compose-job'

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose-job-cancel \
  --job-directory '/absolute/protected/github-trial/compose-job'

PYTHONPATH=src:. .venv/bin/python scripts/run_github_company_trial.py compose-job-retry \
  --job-directory '/absolute/protected/github-trial/compose-job'
```

Only `succeeded` authorizes using the normal composition receipts. `failed`, `timed_out` and
`cancelled` are terminal and require inspection or an explicit retry. The worker verifies Linux
process start identities before signaling so a recycled PID is not treated as the job. A deadline
kills the matching detached job process group. The graph service still stages the complete
generation and atomically promotes it only after all vectors exist, so a failed build cannot become
current.

While vectors are being built, `compose-job-status` includes content-free
`embedding_progress` for the current attempt: exact Repository/generation identity, total chunks,
chunks already reused from cache and chunks completed so far. Each validated eight-input model
batch is checkpointed in the tenant/model/input-addressed derived cache before the next batch. If
the process fails, times out or is cancelled, a retry reuses those checkpoints and embeds only the
missing chunks. An attempt-specific progress file prevents a retry from showing stale counts from
the earlier attempt.

Checkpoint rows are not a published graph: they contain no source text, have no Repository head or
generation visibility, cannot be returned by code Search, and do not authorize Think. Generation
rows, graph-linked chunk vectors, composition receipts and head promotion still commit only in the
existing final transaction after complete coverage. Partial derived-cache purge and deployed
retention remain production requirements.

This is local lifecycle control, not resource isolation: detaching prevents the caller from
blocking and the positive nice increment gives foreground CPU work priority, but the job still
shares CPU, RAM and database capacity with other processes. Do not run multiple jobs on one output
or database. Production still needs a deployed durable scheduler, explicit CPU/memory isolation,
restart ownership and operated metrics.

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
  --code-embedding-model-root "${MODEL_ROOT}" \
  --acknowledge-external-model-data-egress \
  --acknowledge-physical-call-ceiling '<exact-preflight-ceiling>'
```

Do not add either acknowledgment speculatively. A failed or retryable batch is not a successful
company trial even when a receipt exists.

## Current graph boundary

The compose stage builds and aligns the exact-commit structural graph and, when the model root is
provided, a complete local vector projection. During the live
State-only v53/v35 turn, the model receives its normal Evidence/State context first. It may call the
private `search_code_v2` tool at most twice per model session. Each of its one to four bounded
questions must cite opaque Evidence handles already visible in that frozen turn. Candidate queries
are bounded, questions receive fair shared-budget coverage, and no excerpt can exceed 6,000
characters. Source and operator paths rank ahead of test/benchmark paths when otherwise relevant.
Fyralis—not the model—resolves the handles, selects the currently readable Repository and either its
exact default composition or one active unmerged PR effective view, fuses lexical, exact-symbol and
semantic rankings, expands one hop through proven structural edges, and returns actual cited excerpts. The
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
  --overlay-output '/absolute/protected/github-trial/pull/github-pull-code-overlay.json' \
  --code-embedding-model-root "${MODEL_ROOT}"
```

The command resolves the authored PR Evidence and current open provider-lifecycle Evidence from the
canonical database; it has no Evidence-ID, lifecycle, changed-path, Repository, commit or generation
override. It builds only provider-listed nonremoved head files as a ready graph and registers the
effective base-minus-changed plus head-changed view.
Its success receipt contains no source or code and reports zero model calls and Think runs.
When hybrid search is enabled, every active PR overlay must be rebuilt with the same pinned model
root as its default composition. The overlay receipt must report complete embedding coverage;
otherwise semantic retrieval fails closed rather than searching a different snapshot.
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
