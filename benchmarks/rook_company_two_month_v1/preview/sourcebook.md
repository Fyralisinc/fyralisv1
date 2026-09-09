# Rook sourcebook — human inspection only

Fictional source excerpts. Duplicate rendering of `sources/*.jsonl`; do not ingest both.

Ordered by availability, not retroactively reordered by the date a late report describes.

## N001 · notion · People / who to ask

Source update: 2026-07-01T08:00:00Z · Available: 2026-07-01T08:00:00Z · Author: Camille Dubois

Access: company · Item: people-directory · Revision: 1

# People / who to ask
Updated July 1 by Camille. 25 employees. Please use handles in staffing notes: Alex Chen is @achen;
Alex Morgan is @amorgan. The display name "Alex" is not unique. Email is handle@rook.example.
Most engineering coordination happens at 09:30 UTC; rotating representatives attend, not everyone.
The company is distributed across London, Berlin and the US East Coast; recorded standup excerpts
are posted for people whose local morning is later. Excerpts omit routine turns and are not attendance logs.

- U01 | @elena | Elena Markovic | CEO / cofounder
- U02 | @jonah | Jonah Reed | CTO / cofounder
- U03 | @mina | Mina Patel | Engineering manager
- U04 | @farah | Farah Qureshi | Research lead
- U05 | @priya | Priya Nair | Staff distributed-systems engineer
- U06 | @evan | Evan Brooks | Storage engineer
- U07 | @luis | Luis Ortega | Query-runtime engineer
- U08 | @achen | Alex Chen | Integrations engineer
- U09 | @amorgan | Alex Morgan | SDK engineer
- U10 | @ilya | Ilya Sokolov | Research scientist
- U11 | @ben | Ben Okafor | Research scientist
- U12 | @sara | Sara Kim | Research engineer / evaluation
- U13 | @nikhil | Nikhil Rao | Performance engineer
- U14 | @mei | Mei Tan | Data / connector engineer
- U15 | @tomas | Tomas Silva | SRE
- U16 | @zoe | Zoe Hart | SRE / security
- U17 | @leo | Leo Martins | Platform engineer
- U18 | @hana | Hana Park | Quality / fault injection
- U19 | @oscar | Oscar Diaz | Frontend engineer
- U20 | @sofia | Sofia Laurent | Product designer
- U21 | @noah | Noah Williams | Product manager
- U22 | @bea | Bea Collins | Developer experience / documentation
- U23 | @grace | Grace Liu | Solutions engineer
- U24 | @victor | Victor Allen | Enterprise sales
- U25 | @camille | Camille Dubois | Operations / people / finance

## N002 · notion · Harbor / pilot working agreement

Source update: 2026-07-01T08:20:00Z · Available: 2026-07-01T08:20:00Z · Author: Noah Williams

Access: company · Item: harbor-agreement · Revision: 1

# Harbor: Juniper shadow pilot, working agreement
Target: July 24, conditional on acceptance. Customer contact: Morgan Bell at Juniper Fleet.
Alex Chen owns engineering delivery. Noah owns scope and acceptance wording. Grace coordinates the
customer feed. Jonah sponsors the architecture. This is mirrored telemetry into isolated Rook output;
Juniper's operational dashboards keep their existing backend. One region, selected SQL queries.

Initial targets: p99 below 250 ms on the agreed captured workload, result freshness below 2 s, and
zero duplicate result rows observed in the agreed restart sequence. We still owe Hana the sequence.
Anchor provides replay/checkpoint recovery. Lens provides a reproducible capture and run manifest.
Loom is an option if its tail behavior is acceptable, not a contractual feature. The console needs
an honest freshness badge and a visible warning when the feed is paused. No multi-region or GA claim.
Tomas is proposed for rollback; ask him to accept before calling the runbook complete.
Open: data retention/deletion wording and which customer traces we may keep for debugging.

## T001 · standup · Engineering coordination / excerpt

Source update: 2026-07-01T09:45:00Z · Available: 2026-07-01T09:45:00Z · Author: Mina Patel

Access: company · Item: T001 · Revision: 1

[09:31] Mina: Quick integration round. This recording is excerpts; don't use it as attendance.
[09:32] Alex Chen: Harbor feed adapter compiles. Today is paused-state wiring. Need Mei's capture shape.
[09:33] Mei: I'll send a sample, not the full customer capture yet. Time fields are not all UTC upstream.
[09:34] Sara: Please retain the offset in the source timestamp. We can normalize without erasing it.
[09:35] Noah: July 24 remains conditional. I'll put the actual gates in the pilot note.

## S001 · slack · #general

Source update: 2026-07-01T10:05:00Z · Available: 2026-07-01T10:05:00Z · Author: Elena Markovic

Access: company · Item: S001 · Revision: 1

July plan is up. I'd like Juniper to see something useful on the 24th, not another architecture deck.
Noah's scope note is the reference. If a gate looks fictional, say so this week please.

## S002 · slack · #proj-harbor

Source update: 2026-07-01T10:18:00Z · Available: 2026-07-01T10:18:00Z · Author: Alex Chen

Access: company · Item: S002 · Revision: 1

I've got Harbor engineering. @noah owns what we promise; @grace owns scheduling with Morgan.
Today: wire the feed-paused state into the console. The freshness label is currently a cheerful lie.

## J001 · jira · HBR-12 / customer mirror feed

Source update: 2026-07-01T11:00:00Z · Available: 2026-07-01T11:00:00Z · Author: Alex Chen

Access: company · Item: J001 · Revision: 1

Issue HBR-12 — Connect Juniper mirror feed to isolated output
Assignee: Alex Chen. Status: To Do. Parent: Harbor pilot.
Acceptance: selected queries visible in console; feed pause visible; no operational dashboard route.
Blocked by Anchor restart acceptance and the customer replay manifest. July 24 is the planning target,
not a release authorization. Noah owns scope questions; Grace owns the customer-side enablement time.

## S003 · slack · #office

Source update: 2026-07-01T13:22:00Z · Available: 2026-07-01T13:22:00Z · Author: Camille Dubois

Access: company · Item: S003 · Revision: 1

Berlin monitor order finally arrived. One box contains two stands and no screen. If you're borrowing
the meeting-room monitor, leave the HDMI dongle there; Sofia has a customer session tomorrow.

## T002 · standup · Engineering coordination / excerpt

Source update: 2026-07-02T09:45:00Z · Available: 2026-07-02T09:45:00Z · Author: Mina Patel

Access: company · Item: T002 · Revision: 1

[09:31] Alex Morgan: Empty-page cursor bug reproduced in Tidal's notebook. SDK only, small patch today.
[09:32] Bea: I'll keep the weird empty page in the docs example. It looks useless until you remove it.
[09:33] Priya: Anchor reset test still needs a precise sequence. I have code, not acceptance yet.
[09:34] Tomas: Please don't make "restart until happy" the runbook.
[09:35] Grace: Customer session later; bringing the stale badge design. No new pilot promise.

## J002 · jira · REL-17 / cursor after empty page

Source update: 2026-07-02T10:20:00Z · Available: 2026-07-02T10:20:00Z · Author: Alex Morgan

Access: company · Item: J002 · Revision: 1

Issue REL-17 — Cursor advances after empty page when has_more is true
Assignee: Alex Morgan. Status: In Progress. Customer: Tidal Instruments.
Repro attached from their notebook. Patch must preserve the empty-page case in the example. This is
an SDK iterator issue, not a streaming engine data-loss report. Bea to review example wording.

## S004 · slack · #customer-juniper

Source update: 2026-07-02T11:04:00Z · Available: 2026-07-02T11:04:00Z · Author: Grace Liu

Access: company · Item: S004 · Revision: 1

Morgan asked: if they delete a captured replay, how long until it's gone from caches AND backups?
I said I'd check. Have not given them a number. Link this to the pilot questions please.

## S005 · slack · #customer-juniper

Source update: 2026-07-02T11:26:00Z · Available: 2026-07-02T11:26:00Z · Author: Mei Tan

Access: company · Item: S005 · Revision: 1

I can stop future replay jobs selecting it. Backup lifecycle isn't mine. @zoe can we get the actual
policy rather than infer it from the worker TTL?

## N003 · notion · Engineering / July allocation

Source update: 2026-07-02T13:10:00Z · Available: 2026-07-02T13:10:00Z · Author: Mina Patel

Access: company · Item: july-allocation · Revision: 1

# July allocation
Anchor — Priya driving; Evan reviewing storage changes. Quarry — Evan driving.
Loom — Farah research decision, Ben experiments, Luis engine integration; Sara/Nikhil evaluation.
Lens — Sara, with Mei on capture manifests. Harbor — Alex Chen engineering, Noah product.
Relay — Alex Morgan SDK, Bea examples, Grace customer check. Cedar — Ilya; Farah protects two
uninterrupted research days each week. Cedar is not on the Harbor release checklist.

Hana owns fault-injection acceptance, not the feature implementations. Tomas/Leo own operational
readiness tasks. Zoe reviews isolation. Oscar and Sofia own the console work. Help on another team's
ticket does not automatically change the delivery owner; put staffing changes in writing.
Alex Chen plans leave August 10–21. We will name coverage closer to the date.

## S006 · slack · #proj-relay

Source update: 2026-07-02T15:15:00Z · Available: 2026-07-02T15:15:00Z · Author: Alex Morgan

Access: company · Item: S006 · Revision: 1

Tidal's pagination bug is real. We reuse the cursor after an empty page even when has_more=true.
Small SDK patch, no engine change. Bea, can you keep the empty page in the example? It's the point.

## T003 · standup · Engineering coordination / excerpt

Source update: 2026-07-03T09:45:00Z · Available: 2026-07-03T09:45:00Z · Author: Mina Patel

Access: company · Item: T003 · Revision: 1

[09:31] Oscar: Grey paused badge survives a reload now. The timestamp is still browser time, fixing that.
[09:32] Sofia: Keep the words; colour alone didn't work with Morgan yesterday.
[09:33] Ilya: Cedar uniform-key run finished. Cost of updating the synopsis isn't negligible.
[09:34] Farah: Put that cost on the same plot, please. No Harbor integration work for Cedar this week.
[09:35] Camille: Monitor mystery continues. Use the meeting room until the replacement shows up.

## S007 · slack · #design

Source update: 2026-07-03T10:02:00Z · Available: 2026-07-03T10:02:00Z · Author: Sofia Laurent

Access: company · Item: S007 · Revision: 1

Oscar and I tried amber for stale and grey for paused. Grace says Morgan reads both as "broken".
Keeping the words as well as colour. The badge needs to say what time the last result represents.

## J003 · jira · ANC-41 / restart acceptance recipe

Source update: 2026-07-03T13:00:00Z · Available: 2026-07-03T13:00:00Z · Author: Priya Nair

Access: company · Item: J003 · Revision: 1

Issue ANC-41 — Define checkpoint restart acceptance inputs
Assignee: Priya Nair. Status: In Progress.
Hana needs the epoch reset point and source rewind behavior before she can accept the test. Current
attachment only says "restart three times". Linked dependency for Harbor. Do not close on patch merge.

## S008 · slack · #research

Source update: 2026-07-03T14:45:00Z · Available: 2026-07-03T14:45:00Z · Author: Ilya Sokolov

Access: company · Item: S008 · Revision: 1

Cedar note: the uniform-key plot is boring in a useful way. The update cost isn't free though.
I am not volunteering this prototype as a replacement join path for Harbor.

## S104 · slack · #proj-anchor

Source update: 2026-07-03T15:12:00Z · Available: 2026-07-03T15:12:00Z · Author: Priya Nair

Access: company · Item: S104 · Revision: 1

The recovery doc says "last offset" in three places and means two different things. Source read
offset vs published checkpoint offset. Renaming the local variables before I stare at this again.

## T004 · standup · Engineering coordination / excerpt

Source update: 2026-07-06T09:45:00Z · Available: 2026-07-06T09:45:00Z · Author: Mina Patel

Access: company · Item: T004 · Revision: 1

[09:31] Ben: Adaptive compute-stage run looks faster. I'll post the notebook with the scope attached.
[09:32] Luis: Fixed baseline stays runnable. I haven't connected the adaptive flag to Harbor.
[09:33] Sara: I want to inspect where the two timers start before we discuss percentages.
[09:34] Hana: ANC-41 still has no reset point. That's the thing blocking my acceptance run.
[09:35] Priya: Mine to fill in. I'll stop referring to Tuesday's shell history as documentation.

## S009 · slack · #research

Source update: 2026-07-06T10:16:00Z · Available: 2026-07-06T10:16:00Z · Author: Ben Okafor

Access: company · Item: S009 · Revision: 1

Loom exp12: 41% lower time in the local compute stage 🎉 notebook is up. I'd love a second pair of
eyes before this grows legs. Still synthetic balanced keys, not Morgan's bursty capture.

## S010 · slack · #research

Source update: 2026-07-06T10:41:00Z · Available: 2026-07-06T10:41:00Z · Author: Farah Qureshi

Access: company · Item: S010 · Revision: 1

Promising enough to inspect. Please keep "compute stage" attached to the number. Luis, don't flip
the Harbor flag from this. Sara gets first refusal on the harness.

## S105 · slack · #dev-infra

Source update: 2026-07-06T12:50:00Z · Available: 2026-07-06T12:50:00Z · Author: Leo Martins

Access: company · Item: S105 · Revision: 1

Linux arm runner is queued behind Cedar. I can borrow the spare at 14:00 but please don't cancel
Ilya's six-hour job to run a three-minute lint check. x86 queue is free.

## N004 · notion · Loom / experiment log 12

Source update: 2026-07-06T14:00:00Z · Available: 2026-07-06T14:00:00Z · Author: Ben Okafor

Access: company · Item: loom-exp-12 · Revision: 1

# Experiment 12: adaptive operator choice
Local result: 41% lower compute-stage elapsed time on balanced synthetic events after warm-up.
Fixed and adaptive runs used the same query text. The harness paths are not yet reviewed by Sara.
This excludes ingest and network time. I have not measured the skewed Juniper capture or crash recovery.
The intuition is to switch away from an operator when its queue backs up, rather than pin a plan
for the life of the subscription. We need to count switching and cancellation costs, not just the
steady-state part between switches. Open question: should hysteresis use queue size or observed work?

## J004 · jira · QRY-31 / cold-tier readback measurement

Source update: 2026-07-06T15:00:00Z · Available: 2026-07-06T15:00:00Z · Author: Evan Brooks

Access: company · Item: J004 · Revision: 1

Issue QRY-31 — Measure cold-tier readback
Assignee: Evan Brooks. Status: Review.
First plot attached. Reviewer: Nikhil Rao, requested but not yet accepted. Run command/tier setting
missing from attachment. Expected output is an inspectable measurement, not necessarily a faster run.

