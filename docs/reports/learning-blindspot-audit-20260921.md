# Learning handoff blind-spot audit — 2026-09-21

**Four additional reproducible findings, grouped into three user-facing failures:** exact source
follow-ups lose identity, ordinary temporal wording can impose the wrong date restriction, and Slack
reply context loses its parent link. These sit alongside the already demonstrated longest-eight-word
query defect. The audit made no runtime changes or model calls.

## Scope and method

Followed the chain from issued Learning context through query compilation, candidate generation,
fusion, bounded delivery, subsequent Search, final assessment and inquiry persistence. Reused the
574-record frozen v33/prompt42 candidate and same principal/snapshot. Diagnostic connections force
read-only mode. Matched controls change only the named request field; no new company evidence or
expected-answer hint was supplied to Learning.

The retrieval files and native Learning material projection are byte-identical between frozen and
active checkout. Scientific Learning's source differs by the previously documented string-literal
formatting change; the relevant empty-anchor construction and shared native/stateless Search callers
are present in active code. All prior physical prompts were already verified against current rendering.
Concurrent mechanical State-validation work was not modified or assigned these findings.

## F1 — P1: Previously issued source handles are lost between Learning searches

The actual Learning source-search path always constructs an empty `SearchAnchorSet(mode=ANSWER)` at
`scientific_learning.py:3821`. It does not carry the prior rounds' issued handles. Both stateless and
native Learning reach this shared path.

Reproduction: ask to read `evidence:h_66369b13d233ae8c4d4a0f70`, a handle already delivered in the real
first Search. With Learning's empty anchors, the compiler calls it `unissued_handle`, has no exact
reference, and the response omits the requested source while returning other records. With the same
question/snapshot/budget and anchors derived from the previously issued context, the exact source is
recognized and delivered. This is not a missing record or expired snapshot.

The actual run contains the empty-anchor wiring, but did not itself issue this exact-handle question;
the follow-up failure is an additional controlled reproduction, not a claim that it caused every old miss.

Repair gate: an issued-source follow-up must resolve exactly while an unissued or revoked reference
must not gain authority. Preserve prior authorized handles, not arbitrary model-supplied IDs.

## F2 — P1: A specific source locator is treated as a broad keyword query

`Read jira://offline/KOSHI-112` returns a Slack record and KOSHI-35, omitting KOSHI-112. The compiled
frame has no exact Evidence reference. The lexical tokenizer breaks the locator into OR-ed words;
there is no exact-locator resolution in this request path. This differs from F1: copying a human-readable
source key also fails, even without attempting a typed handle.

Actual Learning prompts encourage readable source keys, and its real search questions use them. The
isolated lookup demonstrates that the retrieval contract does not reliably honor that precision.
A request returning some records is not proof that the requested record was read.

Repair gate: exact known source keys/locators must resolve to authorized snapshot-bound evidence, or
report an explicit unsupported/not-found condition rather than behaving like a successful exact read.
Do not expand the scope of access based solely on a URL supplied by the model.

## F3 — P1: “Observed later” can become a same-day evidence filter

Compiler control:

- “How did Fluid withdrawal on 2026-08-25 affect Koshi later?” preserves the date as event context,
  with no hard evidence-time filter.
- “How did Fluid withdrawal on 2026-08-25 affect Koshi and what effects were observed later?” imposes
  a hard `any_evidence_time` interval covering only August25.

`_time_role` recognizes the word “observed” anywhere in the question. `_parse_time` then applies that
role to the first ISO date, even though the question asks about later effects. This can exclude exactly
the cross-time observations Learning needs. It is a compiler-level reproduction, not an observed cause
of the saved Koshi run: that run's target questions had no such hard time filters.

Repair gate: event dates and evidence timestamp constraints must stay distinct. The paired questions
must not acquire different source-date restrictions merely because one says “observed later.” Explicit
requests such as “sources published on [date]” must retain their intended filter.

## F4 — P2: The Slack export's thread-parent metadata disappears in delivery

