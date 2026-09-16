# GH-J9-local GitHub Repository composition

Date: 2026-09-16

## Outcome

The existing GitHub work-Evidence path and Level-1 code-index path now have one disabled local
composition boundary. It rejects authority or Repository mismatch before either subsystem is
called and emits a content-free combined receipt only after both existing products succeed.

## What is connected

The composition binds the same:

- tenant and GitHub source instance;
- connector installation and installation generation;
- numeric GitHub Repository ID; and
- declared code-generation commit and resulting content-bound graph digest.

The receipt also binds the work-import receipt/corpus, Evidence and ready-route counts, code-index
receipt/generation, structural file coverage, chunks, symbols and edges. Exact replay produces the
same bytes. If code building fails after the idempotent work import, no combined receipt is emitted
and retry safely replays the completed side.

## What is not connected

The only cross-product authority is `repository_scope_only`. There is no claim that a pull request
changed a file, an issue caused a commit, a review refers to a symbol or one code symbol calls
another. Those require provider-supplied PR file/head/base data or separately qualified semantic
evidence. The composition also does not independently verify that a caller-provided workspace came
from the declared Git commit; production requires exact generic workspace custody.

No GitHub request, credential, migration, deployed worker, configuration flag, model call, Think
route or production activation was added.

## Validation

- Nine provider-free composition tests pass, including authority mismatch, cross-Repository
  rejection, partial failure/retry, receipt conflict and exact-generation checks.
- The concrete work-import plus code-build PostgreSQL integration test is present but skipped here
  because local PostgreSQL is unavailable.
- The combined relevant suite passes 151 tests; 21 PostgreSQL-dependent tests are skipped because
  local PostgreSQL is unavailable.
- Ruff, strict source mypy over 214 files, architecture, contract snapshot, release-input, diff and
  changed-file formatting checks pass.
- The existing broad pytest and repository-format baselines remain explicitly non-green.
