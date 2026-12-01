# Make Ask work in the company preview

## Requirement and affected paths

An authenticated founder must be able to ask a question about existing authorized company
evidence and inspect the released citations. Saved-data visual queries must not need a model.
The current preview rejects POST `/api/ask`, supplies `NoModel`, and makes every database
transaction read-only, including the answering journal. The ordinary product route, Question
service, Search/Answer capabilities and trusted citation release already exist.

Inspect and exercise: preview HTTP admission -> browser session/Origin/CSRF -> product intent
resolution -> normal Question bootstrap/Search/Answer -> journal/release -> React answer/sources.
Also retain rejection of company commands, unauthorized requests and exhausted allowances.

## Smallest change and lifecycle

- Add a testable preview host and focused host/provider regression checks.
- Modify preview wiring to admit Ask POST. Keep all other company command writes blocked.
- Select the existing Codex provider only with explicit Ask authorization, a fresh receipt
  directory and an explicit call limit. Reuse ConversationBudget's existing byte/token guards.
  Persist reservations before dispatch; refuse silently resetting a receipt directory.
- Allow operational Question journal/snapshot writes only in the explicitly enabled preview.
  Question still receives only Search and Answer capabilities; no assimilation/learning starts.
- Supersede the blanket POST denial for Ask. Preserve the normal no-provider preview mode,
  authentication, company authority, existing database, migrations, paused runs and old receipts.
- No schema/migration, new answering architecture, worker or compatibility contract is added.
  No runtime path is retired beyond that erroneous admission rule. No cleanup is postponed.

## Proof gates

First prove host authentication, failed CSRF -> corrected request -> successful typed Ask,
arbitrary-question forwarding, retained company-command denial, ledger reservation/exhaustion,
and receipt-directory reuse refusal without paid execution. Then use a fresh explicitly bounded
allowance for the actual Alpen question -> grounded answer -> original source browser flow.
Keep provider-free, live-model and production claims distinct. Existing held campaigns and
closed allowances do not authorize this live check.

## Follow-up from the actual interaction

The live navigation shortcut exposes an unnecessary full State trajectory read. Narrow the
existing Ask Goal reader to `include_state=False`, retaining authorization, Goal version and Gap
for navigation/action proposals. Add a native product regression that forbids trajectory loading.
Preserve selected URL Goal context while the frontend focus read is pending.

This concrete host restart requires explicit ledger recovery: add `--resume-ask` only for the same
database/principal/provider and exact allowance, exclusive host ownership, settled dispatch records
and restored cumulative usage. Default directory reuse still refuses. Keep the original runtime
closure and add a second frozen closure/manifest. Prove successful remaining-call dispatch after
restart as well as competing-host, increased-cap, unsettled-dispatch and exhausted-allowance
rejection. Do not spend another live call for this repair.
