# Prepared native publication

Implement the measured post-model simplification from the post-model latency report.

## Lifecycle

Add an internal prepared execution-context handoff and a retained admission plan.
Modify native batch finalization, Investigation lookup wiring and the shared runtime
initialization/admission consumers. Retire repeated discovery and admission within a
single publication transaction. Retain the exact delivered view for before/after
comparison; reconstruct once on recovery. Reuse preparation only with explicit
transaction ownership, matching request and fresh authorization. Identity changes
that can change semantic context still require refresh and localized review.

Preserve the ordinary conversation core, journal, leases, atomic State/Goal/outbox
writes, canonical contracts, schemas/migrations, model prompt and historic receipts.
No persistent context cache, feature flag or database migration. Any remaining
refresh must be justified by measured dependency changes; do not hide work by moving
it before the post-model timer. No source database changes or broad Alpen resumption.

## Gates

Focused prepared-request/scope isolation, revocation, identity/new-context, rollback,
recovery and exactly-once tests before the composed integration gate. Provider-free
saved batch replay must retain canonical effect parity and exact route publication.
Measure preparation count, admission count, SQL and wall time. Only then freeze the
runtime for one isolated live batch with one-call/rejection stop and unchanged model.
