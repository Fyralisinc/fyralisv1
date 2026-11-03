# Work visual integration — 2026-10-26

Requirement: the native Work page must use the existing Fyralis visual language and make
requesting work, reading its plan/progress and finding files clear. The current header is styled
but WorkHub exposes mostly browser-default controls without layout or hierarchy.

## Scope and replacement lifecycle

- Add one scoped Work stylesheet using existing tokens, responsive layout, file rows and status
  treatments. No new design framework or dependency.
- Modify WorkHub markup and add a company-scoped entry to the existing Ask dialog in App;
  add presentation classes to the shared WorkReceipt used in Ask, Work and Goal flows.
- Supersede browser-default presentation on these surfaces. Preserve all existing file,
  teaching, tool, comparison, source, plan, retry and work-control handlers and accessible names.
- Retire no runtime contract. Delete no existing data or historical proof. No compatibility
  flag, dual runtime, backend/API/schema/migration/configuration change or new background job.
- Preserve the dirty checkout and original company hosts. Pause/snapshot the owned demo before
  source edits; serve the new client in a finite continued host over the same demo database.
  The original owner retains database custody and its existing finite retirement lifecycle.
- Verification: scoped frontend build/typecheck, existing Work/navigation checks when runnable,
  and actual app empty/request/plan/result/files/teaching views at narrow and wide sizes.
  The demo uses authored decisions, real local tools, and no company/model API calls.

## Affected paths

Producer: WorkHub renders native work/file/teaching/comparison data. Consumer: App mounts it
under authenticated Work access; Ask/Goal also consume shared WorkReceipt. Current API clients,
admission, authority, persistence, publication and recovery remain unchanged. Existing assertions
in WorkHub, WorkHubImprovement, WorkNavigation and work-receipt tests remain relevant.

Completed: the [closeout](../reports/company-harness-work-visuals-20261026.md) records executed
app proof, targeted checks, exact saved readback and the actively retained finite demo.
