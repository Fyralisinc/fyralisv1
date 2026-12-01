# Finish the non-browser Goal/Ask pilot — 2026-10-31

The user requests all remaining non-browser pilot work, selects existing Alpen data with no new
batches, and retains no separate reviewer, consolidated branch and no Learning implementation or
worker work. A new live-call ceiling is requested separately; no existing allowance is reopened.

Requirement: operate the existing app with bounded independent native human-feedback processing
and Goal reassessment, shared editable limits, explicit owner/principal scope, first-failure holds,
durable recovery and reviewable launch/stop instructions. Existing source snapshots remain sealed;
this does not authorize connector network acquisition, original Alpen intake or continuous sync.

Inventory: serve_company_preview already owns product/session/CSRF/settings and sealed AskCalls;
PilotAutomationLoop owns Work/Learning only and remains unchanged. run_current refresh-gaps already
owns scoped GoalFeedbackMaintenance → SharedIdentityBatchRunner → State → GoalGapWorker. Its
--watch is currently indefinite and sleeps a hard-coded five seconds. Use that existing companion
instead of extending the Learning loop or creating a new scheduler. It shares database, principal,
owner grants and settings with the app. GoalGapWorker already owns canonical failed refreshes;
GoalFeedbackMaintenance refuses interrupted/failed source batches and supports completed ACK recovery.

Minimal production change: bound only refresh-gaps watch admission to the existing app settings'
automation lifetime/poll interval (one-hour/five-second defaults without a profile), stop before
new cycles or assessments after expiry, and record terminal stopped status. A configured disabled
automatic-work profile must not be bypassed by --watch. Preserve one-shot behavior, Goal owner/
source/Next authorization, failed receipts, provider accounting and the independent Learning path.

The existing Goal worker also continued from a failed assessment to later assessments/Next within
one poll. Add an explicit stop_on_failure option used by the Goal pilot CLI: stop later assessment
dispatch and Next after an observed assessment failure, and return early on review failure.
Legacy/default worker behavior, including Learning consumers, remains unchanged. Prove native
failed receipt → restored author → explicit fresh refresh with the failed attempt retained, not
just a caught exception. A terminal failed Question is not silently rerun under its old identity.

Added: scoped native/CLI regression coverage, private launch/proof receipts and a Goal/Ask pilot
runbook/report. Modified: existing Goal maintenance CLI only plus meaningful Current/Journey
records. Superseded: unbounded Goal polling and hard-coded Goal poll interval. No schema, migration,
UI, contract, dependency, OS scheduler, queue, truth store or Learning/Work-loop change. Existing
legacy invocations retain one-shot behavior and finite watch defaults; no temporary dual path.

Core gate first: real native attributed update/correction → source processing → automatically
requested assessment, failure hold/explicit recovery and cold exact authorized readback without
Learning/reviewer calls. CLI proof covers actual owner admission, configured bounds, disabled
profile rejection and finite stop. Source snapshot proof reuses the existing frozen membership/
post-publication recovery case and never runs a new Alpen batch. Run consolidation first, scoped
lint and only concretely affected checks; do not repin Learning witnesses or rerun unrelated suites.

Then prepare the exact current Alpen target/operator and runtime artifact hashes; inspect schema,
source access, existing failure/hold and transport readiness read-only. Any bounded live generation
uses a fresh allowance and isolated owned database if writes are needed, preserving the original
data/control/frozen files. Record source/target/OID and retire each completed owned copy after compact
receipts, no clients, ordinary DROP and final absence. Production Ask uses the existing CLI transport and ledger;
no API fallback or invented credentials. Browser proof remains explicitly outside this task.

Close requirement → affected paths → executed proof → remaining gaps. Distinguish native/authored,
real-model, deployed operation and product value. Preserve known Alpen mint/VK findings; do not
silently certify the baseline or add the declined source checker. No existing human pause changes.

## Confirmed reasoning transport — use CLI

The human clarifies that reasoning uses CLI, not an API key. Inventory finds Product Ask alone
selected AskResponsesProvider at serve_company_preview startup; other native reasoning already
uses CodexCliProvider. Replace that active selection with ProductAskCliProvider on the existing
CLI driver/AskCalls ledger. Move the complete existing product prompt and State-citation decoder
to one shared owner, preserving all meaning/source/identity/message/correction/size checks.
The explicit API adapter delegates those same contracts and retains its existing component tests;
it is not an active app path or fallback. Embeddings remain independently opt-in and disabled.
No alternative prompt, duplicated writer or automatic API fallback.

The existing --reasoning-effort now identifies the actual CLI effort consistently in configuration
and Goal metadata; default remains xhigh. Old API-sealed host receipts fail an explicit transport
mismatch, never silently migrate or receive new allowance. Preserve their original bytes.
Affected paths include preview startup/shutdown, provider selection/profile, CLI driver and ledger,
shared product packet/source-navigation/State-citation/message decoding, native Goal fallback and
interaction classifier. Existing API adapter and ledger invocation remain explicit components;
no application factory selects them. Add one CLI contract suite and update exact startup assertions,
retaining all prior semantic assertions in the shared replacements. No public schema/migration/UI
change is required. Document the transport choice in Decisions and current runbooks.
