# Evaluator-only company story: Rook Systems

Do not expose this document to the system under test. The source records, not this omniscient
narrative, determine which assertions are answerable at each cutoff. All people and companies here
are fictional. Dates, measurements and technical properties describe this fictional system only.

## The company on July 1

Rook Systems has 25 employees across London, Berlin and the US East Coast. The product continuously
maintains SQL results over telemetry streams. Customers want fresh operational dashboards without
building a separate stream processor, serving database and cache invalidation layer. Rook's small
team is simultaneously doing database systems research, shipping a usable product and operating it.

Juniper Fleet, a warehouse-robotics operator, is evaluating whether Rook can explain fleet anomalies
while the incident is still happening. Its replay is bursty: one busy facility can dominate keys.
Customer engineer Morgan Bell wants reliable recovery more than an impressive median benchmark.
Tidal Instruments, an industrial-sensor company, already uses a narrow hosted evaluation. Its SDK
pagination fix and dashboard labels matter to it even when Juniper consumes most leadership attention.

The early target is a July 24 Juniper shadow pilot. Shadow means mirrored input and isolated output,
with no customer operational decisions reading Rook results. A single-region, bounded-query pilot
does not establish general availability, arbitrary-query performance or multi-region correctness.
The initial planning targets are p99 query latency below 250 ms on the agreed replay, freshness below
two seconds, and no observed duplicate result rows in the prescribed restart acceptance checks.
Passing those checks is evidence about those checks, not a universal exactly-once guarantee.

## Twenty-five people with different jobs and incentives

| Person | Role | Operational texture and trajectory |
| --- | --- | --- |
| Elena Markovic | CEO/cofounder | Needs a credible customer milestone; asks for a usable demonstration but later corrects sales language herself. |
| Jonah Reed | CTO/cofounder | Sponsors the engine architecture, asks what tests actually establish; technical sponsor is not every workstream's delivery owner. |
| Mina Patel | Engineering manager | Controls staffing and handoff dates; refuses to treat helpful review comments as ownership changes. |
| Farah Qureshi | Research lead | Owns Loom's research decision, tolerates a negative result, protects Ilya's longer-horizon work. |
| Priya Nair | Staff distributed-systems engineer | Initially leads Anchor; lends expertise to Loom cancellation/recovery, while Evan takes Anchor delivery ownership. |
| Evan Brooks | Storage engineer | Starts on Quarry, assumes Anchor delivery; retains a small Quarry review obligation without doing every task. |
| Luis Ortega | Query-runtime engineer | Integrates Loom, later becomes acting Harbor engineering owner during Alex Chen's leave, then hands ownership back. |
| Alex Chen | Integrations engineer | Harbor engineering owner, planned August leave, returns to a changed scope. Native handle `achen`. |
| Alex Morgan | SDK engineer | Owns Relay Python SDK; native handle `amorgan`. An unqualified “Alex” cannot safely be bound to either person. |
| Ilya Sokolov | Research scientist | Investigates Cedar join synopses; a manuscript submission is not a product release or accepted paper. |
| Ben Okafor | Research scientist | Authors adaptive switching experiments, retracts an over-broad speedup interpretation after a harness correction. |
| Sara Kim | Research engineer | Owns Lens evaluation reproducibility; her evidence-quality work initially looks like a launch delay. |
| Nikhil Rao | Performance engineer | Investigates tails and key skew; acts as measurement reviewer, not research lead. |
| Mei Tan | Data/connector engineer | Owns input fixtures and timestamps; knows customer capture gaps that others mistake for engine lag. |
| Tomas Silva | SRE | Owns named pilot rollback execution; distinguishes engine tests from operational readiness. |
| Zoe Hart | SRE/security engineer | Owns administrative isolation controls and a restricted trace finding; not the pilot feature's general owner. |
| Leo Martins | Platform engineer | Handles on-call and deployment work; diagnostic involvement is not a transfer of the feature roadmap. |
| Hana Park | Quality/fault-injection engineer | Owns restart acceptance tests and evidence of failures, not approval of every commercial claim. |
| Oscar Diaz | Frontend engineer | Builds Harbor freshness badges and dependency warnings; ships some independent console work without fanfare. |
| Sofia Laurent | Product designer | Negotiates how uncertainty appears in the console; receives customer feedback through Grace. |
| Noah Williams | Product manager | Maintains pilot scope and success criteria; owns the product decision, distinct from engineering execution. |
| Bea Collins | Developer experience/docs | Maintains runbooks and SDK examples; a documentation task can remain open after code is Done. |
| Grace Liu | Solutions engineer | Runs the customer relationship day to day, records explicit customer acceptance and owns customer-side enablement coordination. |
| Victor Allen | Enterprise sales | Uses “live” too broadly once, accepts a correction; no demonstrated authority to waive engineering gates. |
| Camille Dubois | Operations/people/finance | Coordinates ordinary staffing, expenses and an equipment problem; her administrative approval does not ship a feature. |

