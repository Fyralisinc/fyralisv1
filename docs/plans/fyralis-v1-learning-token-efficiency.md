# Continuous Learning token-efficiency plan

Follow-up, 2026-09-13: native selection now includes the first question's preparation. Subsequent
questions still prepare on demand. See `fyralis-v1-learning-selection-preparation.md` for the current
handoff contract, 120-test proof and single-session live result; the milestone history below is retained.

Status: first milestone implemented and bounded-qualified, 2026-09-13, on codex/learning-token-efficiency.
User authorized implementation with small live checks and explicitly limited large-run spending.
114 provider-free tests pass. Offline sizing estimates29.3% less input; final small live comparison
uses27.2% less input and21.9% less uncached input. Three single-question sessions replaced the proposed
eight-session/full-backlog screen below. Large autonomous qualification and default adoption remain
separate. Index reuse was evaluated and not added: the gross remaining savings do not justify its
membership machinery. See artifacts/learning-token-efficiency/report.md for receipts and limits.
The sections below retain the proposed sequence; this status records the executed scope.

The first implementation milestone reduces the representation cost of the existing native Learning conversation: compact discovery JSON, short reference handles, and compact single-copy acknowledgements. A second milestone considers cross-question index reuse only after measuring the first. Semantic selection, exact observations, required maintenance, Search, admission and replay retain their current meaning.

Evidence: [token investigation](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/artifacts/unified-learning-token-investigation/report.md), [machine-readable accounting](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/artifacts/unified-learning-token-investigation/analysis.json), and [per-response usage](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/artifacts/unified-learning-token-investigation/model-responses.csv).

The recorded final baseline has four conversations, 44 model responses, 2,366,902 input tokens, 313,398 uncached input and 23,949 output. Initial-context carriage accounts for 65.9% of input. Exact frontier statements occupy approximately 30% of serialized frontier tokens. Offline minification plus short-ID estimates suggest roughly one-third less cumulative input across discovery and tool results at unchanged response count. This is a sizing hypothesis, not a measured saving or a semantic-quality proof.

## 1. Freeze the actual working baseline

Start implementation in `codex/learning-token-efficiency` from the current `codex/unified-learning-conversation` work, preserving its dirty changes and all untracked receipts. Snapshot the exact baseline before editing; a commit ID alone does not identify the working implementation.

Record:

- Current HEAD, local-main HEAD, relevant source hashes and the rendered prompt/schema bytes.
- The latest local-main semantic instructions and compatible runtime; explicitly identify the changed native delivery wrapper.
- Model, reasoning effort, CLI version, timeout and tool/repair budgets.
- Frozen source snapshot and Learning cutoff, baseline questions and source qualifications used by each diagnostic.
- Existing source and receipt hashes, so post-run checks can prove they were preserved.

Reuse the offline accounting script. Freeze its component categories before comparing candidates: initial payload, tool definitions, preparation/index, exact reads, Search, successful acknowledgements, rejection feedback, generated output and number of model responses. Store only public model-visible inputs/outputs and usage metadata in local qualification artifacts. Do not introduce a production telemetry subsystem or capture reasoning text.

**Exit:** the baseline can be rendered, decoded and measured without provider calls; its canonical requests and protected source data have retained hashes.

## 2. Implement compact discovery and single-copy results

The native discovery view should use compact JSON while retaining all current fields initially. Preserve exact statement, question/dimension, owner/name, grounded links, sequence information, new/carryover membership, open inquiries, active beliefs and required challenges. Avoid mixing a content-selection experiment with a representation repair.

Keep standalone rendering behavior stable. If extracting discovery instructions is necessary, use one shared instruction helper, retaining the existing standalone renderer bytes and having native delivery serialize its own compact view. Do not add a general format setting or a second semantic prompt.

Normalize successful native tool results to one typed `structuredContent` payload and a short text notice across all five tools, including selection and submission. Verify both whole-result printing and `structuredContent` projection: either client behavior must deliver one copy of the substantive payload. Preserve consistent error detection for unsuccessful calls.

Project a successful submission to a small acknowledgement, for example:

```json
{"status":"accepted","seed_id":"...","disposition":"learned_belief","result_entry_version_id":"..."}
```

Include a resulting version only when it is actually available. It identifies the result; it does not independently grant another question authority to cite or modify it. Full admission receipts, source bases, canonical outcomes and digests remain stored by the runtime. Detailed rejected-submission feedback remains available, with exact source text and precise paths/reasons. Never turn an admission rejection into a success acknowledgement.

**Exit:** discovery round-trips to the same canonical request; every result has one visible payload; successful replies omit audit-only internals; rejection and replay behavior are unchanged. Measure byte/token reductions offline.

## 3. Introduce short handles at the native provider boundary

Use one small, in-memory bidirectional reference map for the lifetime of a native Learning pass. Start with the reference types responsible for measured volume: Objects, immutable State versions and logical State entries. Example model-facing identifiers are `O17`, `S42` and `E9`. Use the repository's existing request-handle conventions where compatible; avoid creating a generic identity framework.

Rules:

