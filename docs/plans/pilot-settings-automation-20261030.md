# Editable pilot settings and automatic bounded Learning

The human requests automatic pilot work (for example Learning after ten Assimilation batches)
and easy modification of operating limits across the system. The explicit UI preference is
settings controls inside the app. Work stays on codex/fyralis-consolidated-20261030; preserve the
concurrent Learning/reference-continuity changes. No separate LLM reviewer, paid/company calls,
new Alpen batches, activation of a serving worker or alteration of existing allowances/pauses.

## Requirement and existing owners

The violated product requirement is that operational tuning is dispersed between CLI options,
SemanticExecutionConfig, Learning worker constants, provider envelope/tool limits and local Work
policy, with no authorized app editor. BackgroundLearningWorker already owns durable committed-
batch counting, single flight, frozen watermarks, failure custody and restart recovery. Reuse it;
do not build another queue, Learning scheduler or store of company meaning.

Inventory before edits:

- SemanticExecutionConfig is authoritative for bootstrap/Search size/results/questions/rounds,
  corrections and investigation limits. Existing request config digests/receipts must remain valid.
- BackgroundLearningWorker currently hard-codes five completed batches; compose_runtime creates
  it, run_current polls explicitly, while the company preview starts only finite Work polling.
- CodexCliConfig and CodexSearchMcpServer own transport timeout, native delivery/tool limits.
- ScientificLearningFrontierRequest owns bounded frontier selection; existing durable jobs own
  their frozen prefix and failures. LocalWorkConfig/WorkRequest own immutable admitted Work limits.
- AskCalls and ConversationBudget own sealed physical-call/input accounting; changing defaults
  must not replenish a running/closed ledger or change old dispatch receipts.
- ProductGoalBrowserHttpApp/session/CSRF and GoalHostPolicy own authenticated operators; settings
  management requires explicit host-granted manager scope, never a client-supplied grant.
- App's account menu and existing modal/focus primitives can host the settings editor. No new
  dashboard or persistent browser storage of company content is needed.

## Small executable core and lifecycle

First prove typed settings validation, revision conflicts, authorized file persistence and
configurable cadence through the existing worker. Then expose that core at the ordinary session/
CSRF HTTP boundary and app controls, and wire it into existing pilot/command startup paths.
Use one host-owned private settings file, atomic writes and revision checks. Reuse existing
semantic config definitions/schema for the editable numeric fields instead of a second copy of
those defaults. Expose the current supported ranges and the actual active/saved values.

Settings persist for the next explicit host startup. Clearly show restart-required changes;
never rewrite in-flight/frozen request budgets or silently restart a failed/paused operation.
Automation is separately admitted at host startup, finite in lifetime, disabled by default and
stops on the first failure. Learning can poll independently of intake, using the configured
completed-batch threshold (pilot default ten). The existing Alpen consumer remains paused.

Add settings core/API/UI and focused tests/records; modify current factories/CLI/worker limit
issuance and enforcement only where these controls are consumed. Supersede hard-coded operational
values with the same defaults or explicit pilot settings. Preserve structural schemas, original
migrations/receipts, historical defaults, strict authority/currentness, native recovery and sealed
allowances. No external connector, reviewer, hidden retry or unattended system scheduler.
The file is configuration custody, not a second operational/company-truth store.

The native recovery proof exposed a necessary persistence boundary: the existing running-job
constraint correctly forbids configuration masquerading as acknowledged result progress. Add
only nullable `background_learning_jobs.execution_profile` in migration104; preserve every
existing progress constraint and historical migration. A changed profile holds the old job
without mutating it; restoring its original profile permits native completion. Legacy NULL
profiles retain the unconfigured path. This replaces the rejected attempt to store settings in
an initial result and requires applying the new migration before startup, never automatically.

## Proof and closeout

Prove settings read/edit/validation/conflict correction through authenticated HTTP and the app;
unauthorized edits and CSRF rejection retain their controls. Save/restart/readback must restore
exact values. Verify custom semantic/provider/Work values reach actual consumers, not only the
form/schema. Prove cadence not_due -> tenth committed batch -> one execution -> cold restart/no
duplicate, principal isolation, existing single-flight/failure/budget holds and finite loop stop.
Use scripted/provider-free fixtures; no company mutation or live inference. Run preservation and
relevant architecture/contracts, focused backend/UI checks and build; don't expand unrelated suites.
Record requirement -> affected paths -> proof -> remaining gaps, actual settings lifecycle and
any hard protocol ceilings still outside supported tuning. Update current/journey and meaningful
material decisions/lessons; TODO only for an explicit postponement agreement.
