# Slack/Notion source trial — sealed provider-free rehearsal

This runbook covers the implemented TRIAL-5 provider-free lane from read-only Slack/Notion HTTP
capture through sealed normalization, canonical import, Think preflight and scripted Think. The
source stages may contact only the explicitly configured providers; the spammer gate below permits
literal loopback addresses only. No command can contact Codex or another model provider.

It is not authorization to use company data, external credentials or paid model calls. The
provider-free drain exercises the real fixed-count assimilation workflow with a local model fake
that always records `no_change`; it intentionally creates no Object-State effects.

## Preconditions

- Use a fresh one-company database with all V1 migrations applied.
- Create one strict JSON configuration for Slack and one for Notion. Set `enabled: true` only for
  this explicit run. Include the tenant/source/installation generation, provider origin, expected
  workspace identity, exact channel/page allowlist, oldest Slack timestamp and hard HTTP/content
  bounds. Set `credential_reference.variable_name` to a dedicated environment-variable name.
  Never put a token in either file.
- For the disposable live-source rehearsal, set Slack `limits.acquisition_workers` to `4`. Set
  Notion `limits.acquisition_workers` to `2` and
  `http_limits.minimum_request_interval_milliseconds` to `350`; this paces all Notion worker and
  retry request starts through one shared schedule rather than relying on repeated `429` responses.
- Copy the disabled templates in `docs/examples/slack-source-trial-config.json` and
  `docs/examples/notion-source-trial-config.json` outside the repository, replace every approved
  placeholder, and enable only those protected copies. Do not edit the safe defaults in place.
- Keep the database connection string in an environment variable. Never place it directly on the
  command line or in a receipt.
- Calculate receipt SHA-256 values locally and pass the exact digest to the next stage.
- Keep all receipts outside the source tree and on the same protected trial volume as the capture.

## Disposable OAuth onboarding

TRIAL-6B provides a loopback-only onboarding page so the company operator can authorize a
customer-owned Slack app and Notion public integration without sending tokens through chat or
putting them in configuration. Copy
`docs/examples/slack-notion-trial-onboarding-config.json` to the protected disposable trial volume.
Set its approved HTTPS tunnel origin, isolated tenant/output path and customer-owned client IDs.
Keep both client secrets and the independently generated operator access token only in environment
variables named by the file. Never put a client secret, provider token or operator token in JSON.

Render the token-free provider setup values:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/render_trial_oauth_setup.py \
  --configuration /protected/trial/onboarding.json \
  > /protected/trial/oauth-provider-setup.json
```

Create the Slack app in the customer's Slack app-management site from the emitted manifest. It has
user scopes only, creates no bot user, uses no Events API or Socket Mode, and therefore does not
need to be invited to channels. The authorizing user token can enumerate public channels plus only
the private channels, DMs and group DMs that this consenting user can access. It cannot read other
employees' unrelated DMs. A second consenting user is a separate future onboarding/capture session;
this temporary implementation stores exactly one Slack user token and rejects silent replacement.

Create a customer-owned Notion public integration, enter the emitted exact redirect URI, and copy
its OAuth client ID into the protected configuration. The Notion OAuth page picker controls which
pages are shared; the later inventory cannot expand beyond pages visible to that connection.

Start the local service only on loopback, then forward that loopback port through the separately
approved temporary HTTPS tunnel. The tunnel URL must exactly match `public_base_url`; register the
two exact callback URIs before clicking Connect. The service deliberately does not start or manage
the tunnel itself.

```bash
export FYRALIS_SLACK_CLIENT_SECRET='set-outside-shell-history'
export FYRALIS_NOTION_CLIENT_SECRET='set-outside-shell-history'
export FYRALIS_TRIAL_OPERATOR_ACCESS_TOKEN='independently-generated-high-entropy-value'

PYTHONPATH=src:. .venv/bin/python scripts/run_trial_onboarding.py \
  --configuration /protected/trial/onboarding.json \
  --secret-store /protected/trial/secrets/oauth.json \
  --host 127.0.0.1 \
  --port 8765
