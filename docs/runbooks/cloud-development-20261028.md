# Start Fyralis cloud development

Use repository `Fyralisinc/fyralisv1`, branch `codex/cloud-consolidated-20261028`.
The cloud source starts at `ccf4d2a0`; later commits on this branch add only the scoped CLI
preflight, its workflow and these setup records. Independent branch candidates and inherited
test failures remain documented in `docs/reports/cloud-source-baseline-20261028.md`.

## Prepare a Codex Cloud environment

In ChatGPT web or desktop, choose Work in → Cloud → Select environment → Create environment.
Select the repository and ask setup to check out the branch above before installing its locked
dependencies. Review the prepared setup and publish it. Check the actual task branch and commit
again after starting a task; a default-branch checkout is not the published cloud source.

Suggested setup request:

> Prepare a development environment for Fyralisinc/fyralisv1 using branch
> codex/cloud-consolidated-20261028. Use Python 3.12, uv and Node 20.19 or newer. Install the
> repository's locked Python and frontend dependencies, build the frontend and install
> @openai/codex@0.165.0-alpha.1.2. Run scripts/check_cloud_codex_cli.py with no model credentials.
> Prepare an empty local PostgreSQL development service for scoped tests. Use synthetic fixtures;
> do not import company databases, run model calls or resume any existing campaign. Keep known
> backend assertion failures and missing legacy gates explicit. Report the exact source commit,
> versions and executed checks before publishing the environment.

The corresponding installation commands, after selecting that branch, are:

```sh
uv sync --locked --all-groups
npm install --global --ignore-scripts @openai/codex@0.165.0-alpha.1.2
PYTHONPATH=src:. uv run --no-sync python scripts/check_cloud_codex_cli.py --codex "$(command -v codex)"
```

Then run `npm ci` and `npm run build` inside `web/`. Do not run `make check` as the first
installation signal: the inherited broad gate has known failures. The focused Linux workflow
`.github/workflows/cloud-cli.yml` records its separate offline result.

## Authenticate the CLI on the chosen cloud host

Cloud account sign-in and the CLI's own stored login are separate. After the environment is
prepared, run `codex login --device-auth` in its terminal and complete the displayed sign-in in
your own browser. Device-code login must be enabled in the account/workspace settings. Never
paste an auth cache into the repository or a setup prompt. The offline GitHub Actions job needs
no login, model API key or company connection.

## What the preflight establishes

The gate checks the pinned executable, real native exec help parsing, required resume options,
effective feature settings and all distinct native MCP configuration lanes. Existing focused
tests separately exercise actual local MCP calls, bearer rejection and explicit search broadening.
These checks establish startup/configuration and local tool components, not an authenticated
model conversation or complete company workflow.

The pinned Mac build reports `unified_exec=true` despite `--disable unified_exec`. The receipt
shows requested and reported settings separately. It does not claim this legacy flag enforces
host-tool confinement. Actual CLI → authorized tool → corrected response → saved app readback
still needs a bounded, separately authorized synthetic canary on the chosen host before company
data is connected. No live allowance or paused run is reopened by environment preparation.

Official references: [cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments)
and [headless CLI login](https://learn.chatgpt.com/docs/auth#login-on-headless-devices).
