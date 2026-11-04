# Batch 126 Evidence-read rejection: investigation

> **Follow-up correction:** the full 3,621-character Evidence record was delivered, but
> it is only section 1 of a three-section page. The request may have sought missing
> document continuation. The earlier simple redundant-read explanation and shortcut
> are insufficient. See [document-boundary investigation](evidence-read-document-boundary-20261001.md).

## Confirmed finding

The model requested `read_evidence` for issued handle `h_c18cc47b8567d172c6787ee5`
with `start:6500,end:16000`. That Evidence record contains **3,621 Unicode characters**.
The full text was already present in the initial model request. A read starting at
6,500 is beyond this record. This exact request fails deterministically; a request
starting at zero with the same oversized end succeeds, caps the end at 3,621, and
returns `already_read:true`.

The canonical database row and initial prompt content match. Canonical Evidence ID:
`ev_7e6e3b3f453a56f15000e06fb90ae519`; content SHA256:
`b080836c4ddbf23dcd4cbff1cc7f78acc75b6f5a7d2d88d75cab3a56ddc70806`.
This rules out prompt truncation versus the canonical record as the immediate cause.
It does not establish whether this Evidence record represents a larger upstream document.

The previous incident summary was incomplete: the failed run bundle omitted the
requested positions, but the local provider session retained the tool invocation.
This investigation recovered the invocation without reviewing model reasoning or answers.

## Timeline and preservation

- Frozen runtime: `29f0a86f78151afdef9d24e4963e709768b0603f`; isolated V36 database.
- 2026-10-01 02:45:11 UTC: first and only physical model invocation began.
- 02:45:38 UTC: saved provider tool invocation issued two Searches and the bad read
  concurrently using Promise.allSettled. The server execution lock serialized them.
- Searches completed at 02:45:55 and 02:46:15 (17.176 and 19.368 seconds).
- At 02:46:15.159 the Evidence read returned its range rejection after 0.069 seconds;
  qualification stopped immediately, before allowing the model to continue.
- Runner elapsed 93.285 seconds; provider wall 64.144 seconds including 36.613 seconds
  of measured tools; host outside provider 29.141 seconds. No second call or repair.
- Batch 126 remains retryable; all 17 selected routes remain pending. The new
  `resolve_and_read` tool was never called. Earlier batches remain intact.

