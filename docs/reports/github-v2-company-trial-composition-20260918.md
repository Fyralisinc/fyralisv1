# GitHub V2 company-trial composition — 2026-09-18

## Result

GH-K15 replaces the GitHub company-trial command's default-only V1 code executor with the V2
Evidence-scoped effective-view composition. Each semantic turn gets its own resolver derived from
the frozen tenant/Retrieval snapshot and canonical GitHub Evidence. Only opaque handles visible in
that turn are retained. Repository identity comes from persisted source-primary commitments;
default code comes from exact composition receipts and unmerged PR code only from active durable
overlay registrations.

The first real graph test found that whole natural-language questions did not reliably match code.
V2 now plans at most three lexical queries and six exact-symbol candidates, then applies the
existing per-need result, global excerpt and character ceilings. The disposable PostgreSQL proof
retrieved `main` for “Where is main implemented?” from the exact indexed commit.

## Evidence

- Provider tests prove the V2 executor factory receives the exact turn and remains mutually
  exclusive with fixed V1/V2 executors.
- Handle tests prove hidden canonical IDs are not returned, unrelated visible source handles gain no
  GitHub authority, and invented handles fail closed.
- PostgreSQL tests prove active overlay replay/retirement and real default-snapshot retrieval through
  the company-trial factory.
- Repository search finds no active non-test V1 executor injection.

## Boundary

No GitHub or external-model call occurred. Think was not run or enabled. No schema, migration,
dependency, canonical Evidence/State contract or deployment configuration changed. V1 code remains
temporarily for compatibility until a separately authorized live V2 provider-schema/behavior gate
passes; production activation remains disabled.
