# Full Alpen v133 test launch

Authorized 2026-09-26. **Running; full semantic qualification is not complete.**

- Target: all **26,351 Evidence records**, exactly represented once in **1,313
  frozen batches**. This replaces the prior half-corpus scope for this new test.
- Database: `fyralis_alpen_full_20260926_v133`, cloned from the source-only
  `fyralis_alpen_fallback_preflight_20260924_01`: zero initial State versions,
  zero Goals and zero shared semantic sessions; all original routes pending.
- Company: existing Alpen Labs organization
  `obj_9a8db5cdb8f34fb3ceb1923919367609`. The existing author repair added 117
  canonical keys to the same 117 People before freezing; no Person creation.
- Runtime: immutable private copy of source, scripts and migrations; source hashes
  match all 237 files in the latest simplification closeout proof. Native prompt
  v133, State v121, batch v13, Retrieval compiler v7. GPT-6 Sol/high, 600-second
  provider deadline, 60,000 bootstrap/40,000 packing/300,000 envelope limits.
- Preflight SHA-256:
  `80de55e9ab69436e4f7b51848270856d618c0a2197acc4f80730fdc6b78448f8`.
  Import digest remains
  `4a0193b1109473e2f27f3be18fdbcfcfd8f10e23eb138fdd506163f888a127fa`.
  Existing ceiling is 3,939 physical calls, a ceiling rather than expected usage.

The first 19-record batch is executing under the existing company-source
controller. A private sequential driver preserves each batch's original sources,
call/tool receipts, accepted readback, elapsed time and exact publication check.
An exclusive process lock prevents two drivers on this run. The driver pauses
after batch one for source-first review; after that gate, run through batch three
and review the mixed sources before continuing the same full plan. Extra calls,
rejected staging/repair feedback and execution failures stop automatic continuation
for diagnosis. Successful repairs still require audit.

A task heartbeat, `audit-full-alpen-v133-run`, checks every ten minutes and can
continue the authorized gates, investigate repairs and diagnose recovery. It stays
quiet on ordinary unchanged progress and reports meaningful findings/failures,
substantial checkpoints and completion. The old half-run monitor remains paused.
No v108/v114 database, checkpoint or historical receipt was modified.

This launch exercises the entire frozen source-to-identity/State/Goal assimilation
path, including model-requested Search. It does not enable continuous Learning,
perform fresh connector capture, deploy a production service or establish full-data
quality in advance. Final gates include exact full membership, representative
source/ownership/Goal review, downstream Retrieval/answer checks and token/latency
accounting. Runtime changes during recovery require a new versioned compatible
continuation; do not alter frozen code or reset historical outcomes.

Lifecycle: new isolated database, private runtime/preflight/provenance/receipts,
sequential operational driver and task monitor. Existing runtime/controller,
schemas, migrations, capabilities and historical readers preserved. No application
code change, new semantic subsystem or deleted evidence. Learning records gain no
new lesson from launch alone; completion remains explicitly open.

Private bundle:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/full-run-20260926-v133`.
See `progress.json`, `launch-first.json`, `worker-first.log`, `author-repair.json`,
`launch-selection.json`, `provenance.json` and each `batch-NNNN` directory.
Plan: [full Alpen qualification](../plans/fyralis-alpen-full-v133-20260926.md).
# Recovery update — 2026-09-26

The initial v133 worker stopped on two host defects. Its unchanged first proposal
has been recovered, and a linked frozen v134 continuation is active. See
[recovery evidence and current continuation](alpen-full-v134-recovery-20260926.md).
The original launch record below is preserved as history.
