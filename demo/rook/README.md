# Inside Rook: company workspace

A local, evidence-backed company workspace over the completed two-month Rook run. The primary
experience reads persisted Fyralis understanding, rather than a fixed list of saved answers.

- Overview and project/system directory with independent knowledge questions.
- People pages and grounded cross-object references; references do not imply ownership/causality.
- Date selection for recorded memory and accessible sources, including arbitrary July/August dates.
- Per-object revision history with exact previous/new wording and source citations.
- Five current synthesized findings and the stored inquiry backlog, with explicit open-question limits.
- A full public source library and company/source search.
- Explicit live questions through the current QuestionAnsweringService, always using latest memory.
- An optional four-part recorded Harbor story that leads back into the company workspace.

The company is simulated. The current public checkpoint exposes51entities,27people including
customers,106knowledge entries and235accessible sources. Three restricted records and the private
entity are not exposed. Actual counts vary by historical date. The source fixture has25employees.

## Launch

Use the existing Python environment from the repository root, with an isolated migrated Rook clone:

```sh
PYTHONPATH=.:src python -m demo.rook.server --port 8791 --database fyralis_rook_demo_session_EXAMPLE
```

This enables company exploration with no provider calls. Add a fresh receipt directory to enable
explicit **Ask Fyralis** submissions:

```sh
PYTHONPATH=.:src python -m demo.rook.server --port 8791 --database fyralis_rook_demo_session_EXAMPLE --receipts artifacts/rook-demo-session-EXAMPLE
```

The retained local implementation session uses `fyralis_rook_demo_session_db877fed14`, cloned from
the migrated QA checkpoint. The product-demo receipts are under
`artifacts/rook-product-demo-20260915/live-questions`. Preserve existing receipts; a new server
session must use a new directory. Do not point live questions at original/evaluation databases.

## Data and time boundaries

`company.py` uses the actual authorized PostgresObjectLocalStateStore for State/current/history
reads. Its connection is read-only. Source projection checks public compartments and current
source/document visibility. Current visible registry names are navigation labels; this is not
historical identity reconstruction. Date selection uses recorded-at cutoffs, not merely source
creation dates, and historical State citations must be available within that cutoff. Current
inquiry rows are shown only in Latest understanding because their full historical lifecycle is
not projected here. Synthesized findings recorded after August appear only in the latest view.

The optional guided story retains the exact recorded QA segments/citations in `recording.json`,
including its source-manifest hash. Its end-of-period answers are clearly labeled. No hardcoded
project status, invented ownership edge or replacement Learning result is supplied to the workspace.
No live ingestion/challenge animation is simulated. Original history remains immutable.

## Live questions

Only explicit submissions invoke the current provider: gpt-5.6-sol/medium, up to two Search rounds,
zero protocol/semantic repairs,480-second call timeout and20physical starts per server session.
Embeddings remain disabled as in the qualified checkpoint. Calls use public access and write
only question journals in the clone. No assimilation, identity, Learning or company-memory edits.

Requests are serialized and deduplicated by submission ID. Same-tab reload reattaches to a running
question; server-restart recovery is not provided. Errors never substitute a saved answer. The
loopback server enforces Host/Origin checks, explicit routes and text-only rendering of source
content. No remote hosting or multi-user authorization service is introduced.

## Checks

```sh
PYTHONPATH=.:src python -m pytest -q demo/rook/tests
node --check demo/rook/web/app.js
```

Company integration tests use the retained local clone when its session manifest exists, otherwise
skip those database-specific cases. The standalone reader/controller/HTTP tests require no model.
See `docs/reports/rook-product-demo-20260915.md` for actual execution and qualification boundaries.

The overview shows three projects and one expanded actual State answer. Additional questions
expand on demand. Full project details, history, connections and live questions remain accessible.


Company reads are provided by `fyralis.app.company_view.CompanyView`; this directory owns Rook
scope/date/channel presentation and HTTP/UI behavior. Reads recheck access instead of reusing
cached results. The frontend uses native ES modules with a small `data.js` HTTP helper.
Run `make frontend-check` for pinned formatting and JavaScript syntax checks; format with
`npx --yes prettier@3.6.2 --write demo/rook/web`. No frontend build framework is required.
