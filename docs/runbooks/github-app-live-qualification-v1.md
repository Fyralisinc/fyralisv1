# GitHub App live-qualification handoff

This runbook records the human inputs required to begin **GH-I-live**. It does not authorize a live
request, production use or model egress. GH-I-local tests the same authentication request and
client path with injected synthetic responses only.

## GitHub App settings

Create or select a GitHub App owned by the consenting GitHub Cloud organization or user account.
Install it on **Only select repositories** and choose only the repositories approved for the test.
Do not select all repositories or automatic access to future repositories.

Repository permissions:

- Metadata: read-only (GitHub supplies this required permission);
- Issues: read-only;
- Pull requests: read-only; and
- Contents: read-only.

Leave Actions, Checks, Deployments, Members and other capabilities disabled unless a later reviewed
scope explicitly needs them. Do not grant any write or administration permission. A webhook is not
required for the first bounded polling qualification, and no public webhook endpoint is currently
authorized.

Generate a private key from the App settings. Store the downloaded PEM outside the repository in
an approved secret manager or protected local secret path; never paste it into chat, Git, JSON
configuration, command history, logs or test fixtures. Installation tokens are generated at run
time and must never be stored as configuration.

## Information to provide to the implementation owner

Provide non-secret values only:

1. the consenting GitHub Cloud organization or user login and confirmation that you may authorize
   read access;
2. the exact selected repository URLs;
3. the GitHub App ID;
4. the App installation ID;
5. the account's immutable provider ID and whether it is an organization or user; and
6. confirmation that the four permissions above are read-only and repository selection is
   `selected`.

Separately identify the approved external secret reference holding the App private key. Do not
send the key value. Before any request, the implementation owner will construct a disabled
installation authority, bind repository URLs to immutable IDs through discovery, show the final
scope for review and require explicit live-read authorization.

## What GH-I-live must prove

The live gate must record content-free evidence for App identity, returned token scope, selected
Repository discovery, history counts, pagination, rate headers, revision ordering, deletion/access
behavior and safe diagnostics. It remains a sandbox compatibility result—not production approval,
deployment authorization, model egress or permission to enable Think.

The first bounded runner is `scripts/run_github_live_qualification.py`. It accepts only non-secret
authority IDs on the command line, plus an absolute path to a mode-0600 PEM and an absolute fresh
output directory outside the checkout. It writes protected raw/normalized artifacts and a
content-free `qualification-receipt.json`; it does not store the PEM or minted token. A successful
small run does not close the pagination, stale-open, revision, deletion, access or generation gates.

Future fresh runs use the corrected history policy: all open issues/PRs, closed work in the approved
window, and complete comments/reviews for that bounded selected-work set. This path is currently
provider-free qualified only; do not represent the earlier live receipt as proof of it. Incremental
runs additionally require the protected prior receipt and digest, reread all open work, and use the
prior capture start as the closed-work cursor. They do not infer deletion from absence. The corrected
initial/refresh lifecycle still requires a separately authorized live qualification.