## Work that overlaps without becoming one project

- **Harbor:** Juniper pilot and its console experience. Noah owns product scope, Alex Chen engineering
  delivery; Luis temporarily substitutes in August. It depends on Anchor acceptance, validated replay
  inputs, access controls and operational runbooks. Loom becomes optional, then explicitly stays off.
- **Anchor:** durable checkpoint/replay path. Priya initially owns delivery; Evan takes that role on
  July 16. The epoch fix being merged or its Jira ticket being Done does not mean pilot acceptance.
- **Loom:** adaptive operator scheduling under workload changes. Farah owns research direction; Ben
  experiments, Luis integrates, Sara/Nikhil measure. Its attractive early result is narrowed and its
  production inclusion is rejected for this pilot. Research continues after the release decision.
- **Lens:** replay/evaluation provenance. Sara owns it, Mei provides capture manifests, Nikhil reviews
  timing and distributions. It supplies a shared acceptance dependency across otherwise distinct work.
- **Quarry:** cold-tier compaction. Evan initially drives it; some execution moves to Mei while Evan
  prioritizes Anchor. A small fix ships; a later quota failure has a different cause.
- **Relay:** Python SDK and examples. Alex Morgan owns code, Bea examples, Grace customer validation.
  It has an independent useful delivery to Tidal, plus a later compatibility regression.
- **Cedar:** Ilya's join-synopsis research thread, protected by Farah. Useful technical exchange with
  Loom does not make Cedar a Harbor release dependency.

## Two-month spine

### July 1–3: the attractive plan and its boundaries

Noah's pilot note separates engineering owner, product owner and customer enablement. A minor Relay
fix and a console label change proceed alongside it. A customer deletion question enters a thread
but does not receive a complete answer. This requirement disappears from daily discussion for weeks;
it must remain recoverable rather than becoming falsely resolved.

### July 6–10: a promising result becomes a measurement problem

Ben posts “41%” for Loom after a replay experiment. The number is a local compute-stage reduction,
not an end-to-end latency result. Sara discovers that the harness excluded decode and used different
warm-up handling across modes. She initially suspects caching; that explanation remains a hypothesis.
The corrected balanced replay yields about 7% median improvement with ±6 percentage-point variation
across five seeds. No p99 or production-wide win follows. Farah pauses the claim, not the research.

The shared operational problem appears in several forms: Anchor restart checks lack an explicit
epoch-reset fixture; Relay customer checks use an old client; Quarry measurements omit the storage
tier setting. These are separate acceptance cases, with different work owners. Slack, standup and
Jira repetitions of the same case remain one evidentiary origin, not three successful comparisons.

### July 13–17: workload reality and a staffing change

Mei's Juniper replay contains 92% of events on one facility key. Nikhil measures p99 740 ms with
Loom's adaptive path and 310 ms on fixed scheduling, on this capture. Both exceed the original
250-ms goal. Ben suspects switching overhead; Priya identifies cancellation/epoch handling as a
possible interacting mechanism. Neither explanation is yet a proved sole cause.

Mina lends Priya to Loom/Anchor boundary diagnosis and names Evan Anchor delivery owner from July 16.
This is not a company reorganization and does not make Priya the Loom research lead. Evan asks Mei
to carry one Quarry task; she accepts that task, not all of Quarry. The actual receiving acknowledgments
matter more than a roster page that is updated later.

### July 20–24: “merged,” “ready,” and “live” diverge