Original bundle:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/batched-resolve-read-qualification-20261001-36`.
New append-only investigation directory: `investigation-range-rejection/` within it.
It contains recovered tool input, original receipt hashes, source identity/length/hash,
range controls, an executable local MCP/transport probe, its result, test inventory,
timeline, runtime comparison and test output. Original failure files were not replaced.
Local source session:
`/Users/rachinkalakheti/.codex/sessions/2026/09/30/rollout-2026-09-30T19-45-11-01a0f55a-0047-7d63-b138-0a48ac376451.jsonl`.
Only the relevant tool invocation was extracted; the session path/hash is retained
for provenance. No new model call, source edit, database write or worker restart.

## Causal chain

### 1. The requested start was invalid

`EvidenceNavigation._read_from_payload` checks the start before capping the end. Its
condition requires integer offsets, `0 <= start < len(content)`, and `end > start`.
The 6,500 start violates that condition. End 16,000 alone is tolerated. This is source
navigation, independent of exact quotations or semantic citation admission.

The source was already fully delivered. The same function detects redundant reads
only **after** validating the range. Consequently an unnecessary read with a bad offset
becomes a rejection even though no additional source text is needed.

### 2. The interface still asks the model to produce fragile positions

Partial Search results have navigation lengths and suggested ranges. Full initial
Evidence has content but lacks equivalent explicit length/completeness navigation
metadata. The actual saved initial prompt contains no `total_characters` for this
record. The atomic prompt describes Unicode ranges but does not include the richer
selective-reading guidance used by another provider path (bounds, continuation and
already-read behavior). The MCP tool description does say start must be inside.

Thus this was not a total absence of instructions. The design still relies on the
model getting document-relative arithmetic right, even for text it already has. The
number 6,500 was not an issued navigation range for this source. Why the model selected
that number internally is unknown; accidental document/offset confusion is a hypothesis,
not a demonstrated fact. No semantic answer or reasoning review was required here.

### 3. Four distinct input errors collapse into one message

The range validator emits the same ValueError for wrong types, negative/beyond-end
start, and end <= start. The Evidence-read handler forwards only:
`{error:"evidence_read_rejected",message:"invalid original character range"}`.
It omits the read index, field, requested offsets, authorized source length and remedy.

The handler intentionally avoids reflecting a potentially unauthorized handle. That
concern was applied too broadly: once fresh authorization succeeds, it can provide
safe range diagnostics for that authorized record. Authorization failures should still
avoid disclosing record existence or length.

### 4. Abort and receipt capture do not compose

The server rejection record contains no request arguments. The transport's opt-in
interaction sink captures MCP arguments only for `item.completed`. Qualification
stops before the failed tool completes normally, and the abort cleanup discards the
last drained output. Together these leave the bundle with the error but no request.
The local provider transcript retained the parent tool invocation, which made recovery
possible this time. That secondary log should not be a required diagnostic dependency.

A provider-free real MCP/subprocess probe reproduced this sequence: started call
observed; rejection recorded; child stopped before receiving response; zero saved
native tool-call interactions. This is a verified receipt gap, not a guess.

### 5. Rejection counting has a separate blind spot

The Evidence handler records `evidence_read_rejected`. General `tool_call_rejected`
is emitted by another path. The generic observer still stops on an error-shaped result,
so the worker stop is correct. However a counter watching only tool_call_rejected sees
zero. The local probe reproduced one server rejection and zero generic rejection events.
The V36 final qualification summary correctly used the saved rejection result to count one.

## Why earlier checks missed it

1. **Coverage followed implemented features rather than the complete tool boundary.**
   All seven current EvidenceNavigation tests cover valid reads, access/revision changes,
   narrow hydration or passage ranking. None covers negative/out-of-bounds/reversed/
   noninteger offsets, the already-full invalid-read case, or useful range feedback.
2. **Stop tests asserted termination, not diagnostic completeness.** The four stop cases
   cover Search, top-level arguments, structured Goal rejection and State admission.
   Evidence navigation and the requirement to retain its failed request were absent.
3. **Transport tests protected redaction and shutdown but did not connect them to a
   rejected Evidence call.** The missing item.completed receipt was therefore invisible.
4. **The broad generic-feedback cleanup did not reach this handler.** Search and Goal
   feedback became precise while the Evidence branch retained its fixed-message policy.
   Current code and the prior 1363e16b version have the same handler.
5. **Previous live success exercised different inputs.** The successful batch-123 report
   includes one valid Evidence read. That proves the successful path, not this boundary.
   The Evidence navigator and transport are unchanged from the successful V35 runtime;
   the V36 MCP diff adds resolve-and-read but does not alter Evidence reading.
6. **The 535-test count was too easy to read as broader assurance.** Those results are
   valid for their asserted cases; they did not establish resilience to arbitrary tool
   arguments or complete failure receipts. I should have added this boundary matrix and
   abort-receipt assertion before describing the live gate as ready.

## Cheap reproducible checks

`reproduction.json` records the exact saved source and six range controls. The recovered
6500:16000 request rejects. 0:16000 and 0:3621 both succeed as already fully delivered;
start==length, negative start and equal endpoints reject with the same generic message.
`probe.py` uses an authorized 3,621-character synthetic source and real local MCP plus
a local subprocess, with zero LLM calls. It proves the feedback, receipt and counter
gaps. All 44 existing navigation/feedback/transport cases pass again (10.619 seconds,
zero failures/skips); their XML/log are saved here. A green suite alongside these
probes demonstrates the missing assertions.

## Smallest corrective direction (not implemented in this investigation)

1. **Record before executing.** In the existing opt-in private tool receipt sink, save a
   bounded request record and correlation ID before validation/execution; always save a
   terminal outcome. Keep authorized payloads out of ordinary progress logs. An abort
   must retain a started request even when no completion event arrives.
2. **Make full-delivery state explicit and cheap.** Give issued records consistent length
   and delivery metadata. After fresh authorization/revision checks, a request for an
   already fully supplied record should return that fact and its bounds, without asking
   the model to repair irrelevant offsets or pretending extra text was read.
3. **Handle partial-source navigation precisely.** Prefer issued suggested/continuation
   ranges. An out-of-range navigation result can report end-of-record and valid bounds;
   it must not silently fabricate a successful read or authorize unread citations.
   Malformed types/order need field-specific feedback. Do not weaken access checks.
4. **Count every rejection once at one observation boundary.** Include code, tool and
   call ID; derive operational summaries from that record. Avoid double-counting both
   server and transport events for the same failed call.
5. **Gate the combined boundary cheaply.** Matrix: valid range; oversized end; start at/
   beyond EOF; negative/wrong-type/reversed range; already-full redundant read; partial
   record; empty record; unissued/revoked/revised source; mixed valid/invalid batch;
   stop before response; started/terminal receipt retention; exact rejection count.
   Assert both access preservation and actionable feedback, not just raises(ValueError).

This needs no new retrieval architecture or larger model. Keep qualification's stop
rule intact. Complete deterministic boundary/receipt tests before spending another live
call. Product code and the paused run are unchanged by this investigation.

## Records and limits

Updated current position, journey and the earlier qualification report with the recovered
facts; added this incident report and a reusable receipt/coverage lesson. Decisions and
TODO unchanged: this is investigation and preservation, not a new implemented policy or
an agreed deferral. No product code, schemas, migrations, runtime configuration or live
worker changed. Private recovered tool arguments remain in the local run bundle.
