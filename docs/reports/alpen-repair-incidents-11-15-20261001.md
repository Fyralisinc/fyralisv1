# Alpen incidents 11–15: boundary coverage review

## Incident 15 and current position

The user authorized batch 153 alone, followed by five more batches only if it
succeeded. V62 froze main commit `68b125a22dc4af476533d2adf17a116c7706aa6e`
and cloned V61 without canonical edits. It stopped after 25.313 seconds in
context preparation: `signal_types.md` was missing from the frozen runtime.
There were zero semantic model calls, zero repair calls and 0/12 routes published;
the database confirms all twelve remain pending. Fourteen embedding attempts all
succeeded (9.620 seconds summed request time, 28,828 charged input tokens).
No semantic model token usage or cost exists for this attempt. Embedding billed
cost was not supplied. The worker exited; the monitor remains paused. The
conditional five-batch qualification did not run.

The inventory copied only `.py` and `.sql`. It omitted both the signal catalog
Markdown and the migration JSON manifest, yet the hash check compared this same
incomplete inventory on each side. Existing tests executed the worker using the
developer checkout; the clone test used an empty fixture package. Thus neither
proved that a fresh process could use the copied runtime. This is our newly
introduced recovery-packaging defect, not a model failure.

## Review of all five stops

| Incident | Observed boundary | General correction and proof boundary |
| --- | --- | --- |
| 11, V58 batch151 | State detail omission was interpreted as direct write scope | Preserve trusted non-direct scope even with no selected entries; test projection through native packet. |
| 12, V59 batch151 | Local patch contract could not withdraw an invalid selected row | Allow selected deletion and empty-section removal while preserving siblings; replay the saved repair. |
| 13, V60 batch152 | JSON enum string parsed as strict Python value | Decode the actual serialized Goal support handle as JSON; test lookup-to-read round trips. Verified frozen route count is twelve, correcting the original ledger's sixteen. |
| 14, V61 batch153 | Embedding error detail lost at State wrapper | Preserve redacted cause, bounded transient retries and physical-attempt accounting. Original transport cause remains unknown. |
| 15, V62 batch153 | Copied runtime omitted package resources | Include resource files in inventory and load the actual copied package resources in a fresh process before cloning or paid inference. |

## Pattern and simpler response

Four confirmed defects crossed a representation or execution boundary. Tests
proved components under convenient inputs but missed empty projections, deletion,
serialized values, or copied deployment files. Incident 14 additionally shows
that erased diagnostics can prevent confident causal attribution. This is a
recurring coverage blind spot; adding isolated happy-path tests or increasing
timeouts would not solve it. It is not evidence that all five share one product
runtime bug or should be fixed by weakening validation.

The smallest shared response is to exercise the exact producer-to-consumer
sequence, including its actual representation and packaging, before live spend.
The prior changes already added empty-scope, deletion/replay, JSON round-trip and
safe-error tests. This correction removes the freezer's extension allowlist,
checks every packaged file in the proof inventory, and smoke-tests the copied
catalog and migration manifest in a fresh process before database cloning. Tests
also deliberately omit each resource and require the check to fail. No new
framework, fallback path, timeout change or semantic admission bypass is added.

## Lifecycle and limits

Changed recovery inventory/freezing and its tests; retired the Python/SQL-only
filter. Package data and migration manifests now participate in proof hashes.
No product contracts, prompts, model settings, database schemas, migrations or
canonical data changed. V62 and all earlier bundles, failed proof and receipts
are preserved; they are not repaired in place. No compatibility path or deferred
cleanup remains. New proof is provider-free and cannot claim batch-153 live
completion, semantic quality, or a latency improvement. Further live execution
remains stopped after this failed qualification.

## Verification

The focused recovery suite passed 19 tests in 10.83 seconds. The required gate
passed 590 tests (187 fast, 403 integration) plus typing, architecture and contract
checks in 251.93 seconds, with zero live provider calls. Scoped Ruff lint/format
and diff checks passed. The receipt at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/recovery-cycle-audit-20261001/frozen-resource-gate.json`
binds all 531 copied runtime files, including resources. No new live attempt was
made after the V62 stop. Current, journey, decisions, learnings, plan and runbook
records were updated; TODO needed no change because no cleanup was deferred.
