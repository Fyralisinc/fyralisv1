# Conversation compaction observability repair — 2026-09-22

The observability repair established that native compaction is not the remedy for this case. A
frozen isolated Alpen assay ran GPT-5.6-sol at medium reasoning with the supported Codex
`PreCompact` and `PostCompact` hooks, a 45,000-token `total` threshold and one shared conversation.
Neither hook fired during five completed tool rounds before the 300-second boundary. The active
conversation stayed below the threshold even though provider-reported cumulative input across turns
was much larger.

## Frozen result

The private bundle is preserved at
`~/fyralis-company-trial-alpen/conversation-compaction-live-20260922-04`. It used database
`fyralis_alpen_compaction_20260922_04`, two Evidence records and preflight digest
`daf3f5286bbc94aaa467fc6f77053f9d00575caa1f437e7d2f24ceddc558edbf`. The tool path completed
`lookup_objects`, `apply_identity_decisions`, two `search_memory` calls and
`lookup_investigations`; it timed out before staging. No State or Goal was written. The batch is
retryable and its two reassessment routes remain pending. The original Alpen run stayed paused.

Both hook commands were visibly present in the exact CLI invocation and trusted only for this
generated ephemeral workspace. PreCompact count was zero and PostCompact count was zero. The result
is therefore an activation-gate failure, not evidence that compaction ran invisibly or failed to
reduce usage.

## What repeated

The two complete private Search receipts serialized to 47,039 and 71,393 characters. Their
model-facing `context_delta` payloads were 20,318 and 33,835 characters. The second Search added 12
new Evidence records and two selective source reads. Existing reconciliation-delta handling did not
resend an unchanged Search payload. The remaining cost is repeated model processing of the current
conversation plus genuinely new retrieval material, not a missing compaction trigger.

This evidence does not justify a fixed Search-result cap. The second query was checking for missing
approval and other contradicting evidence, so silently truncating it could change the semantic
answer. A paging or relevance-bounded Search change must prove that the model can request more and
that required qualifiers, contradictions and absence checks survive.

## Proof correction

The earlier calibration-03 verifier replayed the right database and verified its runtime hashes,
but its semantic-count export connected to calibration database 02. Direct database comparison
shows calibration 03 produced three State entry versions—an addition, a Jira-status revision and a
blocker closure—and one Goal version. The public report and artifact now carry the corrected count;
the immutable private receipt remains preserved.

## Lifecycle

The repair temporarily added generated hook commands, sanitized marker ingestion and focused tests.
It changed no schema, migration, prompt, authority rule, Search behavior or persistent configuration.
Because the live activation gate failed, all temporary runtime wiring and tests were removed. There
is no feature flag, compatibility path or second conversation architecture to clean up. The failed
database, timeout receipt, exact invocation and hook markers are deliberately preserved.

The Search-delivery boundary is now implemented as a focused default with explicit expansion; see
the [focused Search report](focused-search-delivery-20260922.md). Its provider-free mechanics pass,
but live semantic quality, cumulative tokens and latency still require the bounded isolated canary.