## S011 · slack · #proj-anchor

Source update: 2026-07-06T16:05:00Z · Available: 2026-07-06T16:05:00Z · Author: Hana Park

Access: company · Item: S011 · Revision: 1

I can't run ANC-41 acceptance from "restart a few times". Which epoch do I interrupt, and should the
source offsets rewind? Need an input manifest and a receiving reviewer, not another screenshot.

## T005 · standup · Engineering coordination / excerpt

Source update: 2026-07-07T09:45:00Z · Available: 2026-07-07T09:45:00Z · Author: Mina Patel

Access: company · Item: T005 · Revision: 1

[09:31] Sara: First harness difference: one path includes decode, the other doesn't. Looking at warm-up too.
[09:32] Ben: OK. The 41% message says compute stage but people may still read it as end-to-end.
[09:33] Farah: We'll correct the interpretation with the corrected run. Don't delete the old result.
[09:34] Nikhil: Quarry plot also needs its tier setting. Different problem, same missing run context.
[09:35] Evan: I'll recover the exact command rather than guess SSD from the timing.

## J005 · jira · LNS-22 / align exp12 timers

Source update: 2026-07-07T10:00:00Z · Available: 2026-07-07T10:00:00Z · Author: Sara Kim

Access: company · Item: J005 · Revision: 1

Issue LNS-22 — Make fixed/adaptive timing paths comparable
Assignee: Sara Kim. Status: In Progress.
Fixed path times decode; adaptive timer begins after decode. Warm-up handling also differs. Cache
effect still only suspected. Re-run balanced capture after alignment; retain exp12's original output.

## S012 · slack · #proj-lens

Source update: 2026-07-07T11:20:00Z · Available: 2026-07-07T11:20:00Z · Author: Sara Kim

Access: company · Item: S012 · Revision: 1

exp12 paths aren't equivalent: fixed includes decode in the timer, adaptive starts after it. Also
looking at warm-up/cache interaction. Cache is a suspicion, not the explanation yet.

## S013 · slack · #proj-relay

Source update: 2026-07-07T13:12:00Z · Available: 2026-07-07T13:12:00Z · Author: Grace Liu

Access: company · Item: S013 · Revision: 1

Tidal tried the pagination build but their notebook still imports 0.8.2 from another environment.
That run doesn't test the patch. Holding the customer check until Alex M sends a pinned example.

## S014 · slack · #proj-quarry

Source update: 2026-07-07T16:20:00Z · Available: 2026-07-07T16:20:00Z · Author: Nikhil Rao

Access: company · Item: S014 · Revision: 1

QRY-31 plot has no tier setting. Was this all local SSD? If so it tells us nothing about cold-tier
readback. I can't sign off from this image. Evan is digging up the run command.

## T006 · standup · Engineering coordination / excerpt

Source update: 2026-07-08T09:45:00Z · Available: 2026-07-08T09:45:00Z · Author: Mina Patel

Access: company · Item: T006 · Revision: 1

[09:31] Mei: Capture collector missed five minutes. I can annotate the gap; I can't invent the events.
[09:32] Alex Chen: Does that mean freshness will look terrible?
[09:33] Mei: If you measure against wall time, yes. That doesn't make it engine processing lag.
[09:34] Grace: Tidal's SDK check also used the old environment yesterday. Repeating with a pinned example.
[09:35] Alex Morgan: I'll make it print its own version so we know which run we're discussing.

## S015 · slack · #proj-lens

Source update: 2026-07-08T10:30:00Z · Available: 2026-07-08T10:30:00Z · Author: Mei Tan

Access: company · Item: S015 · Revision: 1

Juniper capture is here, but 14:02–14:07 is missing at the collector. That's missing input, not five
minutes of engine lag. Writing the gap into the manifest instead of interpolating.

## S016 · slack · #random

Source update: 2026-07-08T12:06:00Z · Available: 2026-07-08T12:06:00Z · Author: Oscar Diaz

Access: company · Item: S016 · Revision: 1

Whoever labelled the last coffee "single-region availability" owes me a new keyboard.

## J006 · jira · ANC-41 / restart acceptance recipe

Source update: 2026-07-08T14:00:00Z · Available: 2026-07-08T14:00:00Z · Author: Hana Park

Access: company · Item: J006 · Revision: 1

Hana: blocked on explicit reset sequence, not on engineer availability. Priya added it this afternoon
and asked me to receive the rerun. I accept. Running tomorrow. This does not yet accept Anchor recovery.

## S017 · slack · #proj-anchor

Source update: 2026-07-08T15:50:00Z · Available: 2026-07-08T15:50:00Z · Author: Priya Nair

Access: company · Item: S017 · Revision: 1

Added the epoch reset sequence to ANC-41 and asked Hana to receive it. Sorry, my "same as Tuesday"
assumed everyone had the shell history. Let's not make that the interface.

## S106 · slack · #research

Source update: 2026-07-08T17:05:00Z · Available: 2026-07-08T17:05:00Z · Author: Ilya Sokolov

Access: company · Item: S106 · Revision: 1

@ben your skew generator helped find an ugly allocation pattern in my synopsis update. Different
algorithm but same lopsided input. Sending the plot tomorrow, too tired to trust tonight's axis labels.

## T007 · standup · Engineering coordination / excerpt

Source update: 2026-07-09T09:45:00Z · Available: 2026-07-09T09:45:00Z · Author: Mina Patel

Access: company · Item: T007 · Revision: 1

[09:31] Hana: Priya sent the reset sequence; I accepted the handoff. Running it today.
[09:32] Sara: Harness alignment nearly done. Cache is still just a hypothesis; decode difference is definite.
[09:33] Farah: Speedup claim paused, research not paused. Ben keeps the next experiment moving.
[09:34] Luis: Fixed scheduling remains default. No customer behavior changes from a notebook edit.
[09:35] Bea: Pinned SDK example goes to Grace after this. Twelve lines, nothing to install beyond the wheel.

## S018 · slack · #research

Source update: 2026-07-09T10:25:00Z · Available: 2026-07-09T10:25:00Z · Author: Farah Qureshi

Access: company · Item: S018 · Revision: 1

Pausing the exp12 speedup claim while Sara fixes measurement. Not cancelling Loom. Ben keeps the
hysteresis experiment; Luis should keep the fixed baseline runnable beside it.

## J007 · jira · REL-17 / cursor after empty page

Source update: 2026-07-09T13:00:00Z · Available: 2026-07-09T13:00:00Z · Author: Grace Liu

Access: company · Item: J007 · Revision: 1

Customer check paused: notebook still imports 0.8.2. Alex Morgan/Bea supplied a pinned example and
environment printout. Receiving reviewer: Grace, accepted. Repeating the check with the patch installed.

## S019 · slack · #proj-relay

Source update: 2026-07-09T14:00:00Z · Available: 2026-07-09T14:00:00Z · Author: Bea Collins

Access: company · Item: S019 · Revision: 1

Pinned example sent to Grace. It prints both installed version and cursor. No new docs platform,
just twelve lines people can paste into the environment they're actually using.

## S107 · slack · #research

Source update: 2026-07-09T16:20:00Z · Available: 2026-07-09T16:20:00Z · Author: Ben Okafor

Access: company · Item: S107 · Revision: 1

Please do. Mine generates one dominant key plus a long tail, seed in the filename. Don't use the
old notebook cell that rounds probabilities; it can accidentally drop the tail entirely.

## T008 · standup · Engineering coordination / excerpt

Source update: 2026-07-10T09:45:00Z · Available: 2026-07-10T09:45:00Z · Author: Mina Patel

Access: company · Item: T008 · Revision: 1

[09:31] Ben: Corrected run is much less exciting. Five seeds, numbers in the note this afternoon.
[09:32] Sara: Better a comparable small difference than a large timer difference.
[09:33] Evan: Quarry rerun command recovered. Sending with tier setting to Nikhil.
[09:34] Noah: Please hold any Loom number out of customer slides until Farah approves the wording.
[09:35] Victor: Removed that slide from today's draft. I'll point to the pilot scope instead.

## S108 · slack · #design

Source update: 2026-07-10T12:25:00Z · Available: 2026-07-10T12:25:00Z · Author: Oscar Diaz

Access: company · Item: S108 · Revision: 1

Console keyboard navigation PR ready. Tab order finally follows the visible order. Sofia can review
whenever there's a gap; it can ship independently of the feed adapter.

## N005 · notion · Loom / experiment log 12

Source update: 2026-07-10T14:00:00Z · Available: 2026-07-10T14:00:00Z · Author: Ben Okafor

Access: company · Item: loom-exp-12 · Revision: 2

# Experiment 12: corrected measurement, July 10
The earlier 41% result described a compute-stage measurement, not an end-to-end speedup. Sara found
decode excluded and unequal warm-up handling in the harness. Her early cache explanation remains
unconfirmed; the two implementation differences above are verified in the harness review.
On the corrected balanced replay, median improvement is 7%, with ±6 percentage-point variation
across five seeds. This is descriptive run variation, not a confidence interval. No p99 conclusion.
Do not reuse 41% in pilot material. Keep experimenting. Next: customer skew, switches during epoch
changes, and a fixed-scheduling baseline from the same capture manifest.

## S020 · slack · #research

Source update: 2026-07-10T14:12:00Z · Available: 2026-07-10T14:12:00Z · Author: Ben Okafor

Access: company · Item: S020 · Revision: 1

Corrected exp12 note is up: 7% median improvement, ±6 percentage points across five seeds, balanced
replay only. 41% was not end-to-end. Sara verified decode and warm-up differences; cache is unproven.

## S021 · slack · #research

Source update: 2026-07-10T14:19:00Z · Available: 2026-07-10T14:19:00Z · Author: Nikhil Rao

Access: company · Item: S021 · Revision: 1

Thanks for fixing it plainly. Also no tail result in that number. Juniper keys next week will be a
different test, not a sixth seed we average into this chart.

## J008 · jira · LNS-22 / align exp12 timers

Source update: 2026-07-10T15:00:00Z · Available: 2026-07-10T15:00:00Z · Author: Sara Kim

Access: company · Item: J008 · Revision: 1

Status: In Progress → Done. Assignee remains Sara Kim.
Timer and warm-up alignment committed. Corrected result: 7% median improvement, ±6 percentage-point
variation across five seeds on balanced replay. No p99 claim. See revised experiment note. Closing
this harness fix does not close Loom's research questions or qualify the customer workload.

## S123 · slack · #proj-harbor

Source update: 2026-07-10T15:40:00Z · Available: 2026-07-10T15:40:00Z · Author: Victor Allen

Access: company · Item: S123 · Revision: 1

I need something concrete for Juniper Monday. If we can't use 41%, can we at least say adaptive
is faster on our benchmarks? They're asking what distinguishes us from keeping their current stack.

## S124 · slack · #proj-harbor

Source update: 2026-07-10T16:02:00Z · Available: 2026-07-10T16:02:00Z · Author: Farah Qureshi

Access: company · Item: S124 · Revision: 1

I'd say we're testing adaptive execution, not that it wins. Seven percent with this run variation
is a weak basis for a sales claim. Show the live-result workflow and make the recovery plan concrete.
I know that is less punchy; I don't want Grace explaining a number we already know was misread.

## S022 · slack · #proj-quarry

Source update: 2026-07-10T16:10:00Z · Available: 2026-07-10T16:10:00Z · Author: Evan Brooks

Access: company · Item: S022 · Revision: 1

QRY-31 rerun attached with cold-tier setting and capture ID. Nikhil received it. The first attempt
wasn't a code regression; it was an unreviewable measurement.

## T009 · standup · Engineering coordination / excerpt

Source update: 2026-07-13T09:45:00Z · Available: 2026-07-13T09:45:00Z · Author: Mina Patel

Access: company · Item: T009 · Revision: 1

[09:31] Mei: Juniper hot-key capture is ready. Ninety-two percent on one facility. Customer says realistic.
[09:32] Nikhil: Running fixed and adaptive against exactly that distribution today.
[09:33] Ben: Could switching dominate? Let's measure; I won't normalize the keys first.
[09:34] Alex Chen: Harbor can use fixed. But if both miss the tail target, Noah needs that separately.
[09:35] Noah: Yes. Optional Loom and accepted latency scope are two different decisions.

## S023 · slack · #proj-lens

Source update: 2026-07-13T10:40:00Z · Available: 2026-07-13T10:40:00Z · Author: Mei Tan

Access: company · Item: S023 · Revision: 1

The Juniper burst is 92% one facility key. Please don't rebalance it to make the harness happier.
Morgan says that's a real shift change, not a bad customer sample.

## J009 · jira · LOM-28 / Juniper skew replay

Source update: 2026-07-13T11:00:00Z · Available: 2026-07-13T11:00:00Z · Author: Nikhil Rao

Access: company · Item: J009 · Revision: 1

Issue LOM-28 — Explain JF-9 tail with 92% single-key traffic
Assignee: Nikhil Rao. Status: In Progress. Research owner: Farah Qureshi.
Fixed p99 310 ms; adaptive p99 740 ms on this capture. Both exceed original 250-ms planning target.
Ben suspects switching cost. Need isolate from epoch/cancellation behavior before claiming cause.

## S109 · slack · #customer-tidal

Source update: 2026-07-13T12:12:00Z · Available: 2026-07-13T12:12:00Z · Author: Grace Liu

Access: company · Item: S109 · Revision: 1

Tidal asked why the example uses a list of all rows. Their notebook runs for hours. Bea, could we
show iterating and discarding instead? No rush before the cursor fix, but it's a fair point.

## S024 · slack · #research

Source update: 2026-07-13T15:15:00Z · Available: 2026-07-13T15:15:00Z · Author: Nikhil Rao

Access: company · Item: S024 · Revision: 1

Same capture, same timer: JF-9 p99 fixed 310 ms, adaptive 740 ms. Both miss 250. Ben's switch-cost
theory is plausible; I haven't isolated it. Full run command in Lens, not a production measurement.

## T010 · standup · Engineering coordination / excerpt

Source update: 2026-07-14T09:45:00Z · Available: 2026-07-14T09:45:00Z · Author: Mina Patel

Access: company · Item: T010 · Revision: 1

[09:31] Nikhil: JF-9 p99 310 fixed, 740 adaptive. Both outside the initial 250 goal on this run.
[09:32] Priya: I saw an ack after an epoch change. Don't know if it connects to this yet.
[09:33] Luis: Pair after lunch? I can show the cancellation ownership path.
[09:34] Sara: Replay recipe r3 later today. Include the unsuccessful run, not just the better one.
[09:35] Jonah: We need a mechanism before we call any one of these the root cause of the tail.

## S025 · slack · #proj-anchor

