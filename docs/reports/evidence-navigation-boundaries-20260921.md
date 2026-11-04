# Complete passage boundaries and live retest — 2026-09-21

The delivery defect is repaired; the overall live qualification gate still fails. No bulk resume.

## Implementation and mechanical proof

Evidence reads expand requested offsets to containing stored paragraphs (lines if there are no
paragraph separators). Responses include requested and delivered offsets plus neighboring ranges
of approximately1,000 characters, rounded to complete blocks. No source text is synthesized.
Overlap reuse and receipts use delivered intervals. A stored source section may itself be incomplete;
this is not a promise of sentence/semantic completeness across upstream section boundaries.

The previous failing request1500–2900 now delivers1432–2973; its after-range2973–3999 exposes the
previously unread discussion.59 focused tests passed across navigation, native MCP review, shared
identity and recovery. Ruff passed; focused helper mypy passed. Saved-data proof adapter now checks
delivered offsets. No new schema, migration, configuration, background work or tool was needed.

Modified provider helper/guidance, native prompt(v105), historical preflight reader(v104 preserved),
focused tests and offline proof adapter. Superseded arbitrary mid-paragraph clipping in this provider;
no compatibility flag/dual path. Canonical Evidence, old receipts and original offsets preserved.
Producer/consumer scan covered helper, CLI/MCP wiring, source-trial version reader and proof adapter.

## Frozen live test

Bundle: `~/fyralis-company-trial-alpen/evidence-navigation-live-20260921-02`; clone database
`fyralis_alpen_navigation_20260921_02`. Same two original records and paused566-State/zero-Goal baseline.
GPT-5.6-sol/medium; one provider invocation,300-second deadline. Preflight SHA256:
`4edfbddc5caebf308c4ca210986b33069587b63600311af57a2fa574bf8ecfc7`.
Frozen runtime hashes verified. No additional paid retry.

|Metric|Original full delivery|Raw selective ranges|Complete passages|
|---|---:|---:|---:|
|Seconds|178.687|179.348|206.857|
|Input tokens|259,259|345,103|355,705|
|Cached input|213,632|295,424|303,360|
|Uncached input|45,627|49,679|52,345|
|Output tokens|3,783|3,604|4,458|
|Tools|3|5|5|

The model batched two reads in one tool call: transcript request1800–2600 delivered1737–2600,
and Jira request4900–5500 delivered4125–6042. The latter includes acceptance criteria and the
operator-composition open decision. Exact source slicing verified. Neither range was cut inside a
stored paragraph. No continuation call occurred; the later transcript debate remained unread.
Thus complete-boundary delivery passed live, but autonomous continuation remains unqualified.

Two State versions, one inferred Goal and one investigation persisted without a staging repair.
State updates correctly preserve staging delivery, continuing nonblocking testing, optional ArgoCD
sync, the four-operator proposal with one internal, and absence of confirmed approval. The investigation
asks whether the proposal was accepted and which composition was signed off, supported by the read
Jira planning passage and the original Slack signal.

The Goal added **four independent operators**, whereas the Slack source proposes **four operators
including one internal**. The source used independent only for the five-operator target it regarded
as difficult. This added qualifier is unsupported. Inferred status and author scope were preserved,
but that does not excuse the changed desired outcome. The saved result was not edited to conceal it.
No causal link between this semantic error and passage-boundary delivery is established.

## Closeout and remaining work

Exact two routes published; replay used zero calls and preserved State/Goal/investigation/call-budget
fingerprints. Original run5 still566 State versions and zero Goals, with no active connections.
Public receipt: `artifacts/evidence-navigation-boundaries-20260921/verification.json`.

Single observations with differing Search queries/results do not isolate causal latency effects.
The live efficiency gate remains failed; boundary completion alone did not solve cost or sufficient
reading. Next work should use preserved requests to inspect context/round overhead and unsupported
qualifier generation before spending on another broad live iteration. Do not add a rigid semantic
validator to force this one answer or silently rewrite the failed Goal.

Updated current, journey, decisions, learnings, TODO and the passage plan. Retired raw clipping;
preserved historical versions/artifacts. No unrelated runtime changes, full-corpus processing or
new architecture were introduced.
