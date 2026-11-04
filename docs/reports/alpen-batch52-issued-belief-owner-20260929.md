# Alpen batch 52: issued belief owner grouping

2026-09-29. V07 stopped at batch 52 after its first physical model call
(242.124 seconds) and before a second call. Batches 49–51 completed with one
call each. Batch 52 kept 18 routes pending. The saved rejection was
`joint_response_invalid` / `issued belief decision moved to another Object`,
with no local target. No model answer quality was reviewed.

The request contained 175 issued Objects and 10 issued beliefs. The first
response contained eight Object rows and 10 belief decisions. Exactly one
issued belief decision was grouped under another Object; its issued owner was
available and writable in the request but had no response row. The response
schema accepts a global handle set because Search can issue additional context.
The parser treated the wrong row as a semantic violation, raised a bare
`ValueError`, and the joint runner selected full proposal regeneration. That
unnecessary second call was stopped by the V07 cap.

The parser now places issued belief decisions and removals under their
authoritative owner before the existing checks. It preserves each decision's
content and citations, checks duplicate decisions afterward, and leaves
unknown handles and unrelated rows to ordinary validation. This is a
transport correction, not an inference about the answer.

Focused tests cover unaffected/current decisions, removals and duplicates.
The adjacent provider, native-wire and atomic-validator suites passed 76 tests
with four unrelated stale expectations excluded; they assert prompt/schema
behavior unchanged by this patch. Scoped Ruff
passed. An isolated V08 clone replayed the saved first response with a provider
that forbids all model calls: batch 52 completed, 18/18 planned routes
published exactly, and no repair occurred. V07 remains retryable with its
18 routes pending; its bundle and database are intact. V08 proves mechanical
admission and publication only, not semantic quality.