A restart canary repeats committed output after a stale acknowledgment crosses an epoch boundary.
The isolated test is stopped. No source reports customer production data loss. Anchor's patch is
merged and its narrow implementation issue closed; acceptance and the runbook remain open.
Mina and Noah move the pilot to August 7 and exclude adaptive scheduling. The July 24 event becomes
an internal demonstration with a canned replay. Victor calls it “live” in a sales thread; Grace and
Elena explicitly correct the term. That mistake is not evidence of a secret production launch.

“Priya is on Loom now” produces a clarification: the loan is time-bounded diagnosis, Farah still
leads research, and Evan now owns Anchor delivery. Source proximity and mention frequency are poor
substitutes for role semantics.

### July 27–31: a narrow fix earns evidence, not universal certainty

Restart tests first fail, then pass after epoch fencing and a corrected fault-injection sequence.
One July 24 standup excerpt only becomes available July 28 because its recorder upload stalled.
An old planning note still mentions July 24. Its later availability does not supersede the newer
scope decision. Bea fixes a runbook omission rather than changing the engine.

Lens's improved manifests help two acceptance reruns. Relay ships its pagination fix to Tidal.
Quarry's small idle-buffer fix also passes. These quiet successes prevent “everything is blocked”
from being a reasonable reconstruction of the company.

### August 3–7: a deliberately limited customer milestone

Hana records zero duplicates in 30 prescribed restart runs; Tomas completes a rollback drill. Noah
and Grace obtain explicit acceptance for a single-region, read-only shadow pilot using fixed
scheduling, with one hot-key query outside the latency acceptance set and disclosed to the customer.
This is a negotiated scope change, not a retroactive claim that every original target was met.
On August 7 the mirrored feed is enabled. No production operational dashboard switches to Rook.

Priya's temporary diagnosis loan ends. Evan keeps Anchor delivery ownership. No automatic handback
is inferred merely because the temporary loan is over.

### August 10–14: different names, different ownership, an old requirement returns

Alex Chen is on planned leave August 10–21. Mina explicitly appoints Luis acting Harbor engineering
owner. Alex Morgan continues Relay work throughout. A Slack reference to “Alex's branch” lacks enough
context to resolve; the fixture never secretly supplies an omniscient answer.

Juniper asks again about deletion. Rook can stop replaying a quarantined capture and expires one cache
after 24 hours, but full backup purge timing is not established. Grace records the question instead
of promising 24-hour deletion everywhere. The evidence supports a consequential open question.

### August 17–21: the tempting pattern gets exceptions

The early cases suggest that explicit input manifests and a named receiving reviewer are associated
with fewer acceptance reruns. Later work tests the limits: Quarry fails despite complete inputs
because an object-store quota is exhausted; Relay fails with complete inputs due to a client-version
regression; a tiny console correction succeeds without the formal manifest because it has no replay
acceptance surface. Comparable populations and alternative mechanisms matter.

A restricted security thread identifies tenant-name exposure in diagnostic trace metadata in a
staging-only tool. A separate public note says trace sharing is paused pending review. General staff
can know the pause, not the confidential finding's details. Neither record reports production data
exfiltration. Loom stays off in the customer pilot despite a better isolated experiment.

### August 24–31: handbacks, conditional acceptance and unfinished work

Alex Chen returns August 24; Luis retains acting ownership through the August 25 acceptance review,
then explicitly hands back August 26. Grace records Juniper's August 28 acceptance of the agreed
shadow-pilot scope, not general availability or a signed purchase. A multi-region rollout and the
complete deletion answer remain unresolved at the end of August.

Loom's fixed-versus-adaptive investigation continues without a production promotion. Cedar's draft
is submitted for a workshop, with no acceptance result. Tidal confirms its SDK fix works. Camille's
equipment and expense work ends without becoming a strategic company pattern.

## Deliberate non-findings

There is no justified employee productivity ranking, inferred burnout diagnosis, universal ownership
rule, proven company-wide causal law, GA launch, signed Juniper purchase, multi-region qualification,
complete backup deletion guarantee, Cedar paper acceptance, or customer production data-loss event.
Absence of these claims is part of correct company understanding.

## The narrative is not the answer key

Questions and source references specify narrower, time-scoped assessable claims. Explanations in this
document that are not supported by the permitted sources are author context only. Reviewers must
prefer the exact source record over an elegant narrative, and must preserve plausible alternative
interpretations where the evidence remains ambiguous.
