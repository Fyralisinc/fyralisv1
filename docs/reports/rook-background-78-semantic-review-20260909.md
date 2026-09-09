# Semantic quality review of the 78-record run

Run: `live-0dbec93b9e9c`. Reviewed saved source records through each question cutoff, all 13
released answers, the 41 final active State entries and relevant predecessor/repair output, plus
Learning discovery and persisted seed outcomes. No model calls or runtime changes were made.
The evaluator questions were consulted only after execution, as review criteria; original receipts
and the earlier completion report remain unchanged.

## Judgment

The system gives a useful and generally faithful account of the principal engineering stories.
Its strongest capability here is preserving distinctions: proposed versus accepted, task versus
project ownership, measured versus hypothesized, and testing versus shipping. It is less dependable
at exhaustive answer coverage, retaining peripheral cross-project signals, and turning those
signals into economical higher-order understanding.

Manual adjudication: 13/13 main conclusions correct, 9/13 materially complete against the fixture's
required distinctions, 4/13 partial. This does not mean 100% factual accuracy or a real-company
success rate. The questions are authored against this synthetic fixture; fixed identities and a
short early-company window make this easier than the intended two-month deployment.

## Answer-level findings

| Question | Verdict | Reason |
| --- | --- | --- |
| Q001 | complete | Conditional shadow pilot, differentiated responsibilities, existing customer backend retained. |
| Q002 | complete | Distinct employees/handles and Harbor versus Relay/Tidal responsibility. |
| Q003 | partial | Correct unresolved conclusion, but omits July 2 timing and Mei's ability to prevent future replay selection. |
| Q004 | complete | 41% compute-only scope, timer mismatch, unproven cache explanation and no customer performance conclusion. |
| Q005 | complete | Corrected 7%, descriptive ±6 percentage points/five seeds, verified harness differences, no p99 extrapolation. |
| Q006 | complete | Claim paused, project not cancelled, experiments and baseline continue. |
| Q007 | complete | Missing test inputs, explicit handoff acceptance, no recovery-success inference. |
| Q008 | complete | 92% dominant key, 310/740 ms p99, both above goal, causality unresolved. |
| Q066 | complete | July 15 acceptance does not apply July 16 ownership early. |
| Q063 | partial | Explains multiple mechanisms and tail preceding switch, but omits minimum dwell potentially delaying the same bad switch. |
| Q009 | partial | Correct current owners and proposed Aug 7 bound, but no explicit July 16 effective date/transfer history; current epoch-work wording is broader than the carefully qualified State. |
| Q010 | complete | Mei gets QRY-32, not Quarry-wide ownership; Evan remains connected. |
| Q011 | partial | Correct isolated duplication, stopped test and no production-loss evidence, but omits assignment of diagnosis to Priya/Luis. |

Q003's missing capability matters: “nobody has a complete answer” differs from “future selection
can already be stopped, while cache/backup erasure remains unresolved.” State has this distinction;
the answer drops it. Q063 similarly loses a design tradeoff already present in State and S125.
These are answer-selection/compression gaps, not demonstrated ingestion loss.

Q009 deserves careful treatment. S027 proposes cancellation/epoch pairing through August 7;
S028 explicitly confirms Evan's ownership from July 16, and J012 reports cancellation pairing.
Later records describe callback/epoch-boundary diagnosis. The answer preserves August 7 as proposed,
which is appropriately conservative. The fixture's shorthand describes the pairing as bounded
through August 7; it must not force the system to call an unconfirmed term enacted. The answer's
broader phrasing that Priya is currently working on cancellation, epoch and callback diagnosis is
plausible from the combined sources, but not strict proof of independently grounded execution of
every element of the original proposal. The missing effective date is an additional completeness gap.

## Representation quality

Strong retained trajectories include:

- Experiment 12: initial 41% report, defective comparison, verified decode/warm-up correction,
  descriptive 7% ±6-point result, continuing research, and inability to generalize to customer tails.
- Harbor: conditional target, isolated output, dependency on Anchor acceptance, customer scope
  remaining separate from the optional use of Loom, and no accepted query exclusion invented.
- Anchor staffing: original Priya/Evan roles, proposed bounded reassignment, accepted future
  ownership, subsequent effective delivery, Priya's review/callback role and Leo's limited help.