Source update: 2026-07-14T11:08:00Z · Available: 2026-07-14T11:08:00Z · Author: Priya Nair

Access: company · Item: S025 · Revision: 1

The cancellation callback can arrive after the epoch changes. I don't yet know if that explains
the tail or just the restart weirdness. Luis, can we walk through the ack lifetime after standup?

## J010 · jira · QRY-31 / cold-tier readback measurement

Source update: 2026-07-14T14:00:00Z · Available: 2026-07-14T14:00:00Z · Author: Nikhil Rao

Access: company · Item: J010 · Revision: 1

Status: Review → Done. Assignee remains Evan Brooks.
Accepted rerun with tier setting and capture ID. The initial handoff was missing configuration;
this result is now reviewable. No claim that a manifest alone improves cold-tier performance.

## N006 · notion · Lens / replay recipe r3

Source update: 2026-07-14T15:30:00Z · Available: 2026-07-14T15:30:00Z · Author: Sara Kim

Access: company · Item: replay-recipe · Revision: 1

# Replay recipe r3
Attach capture ID/checksum, key distribution, client version, tier setting, warm-up procedure and
epoch-reset sequence to acceptance requests. Link one receiving reviewer who has agreed to run it.
"Latest capture" is not a reproducible input. Mei can explain capture gaps; do not fill them with
zeroes and call it engine freshness. Timing runs include decode now.

This is a proposed acceptance checklist, not a claim that checklists prevent bugs. For a text-only
console change with no replay surface, say why fields are not applicable rather than inventing them.
The format is annoying today; I would rather have the five lines in the ticket than a new service.

## S026 · slack · #proj-lens

Source update: 2026-07-14T16:02:00Z · Available: 2026-07-14T16:02:00Z · Author: Sara Kim

Access: company · Item: S026 · Revision: 1

Recipe r3 is up. Capture, key distribution, version, tier, reset sequence, receiving human.
Use N/A where honest. This is meant to save reruns, not turn Oscar's typo fixes into research papers.

## T011 · standup · Engineering coordination / excerpt

Source update: 2026-07-15T09:45:00Z · Available: 2026-07-15T09:45:00Z · Author: Mina Patel

Access: company · Item: T011 · Revision: 1

[09:31] Priya: Pairing could use more than a spare hour. Cancellation and recovery touch the same boundary.
[09:32] Mina: I'll propose a bounded allocation change, with an explicit receiving owner for Anchor.
[09:33] Evan: I can consider it if QRY-32 gets a real implementer. Still want to review the storage part.
[09:34] Mei: One task is possible; the whole cold-tier roadmap isn't.
[09:35] Farah: I keep Loom's research decision. This shouldn't turn into a silent reporting-line change.

## S027 · slack · #eng

Source update: 2026-07-15T12:00:00Z · Available: 2026-07-15T12:00:00Z · Author: Mina Patel

Access: company · Item: S027 · Revision: 1

Proposed for tomorrow: Priya pairs with Luis on cancellation/epochs through Aug 7. Evan takes Anchor
delivery, including coordinating Hana/Tomas. Farah keeps Loom research direction. Evan, please confirm.

## S028 · slack · #eng

Source update: 2026-07-15T12:24:00Z · Available: 2026-07-15T12:24:00Z · Author: Evan Brooks

Access: company · Item: S028 · Revision: 1

Confirmed from July 16. I can own Anchor delivery. Need Mei to take the QRY-32 idle-buffer task so
Quarry doesn't stall entirely; I'll still review its storage change.

## S029 · slack · #eng

Source update: 2026-07-15T13:03:00Z · Available: 2026-07-15T13:03:00Z · Author: Mei Tan

Access: company · Item: S029 · Revision: 1

I can take QRY-32, not all cold-tier work. Evan remains my design reviewer. I'll put the capture
manifest on the ticket before asking Nikhil for an acceptance run.

## J011 · jira · QRY-32 / release idle buffer

Source update: 2026-07-15T14:20:00Z · Available: 2026-07-15T14:20:00Z · Author: Mei Tan

Access: company · Item: J011 · Revision: 1

Issue QRY-32 — Release idle readback buffer
Assignee: Mei Tan, accepted. Reviewer: Evan Brooks. Status: In Progress.
Small implementation handoff while Evan takes Anchor delivery. Mei is not taking the whole Quarry
roadmap. Acceptance input manifest will go to Nikhil before he runs the cold-tier test.

## N019 · notion · Loom / switching policy review

Source update: 2026-07-15T16:30:00Z · Available: 2026-07-15T16:30:00Z · Author: Farah Qureshi

Access: company · Item: loom-policy-review · Revision: 1

# Switching policy review
Ben's current trigger reacts to queue length. Nikhil points out that a long queue can mean one
expensive key, an input burst, or an operator that is actually slower for the new distribution.
Those are different situations. Switching based only on length can pay migration cost without
changing the expensive work. Luis needs a cancellation-safe handoff before the next operator owns
the subscription; Priya is investigating that boundary with him.

We considered a minimum dwell interval and a threshold based on observed processing cost. Either
may help, but both can also react too slowly when the workload genuinely changes. Compare against
fixed scheduling on the same capture. Keep switching count, time spent transferring state, and
tail latency together. Do not average a balanced synthetic improvement into the hot-key result.

The next experiment is allowed to end negative. Harbor can use fixed scheduling while we learn.
Ilya's generator advice is welcome; Cedar's join-synopsis prototype is not the replacement operator
we are evaluating here. Farah owns the research decision; Noah owns customer scope.

## S125 · slack · #research

Source update: 2026-07-15T17:10:00Z · Available: 2026-07-15T17:10:00Z · Author: Ben Okafor

Access: company · Item: S125 · Revision: 1

I don't think minimum dwell alone handles the burst. It just means we wait longer before making
the same bad switch. Nikhil, can you annotate the switch times over the p99 trace rather than send
one aggregate bar? I want to see whether the tail starts before or after migration.

## J012 · jira · ANC-41 / restart acceptance recipe

Source update: 2026-07-16T09:00:00Z · Available: 2026-07-16T09:00:00Z · Author: Evan Brooks

Access: company · Item: J012 · Revision: 1

Assignee: Priya Nair → Evan Brooks. Status: In Progress.
Mina's staffing change effective today. Evan owns Anchor delivery/acceptance coordination. Priya
remains technical reviewer while pairing with Luis on cancellation. This issue is not Loom leadership.

## T012 · standup · Engineering coordination / excerpt

Source update: 2026-07-16T09:45:00Z · Available: 2026-07-16T09:45:00Z · Author: Mina Patel

Access: company · Item: T012 · Revision: 1

[09:31] Evan: Taking Anchor delivery today as agreed. Priya and Luis diagnose; I coordinate acceptance.
[09:32] Mei: QRY-32 mine to implement. Evan reviews. I'll prepare Nikhil's input before asking for a run.
[09:33] Grace: Tidal pinned SDK check passed. Published release still to come.
[09:34] Noah: Talking to Morgan about the hot-key scope. Exclusion must be disclosed, not chart surgery.
[09:35] Tomas: Let me know the actual rollback role before putting my name in a launch checkbox.

## S030 · slack · #proj-harbor

Source update: 2026-07-16T10:45:00Z · Available: 2026-07-16T10:45:00Z · Author: Noah Williams

Access: company · Item: S030 · Revision: 1

JF-9 isn't under 250 even with Loom off. We need to discuss a disclosed query exclusion with Morgan,
not just remove the bar from the chart. Grace, can you set up that conversation?

## S126 · slack · #research

Source update: 2026-07-16T11:20:00Z · Available: 2026-07-16T11:20:00Z · Author: Nikhil Rao

Access: company · Item: S126 · Revision: 1

Yes. The run where tail starts first is why I'm resisting "switching caused it" as the whole story.
I'll keep queue length, dominant-key share and switch timestamps on separate axes. We need more
than one aligned example before picking the mechanism.

## S031 · slack · #proj-relay

Source update: 2026-07-16T14:10:00Z · Available: 2026-07-16T14:10:00Z · Author: Grace Liu

Access: company · Item: S031 · Revision: 1

Tidal's pinned example now exercises the pagination patch and passes. They asked for the warning
text to mention virtualenvs. Different customer, useful little win.

## S110 · slack · #proj-harbor

Source update: 2026-07-16T16:00:00Z · Available: 2026-07-16T16:00:00Z · Author: Alex Chen

Access: company · Item: S110 · Revision: 1

Feed reconnect takes two clicks if the browser was asleep. Reproduced locally. I'll fix the UI state
tomorrow; please don't restart the worker as a workaround, it doesn't address the browser state.

## T013 · standup · Engineering coordination / excerpt

Source update: 2026-07-17T09:45:00Z · Available: 2026-07-17T09:45:00Z · Author: Mina Patel

Access: company · Item: T013 · Revision: 1

[09:31] Hana: One restart run repeated output. Isolated replay, stopped it; details after I preserve traces.
[09:32] Evan: I'll open the fix/acceptance split. Priya, you and Luis keep the callback diagnosis.
[09:33] Leo: I can capture the deploy trace. Helping with that doesn't make me the feature owner.
[09:34] Mina: Alex Chen leave still Aug 10–21. Coverage later; nothing changes on Harbor today.
[09:35] Grace: I won't describe this as customer data loss. We don't have that evidence.

## S032 · slack · #proj-anchor

Source update: 2026-07-17T11:35:00Z · Available: 2026-07-17T11:35:00Z · Author: Hana Park

Access: company · Item: S032 · Revision: 1

Restart run repeats output after stale ack crosses epoch. Isolated replay only; stopping the canary.
Trace attached to ANC-44. I have no evidence of lost customer production rows.

## J013 · jira · ANC-44 / fence stale epoch acknowledgment

Source update: 2026-07-17T12:00:00Z · Available: 2026-07-17T12:00:00Z · Author: Hana Park

Access: company · Item: J013 · Revision: 1

Issue ANC-44 — Stale ack publishes after epoch change
Assignee: Priya Nair. Status: In Progress. Delivery coordination: Evan Brooks.
Isolated fault-injection replay repeated result rows after restart. No customer production loss is
reported. Priya/Luis to fix callback lifetime; acceptance will be a separate Hana-owned test issue.

## S033 · slack · #proj-anchor

Source update: 2026-07-17T13:20:00Z · Available: 2026-07-17T13:20:00Z · Author: Evan Brooks

Access: company · Item: S033 · Revision: 1

Received. I own getting ANC-44 to acceptance. Priya/Luis are diagnosing the callback path; Leo is
helping capture traces. None of those changes the delivery handoff we made yesterday.

## S034 · slack · #office

Source update: 2026-07-17T15:05:00Z · Available: 2026-07-17T15:05:00Z · Author: Camille Dubois

Access: company · Item: S034 · Revision: 1

August leave spreadsheet is updated. Alex Chen: Aug 10–21. Please use full names. Alex Morgan is
working those weeks and has already received two calendar invites meant for the other Alex.

## T014 · standup · Engineering coordination / excerpt

Source update: 2026-07-20T09:45:00Z · Available: 2026-07-20T09:45:00Z · Author: Mina Patel

Access: company · Item: T014 · Revision: 1

[09:31] Priya: Stale epoch ack can publish. Luis found a callback owner surviving cancellation.
[09:32] Hana: Need the fix and then the agreed acceptance sequence. Separate things.
[09:33] Alex Chen: I can make Friday an internal canned replay, but customer readiness isn't there.
[09:34] Noah: I'll resolve scope/date this week. Don't promise the customer an internal demonstration.
[09:35] Elena: Show useful work Friday. Tell the truth about what environment it's in.

## S035 · slack · #proj-harbor

Source update: 2026-07-20T10:30:00Z · Available: 2026-07-20T10:30:00Z · Author: Victor Allen

Access: company · Item: S035 · Revision: 1

Could we call Friday's thing a live pilot in the customer email? They mostly need to see the UI.

## S036 · slack · #proj-harbor

Source update: 2026-07-20T10:53:00Z · Available: 2026-07-20T10:53:00Z · Author: Grace Liu

Access: company · Item: S036 · Revision: 1

No. Friday can be an internal demo if Noah agrees. No customer feed is enabled and recovery
acceptance isn't complete. I'll write a separate customer note once we have an actual date.

## J014 · jira · ANC-46 / restart acceptance matrix

Source update: 2026-07-20T13:00:00Z · Available: 2026-07-20T13:00:00Z · Author: Hana Park

Access: company · Item: J014 · Revision: 1

Issue ANC-46 — Execute prescribed reset/replay acceptance
Assignee: Hana Park. Status: Blocked. Blocked by ANC-44.
Matrix: 30 runs over the agreed capture/reset sequence, report duplicate result rows. Must retain
failed run output. Passing this matrix establishes only the tested scope, not all failure modes.

## S037 · slack · #eng

Source update: 2026-07-20T14:20:00Z · Available: 2026-07-20T14:20:00Z · Author: Leo Martins

Access: company · Item: S037 · Revision: 1

For routing reviews: Priya is on Loom now, right? Need someone to look at a checkpoint trace.

## S127 · slack · #proj-anchor

Source update: 2026-07-20T15:10:00Z · Available: 2026-07-20T15:10:00Z · Author: Luis Ortega

Access: company · Item: S127 · Revision: 1

Could we drain callbacks before ending cancellation instead? It's easier to reason about the
ownership. I'm worried an epoch check before enqueue just moves the race down one line.

## S128 · slack · #proj-anchor

Source update: 2026-07-20T15:32:00Z · Available: 2026-07-20T15:32:00Z · Author: Priya Nair

Access: company · Item: S128 · Revision: 1

Agree about check-then-enqueue; that isn't the fix. Eligibility must be decided at the serialized
publish boundary. Draining is cleaner until the pending write stalls indefinitely. Putting both
options in the review note so we don't forget why we chose one.

## N018 · notion · Anchor / epoch fence design review

Source update: 2026-07-20T16:00:00Z · Available: 2026-07-20T16:00:00Z · Author: Priya Nair

Access: company · Item: epoch-fence-design · Revision: 1

# Epoch fence review — working notes, July 20
The reader obtains epoch e, advances its source cursor, and schedules a publish callback. Cancellation
can release the reader while a callback still holds the old publisher. The coordinator then starts
epoch e+1. A callback from e must not become visible after that boundary.

Option A: drain all callbacks before declaring cancellation complete. Luis likes the straightforward
lifetime story, but we do not have a bound on a callback stalled behind an object-store write.
Option B: compare the callback's epoch with the coordinator's active epoch at the publish boundary.
This needs the comparison and publish eligibility to share the same serialized decision; an earlier
check followed by an unguarded enqueue is not sufficient. Jonah prefers this smaller boundary.
Option C: periodic cleanup of stale callbacks. Rejected for this fix: it still leaves an interval in
which an old callback can publish, and adds another timing assumption to the proof we need.

