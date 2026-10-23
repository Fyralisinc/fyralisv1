# Simanta's existing Goal relevance — 2026-10-13

## Correction

The earlier preview inspected only whether the canonical Person appeared in current Goal owner,
grounded or contextual Object fields. That count is zero, but it does not establish that no Goals
are relevant or linked indirectly to Simanta. The user correctly challenged that implication.

Read-only inspection of the same preview database finds:

- 14 current active Goal texts explicitly name Simanta; all are owned by Alpen Labs. One is
  declared and 13 are inferred pursuits.
- 28 current Evidence records have existing identity bindings to his canonical Person. Thirteen
  current Goals use those records as support: one declared and 12 inferred.
- The sets overlap on three Goals, giving 24 distinct Goals across these two evidenced paths.
- 190 Goals have supporting source passages mentioning Simanta; 110 have support passages with
  his attributed speech. These are source associations across potentially multiple topics, not
  a qualified ranking of personal priorities or permission to act for him.

Exact counts and proof boundaries are in the
[executed proof](artifacts/simanta-relevance-audit-20261013/proof.json).

## Original-source checks

| Existing Goal | Simanta's evidenced involvement | Standing |
| --- | --- | --- |
| Integrated MN0-to-announced-mainnet roadmap | September 17: asks Monika to own the integrated path, readiness gates, dependencies, operating cadence and escalation; functional leads retain execution/signoff. | Inferred |
| Connected partner co-marketing for mainnet | August 5: calls the connected campaign/story/execution strategy a P0 problem. | Inferred |
| Head of ecosystem marketing | July hiring meeting: discusses ownership/culture criteria and defers the final call to the hiring manager. | Inferred |
| Alpen recognition and credibility | August 7: discusses security/red-team work and frontier research as brand positioning. | Declared |

These are concise labels for existing saved outcomes, not new Goal records. Original dated
excerpts are preserved in
[verified excerpts](artifacts/simanta-relevance-audit-20261013/verified-excerpts.json).
Native source links are in
[canonical Person → Evidence → Goal paths](artifacts/simanta-relevance-audit-20261013/canonical-person-source-goal-links.json).
They do not establish current completion or universal CEO adoption of inferred pursuits.

## Requirement → paths → proof → remaining gap

Requirement: show existing company understanding relevant to the founder, without inventing it.
Affected read paths: Goal ownership/grounding/context, supporting Evidence, current identity bindings,
and the company projection's actor configuration. The preview currently selects the actor for
decision views but its Goal cards remain the company owner-scoped catalog. Person selection alone
does not supply a relevance projection.

Proof: actual current heads, original Goal support, current canonical identity bindings and selected
original passages were read. No model calls, company writes, authority changes, migration or paused
run resumption. The first broad correlated count query was cancelled after taking approximately a
minute; a bounded two-step support-ID query completes the same source-association audit in under a
second. This is audit-query timing, not product latency proof.

The misleading interpretation is corrected in the prior preview proof and current/journey/lesson
records. Existing data and earlier proof are preserved. No runtime relevance feature is added here;
the current view's failure to surface indirect involvement and priorities remains unresolved. No
new material authority decision or explicit deferral agreement changes decisions/TODO.

## Why company ownership and missing Person references occur

The user asks why these Goals are not owned by, or at least referencing, Simanta. Goal ownership
means the entity pursuing the outcome; current guidance explicitly permits company ownership and
distinguishes it from individual assignment. The company owner is also an admitted special source
scope. Ownership is immutable across revisions. A founder discussing or setting direction does not
automatically make each company pursuit their personal Goal.

References are a separate issue. The current contract has optional `grounded_objects` and
`contextual_objects`, but no separate requester, sponsor or priority-setting role. Grounded objects
are outcome participants; current guidance discourages adding a person solely because they report
a pursuit. Contextual participants may be selected when relevant to understanding the pursuit.
Admission checks the selected references and owner grounding; it does not require all material
source participants to appear as Goal links. These current-code rules explain the representation
boundary; they do not independently prove the exact historical rendered instruction.

Trace the actual saved roadmap, co-marketing and credibility versions instead of blaming the UI or
assuming the Person was unknown. In all three latest inspected calls, the frozen native Object
handle for Simanta is exposed; the desired outcome names him, but the model selects no Simanta
handle in either participant field. The co-marketing call chooses Alpen as owner and Ledger,
Flashbots, Fluid, Circle and Morpho as contextual participants. The latest roadmap includes Monika
and partner/context objects, while omitting Simanta. The saved records match those selections.
Some older versions did not expose Simanta's handle, so that earlier acquisition boundary differs.

The handle check reconstructs the scope-bound token from the saved assimilation Retrieval snapshot
and canonical Person, checks the native exposed-handle ledger, and verifies the selected company
owner token. Searching an opaque-handle list for a canonical ID would give a meaningless negative;
the trace artifact uses the scope-bound mapping instead. See
[executed saved-call comparison](artifacts/simanta-relevance-audit-20261013/person-reference-diagnosis.json).

Underlying requirement: preserve useful, source-backed relationships between people and company
pursuits, including direction/requests where established, so a founder view can surface them.
Affected producer/consumer paths: issued Person context → model Goal update → optional participant
admission → durable Goal record → owner-scoped product catalog. Source attribution survives in prose
and Evidence, but the structured participant omission and missing role projection remain unresolved.
No model call, migration, ownership rewrite, authority grant or runtime fix is performed by this
diagnosis. Current/journey/learnings record it; decisions/TODO need no new policy or deferral entry.
