# Alpen automatic lexical bootstrap repair — 2026-09-22

## Finding and change

The paused Alpen batch 36 assembled a 756-term OR query from eight trigger records. PostgreSQL
matched all 26,351 Evidence rows; the old automatic bootstrap took 53.94 seconds. The older
performance plan's claimed eight-term limit was not present in the executing builder. Removing
the per-term frequency sort while keeping the full query still took 51.46 seconds, so ranking and
matching the overbroad candidate pool were the material cost.

New automatic bootstrap lexical programs select up to 24 terms distributed across the complete
trigger text, including a bounded share of named terms. The selected text is stored in the normal
Retrieval program and its digest. Retrieval coverage reports when the full trigger text was
reduced. Exact trigger Evidence remains mandatory; Object, source, actor, time and provenance
programs continue unchanged. Explicit Search retains the full caller query.

## Read-only paused-database probes

All probes used `fyralis_alpen_full_20260922_v1`, tenant `tenant-alpen`, the existing v108 preflight,
the live principal, 40,000 bootstrap characters and ten optional results. No provider call or
database write was made.

| Batch | Original distinct terms | Selected terms | Bootstrap seconds | Visible Evidence | Mandatory triggers |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 783 | 24 | 4.067 | 15 | 8 |
| 8 | 809 | 24 | 4.451 | 16 | 11 |
| 26 | 633 | 24 | 4.725 | 13 | 8 |
| 36 | 756 | 24 | 3.487 | 14 | 8 |
| 100 | 805 | 24 | 3.695 | 12 | 8 |

Batch 36 is approximately 15.5 times faster than its measured old bootstrap. This is a local
read-only performance result, not a live-model quality result. Optional candidates changed when
terms were bounded; the older p95-below-two-seconds gate is not met by these five probes.

## Post-identity context refresh check

The historical native `apply_identity_decisions` tool timer includes a post-acceptance
`context_delta()`. That calls the shared session's current turn; accepted bindings advance the
retrieval snapshot, so the session reruns `bootstrap` before returning fresh State context to the
model. In v108, this made the label “identity took 67 seconds” misleading: identity application
and retrieval refresh were timed together. The old batch-36 tool interval was 70.1 seconds, while
the separately measured old bootstrap for that batch was 53.94 seconds. The trace does not contain
an inner timer, so it cannot assign that exact 53.94 seconds within the 70.1-second call.

Using the completed sessions' saved initial and post-identity snapshots, the same principal,
trigger IDs and 40,000-character budget, read-only calls against the paused database under the
current bounded-query code measured:

| Historical bulk call | Trigger records | Initial bootstrap | Post-identity bootstrap | Initial to refreshed context |
| --- | ---: | ---: | ---: | --- |
| v04 call 001 | 11 | 3.167 s | 2.997 s | 17 to 18 visible Evidence; 23 to 28 Objects |
| v04 call 006 (batch 36) | 8 | 3.493 s | 3.364 s | 15 to 14 visible Evidence; 19 to 24 Objects |

The changed context demonstrates that simply skipping the refresh would not preserve behavior.
These probes establish a faster retrieval component at the saved snapshots, not the elapsed time
of a newly executed full identity callback or live semantic parity. Further caching of the
remaining three-second refresh would require a separately proven way to update binding-dependent
candidate context; the present evidence does not justify that complexity.

## Verification and lifecycle

The focused PostgreSQL test proves a long assimilation query still includes both trigger records
and discloses lexical selection. Unit coverage proves the 24-term limit, repeatability and retention
of late named subjects; existing lexical Search and retrieval conformance tests were run. The
current runtime change is limited to automatic bootstrap program construction and coverage.

- Added: bounded automatic lexical text selection and its coverage omission; focused tests.
- Modified: bootstrap program text and current-position, decision, learning, plan and TODO records.
- Superseded: unbounded automatic bootstrap lexical text in new runs; the prior eight-term runtime
  claim is explicitly corrected.
- Retired/deleted: no schema, migration, configuration, producer or consumer was removed. Existing
  program execution, snapshot/access checks and explicit Search continue to read the same contracts.
- Preserved: historical databases, v108 preflight, failed and successful receipts, call artifacts,
  mandatory Evidence, explicit Search and the paused bulk run.
- Deferred: a compatible frozen preflight and bounded live semantic canary before any authorized
  bulk continuation. No temporary compatibility path, flag or dual-write was added.
