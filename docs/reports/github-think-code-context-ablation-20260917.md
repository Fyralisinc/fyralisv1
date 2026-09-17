# GitHub Think code-context A/B — 2026-09-17

## Result

This run does **not** demonstrate a quality improvement from the code graph. The code-enabled model
never called `search_code`, so no source excerpt reached the model and the two arms were effectively
Evidence-only. Both arms proposed similar repository State about checkpoint loss, generation
fencing, retry bounding/jitter, review approval and the checkpoint-advancement check. Semantic
admission correctly rejected every proposed State entry because the sanitized GitHub Evidence has
no governed signal type. No State was persisted.

The result is therefore **inconclusive for graph-assisted quality**, not evidence that code context
is harmful or useless. It does prove that simply exposing a code tool does not make the current
Think prompt use it for a batch whose Evidence already appears answerable.

## Frozen comparison

- Data: five existing sanitized GitHub records: one issue, one issue comment, one pull request, one
  pull review and one inline review comment.
- Code: one exact synthetic commit with `src/checkpoint.py` and `src/retry.py` plus a README.
- Graph: Level-1 Tree-sitter index; three files selected and two parsed.
- Model: `gpt-5.6-sol`, medium reasoning.
- Think: one fixed-count batch of five Evidence records, prompt v51/protocol v34.
- Isolation: separate disposable PostgreSQL databases for the Evidence-only and code-enabled arms.
- Only intended arm difference: the Evidence-only control omitted `search_code`; the other arm
  injected the trusted exact-commit code-context coordinator.
- External model-call hard cap: six total. Exactly six were consumed while diagnosing and replaying
  the repair-path failure described below.
- Private/customer data: none. All provider-visible data was sanitized synthetic fixture content.

## Observations

| Measure | Evidence-only observations | Code-enabled final replay |
| --- | ---: | ---: |
| Provider calls used | 3 diagnostic first attempts | 1 diagnostic + 2 final attempts |
| `search_code` calls | 0 | 0 |
| Code excerpts delivered | 0 | 0 |
| Memory searches | 0 | 0 |
| Persisted State entries | 0 | 0 |
| Final batch | failed before persistence | failed before persistence |

Across the first-turn outputs, both lanes identified the same material topics. Small wording and
entry-count differences are ordinary model nondeterminism because the code-enabled lane did not use
code. They cannot be attributed to the graph.

The first execution exposed a repair-path defect: compact repair requests were reconstructed from a
serialization that intentionally excludes `protocol_version` and `provider_attempt_number`, so the
repair silently reverted from v34 to the legacy default and failed with
`inline_search_provider_unsupported`. The runtime now explicitly preserves both fields, with a
PostgreSQL regression test. After that correction the second code-enabled call executed, but its
State was again rejected as `object_state_signal_type_missing`; the run terminated after the one
allowed semantic repair.

## Interpretation

The current GitHub ingestion and graph path can acquire, normalize, ground, index and retrieve code,
but the tested GitHub Evidence cannot yet produce admitted Object State. That blocks a meaningful
end-to-end Think-quality comparison. Adding native GitHub signal types is a model-layer semantic
policy decision: each issue, comment, PR and review class needs an explicit epistemic ceiling and
State-admission behavior. It must not be inferred merely to make this test pass.

After that decision, the next comparison should use fixed code-dependent cases where Evidence
identifies a material PR/issue but does not contain the implementation answer. The acceptance gate
should require actual `search_code` use, exact cited commit/path/line receipts, admitted State or an
appropriate Investigation, and a blinded rubric against the same Evidence-only control. Until that
gate passes, graph-assisted Think quality remains unproved.

This report makes no production, customer-data, live-provider compatibility, complete Rust/Go
semantic-graph or code-to-State claim.
