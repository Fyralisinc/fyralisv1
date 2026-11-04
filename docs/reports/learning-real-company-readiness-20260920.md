# Real-company Learning test readiness — 2026-09-20

Prepared the [autonomous discovery protocol](../plans/fyralis-v1-learning-real-company-discovery.md)
and inspected available Alpen source metadata. Company/reviewer selection and a private founder
baseline are pending the user's answer. No live model call, database mutation, source collection or
change to Learning was made. The independent Alpen run and monitor remain paused.

The available snapshot has 21,621 private normalized observations and 29 public records. For a
provisional initial cutoff before August 1, source update timestamps put 10,118 Slack messages, 818
Notion documents, 1,290 Jira records and 196 meeting transcripts before the cutoff. These are
metadata counts, not approved early-packet membership or verified historical body availability.

At least 47 Notion documents and 631 Jira records were created before the cutoff but changed in the
later window. Their current bodies cannot be released early based on creation dates. Code inspection
also found that exported Jira comments use the comment date for both creation and update, and
Fireflies transcripts use the meeting date for both fields. Those normalizations do not establish
comment-edit or transcript-version history. Public-page publication dates likewise do not prove the
captured page body existed at the initial cutoff. These sources need version qualification or explicit
exclusion before an honest held-out test; no production normalizer change is proposed here.

The [paused semantic audit](alpen-paused-semantic-quality-audit-20260920.md) documents partial
State coverage, zero Goals and existing assimilation defects. Reusing that mixed-date checkpoint as
an early company snapshot would conflate discovery quality with coverage and temporal leakage. A
selected test must use a separate earlier-only target with verified identity/Goal capabilities and
ordinary Evidence-to-State processing. Do not silently seed curator-written company State.

The protocol separates autonomous question selection, evidence-grounded insight, later development,
causal identification and the founder's actual judgment. The current baseline will measure what is
new to the reviewer now; it will not be presented as their historical knowledge unless contemporary
records support that claim. No target questions or founder beliefs have been fabricated.

Metadata counts, source-manifest hashes and limitations are recorded in
`artifacts/learning-real-company-discovery-20260920/readiness.json`. Runtime/contracts/schema/
migrations/configuration/tests remain unchanged; no old path or evidence was deleted. Current and
journey record preparation only; no new implementation decision, reusable runtime lesson or agreed
deferral warrants changes to decisions/learnings/TODO. Execution and founder-value results remain
pending, not failed or complete.
