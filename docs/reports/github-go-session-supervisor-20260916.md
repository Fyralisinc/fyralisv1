# GH-J8-local Go analyzer-session supervisor

Date: 2026-09-16

## Outcome

The disabled Go definition path now has a provider-free lifecycle owner around admitted analyzer
sessions. It reuses one exact workspace, enforces one shared per-session query limit, evicts or
reaps idle work and fails closed on current-authority or admission loss. It is not composed into a
deployed runtime.

## Lifecycle contract

- At most one exact workspace session is resident.
- Same-snapshot requests reuse the session and its single two-query semaphore.
- A different snapshot evicts an idle resident session; an active lease causes a typed fail-fast
  capacity error.
- An idle session is reaped at a fixed five-minute monotonic deadline.
- Authority revocation, installation/allowlist mismatch, admission revocation or snapshot
  replacement prevents disclosure and retires the session as soon as active leases drain.
- Explicit close is idempotent, rejects new work, suppresses in-flight disclosure and closes the
  session after active leases drain.
- A factory result with the wrong exact cache identity is closed and never admitted.

The fixed one-workspace policy follows the previously observed cold-session peak near 1.7 GiB. It
is an application admission rule, not hard process isolation or a production capacity claim.

## Exact public replay

The supervisor reused one `SandboxedGoplsSessionV1` against `alpenlabs/gnark` Repository ID
`986979814` at commit `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`. All 5/5 frozen definition
questions matched their expected file and line. One session existed before explicit supervisor
close and the disposable state parent contained zero entries afterward.

## Limits

No GitHub request, private data, database, migration, durable admission, graph edge, model, Think,
deployed worker, queue or runtime flag was added. Local observed RSS enforcement remains unchanged;
production still requires hard cgroup CPU/memory/PID enforcement, telemetry, immutable/versioned
artifact delivery, durable governed admission/revocation and a measured multi-worker capacity
policy.

## Validation

- Eleven focused lifecycle tests and the existing navigation regressions pass.
- The complete provider-free code-index suite passes: 129 passed and 20 PostgreSQL-dependent tests
  skipped because local PostgreSQL is unavailable.
- The exact public sandboxed replay passes 5/5 with one reused session and zero state after close.
- Repository Ruff checks, strict mypy over 213 source files, architecture boundaries, public
  contract snapshots, release inputs, diff checks and changed-file formatting pass.
- The repository-wide formatting gate remains non-green on 77 pre-existing files. The previously
  recorded broad pytest baseline also remains non-green; neither baseline is relabeled by GH-J8.
