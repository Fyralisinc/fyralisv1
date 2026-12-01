# Git and GitHub workflow

This is the single source of truth for how we use git and GitHub. It applies to humans and AI
agents alike. `CONTRIBUTING.md` is the short human-facing summary and `AGENTS.md` carries a small
set of hard rules that must stay a strict subset of this document. If you change a rule here,
update those two files in the same PR.

The policies in this document apply immediately. GitHub rulesets, CODEOWNERS, PR templates,
release automation, deployment automation and automated checks are target enforcement: they must
not be described as installed until their files or GitHub settings exist. Until then, follow the
same rules manually and track installation as explicit deferred work.

### Temporary consolidation bootstrap

`main` currently predates the audited consolidated system. Until the repository owner reconciles
`codex/fyralisv1-consolidated` with `main`, governance and cutover branches may start from and open
PRs against `codex/fyralisv1-consolidated`. This is the only base-branch exception. It expires when
`main` becomes the confirmed current development trunk; no direct push to either branch is allowed.

## 1. Hard rules

These always apply.

1. Never commit or push to `main`. All changes reach it through a pull request.
2. Never force-push, except `--force-with-lease` on your own branch that has not been reviewed.
3. Never run destructive commands (`reset --hard`, `clean -fd`, `checkout -- .`, `branch -D`,
   `stash drop`, `filter-repo`) without explicit instruction, and state what will be lost first.
