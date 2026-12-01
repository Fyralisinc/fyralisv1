# Run the current system on Slack, Jira, Notion, Fireflies and reviewed web sources

This is the supported local snapshot path on consolidated `main`. It uses current
State-only Assimilation, PostgreSQL Search, five-batch background Learning and cited answering.
It has provider-free integration proof. No real company account or live model was used to qualify
this integration. Source-specific capture/discovery commands are retained; use the common command below
for a new combined import, preflight, Think, status and questions. The same sealed import boundary
also accepts Fireflies transcript exports and reviewed public web documents.

Captured data is visible to the single trial tenant. Use an isolated database for one operator's
approved access scope. This path does not reproduce each employee's Slack/Jira/Notion permissions,
maintain continuous sync or infer source deletions. Use a fresh database/source generation for a
new snapshot. Do not point it at a retained benchmark or another company's database.

## 1. Prepare the host and credentials

From this repository, run `uv sync --frozen`, then `export PYTHONPATH=src:.`.
The current host already has PostgreSQL and Python; the integration also installed GPG. Other hosts
need GPG and an initialized mode-0700 GPG home (`install -d -m 700 "$HOME/.gnupg"`). The local
snapshot doctor checks the exact repository migration checksums, an empty database and pgvector
0.8 or newer. Keep the database on persistent protected storage if the run must survive restarts.

Create a private directory outside Git, for example:

```bash
install -d -m 700 "$HOME/fyralis-company-trial"
```

Obtain and store the source credentials using the hidden prompts in
[Slack/Notion setup](company-slack-notion-handoff-v1.md) and
[Jira Cloud setup](jira-cloud-trial-handoff-v1.md). Replace their `/home/tester/...` examples with
your absolute local trial directory. Slack uses the consenting user's token for selected private
conversations; Notion needs selected pages shared with its connection; Jira uses a read-scoped
account and API token for the selected Cloud Projects. Tokens and vault passphrases never belong
in Git, command arguments, chat or run receipts.

Use those runbooks through discovery, exact resource selection, activation, and sealed
`capture-normalize` only. Keep all source configurations on the **same tenant ID** and give
each a distinct source instance. The common import replaces the separate source import/Think steps.
The captured coverage includes only API-visible, selected supported content. Slack export fallback
is available for authorized history that would be impractical to backfill through the API.

For an approved offline company snapshot, `scripts/prepare_company_snapshot.py` accepts a Slack ZIP,
Notion ZIP, Jira CSV and a mode-0600 file containing a Fireflies API key. It applies one inclusive
date window to Slack and Fireflies, records the assumed Jira timezone, seals every raw capture, and
normalizes four source-specific spools. The Fireflies key is read only when an unsealed capture needs
network acquisition; replay reads the sealed capture. `scripts/prepare_alpen_public_web.py` is the
reviewed Alpen-specific example for adding primary publisher and official repository documents as a
fifth spool. Public pages enter as cited Evidence documents; they do not write State directly.

## 2. Create and migrate the isolated database

Set `FYRALIS_DATABASE_URL` to your new company database using your local credential mechanism.
For a local PostgreSQL server using socket authentication, the following creates a fresh database
and fails if it already exists:

```bash
uv run --no-sync python -c 'import psycopg; c=psycopg.connect("postgresql:///postgres", autocommit=True); c.execute("CREATE DATABASE fyralis_company_trial"); c.close()'
export FYRALIS_DATABASE_URL='postgresql:///fyralis_company_trial'
uv run --no-sync python scripts/migrate.py
```

The source integration adds Evidence route readiness and ingestion custody migrations; the
integrated Learning worker adds migration 034. Historical migrations remain byte-identical.
Current main includes native MCP Search and continuous semantic conversations. Historical donor deployment infrastructure is not promoted.

## 3. Import all sealed sources together

Use the actual capture/spool roots returned by source capture. Every input below is already sealed;
import makes no source or model requests. The batch size must match later preflight.

