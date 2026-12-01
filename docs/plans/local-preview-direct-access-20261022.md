# Open the current local preview directly

Explicitly authorized2026-10-22: remove the secret prompt for this local build.
Reuse the current browser session, fixed principal/permissions and CSRF checks. The preview CLI
gets an explicit direct-local-access option; a fresh loopback browser GET creates the ordinary
session without user-entered credentials. Default hosts retain their existing bearer login.
Require the configured HTTP loopback origin, actual loopback client and matching Host; reject
foreign-origin/cross-site bootstrap. Keep uvicorn bound127.0.0.1 with proxy headers disabled.

Modify only session bootstrap, its existing Product browser constructor and preview CLI. Add scoped
session/preview tests; no frontend/schema/migration/model/permission/allowance changes. Preserve the
qualified State-first source bytes, original data, all ledgers and paused/pending work. Freeze a
successor runtime, verify native automatic session/read/corrected-CSRF and default protection, then
open the actual browser without entering a secret. Restart using a separately recorded unused
serving allowance replacement with identical limits; preserve predecessor ledgers, never resume
pending Ask. No temporary compatibility path, background job or new deferred cleanup.

## Executed position — 2026-10-22

Requirement: the current local build opens directly, preserving company access and existing data.
Affected paths: preview CLI -> Product browser constructor -> native session GET/bootstrap ->
existing frontend session metadata -> cookie-authenticated company/Ask/Evidence reads; mutations
retain the same Origin/CSRF/native permission checks. Only those three production files change.
Add one scoped session test file and this plan. Nothing is retired/deleted: default bearer login
remains required for hosts without this explicit option. No schema, migration, frontend, model,
runtime allowance or background-job contract changes; no compatibility cleanup remains.

Frozen runtime:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-local-access-20261022-01/runtime`,
digest `f8c21710af0721fa82060d5690b52963d1448d170be6f050177bc2487de8b2ee`, serves5176 on original
Alpen. Every other predecessor manifest file is exact, including Ask/model/static sources.
16 scoped checks pass on this frozen closure: automatic session, successful protected reads,
CSRF rejection followed by corrected native POST, logout/reopen/restart, foreign bootstrap denial,
default secret protection and actual preview wrapper/read-only restrictions. Provider guard records
zero external calls. Receipts: prior proof root
`fyralis-ask-basis-repair-20261022-01/local-direct-final-{provenance,provider-guard}.json` and XML.

Live proof in `fyralis-local-access-20261022-01/http-proof.json`: fresh session201 without any
Authorization header (2.3ms), subsequent status200, company cards200 (20 Goals), completed saved
answer200 (144.2ms), both exact original sources200 (2.9/1.9ms), foreign Origin403. Actual fresh
browser loads the company Goals without typing credentials; `browser-direct.txt/png` preserve the
result. A first proof script assumed `goal_index.items`; inspection corrected it to the existing
`goals` contract without application changes. Company cards took5.9s; this task makes no latency
optimization claim. No fresh Ask question or company mutation was submitted.

Graceful host handoff retains original database/OID, principal, model and allowances. Old unused
serving ledgers remain byte-exact; replacement serving namespaces have identical limits and zero
usage. Handoff and predecessor hashes are retained in the local-access proof root. No data copy,
canonical edit, paid call or pending/paused continuation occurs. No remaining gap for this local
access request; previous finite Ask quality/latency and system coverage limits remain applicable.
Current/journey and decisions updated; learnings/TODO unchanged because this introduces no reusable
failure lesson, agreed deferral or temporary compatibility path.
