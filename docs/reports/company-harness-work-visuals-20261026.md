# Work visual integration — 2026-10-26

The native Work page now uses Fyralis's existing typography, paper/surface colors, spacing,
controls and focus treatment. The implementation is a scoped stylesheet and presentation markup,
plus a company-scoped entry into the existing Ask dialog. No engine, API or persistence changes.

## Requirement → affected paths → proof → limits

| Requirement | Affected paths | Executed proof | Limit |
| --- | --- | --- | --- |
| Clear way to request work | WorkHub, App Ask callback | Actual hero action opens company-scoped Ask; supplier instruction saves work and plan | Authored decisions; no live model quality claim |
| Coherent work/progress presentation | work.css, WorkHub, shared WorkReceipt | Native plan, four recorded operations and completed supplier work in actual app; 31 existing Work/receipt/navigation/comparison tests pass | Shared receipt is tested; other workflows were not rerun for this visual-only change |
| Useful file and learning areas | WorkHub, work.css | Source preview opens exact CSV; teaching start/stop exposes existing form without saving a demonstration | No new file, teaching, tool or comparison semantics |
| Responsive layout | work.css scoped selectors | Desktop 1280px, panel 671px and mobile 390px screenshots; document/main width exactly 390px, no horizontal overflow; focus styles retained | Visual inspection covers these sizes, not every device |
| Preserve demo results | existing continued-host entry point | Fresh final process reads the exact same completed Work v29; zero new authored/model/external contacts on readback; browser console has no errors | Local demo remains scripted, APIs disabled |

Frontend build/typecheck passes. The existing bundle-size advisory remains unchanged in meaning.
The delivered browser loads `index-B-rgsEDB.js` and `index-JRhUo7P3.css`; exact hashes,
native readback comparison and call counts are in [the receipt](artifacts/work-visuals-20261026/receipt.json).

## Replacement, preservation and cleanup

Added `web/src/design/work.css`. Modified presentation in WorkHub and WorkReceipt; App forwards
a company-scoped Ask action. Browser-default Work controls and the undifferentiated vertical
stack are superseded. Technical tools remain available in their existing disclosure, after the
main work/file and learning areas. Existing upload, preview/download, teaching capture, tool
invocation, comparison/source, work control, retry and authorized-read handlers remain intact.

No runtime contract is superseded; no backend/schema/migration/configuration/dependency changes,
compatibility flag, background job, new test store or removed assertion. Original dirty files were
saved before modification under `/tmp/fyralis-work-visuals-20261026-01`; unrelated changes remain.
No consolidation, reset, staging or commit occurred. Only presentation/Ask entry wiring changes
were made to the existing App and receipt implementations.

The owned demo on 5201 was explicitly paused and snapshotted before source edits. A finite
continued host on 5202 reused its database, sources and native work. After the final file-badge
adjustment the source guard correctly paused the earlier candidate; that non-owning candidate
was stopped and replaced by a matched final process. Its snapshot and screenshot receipts remain.
The stale browser tab was closed; the current demo is left open at 5202. There is one owned demo
database, `fyralis_modular_app_bc5ecb094d73`, actively retained for human UX review, not a second
database copy. Its original finite owner and OID/client-checked retirement lifecycle remain;
the final 17,400-second host expires before that owner. Original company hosts 5176/5198,
company data, accounts, allowances and human-paused company runs were not changed.

Records updated: current position, journey (including dated closeout), this report and the scoped
visual plan. Decisions, TODO and engineering learnings have no meaningful new architectural
decision, agreed deferral or reusable backend lesson to record.

![Work desktop](artifacts/work-visuals-20261026/work-desktop.jpg)
