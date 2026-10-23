# Synthetic founder journey preview

## Requirement

Populate a usable synthetic workspace to exercise the actual founder product journey and find
UX omissions. Use fictional Rook and an explicit synthetic label. No Alpen facts, database writes,
provider calls or new production capability are implied.

## Lifecycle and paths before implementation

- Add a dedicated preview entry, authored scenario records and a session-only API simulator. Mount
  the existing App/hooks/native client unchanged; intercept API calls at the fetch boundary and
  fail closed for unsupported calls. This replaces the previous one-off browser proof harness for
  interactive UX audits; historical fixtures and proof artifacts remain test evidence.
- Populate personal Home, company goals, assessments/interventions, original sources, decisions,
  recommendations, updates and explicit missing/stale/completed/delegated examples. Simulate
  supported actions coherently across subsequent reads; no external send or model inference.
- Add visible reset/scenario controls for normal, incomplete, error/retry and resolved states.
  These controls belong only to the synthetic preview entry, never the production app bundle.
- Add one local build/serve command and focused scenario/contract checks. Use the actual browser
  for orientation -> source -> prepare/edit/copy -> detail -> return, decisions, Ask and recovery.
- Backend runtime/schema/migrations/configuration, real preview on5176, data, budgets and paused
  runs remain unchanged. No compatibility layer or new production API. Main frontend changes
  require an observed UX bug; record larger findings for review instead of silently redesigning.
- Record coverage and concrete misses in the report; update current/journey and meaningful lessons.
  Do not treat authored data, simulator transitions or this browser audit as semantic/live proof.