```bash
uv run --no-sync python scripts/run_company_sources.py import \
  --input "$HOME/fyralis-company-trial/slack-capture" "$HOME/fyralis-company-trial/slack-spool" \
  --input "$HOME/fyralis-company-trial/notion-capture" "$HOME/fyralis-company-trial/notion-spool" \
  --input "$HOME/fyralis-company-trial/jira-capture" "$HOME/fyralis-company-trial/jira-spool" \
  --input "$HOME/fyralis-company-trial/fireflies-capture" "$HOME/fyralis-company-trial/fireflies-spool" \
  --input "$HOME/fyralis-company-trial/web-capture" "$HOME/fyralis-company-trial/web-spool" \
  --batch-size 30 \
  --output "$HOME/fyralis-company-trial/import.json"
```

The importer retains source-specific receipts next to the combined receipt. It verifies one tenant,
unique source instances, observation/Evidence bounds, exact grounding and input digests. Repeat
the same command **before Think** to verify replay. After processing starts, use Think resume;
import refuses to reuse these processed source instances. A different capture requires a new
snapshot path/database. Old donor snapshots cannot be silently upgraded: new source Evidence now
includes current signal metadata and Jira structured fields; re-import into a fresh database.

Exact provider actors remain source-scoped. Display-name equality does not merge people or business
projects across systems. An optional reviewed `--grounding-catalog` supplies exact business entities
to the Slack/Notion importer; Jira's Project/issue bindings remain provider-ID-based. Cross-source
Search and answering work without inventing an automatic identity merge.

## 4. Freeze and review the model workload

### Repair older native-author references before a new snapshot

Imports updated on 2026-09-26 attach both the provider user-ID key and the
canonical author/full-locator key to the same Person. Generic identity,
Retrieval and State/Goal readback consume the latter. For an older import, run
the explicit repair on the authorized idle target before freezing a new plan:

```bash
uv run --no-sync python scripts/repair_company_author_refs.py \
  --tenant YOUR_TENANT_ID \
  --output "$HOME/fyralis-company-trial/author-reference-repair.json"
```

The command uses FYRALIS_DATABASE_URL and resolves exact native references;
it creates no People, changes no source content and preserves native keys and
receipts. It advances the registry version, so run it before a new frozen
snapshot. Replay adds no references; use a new receipt filename for each run.
Review unavailable identities in the
receipt; a conflicting canonical Person stops the repair. This operation does
not resume a paused model run.

Choose the imported tenant's company organization Object before preflight. If it
does not exist in this fresh trial database, register it once using the
`ObjectRegistry` with its real company name; keep the returned Object ID. The
preflight rejects a missing ID, a person, or an organization from another
tenant. This Object is an information owner for material State whose specific
Object is still unresolved; it is never an identity binding for that subject.
Do not add one to a paused historical database merely to change its frozen run.
For a fresh trial database with no company Object, run this after import, replacing
the name and receipt path:

```bash
uv run --no-sync python - <<'PY'
import json
import os
from pathlib import Path
import psycopg
from fyralis.evidence import EvidenceLedger
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest

receipt = json.loads((Path.home() / "fyralis-company-trial/import.json").read_text())
connect = lambda: psycopg.connect(os.environ["FYRALIS_DATABASE_URL"])
registry = ObjectRegistry(connect, EvidenceLedger(connect))
company = registry.register(
    RegisterObjectRequest(
        tenant_id=receipt["tenant_id"],
        kind=ObjectKind.ORGANIZATION,
        canonical_name="COMPANY NAME",
    ),
    "company-state-owner:" + receipt["corpus_digest"],
).object
print(company.object_id)
PY
```

Compute SHA-256 with macOS `shasum -a 256`, then supply the displayed digest:

```bash
shasum -a 256 "$HOME/fyralis-company-trial/import.json"
uv run --no-sync python scripts/run_company_sources.py preflight \
  --import-receipt "$HOME/fyralis-company-trial/import.json" \
  --import-receipt-sha256 IMPORT_SHA256 \
  --batch-size 30 \
  --company-state-owner-object-id COMPANY_ORGANIZATION_OBJECT_ID \
  --bootstrap-character-limit 21500 \
  --prompt-character-limit 100000 \
  --output "$HOME/fyralis-company-trial/preflight.json"
shasum -a 256 "$HOME/fyralis-company-trial/preflight.json"
```