```

Give the consenting operator the one-time URL
`https://approved-tunnel.example/?access=<operator-access-token>` through the approved private
channel. The query is immediately replaced by a Secure, HttpOnly, SameSite=Strict session cookie
and cannot be reused. OAuth state is provider-bound, ten-minute, single-use and consumed before
exchange. After both callbacks, explicitly select the allowed Slack conversations and Notion pages
and save. The two emitted installation configurations remain `enabled: false`; review them, copy
the stored tokens into the environment variables referenced by those configurations, and only then
enable protected copies for the separately authorized capture command below.

Stop the loopback service and tunnel after selection. The secret store and generated configurations
are mode 0600 below mode-0700 directories and must be destroyed with the disposable trial after the
retention gate. Health output and startup diagnostics contain no credentials. No company OAuth or
tunnel execution is covered by provider-free tests.

## Capture and normalize

The same command resumes an incomplete paginated capture from durable checkpoints. Once capture and
spool manifests exist, it verifies their bytes and exact configuration authority and performs no
provider request. A changed tenant, source, installation generation, allowlist, bound or provider
origin requires a new capture root.

The acquisition worker count and any nonzero minimum request interval are part of capture authority.
Changing either requires a fresh capture and spool root. The interval defaults to zero only for
backward compatibility and fast loopback mocks; do not use zero for the large real-Notion rehearsal.

Slack configurations generated from onboarding also carry the exact selected
`conversation_kinds`. Public-only historical configurations omit the field and retain their prior
configuration digest. For a private/DM selection, capture verifies human-user authority and calls
`conversations.info` separately for each allowlisted ID; it does not durably store a broad private
conversation inventory. Normalized DM and group-DM Evidence carries a typed
`slack_conversation_kind`, a stable conversation display label and its exact source-scoped actor.
The sealed spool deduplicates a thread parent returned by both history and replies. Do not manually
add a conversation kind or ID that was not emitted by the onboarding selection.

```bash
export FYRALIS_TRIAL_SLACK_TOKEN='set-outside-shell-history'
export FYRALIS_TRIAL_NOTION_TOKEN='set-outside-shell-history'

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py capture-normalize \
  --source slack \
  --configuration /protected/trial/slack-config.json \
  --capture-root /protected/trial/slack-capture \
  --spool-root /protected/trial/slack-spool

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py capture-normalize \
  --source notion \
  --configuration /protected/trial/notion-config.json \
  --capture-root /protected/trial/notion-capture \
  --spool-root /protected/trial/notion-spool
```

Unset the token variables after sealed capture. Re-run both commands with the providers stopped to
prove exact artifact-only resume. Do not copy a capture or spool across configurations.

## Canonical import

Use a fresh disposable one-company V1 database with all migrations applied. Import verifies both
capture manifests and both complete spools before writing through the existing Evidence, Object,
binding and route APIs. It does not compose Think.

```bash
export FYRALIS_TRIAL_DATABASE_URL='postgresql://synthetic-user:synthetic-password@127.0.0.1/trial'

PYTHONPATH=src:. .venv/bin/python scripts/run_source_trial.py import \
  --database-url-env FYRALIS_TRIAL_DATABASE_URL \
  --input /protected/trial/slack-capture /protected/trial/slack-spool \
  --input /protected/trial/notion-capture /protected/trial/notion-spool \
  --output /protected/trial/import.json \
  --max-observations 2000000 \
  --max-evidence 5000000 \
  --cohort-size 25 \
  --assimilation-batch-size 10 \
  --import-workers 4 \
  --grounding-catalog /protected/trial/grounding-catalog.json
```

