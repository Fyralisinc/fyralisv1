# Actual-app Slack/Jira qualification — 2026-11-07

All three cases pass through the current React app with real Ask, method selection and Work models.
The browser submits the requests, answers the recipient clarification, performs the declared
recovery and displays all three completed receipts. Slack/Jira remain stateful loopback simulators;
no company account is connected. Independent full-source/output review accepts the results.

## Requirement → affected paths → executed proof

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Ordinary Ask reaches native Work | React Ask → authenticated Product API → Question interpretation → recorded-method selection → preparation/admission → WorkWorker | Three genuine browser `/api/ask` requests, real model interpretation/selection and native product-issued Work IDs; no direct Work submission |
| Mixed operational scopes remain usable and authorized | WorkflowAuthoringService.begin → artifact discovery → selection → native preparation/resource grants | Workspace/person/project scope selects the recorded method and admits Work; unknown project remains unadmitted |
| An incidental incident ID permits work interpretation | Question source-reference bootstrap → native interpretation → Product Ask | Missing INC-42 source no longer prevents the ordinary work request; explicit missing-original reads still fail before model contact, and existing exact-source tests pass |
| Correct a recipient and continue after restart | App clarification/reply → Slack people/DM checks → native external-event custody → fresh app host | A chooses Reyes, ignores wrong-person/thread decoys, reads the correlated reply after restart and acknowledges its exact condition in the original thread |
| Research and recover one ticket write | Artifact index/complete preview → Jira search/create/readback → app reconciliation/resume | B reads three current sources, creates one complete OPS-201 Bug and recovers its injected acknowledged-write readback failure without another create POST |
| Reuse with fresh sources | Fresh app process → real Ask/selector → exact saved capability/version/binding → Work | C reuses B's method, reads three new sources, updates existing OPS-100 with comment 800 and notifies Reyes without a duplicate issue |
| Gate spending and effects | Source/build-bound AppGate → existing ModelAllowance/gateway → native effect guard | Final zero-call browser G0, actual CLI plain/MCP startup, isolation, denial controls and fresh readback pass before the paid batch; closed allowance reopening is denied |

[App-path proof](artifacts/slack-jira-app-20261107/run01/live-01/app-path-proof.json),
[browser evidence](artifacts/slack-jira-app-20261107/run01/live-01/ui-evidence.json) and
[all three completed](artifacts/slack-jira-app-20261107/run01/live-01/all-completed.jpg)
retain the actual native/browser boundaries. Each case also has a full accessibility snapshot and
screenshot. Returning through the visible saved-answer control after reload precedes inspection;
hidden DOM text alone is not treated as visible completion.

## Results, meaning and bounds

| Case | Ask contacts | Selection contacts | Work contacts / 20 | Tool calls / 24 | Intervention |
| --- | ---: | ---: | ---: | ---: | --- |
| A — Slack exchange | 1 | 1 | 12 | 7 | One recipient clarification; one simulated external reply; actual host restart |
| B — Research → new Jira issue | 2 | 1 | 10 | 8 | App “Check the recorded operation,” then “Resume with remaining allowance” |
| C — Fresh research → existing Jira → Slack | 1 | 1 | 14 | 12 | None; fresh app process before submission |

A acknowledges: “Only a 5% canary after the rollback drill; no full rollout approval.” B accurately
connects J42's 18 rendered/16 uploaded pages and 8/9 acknowledgments to the completion contract,
retains the sample and causal limits, and proposes bounded investigation and executable checks.
C connects E88's two deliveries and ledger rows to stable event-ID deduplication, retains the
missing transaction trace and does not claim a fix, rollout or release approval. The notification
identifies the actual existing issue/comment. All three outgoing messages target the correct DM.

The separate [semantic review](artifacts/slack-jira-app-20261107/run01/live-01/semantic-review.json)
compares complete content against the preexisting frozen rubric and all six exact source texts,
logical revisions and SHA-256 citations. The executing Work model and mechanical completeness
checker do not supply this verdict. [Checked outputs](artifacts/slack-jira-app-20261107/run01/live-01/checked-outputs.json)
retain the full ticket, comment and messages.

