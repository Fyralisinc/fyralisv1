# GitHub exact-PR comparison after GH-K26 — 2026-09-18

## Outcome

The authorized GH-K27 pair completed both arms cleanly but failed the strict exact-head eligibility
gate. No eligibility receipt exists and no semantic uplift is claimed. The run exposed a distinct
cross-route composition defect, which GH-K28 corrects provider-free.

## Frozen execution

- Model: `gpt-5.6-sol`, medium reasoning.
- Input: the same immutable six-Evidence preflight and exact PR #3 overlay.
- Databases: fresh disposable control and candidate clones with six pending routes, zero prior
  State effects and one active overlay each.
- Authorized ceiling: five physical calls per arm, ten aggregate.
- Consumed: one clean physical call per arm, two aggregate; no retry or repair call.
- Control receipt SHA-256:
  `9cf6359652d23dc511d951a49908e64b867ba0ed4d819fc94e6bcc5cd2228821`.
- Candidate receipt SHA-256:
  `8e6077ae14fdd90585b4fdc825caf07b2f80087f058824c7e28cbe1586b2b3dc`.
- Candidate code journal SHA-256:
  `b2253c2f5cfd34ee6e0c9a6426da0ea2b2ff7cf27dc5d8439f996142fe6ca4e8`.

## Eligibility failure

The candidate made one required `search_code_v2` call. Trusted selection chose the exact unmerged
PR #3 overlay, but its four excerpts mixed two exact head files with two unchanged default files.
The strict verifier rejected the mixed generations and wrote no success artifact.

GH-K26 staged each search route independently. Lexical retrieval found the changed head. The
separate exact-symbol route had no changed-head symbol match, fell back to unchanged base, and the
context assembler merged both valid route results. Authority, changed-path partitioning and exact
provenance all worked; arbitration occurred at the wrong layer.

## Read-only semantic assessment

The control wrote three effects containing nine entries and retained PR #1, PR #2 and PR #3 scope
plus all three captured open lifecycles. The candidate wrote one effect containing two entries for
PR #1 and PR #2 only. It omitted PR #3 and every lifecycle entry despite receiving PR #3 code.
Therefore the observed candidate was less complete for the frozen Evidence batch. This pair cannot
support a code-context quality-uplift claim.

## GH-K28 correction and lifecycle

The context assembler now arbitrates lexical and exact-symbol results together. Any head hit removes
all base fallback before excerpt and structural-seed construction; base survives only after a
complete cross-route head miss.

- Added: cross-route fake-reader and PostgreSQL regressions plus this report.
- Modified: assembled PR-need result arbitration and plan/current records.
- Superseded: independent route-level fallback as sufficient enforcement of DEC-333.
- Retired/deleted: no artifact, schema, migration, route or historical receipt.
- Preserved: GH-K27 artifacts, exact authority/provenance checks, base-only fallback, default
  retrieval, structural confinement and every production gate.
- Deferred: any new model comparison pending a new plan and fresh explicit authority; unrelated
  default-parser, richer-graph and production work remains open.