- Relay/Tidal: wrong-version test did not test the patch; later pinned check passes while publication
  remains forthcoming. The defect does not become an engine data-loss incident.
- Quarry: missing measurement configuration is distinguished from a code regression; later review
  is accepted without pretending a manifest improved performance. Mei's task remains bounded.
- Company practices: written staffing changes, standup excerpts not being attendance logs, the
  proposed replay checklist and its applicability exceptions, and Alex Chen's leave remain present.

The earlier concern about policy loss did not recur in this run. Source-read versus published
checkpoint offset ambiguity is also retained. These successes should replace assumptions that the
new run necessarily has the old omissions. They do not establish deterministic retention: the same
first 18 records produced a different policy outcome in the earlier pilot.

Two important weaknesses remain:

**Compound questions and repetition.** The Anchor ownership entry carries historical ownership,
pairing scope/date, technical review, delivery coordination and Leo's contribution in one paragraph.
Loom and Relay similarly group independently changing responsibilities. The restart incident is
repeated across Anchor defect/callback entries and Harbor dependency/acceptance entries. Each copy
is supported now, but later revisions must keep several accounts coherent. Seventy saved versions
prove history exists; they do not prove the next update will preserve every qualification.

**A real cross-project signal was lost from State.** S106 says Ben's skew generator helped Ilya
find an allocation pattern in his synopsis update. The second-batch repair explicitly withdrew the
Cedar addition because that source did not name or bind Cedar. The withdrawal is justified for that
specific owner; however, the narrower supported relationship (Ilya used Ben's generator and found
an allocation pattern) does not appear elsewhere in final State. S107's warning that probability
rounding can erase the generator's long tail is likewise absent. This matters for the requested
people/project relationship map and research evolution, even though it does not hurt these 13 QA.
It is a representation omission, not deletion of the underlying Evidence. Do not infer that simply
relaxing identity/binding validation would be the right repair.

## Learning quality

Learning froze its view at record 67, before the final 11 records. It should not be faulted for
failing to use the later pinned Tidal success or July 17 restart outcome. All four hypotheses
performed one Search and produced Investigations rather than unsupported learned facts.

The hypotheses are reasonable, but their allocation and strength limit value:

1. Does migration timing/count/state-transfer cost explain the Loom tail?
2. Does queue-length switching perform worse than minimum-dwell or processing-cost policies?
3. Does cancellation-safe handoff eliminate callbacks and reduce transition-related latency?
4. Do complete artifacts/configuration/receiving handoffs yield fewer invalid acceptance runs?

The first three are distinct questions but spend three quarters of discovery on the same technical
cluster and need largely unavailable comparison data. They extend research questions the sources
already articulate; they are not yet new established organizational knowledge. The fourth is the
most relevant cross-project pattern, but it asks a stronger comparative question than simply
recognizing that missing context repeatedly blocked review. Failure to establish “fewer invalid
runs” should not be confused with absence of the narrower observed recurrence.

Keeping these unresolved was sound. Zero learned writes is not itself a failure. However, this run
has not demonstrated that Learning reliably selects diverse, useful patterns or produces valuable
learned conclusions. Nine model calls yielded four open Investigations, including overlapping ones;
that is a modest demonstrated semantic return, despite successful concurrent scheduling.

## What this run does and does not establish

The saved answers demonstrate strong baseline comprehension and temporal discipline on these
questions. All QA made zero Search calls and answered from bootstrap context. Learning's four
State-history searches do not establish that QA can discover missing source Evidence under hard
retrieval conditions. Fixed identities remove another major real-company difficulty.

Proceeding to the larger demo remains reasonable. Preserve these findings as evaluation criteria:
answer completeness, retention of qualifications through independent changes, cross-project
signals such as Ilya/Ben, and useful diversity in Learning. Do not treat the successful runtime or
correct headline answers as proof that the richest possible company representation is achieved.

Machine-readable manual adjudication:
`artifacts/evaluation/rook-background-78-v1/semantic-adjudication-v1.json`.
Evidence: final-state.json, learning-jobs.json, physical-007 withdrawal, source records S106/S107,
N019/S125, S027/S028/J012, and the immutable operation QA receipts in the run directory.