4. Never commit secrets, `.env` files, credentials or real tenant or customer data. If one is
   committed, stop and report it (see [Secrets](#8-secrets-and-sensitive-data)).
5. Never edit, reorder or delete an existing migration. Add a new forward-only, idempotent one.
6. Never create tags, GitHub Releases or version bumps by hand, and never change GitHub settings,
   rulesets, environments, secrets or workflow permissions.
7. Open or merge a PR only when asked (agents) or when your change is ready (humans).
8. Never skip hooks or checks (`--no-verify`) to get something through. Fix the cause.

## 2. The model at a glance

We use **trunk-based development** with short-lived branches.

```
feature branch ──PR──▶ main ──planned auto──▶ staging
                         │
                  planned release PR
                         │ merge
                      tag vX.Y.Z ──approval──▶ production
```

- Treat `main` as protected and always releasable, even before the GitHub ruleset is installed.
- Work happens on short-lived branches, merged by PR with **squash merge**, so `main` has one
  commit per change.
- The target release is a **tag on `main`**, created by release automation once installed, not a
  long-lived branch.
- Unfinished work does not live on long-lived branches. If it must merge incomplete, gate it behind
  a feature flag only when a concrete current requirement justifies one (see Engineering
  simplicity in `AGENTS.md`) and record the flag's removal gate.

## 3. Branches

### Naming

`<type>/<short-kebab-description>`

| Prefix      | Use                                            |
|-------------|------------------------------------------------|
| `feat/`     | New behavior                                   |
| `fix/`      | Bug fix                                        |
| `refactor/` | Restructuring without behavior change          |
| `perf/`     | Performance improvement                        |
| `test/`     | Tests only                                     |
| `docs/`     | Documentation only                             |
| `chore/`    | Tooling, repo maintenance, dependency updates  |
| `ci/`       | CI and workflow changes                        |

Examples: `fix/ingest-dedup-race`, `feat/ceo-view-refresh`, `chore/repo-standards`.

### Rules

- One branch per change. Do not stack unrelated work on one branch. If you find an unrelated
  problem, note it in `docs/learnings/todo.md` or in the PR, and leave it out of this branch.
- Branch from freshly fetched `origin/main`.
- Aim to merge within days. A branch that lives for weeks is a design smell: split the work.
- Delete your branch after merge (GitHub does this automatically).

### Starting work

```bash
git status                      # know what is already in the working tree
git fetch origin --prune
git switch -c feat/short-description origin/main
```

If the working tree already contains changes you did not make, do not stash, reset or overwrite
them. Report them and work around them.

## 4. Commits

### Format

[Conventional Commits](https://www.conventionalcommits.org/):

```
type(scope): imperative subject

Optional body explaining why, what was considered and rejected, and the risk.

Refs: #123
```

### Types

| Type       | Meaning                                   | Release effect (pre-1.0) |
|------------|-------------------------------------------|--------------------------|
| `feat`     | New behavior                              | minor                    |
| `fix`      | Bug fix                                   | patch                    |
| `perf`     | Performance improvement                   | patch                    |
| `refactor` | No behavior change                        | none                     |
| `test`     | Tests only                                | none                     |
| `docs`     | Documentation only                        | none                     |
| `build`    | Build system or dependencies              | none                     |
| `ci`       | CI configuration                          | none                     |
| `chore`    | Maintenance                               | none                     |
| `revert`   | Reverts an earlier change                 | patch                    |

A breaking change adds `!` after the type or scope and a `BREAKING CHANGE:` footer describing the
migration path, for example `feat(api)!: remove v1 ingest endpoint`.

### Scopes

Use the module or layer touched. Suggested scopes: `app`, `product`, `reasoning`, `domain`,
`ingest`, `platform`, `lib`, `db`, `ui`, `ci`, `deps`, `docs`. Omit the scope when a change is
truly cross-cutting. Keep the list consistent; add a scope here before introducing a new one.

### Subject line

- Imperative mood ("add", "fix", "remove"), not "added" or "adds".
- At most 72 characters, no trailing period.
- Says what changed, specifically: `fix(ingest): dedupe on source_channel and external_id`, not
  `fix stuff` or `updates`.

### Body and footers

- Add a body whenever the reason is not obvious from the subject. Explain **why**, not what the
  diff already shows. Wrap at about 72 columns.
- Reference issues in the footer: `Refs: #123` or `Fixes: #123`.
- Do not include secrets, tenant data or internal URLs in messages.

### Atomic commits

- Each commit is one logical, reviewable change that builds and passes the checks relevant to it,
  so `git bisect` stays useful. Do not commit broken intermediate states.
- Separate commits for independently reviewable concerns: a migration, a behavior change, its
  tests, documentation. Tests ship in the same PR as the behavior they prove.
- No drive-by changes: no unrelated reformatting, import reordering, renames or whitespace churn.
  A formatting-only change goes in its own `style`/`chore` commit, or does not happen.

### Staging deliberately

```bash
git add path/to/file.py     # or: git add -p
git diff --staged           # review before every commit
git commit
```

Do not use `git add -A` or `git commit -a` blindly. Check `git status` for files you did not mean
to include.

### What never gets committed

- Secrets, tokens, `.env` files, private keys, real customer or tenant data.
- Build output, caches, logs, local databases, editor files, large binaries.
- Generated files, unless the repository already tracks them on purpose.
- Lockfile changes without a matching dependency change; change the manifest and lockfile in the
  same commit.

## 5. Keeping a branch current, and rewriting history

| Situation                                           | Allowed                                              |
|-----------------------------------------------------|------------------------------------------------------|
| Your branch, not pushed or not yet reviewed         | Amend, interactive rebase, `--force-with-lease`      |
| Your branch, review has started                     | Add commits; merge `origin/main` in if you must update |
| Someone else's branch                               | Do not rewrite. Coordinate with the owner            |
| `main`                                              | Never rewrite                                        |
| Undoing a merged change                             | `git revert` through a PR                            |

### Updating from `main`

Before review, rebase:

```bash
git fetch origin
git rebase origin/main
git push --force-with-lease
```

After review has started, avoid rewriting shared history: merge `origin/main` into the branch
instead. Squash merge flattens history anyway, so this costs nothing at merge time.

After resolving conflicts, understand both sides, re-run the checks for the affected area, and
mention any non-trivial resolution in the PR.

### Clean up before asking for review

Squash `wip`, `fixup`, `typo` and "address feedback" noise into the commits they belong to
(`git commit --fixup` plus `git rebase -i --autosquash`). History should read as a plan, not a
diary. Because the PR is squash-merged, the PR title and description become the permanent record,
but clean commits make review and bisecting on the branch easier.

## 6. Pull requests

### Size and scope

- One purpose per PR. As a rough guide, keep it under about 400 changed lines excluding
  generated files and migrations. If it is larger, split it or explain why it cannot be.
- Do not mix refactors with behavior changes unless the refactor is required for the change.

### Lifecycle

1. Open as a **draft** while work or checks are incomplete.
2. Self-review the full diff: remove debug code, stray TODOs, commented-out code and accidental
   files.
3. Confirm the branch is current with `main` and the relevant checks pass.
4. Mark ready for review.
5. Address feedback, then merge when approved and checks are green.

### Title

The PR title must be a valid Conventional Commit, because it becomes the squash commit on `main`
and drives the changelog and version bump.

### Description

Once `.github/pull_request_template.md` exists, use it. Until then, include the same fields
directly in the PR description:

- **What and why**: the requirement or problem, in one or two sentences.
- **Affected paths**: producers, consumers and wiring touched, per the lifecycle accounting rules
  in `AGENTS.md`.
- **Proof**: what was actually executed, scoped to the change. Keep component, provider-free,
  live-model and production claims separate. State remaining gaps and unverified requirements.
- **Migration and config impact**: new migrations, environment variables, flags. State whether a
  migration was applied to a fresh database and to the previous schema.
- **Rollout and rollback**: how it ships, how to undo it. Remember the schema cannot be rolled back.
- **Records updated**: which `docs/learnings/` files changed, or why none needed to.
- **Manual follow-ups for the owner**: any GitHub settings, secrets or environment changes needed.

### Review

- Address every comment: change the code or reply with a reason. Do not resolve threads you did
  not address, and do not dismiss or bypass reviews.
- Sensitive paths (see [section 7](#7-migrations-and-sensitive-paths)) require owner review.
  CODEOWNERS will enforce that requirement once installed.
- Reviewers: check behavior, tests proportionate to the change, migration safety, security
  implications and that the PR matches its description.

### Merging

- Squash merge only. Review the final commit message before confirming: title is a Conventional
  Commit, body is the useful part of the description.
- Merge only with approvals and all required checks green. Do not merge your own PR past a failing
  required check.
- Delete the branch after merge. GitHub may do this automatically once configured.

## 7. Migrations and sensitive paths

### Migrations

- Add a new forward-only, idempotent migration. Never edit, reorder or delete an existing one;
  historical migrations are evidence.
- There is no schema rollback. Roll forward.
- Use **expand/contract**: add the new column or table first so old and new code both work, deploy
  the code, and remove the old structure in a later release.
- During a deploy both application versions run briefly, so a migration must not break the
  previous version. A code rollback must still work against the new schema.
- Migrations run as an explicit deploy step before the application rollout.

### Sensitive paths

`.github/`, `migrations/`, access-control and platform code, and anything covered by CODEOWNERS are
sensitive. Change them only when the task requires it. For `.github/` changes specifically:

- Keep CI job names stable. The planned branch protection will depend on them.
- Call out any change to required checks in the PR.
- Pin third-party actions to a full commit SHA, and use least-privilege `permissions:` blocks.

## 8. Secrets and sensitive data

- Never commit secrets, tokens, `.env` files, private keys or real customer or tenant data. Add
  new configuration keys to `.env.example` with placeholders.
- Treat logs, fixtures, proof bundles and screenshots as potentially sensitive and scrub them
  before committing.
- Secrets belong in environment secrets or the cloud secret manager.

### If a secret is committed

1. Stop. Do not push if it is still local; if it was pushed, tell the owner immediately.
2. Treat the secret as compromised. The owner **rotates it**. Deleting it in a later commit does
   not remove it from history.
3. History cleanup (`git filter-repo`, forced updates) is an owner decision, never done unilaterally.
4. Add or tighten scanning (`gitleaks`) so it cannot recur.

## 9. Dependencies

- Do not add or upgrade a dependency without a reason, stated in the PR, along with its license and
  the lockfile change. Prefer no new dependency.
- Dependabot or Renovate PRs follow the same rules as any other PR and must pass CI.
- Run the dependency audit (`pip-audit` or equivalent) when dependencies change.

## 10. CI and required checks

- Target required checks on `main` include lint, type checks, tests, `import-linter` contracts,
  migration checks and security scanning. Once installed, the branch ruleset is authoritative.
  Until then, the PR must report which relevant checks were run manually.
- Run the checks relevant to your change locally before pushing. Run the smallest checks that prove
  the change, in line with the testing-scope rules in `AGENTS.md`.
- Do not push a branch that knowingly fails the checks you were asked to satisfy.
- If a check is flaky or broken for reasons unrelated to your change, report it. Do not disable it
  or weaken it to get your PR through.

## 11. Releases, deployment and hotfixes

### Versioning

[Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`. While pre-1.0 (`0.x.y`), minor
versions may include breaking changes; mark them with `!` regardless so the changelog is honest.

### Target release flow

This flow becomes operational only after the release and deployment automation is installed.

1. Merged Conventional Commits accumulate on `main`.
2. The configured release automation maintains a **Release PR** with the version bump and
   changelog.
3. Merging the Release PR creates the tag `vX.Y.Z` and the GitHub Release.
4. The tag triggers the production build and deploy workflow.

Do not create tags, releases, version bumps or manual `CHANGELOG.md` edits.

### Artifacts and environments

- Build each container image once per commit; tag with the git SHA and, for releases, the version.
  Promote the same image through environments. Never rebuild for production.
- Never deploy `latest` to production. Pin versions.
- The target deployment flow sends `main` automatically to **staging**. **Production** deploys
  from a version tag and requires reviewer approval on the `production` GitHub Environment. Until
  that automation and environment exist, this sentence grants no authority to deploy manually.

### Hotfixes

1. Branch `fix/...` from `main`, open a PR, merge.
2. Release the next patch version (for example, `v1.2.4` after `v1.2.3`) through the normal
   pipeline, including approval.
3. Only if `main` has moved on in ways that cannot ship, create `release/X.Y` from the released
   tag, cherry-pick the fix, and tag from there. Create `release/*` branches only when instructed.

### Rolling back

Redeploy the previous image tag for application-only issues. If a migration has run, roll
**forward** with a corrective migration and a `revert` PR; do not attempt to undo the schema.

## 12. Destructive and risky commands

These require explicit instruction in the current task, and you must state what will be lost
before running them:

`git reset --hard`, `git clean -fd`, `git checkout -- .` / `git restore .`, `git branch -D`,
`git stash drop`/`clear`, `git push --force` (never plain `--force`), `git filter-repo`,
`git rebase` on shared branches, deleting remote branches or tags.

When unsure whether a command can lose work, do not run it. Create a safety branch first
(`git branch backup/<name>`) if a risky operation is genuinely required.

## 13. Rules specific to AI agents

- Read this document before any git operation.
- Do not touch changes you did not make. If the working tree is dirty or the branch is not what
  you expected, report it and stop rather than guessing.
- Do not push, open a PR, merge or delete branches unless the task asks for it.
- Never claim a check passed unless you ran it. Report exactly which checks ran and their result,
  and which did not run and why.
- Do not widen scope to make git state tidier (for example, fixing unrelated commits or branches).
- Do not use hooks bypasses, history rewrites of shared branches, or settings changes to get
  around a failing control. Report the blocker.
- Commit `docs/learnings/` record updates on the same branch as the change they describe.
- If a rule here conflicts with an instruction in the task, follow the safer rule and ask.

### Git closeout report

At the end of any task that touched git, report:

```
Branch: <name> (base: <ref and commit>)
Status: clean | <what remains uncommitted and why>
Commits: <hash> <subject>  (one per line)
Pushed: yes/no (remote branch name if yes)
PR: <link> | not opened
Checks run: <list, with results>   Not run: <list, with reason>
Records updated: <docs/learnings files> | none needed because <reason>
Owner actions needed: <settings, secrets, approvals> | none
Unresolved: <anything left>
```

Never leave finished work uncommitted or on a detached HEAD.

## 14. Enforcement

Instructions drift; tooling does not. The controls below are the intended enforcement set. Where a
control exists, it is the source of truth; where it does not, its installation remains deferred and
the written policy still applies manually:

- **Branch ruleset on `main`**: PR required, required checks, up-to-date branch, linear history,
  no force-push, no deletion, squash merge only, auto-delete head branches.
- **CODEOWNERS** for sensitive paths.
- **commitlint or a PR-title check** for Conventional Commits.
- **pre-commit** for formatting and lint; **gitleaks** for secrets, locally and in CI.
- **CI migration check**: all migrations apply to a fresh database and are idempotent.
- **GitHub secret scanning and push protection**, Dependabot alerts, and CodeQL.
- **release-please** for versions, changelog and tags.

If a rule here has no enforcement, treat adding it as a candidate task rather than assuming it
will be followed.

## 15. Quick reference

```bash
# start
git fetch origin --prune && git switch -c fix/short-description origin/main

# commit carefully
git add -p && git diff --staged && git commit

# tidy before review
git rebase -i --autosquash origin/main
git push --force-with-lease

# update after review has started
git fetch origin && git merge origin/main

# undo a merged change
git revert <sha>        # then open a PR

# where am I, what changed
git status && git log --oneline origin/main..HEAD
```
