import assert from "node:assert/strict";
import { build } from "esbuild";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";

// Exercise the same client and attention selector as the browser, across rereads.
const root = fileURLToPath(new URL("..", import.meta.url));
const built = await build({
  absWorkingDir: root,
  stdin: {
    contents: `export {createPreviewApi} from './src/preview/api';
      export {api} from './src/api/client';
      export {homeAttention} from './src/app/homeAttention';`,
    resolveDir: root,
    loader: "ts",
  },
  bundle: true,
  define: {
    "import.meta.env.DEV": "false",
    "import.meta.env.VITE_FYRALIS_RELEASE_ID": "undefined",
  },
  format: "esm",
  write: false,
});
const { createPreviewApi, api, homeAttention } = await import(
  `data:text/javascript;base64,${Buffer.from(built.outputFiles[0].text).toString("base64")}`
);
const preview = createPreviewApi();
preview.delay(0);
const originalFetch = globalThis.fetch;
const originalStorage = Object.getOwnPropertyDescriptor(
  globalThis,
  "sessionStorage",
);
const originalWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
const originalHistory = Object.getOwnPropertyDescriptor(globalThis, "history");
const storageWindow = new JSDOM("", { url: "http://127.0.0.1:5187/" }).window;
Object.defineProperty(globalThis, "sessionStorage", {
  configurable: true,
  value: storageWindow.sessionStorage,
});
Object.defineProperty(globalThis, "window", {
  configurable: true,
  value: storageWindow,
});
Object.defineProperty(globalThis, "history", {
  configurable: true,
  value: storageWindow.history,
});
globalThis.fetch = preview.fetch;
const proved = [];
try {
  await api.session();
  const initial = await api.personalGoals();
  const catalog = await api.company();
  assert.equal(catalog.goal_index.goals.length, 9);
  assert.deepEqual(
    homeAttention(initial).map((g) => g.goal.goal_id),
    ["acme", "growth", "atlas", "onboarding"],
  );
  for (const goal of catalog.goal_index.goals) {
    const focus = await api.focus(goal.goal_id);
    assert.equal(focus.goal.goal_id, goal.goal_id);
    for (const segment of focus.gap.answer?.segments ?? []) {
      for (const citation of segment.citations) {
        assert.match(
          (await api.evidence(citation.evidence_id)).content,
          /SYNTHETIC/,
        );
      }
    }
  }
  proved.push(
    "Nine native goal reads and their cited sources; only four actionable personal goals",
  );

  await api.setGoalPinned("soc2", true);
  assert.ok((await api.company()).attention.some((a) => a.goal_id === "soc2"));
  await api.setGoalPinned("soc2", false);
  assert.ok(!(await api.company()).attention.some((a) => a.goal_id === "soc2"));
  proved.push("Pin and unpin survive native rereads");

  const attention = await api.ask(
    "What needs my attention?",
    undefined,
    "visual_query",
    { visual_type: "goal_attention" },
  );
  assert.deepEqual(
    new Set(attention.visual_result.goal_ids),
    new Set(["acme", "growth", "atlas", "onboarding", "hiring"]),
  );
  assert.ok(attention.visual_result.coverage);
  assert.equal(
    (await api.company({ q: "renewal" })).goal_index.goals.length,
    1,
  );
  const outcomePage = await api.outcomes("retention");
  assert.equal(
    outcomePage.items[0].latest_assessment.answer.goal_outcome.parent_effect
      .status,
    "not_supported",
  );
  assert.equal(outcomePage.next_cursor, null);
  const onboarding = await api.focus("onboarding");
  const question = onboarding.gap.inquiry_admission.questions[0];
  const clarification = await api.clarify("onboarding", {
    command_id: "synthetic-clarification-check",
    assessment_id: onboarding.gap.assessment_id,
    goal_version_id: onboarding.goal.version_id,
    question_id: question.investigation_id,
    response_text:
      "The first-value date is still unknown in this synthetic check.",
  });
  assert.match(
    (await api.evidence(clarification.evidence_id)).content,
    /SYNTHETIC HUMAN REPORT/,
  );
  await api.observe(
    "retention",
    outcomePage.items[0].expectation.expectation_id,
    {
      command_id: "synthetic-observation-check",
      expected_assessment_id: outcomePage.items[0].latest_assessment_id,
      text: "The checkpoint is scheduled; no later renewal result is known.",
    },
  );
  const scenario = (await api.scenarios())[0];
  const comparison = await api.scenarioComparison(scenario.scenario_id);
  assert.equal(
    comparison.comparison.scenario.allowed_actions.includes("accept"),
    true,
  );
  assert.equal(comparison.comparison.routes[0].current, null);
  assert.equal((await api.context("atlas")).state_changes.length, 1);
  proved.push(
    "Personal Ask includes decision-only goals; bounded search/context; precise outcomes; admitted clarification and action observations use actual client commands; route comparison is available",
  );

  const stale = await api.decision("atlas-route");
  preview.changeDecision();
  await assert.rejects(
    api.commitDecision(stale, "review"),
    (e) => e.status === 409,
  );
  const fresh = await api.decision("atlas-route");
  const recorded = await api.commitDecision(fresh, "review");
  assert.equal(recorded.status, "committed");
  assert.equal((await api.decision("atlas-route")).chosen_option_id, "review");
  assert.equal((await api.waiting()).length, 1);
  assert.equal(
    (await api.focus("atlas")).gap.assessment_id,
    "atlas-assessment-1",
  );
  proved.push(
    "Stale decision -> refresh -> explicit corrected commit -> saved receipt; no invented goal completion",
  );

  const next = await api.resolveNext(
    "retention",
    "retention-v1",
    "retention-assessment-1",
  );
  await api.acceptNext(next);
  assert.equal(
    (await api.focus("retention")).latest_next.acceptance.status,
    "recommendation_only",
  );
  proved.push(
    "Recommendation acknowledgement rereads without claiming execution",
  );

  preview.failPersonal(true);
  await assert.rejects(api.personalGoals(), (e) => e.status === 503);
  preview.failPersonal(false);
  assert.deepEqual(
    homeAttention(await api.personalGoals()).map((item) => item.goal.goal_id),
    ["acme", "growth", "atlas"],
  );
  assert.equal(
    (await api.focus("onboarding")).gap.conditions.some(
      (item) => item.status === "unknown",
    ),
    true,
  );
  preview.incomplete(true);
  assert.equal((await api.personalGoals()).core.items.length, 0);
  preview.incomplete(false);
  proved.push(
    "Failed personal read -> explicit restore -> successful read; incomplete coverage is controllable",
  );

  const answer = await api.ask("What needs my attention first?");
  assert.deepEqual(
    answer.segments.map((segment) => segment.citations[0].evidence_id),
    [
      "synthetic-acme-source",
      "synthetic-growth-source",
      "synthetic-atlas-source",
      "synthetic-hiring-source",
    ],
  );
  for (const segment of answer.segments) {
    for (const citation of segment.citations)
      await api.evidence(citation.evidence_id);
  }
  assert.match(
    (await api.ask("What is the office weather?")).answer,
    /no authored answer/,
  );
  proved.push(
    "Authored Ask answer has resolvable citations; unsupported question is explicit",
  );

  preview.resolveAcme();
  assert.deepEqual(
    homeAttention(await api.personalGoals()).map((g) => g.goal.goal_id),
    ["growth", "atlas"],
  );
  const resolved = await api.focus("acme");
  assert.equal(resolved.latest_next, null);
  assert.ok(resolved.gap.conditions.every((c) => c.status === "satisfied"));
  assert.match(
    (await api.evidence(resolved.gap.brief.evidence_ids[0])).content,
    /signed the renewal/,
  );
  proved.push(
    "Later cited resolution removes personal action and obsolete recommendation",
  );

  assert.equal((await fetch("https://example.invalid/")).status, 403);
  await assert.rejects(
    api.refreshBrief("acme", "acme-v1", "test"),
    (e) => e.status === 403,
  );
  await api.logout();
  await assert.rejects(api.personalGoals(), (e) => e.status === 401);
  await api.login("fictional-demo-only");
  assert.equal((await api.personalGoals()).person_id, "synthetic-alex");
  assert.equal(createPreviewApi().data.decisions[0].status, "open");
  proved.push(
    "No network fallback or model refresh; synthetic sign-out/in; fresh session resets scenario",
  );
  console.log(
    JSON.stringify(
      { status: "passed", checks: proved, model_calls: 0, real_data_writes: 0 },
      null,
      2,
    ),
  );
} finally {
  globalThis.fetch = originalFetch;
  if (originalStorage)
    Object.defineProperty(globalThis, "sessionStorage", originalStorage);
  else delete globalThis.sessionStorage;
  if (originalWindow)
    Object.defineProperty(globalThis, "window", originalWindow);
  else delete globalThis.window;
  if (originalHistory)
    Object.defineProperty(globalThis, "history", originalHistory);
  else delete globalThis.history;
  storageWindow.close();
}
