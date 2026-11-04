# Remove the State statement character cap

Authorized 2026-09-20. Remove the arbitrary per-statement limit end to end.

Lifecycle: add a forward migration and long-statement regression coverage; modify State,
Learning and reconciliation models, provider schemas and qualification admission. Retire the
exported character-cap constant and its public snapshot entry. Preserve nonempty text,
Evidence admission, aggregate request budgets, historical migrations, receipts and paused databases.
No configuration, background jobs or compatibility path is added. Existing malformed statements
are not repaired by this change. Apply the migration before using longer statements in an existing
database; this task applies it only through isolated test database setup.

Core gate: statements beyond the old cap survive parsing, qualification and database round trip;
provider schemas no longer constrain these text fields. Focused regression checks follow.

## Completion

Core gate passed: a >3,000-character attributed statement survives semantic repair and exact
PostgreSQL readback; parsing accepts 20,000-character statements. Provider schemas, question review,
reconciliation, capacity, repair and storage tests pass. Updated public API snapshot passes its check;
changed-file Ruff passes. Producer/consumer scan finds no active old-cap constant; historical artifact
copies and migrations deliberately retain it. No prompt text imposed this numeric cap. Existing
operational databases must receive migration 065 before using the new code for longer statements.
No live quality or malformed-output recovery claim is made.
