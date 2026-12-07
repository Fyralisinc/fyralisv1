import assert from "node:assert/strict";
import { build } from "esbuild";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const built = await build({
  absWorkingDir: root,
  stdin: {
    contents:
      "export {goalsUsingEvidence} from './src/app/answerGoals'; export {createPreviewApi} from './src/preview/api'; export {createScenario} from './src/preview/scenario'; export {api} from './src/api/client';",
    resolveDir: root,
    loader: "ts",
  },
  bundle: true,
  format: "esm",
  write: false,
});
const { goalsUsingEvidence, createPreviewApi, createScenario, api } =
  await import(
    "data:text/javascript;base64," +
      Buffer.from(built.outputFiles[0].text).toString("base64")
  );
const s = createScenario();
const records = Object.values(s.focuses).map(({ goal, gap }) => ({
  goal,
  gap,
}));
const originalFetch = globalThis.fetch;
const preview = createPreviewApi();
preview.delay(0);
globalThis.fetch = preview.fetch;
try {
  await api.session();
  const answer = await api.ask("What needs my attention first?");
  const groups = answer.segments.map((segment) =>
    goalsUsingEvidence(
      segment.citations.map((c) => c.evidence_id),
      records,
    ),
  );
  assert.deepEqual(
    groups.map((group) => group.map(({ goal }) => goal.goal_id)),
    [["acme"], ["growth"], ["atlas"]],
  );
  for (const group of groups) {
    const focus = await api.focus(group[0].goal.goal_id);
    assert.equal(focus.goal.goal_id, group[0].goal.goal_id);
    assert.ok(
      focus.gap.conditions.some((c) =>
        c.interventions?.some((i) => i.person_id === "synthetic-alex"),
      ),
    );
  }
  const { goal, gap } = records[0];
  const stripped = { ...goal, source_evidence_ids: [] };
  const assessmentOnly = {
    ...gap,
    brief: null,
    answer: null,
    conditions: [
      {
        ...gap.conditions[0],
        evidence_ids: ["condition-only"],
        interventions: [
          {
            ...gap.conditions[0].interventions?.[0],
            evidence_ids: ["intervention-only"],
          },
        ],
      },
    ],
  };
  for (const id of ["condition-only", "intervention-only"]) {
    assert.equal(
      goalsUsingEvidence([id], [{ goal: stripped, gap: assessmentOnly }])
        .length,
      1,
    );
    assert.equal(
      goalsUsingEvidence(
        [id],
        [
          {
            goal: stripped,
            gap: { ...assessmentOnly, goal_version_id: "other" },
          },
        ],
      ).length,
      0,
    );
    assert.equal(
      goalsUsingEvidence(
        [id],
        [
          {
            goal: stripped,
            gap: { ...assessmentOnly, freshness: "unavailable" },
          },
        ],
      ).length,
      0,
    );
  }
  assert.deepEqual(goalsUsingEvidence([], records), []);
  assert.deepEqual(goalsUsingEvidence(["unknown-source"], records), []);
  assert.deepEqual(goalsUsingEvidence([goal.desired_state], records), []);
  assert.deepEqual(goalsUsingEvidence(["condition-only"], []), []);
  const shared = [
    { goal: { ...goal, source_evidence_ids: ["shared"] } },
    { goal: { ...records[1].goal, source_evidence_ids: ["shared"] } },
  ];
  assert.equal(
    goalsUsingEvidence(["shared", "shared"], [...shared, shared[0]]).length,
    2,
  );
  assert.equal(
    goalsUsingEvidence(["shared"], [shared[0], { goal: stripped }]).length,
    0,
  );
  assert.equal(
    goalsUsingEvidence(
      ["shared"],
      [{ goal: { ...shared[0].goal, status: "closed" } }],
    ).length,
    1,
  );
  const unhandled = await api.ask("Explain lunar cheese");
  assert.equal(
    (unhandled.segments ?? []).flatMap((segment) =>
      goalsUsingEvidence(
        segment.citations.map((c) => c.evidence_id),
        records,
      ),
    ).length,
    0,
  );
  const empty = await api.ask("Saved attention", undefined, "visual_query", {
    visual_type: "goal_attention",
  });
  assert.deepEqual(empty.visual_result.goal_ids, []);
  const proposal = await api.ask("Pin this goal", "atlas", "action", {
    action: { type: "set_goal_pin", pinned: true },
  });
  assert.equal(proposal.proposed_action.confirmation_required, true);
  assert.equal((await api.company()).attention.length, 0);
  await api.setGoalPinned("atlas", true);
  const attention = await api.ask(
    "Saved attention",
    undefined,
    "visual_query",
    { visual_type: "goal_attention" },
  );
  assert.deepEqual(attention.visual_result.goal_ids, ["atlas"]);
  const navigation = await api.ask("Focus this goal", "atlas", "navigate");
  assert.equal(navigation.visual_result.goal_id, "atlas");
  const changes = await api.ask("Changes", "atlas", "visual_query", {
    visual_type: "model_diff",
  });
  assert(
    changes.visual_result.changes.every((change) => change.goal_id === "atlas"),
  );
  console.log(
    JSON.stringify(
      {
        status: "passed",
        checks: [
          "Native authored answer citations -> exact goal links -> native detail with actor intervention",
          "Canonical, matching assessment, condition and intervention evidence paths",
          "No text matching or invented link for unknown source",
          "Wrong-version and unavailable assessments do not link",
          "Multiple goals per source are retained; duplicate and superseded input records do not duplicate links",
          "Closed goals remain navigable without a new action claim",
          "Unsupported answer has no invented links",
          "Typed navigation and visual modes; empty attention; proposal does not mutate until confirmed",
        ],
        model_calls: 0,
        real_data_writes: 0,
      },
      null,
      2,
    ),
  );
} finally {
  globalThis.fetch = originalFetch;
}
