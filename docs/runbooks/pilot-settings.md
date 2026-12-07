# Pilot settings and bounded automatic work

For the CLI-backed app and independent finite Goal feedback/reassessment process, use
[the Goal / Ask pilot runbook](goal-ask-pilot.md). Goal polling shares the existing automatic
poll interval/lifetime settings; it does not invoke Learning or enable connector intake.

An explicitly granted manager opens **Account → Pilot settings** in the app. Groups cover
automatic Learning cadence/polling/lifetime, Assimilation batch size/retries, per-stage Search
results/characters/rounds/repairs, context delivery, native Learning/Goal tool calls, response
size, new-ledger input allowances, Learning frontier bounds and new Work limits. The form uses
the engine's actual supported ranges. Protocol shapes, models, credentials, owner grants,
connections and the explicit physical-call spending grant remain host configuration.

## Startup and saves

Apply the repository's migration bundle through the normal authorized migration procedure
before using this revision. Migration104 adds nullable frozen execution settings to Learning
jobs; it preserves all existing job-progress constraints. Nothing applies migrations at startup.

Add `--runtime-settings /private/existing-directory/pilot.json` to the existing company-preview
host invocation and `--manage-runtime-settings` only for a settings manager. Keep that file
outside source control. Its parent directory must exist. If the file is absent, the app offers
defaults and creates the private file on the first authorized save.

`serve_capability_pilot.py` takes the same `--runtime-settings` argument; explicitly set
`manage_runtime_settings: true` for each authorized operator in its existing operator config.
`run_current.py` accepts the same file for maintenance and inspection, without a management
grant. With no settings file, existing entrypoint defaults remain unchanged, including the
historical five-batch Learning cadence. The opt-in pilot profile defaults to ten batches.

Saves apply at the **next explicit host startup**. The app displays active values, saved values,
pending restart and automatic-work status. Invalid edits give feedback; correct them and save.
If another manager saved first, reload current settings, review retained edits and save again.
Only changed fields are written; siblings remain intact. Atomic replacement and revision checks
protect concurrent writers. No configuration is stored in browser persistent storage.

Saving never starts a worker, resumes intake, alters admitted Work, increases a grant or resets
spending. A sealed receipt directory cannot be resumed with a different allowance or host
configuration. Use the established explicit allowance admission procedure for new invocations;
editing a default is not permission to create an allowance.

## Automatic work

Enable the desired automatic-work options in the app, save and explicitly restart with
`--authorize-automation`. Company preview also requires existing authorized inference and company
Learning scope (`--authorize-company` or the configured capability scope). Automatic Work requires
the existing explicitly installed/authorized Work service. For a Learning-only host, uncheck
**Run Work**. The Requests pilot has no Work installation, so use Learning-only there.

The existing durable Learning worker counts committed batches for the exact tenant/principal.
Single-source jobs count as one. At ten unconsumed batches it freezes one snapshot, coalesces
backlog and runs bounded native Learning. Restart and concurrent polling retain exact job
ownership; they do not duplicate an acknowledged pass. The cycle pass cap bounds contacts per
poll. Polling lifetime stops new cycles; admitted work settles before shutdown. This is not a
hard wall-clock SLA for native/database cleanup.

The first failed, budget-paused or settings-mismatched Learning result holds automatic work.
An acknowledged `publication_pending` result preserves its exact research while later due batches
may proceed; it is not a failed or unacknowledged model run. The pending result is not researched
again on every poll. Its publication uses explicit native recovery when a supported inquiry slot
becomes available, without raising quota or rerunning acknowledged reasoning. A saved failed head remains held on restart; use native explicit recovery,
retaining fault/current-authority/unknown-usage checks. Pending jobs require their original
execution profile. Restore it before recovery; an edited profile does not silently replace it.
Legacy NULL-profile jobs require the original unconfigured path. New Work defaults are capped
by the current grant; admitted requests retain their exact old limits.

This loop polls existing Work and Learning consumers. It does **not** dispatch Assimilation
intake, resume Alpen batches, poll connectors, add a reviewer or grant execution authority.
This change has not activated any serving worker. Alpen1245+ remains held.

## Focused proof

`make test-pilot-settings PILOT_PYTHON=/path/to/qualified/python` runs native/provider-free
settings, HTTP correction, configured-limit, cadence, failure and recovery checks. Frontend:
`npm --prefix plugins/web/client test -- src/app/RuntimeSettings.test.tsx src/app/AppRuntimeSettings.test.tsx`.
These checks and a web build qualify implementation mechanics, not live semantic quality,
whole-pilot operation or company-scale latency. See the dated implementation report.
