# First-class capabilities within Learning — implementation and Alpen proof

The isolated branch is `codex/learning-first-class-capabilities`. Its integrated parent is
`a8b0732931911c1062a7fb381d57b2a814f3ee7d`: a private-index snapshot of the current working
integration, including source/tests/docs beyond the old branch HEAD. The original checkout and
its index were not switched or reset. The preparation manifest is
`/Users/rachinkalakheti/fyralis-capability-learning-20261022-01/integrated-snapshot.json`.
Historical untracked experiment bundles were inventoried and left in place, rather than hydrated
and copied through iCloud. Their ledgers and paused runs were not resumed.

## What is implemented

A Goal remains desired change. A capability is a Learning-owned, evidence-backed account of
bounded existing ability. Its operating program is part of its versioned definition. State remains
observed company facts and existing learned assessments. No capability identity/catalog is mirrored
into State, and no Goal is promoted into an established ability.

`semantic_loop/capabilities.py` defines the pure core:

- Stable host-issued capability identity; existing provider Object; active/retired lifecycle;
  record version and a separate definition version.
- Definition: name, bounded outcome, inputs, outputs, conditions, exclusions, unknowns, concrete
  steps/roles and conditional handoffs. Each step/handoff carries exact observed-State quotations.
- Macro steps reference exact micro capability versions. The same type supports either scale;
  composition determines the relationship. Unsupported references, composition cycles and stale
  writes are rejected before any member of a batch is persisted.
- Episode: an identified occurrence, reported step progress, uncertainty and supporting observations.
  Updating an episode increments the record version without rewriting its reusable definition.
- Scientific meaning assessment retains the current grounding/case-separation/falsification rules.
  Valid references and declared case counts do not establish semantic truth or independence.

`semantic_loop/capability_store.py` adds immutable publication and version rows in migration094.
The batch commits atomically. A command can replay its acknowledged publication but cannot replace
it. New writes require the exact active v48 native Learning question and an unpaused pass. The full
input context, delivered discovery/earlier-question prefix and digest are retained; reads/publication reauthorize uncited inputs, prior capability
reads, Source/State and Goal dependencies through the native Learning reader. The same native
discovery authorizer protects completed shared Learning and a capability publication prefix. Shared ancestors are
deduplicated only inside one authorization boundary, never across model/tool calls. A connection
counter gate verifies that repeated immutable reads reuse the authorized record within that boundary;
a different principal is still denied and the following boundary observes revoked access. Records follow
the existing Learning principal/policy scope; this does not introduce cross-principal sharing.

Native Learning exposes `read_learning_capabilities` and `publish_learning_capabilities` in the
actual MCP server and CLI allowlist. They use the existing128-tool ceiling. Invalid capability
publications share the ordinary per-question correction counter. Publication does not silently
complete the research question: its ordinary final effect settles that question, and its durable
outcome separately records capability writes. Existing canonical inquiry tools handle material
unknowns. There is no new model role, discovery classifier, queue or background worker.

Preparation offers at most eight authorized provider-scoped capabilities, ranked using the existing
lexical term helper and the hypothesis/Goal. Exact reads are available to Learning. This is bounded
orientation, not a complete-company recall claim. Unchanged capability sets reuse conversation
delivery; a changed version or question scope replaces/clears the set. Full native contexts and
fresh authorization are preserved independently of that transport reuse.

Goal assessment and Next freeze relevant capability views and the original Evidence behind their
State support, including extended support ancestry. Derived programs are not factual citations.
The Question/semantic/provider path carries these views; release, feedback reuse and restart retain
their full authorization dependencies. Goal conditions can name exact capabilities/steps and explain
their application. Native admission checks those references. Current Goal reads preserve the links.
An inferred Goal still cannot authorize Next execution.

Capability publication also emits an object-scoped change through the existing Goal delivery path,
in the publication transaction. Delivery and the shared Next/Outcome freshness and acceptance
checks authorize the complete sealed publication before using event metadata. Missing authority
hides the event; transient authorization faults roll back delivery for retry. Capability publication
uses the existing provider-object publisher locks fenced by Goal acceptance. Capability-only
updates can invalidate a dependent assessment without fabricating a new State observation.
No separate Goal scheduler or direct mutation of Goal intent is added.

