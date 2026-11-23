# Fast first reads — 2026-11-03

Requirement: Home, company Goals, expanded Goal and saved Ask become usable promptly on a fresh
read, preserving exact authorized content, current access checks, requests, drafts and recovery.
Avoid replacing slow truthful reads with invented progress or a stale authorization cache.

Inventory: frontend useSession/usePersonalGoals/useCompany/useGoalFocus/useAsk, native product
personal/index/cards/focus and completed Ask receipt reads, shared Goal graph/Gap authorization,
retrieval/source closure and preview service wiring. New model generation is not a saved first read.

Lifecycle before implementation: profile current/frozen reads on the same existing company database
through read-only connections and a forbidden model; baseline affected source and dirty diff first.
Modify only measured repeated work and the wiring needed to serve the verified implementation.
Preserve original services/tabs, native IDs/receipt versions, request/draft keys, schemas/migrations,
commands/authorization, budgets and human pauses. No company writes, data copies, new inference,
background worker or frozen-file patch. Replace superseded read wiring deliberately; retain old
service only for existing user work, with its consumer named. No speculative feature flag/cache.

Proof: focused failing work-count/parity regression, successful authorized reads plus withdrawal /
restoration and changed-input controls where affected; same existing-data cold read timings with
payload parity; new provider-forbidden read service; actual browser Home→Goals→Goal→source→saved Ask
and draft return on laptop/phone. Scoped TS/Vitest/native checks only for changed boundaries.
Report requirement → affected paths → proof → remaining gaps, separating saved-read performance,
new model latency and production operation. Retire owned diagnostic processes/caches, retaining
compact evidence and the verified review host actually in use.

Completed2026-11-04. The current5192 preview uses a verified schema-bound read release; the original
write-enabled host is unchanged. Current full-runtime schema differed, so no migration was applied.
Only independent card reads overlap; direct Goal and saved-answer entry omit unrelated reads.
Executed proof, failed setup notes and exact cleanup/retention gates are in
`docs/reports/first-read-latency-20261104.md`.