The grounding catalog is optional and must follow
`docs/examples/slack-notion-trial-grounding-catalog.json`. New imports always create one
source-scoped Person Object for each `author_locator`; a catalog label replaces only that Object's
display name and adds explicit aliases. Slack Evidence is bound to its exact channel and actor;
Notion sections are bound to their exact page and source-reported last editor. Curated entity names
and aliases are matched case-insensitively at word boundaries. Equal aliases across multiple
catalog Objects remain unbound as ambiguous. Never use guessed emails, unrestricted named-entity
extraction, or automatic Slack/Notion identity merges in this trial file.

New imports write `trial-canonical-import-v2`, whose binding total is split into container, actor
and curated-entity counts and commits the catalog digest. Historical V1 receipts remain readable,
but changing the adapter header means an earlier V1 database must not be reused: start with a fresh
disposable database, then replay the same V2 spool/catalog before any Think claim.

Repeat the exact command before any Think stage and require the same receipt bytes and no duplicate
Evidence, binding or route. A changed input or output collision fails closed. Once Think publishes
a route, the importer's exact-pending audit deliberately rejects another import replay; preserve the
earlier replay receipt instead of trying to reset route state.

## Think preflight and scripted drain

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

The active `trial-think-preflight-v2` performs no route claim and no semantic run. It measures the same mandatory Retrieval
cost enforced at runtime: Evidence content and locators, each distinct source descriptor and each
distinct bound Object with aliases. It writes no receipt if a fixed batch exceeds the configured
bootstrap budget. Inspect its content-free counts, exact Evidence/route batch membership, corpus
digest, trigger and mandatory-context sizes, maximum search/repair configuration, physical-call
ceiling, rendered-prompt ceiling and estimated input-token ceiling.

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

## Automated spammer gate

`tests/e2e/test_spammer_slack_notion_trial.py` is opt-in and refuses non-loopback providers or a
tenant name that does not contain `synthetic`. Start the sibling Slack and Notion mocks against a
disposable simulator database, supply strict synthetic configuration files and a fresh migrated V1
database, then run:

```bash
export FYRALIS_SPAMMER_SLACK_CONFIG=/protected/trial/slack-config.json
export FYRALIS_SPAMMER_NOTION_CONFIG=/protected/trial/notion-config.json
export FYRALIS_SPAMMER_DATABASE_URL='postgresql://synthetic-user:synthetic-password@127.0.0.1/trial'

PYTHONPATH=src:. .venv/bin/pytest tests/e2e/test_spammer_slack_notion_trial.py -q
```

The credential variables named inside the two configuration files must also be present. The test
captures and normalizes both sources, verifies sealed replay, imports both spools, freezes all exact
membership and drains one batch with the local no-change model. A complete provider-free drain uses
the same preflight receipt repeatedly with a new scripted receipt path until
`remaining_planned_batches` is zero.

### Latest provider-free capacity evidence

On 2026-09-06, a large synthetic run captured and normalized 2,246 Slack messages from 14 readable
public channels in 10.48 seconds and 1,362 Notion pages in 48.16 seconds. Four-worker canonical
import wrote exactly 3,608 Evidence, bindings and pending routes in 180.94 seconds. Preflight took
1.21 seconds; all 361 fixed-count batches then completed through scripted Think in 1,100 seconds,
with zero retries, failures, external calls or State effects. A separate small opt-in E2E test also
proved exact capture and canonical-import replay.

These timings are local component evidence, not provider throughput or production SLOs. The large
preflight allowed a 1,805-call/27,075,000-estimated-input-token worst case. Do not infer paid-drain
cost from the 361-call no-change happy path.

