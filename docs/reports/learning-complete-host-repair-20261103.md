# Complete Learning host latency repair — 2026-11-03

Requirement: pass the unchanged45s complete-operation gate on the exact retained after1280
fee/genesis Learning question, preserving original decisions, full inputs, authority and recovery.

Affected paths: native saved-context authorization, recursive capability receipt reads, exact source
membership, page preparation, catalog reads, publication/readback, submission and worker handoff.
Changes are confined to `scientific_learning.py`, `capability_store.py` and `_exact_source_reads`
in `retrieval/postgres.py`, plus focused tests/Make/preservation evidence. Frozen15 promotes only
these deltas over14; current unrelated dirty work remains preserved.

The core waste was repeatedly transporting, parsing and hashing immutable historical receipts
while performing fresh authorization. One private64-entry store memo now owns verified receipt
data, strict typed inputs and canonical context digests. Each native boundary batches fresh
server hashes of actual stored receipt bodies for the exact principal scope. Matching entries
still run the complete current authorizer; changed/missing receipts revalidate normally. Faults
and publication clear tentative stamps/records/authority; returned records are private copies.
None/raising injected callbacks retain fresh private JSON. Durable hashes/predicates stay exact.

The existing input collector also unions provider/Inquiry and exact-page checks. Those changes
alone reached60.470/59.034s and failed acceptance. The Notion lookup now cheaply tests a necessary
UUID prefix before its unchanged full alias regex:207→25→164ms with identical26rows. No schema,
migration, index, model contract, effort, budget, deadline or coverage change; no feature flag or
alternate delivery architecture. The unchanged cold validation remains required.

| Same committed13call/9decision workload | Full host | SQL | COMMIT | Native writes |
| --- | ---: | ---: | ---: | ---: |
| Runtime12 baseline | 62.413s | 3,458 | 1,851 | 24 |
| Runtime15 candidate | **36.730s** | 2,051 | 732 | 24 |
| Runtime12 old-path control | 63.328s | 3,458 | 1,851 | 24 |

Full wall includes admission, preparation, both explicit page0 rereads, all SDK/JSON/receipt work,
publication COMMIT, submit/save, native ACK/worker return, independent readback and shutdown.
Six measured stages reconcile exactly; unattributed host time is zero. The actual
`make qualify-learning-host` command passes against runtime15 and the fixed workload/outcome pins.
[Acceptance](../../artifacts/learning-complete-host-repair-20261103/qualification15/acceptance.json)
and [matched evidence](../../artifacts/learning-complete-host-repair-20261103/qualification15/evidence.json).

Executed proof:27 frozen native controls; actual SDK bounded rejection→explicit correction→
publication→Learning completion→Gap/Next→cold replay; six direct generic-store consumer checks;
retained cited/uncited withdrawal→exact restoration before committed replay; all51 original
source bodies/metadata/handles; exact full Inquiry/version/episode/support parity; independent
provider/write-forbidden saved replay.97consolidation guarantees preserve all96prior IDs and
7,347assertions/331rejection checks. The grouped-read spy moves from parsing to fresh authority
with its2serial-versus1grouped assertions unchanged. Prior008correction and010live evidence remain
historical; this task makes no new live-model claim.

The single approved proof database611387775 and its1.91GB logical dump are retired after exact
owner/OID/client/catalog checks. Compact failed/model/tool/canonical/timing/source/cold receipts
remain; a full restore image of this proof copy is no longer retained. Original603662453,
pilot608569204, all five apps, ten prior usage ledgers, settings and pause hashes remain exact;
free space38.01GiB. [Final preservation](../../artifacts/learning-complete-host-repair-20261103/final-preservation15.json).

Remaining gaps: this qualifies the complete **scripted retained operation**, not new model/transport
latency, arbitrary future history size or sustained production. Existing apps were not restarted.
Historical backlog/fresh Learning→Goal/Ask pilot proof remains unfinished;1255+ stays paused.
No new provider calls, reviewer, browser/frontend, Work, scheduler or unrelated latency changes.
Current/Journey/Decisions/Learnings and the scoped plan changed; TODO needs no new deferral or
cleanup item. Original failures and frozen12–14 remain intact.