- The same canonical reference receives the same handle throughout discovery, preparation, reads, Search and submissions in that conversation.
- Append handles for newly issued references; never renumber existing handles.
- Keep distinct types and immutable versions distinct. A new State version does not reuse its predecessor's handle.
- Translate explicit reference fields and schema enums. Do not run global string replacement over statements, quotations, questions, explanations or arbitrary error text.
- Keep canonical identities, business contracts, stored outcomes and request/proposal digests unchanged behind this boundary.
- Decode model handles before existing reference, ownership, quotation and admission validation. Possessing a pass-wide handle does not grant question-specific authority.
- Preserve unexpected envelope fields through decoding so existing strict validation can identify them. Do not silently discard malformed input or guess an unknown handle's meaning.
- Map structured repair-reference fields back into model-visible handles, preserving exact source quotations and canonical internal diagnostics.

Apply the map consistently to these producers and consumers:

1. Discovery frontier, subject catalog, new-version membership, active beliefs, inquiries and required challenges.
2. Discovery tool enums and selection argument decoding.
3. Preparation indexes, inline targets, owner candidates and history membership.
4. Read arguments/results, including partial-batch remaining IDs.
5. Search additions and changed owner/target/inquiry context.
6. Assessment observations, owner references, related versions and proposal targets.
7. Accepted acknowledgements, invalid envelopes, reference/quotation repair and sibling preservation.

The native MCP material view must accept display handles without weakening canonical `ObjectId` or State-version validation in domain contracts. Adjust the delivery types and their MCP schemas explicitly; passing aliases into a canonical owner model would recreate a runtime mismatch.

Keep seed/history/lineage/inquiry identifiers canonical in the first core unless measured residual cost justifies extending the same map to those fields. This is deliberate scope control; mixed reference types must be explicitly documented rather than tolerated through an ambiguous dual-format decoder.

A fresh model invocation gets a fresh map reconstructed from its frozen input. Completed runtime replay remains canonical and call-free. This plan does not add cross-process conversation resumption or persisted handle state. Diagnostic artifacts may retain the mapping needed to interpret that particular public trace.

**Exit:** every existing canonical reference round-trips through the view, exact statement bytes survive unchanged, and old question authority cannot be widened by another question's handle allocation.

## 4. Prove the delivery contract without live calls

Use retained pre/post-Search Rook requests, the existing native Learning fixtures and the real MCP SDK client path. Test the meaningful failure boundaries:

- Correct mapping for objects, logical entries and multiple versions of the same State question.
- Stable handles after Search and after an earlier question publishes a new synthesized version.
- Identical statement and quotation bytes, including negation, percentages, dates and source text that happens to resemble a handle.
- Unknown, wrong-kind, wrong-question and stale-target references receive existing scoped errors; no accidental cross-question permission.
- Company fallback remains an eligible owner when appropriate, including after encoding and decoding.
- Observed and synthesized kinds remain explicit; encoding never turns synthesis into evidence.
- Truncated histories still cause the existing later-resolution Search guidance to apply.
- Partial reads and remaining IDs make progress; exact targets remain readable.
- Both malformed-envelope correction and supported quotation reassessment still work without changing accepted siblings.
- Selection/submit acknowledgements and repaired errors survive actual SDK wrapping without duplicate content.
- Persisted canonical outcomes, audit receipts and worker replay do not contain model-only handles or generate extra calls.
- Standalone/single-question consumers retain their existing contracts.

Run focused provider tests while editing, then the affected semantic-loop and worker replay integration checks once the boundary change is complete. Use scoped lint/type checking and the migration manifest check appropriate to the untouched persistence boundary. Do not rerun the whole repository after each formatting edit.

Repeat the offline token attribution on the same packets. Report savings as text-token estimates until actual provider usage exists. The first milestone is ready for live qualification only when both the reversible mapping proof and visible-delivery proof pass.

## 5. Run one bounded paired semantic-and-usage screen

Use four retained diagnostic scenarios:

| Scenario | Required semantic behavior |
|---|---|
| Later acceptance/resolution | Search recovers the later resolution when history is incomplete; no stale pending-status claim |
| Ownership comparison and quotation repair | Company fallback is usable, exact qualifications survive, and the recorded repair can finish without harming a sibling |
| Existing-belief maintenance | New supporting evidence updates the intended claim, including the controlled numerical correction, without rewriting unrelated beliefs |
| Insufficient comparison | A justified no-candidate outcome remains available; compression does not pressure the model into unsupported insight |

Freeze source material, questions, model, effort, semantic instructions and evaluation rubric. Keep expected answers and future resolutions out of the provider prompt. These fixed-question tests qualify comparison behavior, not autonomous question discovery.

Run one baseline and one candidate per scenario: **eight planned provider sessions**, alternating order to reduce ordering bias. Reuse the exact baseline snapshot, rather than rendering the baseline through candidate code. If a specific result is inconclusive or a repair changes the implementation, repeat the affected pair only. Record any additional calls explicitly.

