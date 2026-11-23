# Verified cleanup after a denied group signal

Requirement: preserve valid completed inference and actual usage only after the owned parent is
reaped with normal exit0 and its entire process group is independently absent. A denied signal
for a live/unverified group, nonzero exit or native host fault remains a failure. Unknown usage
must remain held. Never repeat a provider request/publication to repair cleanup.

Runtime26/grant031 completed five physical contacts with five reported-input charges. Call0005
accepted after2368Q2, checkpointed Q3/Q4, emitted final{} and terminal usage, then failed in
`_terminate_process_group` at `os.killpg(..., SIGTERM)`. The native job correctly stayed failed;
its two completed questions/publications and ordinary checkpoint survived. The exact traceback
now localizes the previously unexplained022 error family. The OS reason for denial is unproved.

Only the shared `_terminate_process_group` helper changes. After denied TERM or KILL, it waits
within the existing one-second cleanup bound. Normal reaped exit0 AND a separate whole-group
absence check can establish that no termination is needed. Otherwise the original PermissionError
is raised. There is no new permission, usage inference, model retry, deadline increase, setting,
schema, migration, scheduler or compatibility path. Every other transport AST element is exact
to frozen26. This applies to all active CLI consumers through the existing transport.

Executed proof: the original helper fails the actual-child regression.49 focused native/process,
terminal/protocol/accounting/diagnostic/Learning checks and13 fresh frozen27 cases pass, including
both signals, a still-live child group, nonzero parent exit, missing usage and a native host fault.
100 preservation mappings retain all old assertions; ten new cases extend the existing gate.
The initial live-child test fixture was corrected to ignore TERM before testing KILL denial;
its short failure record is preserved. Evidence: `artifacts/terminal-cleanup-permission-20261105/`.

Runtime27 is source-bound to the current consolidated backend; only that helper differs from26.
Native resumption requires fresh read-only inspection of the actual failed031 job, completed
contexts/publications, absent old process groups, original principal/profile/snapshot/prefix and
all31 unchanged ledgers. The existing worker's explicit `resume_failed` must admit a NEW032budget
before changing recovery history, preserve the original031failure and continue only unissuedQ3/Q4.
Neither completed siblings nor publications may be repeated. No SQL status/cursor edit is used.

Remaining gaps: original live OS-denial timing/policy is not reproduced; the new conditional
fallback has scripted process proof. Live continuation must prove native recovery and subsequent
settlement. The historical10393backlog, fresh111versions through10504 and actual Goal/Ask semantic
proof remain unfinished. Later Alpen stays paused. No reviewer or company copy.

Qualified runtime27 was promoted under a source-bound gate. Fresh retained-data preflight passes
with no blockers and absent old processes. Native worker.resume_failed has applied under NEW032,
retaining the exact031failure in recovery_history, both completed siblings/publications, original
profile/snapshot and all31ledgers. First pending contact is running; live full-pass completion
and settlement are not yet claimed. Private promotion-27/native-recovery-proof.json binds this.

The exact failed after2368pass has now completed live through the native worker (ACK2432), with
all four outcomes and original two siblings/history/profile/snapshot/31ledgers intact. Independent
provider-forbidden completed-pass replay freshly authorizes those inputs with0modelcalls/0writes.
Private promotion-27/completed-failed-pass-proof.json binds this gate. Subsequent research continues.
The original OS denial itself is not live-reproduced; broader semantics/backlog/product gates stay open.
