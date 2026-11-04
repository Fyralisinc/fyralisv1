# Native conversation compaction experiment — 2026-09-21

Native Codex conversation compaction was tested and retired. Three isolated two-record Alpen
calibrations completed with correct semantic output and exact replay, but none emitted an observable
compaction event. The final run used the CLI's explicit `total` context scope and still reported
394,971 input tokens, above the 391,739-token successful comparison. The runtime therefore keeps
the continuous shared conversation without enabling this unproven option.

A 2026-09-22 follow-up used supported `PreCompact` and `PostCompact` hooks at a lower 45,000-token
`total` threshold. Neither hook fired during five completed tool rounds before the bounded timeout.
That result confirms the active context did not cross the threshold; the much larger reported input
is cumulative usage across repeated model turns. See the
[observability repair](conversation-compaction-observability-20260922.md).

## Frozen runs

The original Alpen database remained paused and unchanged. Each calibration used GPT-5.6-sol at
medium reasoning, one physical invocation, the same two Evidence records, an isolated database and
a frozen runtime. Private receipts are preserved under:

- `~/fyralis-company-trial-alpen/conversation-compaction-live-20260921-01`: default
  `body_after_prefix`, 75,000-token threshold; 346,857 input, 294,656 cached, 126.08 seconds.
- `~/fyralis-company-trial-alpen/conversation-compaction-live-20260921-02`: default
  `body_after_prefix`, 50,000-token threshold; 326,666 input, 275,072 cached, 134.39 seconds.
- `~/fyralis-company-trial-alpen/conversation-compaction-live-20260921-03`: explicit `total`,
  75,000-token threshold; 394,971 input, 347,392 cached, 168.24 seconds. Preflight digest
  `858464aeb1e64944edcf01657335c3516156f54f6a1a312de09bde5d71d28031`.

The first two runs establish that lower aggregate usage can occur without compaction activation;
their variable tool paths make them controls, not proof of savings. The final run exercised the
scope intended to count the whole active conversation. Its complete CLI event trace and native
review journal contain no compaction item or top-level compaction event. Aggregate input was 0.83%
higher than the successful 391,739-token comparison, while latency was lower. Neither difference
proves a compaction effect.

## Semantic and replay result

The final run accepted both source identities in one application, searched for the missing final
operator approval, selectively read supporting transcript text, checked the existing investigation
and staged once. It published three State entry versions, one evidence-backed inferred Goal and one
appropriately unresolved approval inquiry. The Goal kept the sourced four-operator plan including
one internal operator and did not turn the proposal into established company approval.

Frozen verification replayed the completed batch with zero model calls, recovered exactly two
records and verified runtime hashes. A later audit found that its semantic-count export mistakenly
queried calibration database 02 instead of the replay target database 03. Direct comparison of the
target before and after replay establishes three State entry versions—one add, one revision and one
closure—and one Goal version. This qualifies the existing conversation semantics and durable replay
for this case. It does not qualify native compaction, lower token usage, broad-corpus quality or
production throughput.

## Lifecycle

Experimentally added Codex CLI compaction flags, scoped shared-conversation wiring, event
sanitization and focused tests. Modified only command construction and shared Assimilation dispatch;
no schema, migration, prompt, Search, persistence or authority contract changed. After the live gate
failed, all experimental runtime wiring and tests were deleted. No compatibility path, flag or dual
architecture remains. The three immutable private bundles and this public verification summary are
deliberately preserved as failed-experiment evidence.

Current runtime behavior is the pre-experiment shared conversation. Search delivery now uses a
focused default with explicit expansion, an observable payload change that still requires its frozen
live semantic and efficiency gate. CLI configuration alone is not accepted as evidence that
compaction occurred.