Next: Luis owns callback-lifetime reproduction, Priya authors the fence, Hana checks interruption on
both sides of the publish boundary, Evan coordinates delivery. We also need a liveness check: never
publishing anything would satisfy a naive duplicate check while making the engine useless.
This is a single-region coordinator argument. We have not defined how epoch authority works if two
regions can each accept a writer. Keep that out of the acceptance claim for this patch.

## S111 · slack · #eng

Source update: 2026-07-20T16:25:00Z · Available: 2026-07-20T16:25:00Z · Author: Jonah Reed

Access: company · Item: S111 · Revision: 1

On the epoch fence review: I'd prefer the explicit generation comparison over a second background
cleanup task. We need to establish which callback may publish. Another timer makes that harder to see.

## S038 · slack · #eng

Source update: 2026-07-21T09:05:00Z · Available: 2026-07-21T09:05:00Z · Author: Mina Patel

Access: company · Item: S038 · Revision: 1

Temporary diagnosis loan, through Aug 7. Evan owns Anchor delivery; Farah owns Loom research.
Priya can review your trace, but please don't update the org chart from a pairing arrangement.

## T015 · standup · Engineering coordination / excerpt

Source update: 2026-07-21T09:45:00Z · Available: 2026-07-21T09:45:00Z · Author: Mina Patel

Access: company · Item: T015 · Revision: 1

[09:31] Luis: Fence is in review. This is for the reproduced duplicate case, not a universal tail fix.
[09:32] Ben: Adaptive tail investigation remains open even if that lands.
[09:33] Evan: Anchor delivery remains with me. Roster page needs the July 16 update.
[09:34] Mina: I'll fix the page. Priya's temporary pairing isn't a new department.
[09:35] Oscar: Freshness badge uses event time now. Still replacing a guide screenshot.

## J015 · jira · ANC-44 / fence stale epoch acknowledgment

Source update: 2026-07-21T13:00:00Z · Available: 2026-07-21T13:00:00Z · Author: Priya Nair

Access: company · Item: J015 · Revision: 1

Luis found the callback owner survived cancellation. Fence against the active epoch before publish.
This addresses the reproduced duplicate case. It does not establish why every Loom tail run is slow.
Evan coordinates acceptance after merge; Hana owns the test results.

## S039 · slack · #proj-anchor

Source update: 2026-07-21T15:04:00Z · Available: 2026-07-21T15:04:00Z · Author: Priya Nair

Access: company · Item: S039 · Revision: 1

Patch blocks the stale epoch ack from publishing. Luis found the callback owner survived cancellation.
That explains this duplicate replay case. We haven't shown it explains every high-tail Loom run.

## S129 · slack · #proj-anchor

Source update: 2026-07-21T16:12:00Z · Available: 2026-07-21T16:12:00Z · Author: Hana Park

Access: company · Item: S129 · Revision: 1

Added a progress assertion to ANC-46. Zero duplicates plus zero output is a beautifully useless
pass. The expected committed prefix must advance after restart as well. Run recipe updated before
the matrix starts; this doesn't add a new completed test today.

## T016 · standup · Engineering coordination / excerpt

Source update: 2026-07-22T09:45:00Z · Available: 2026-07-22T09:45:00Z · Author: Mina Patel

Access: company · Item: T016 · Revision: 1

[09:31] Noah: Customer target moves to Aug 7. Fixed scheduling only. Written revision this afternoon.
[09:32] Grace: I'll get Morgan explicit on the query exclusion. In-principle is not final agreement.
[09:33] Tomas: I can take rollback execution if Grace owns the feed switch. I don't have her access.
[09:34] Bea: Writing those as separate steps. Zoe's admin disable is not the same step either.
[09:35] Alex Chen: Harbor engineering still mine. Friday is an internal preview.

## S040 · slack · #proj-harbor

Source update: 2026-07-22T11:00:00Z · Available: 2026-07-22T11:00:00Z · Author: Noah Williams

Access: company · Item: S040 · Revision: 1

Moving customer target to Aug 7, conditional on recovery acceptance and rollback. Jul 24 internal
demo only. Loom excluded; fixed scheduling. Revised agreement this afternoon. Alex C still eng owner.

## J016 · jira · HBR-12 / customer mirror feed

Source update: 2026-07-22T12:00:00Z · Available: 2026-07-22T12:00:00Z · Author: Noah Williams

Access: company · Item: J016 · Revision: 1

Target date: July 24 → August 7. Status: In Progress. Assignee remains Alex Chen.
Scope revision: fixed scheduling only; no Loom enablement. July 24 internal canned-replay demo.
Customer target remains conditional on ANC-46 and rollback drill. JF-9 exclusion needs customer agreement.

## N007 · notion · Harbor / pilot working agreement

Source update: 2026-07-22T15:00:00Z · Available: 2026-07-22T15:00:00Z · Author: Noah Williams

Access: company · Item: harbor-agreement · Revision: 2

# Harbor: revised Juniper shadow pilot agreement, July 22
New target August 7, conditional on recovery acceptance and a rollback drill. July 24 is an internal
demo with a canned replay. No customer feed will be enabled that day. Alex Chen still owns Harbor
engineering; Noah owns product scope; Grace coordinates customer enablement.

Fixed scheduling only. Loom remains research work and is excluded from this pilot. Anchor's epoch
patch must pass Hana's restart checks; a merged change is not that acceptance. Lens must pin the
customer capture and disclosed hot-key exclusion. Proposed acceptance adjustment goes to Morgan Bell:
the hot-key query may sit outside the 250-ms set, never silently disappear from the report.
Tomas has accepted rollback execution; Grace has the customer-side feed switch. Zoe's admin disable
control is a separate last-resort action. Multi-region, GA and deletion guarantees remain out of scope.

## S041 · slack · #proj-anchor

Source update: 2026-07-22T16:15:00Z · Available: 2026-07-22T16:15:00Z · Author: Tomas Silva

Access: company · Item: S041 · Revision: 1

I accept rollback execution for Harbor. Grace has the customer feed switch; I don't. Zoe's admin
disable is an escalation, not the routine rollback step. Bea, let's put all three in the runbook.

## S130 · slack · #proj-harbor

Source update: 2026-07-22T17:00:00Z · Available: 2026-07-22T17:00:00Z · Author: Alex Chen

Access: company · Item: S130 · Revision: 1

I'd rather spend tomorrow fixing the reconnect state than polishing Friday's animation. Noah,
can we use the plain graph? It makes the failure modes visible and I don't want two UI paths.

## S131 · slack · #proj-harbor

Source update: 2026-07-22T17:15:00Z · Available: 2026-07-22T17:15:00Z · Author: Noah Williams

Access: company · Item: S131 · Revision: 1

Use the plain graph. The point Friday is to show what we have and what gates remain. Sofia's
timestamp label matters more than the transition animation. I'll take the shorter demo.

## T017 · standup · Engineering coordination / excerpt

Source update: 2026-07-23T09:45:00Z · Available: 2026-07-23T09:45:00Z · Author: Mina Patel

Access: company · Item: T017 · Revision: 1

[09:31] Evan: Epoch patch is merged; marking the implementation issue Done this morning.
[09:32] Hana: ANC-46 acceptance isn't done. Please keep that distinction visible in the epic view.
[09:33] Tomas: My drill still waits on it and the runbook. Green code ticket isn't a rollback drill.
[09:34] Ilya: Cedar draft review with Farah this afternoon. No launch dependency from me.
[09:35] Sofia: Preview screenshots need the PAUSED label even if the capture is canned.

## J017 · jira · ANC-44 / fence stale epoch acknowledgment

Source update: 2026-07-23T10:00:00Z · Available: 2026-07-23T10:00:00Z · Author: Evan Brooks

Access: company · Item: J017 · Revision: 1

Status: In Progress → Done. Assignee remains Priya Nair.
Patch merged. Implementation issue closed. ANC-46 acceptance remains open; Harbor feed is not
authorized by this transition. Evan remains Anchor delivery owner although Priya authored the fix.

## S042 · slack · #proj-anchor

Source update: 2026-07-23T10:38:00Z · Available: 2026-07-23T10:38:00Z · Author: Evan Brooks

Access: company · Item: S042 · Revision: 1

ANC-44 merged / implementation Done. Acceptance is ANC-46 and still open. Please don't read the
green epic widget as permission to enable Juniper. Hana is running the reset sequence tomorrow.

## S043 · slack · #design

Source update: 2026-07-23T15:08:00Z · Available: 2026-07-23T15:08:00Z · Author: Oscar Diaz

Access: company · Item: S043 · Revision: 1

Freshness badge now uses event time from the result, not browser time. Paused feed remains PAUSED
on refresh. Sofia reviewed copy; one screenshot in the guide still needs replacing.

## S112 · slack · #research

Source update: 2026-07-23T16:30:00Z · Available: 2026-07-23T16:30:00Z · Author: Farah Qureshi

Access: company · Item: S112 · Revision: 1

Office hours moved to 15:00 tomorrow. Bring failed plots as well. Ilya has the room booked for draft
review, so we'll use the quiet corner and the world's least portable whiteboard.

## S044 · slack · #sales

Source update: 2026-07-24T12:10:00Z · Available: 2026-07-24T12:10:00Z · Author: Victor Allen

Access: company · Item: S044 · Revision: 1

Harbor is live! Internal walkthrough looked good. Recording in the meeting notes.

## S045 · slack · #sales

Source update: 2026-07-24T12:18:00Z · Available: 2026-07-24T12:18:00Z · Author: Grace Liu

Access: company · Item: S045 · Revision: 1

Internal canned replay only. Customer feed remains off. Please edit any outgoing wording to
"internal preview"; the customer shadow target is Aug 7 and still conditional.

## S046 · slack · #sales

Source update: 2026-07-24T12:29:00Z · Available: 2026-07-24T12:29:00Z · Author: Elena Markovic

Access: company · Item: S046 · Revision: 1

Agree with Grace. The UI being useful is a milestone. It doesn't make a replay into a deployment.
Keep the recording; change the claim.

## S103 · slack · #sales

Source update: 2026-07-24T12:40:00Z · Available: 2026-07-24T12:40:00Z · Author: Victor Allen

Access: company · Item: S044 · Revision: 2

Harbor internal preview is ready — canned replay walkthrough looked good. Customer-connected
shadow target is Aug 7, conditional on the remaining gates. Recording in the meeting notes.
Edited after Grace/Elena's replies; the outgoing email draft now uses this wording.

## J018 · jira · HBR-38 / runbook drill

Source update: 2026-07-24T14:00:00Z · Available: 2026-07-24T14:00:00Z · Author: Tomas Silva

Access: company · Item: J018 · Revision: 1

Issue HBR-38 — Witness rollback and customer feed pause
Assignee: Tomas Silva. Status: To Do.
Grace must pause the customer's mirrored feed; Oscar witnesses console PAUSED after refresh. Zoe's
admin disable is fallback only. Blocked by accepted recovery matrix and completed runbook instructions.

## S047 · slack · #research

Source update: 2026-07-24T16:30:00Z · Available: 2026-07-24T16:30:00Z · Author: Ilya Sokolov

Access: company · Item: S047 · Revision: 1

Cedar draft got 600 words shorter and slightly more honest. Thanks Farah. Ben's skew diagnostic is
useful here, but these join experiments still have nothing to say about checkpoint recovery.

## T019 · standup · Engineering coordination / excerpt

Source update: 2026-07-27T09:45:00Z · Available: 2026-07-27T09:45:00Z · Author: Mina Patel

Access: company · Item: T019 · Revision: 1

[09:31] Hana: Reset case failed again, but reader offset isn't being cleared the way the recipe says.
[09:32] Leo: My wrapper may be at fault. Checking it before calling the patch broken.
[09:33] Evan: Gate stays open either way. Preserve the failed output so we can explain the difference.
[09:34] Mei: QRY-32 ready for Nikhil with capture and tier pinned.
[09:35] Nikhil: Accepted the handoff. Running it this afternoon if the machine frees up.

## S048 · slack · #proj-anchor

Source update: 2026-07-27T10:50:00Z · Available: 2026-07-27T10:50:00Z · Author: Hana Park

Access: company · Item: S048 · Revision: 1

ANC-46 still fails one reset case. This time the injector restarts the reader without clearing its
cached offset, so we're testing a different sequence. Not calling the patch wrong from this yet.

## J019 · jira · ANC-46 / restart acceptance matrix

Source update: 2026-07-27T11:30:00Z · Available: 2026-07-27T11:30:00Z · Author: Hana Park

Access: company · Item: J019 · Revision: 1

Failed run retained. Injector wrapper restarted reader without clearing cached offset, unlike the
documented sequence. Leo confirmed wrapper mismatch; correcting setup before attributing failure to
the merged epoch fence. Gate remains open regardless of whether this particular failure is the patch.

## S049 · slack · #proj-anchor

Source update: 2026-07-27T15:22:00Z · Available: 2026-07-27T15:22:00Z · Author: Leo Martins

Access: company · Item: S049 · Revision: 1

Found it in my wrapper. Will fix and keep the failed output. Tomas's dry run should wait for the
corrected sequence; the deploy itself is not the blocker.

## T020 · standup · Engineering coordination / excerpt

Source update: 2026-07-28T09:45:00Z · Available: 2026-07-28T09:45:00Z · Author: Mina Patel

Access: company · Item: T020 · Revision: 1

[09:31] Leo: Wrapper fixed to clear cached offset. Correct sequence run is next.
[09:32] Hana: I'll report the counts incrementally; won't close a 30-run gate at twelve.
[09:33] Mei: QRY-32 first requested run passed. Evan reviewed storage, I implemented it.
[09:34] Camille: Friday's recorder upload finally completed. It'll appear later today with Friday's date.
[09:35] Mina: Allocation page update also today; its effective handoff was July 16, not today.

## T018 · standup · Engineering coordination / excerpt

Source update: 2026-07-24T09:45:00Z · Available: 2026-07-28T10:00:00Z · Author: Mina Patel

Access: company · Item: T018 · Revision: 1

[09:31] Alex Chen: Internal preview at eleven. Canned replay; customer mirror is off.
[09:32] Noah: Aug 7 remains conditional. Today's presentation doesn't revise that.
[09:33] Hana: Matrix still open. Wrapper/setup details need another look before the next run.
[09:34] Grace: I'll introduce the recording with its environment stated out loud.
[09:35] Victor: Understood, internal preview. I'll reuse Grace's description in the recap.

## S050 · slack · #eng

Source update: 2026-07-28T10:12:00Z · Available: 2026-07-28T10:12:00Z · Author: Camille Dubois