## Concrete Alpen loop

The fixture retains seven exact archived original bodies, dates and locators and one actual inferred
Goal: `goal:be52b27a6614fef3191e03629aee84ab`. The Goal seeks a practiced cross-functional release
and upgrade promotion process, including staging/testing and product/engineering handoffs. Its
three original supports are restored together. Native fixture IDs and the provider Object are
remapped, and State summaries and model outputs are authored/source-reviewed test inputs. Source
envelopes are adapted through test-native Evidence/State writers. This does not requalify connector
intake, Assimilation extraction or historical document-snapshot handling.

The bounded demonstrated macro ability is **Deliver an identifiable Alpen Testnet release**. It
composes **Identify a Testnet deployment candidate** and **Deploy a bounded Testnet code change**.
The program connects code identity, the described staging/testing interface and Testnet deployment.
The July7 report of a recent first Testnet3 production deployment precedes the separately dated
July17 deployed commit reported September4. These are the two assessed deployment cases; records
about one incident are not counted as independent cases. They do not prove consistent execution of
every described gate. Mainnet readiness, complete QA/product signoff and the requested isolated
branch/image-build handoff remain unverified.

The September7 hotfix original is physically withheld from the initial fixture ingestion. Later it
reports a Testnet proving hotfix already applied, outside the release branch and absent on mainnet;
revert versus release/mainnet update remains a decision. The native loop then:

1. Creates the two micro capabilities and macro program through the actual Learning MCP tools.
   An invalid assessment receives actionable rejection; the corrected atomic publication succeeds.
   Repeating its command returns the same records. A subsequent invalid ordinary effect proves
   the correction counter is shared, followed by successful question completion.
2. Publishes a Goal assessment that explicitly links its condition to the macro's two steps and
   uses delivered original Evidence. Fresh composition replays the completed Learning pass and
   Goal command without launching a provider; a new write against the closed question is denied.
3. Ingests the withheld original and settles raw-change delivery before program revision, giving
   the next test a current Goal assessment.
4. Adds the hotfix episode: deployment is reported done; staging verification remains unknown.
   The deployment record becomes v2 while its definition stays v1.
5. Narrows the reusable deployment definition to preserve the branch-parity exception. Its record
   becomes v3/definition v2. The macro's old component reference now requires review.
6. Explicitly revises the supported parent to reference that micro version and retain the missing
   image-build, signoff and mainnet decision evidence. The macro becomes v2/definition v2; review
   is cleared. The candidate-identification micro capability remains v1.
7. Delivers the capability changes through the existing router, proves the previously current Goal
   assessment becomes stale, then publishes a fresh assessment explaining the mainnet decision.
   The final consumer uses the actual Goal MCP tools, reads the original sources and corrects one
   malformed submission within its existing budget. Its saved condition names the exact capability
   and steps. The Goal's original version and inferred standing remain unchanged.
8. Restarts, reads the saved result, denies access after revoking an uncited discovery original outside the selected question
   (the separate image-build context), restores access and recovers the exact saved answer. Another principal cannot guess
   its way into these scoped records. Initial-cutoff reads return initial versions without later
   component warnings; explicitly requesting a later version at that cutoff is rejected.

This is a **processing-order replay**. The actual Goal and its policy evidence were inferred/datable
after some operational records. Withholding one later-delivered original proves this fixture's
input boundary, not historical forecasting or a no-future-leakage longitudinal comparison. The
earlier frozen longitudinal experiments remain untouched and gain no qualification from this run.

## Proof, failures and limits

The pure core gate ran before persistence. Scoped final checks cover the capability core, native
Alpen loop, material delivery/reuse, existing Learning tool budget, ordinary native Gap/Next replay
and the updated public contract snapshot. Strict type checks cover the new core/store/schema
helper and the affected native Learning, Answering and Goal services. Final exact receipts and
database retirement evidence live under
`/Users/rachinkalakheti/fyralis-capability-learning-20261022-01/qualification/`.

Final scoped result: **35 passed in38.31s** (`final-tests-03.txt`); strict mypy passes on14
affected source files (`final-types.txt`), and scoped Ruff and whitespace checks pass. The public
contract snapshot is regenerated and checked. `final-build.json` freezes41 runtime, schema and
test/config paths. A final restoration of an unchanged SQL literal's formatting is separately
recorded with asserted identical Python AST; no behavior changed after the suite.

