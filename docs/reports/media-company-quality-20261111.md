# Bounded synthetic media/company qualification — 2026-11-11

**Partial live qualification.** Real models completed an issued inquiry → media reply → native
intake → same-inquiry understanding update. The token stop ended the study before correction
reassessment, cited Ask and live-case cold replay. Those remaining claims are unproven.

The user authorized “go for it” and selected “use synthetic.” No real Slack workspace, employee,
phone, plant, company data or paused company run was used. Perception used offline pinned Whisper
and Codex CLI vision; company reasoning used the existing production CLI team-processing path.
No API key or API fallback was introduced.

## What the real models did

1. From a declared initial State fixture about Maya's packing handover and an unlinked
   quantity-complete sheet, the model asked which packing episode the sheet concerned and
   explicitly allowed the occurrences to be separate. Its routing rationale cited the actual
   observation that Maya prepares the handover. It did not assign an incident to Line 2.
2. An authenticated media answer saved a voice note, bill photo and two-page mixed PDF without
   inference. The media worker read and published the actual originals as native document
   Evidence; native intake and targeted Learning then completed for the original inquiry.
3. Current understanding gained an unidentified stopped-batch account and a separate reported
   grade-change label/order check. It kept speaker, checker name, run, approval and performance
   uncertain. It maintained separate partial work maps, without inventing a link to this handover.
   It also avoided treating the bill as a readiness cause or independent corroboration.
4. A linked typed correction supplied a later simulated employee account identifying the stop
   as Line 4 at 09:10 and spelling the checker Noor. This text was captured and published, but its
   semantic reassessment did not complete. The final State does **not** contain the Line 4/Noor
   update. A saved text contribution is not an applied understanding change.

[Issued question](artifacts/media-company-quality-20261111/question.json),
[before](artifacts/media-company-quality-20261111/before.json),
[after media](artifacts/media-company-quality-20261111/after-media.json),
[durable contribution states](artifacts/media-company-quality-20261111/contributions.json) and
[final native understanding](artifacts/media-company-quality-20261111/native-understanding-final.json)
provide the actual outcomes.

## Reading and inquiry quality

Manual comparison by the coding assistant, not an independent employee study or additional model
judge, found:

- **Voice:** useful meaning, negation and the unknown incident line survive. Whisper still writes
  `packing line too` and `Nor`, with zero segments flagged unclear. The native understanding
  explicitly treats the exact name and scope as unverified. Source spelling fidelity remains open.
- **Photo:** quantities, units, rates, line amounts, USD 770 total and the struck-through delivery
  change from 12 Nov to 14 Nov were retained. Payment remains unstated; the delivery notation's
  year is not invented.
- **Mixed PDF:** both pages were read, including the image-only bill on page 2. The header page
  did not falsely establish whole-document text coverage. The photo/PDF were recognized as
  duplicate views, rather than independent witnesses.
- **Inquiry:** the first question is grounded and identifies a consequential missing link.
  However, the prepared media packet does not resolve that link. The follow-up largely reasks
  the same question instead of asking for a concrete batch ID, sheet photo or other actionable
  artifact. Its real employee burden and ability to elicit useful answers remain unqualified.

The media reply and later correction were fixed synthetic inputs, not an employee agent responding
freely to the actual question. This establishes limited source-to-understanding value and shows
where the question remained unanswered; it does not prove causal employee-response usefulness.
The initial State was explicitly provided through existing native fixture writers; autonomous
company bootstrap was not tested. [Manual comparison and limits](artifacts/media-company-quality-20261111/manual-value-review.json),
[exact position-linked readings](artifacts/media-company-quality-20261111/readings.json).

## Bounds and the stop

Fresh allowance: at most 8 CLI contacts, 20 minutes, 1M reported-input-token stop threshold,
20M measured input bytes; one 14.54-second recording, one image and two PDF pages. Old allowances
and human pauses stayed untouched.

| Contact | Purpose | Reported input tokens |
|---|---|---:|
| 1 | Generate inquiry | 307,513 |
| 2 | Read photo | 15,267 |
| 3 | Read both PDF pages | 16,828 |
| 4 | Native media intake | 283,061 |
| 5 | Same-inquiry reassessment | 348,356 |
| 6 | Attempt correction intake | 396,177 |

