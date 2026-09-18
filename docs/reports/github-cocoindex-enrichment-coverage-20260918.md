# GitHub CocoIndex optional-enrichment coverage — 2026-09-18

## Outcome

CX-7 makes optional Python/Rust/Go symbol-enrichment depth visible without making it a generic
extraction gate. New build, default/multi-Repository composition, PR-overlay and local qualification
receipts report nullable eligible, completed and failed file counts. Build receipts retain separate
content-free enrichment-error digests.

Historical receipts decode the counts as unknown. New receipts require a complete coherent count
set, allow it only for `cocoindex_core_v1`, and keep generic extraction failures independent.

## Retained private snapshot measurement

The provider-free run reused the previously authorized clean exact checkout of private
`Fyralisinc/fyralisv1` at `a20340c4d6bced681b869a20950f3a5fc494cd6f`. It made no GitHub request,
credential use or model call. A fresh migrated disposable PostgreSQL database produced:

| Measure | Result |
|---|---:|
| Repository files | 2,622 |
| Selected/generically parsed files | 2,324 / 2,324 |
| Generic extraction failures | 0 |
| Python/Rust/Go enrichment-eligible files | 616 |
| Completed enrichments | 615 |
| Failed enrichments | 1 |
| Generic chunks | 33,667 |
| Enriched symbols | 7,632 |
| Graph edges | 121,223 |

The one enrichment failure is the already documented Python parser disagreement in
`src/fyralis/providers/codex_cli.py`. Its generic chunks remain searchable; the file does not claim
exact symbols or enriched structural relationships. The new content-free graph digest is
`f875a6f7053a70dbb49ce597f748ab09de3d88a388ca26296bc4bd0c2fe0ed5d`.
The disposable database was removed after the private content-free receipts were sealed.

## Compatibility and claim boundary

No database migration is required because build receipts are versioned JSON stored in the existing
generation row and composition receipts are external JSON. The analysis cache policy changed, so a
fresh build is required to obtain coverage; old graphs and receipts remain historical evidence.

This proves truthful local coverage reporting on one retained private snapshot. It does not prove
complete symbol coverage, broader-language semantic graphs, customer-scale thresholds, current
provider behavior, live-model quality, deployed operation or production readiness.
