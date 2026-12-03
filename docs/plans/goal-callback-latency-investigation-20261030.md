# Read-only Goal callback latency investigation — 2026-10-30

Investigate the saved116.424s Gap/Next-preparation and75.610s Next callback from the actual64→128
Learning cycle. No implementation, company API, model call, data copy/write, original resumption,
frozen-file, allowance or pause change. Preserve concurrent current code and failed-run bundles.

Use exact frozen04 code that executed the callbacks and retained head
fyralis_learning_gate_6a35f2866e414146/OID604097669. Verify old frozen/accounting files, OID,
checkpoint128 and no active client before a serial profile. All probe connections use server-
enforced default_transaction_read_only plus the existing write-rejecting ReplayCursor. Providers
and subprocess launches are forbidden. No live writer or rollback-based mutation replay is needed.

Trace saved callback arguments/results/times and the native accept→release→Next preparation call
chain. Compare saved03/04/05 callback evidence and verify exact04→05 runtime parity, incoming optimizations and the historical
under45s measurements without conflating different workloads/tool windows. Inspect producers,
authorized readers, prepare/release/admission/save/receipt consumers and cold recovery boundaries.

Profile the read-only saved-answer authorization components through actual existing methods:
feedback inputs, completed Learning input, capability basis and historical released-answer checks.
Record wall/CPU/SQL/connection time, query families, call counts, inclusive versus exclusive costs,
and current-versus-historical input sizes. Do not sum nested cumulative times or label unmeasured
time LLM time. Test any duplication hypothesis cheaply against the retained state; comparisons
must preserve exact results, full privacy closure and fresh read permissions. No optimization is
implemented or inferred from a rejection alone.

Lifecycle: add only diagnostic scripts, profiles, receipts, report and meaningful current/journey
records. Preserve runtime/contract/schema/config/tests and all data. Retain the same named working
head for this diagnosis and sequential pilot; create no second database. Close with measured
causes, rejected hypotheses, earliest responsible boundary, simplest proposed correction and
proof/remaining gaps. Investigation does not authorize a paid rerun or a runtime change.
