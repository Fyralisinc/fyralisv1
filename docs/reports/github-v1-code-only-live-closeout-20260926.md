# GitHub V1 code-only live closeout — 2026-09-26

## Outcome

GH-V1-8 passed its local and disposable live gate. A default-branch commit with no accompanying
issue, pull-request, review or comment activity refreshed the exact code graph without creating
Evidence and without making Think eligible.

This is bounded engineering evidence, not production qualification.

## Exact live evidence

- Disposable Repository: `Fyralisinc/fyralis-github-lifecycle-1790404384`, ID `1388686974`.
- Exact code-only commit: `3d81c1e69257710c972fc09c78bd90ef58622936`.
- Qualification receipt SHA-256:
  `af3aede46fec165fc580abb9e8dd067f070680761ed95d2d54c7fdf402105aed`.
- Provider result: zero normalized observations and an empty normalized digest inventory.
- Work-import receipt SHA-256:
  `cbf1a754ccf7e5ab8776f5370072e3d5f924f6249e48dd668701649b65f494b2`.
- Repository-composition receipt SHA-256:
  `c3f1142bb5e31f03b575712b8331b3c1a8cefe035c264a5924aebf824e4e352c`.
- Composition result: zero Evidence/routes/batches; three inventoried files, one selected/parsed file,
  one code chunk and zero external model calls.
- Replay in a distinct output directory reproduced byte-identical work-import and repository-
  composition receipts. The separate overlay-reconciliation receipt changed only its completion
  timestamp.
- Think preflight failed closed with exit 78 and wrote no preflight receipt.

## Access and cleanup

Repository selection was removed from GitHub App installation `162190117`. A subsequent live
qualification failed safely during installation-token mint with HTTP 422, before source acquisition.
The temporary classic admin token and Git askpass helper were deleted. The disposable pgvector
database/container was removed after validation. The private Repository remains only because the
owner deliberately withheld `delete_repo`; the owner must delete it manually.

## Claims not made

This run does not qualify installation replacement, webhooks, scheduled workers, Kafka/S3 custody,
deployed runtime, external model quality, Think activation, production data or production operation.
