# Live Evidence navigation comparison — 2026-09-21

Result: live mechanics and trigger-update accuracy passed; efficiency failed and sufficient passage
expansion was not demonstrated. Do not qualify this as a successful optimization or resume bulk Alpen.

## Frozen run

Private bundle: `~/fyralis-company-trial-alpen/evidence-navigation-live-20260921-01`.
Fresh PostgreSQL clone `fyralis_alpen_navigation_20260921_01` of paused run5; baseline566 State versions,
zero Goals,75 batches. Same original ordinal21 records2 and4 as the saved selection canary; reassessment
routes are new and isolated. GPT-5.6-sol/medium, native v104, one physical provider invocation,300-second
timeout. Preflight SHA256 `9d49afc807c87b8fe73125629e234bf1b8550a3a0973f926e594264c1a17c591`.
Code and migrations frozen with a verified manifest; no repair/retry invocation. Runtime differences
from baseline include the navigation files, proof scripts, historical receipt reader and unrelated
Scientific Learning prompt rollback; this run did not invoke Learning.

## Observations

| Metric | Saved baseline | Navigation |
|---|---:|---:|
| Provider seconds |178.687|179.348|
| Reported input |259,259|345,103|
| Cached input |213,632|295,424|
| Uncached input |45,627|49,679|
| Output |3,783|3,604|
| Tool calls |3|5|

Tools: identity application → Search → Evidence read → investigation lookup → State staging.
One staging attempt settled; two State versions, one author-owned inferred Goal and one investigation
published. The investigation asks whether the four-operator proposal was accepted or changed. Trigger
claims preserve staging-only delivery, continuing nonblocking testing, optional ArgoCD sync, the
four-operator proposal including one internal, difficulty reaching five independent operators within
one-to-two months and follow-on expansion. No company approval or production readiness was invented.

The live Search query differed from the baseline and selected three different records. Their15,586
source characters were delivered as1,089 preview characters and one1,400-character transcript read:
84.03% less source text, excluding metadata/schema overhead. Exact source slicing verified. This is
not a controlled estimate of navigation-only savings: query/results and investigation behavior varied.
Total input rose33.11%, uncached input8.88%, latency0.37%. Additional read/investigation rounds are
consistent with extra cumulative input, but this single comparison cannot isolate each contribution.

## Quality limitation

The model requested transcript characters1500–2900. The range begins and ends within a sentence.
It then stopped reading. Immediately following material discusses alignment still being unresolved,
a possible five-operator configuration and security/complexity tradeoffs. The saved trigger claims
remain accurate, and approval remained explicitly unresolved; however, the model did not inspect the
rest of this relevant exchange. A read tool being available did not establish sufficient reading.

The top-three lexical line previews also missed that later discussion. This supports a narrow next
experiment: return complete dialogue/paragraph boundaries around requested spans, expose clear
continuation locations and improve navigation to the surrounding exchange. It does not justify
forcing full documents or claiming chunking alone guarantees understanding. No such runtime repair
or further paid run was performed in this bounded comparison.

## Durable verification and lifecycle

Exact two reassessment routes published, one completed batch, expected trigger accounting, no Goal
rejection. Replay with a zero-call provider returned the completed batch and left State, Goals,
investigations and call-budget fingerprints unchanged. Frozen code hashes verified. Original run5
remains566 State versions, zero Goals and no active connections at closeout.

Added private frozen inputs/runtime/receipts and public `artifacts/evidence-navigation-live-20260921/
verification.json`, this report and lifecycle records. No application/schema/configuration changes,
no retired runtime path, no bulk resume. All prior receipts and failed qualification findings preserved.
Current/journey updated; reusable lesson added. No new architectural decision was made, so decisions
is unchanged. TODO records the failed live gate and specific next qualification work.