Review batch membership, source coverage/skips in the import receipts, context bounds and the
preflight's `physical_call_ceiling`. Preflight freezes mandatory initial context and a full-plan
Assimilation call ceiling; later growing State/Search context is checked at each actual call and can
stop the run. It is not a promise that all future prompts will fit or an exact token/cost estimate.

## 5. Run a bounded first slice, then resume

Authenticate the configured Codex CLI account for company-data processing. These are local operator
commands; this integration itself does not install a hosted service or write back to any source.

```bash
uv run --no-sync python scripts/run_company_sources.py think \
  --preflight "$HOME/fyralis-company-trial/preflight.json" \
  --preflight-sha256 PREFLIGHT_SHA256 \
  --output "$HOME/fyralis-company-trial/think-01.json" \
  --batch-limit 5 \
  --acknowledge-physical-call-ceiling FULL_PLAN_CEILING \
  --authorize-model-data-egress
```

The shared runner claims exact frozen batches before model calls, stops on failed/retryable work
and writes a content-free receipt. Use a new output filename for each partial drain/resume; retain
the same frozen preflight and full-plan ceiling. Omit `--batch-limit` to process all remaining
batches. After a crash, wait for the existing lease to expire and resume the same plan. A completed
State write replays through its journal without repeating the model call. Terminal failed batches
block automatic continuation; inspect their preserved receipts before any repair/recovery work.
Recovery is tested after State commit and before workflow settlement. A crash during partial
per-event acknowledgment can leave mixed route statuses; this path fails closed for inspection.

```bash
uv run --no-sync python scripts/run_company_sources.py status \
  --preflight "$HOME/fyralis-company-trial/preflight.json" \
  --preflight-sha256 PREFLIGHT_SHA256
```

`status` reports missing/pending/processing/published routes and durable batch statuses. Published
routes alone do not prove success: require every planned batch to be complete. This operator path
uses the existing lexical Retrieval configuration; optional State embeddings remain available to
explicit application composition and are not silently enabled or billed by these commands.

## 6. Run Learning independently

Use the **same** tenant, principal and policy as the Think runner so the worker sees its completed
batch receipts. Run in a separate terminal/process:

```bash
uv run --no-sync python scripts/run_current.py learn \
  --tenant YOUR_TENANT_ID \
  --principal source-trial-live-think \
  --authorize-live --watch --receipts ./learning-run-001
```

Every five newly completed batches make Learning due; the worker consumes accumulated eligible
batches if behind. No implicit short-tail flush runs, and a failed worker does not block ingestion.
Learning has separate model calls from the Assimilation preflight ceiling. Its existing frontier
and seed bounds apply; this CLI currently has no shared spend cap with Think or Q&A. Start with a
single `run_once` invocation (omit `--watch`) when reviewing the first Learning pass. Inspect its
durable result; an empty eligible frontier can complete without a learned belief.

## 7. Ask grounded questions

```bash
uv run --no-sync python scripts/run_company_sources.py ask \
  --tenant YOUR_TENANT_ID \
  --question-id company-question-001 \
  --question 'What changed about the launch plan, and what supports that change?' \
  --physical-call-limit 4 \
  --output "$HOME/fyralis-company-trial/question-001.json" \
  --authorize-model-data-egress
```

Questions use the current answering service and trusted citation release. The protected answer JSON
contains canonical Evidence IDs and source locators for Slack/Jira as well as Notion section metadata.
Use the same question ID only for the same exact question; its journal supports replay without new
model calls. Q&A does not run Learning. Review stored State as well as answers: a correct answer can
recover original Evidence even when State omitted a useful fact.

## Scope and cleanup

Current proof is provider-free: normalized three-source import/replay, supported State writes,
actual Search discovering additional Evidence, citations, read-only answer replay, real five-batch
worker scheduling and recovery after State commit. Separate connector tests cover HTTP acquisition,
pagination, encrypted credentials and custody. No combined live-source/model quality claim is made.
Continuous updates, deletion/revocation, cross-user permissions and unattended hosting remain outside
this snapshot milestone. Preserve failed receipts and databases until the intended review is complete;
remove only the identified disposable test resources, never unrelated retained evidence.