A purpose-built scale profile also passed with 10,000 Slack messages distributed across five
channels and four years plus three Notion pages of 6,000 blocks/4.8 million source characters each.
Capture produced 10,003 observations with zero skips/truncations. Final-candidate four-worker
canonical import wrote 15,940 Evidence/bindings/routes in 358.38 seconds with 293,664 KiB maximum
resident memory; reverse-order same-database replay reproduced its exact receipt in 244.55 seconds;
each Notion page became 1,980 bounded sections, with no blank or over-8,000-character Evidence. A
ten-item batch exposed the former content-only preflight underestimate and failed before any model
call. After exact mandatory-context accounting, a fresh five-item plan peaked at 16,659 mandatory
characters under the 20,000-character bootstrap cap. One provider-free batch completed in one local
call with a 23,206-character rendered prompt and zero external calls, failures or State effects.
The final code then resumed the next exact batch with a 42,132-character prompt and the same green
local accounting.
The complete plan still projected a deliberately conservative ceiling of 15,940 physical calls and
239,100,000 input tokens. Use a bounded, owner-approved cross-source/time cohort for paid Think;
never drain a company-scale plan merely because provider-free ingestion passed.

A later fresh-database V2 rehearsal reused those exact sealed spools with both mock providers
stopped and credential variables absent. A catalog phrase placed only inside the trusted container
title yielded zero entity bindings by design because container spans are reserved. After selecting
an independent phrase present once in each synthetic Slack body, clean import produced 15,940
Evidence, 11 Objects and 41,880 resolved bindings: 15,940 containers, 15,940 source-scoped actors and
10,000 curated Project mentions. Import took approximately 14.6 minutes; reversed-input replay took
approximately 9.5 minutes and reproduced exact receipt SHA-256
`f02fed286cc64c4f49018e1b2129af9d0defa3092e8a79678fba477edf8c3057`. The database had zero blank or
over-8,000-character Evidence, zero ambiguous current bindings and zero duplicate Evidence IDs.

Exact preflight covered 3,188 five-item batches in 2.92 seconds, peaking at 16,962 mandatory-context
characters and 16,444 trigger characters. One bounded provider-free batch completed in 16.77
seconds with one local call, zero external calls/failures/State effects and exactly five published
routes. The remaining 15,935 routes were deliberately not drained. These timings are local
rehearsal evidence only; exact catalog grounding materially increases first-import and replay work.

Historical `trial-think-preflight-v1` receipts omit mandatory Retrieval cost. Preserve them as
evidence, but do not pass them to either scripted or live Think; both controllers accept V2 only.

### Latest real-provider synthetic Notion scale evidence

On 2026-09-06, an owner-sandbox internal connection with Read and Insert content created 43
synthetic pages/48,000 blocks beneath one shared parent. Treat the parent as the sharing boundary,
not the capture root: allowlisting it aggregates all descendants into one observation. The exact 43
generated page IDs were instead captured as independent roots with two workers and a 350 ms shared
request interval. Capture and credential-free replay produced 43 observations, 48,000 blocks and
32,391,000 characters with zero skips/truncations.

Four-worker canonical import into fresh PostgreSQL 16 + pgvector 0.8.6 produced 12,120 Evidence and
24,240 exact document/actor bindings; exact replay took about twelve minutes and reproduced the
receipt. Five-item preflight produced 2,424 full batches, peaking at 19,611 mandatory-context
characters under the 20,000 cap. One provider-free batch published five routes and left 12,115
pending with no State effect or external call. Do not use batch size one in this temporary
controller: TODO-20260906-078 records a receipt/accounting mismatch discovered after one local
route side effect. Never use the 181,800,000-token full-drain ceiling as authorization for paid
Think; choose and approve a tiny company-relevant cohort separately. After any scripted or live
Think batch publishes routes, do not add the other source to that database: seal both source spools
first and import them together into a fresh combined-rehearsal database.

## Explicit stop before external Think

This command contains no external-provider selector and cannot invoke Codex. Do not substitute a
live model into this path yet. External Think requires a separate implementation and owner action
covering data egress, model/provider, reasoning effort, pricing/call ceiling, the one/five/25 canary
ladder, result review and the exact company-approved cohort.

Production Kafka/S3, access overlays and the production readiness route remain separate. This lane
does not establish live Slack/Notion compatibility; provider-specific rate, permission, history and
revision behavior stays for the owner sandbox/company trial.