Access: company · Item: S050 · Revision: 1

Friday's standup recorder finally uploaded. Posting it with Friday's date and today's upload time.
It is not today's status update; sorry if your notifications make it look that way.

## N008 · notion · Engineering / July allocation

Source update: 2026-07-28T11:00:00Z · Available: 2026-07-28T11:00:00Z · Author: Mina Patel

Access: company · Item: july-allocation · Revision: 2

# Allocation update — changes already effective July 16
Evan is Anchor delivery owner. Priya is temporarily investigating the Loom/Anchor cancellation
boundary through August 7; she is an expert reviewer on Anchor, not its current delivery owner.
Farah still owns Loom research direction. Mei accepted Quarry's QRY-32 task; Evan retains Quarry
design/review responsibility. The old July 2 page remained stale while we worked in the thread.
Other allocations unchanged. Alex Chen's planned leave remains August 10–21; coverage is not yet
assigned on this page. Please link the explicit handoff thread instead of guessing from commits.

## S051 · slack · #proj-quarry

Source update: 2026-07-28T14:03:00Z · Available: 2026-07-28T14:03:00Z · Author: Mei Tan

Access: company · Item: S051 · Revision: 1

QRY-32 accepted on the first requested run: capture/tier pinned, Nikhil already agreed to receive it.
The idle buffer fix is small. Evan reviewed storage; I wrote the patch. Shipping tomorrow.

## J020 · jira · QRY-32 / release idle buffer

Source update: 2026-07-28T15:00:00Z · Available: 2026-07-28T15:00:00Z · Author: Nikhil Rao

Access: company · Item: J020 · Revision: 1

Status: Review → Done. Assignee remains Mei Tan. Reviewer: Nikhil Rao.
First requested acceptance run passed with pinned capture/tier and agreed receiver. Evan reviewed
storage design. Release tomorrow. Scope is idle-buffer release, not all Quarry performance work.

## S113 · slack · #customer-tidal

Source update: 2026-07-28T16:40:00Z · Available: 2026-07-28T16:40:00Z · Author: Bea Collins

Access: company · Item: S113 · Revision: 1

Example now yields rows and prints the installed package version. Grace reviewed it with Tidal's
notebook open. Keeping the empty-page example just below, where people can actually find it.

## T021 · standup · Engineering coordination / excerpt

Source update: 2026-07-29T09:45:00Z · Available: 2026-07-29T09:45:00Z · Author: Mina Patel

Access: company · Item: T021 · Revision: 1

[09:31] Hana: Twelve corrected-sequence passes. More matrix work today.
[09:32] Alex Morgan: SDK 0.8.3 release today. Pagination only; no server rollout.
[09:33] Bea: Runbook draft still omits Grace's feed switch. Fixing it before the drill.
[09:34] Tomas: Good catch. I can roll back Rook and still have the customer's mirror sending data.
[09:35] Oscar: I'll witness the badge transition when you schedule the corrected drill.

## S052 · slack · #proj-anchor

Source update: 2026-07-29T11:45:00Z · Available: 2026-07-29T11:45:00Z · Author: Hana Park

Access: company · Item: S052 · Revision: 1

Corrected ANC-46 sequence now passes 12 runs. Keeping the July 27 failure labeled injector setup,
not deleting it. Need the full 30-run matrix before I sign the agreed gate.

## J021 · jira · ANC-46 / restart acceptance matrix

Source update: 2026-07-29T12:00:00Z · Available: 2026-07-29T12:00:00Z · Author: Hana Park

Access: company · Item: J021 · Revision: 1

12 corrected-sequence runs pass with zero observed duplicate rows. Matrix is 30 runs; not closing
yet. July 27 output remains linked as an injector setup failure. No universal correctness claim.

## J022 · jira · REL-17 / cursor after empty page

Source update: 2026-07-29T15:00:00Z · Available: 2026-07-29T15:00:00Z · Author: Alex Morgan

Access: company · Item: J022 · Revision: 1

Status: Review → Done. Released in Python SDK 0.8.3. Assignee remains Alex Morgan.
Pinned candidate accepted by Grace with Tidal. Published wheel confirmation is still requested.
No server rollout dependency. Keep empty-page regression and version-printing example.

## S053 · slack · #proj-relay

Source update: 2026-07-29T15:15:00Z · Available: 2026-07-29T15:15:00Z · Author: Alex Morgan

Access: company · Item: S053 · Revision: 1

0.8.3 pagination fix released. Tidal already tried the pinned candidate; Grace is confirming the
published wheel. Bea's environment note goes in the examples, not the engine release notes.

## T022 · standup · Engineering coordination / excerpt

Source update: 2026-07-30T09:45:00Z · Available: 2026-07-30T09:45:00Z · Author: Mina Patel

Access: company · Item: T022 · Revision: 1

[09:31] Sara: Accepted-query run needs the final manifest, including the gap and exclusion list.
[09:32] Mei: jf-20260731-b tomorrow. Not rebalancing the hot key.
[09:33] Grace: Morgan is considering the disclosed exclusion. I haven't got acceptance wording back.
[09:34] Sofia: The comparison screenshot still shows the excluded query. That's intentional.
[09:35] Camille: Located monitor, closing the equipment loop. Please leave the borrowed cable there.

## S054 · slack · #proj-harbor

Source update: 2026-07-30T10:14:00Z · Available: 2026-07-30T10:14:00Z · Author: Bea Collins

Access: company · Item: S054 · Revision: 1

Rollback draft 4 has Grace's customer feed switch now. Yesterday's runbook didn't. Engine code can
be unchanged while the runbook is still materially wrong. Oscar, need your PAUSED badge witness.

## N009 · notion · Operations / Harbor rollback

Source update: 2026-07-30T13:00:00Z · Available: 2026-07-30T13:00:00Z · Author: Bea Collins

Access: company · Item: harbor-rollback · Revision: 1

# Harbor rollback draft 4
Tomas executes the Rook rollback. Grace coordinates pausing the mirrored Juniper feed. Zoe can use
the administrative disable control if normal rollback is unavailable. These are different actions.
The drill must confirm the badge changes to PAUSED and that isolated results stop advancing.
Do not switch a customer operational dashboard: none is using this shadow output.
Open box: dashboard pause check witnessed by Oscar. Recovery acceptance belongs to Hana's linked
report, not this runbook. Earlier draft omitted the customer-side feed switch; corrected here.

## J023 · jira · HBR-38 / runbook drill

Source update: 2026-07-30T14:00:00Z · Available: 2026-07-30T14:00:00Z · Author: Bea Collins

Access: company · Item: J023 · Revision: 1

Runbook draft 4 now includes Grace's customer-side switch. Earlier draft omitted it. Oscar's PAUSED
witness still needed. This documentation correction does not alter engine recovery evidence.

## S055 · slack · #random

Source update: 2026-07-30T14:26:00Z · Available: 2026-07-30T14:26:00Z · Author: Sofia Laurent

Access: company · Item: S055 · Revision: 1

Found the missing monitor. It was labelled "spare" behind three not-spare monitors. Camille, the
meeting room can have its screen back after the 15:00 customer session.

## T023 · standup · Engineering coordination / excerpt

Source update: 2026-07-31T09:45:00Z · Available: 2026-07-31T09:45:00Z · Author: Mina Patel

Access: company · Item: T023 · Revision: 1

[09:31] Mei: Final capture manifest later this morning. Same actual workload boundary.
[09:32] Sara: I'll receive it before Nikhil runs accepted-query performance.
[09:33] Hana: Full restart report Monday. Nothing alarming in the runs so far, not final yet.
[09:34] Tomas: Drill Wednesday if the report passes. Need Grace and Oscar present.
[09:35] Noah: Written customer scope goes Monday. No "green" update until all these gates are real.

## S056 · slack · #proj-lens

Source update: 2026-07-31T11:06:00Z · Available: 2026-07-31T11:06:00Z · Author: Mei Tan

Access: company · Item: S056 · Revision: 1

jf-20260731-b is pinned. Same disclosed hot-key query, corrected capture gap note, no rebalancing.
Sara received the manifest before the performance run this time.

## S114 · slack · #dev-infra

Source update: 2026-07-31T12:50:00Z · Available: 2026-07-31T12:50:00Z · Author: Leo Martins

Access: company · Item: S114 · Revision: 1

Rotated the CI cache key after the toolchain update. First builds will be slow, then settle.
If you see a compiler error, send the log; slow is expected, broken isn't.

## S057 · slack · #proj-harbor

Source update: 2026-07-31T16:05:00Z · Available: 2026-07-31T16:05:00Z · Author: Grace Liu

Access: company · Item: S057 · Revision: 1

Morgan is open to excluding JF-9 if we show it explicitly and keep fixed scheduling. That's an
in-principle conversation, not their acceptance yet. Written scope goes over Monday.

## T024 · standup · Engineering coordination / excerpt

Source update: 2026-08-03T09:45:00Z · Available: 2026-08-03T09:45:00Z · Author: Mina Patel

Access: company · Item: T024 · Revision: 1

[09:31] Hana: Thirty prescribed runs, zero observed duplicate rows. Report goes up after this.
[09:32] Jonah: Say exactly that. It doesn't prove every failure mode or a second region.
[09:33] Nikhil: Accepted-query performance today on the pinned manifest; JF-9 stays disclosed outside it.
[09:34] Grace: Sending the written scope to Morgan. Enablement still requires their response.
[09:35] Evan: Anchor delivery gate done once report is posted. Harbor rollback remains separate.

## J024 · jira · ANC-46 / restart acceptance matrix

Source update: 2026-08-03T10:00:00Z · Available: 2026-08-03T10:00:00Z · Author: Hana Park

Access: company · Item: J024 · Revision: 1

Status: In Progress → Done. Assignee remains Hana Park.
30 prescribed restart runs passed, zero duplicate result rows observed. Capture/reset recipe linked.
Accepted for this single-region shadow gate only. Rollback drill remains a distinct Harbor dependency.

## S058 · slack · #proj-anchor

Source update: 2026-08-03T10:25:00Z · Available: 2026-08-03T10:25:00Z · Author: Hana Park

Access: company · Item: S058 · Revision: 1

30/30 prescribed restart runs, zero duplicate result rows observed. ANC-46 report attached.
This covers this capture and sequence. Please don't rewrite that as "exactly once, solved".

## S059 · slack · #proj-harbor

Source update: 2026-08-03T14:00:00Z · Available: 2026-08-03T14:00:00Z · Author: Tomas Silva

Access: company · Item: S059 · Revision: 1

Rollback drill Wednesday. I do Rook rollback, Grace pauses mirror feed, Oscar witnesses badge.
If Grace can't attend we reschedule; I don't have the customer's switch.

## S115 · slack · #proj-harbor

Source update: 2026-08-03T16:00:00Z · Available: 2026-08-03T16:00:00Z · Author: Sofia Laurent

Access: company · Item: S115 · Revision: 1

Morgan asked whether amber means "don't trust any result" or "input is behind". Settled on a short
label plus a timestamp, tooltip for the longer explanation. We can't make five states into one colour.

## T025 · standup · Engineering coordination / excerpt

Source update: 2026-08-04T09:45:00Z · Available: 2026-08-04T09:45:00Z · Author: Mina Patel

Access: company · Item: T025 · Revision: 1

[09:31] Nikhil: Non-JF-9 p99 228 ms, freshness 1.4 s, fixed scheduling on the pinned run. Details later.
[09:32] Ben: Better hysteresis plot coming Thursday, but not asking to change pilot scope.
[09:33] Farah: Correct. Re-entry is a separate decision with tail and recovery evidence.
[09:34] Priya: Loan ends Friday. Evan continues Anchor delivery after that.
[09:35] Bea: Runbook ready for witnesses; one image update remains nonblocking.

## S060 · slack · #research

Source update: 2026-08-04T11:30:00Z · Available: 2026-08-04T11:30:00Z · Author: Farah Qureshi

Access: company · Item: S060 · Revision: 1

Loom remains excluded from Harbor even if Thursday's balanced plot improves. Re-entry needs a
separate tail/recovery decision. Priya's loan ends Friday; no research-manager change implied.

## J025 · jira · HBR-49 / accepted-query performance

Source update: 2026-08-04T13:00:00Z · Available: 2026-08-04T13:00:00Z · Author: Nikhil Rao

Access: company · Item: J025 · Revision: 1

Status: Review → Done. Assignee: Nikhil Rao. Receiver: Sara Kim, accepted before run.
jf-20260731-b; fixed scheduling; agreed non-JF-9 queries p99 228 ms, freshness 1.4 s. Full manifest
supplied on handoff, first requested acceptance run passes. Customer must separately accept exclusion.

## S061 · slack · #proj-lens

Source update: 2026-08-04T14:35:00Z · Available: 2026-08-04T14:35:00Z · Author: Nikhil Rao

Access: company · Item: S061 · Revision: 1

Agreed non-JF-9 query set on jf-20260731-b: p99 228 ms, freshness 1.4 s in this run. Fixed scheduling.
Keep the query list and environment with these numbers; JF-9 remains outside the accepted set.

## S132 · slack · #proj-lens

Source update: 2026-08-04T16:10:00Z · Available: 2026-08-04T16:10:00Z · Author: Sara Kim

Access: company · Item: S132 · Revision: 1

Watching three people copy capture IDs between tickets today. I'd like to automate that later,
but don't have evidence we need a registry. For this pilot, one pinned recipe and links is enough.
If I miss your acceptance request, tag me; a link without a receiver still sits unread.

## T026 · standup · Engineering coordination / excerpt

Source update: 2026-08-05T09:45:00Z · Available: 2026-08-05T09:45:00Z · Author: Mina Patel

Access: company · Item: T026 · Revision: 1

[09:31] Tomas: Drill at twelve. I roll back, Grace pauses mirror, Oscar checks PAUSED on refresh.
[09:32] Zoe: Admin disable available if needed, not part of the normal path.
[09:33] Mina: Need coverage for Alex Chen starting Monday. Luis, I'll put the exact interval in a thread.
[09:34] Luis: Likely yes, let me see the review date and open items before I accept.
[09:35] Alex Morgan: Relay 0.9 compatibility repro next. The pagination wheel is already out.

## S062 · slack · #proj-harbor

Source update: 2026-08-05T12:40:00Z · Available: 2026-08-05T12:40:00Z · Author: Tomas Silva

Access: company · Item: S062 · Revision: 1

Drill passed: Grace paused mirror input, isolated results stopped advancing, Oscar saw PAUSED after
refresh. I rolled back the Rook deployment. Zoe's admin kill was available but not used.

## J026 · jira · HBR-38 / runbook drill

Source update: 2026-08-05T13:00:00Z · Available: 2026-08-05T13:00:00Z · Author: Tomas Silva

