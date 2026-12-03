# Contributing to Fyralis

Thanks for helping build Fyralis. This page is the short version. The full rules for branches,
commits, pull requests and releases live in
[`docs/engineering/git-workflow.md`](docs/engineering/git-workflow.md). They apply equally to
humans and AI agents, so there is one set of rules and no second copy to drift.

Until the consolidated branch is reconciled with `main`, the temporary bootstrap base and target
are documented in the workflow. After that gate closes, all new work starts from `origin/main`.

## Quick start

1. Fork or clone the repository and follow the setup steps in [`README.md`](README.md).
2. Read the current implementation state before substantial work:
   `docs/learnings/journey.md`, `decisions.md`, `todo.md` and `learnings.md`, plus the relevant
   file under `docs/plans/`.
3. Create a branch from the latest `main`:

   ```bash
   git fetch origin
   git switch -c feat/short-description origin/main
   ```

4. Make small, focused commits using Conventional Commits.
5. Run the checks that cover your change (see [Checks](#checks)).
6. Open a pull request against `main`.

## Workflow at a glance

- **Trunk-based.** Treat `main` as protected and always releasable even before the GitHub ruleset
  is installed. Nobody pushes to it directly.
- **Short-lived branches.** Name them `feat/`, `fix/`, `refactor/`, `perf/`, `test/`, `docs/`,
  `chore/` or `ci/` plus a kebab-case description. Aim to merge within days.
- **Conventional Commits.** `type(scope): imperative subject`, for example
  `fix(ingest): dedupe on source_channel and external_id`.
- **Squash merge.** Each PR becomes one commit on `main`, so the PR title must be a valid
  Conventional Commit.
- **The target release flow uses tags on `main`**, produced by release automation from merged
  commits once that automation is installed. Do not create tags, versions or changelog entries by
  hand.

## Pull requests

- Keep a PR to one purpose and small enough to review in one sitting.
- Open it as a draft until the relevant checks pass, then mark it ready.
- Until the PR template is installed, include what, why, testing, migration or config impact and
  rollback notes directly in the description.
- Review your own diff before requesting review: no debug code, stray files or unrelated churn.
- Address every review comment, either with a change or with a reason.

## Checks

Run the checks relevant to your change locally before pushing. As CI and the `main` branch ruleset
are installed, they become the enforced source for required checks. The target checks cover:

- lint and type checks;
- tests for the affected behavior;
- architecture contracts (`import-linter`): `lib/` never imports services, and reasoning never
  directly imports app, product or ingest code;
- migrations apply cleanly to a fresh database and are idempotent;
- dependency and secret scanning.

Run the smallest checks that prove your change. You do not need to run unrelated suites.

## Database migrations

Migrations are forward-only and idempotent. Never edit, reorder or delete an existing migration;
add a new one. A schema change must remain compatible with the previous application version:
add first, remove in a later release.

## Secrets and security

- Never commit secrets, tokens, `.env` files, private keys or real customer data. Add new
  configuration keys to `.env.example` with placeholder values.
- Report vulnerabilities privately to the repository owners, not in public issues or PRs.

## Reporting issues and proposing changes

- Use the issue templates once installed. Until then, include reproduction evidence for bugs and
  the requirement and scope for feature requests.
- For larger changes, open an issue or draft PR first so the approach can be discussed before
  significant work is done.
- Record material design decisions in `docs/learnings/decisions.md` and deferred work in
  `docs/learnings/todo.md`, as described in `AGENTS.md`.

## Working with AI coding agents

Agents follow [`AGENTS.md`](AGENTS.md) and the same git workflow document as everyone else. A
human is accountable for every PR an agent opens: review it as you would your own work before
requesting review.