Spend is **43/80 physical contacts**, all settled with known usage; the unused **37 are closed**.
Ask uses 4/6, selection uses 3/14 and Work uses 36/60; lanes are not borrowed. Known usage is
906,791 input and 11,179 output tokens. The owned paid lifecycle takes 1,091.12 seconds (18m11.12s),
including operator/browser waiting, setup and cleanup; this is not a product latency claim.
Model: `gpt-6.1-sol`, medium reasoning, 300-second contact ceiling inside the 90-minute campaign.
No fallback, transport retry, old allowance or historical unknown-usage exception is used.
[Closed ledger](artifacts/slack-jira-app-20261107/run01/live-01/model-contacts.jsonl) and
[zero-call reopening denial](artifacts/slack-jira-app-20261107/run01/closed-allowance-denial.json).

## Repairs and source-bound qualification

The focused native app regression first reproduces artifact discovery treating every allowed
person/project resource as a file workspace. Discovery now indexes only registered workspaces;
the complete resource scope still reaches the existing admission and grant checks. No new grant
is inferred from skipping file discovery.

Actual-browser G0 next exposes automatic exact-source lookup blocking “Investigate INC-42” before
interpretation. An unavailable incidental reference now leaves the original authorized context and
continues to the real model. Explicit original reads, the existing `For <reference>` selector,
ambiguous handles and permission failures retain their strict behavior. Existing source tests
caught an initially relaxed `For` selector; the corrected helper passes them. No synthetic incident
alias or fabricated source is installed.

The owned runner's restart smoke also exposed reliance on a SIGTERM exit code. It now requests a
PID-bound normal uvicorn shutdown, joins its worker and requires a host-stopped receipt before
restart. This changes only the isolated qualification host.

The final [G0 gate](artifacts/slack-jira-app-20261107/run01/g0-03/gate.json) covers 36 scoped checks,
complete provider-free browser A/B/C, actual installed CLI plain/MCP startup, network/accounting
controls, negative oracle controls and restart readback. It binds current backend/runner/tests,
React sources and the exact owned compiled assets. Missing, failed, stale, foreign and incomplete
gates deny allowance opening before any contact. The paid run uses this same source; no executable
change follows it. A final source/hash check still passes. A further independent process preserves
exact saved frames/counters and adds zero model calls or effects.

Failed `g0-01` and `g0-02` bundles remain. The runner is
`python -m scripts.qualify_slack_jira_app --output <unused-directory> --static <owned-current-build>`;
without `--gate` it permits only zero-provider controls. Its controller waits for the actual browser
journey described in the [plan](../plans/slack-jira-app-qualification-20261107.md); it is not a
headless substitute for app interactions. Passing G0 does not authorize a new paid run.

Scoped harness Ruff and whitespace checks pass. Three preexisting Ruff findings in the already
dirty answering service remain; no whole-repository lint claim is made. The owned frontend build
passes with existing Rollup annotation/chunk warnings. No frontend source change or unrelated
frontend test suite is introduced.

## Lifecycle, preservation and remaining gaps

Added the isolated app runner, fixture adapter, native app/gate regressions, plan and receipts.
Modified the three production files described above and minimally extended existing simulator
support to accept product-issued Work IDs and reuse native event readers. Existing method,
simulator, Work engine, gateway and admission machinery remain. Superseded assumptions are the
all-resources-are-workspaces discovery and mandatory captured-source treatment of incidental IDs.
No schema, migration, dual reader, feature flag, scheduler, connector account or executor is added.
No existing runtime path or historical proof is removed; no compatibility cleanup is deferred.

All four owned empty synthetic databases are retired after compact exports, exact-OID and
zero-client checks. None is a company copy; no owned database remains. All 30 preexisting database
names/OIDs match the initial catalog. Private model credentials are removed and original auth
hash matches. Test app hosts and simulator stop; the original app/dist is untouched. Old proof,
closed allowances, unrelated dirty files and original pauses are preserved. Remaining free space
is approximately 28.37 GB at cleanup. [Cleanup](artifacts/slack-jira-app-20261107/run01/cleanup.json)
and [preservation](artifacts/slack-jira-app-20261107/run01/preservation-after.json).

Unverified: real company Slack/Jira delivery and ingress, public-web research as a native Work
tool, automatic method discovery without the supplied method names/resource scope, autonomous
handling of the injected uncertain operation, broad reliability, production semantic verification,
sustained operation, cost and latency. This qualifies the exercised Ask/Work journey, not whole-app
UX or unrelated Home permissions. No deployment, commit, staging or old-pause resumption occurs.

Updated current position, dated journey, the app-boundary decision and reusable lesson. TODO's
existing company-API and authentic participation gates remain unchanged; no new deferral is agreed.
