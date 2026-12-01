# Batch 67: repeated Goal lookup context

2026-09-29. V10 stopped at batch 67 after its first provider call reached the
600-second deadline. No final proposal or usage report was saved; all 16
routes remain pending in the preserved V10 database. The provider completed
one Search and five paged Goal lookups by elapsed second 157, then emitted no
recorded progress until timeout. These diagnostics cannot establish whether
the remaining time was inference, queueing or a transport stall.

The host returned every Goal page directly and also sent cumulative
`goal_lookup_results` with each refresh. Across those five results, the
duplicate field added approximately 337 KB of tool output. Suppress only the
cumulative field in the Goal lookup tool response. Keep each direct page,
cursor, completion flag and any other context delta; update the host's
delivery state and retain durable receipts. Do not reduce Goal coverage,
change model/reasoning effort, or relax admission.

Lifecycle: modify the Goal MCP response projection and its focused test;
supersede repeated model-visible Goal lookup history in this tool only.
Preserve full Goal lookup receipts and current request reconstruction, failed
V10 bundle/database, all prior Alpen bundles, routes, prompts, source data,
schema, migrations, configuration, public API and admission checks. No
compatibility path or deferred cleanup is introduced. After tests, merge to
local main and retry batch 67 in an isolated clone with the one-call stop
rule. A successful retry would prove continuation, not that duplication was
the sole cause of the timeout or that model answer quality passed.
