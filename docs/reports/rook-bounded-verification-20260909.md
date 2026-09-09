# Bounded verification before the 18-record pilot

The bounded round is complete: **author attribution and actual Search recovery passed; the legacy
qualification-preservation check did not.** The 18-record pilot was not started. There was no broad
regression sweep, new runtime architecture, or automatic identity resolution.

Worktree: `fyralis-rook-demo-stage`, branch `codex/rook-demo-known-identities`. All new receipts are
under `artifacts/evaluation/rook-bounded-verification-v2/`. Main and previous receipts are unchanged.

## Results

| Check | Result | Calls |
| --- | --- | --- |
| Native-author confirmation, `author-1` | Passed. The physical July 15 prompt includes the authenticated author handle and the Evan Brooks Object. Persisted State attributes the confirmation to Evan and records delivery beginning July 16. | 3 model |
| Existing broad predecessor, `legacy-1` | Failed. The actual old `july_delivery_roles` answer was seeded without alteration, then updated from J012. August 7 remains proposed, but epoch scope disappears. | 1 live model after a scripted predecessor |
| Narrow scope-clarification experiment, `legacy-scope-1` | Failed. It retains epochs but says pairing on cancellation **and epoch work began**. J012 reports cancellation activity; the original epoch scope was proposed. Retention alone is insufficient when modality becomes stronger. The candidate was rejected and was not installed. | 1 live model after a scripted predecessor |
| Missing-source Search, `recovery-1` | Passed. N001 and its attendance guidance are absent from the entire first physical model prompt, including hydrated State/Evidence. The model asks Search; the next request contains N001; the released answer quotes and cites it. Replay makes no additional calls. | 2 model, 3 embedding |

Total: **7 physical model attempts and 3 embedding requests**. Every run settled; no new live run
is left in flight. The active runtime hashes still match the start-of-round manifest.

## What improved, and what is merely redundant

The new author run leaves “Evan Brooks drives Quarry” intact. It gives the QRY-32 staffing request
and Quarry review responsibility their own questions. Mei's acceptance is not invented. The
Anchor delivery confirmation does not silently confirm every proposed pairing term.

Supported extra wording and redundant reviewer reaffirmation remain quality findings, not reasons
to repeat the whole experiment. They differ from losing epoch scope or upgrading proposed work to
work underway. Those latter failures change the represented company situation and remain a gate.

The source-recovery result corrects the earlier proof gap. Before any model call, the new guard
inspected the actual rendered prompt, not just bootstrap output. It found four other Evidence
records but neither the directory nor the answer-bearing attendance guidance. The returned Search
source was then used in the answer. This is ordinary QA/Search on a cloned persisted component
database, not a claim that its undrained canonical workflow outboxes were completed.

## Repair experiment and lifecycle

The isolated candidate changes only shared qualification wording and prompt fingerprints. Its
generic parser/scheduler example says a partial progress report should preserve the other proposed
work as proposed. It adds no schema, migration, edit DSL, judge, flag, or model stage. The live result
does not comply fully, so those candidate bytes remain only in `scope-candidate/`; active source
files were not modified. The original failing run, experimental failure, seeded predecessor,
physical prompts/responses and replay receipts are preserved.

## Pilot status

The prepared pilot budget covers 18 records, one ingestion chunk and three scheduled questions,
with caps of 28 total model attempts, 8 of those for optional Learning, and 32 embedding requests.
These caps were not spent on a pilot; no pilot database or live pilot run was created.

The remaining blocker is narrow: safe preservation of scope and uncertainty when updating an
existing compound answer. The author projection and missing-source Search recovery are no longer
unverified. No broad test sweep or further tuning cycle was started to obscure the failed gate.
