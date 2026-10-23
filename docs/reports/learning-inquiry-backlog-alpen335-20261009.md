# Alpen335 inquiry backlog — 2026-10-09

Read-only inspection of `fyralis_alpen_20261001_cont215`, the frozen 335-batch
source used for the Learning screen, confirms 177 inquiries: 100 open, 75 expired
and two resolved. All were created by assimilation before this screen. The source
has no `learning_batches` rows. Of the open inquiries, 98 came from live model
assimilation and two from scripted assimilation. This is a source-snapshot
finding, not a count of the later active continuation.

84 open inquiries have `keep_open` as their latest lifecycle effect; 16 have no
effect. 86 have zero recorded progress, 14 have positive progress and 80 have at
least one no-progress evaluation. These counters do not independently establish
semantic quality. All 75 expired rows carry `inactivity_window_elapsed`, rather
than a demonstrated answer. 70 still-open questions originated under assimilation
prompt v80 and 23 under v88; seven span other prompts or scripted runs.

Ingestion accumulated persistent uncertainty with little semantic closure and
no recorded Learning passes. Current `PostgresInvestigationStore.activate`
deliberately does not expire inquiries based on global ingestion sequence:
unrelated bulk data is not evidence that a question was answered or abandoned.
Admission nevertheless retains the 100-open tenant cap; Learning hardcodes the
same cap. The source was already full when Learning proposed three new inquiries,
causing the publication failure.

This does not prove all 100 are distinct, valuable or still unanswered. Examples
ask for final Bridge UI ownership, provider contract terms and later deployment
validation. No whole-pool semantic duplicate/staleness review, capacity increase,
closure, deletion or live inference occurred. Canonical ingestion was unchanged.

Aggregates and eight examples are preserved in the private read-only receipt
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-inquiry-audit-20261009-01/snapshot335-audit.json`.
The [Learning screen](learning-alpen335-20261009.md) remains failed;
[complete selected reads](learning-complete-reads-20261009.md) repairs information
delivery separately from inquiry backpressure.