Access: company · Item: J026 · Revision: 1

Status: In Progress → Done. Assignee remains Tomas Silva.
Grace paused mirrored feed; isolated results stopped; Oscar witnessed PAUSED after refresh. Tomas
rolled back Rook deployment. Zoe's admin disable unused. No operational dashboard was routed to Rook.

## S063 · slack · #eng

Source update: 2026-08-05T15:02:00Z · Available: 2026-08-05T15:02:00Z · Author: Mina Patel

Access: company · Item: S063 · Revision: 1

For Alex Chen's leave Aug 10–21: Luis, can you take acting Harbor engineering ownership, potentially
through the Aug 25 review? Noah still product. Need an explicit yes so Grace has a contact.

## S064 · slack · #eng

Source update: 2026-08-05T15:20:00Z · Available: 2026-08-05T15:20:00Z · Author: Luis Ortega

Access: company · Item: S064 · Revision: 1

Yes, accepted. I'll keep a handback note for Alex C. Alex M's Relay work isn't part of this coverage.
Evan remains the Anchor person; I'll route recovery issues to him rather than inherit that too.

## T027 · standup · Engineering coordination / excerpt

Source update: 2026-08-06T09:45:00Z · Available: 2026-08-06T09:45:00Z · Author: Mina Patel

Access: company · Item: T027 · Revision: 1

[09:31] Tomas: Yesterday's drill passed; Grace's switch and Oscar's badge check included.
[09:32] Grace: Morgan response expected today. Don't enable before I record the agreement.
[09:33] Luis: Accepted acting Harbor ownership for Alex C's leave and through the review if needed.
[09:34] Noah: Product ownership unchanged. Putting final scope into the agreement page after Grace hears.
[09:35] Sofia: Pilot UI is honest about the excluded query now. That's better than hiding the row.

## S065 · slack · #customer-juniper

Source update: 2026-08-06T13:05:00Z · Available: 2026-08-06T13:05:00Z · Author: Grace Liu

Access: company · Item: S065 · Revision: 1

Morgan accepted the written exclusion and limited scope: single-region, fixed scheduling, read-only
shadow, JF-9 visible but outside latency gate. They agree we can enable the mirror tomorrow.

## N010 · notion · Harbor / pilot working agreement

Source update: 2026-08-06T14:00:00Z · Available: 2026-08-06T14:00:00Z · Author: Noah Williams

Access: company · Item: harbor-agreement · Revision: 3

# Harbor: acceptance set agreed August 6
Grace records Morgan Bell's agreement to the August 7 single-region, read-only shadow pilot.
Fixed scheduling. Mirrored input only. Query JF-9 (the 92% hot-key workload) is disclosed and excluded
from the sub-250-ms acceptance set; it remains a research/performance issue. Other agreed queries:
p99 under 250 ms and freshness under 2 s on capture jf-20260731-b, under the documented run conditions.
Hana reports zero duplicate rows in 30 prescribed restart runs. This does not prove universal
exactly-once behavior. Tomas's rollback drill passed with Grace's feed pause and Oscar's badge check.
No production dashboard routing, multi-region support, GA, or complete backup-deletion commitment.
Alex Chen owns engineering. Noah owns this scope. Grace authorizes customer-side enablement timing.

## S116 · slack · #eng

Source update: 2026-08-06T16:25:00Z · Available: 2026-08-06T16:25:00Z · Author: Alex Chen

Access: company · Item: S116 · Revision: 1

Handover to Luis: customer meeting links in the doc, open UI issues in Harbor, my local repro notes
uploaded. Please don't spend Monday looking for a branch on my laptop. I'll be offline during leave.

## T028 · standup · Engineering coordination / excerpt

Source update: 2026-08-07T09:45:00Z · Available: 2026-08-07T09:45:00Z · Author: Mina Patel

Access: company · Item: T028 · Revision: 1

[09:31] Grace: Written scope accepted yesterday. Customer enablement window at eleven today.
[09:32] Alex Chen: Feed setup ready. No operational dashboard routing, even after the mirror is on.
[09:33] Tomas: Rollback watch today. I'll record actual outcome, not just availability.
[09:34] Priya: Wrapping temporary diagnosis. Anchor delivery stays with Evan.
[09:35] Mina: Alex Chen off from Monday; Luis has explicitly accepted coverage.

## S066 · slack · #proj-harbor

Source update: 2026-08-07T11:20:00Z · Available: 2026-08-07T11:20:00Z · Author: Grace Liu

Access: company · Item: S066 · Revision: 1

Juniper mirrored feed enabled at 11:12 UTC. Read-only shadow output, operational dashboards unchanged.
Tomas has the rollback watch. This is the first customer-connected pilot event, not July 24.

## J027 · jira · HBR-12 / customer mirror feed

Source update: 2026-08-07T11:30:00Z · Available: 2026-08-07T11:30:00Z · Author: Alex Chen

Access: company · Item: J027 · Revision: 1

Status: In Progress → Done. Assignee remains Alex Chen.
Mirrored feed enabled 11:12 UTC after customer scope agreement. Single-region, fixed-scheduling,
read-only shadow. Done means this issue's feed setup, not GA, pilot outcome acceptance or purchase.

## S067 · slack · #eng

Source update: 2026-08-07T14:10:00Z · Available: 2026-08-07T14:10:00Z · Author: Priya Nair

Access: company · Item: S067 · Revision: 1

Wrapping the time-bounded cancellation diagnosis loan. Evan keeps Anchor delivery. I'll be on systems
design/review next week; ping for context, but don't silently reassign his release tasks to me.

## N011 · notion · Harbor / August coverage

Source update: 2026-08-10T08:30:00Z · Available: 2026-08-10T08:30:00Z · Author: Mina Patel

Access: company · Item: august-coverage · Revision: 1

# Harbor coverage, August 10–21
Alex Chen is on planned leave. Luis accepts acting Harbor engineering ownership during leave and
through the August 25 acceptance review if needed. Noah remains product owner. Mina arbitrates
staffing, not day-to-day implementation. Alex Morgan continues Relay SDK work; these are two people.
Evan continues Anchor delivery ownership. Priya's time-bounded diagnosis loan ended August 7; she
returns to systems design/review and is not automatically resuming Anchor delivery.

## J028 · jira · HBR-58 / pilot follow-up coordination

Source update: 2026-08-10T09:00:00Z · Available: 2026-08-10T09:00:00Z · Author: Mina Patel

Access: company · Item: J028 · Revision: 1

Issue HBR-58 — Coordinate August pilot follow-up
Assignee: Luis Ortega, accepted. Status: In Progress.
Acting Harbor engineering owner during Alex Chen leave and through Aug 25 review if needed. Noah
still product. Alex Morgan remains Relay owner. HBR-12's old assignee does not override current coverage.

## T029 · standup · Engineering coordination / excerpt

Source update: 2026-08-10T09:45:00Z · Available: 2026-08-10T09:45:00Z · Author: Mina Patel

Access: company · Item: T029 · Revision: 1

[09:31] Luis: Acting Harbor owner now. Reading the customer's gap/tooltip questions with Grace.
[09:32] Alex Morgan: I'm here; different Alex. Tidal says pagination works in 0.8.3.
[09:33] Oscar: "Caught up" sounds broader than "processed available input". Copy fix proposal today.
[09:34] Mei: Right, the capture gap didn't get repaired by the badge.
[09:35] Priya: Systems review this week. Evan still owns Anchor delivery questions.

## S068 · slack · #proj-harbor

Source update: 2026-08-10T10:10:00Z · Available: 2026-08-10T10:10:00Z · Author: Luis Ortega

Access: company · Item: S068 · Revision: 1

Acting Harbor eng contact from today. Alex Chen is off. I have the handover doc and Grace's customer
questions. First job: fix a misleading "caught up" tooltip when the input capture has a known gap.

## S069 · slack · #proj-relay

Source update: 2026-08-10T13:35:00Z · Available: 2026-08-10T13:35:00Z · Author: Alex Morgan

Access: company · Item: S069 · Revision: 1

Tidal confirmed 0.8.3 pagination works in their notebook. I am very much here this week; the out-of-
office Alex is Chen. Separate issue: 0.9 client header compatibility, making a small repro.

## T030 · standup · Engineering coordination / excerpt

Source update: 2026-08-11T09:45:00Z · Available: 2026-08-11T09:45:00Z · Author: Mina Patel

Access: company · Item: T030 · Revision: 1

[09:31] Grace: Morgan thinks "caught up" means no upstream data missing. We need less ambiguous words.
[09:32] Sofia: I'll review wording with Oscar, no change to engine semantics.
[09:33] Ilya: Cedar plots for scrubbed Tidal sample done. Still no adversarial-key result.
[09:34] Farah: Keep the limitation. A draft can be useful without closing every research question.
[09:35] Leo: I lost a branch link; will ask in channel after I find which Alex it was.

## S070 · slack · #eng

Source update: 2026-08-11T10:30:00Z · Available: 2026-08-11T10:30:00Z · Author: Leo Martins

Access: company · Item: S070 · Revision: 1

Can someone find Alex's branch from last week? The link in my notes is dead. It's the one we were
looking at after lunch. I'll ask again when I remember the repository name.

## S071 · slack · #proj-harbor

Source update: 2026-08-11T14:00:00Z · Available: 2026-08-11T14:00:00Z · Author: Sofia Laurent

Access: company · Item: S071 · Revision: 1

Grace says Morgan reads "caught up" as "no source data missing". Changing it to "processed available
input" and linking the known-gap note. Oscar, this is a wording fix, not an ingestion improvement.

## J029 · jira · HBR-63 / clarify caught-up tooltip

Source update: 2026-08-11T15:00:00Z · Available: 2026-08-11T15:00:00Z · Author: Oscar Diaz

Access: company · Item: J029 · Revision: 1

Issue HBR-63 — Replace "caught up" with "processed available input"
Assignee: Oscar Diaz. Reviewer: Sofia Laurent with Grace. Status: In Progress.
Static copy correction for known source gaps. No query or ingestion behavior change. No replay
manifest needed for this text-only check; review wording against customer interpretation.

## T031 · standup · Engineering coordination / excerpt

Source update: 2026-08-12T09:45:00Z · Available: 2026-08-12T09:45:00Z · Author: Mina Patel

Access: company · Item: T031 · Revision: 1

[09:31] Evan: QRY-38 quota trial ready. Complete manifest, Nikhil agreed to receive it.
[09:32] Nikhil: Running with quota intact. Removing it would answer the wrong question.
[09:33] Ben: Hysteresis reduces balanced switches; hot-key tail still behind fixed. Not a pilot toggle.
[09:34] Luis: Harbor shadow looks stable in the observed window. New scope requests go through Noah.
[09:35] Bea: Updating examples around known gaps; not relabelling them as engine failures.

## S072 · slack · #proj-quarry

Source update: 2026-08-12T11:16:00Z · Available: 2026-08-12T11:16:00Z · Author: Evan Brooks

Access: company · Item: S072 · Revision: 1

QRY-38 cold-tier quota trial has capture, tier, client and a named reviewer before handoff. If it
fails now at least we can tell which experiment failed. That isn't a promise it'll pass.

## J030 · jira · QRY-38 / cold-tier quota trial

Source update: 2026-08-12T12:00:00Z · Available: 2026-08-12T12:00:00Z · Author: Evan Brooks

Access: company · Item: J030 · Revision: 1

Issue QRY-38 — Exercise cold tier under bounded quota
Assignee: Evan Brooks. Status: Review. Receiving reviewer: Nikhil Rao, accepted.
Capture, tier, version and reset behavior attached before first acceptance run. Failure budget is
bounded to this trial. Do not remove quota from the environment to make the result pass.

## S073 · slack · #research

Source update: 2026-08-12T15:30:00Z · Available: 2026-08-12T15:30:00Z · Author: Ben Okafor

Access: company · Item: S073 · Revision: 1

Hysteresis reduced switches on balanced replay. JF-9 still uglier than fixed. No request to enable
Loom for Juniper. Ilya's synopsis result is a separate experiment, despite both plots saying skew.

## S117 · slack · #research

Source update: 2026-08-12T16:05:00Z · Available: 2026-08-12T16:05:00Z · Author: Nikhil Rao

Access: company · Item: S117 · Revision: 1

Temperature spike on perf-02 during the noon run. Keeping it out of the comparison set with the
reason recorded, then repeating after it cools. Haven't changed query settings to chase the number.

## T032 · standup · Engineering coordination / excerpt

Source update: 2026-08-13T09:45:00Z · Available: 2026-08-13T09:45:00Z · Author: Mina Patel

Access: company · Item: T032 · Revision: 1

[09:31] Grace: Deletion question came back. It was raised July 2; we never answered backups.
[09:32] Mei: Quarantine and cache TTL I can explain. They do not specify all retained copies.
[09:33] Zoe: Checking storage policy. Don't promise 24 or 72 hours on my behalf.
[09:34] Luis: I'll keep it in Harbor open items during coverage.
[09:35] Noah: Record acknowledged uncertainty, not an invented blocker removal.

## S074 · slack · #customer-juniper

Source update: 2026-08-13T10:45:00Z · Available: 2026-08-13T10:45:00Z · Author: Grace Liu

Access: company · Item: S074 · Revision: 1

Morgan resurfaced the July 2 deletion question. Can we answer backups this time? They understand
quarantine and the 24h worker cache; they are asking about all retained copies.

## S075 · slack · #customer-juniper

Source update: 2026-08-13T11:12:00Z · Available: 2026-08-13T11:12:00Z · Author: Mei Tan

Access: company · Item: S075 · Revision: 1

Quarantine stops selection for new replay. 24h is the worker cache TTL. I cannot infer backup purge
from either. Zoe is checking; please leave the broader question open.

## J031 · jira · HBR-65 / backup deletion answer

Source update: 2026-08-13T13:00:00Z · Available: 2026-08-13T13:00:00Z · Author: Grace Liu

Access: company · Item: J031 · Revision: 1

Issue HBR-65 — Answer Juniper backup purge timing
Assignee: Zoe Hart. Status: To Do. Raised originally July 2; customer repeated August 13.
Quarantine and replay-worker 24h cache TTL are known. Full retained-copy/backup purge timing is not.
No 24h or 72h end-to-end promise. Grace owns communicating the answer once verified.

## S133 · slack · #customer-juniper

Source update: 2026-08-13T16:05:00Z · Available: 2026-08-13T16:05:00Z · Author: Grace Liu

Access: company · Item: S133 · Revision: 1

Morgan isn't asking us to promise every failure mode away. They want to know which operator should
trust which screen during a facility incident. The distinction between source gap and processing
lag finally clicked when Mei showed the collector window beside the result timestamp.

## T033 · standup · Engineering coordination / excerpt