The canonical reply Evidence has `slack_thread_timestamp=1787610157.187289`, pointing to the existing
thread root that explicitly names Koshi. The original normalized reply also retains this timestamp.
But the retrieval projection reads only `attributes['parent_item_id']`; the delivered reply's
`parent_item_id` is null. A same-budget `PropAMM` search returns the reply alone, not its parent.
Only document-section neighbors receive automatic expansion in this retrieval path.

This explains a concrete contextual blind spot: the isolated reply does not name the affected project,
although its stored parent link could lead directly to the message that does. This finding applies to
the Slack export adapter used in this qualification; it is not an assertion about every connector.

Repair gate: preserve a usable thread-parent reference through normalization and delivery, and permit
an authorized bounded parent read. Parent context must retain its own author/date/qualification;
it must not silently turn the reply author's speculation into established company fact.

## Previously known losses rechecked, not counted as new findings

- Eight-longest-word selection loses Fluid/Koshi/PropAMM before matching. The previous exact replay
  and rare-term controls remain decisive. Increasing character limits does not repair that loss.
- Broad OR queries dilute a rare dependency with a common project name; `Fluid Koshi` performs worse
  than `Fluid` in the frozen corpus. Retaining every token alone is not a complete repair.
- Character packing can remove a record after candidate selection: KOSHI-40 was selected in round3
  but omitted from delivery. Coverage flags expose this; a larger character-only control recovers it.
- Fusion rewards breadth of retrieval pathways. Existing unit tests intentionally enforce that policy;
  a high structural rank is not semantic relevance. This audit does not identify that policy as an
  independent proven cause of the missing thread root, which never matched the real lexical queries.

## Other handoffs checked and proof limits

| Handoff | Finding |
| --- | --- |
| Saved question to physical prompt | Prior exact-render verification passes; the later lexical transformation is where meaning was lost. |
| Search scope and cutoff | Controls used the same tenant/principal/cutoff; no access bypass was required to retrieve the missing root. |
| Candidate selection to output | Coverage reports truncation; selected-candidate presence cannot be treated as model-visible delivery. |
| Source results to next model turn | Actual receipts deliver 4/5/16 source records, 22 unique across all rounds; prior Search results/rationale remain in subsequent requests. |
| Source versus State grounding | The earlier invalid source-as-State quotation was correctly rejected. Do not weaken this gate to conceal retrieval problems. |
| Final reasoning to inquiry persistence | Existing verification shows reason and resolution test persisted exactly; full assessment remains in the journal. No new clipping defect established. |
| Cross-time orientation | Source-record dates are present; they are not necessarily effective dates. The new date-parser finding is a separate transformation error. |
| Autonomous discovery | The question was pinned. This audit cannot establish autonomous question quality, causal truth or founder surprise. |

No claim is made that the entire system is defect-free after this bounded audit. In particular, there
was no new model evaluation, production connector capture, access-revocation race test or whole-repo
qualification. The reproduced failures are specific enough to turn into regression gates before repair.

## What the earlier tests missed

They checked bounded query output, deterministic ranking, valid schemas and successful persistence,
but did not assert meaning preservation across these handoffs. Repair verification needs witnesses:
an intended source that must remain retrievable, an issued handle that must remain recognized, a later
observation that must remain eligible, and a reply whose parent link must survive. Green component
counts alone cannot establish those properties.

Recommended repair order: query intent and exact follow-ups together; temporal role parsing; source
thread context. Re-run the original frozen questions after the provider-free gates pass. Do not start
another open-ended Learning test before confirming the right evidence is actually delivered.

Artifacts: `artifacts/learning-blindspot-audit-20260921/`. Run `audit.py` and `metadata.py` with the frozen
candidate's `runtime/src` on PYTHONPATH, then `adjudicate.py`. The latter asserts each finding and matched
control, producing `findings.json`. Findings F1–F4 are preserved observations, not applied fixes.

Records updated: current position, journey, reusable lesson and this report. No runtime, schema,
migration, configuration or TODO/decision change: this was an audit, with no new agreed deferral.
