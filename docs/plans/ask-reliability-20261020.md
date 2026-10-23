# Ask reliability — 2026-10-20

## Requirement and observed failure

An authenticated founder must complete question → cited answer → original authorized source,
and a static-file read must not freeze every API request. Preserve company read-only admission,
source authority, bounded correction, the existing six-call Ask allowance and all human pauses.

The published Alpen host's main asyncio thread is blocked in `read()` on its static `index.html`.
The file has macOS `dataless` status in the iCloud-backed Documents tree. TCP connects immediately,
but HTTP returns no bytes within five seconds; there are no target-database queries. Explicitly
materializing that exact file restores HTTP 200 in 6.6 ms. Native sample and initial diagnosis are
retained in `artifacts/ask-reliability-20261020-01/`.

## Affected paths and lifecycle before implementation

- Modify `scripts/serve_company_preview.py`: capture the allowlisted static bytes before starting
  the host, then serve the captured release without request-time filesystem reads. Inspect every
  caller and the API/session forwarding branches. Retire synchronous static reads in the event
  loop; retain asset allowlisting, HEAD behavior and company-write denial.
- Add focused regression checks in the existing preview-host test file: successful GET/HEAD/API
  after static files become unavailable, and failed preparation → explicit correction → working
  host. Reuse native Question/citation/source, session/CSRF and ledger restart/exhaustion checks.
- Prepare a new hash-recorded frozen runtime/static release outside iCloud-backed Documents,
  derived from the currently served qualified closure with only the evidenced host change.
  Supersede only the existing Alpen preview process after ledger settlement/preflight; retain its
  complete closure, schema history, receipts and original settings. Keep one host per ledger.
- Preserve the original database, tenant/principal/actor, model, timeout, token/byte/call caps,
  all previous three spent calls, source data and canonical company rows. No database copy,
  schema/migration, prompt, answering-policy or worker change is planned.
- Inspect the actual client timeout, ProductAsk dispatch, Question correction/release, provider
  runner and authorized source reader. Change another boundary only for a reproduced failure.
- No feature flag, dual read/write, compatibility path or new service is planned. No old proof
  artifact will be rewritten; record any necessary lifecycle choice and actual cleanup at closeout.

## Scoped proof

First execute native host regressions plus existing session/CSRF, Question, source and ledger
checks without provider calls. Verify the matched release assets/imports/schema and settled
original ledger before restart. Then exercise the actual browser question → released cited answer
→ original source flow using at most the three calls remaining in the existing six-call allowance.
Capture exact usage, answer/citations, source read and company-root preservation. Preserve any
failed attempt; do not reset or increase the allowance or resume another campaign to obtain a pass.

Closeout must distinguish deterministic host/integration proof, live-model observations and
sustained production reliability. Update current position/Journey and meaningful decisions/lessons;
TODO changes require an actual completed or explicitly postponed item.

## Observed follow-up and amended inventory

The first restart fails because the existing temporary operator token is missing. Retain that
failure; replace only the operational token file with a private0600 persistent local file under
unchanged principal/authority. Local release01 supplies the locked environment and token.

The real audit question consumes the remaining3 calls and terminally fails. Inspect its exact
Search, drafts and repair feedback. The shared `_question_requires_evidence_search` uses a generic
`audit` substring, so the work's subject is treated as a request to inspect raw originals. Modify
only that helper in `semantic_loop/runtime.py`; both initial allowed tools and final citation
admission consume it. Add intent and native cited-answer/replay/raw-quotation success controls.
Preserve source guards, all allowed tools, correction/Search counts, old prompts and the failed run.
Release02 differs from the earlier qualified closure only in this helper and the host repair.
A fresh explicitly bounded live grant is required; no original allowance increase/reset is allowed.

The user explicitly authorizes up to3 fresh physical calls. Deploy the hashed release02 under a
separate fresh3-call ledger, with the same database, model, principal, actor and access policy.
Preserve the exhausted6-call ledger and failed run. Repeat the original human-audit question in the
protected browser, then open the released citation and inspect its original authorized source.