Source update: 2026-08-14T09:45:00Z · Available: 2026-08-14T09:45:00Z · Author: Mina Patel

Access: company · Item: T033 · Revision: 1

[09:31] Alex Morgan: REL-24 pinned-client repro prepared. Separate from shipped pagination.
[09:32] Grace: I accept the check when ready. Tidal still uses pagination successfully.
[09:33] Luis: Alex C remains away next week; I remain acting owner.
[09:34] Oscar: Tooltip review Monday. Text-only change, not asking Sara for a replay machine.
[09:35] Camille: July receipts reminder. Expense approval doesn't need a design review from Jonah.

## S076 · slack · #proj-harbor

Source update: 2026-08-14T10:15:00Z · Available: 2026-08-14T10:15:00Z · Author: Luis Ortega

Access: company · Item: S076 · Revision: 1

End of week: shadow feed stable in the observed window; no new acceptance scope. Deletion answer
still pending. Alex C is still away next week; I remain acting eng owner.

## J032 · jira · REL-24 / client header compatibility

Source update: 2026-08-14T13:00:00Z · Available: 2026-08-14T13:00:00Z · Author: Alex Morgan

Access: company · Item: J032 · Revision: 1

Issue REL-24 — 0.9 client header compatibility regression
Assignee: Alex Morgan. Status: In Progress. Grace accepts customer-check handoff.
Pinned client/repro environment supplied before test. Separate from REL-17 pagination, which remains
released and working. Header parsing path fails locally with the same pinned environment.

## S118 · slack · #office

Source update: 2026-08-14T14:40:00Z · Available: 2026-08-14T14:40:00Z · Author: Camille Dubois

Access: company · Item: S118 · Revision: 1

Expense export had euros marked as pounds for two rows. Corrected the currency field, not the
amounts. If your reimbursement still looks wrong, send the receipt ID directly to me.

## N012 · notion · Harbor / customer data questions

Source update: 2026-08-14T16:00:00Z · Available: 2026-08-14T16:00:00Z · Author: Grace Liu

Access: company · Item: data-questions · Revision: 1

# Juniper data questions — still open
Morgan asked July 2 and again August 13 what happens when a replay capture is deleted. Mei can
quarantine the capture so future replay jobs do not read it. The replay-worker cache expires after
24 hours. Neither fact establishes when all backups are purged. Zoe is checking the storage policy.
We have not promised full deletion in 24 hours or 72 hours. Please do not convert the cache lifetime
into a contract clause. Customer acceptance can proceed for the agreed shadow scope with this
question visibly open, provided Morgan acknowledges that boundary.

## S077 · slack · #office

Source update: 2026-08-14T16:00:00Z · Available: 2026-08-14T16:00:00Z · Author: Camille Dubois

Access: company · Item: S077 · Revision: 1

Please submit July travel receipts by Monday. A calendar invitation is not a receipt, even if it
was an expensive meeting. Sofia: monitor saga closed, thank you.

## T034 · standup · Engineering coordination / excerpt

Source update: 2026-08-17T09:45:00Z · Available: 2026-08-17T09:45:00Z · Author: Mina Patel

Access: company · Item: T034 · Revision: 1

[09:31] Nikhil: QRY-38 hit object-store quota after nineteen minutes. Inputs were complete.
[09:32] Evan: Need bounded retry budget, not a new manifest. Keep cause labelled quota.
[09:33] Alex Morgan: REL-24 fails with pinned client. That's our header parser, not missing environment.
[09:34] Sara: I'll keep them separate on the retro list: storage limit and client parsing.
[09:35] Mina: Please preserve that distinction in the handoff retro notes.

## S078 · slack · #proj-quarry

Source update: 2026-08-17T11:35:00Z · Available: 2026-08-17T11:35:00Z · Author: Nikhil Rao

Access: company · Item: S078 · Revision: 1

QRY-38 failed after 19 min: object-store quota exhausted. Run manifest is the one attached
on Wednesday; Nikhil received it before starting. Evan, need your bounded retry plan before I
spend another afternoon waiting for the same error.

## J033 · jira · QRY-38 / cold-tier quota trial

Source update: 2026-08-17T12:00:00Z · Available: 2026-08-17T12:00:00Z · Author: Nikhil Rao

Access: company · Item: J033 · Revision: 1

Status: Review → Blocked. Assignee remains Evan Brooks.
Object-store quota exhausted after 19 minutes. Input manifest and receiver were present. Evidence
supports a quota failure, not missing capture metadata. Bounded retry budget not yet approved.

## S079 · slack · #proj-relay

Source update: 2026-08-17T14:25:00Z · Available: 2026-08-17T14:25:00Z · Author: Alex Morgan

Access: company · Item: S079 · Revision: 1

REL-24 repro fails with pinned client 0.9 too. Our header parser rejects a value the
older client omitted. Looking at the compatibility branch after lunch. REL-17's empty-page case
still passes; please attach this failure to 24.

## T035 · standup · Engineering coordination / excerpt

Source update: 2026-08-18T09:45:00Z · Available: 2026-08-18T09:45:00Z · Author: Mina Patel

Access: company · Item: T035 · Revision: 1

[09:31] Oscar: Static tooltip correction ready for Grace/Sofia. No runtime changes.
[09:32] Sofia: Approved wording from design side; Grace checking customer interpretation.
[09:33] Tomas: Some trace-sharing links may pause for access review. I'll post approved debugging route.
[09:34] Luis: Does that stop the customer feed?
[09:35] Tomas: No feed change in that notice. Use the scoped local bundle for diagnostics.

## S080 · slack · #security-private

Source update: 2026-08-18T10:40:00Z · Available: 2026-08-18T10:40:00Z · Author: Zoe Hart

Access: security · Item: S080 · Revision: 1

Staging trace viewer leaks tenant display names through debug metadata across staging tenants.
Repro in the restricted page. No evidence here of production exposure. Tomas, stop shared trace
links while I check auth. Keep tenant examples out of the public incident note.

## S081 · slack · #eng

Source update: 2026-08-18T11:20:00Z · Available: 2026-08-18T11:20:00Z · Author: Tomas Silva

Access: company · Item: S081 · Revision: 1

Pausing shared trace links while access review is in progress. Use the approved per-run local
bundle for debugging. No change to the Harbor customer feed in this notice.

## S082 · slack · #design

Source update: 2026-08-18T15:18:00Z · Available: 2026-08-18T15:18:00Z · Author: Oscar Diaz

Access: company · Item: S082 · Revision: 1

HBR-63 tooltip correction accepted and shipped. No replay manifest because this is static copy;
Sofia and Grace checked it against the gap wording. The underlying freshness behavior is unchanged.

## J034 · jira · HBR-63 / clarify caught-up tooltip

Source update: 2026-08-18T16:00:00Z · Available: 2026-08-18T16:00:00Z · Author: Sofia Laurent

Access: company · Item: J034 · Revision: 1

Status: Review → Done. Assignee remains Oscar Diaz.
Grace/Sofia accepted the wording and Oscar shipped it. No manifest because there is no replay surface
in this change. Does not resolve missing customer source intervals or improve the engine's freshness.

## N013 · notion · Security / trace review

Source update: 2026-08-18T16:00:00Z · Available: 2026-08-18T16:00:00Z · Author: Zoe Hart

Access: security · Item: trace-review · Revision: 1

# Restricted staging trace review
The diagnostic trace viewer in staging exposes tenant display names to a second staging tenant
through a debug metadata endpoint. Reproduction is limited to that tool; no production exposure or
customer data export is established. Keep sample names and the reproduction here. Tomas is removing
shared trace links while I validate the authorization check. This note is security-compartment only.
Public communication can say trace sharing is paused pending access review. It cannot imply that
the public note itself disclosed a cross-tenant finding or a production incident.

## T036 · standup · Engineering coordination / excerpt

Source update: 2026-08-19T09:45:00Z · Available: 2026-08-19T09:45:00Z · Author: Mina Patel

Access: company · Item: T036 · Revision: 1

[09:31] Oscar: Tooltip shipped yesterday after Grace/Sofia acceptance. Processing behavior unchanged.
[09:32] Sara: Collecting first-attempt run links for the retro. They are harder to find than the final green checks.
[09:33] Jonah: Include the smaller work too. Otherwise the retro becomes only the three launch emergencies.
[09:34] Farah: Same for the new Loom plot. Research continues; fixed remains pilot selection.
[09:35] Ilya: Cedar limitations review tomorrow. No production integration ticket from me.

## S083 · slack · #proj-lens

Source update: 2026-08-19T10:15:00Z · Available: 2026-08-19T10:15:00Z · Author: Sara Kim

Access: company · Item: S083 · Revision: 1

For the retro, can each acceptance ticket link its first attempted run and why it was
rejected? I can find the eventual green result, but the path to it is scattered across threads.
No new template service; a few links in the existing ticket are fine.

## J035 · jira · REL-24 / client header compatibility

Source update: 2026-08-19T12:00:00Z · Available: 2026-08-19T12:00:00Z · Author: Alex Morgan

Access: company · Item: J035 · Revision: 1

Pinned 0.9 repro confirms header parsing failure in our compatibility path. Patch in
review; Grace is waiting for a candidate to send to Tidal. Empty-page iterator test still passes
in 0.8.3. Keeping this on REL-24.

## S119 · slack · #proj-harbor

Source update: 2026-08-19T12:20:00Z · Available: 2026-08-19T12:20:00Z · Author: Luis Ortega

Access: company · Item: S119 · Revision: 1

Keeping Friday afternoon for the handback doc. If another small integration issue arrives, put it
on the list rather than DMing Alex on leave. I can triage; can't promise every fix this week.

## S084 · slack · #research

Source update: 2026-08-19T15:10:00Z · Available: 2026-08-19T15:10:00Z · Author: Farah Qureshi

Access: company · Item: S084 · Revision: 1

Ben's latest plot is useful evidence to continue, not an enablement decision. Fixed stays selected
for Juniper. We still need to understand the customer tail, not win the easiest benchmark.

## T037 · standup · Engineering coordination / excerpt

Source update: 2026-08-20T09:45:00Z · Available: 2026-08-20T09:45:00Z · Author: Mina Patel

Access: company · Item: T037 · Revision: 1

[09:31] Grace: Review Aug 25 uses agreed scope. Purchase conversation is a separate thread.
[09:32] Victor: Understood. I need an approved screenshot, not a stronger deployment claim.
[09:33] Bea: ANC-51 reset-order wording nearly done. No new acceptance evidence attached.
[09:34] Evan: Good. Documentation closeout shouldn't look like another engine release.
[09:35] Luis: Preparing Alex C handback; maintaining coverage through the review as agreed.

## S085 · slack · #proj-harbor

Source update: 2026-08-20T11:40:00Z · Available: 2026-08-20T11:40:00Z · Author: Grace Liu

Access: company · Item: S085 · Revision: 1

Aug 25 review will use the accepted scope, including the JF-9 exception. Morgan has not asked us to
route operational dashboards. Victor: please keep purchase discussion separate from pilot acceptance.

## N014 · notion · Cedar / workshop draft checklist

Source update: 2026-08-20T15:00:00Z · Available: 2026-08-20T15:00:00Z · Author: Ilya Sokolov

Access: company · Item: cedar-draft · Revision: 1

# Cedar draft checklist
Join-synopsis prototype with bounded-memory experiments. The current plots cover three synthetic
distributions and one scrubbed Tidal sample; none measures Harbor recovery or adaptive scheduling.
Farah reviewed the limitations paragraph. Ben suggested a useful skew diagnostic; that exchange
does not make this a Loom deliverable. Submit the draft by August 28. Submission is not acceptance.
Open: adversarial keys, drift behavior and whether the update cost cancels the saved probes.

## S086 · slack · #research

Source update: 2026-08-20T16:12:00Z · Available: 2026-08-20T16:12:00Z · Author: Ilya Sokolov

Access: company · Item: S086 · Revision: 1

Workshop draft ready for Farah's last read. Three synthetic distributions plus the scrubbed Tidal
sample. The adversarial-key gap stays in limitations; I don't have a result to fill it with.

## T038 · standup · Engineering coordination / excerpt

Source update: 2026-08-21T09:45:00Z · Available: 2026-08-21T09:45:00Z · Author: Mina Patel

Access: company · Item: T038 · Revision: 1

[09:31] Bea: ANC-51 docs done. Same underlying 30-run report.
[09:32] Luis: Handback draft ready. Alex returns Monday, but I retain acting owner through Tuesday review.
[09:33] Mina: Correct. Handoff after review needs both people acknowledging it.
[09:34] Grace: Deletion answer still open. Morgan knows it's on the list; don't drop it from slides.
[09:35] Camille: Equipment/expense loose ends nearly closed. No staffing change to announce.

## S087 · slack · #proj-anchor

Source update: 2026-08-21T10:50:00Z · Available: 2026-08-21T10:50:00Z · Author: Evan Brooks

Access: company · Item: S087 · Revision: 1

ANC-51 documentation follow-up closed. Does not change the original 30-run evidence or establish
multi-region failover. Bea fixed the sequence description; no new engine deployment today.

## J036 · jira · ANC-51 / document reset order

Source update: 2026-08-21T11:00:00Z · Available: 2026-08-21T11:00:00Z · Author: Bea Collins

Access: company · Item: J036 · Revision: 1

Status: In Progress → Done. Assignee: Bea Collins.
Description now matches the accepted reset order. No new engine change, no new acceptance run,
no multi-region proof. The underlying ANC-46 report remains the same 30-run result.

## S120 · slack · #customer-tidal

Source update: 2026-08-21T12:30:00Z · Available: 2026-08-21T12:30:00Z · Author: Victor Allen

Access: company · Item: S120 · Revision: 1

Tidal wants another engineer in next month's SDK feedback session. Grace suggested Alex Morgan and
Bea; that sounds right. I'll send availability rather than booking over the Cedar review again.

## S088 · slack · #eng

Source update: 2026-08-21T15:30:00Z · Available: 2026-08-21T15:30:00Z · Author: Luis Ortega

Access: company · Item: S088 · Revision: 1

Handback draft ready for Alex C. I will stay acting Harbor owner through Tuesday's review per Mina's
note. Returning Monday isn't an automatic switch in the middle of acceptance prep.

## T039 · standup · Engineering coordination / excerpt

Source update: 2026-08-24T09:45:00Z · Available: 2026-08-24T09:45:00Z · Author: Mina Patel

Access: company · Item: T039 · Revision: 1

[09:31] Alex Chen: Back. Reading handback, not taking ownership by osmosis. Luis owns through review.
[09:32] Luis: Thanks. I'll stay runtime contributor after handback.
[09:33] Priya: Reviewing Evan's epoch note. Doesn't change his Anchor delivery ownership.
[09:34] Grace: Customer review tomorrow. Outcome acceptance still pending.
[09:35] Noah: Use the exact limitation list. No broader cohort or GA date slipped into the deck.

