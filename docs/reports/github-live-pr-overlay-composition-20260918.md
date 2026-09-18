# GitHub exact live PR-overlay composition — 2026-09-18

## Result

GH-K23 passes the pre-model live overlay gate for disposable private PR #3. Generation-2 authority,
fresh repository/PR custody, six ready canonical Evidence items, exact clean checkouts and the
current default graph produced one active unmerged overlay from base
`a20340c4d6bced681b869a20950f3a5fc494cd6f` to head
`d434db476b335140dd72b40d32423acdb2cb3067`.

The content-free receipt at
`/home/sarthak/fyralis-github-live/composed-20260918-pr3-generation-2/pull-3-overlay-composition-receipt.json`
records two changed and indexed Python paths, two parsed files, zero failures, seven symbols, 32
structural edges, nine chunks, zero model calls and zero Think runs. The overlay is registered only
inside the disposable local database container `fyralis-github-pr3-g2`.

The default graph selected 616 of 2,623 files under policy and parsed 615. The existing
`src/fyralis/providers/codex_cli.py` produced one parse failure, so default
`code_tree_sitter_complete=false`. That file is not one of PR #3's changed paths and does not block
the exact overlay fixture, but this evidence cannot support a whole-default-graph completeness
claim.

## Live defect and correction

The first composition failed before graph construction because GitHub's Issues API represented PR
#3 as provider row `5497948000`, while the Pull Requests API represented the same PR as
`4567362694`. Provider-free fixtures had accidentally used one ID for both endpoints. The resolver
was deriving the canonical source-item key from the pull-endpoint ID and therefore found no ready
Evidence.

The corrected resolver selects current ready rows under exact tenant/source authority by the
canonical Repository/PR locator. It accepts only one authored signal and one provider-lifecycle
signal, then verifies the expected pull number, open state, source locator and source-primary
Repository commitment. The endpoint-specific pull ID remains in sealed custody and the composition
receipt. A PostgreSQL regression uses deliberately different issue and pull IDs.

## Authority correction

GitHub reported the selected Repository owner as organization ID `282171586`; generation 1 had been
configured with `170589471`. The owner approved advancing the isolated local authority to generation
2. Both repository and PR were recaptured under generation 2, and no generation-1 artifact was
mixed into composition. The failed generation-1 capture and all earlier receipts remain preserved.

## Validation and claim boundary

The focused PostgreSQL composition tests pass, including the deliberately different issue/pull ID
regression. All 383 tests in the GitHub/code-index/provider/architecture selection passed against
the disposable pgvector PostgreSQL instance, with database tests executed rather than skipped.
Repository-wide semantic Ruff, focused strict mypy, contract snapshots and changed-file formatting
also pass. The global formatting check remains explicitly non-green on the inherited 75-file
baseline; neither changed code file is among those failures. `make lint` cannot start because `uv`
is absent, so its available constituent checks were run directly from `.venv`.

This proves exact live PR acquisition through registered changed-file overlay, not model quality.
No external model received data, Think did not run, GitHub was not modified after the disposable PR
was created, and no production custody, deployment or activation claim is made. A paired model run
remains separately gated by explicit content-egress and physical-call authorization.
