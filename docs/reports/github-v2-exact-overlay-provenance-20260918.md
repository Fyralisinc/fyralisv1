# GitHub V2 exact-overlay provenance — 2026-09-18

## Result

GH-K19 closes the audit prerequisite discovered while preparing an exact pull-request quality
comparison. New successful `search_code_v2` calls emit one atomic
`github-code-context-use-v4` record. In addition to V3's exact source-free excerpt provenance, V4
records whether each need used the default branch or an unmerged PR overlay and, for an overlay,
the trusted pull-request number.

Each need retains only its ordinal, snapshot kind, pull number, unmerged state, excerpt count,
truncation and unavailable reason. Questions, Evidence handles, source text, relationships and
credentials are excluded.

## Fail-closed validation

Before recording success, the MCP boundary requires:

- one to four contiguous need ordinals;
- coherent default versus unmerged-overlay fields;
- a positive pull number only for an overlay;
- valid excerpt and unavailable-state accounting; and
- exact agreement between each need's excerpt count and the returned excerpts' matched ordinals.

Malformed provenance rejects the tool call and writes no success receipt. Receipt-sink failure also
continues to fail the tool call.

## Lifecycle and claim boundary

V4 supersedes V3 only for new writes. Historical V1/V2/V3 receipts and reports remain immutable
evidence and need no reader or migration. The model-facing tool remains `search_code_v2`; its
retrieval result, prompt, Evidence/State authority and code-as-noncanonical-context semantics do not
change. No database schema or dependency changed.

Provider tests cover exact PR provenance, source/question/handle exclusion, malformed snapshot
states, excerpt-accounting mismatch, excerpt provenance and receipt-sink failure. No GitHub request,
model call, Think execution or production activation occurred. This enables an auditable future
exact-PR A/B but does not itself establish model-quality uplift.