Compare provider input, cached input, uncached input, output, response/tool counts, repair counts, wall time and semantic outcomes separately. The efficiency target is approximately 25–35% lower aggregate input; it is not a requirement to hit an offline estimate exactly. Investigate a material uncached-input or output increase even if gross input falls. Do not claim speedup from a single noisy wall-time difference.

**Exit:** no regression on the named source qualifications, ownership, temporal resolution, maintenance or no-candidate checks; grounded outcomes complete; materially smaller measured input without moving the burden into extra reads or retries. Reference-valid completion alone is insufficient.

## 6. Qualify autonomous discovery on one fresh backlog clone

After the paired gate passes, run the optimized path once against a fresh clone of the retained Rook Learning backlog, using the same cutoff and trusted worker flow. Do not rerun two months of source ingestion, Assimilation or automatic identity resolution for this delivery change.

Let the model select questions autonomously. Verify all eligible versions are accounted for, required maintenance completes, useful comparisons remain grounded, company ownership works, and no repeated preparation or display truncation returns. Different valid question choices or wording are not failures by themselves; assess missing or unsupported understanding against the frozen rubric.

Verify call-free worker replay. Apply one isolated correction to the candidate's actual new output in another clone and check dependent-claim maintenance, unrelated-head preservation, Evidence-cited QA and replay. Preserve original sources and both successful/failed artifacts.

Compare to the historical backlog for orientation, while disclosing changed question selection. If a causal whole-pass latency claim is needed, perform a separately justified matched baseline run; do not describe a different workload as an apples-to-apples speed test.

**Exit:** the native candidate retains the current bounded backlog/correction qualification and has measured token savings. This still does not establish production operation or authorize changing the production default.

## 7. Reassess the remaining cost before adding index reuse

Only proceed if indexes still consume a material share after short handles. Measure the exact duplicate record volume first. The earlier 96,700 gross cumulative-token estimate overlaps handle savings and excludes replacement membership cost; do not add it to the first milestone's savings.

If warranted, reuse immutable material definitions across questions and return explicit per-question membership. An already known record may be referenced by handle; new/changed definitions must still be delivered. Keep history membership and other question-specific context separate from an immutable State record. Do not deduplicate away an observation's presence in another case or history.

Retain complete target, inquiry, eligible-owner and truncation semantics. Define Search additions and subsequent preparation unambiguously. A repeated prepare should remain usable without assuming that the client displayed a previous tool result successfully.

Prove this core on two overlapping questions plus Search before adding broader behavior. Re-run only the affected paired scenarios; repeat the wider qualification if changed delivery introduces a new material risk. If the remaining savings are small, finish with the first milestone and document the measurements.

No transport migration, context summarization, per-question session split, model downgrade, relaxed grounding, additional validators or higher budgets belongs to this milestone. Each would change another causal variable and requires its own evidenced comparison.

## Replacement and cleanup inventory

| Area | Added or modified | Superseded / removed | Deliberately preserved |
|---|---|---|---|
| Native provider | Compact discovery rendering; pass-scoped reference map; explicit encoding/decoding in callbacks | Long canonical reference representation in converted native fields | Same continuous pass and question sequence |
| MCP contracts | Handle-aware native material views; compact success result; single-copy delivery | Duplicate text/structured payloads; full audit outcome as native success response | Full errors and existing authority checks |
| Semantic loop | Shared instruction extraction only if necessary | No semantic rule is superseded | Canonical requests, selection, maintenance, Search and admission |
| Storage/schema/migrations | None | None | All canonical identities, digests, outcomes, history and failed-run evidence |
| Configuration/composition | None in the efficiency milestone | No new feature flag or permanent dual protocol | Standalone production default and existing experimental pilot entry |
| Tests/diagnostics | Round-trip, SDK, authority, repair, replay and paired semantic/usage checks | Active fixtures expecting old native payload shapes | Versioned historical reproductions and receipts |
| Documentation | This plan; implementation-time journey and accepted-decision updates | Stale active claims about the native wire shape | Dated history and explicit proof boundaries |

Primary implementation files: [codex_cli.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/src/fyralis/providers/codex_cli.py), [codex_search_mcp.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/src/fyralis/providers/codex_search_mcp.py), [learning_material.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/src/fyralis/providers/learning_material.py), and the narrow shared-instruction seam in [scientific_learning.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/src/fyralis/semantic_loop/scientific_learning.py). Inspect [learning_wire.py](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/src/fyralis/providers/learning_wire.py) as a shared consumer; its canonical assessment meaning must not drift.

Owner: Learning runtime/provider integration. The native cleanup gate is a complete producer/consumer scan across adapters, MCP schemas, reference/repair paths, scripts, fixtures and public diagnostic output, with no active consumer silently relying on the superseded native representation. Archive historical diagnostic behavior rather than making the production decoder accept both protocols indefinitely. No temporary compatibility flag is planned.

Production-native adoption and retirement of standalone/test-adapter paths remain the existing separate lifecycle decision. At implementation closeout, update journey with measured results; decisions only with accepted behavior; learnings only with reusable findings; TODO only for explicitly agreed or completed deferrals. List exactly what was removed and what remains. This planning turn changes none of those implementation-status records.
