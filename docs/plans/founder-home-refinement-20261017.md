# Founder Home refinement after the populated audit

## Requirement and lifecycle before implementation

The founder should see a useful next move without scrolling through repeated explanations, find
each goal's decisions and interventions together, and see a recorded choice distinguished from
the assessment that preceded it. Saved team progress and met checks should be legible on Home.

- Modify the actual PersonalGoalHome/HomeGoalCard path, shared intervention presentation and Home
  styling. Group requests with an available linked goal without suppressing independent actions;
  keep requests with unavailable goal context independently reachable. Preserve existing personal
  ordering, source/actor/freshness gates and failed-read recovery. No invented priority.
- Replace the duplicated Home decision block and verbose card framing with a compact goal agenda.
  Keep DecisionRequests for company and incomplete/unavailable personal contexts.
- Add ephemeral acknowledgements of successful decision commands, bound to the exact goal version
  and assessment visible before the command. Show these in Home, goal detail and Company (including child summaries) until the basis
  changes; dismissing the global receipt must not restore contradictory current-looking copy.
  No canonical assessment/check mutation, inferred condition resolution or durable handoff claim.
- Modify App command-success wiring and GoalBrief presentation. Retain explicit confirmation,
  native version conflict correction, source authorization and sign-out/reload lifetime boundaries.
- Show existing saved position on other linked goals; distinguish current met checks from remaining,
  unknown and older records. Correct catalog group counts if the observed misleading footer is
  reached in this pass. No ownership inferred from absent interventions.
- Tests/proof: targeted selectors/rendering, native-client scenario checks, type/build and the
  actual populated browser journey at desktop/mobile, including conflicting decision correction,
  edit/copy/navigation, failed read/retry and later resolution. No unrelated suites.
- Preserve backend APIs/schema/migrations/configuration, real Alpen data/runtime/ledgers, budgets
  and pauses. No paid calls or external messages. Publish the refined synthetic build on5187.
- Remove superseded Home-only CSS/markup, preserve historical proofs/fixtures, and record exact
  product limits. Durable handoff/reminder tracking is a remaining capability gap, not a mocked fix.