The first five contacts totaled 971,025. The sixth reported usage after inference and brought the
actual total to **1,367,202**, including **1,135,360 cached input tokens**. This is a stop threshold,
not a streaming hard ceiling: the actual overshoot of 367,202 is retained, not truncated. All six
contacts settled with known usage; zero calls are unknown or in flight. Elapsed time was
**359.61 seconds**. The allowance is closed; the two unused contact slots are not fresh authority.
No seventh contact or automatic continuation was dispatched.

[Usage](artifacts/media-company-quality-20261111/usage.json),
[per-contact usage](artifacts/media-company-quality-20261111/per-contact-usage.json),
[authority](artifacts/media-company-quality-20261111/authority.json),
[closed study receipt](artifacts/media-company-quality-20261111/receipt.json).
Full prompts, protocol events, originals and final native journal remain in the private local
bundle identified by the [hash manifest](artifacts/media-company-quality-20261111/raw-bundle-manifest.json).
Only compact synthetic evidence is copied into this report directory.

## Admission repair before any paid call

The required Learning audit caught a compatibility regression from media accounting: a text-only
usage snapshot gained `media_input_bytes: 0`, violating an immutable historical exact-receipt
comparison. The focused failure reproduced before repair. The smallest fix omits that unused
zero field on the wire while retaining its typed default on load and preserving nonzero media
charges. No historical receipt, expectation, authority, allowance or pause was rewritten.

Affected producer: `ConversationBudget.snapshot`. Consumers: existing AskCalls save/reload and
shared text/media admission, plus historical accounting receipts. The original saved-trace
assertion is unchanged. Thirty-six focused accounting/historical/team checks pass, including
positive media serialization/reload. That original historical trace is now selected by the media
acceptance gate, preventing another media-only repair from missing the same consumer.

After the fix, the [exact-source native gate](artifacts/media-company-quality-20261111/native-proof.json)
passes all eight checks and the [full Learning audit](artifacts/media-company-quality-20261111/learning-audit.json)
passes (375 tests; [log](artifacts/media-company-quality-20261111/learning-audit.log)). The
[runner preflight](artifacts/media-company-quality-20261111/runner-preflight.json) binds its code,
fixtures and bounds before dispatch. The [failed audit](artifacts/media-company-quality-20261111/learning-audit-before-receipt-fix.log)
was stopped for focused repair after the reproduced failure; no model allowance had been opened.
An additional authored-model control traversed the entire episode and model-blocked cold recovery
with zero provider contacts; [control receipt](artifacts/media-company-quality-20261111/smoke-receipt.json).
That control does not qualify live correction or Ask.

Lifecycle: modified only the existing usage serializer and selected regression gate; added a
synthetic qualification driver/tests and evidence. No new schema, migration, frontend, queue,
provider adapter, action grant, automatic retry or deployment. All previous preservation guarantee
IDs, witness bodies and substantive assertions remain; only reviewed input fingerprints changed.
[Preservation mapping](artifacts/media-company-quality-20261111/preservation-review.json).

## Remaining proof and cleanup

Full live qualification remains held. A new explicitly authorized study with a realistic token
threshold is needed for correction reassessment, cited Ask and model-disabled replay. The current
study is closed and its owned synthetic database has been retired; there is no in-place paused
continuation to resume. Existing matching synthetic Slack/permission/file-lifecycle and responsive
browser proofs remain valid for their mechanical scope; this live episode used the upload path.
Physical devices, employee response quality, plant noise, production operations and real Slack
remain untested, consistent with the user's synthetic-only direction.

The owned live database was archived compactly, its exact OID and zero active clients checked,
then dropped; final absence was verified. All three authored control databases also retired.
[Live retirement receipt](artifacts/media-company-quality-20261111/database-retirement.json).
Original media, failed approaches, closed ledgers and raw model/tool receipts remain preserved.

Records: current context and journey updated; reusable receipt/qualification lesson appended.
No new product architectural decision or agreed deferral was made, so decisions/TODO are unchanged.