| Requirement | Affected paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Existing ability has its own identity and detailed program | Pure contracts, native Learning, immutable store | Two micro records and one composed macro; exact support, partial fields, cycle/stale rejection and successful correction | Authored assessments do not establish autonomous discovery or semantic independence |
| Later evidence changes the right level | Learning episode/revision, parent reads, existing Goal change router | Episode leaves definition unchanged; definition revision flags parent; explicit parent revision and capability-only Goal invalidation | No broad autonomous maintenance or reliability claim |
| Programs reach and inform Goal work | Goal preparation, original-source delivery, provider wire, native admission/read projection | Actual Goal MCP reads originals, corrects a malformed submission and persists the hotfix finding with exact capability/step uses | No matched usefulness gain over ordinary Learning; inferred Goal does not authorize Next |
| Private metadata and stale inputs cannot bypass authority | Publication receipt, change visibility, shared Next/Outcome fence, publisher locks | Uncited discovery-input revocation/restoration, different-principal denial, historical cutoff, hidden/visible Next events, lock assertion and rollback/retry | No cross-principal sharing or adversarial concurrent production qualification |
| Results survive restart without another provider | Learning/Goal durable publication and replay | Fresh composition replays completed commands; acknowledged publication is idempotent; closed-question writes fail | No live-model or process-crash success-rate claim |

The main receipt is `alpen-capability-loop.json`: exact fixture provenance, ID mapping, native MCP
arguments/results, saved Learning contexts, Goal turns/conditions, initial and later records and
terminal native outcomes. Test process creation is forbidden; the MCP runner writes authored
responses locally. No physical model process or embedding transport is used and no live budget is
opened. Scripted provider-session counters in the native journal are not physical model calls.

Preserved intermediate failures include strict JSON/tuple decoding, fixture State-dimension and
Goal-support mistakes, MCP annotation resolution, and a currentness/authorization recursion bug.
The latter exhausted connections in an owned empty fixture: reauthorizing immutable inputs must
not recursively reassess current descendants. Exact historical reads now separate those concerns,
and the successful parent-revision, historical-cutoff and privacy/restart gates exercise the fix.
A later native consumer attempt hit the existing 60-second SSE timeout. A diagnostic rerun passed
and traced repeated immutable capability reads opening connections; the final boundary-local record
reuse removes that repeated work and is tested directly. This is not a controlled benchmark or a
live speedup/production-liveness claim. Another initially passing replay delivered programs without
their supporting originals; the final proof requires the actual hotfix finding and citations, not
mere program presence in a prompt.

This proves provider-free native mechanics with authored outputs over reviewed originals. It does
not prove autonomous discovery, semantic judgment across a company, improved work over ordinary
Learning, long-range usefulness, company-scale recall/latency, cross-principal knowledge transfer,
production operation or manufacturing execution. Those require separately scoped evidence and,
where necessary, explicit authorization for model calls. No serving runtime is deployed here.

## Lifecycle closeout

Added: pure contracts, two native tables, v48/promptv60, MCP/read/publication integration, Goal
dependency delivery, focused fixture/tests and current schema/report/plan records. Modified:
current composition, Learning/Question contexts, source delivery, feedback/recovery authorization
and Goal read projection. No old domain writer is made a second capability writer.

Removed now: no historical experiments, ledgers, migrations, company records or human pauses.
All48 recorded owned empty test databases are absent in the final catalog check; fixtures retired
them after exact-OID/no-client checks. `database-retirement.json` records no retained owned copy and
`disk-after.txt` records36GiB available on the Data volume. No full company database copy is created.
Deliberately preserved: existing State capability ratings, their original meaning,
Assimilation behavior, Goal intent/action authority, workers, all old requests with absent optional
fields and experimental fork libraries as historical evidence. No temporary dual-write path,
feature flag, generic ObjectKind, UI or new operational service needs later cleanup.

Records updated meaningfully: current position and dated journey; decisions for first-class identity
and existing authorization/change fences; learnings for historical authorization versus currentness
and source-backed use; TODO for the completed authorized core and unrun live/value qualification.