## S089 · slack · #proj-harbor

Source update: 2026-08-24T10:05:00Z · Available: 2026-08-24T10:05:00Z · Author: Alex Chen

Access: company · Item: S089 · Revision: 1

Back, reading Luis's handback. Thanks for keeping scope decisions separate from todo checkboxes.
He's still acting owner through tomorrow's review; I'll take over once we explicitly hand back.

## S090 · slack · #research

Source update: 2026-08-24T14:18:00Z · Available: 2026-08-24T14:18:00Z · Author: Priya Nair

Access: company · Item: S090 · Revision: 1

Reviewed Evan's follow-up epoch note. Still a reviewer, not reclaiming Anchor delivery. The question
about a second region needs a separate failure model; our single-region canary doesn't answer it.

## S134 · slack · #proj-harbor

Source update: 2026-08-24T15:30:00Z · Available: 2026-08-24T15:30:00Z · Author: Alex Chen

Access: company · Item: S134 · Revision: 1

Handback is taking a while because the acceptance set changed while I was away. That's useful
context, not a criticism of Luis. I'll read the decision notes before I close any of his open items.

## S121 · slack · #proj-quarry

Source update: 2026-08-24T16:05:00Z · Available: 2026-08-24T16:05:00Z · Author: Evan Brooks

Access: company · Item: S121 · Revision: 1

Quota retry estimate is taking longer because billing rounds requests differently from my local
counter. Need the cap in the same units before Mina can approve the trial. QRY-32 remains shipped.

## T040 · standup · Engineering coordination / excerpt

Source update: 2026-08-25T09:45:00Z · Available: 2026-08-25T09:45:00Z · Author: Mina Patel

Access: company · Item: T040 · Revision: 1

[09:31] Luis: Acceptance review at eleven, acting Harbor owner for it.
[09:32] Alex Chen: Joining to receive context. We'll explicitly hand back tomorrow if all clear.
[09:33] Grace: Morgan needs ops acknowledgment of limitations. A good meeting may precede acceptance.
[09:34] Zoe: Backup purge timing still not verified; no new customer guarantee.
[09:35] Victor: I won't describe an unsigned pilot outcome as a purchase.

## S091 · slack · #customer-juniper

Source update: 2026-08-25T12:10:00Z · Available: 2026-08-25T12:10:00Z · Author: Grace Liu

Access: company · Item: S091 · Revision: 1

Review went well. Morgan wants their ops lead to acknowledge the limitation list before they call
the agreed pilot accepted. That's pending; don't turn today's positive meeting into a signed outcome.

## J037 · jira · HBR-58 / pilot follow-up coordination

Source update: 2026-08-25T13:00:00Z · Available: 2026-08-25T13:00:00Z · Author: Luis Ortega

Access: company · Item: J037 · Revision: 1

Acceptance meeting complete; Morgan awaits ops lead acknowledgment of limitation list. Pilot outcome
acceptance not yet recorded. Handback to Alex Chen proposed effective Aug 26, pending his confirmation.

## N020 · notion · Customers / Juniper review notes

Source update: 2026-08-25T14:00:00Z · Available: 2026-08-25T14:00:00Z · Author: Grace Liu

Access: company · Item: juniper-review-0825 · Revision: 1

# Juniper review — selected notes
Attending: Morgan Bell and Rhea from Juniper operations; Grace, Noah, Luis and Alex Chen from Rook.
Morgan: the PAUSED wording is clearer; their team previously read "caught up" as a statement about
complete source data. Rhea wants the JF-9 exception visible in the weekly recap, not buried in a link.
Noah agreed. We demonstrated mirrored input and isolated result output. No operational dashboard
backend changed during this meeting.

Rhea: "I'm happy with the experiment, but I want the exact limitation list in the email before we
call it accepted." Morgan will confirm after that acknowledgment. Grace to send the list today.
Backup purge timing is still a question for Zoe; cache expiry is not the answer they asked for.
Alex Chen is receiving the handback. Luis remains acting engineering owner for this review and
will propose an explicit handback tomorrow. Sales/purchase next steps were not decided here.

## S092 · slack · #proj-harbor

Source update: 2026-08-25T16:25:00Z · Available: 2026-08-25T16:25:00Z · Author: Luis Ortega

Access: company · Item: S092 · Revision: 1

Alex C and I walked the open items. Proposing handback effective tomorrow: Alex engineering owner,
me runtime contributor. Still no full backup-purge answer. @achen please confirm.

## S093 · slack · #proj-harbor

Source update: 2026-08-26T09:10:00Z · Available: 2026-08-26T09:10:00Z · Author: Alex Chen

Access: company · Item: S093 · Revision: 1

Confirmed, taking Harbor engineering ownership back today. Luis stays on runtime integration.
Noah/Grace roles unchanged. I'll own getting the deletion question to an actual answer.

## J038 · jira · HBR-58 / pilot follow-up coordination

Source update: 2026-08-26T09:30:00Z · Available: 2026-08-26T09:30:00Z · Author: Mina Patel

Access: company · Item: J038 · Revision: 1

Assignee: Luis Ortega → Alex Chen. Status remains In Progress.
Explicit handback accepted today. Luis stays runtime contributor. Product/customer ownership unchanged.
Returning Aug 24 did not itself change the acting ownership before the Aug 25 review.

## T041 · standup · Engineering coordination / excerpt

Source update: 2026-08-26T09:45:00Z · Available: 2026-08-26T09:45:00Z · Author: Mina Patel

Access: company · Item: T041 · Revision: 1

[09:31] Alex Chen: Confirmed handback in thread this morning. Harbor engineering owner again today.
[09:32] Luis: Runtime contributor now. The coverage note will reflect it.
[09:33] Noah: Product role unchanged; Grace customer coordination unchanged.
[09:34] Alex Morgan: Relay patch candidate in review. Different Alex, different open issue.
[09:35] Hana: No new restart matrix this week. Don't duplicate the original report as new evidence.

## N015 · notion · Harbor / August coverage

Source update: 2026-08-26T10:00:00Z · Available: 2026-08-26T10:00:00Z · Author: Mina Patel

Access: company · Item: august-coverage · Revision: 2

# Harbor handback, effective August 26
Alex Chen returned August 24. Luis remained acting engineering owner through yesterday's acceptance
review. Alex and Luis have now explicitly handed Harbor engineering ownership back to Alex Chen.
Luis remains the runtime integration contributor. Noah remains product owner and Grace customer
enablement contact. There is no change to Alex Morgan's Relay ownership or Evan's Anchor ownership.

## S094 · slack · #security-private

Source update: 2026-08-26T14:00:00Z · Available: 2026-08-26T14:00:00Z · Author: Zoe Hart

Access: security · Item: S094 · Revision: 1

Authorization check fixed in staging and regression repro passes. Shared-link reopening still needs
Tomas's operational check. No new evidence of production exposure; keep that distinction intact.

## T042 · standup · Engineering coordination / excerpt

Source update: 2026-08-27T09:45:00Z · Available: 2026-08-27T09:45:00Z · Author: Mina Patel

Access: company · Item: T042 · Revision: 1

[09:31] Grace: Tidal pagination still good; client compatibility candidate not customer-confirmed.
[09:32] Alex Morgan: Keeping REL-17 closed and REL-24 open until the relevant check.
[09:33] Ilya: Cedar submission tomorrow. Review outcome obviously unknown.
[09:34] Farah: Good. Keep scope of the completed submission task narrow.
[09:35] Elena: Juniper acceptance pending ops response. We can wait a day for the right wording.

## S095 · slack · #proj-relay

Source update: 2026-08-27T10:30:00Z · Available: 2026-08-27T10:30:00Z · Author: Grace Liu

Access: company · Item: S095 · Revision: 1

Tidal still happy with pagination fix. REL-24 compatibility regression has a patch candidate but no
customer confirmation yet. Two issues, two outcomes; don't collapse them to "SDK broken".

## S096 · slack · #sales

Source update: 2026-08-27T14:15:00Z · Available: 2026-08-27T14:15:00Z · Author: Victor Allen

Access: company · Item: S096 · Revision: 1

Using "accepted shadow pilot" only after Grace says accepted. Purchase is a separate conversation.
Learned my July lesson. Does anyone have an approved screenshot without staging trace details?

## S122 · slack · #dev-infra

Source update: 2026-08-27T16:40:00Z · Available: 2026-08-27T16:40:00Z · Author: Tomas Silva

Access: company · Item: S122 · Revision: 1

On-call notes handed to Leo, pager test received. Ordinary rotation; no feature ownership changes.
I've left the Harbor rollback contact in its runbook so it doesn't get inferred from who's on pager.

## T043 · standup · Engineering coordination / excerpt

Source update: 2026-08-28T09:45:00Z · Available: 2026-08-28T09:45:00Z · Author: Mina Patel

Access: company · Item: T043 · Revision: 1

[09:31] Grace: Expect Morgan/ops acknowledgment today; I'll post when it arrives.
[09:32] Noah: Shadow scope unchanged, JF-9 exception visible, deletion question still open.
[09:33] Ilya: Final draft upload after standup. Submission only.
[09:34] Alex Chen: Planning next cohort estimate, not promising its delivery date.
[09:35] Camille: Month-end receipts done after today's last batch. Please stop buying duplicate dongles.

## S097 · slack · #customer-juniper

Source update: 2026-08-28T11:45:00Z · Available: 2026-08-28T11:45:00Z · Author: Grace Liu

Access: company · Item: S097 · Revision: 1

Morgan and ops lead accepted the agreed shadow-pilot scope today. Mirrored feed stays on, fixed
scheduling, JF-9 exception acknowledged. Backup purge question still open and acknowledged too.

## J039 · jira · HBR-58 / pilot follow-up coordination

Source update: 2026-08-28T12:00:00Z · Available: 2026-08-28T12:00:00Z · Author: Grace Liu

Access: company · Item: J039 · Revision: 1

Status: In Progress → Done. Assignee remains Alex Chen.
Juniper accepted agreed shadow-pilot scope August 28. JF-9 exception and open deletion question
acknowledged. HBR-65 remains open. This does not record a purchase or broader launch authorization.

## S098 · slack · #research

Source update: 2026-08-28T13:20:00Z · Available: 2026-08-28T13:20:00Z · Author: Ilya Sokolov

Access: company · Item: S098 · Revision: 1

Cedar submitted. I am closing the submission task, not claiming the paper got in. Reviews later.
Going outside for ten minutes before I notice another comma.

## J040 · jira · CED-9 / submit workshop draft

Source update: 2026-08-28T13:30:00Z · Available: 2026-08-28T13:30:00Z · Author: Ilya Sokolov

Access: company · Item: J040 · Revision: 1

Status: In Progress → Done. Assignee: Ilya Sokolov.
Draft submitted. This issue tracks submission only. Review outcome, adversarial-key experiments and
product integration are not complete. Cedar remains separate from the Harbor release decision.

## N016 · notion · Harbor / pilot outcome

Source update: 2026-08-28T15:30:00Z · Available: 2026-08-28T15:30:00Z · Author: Grace Liu

Access: company · Item: pilot-outcome · Revision: 1

# Juniper pilot outcome, August 28
Morgan Bell accepted the agreed shadow-pilot scope in today's review. The mirrored single-region
feed remains enabled; no operational dashboard routes to Rook. Fixed scheduling remains selected.
JF-9 hot-key query remains excluded from the latency acceptance set and visible in the limitations.
Juniper has not signed a purchase agreement in this record. GA and multi-region work have no approved
launch date. Full backup-deletion timing remains unanswered; Morgan acknowledged the open item.
Follow-up: estimate the next bounded query cohort and resolve the deletion policy question.

## S099 · slack · #general

Source update: 2026-08-28T16:10:00Z · Available: 2026-08-28T16:10:00Z · Author: Elena Markovic

Access: company · Item: S099 · Revision: 1

Good end to the month: Juniper accepted the scope we actually ran. Thanks to everyone who corrected
the plan along the way. Next cohort needs estimates; no GA date announcement from this milestone.

## T044 · standup · Engineering coordination / excerpt

Source update: 2026-08-31T09:45:00Z · Available: 2026-08-31T09:45:00Z · Author: Mina Patel

Access: company · Item: T044 · Revision: 1

[09:31] Grace: Juniper accepted the agreed shadow scope Friday. No operational dashboard switch.
[09:32] Noah: September page contains proposals. Multi-region and backup deletion remain open.
[09:33] Mei: QRY-32 shipped, QRY-38 awaiting bounded quota budget. I'm not all of Quarry.
[09:34] Ben: Loom still research; fixed still pilot. Next measurement should change what we know, not the slide.
[09:35] Ilya: Cedar submitted, no review result yet.
[09:36] Alex Chen: Harbor engineering mine again; Luis runtime, Evan Anchor. Let's keep those explicit.

## S100 · slack · #proj-harbor

Source update: 2026-08-31T10:15:00Z · Available: 2026-08-31T10:15:00Z · Author: Noah Williams

Access: company · Item: S100 · Revision: 1

September scratchpad is proposals, not commitments. Multi-region, deletion policy and broader query
coverage need work. The current shadow remains fixed-scheduling. Alex C is engineering owner again.

## S101 · slack · #proj-quarry

Source update: 2026-08-31T11:20:00Z · Available: 2026-08-31T11:20:00Z · Author: Mei Tan

Access: company · Item: S101 · Revision: 1

QRY-32 remains shipped. QRY-38 quota retry is still waiting on a bounded budget. I don't own the whole
Quarry roadmap just because I implemented 32; Evan is the design/delivery contact.

## N017 · notion · Engineering / September planning scratchpad

Source update: 2026-08-31T14:00:00Z · Available: 2026-08-31T14:00:00Z · Author: Noah Williams

Access: company · Item: september-scratchpad · Revision: 1

# September planning — proposals for discussion
Possible next cohort for Juniper; do not announce dates before engineering estimates. Loom remains
an experiment, not an enabled pilot flag. Quarry quota recovery needs a bounded plan. Relay's
pagination fix is confirmed by Tidal; its later client compatibility regression is tracked separately.
Open: backup purge timing, multi-region failure semantics, Cedar review outcome and whether a broader
customer replay changes the fixed/adaptive comparison. None is resolved by writing it into this page.

## S102 · slack · #office

Source update: 2026-08-31T14:30:00Z · Available: 2026-08-31T14:30:00Z · Author: Camille Dubois

Access: company · Item: S102 · Revision: 1

Receipts reconciled. September leave sheet open. No headcount change this month. Please don't edit
engineering coverage by moving names between the travel tabs again.
