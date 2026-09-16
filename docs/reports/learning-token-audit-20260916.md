# Learning input-token audit — September 16, 2026

## Conclusion

The primary cost mechanism is accumulated conversation context, amplified by broad and repeated per-question material indexes. One native provider invocation contains many model/tool continuations. Usage counts input across those continuations; the saved initial prompt is not the total input. No provider retry or timeout explains this campaign's input volume.

Eight conversations reported4,083,581 input tokens:3,597,568 cached (88.1%) and486,013 uncached. Output was34,999 tokens. These are token counts, not dollar costs. Cached input is included in total input, not additional. The audit counts only top-level turn.completed events, not their duplicated process_completed event tails.

Exact per-model-continuation input usage and full backend request envelopes were not retained. Therefore byte/character decomposition below identifies payload size and duplication; it does not pretend to allocate exact billed tokens to individual fields. Token counts and JSON character counts must not be conflated.

## Measurements

| Case | Initial prompt characters | Tool-result characters | Reported input tokens |
|---|---:|---:|---:|
| Autonomous1 |57,803|226,302|927,987|
| Autonomous2 |66,222|78,475|265,910|
| Autonomous3 |68,011|166,659|612,845|
| Autonomous4 |72,139|116,789|323,933|
| Autonomous5 |79,801|60,179|176,873|
| Autonomous6 |84,780|240,338|857,479|
| Employee control |95,956|264,216|786,704|
| Sparse control |22,347|3,704|131,850|

Tool-result payloads total1,156,662 serialized characters:

- Selection's prepared first question:363,362.
- Later question preparation:583,834.
- Full material reads:190,094.
- History Search:16,538.
- Submission acknowledgments/rejections:2,545.
- Investigation lookup:289.

Selection/preparation together represent81.9% of recorded tool-result characters. The candidate indexes themselves total917,016 characters, about79.3% of tool-result payload. These are observed-State/history indexes, not a raw Slack/Jira corpus dump. Each row carries a question, history references, a220-character observation preview and generic relevance text; a large index remains large despite being called compact.

## Accumulation explains the multiplier

The first pass returned a53,932-character first-question packet, then49,326,14,423 and55,642 characters for the other three questions, plus reads and Search. Preparing a later question does not start a new model conversation. All earlier packets remain in context during later reasoning and tool turns. A payload introduced early can therefore contribute to input usage repeatedly.

The first pass made16 logged Learning tool calls, including seven material reads. This does not prove exactly17 backend inference requests because tool dispatch may batch and additional provider-managed context is not visible. It does explain why one57,803-character initial prompt can accompany927,987 reported input tokens. Caching reduces the uncached portion but does not remove accumulated input from the usage count.

The sparse case also reports131,850 input tokens despite much smaller application payloads. Fixed instructions, schemas, tool definitions, continuation overhead and accumulated messages matter; the saved application JSON alone cannot account for every backend token.

## Cross-question duplication is directly evidenced

Across the eight conversations,1,702 index rows were delivered.785 rows repeated an already-issued handle in the same conversation;784 were identical row content. The identical repeats account for418,992 characters—45.7% of all index-row content. No cross-conversation matching is assumed.

Examples:
- Autonomous1:329 rows,173 unique handles,156 identical repeats.
- Autonomous6:368 rows,173 unique handles,195 identical repeats.
- Employee control:382 rows,140 unique handles,242 identical repeats.

Current `codex_cli.py:1506` calls `material_context(prepared[seed_id].current())` without a previous context whenever a question is prepared. `learning_material.py:96` therefore emits the complete index. Search passes its prior context (`codex_cli.py:1526`) and gets a delta. The missing optimization is session-wide material reuse across different questions; this is not merely the model repeatedly requesting the same question. The first pass prepared three different later questions normally.

A shared `read_entry_version_ids` set already tracks full-read authority. That does not itself suppress repeated candidate-index text. Subject-specific issuance/authorization must remain intact when optimizing delivery.

## Initial prompts also grow

Autonomous initial prompts grow from57,803 to84,780 characters. Their serialized frontier section grows from36,827 to63,804. Observed frontier entries and accumulating synthesized findings dominate, including pending earlier observations. Even the310→310 backlog pass carries a substantial frontier; an unchanged observation checkpoint is not an empty prompt.

There is also approximately21,000 characters of fixed instructions/assessment rules/schema framing in ordinary autonomous initial prompts. Those rules should not be removed wholesale; field-by-field trimming is secondary to the measured index duplication.

## Smallest optimization order

1. **Reuse material across questions within the existing continuous conversation.** Deliver each immutable index row once. New questions should reference their eligible handles and supply only changed/new metadata. Keep per-question issued-reference checks and current-context invalidation; prior visibility alone must not confer authority to cite a record in every question.
2. **Keep broad discovery in code and deliver a small relevant view.** Preserve explicit access to additional candidates and counterexamples through existing tools. Do not silently drop exclusions or critical history to achieve a smaller prompt. Measure candidate recall on the frozen Luis/Oscar/Sara cases before adopting a narrower view.
3. **Reduce avoidable continuation count.** Batch independent material reads where the interface already allows it; skip rereading material fully delivered. Do not combine causally dependent steps blindly or bypass assessment.
4. **Trim repeated metadata and instructions after the larger wins.** Repeated generic relevance text and verbose history metadata are measurable but secondary. Do not increase cache usage and call it an absolute token reduction.
5. **Run a paired frozen comparison.** Compare quality, total/cached/uncached input, output and latency, preserving the counterexamples and publication outcomes. Do not infer a percentage token or dollar saving directly from character deduplication.

Splitting every question into a new conversation could remove unrelated context but reintroduce preparation and handoff cost. The current receipts establish a simpler first intervention—cross-question delta delivery—before another architecture change.

## Scope

Read-only audit; zero model calls, database or runtime changes. Added this report and `artifacts/learning-extensive-20260916/token-payload-audit.json`. Existing campaign receipts are unchanged. No new implementation decision or explicit deferral, so lifecycle ledgers need no update for this analysis.
