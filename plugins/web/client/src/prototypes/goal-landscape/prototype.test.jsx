import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import {
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { snapshotSchema, sourceIds } from "./snapshot";
import { GoalLandscapePrototype } from "./prototype";
const saved = () =>
  snapshotSchema.parse(
    JSON.parse(
      readFileSync(
        resolve(
          homedir(),
          ".local/share/fyralis/previews/goal-landscape-20261108/snapshot.json",
        ),
        "utf8",
      ),
    ),
  );
beforeEach(() => {
  window.history.replaceState({}, "", "/?goal=docs");
  HTMLElement.prototype.scrollIntoView = vi.fn();
  window.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());
it("distinguishes an exact personal request from another person's suggestion without enabling a command", async () => {
  const snapshot = saved();
  const [first, second] = snapshot.goals[0].focus.gap.conditions;
  snapshot.person_id = first.interventions[0].person_id;
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  expect(
    screen.getByRole("region", { name: "Goal at a glance" }),
  ).toHaveTextContent("1 saved request needs your input");
  expect(
    screen.getByRole("heading", { name: "Your saved request" }),
  ).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: first.label })).getByText(
      first.interventions[0].action,
    ),
  ).toBeVisible();
  expect(
    within(screen.getByRole("region", { name: "Your part" })).getByRole(
      "button",
      { name: first.interventions[0].action },
    ),
  ).toBeVisible();
  await userEvent
    .setup()
    .click(
      within(
        screen.getByRole("navigation", { name: "Goal requirements" }),
      ).getByRole("button", { name: new RegExp(second.label) }),
    );
  expect(
    screen.getByRole("heading", { name: "Suggested clarification" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("heading", { name: "Your saved request" }),
  ).toBeNull();
  expect(
    screen.queryByRole("button", { name: /Send|Save reply|Adopt|Execute/ }),
  ).toBeNull();
});
it("binds curated copy to exact saved sources and preserves every condition and request", () => {
  const snapshot = saved();
  for (const entry of snapshot.goals) {
    const originalBytes = readFileSync(
      resolve(
        "../docs/reports/artifacts/goal-landscape-audit-20261108",
        entry.copy.source_file,
      ),
    );
    const original = JSON.parse(originalBytes.toString());
    expect(createHash("sha256").update(originalBytes).digest("hex")).toBe(
      entry.source_sha256,
    );
    expect(entry.focus.gap.conditions).toEqual(original.gap.conditions);
    expect(entry.focus.gap.answer?.coverage_statement).toBe(
      original.gap.answer.coverage_statement,
    );
    if (original.latest_next?.answer) {
      expect(
        entry.focus.latest_next.answer.segments.map((part) => part.text),
      ).toEqual(original.latest_next.answer.segments.map((part) => part.text));
      expect(entry.focus.latest_next.answer.coverage_statement).toBe(
        original.latest_next.answer.coverage_statement,
      );
      const retained = new Set(sourceIds(snapshot));
      for (const part of original.latest_next.answer.segments)
        for (const citation of part.citations)
          expect(retained.has(citation.evidence_id)).toBe(true);
    }
  }
  snapshot.goals[0].source_sha256 = "foreign";
  expect(() => snapshotSchema.parse(snapshot)).toThrow(/source has changed/);
});
it("leads with the situation and involvement, keeping assessment detail behind How we know", async () => {
  const snapshot = saved();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const overview = screen.getByRole("region", { name: "Goal at a glance" });
  expect(
    within(overview).getByRole("heading", {
      name: "Docs were reported live; the default version is still unverified.",
    }),
  ).toBeVisible();
  expect(overview).toHaveTextContent(
    "A later ticket mentions a page awaiting approval. Retention through Testnet II’s sunset also remains unverified.",
  );
  expect(overview).toHaveTextContent("Assessed Oct 23, 2026");
  expect(overview).toHaveTextContent(
    "No input is requested from you in this snapshot.",
  );
  expect(overview).toHaveTextContent("Limited evidence");
  expect(screen.queryByText("Reported so far")).toBeNull();
  expect(screen.queryByText("Evidence & reasoning")).toBeNull();
  const map = screen.getByRole("navigation", { name: "Goal requirements" });
  expect(map.querySelectorAll("[data-native-condition]")).toHaveLength(2);
  expect(map.closest("details")).toBeNull();
  expect(
    screen.getByText(snapshot.goals[0].focus.gap.brief.position),
  ).not.toBeVisible();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "How we know" }));
  const assessment = screen.getByRole("region", { name: "How we know" });
  expect(assessment).toHaveTextContent(
    snapshot.goals[0].focus.gap.brief.position,
  );
  expect(assessment).toHaveTextContent(
    snapshot.goals[0].focus.gap.answer.coverage_statement,
  );
  await waitFor(() =>
    expect(
      within(assessment).getByRole("heading", { name: "How we know" }),
    ).toHaveFocus(),
  );
  await user.click(
    within(assessment).getByRole("button", { name: /Back to overview/ }),
  );
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "How we know" })).toHaveFocus(),
  );
  expect(screen.queryByText(/% complete/)).toBeNull();
});

it("keeps exact follow-up and Ask writing through check/goal/source detours with only a GET source read", async () => {
  const snapshot = saved();
  const sourceId = snapshot.goals[0].focus.gap.conditions[0].evidence_ids[0];
  const fetch = vi.fn(
    async (url) =>
      new Response(
        JSON.stringify({
          evidence_id: decodeURIComponent(url.split("/").pop()),
          content: "Original source\n\nThe exact saved report.",
          kind: "document",
          source_locator: "saved-source",
          source_item_key: sourceId,
          source_created_at: "2026-07-27T12:00:00Z",
          recorded_at: "2026-07-27T12:00:00Z",
        }),
        { status: 200 },
      ),
  );
  vi.stubGlobal("fetch", fetch);
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Draft a follow-up" }));
  await waitFor(() =>
    expect(
      screen.getByRole("textbox", { name: "Follow-up message" }),
    ).toHaveFocus(),
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Follow-up message" }), {
    target: {
      value:
        "Confirm the exact page.\nKeep the qualification \u2014 \u6771\u4EAC.",
    },
  });
  await user.click(screen.getByRole("button", { name: /Ask Fyralis/ }));
  fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
    target: { value: "Which original report supports this?" },
  });
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  const selector = screen.getByRole("combobox", {
    name: "Choose a saved goal",
  });
  await user.selectOptions(selector, "erpc");
  await user.click(screen.getByRole("button", { name: "Draft a follow-up" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Follow-up message" }), {
    target: { value: "ERPC draft belongs to ERPC." },
  });
  await user.selectOptions(selector, "docs");
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue(
    "Confirm the exact page.\nKeep the qualification \u2014 \u6771\u4EAC.",
  );
  const condition = snapshot.goals[0].focus.gap.conditions[0];
  let detail = screen.getByRole("region", { name: condition.label });
  await user.click(
    within(detail).getByRole("button", { name: "Read source 1" }),
  );
  const source = await screen.findByRole("region", { name: "Original source" });
  await within(source).findByText("The exact saved report.");
  await user.click(within(source).getByRole("button", { name: /Back to/ }));
  await waitFor(() =>
    expect(
      within(screen.getByRole("region", { name: condition.label })).getByRole(
        "button",
        { name: "Read source 1" },
      ),
    ).toHaveFocus(),
  );
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue(
    "Confirm the exact page.\nKeep the qualification \u2014 \u6771\u4EAC.",
  );
  await user.click(screen.getByRole("button", { name: /Ask Fyralis/ }));
  expect(screen.getByRole("textbox", { name: "Ask Fyralis" })).toHaveValue(
    "Which original report supports this?",
  );
  await user.click(screen.getByRole("button", { name: "Close Ask Fyralis" }));
  await user.click(screen.getByRole("button", { name: "How we know" }));
  const assessment = screen.getByRole("region", { name: "How we know" });
  await user.click(within(assessment).getByText("Full coverage statement"));
  const citation = assessment.querySelector(".source-open");
  const disclosure = citation.closest("details");
  if (disclosure && !disclosure.open)
    await user.click(disclosure.querySelector("summary"));
  await user.click(citation);
  const assessmentSource = await screen.findByRole("region", {
    name: "Original source",
  });
  await within(assessmentSource).findByText("The exact saved report.");
  await user.click(
    within(assessmentSource).getByRole("button", {
      name: /Back to How we know/,
    }),
  );
  await waitFor(() => expect(citation).toHaveFocus());
  expect(
    within(assessment).getByText(
      snapshot.goals[0].focus.gap.answer.coverage_statement,
    ),
  ).toBeVisible();
  if (disclosure) expect(disclosure).toHaveAttribute("open");
  await user.click(
    within(assessment).getByRole("button", { name: /Back to overview/ }),
  );
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "How we know" })).toHaveFocus(),
  );
  expect(
    screen.getByRole("textbox", { name: "Follow-up message" }),
  ).toHaveValue(
    "Confirm the exact page.\nKeep the qualification \u2014 \u6771\u4EAC.",
  );
  const assessmentSourceId =
    snapshot.goals[0].focus.gap.answer.segments.flatMap(
      (part) => part.citations,
    )[0].evidence_id;
  expect(fetch.mock.calls).toEqual([
    ["/api/evidence/" + sourceId],
    ["/api/evidence/" + assessmentSourceId],
  ]);
  await user.click(screen.getByRole("button", { name: /Ask Fyralis/ }));
  await user.keyboard("{Escape}");
  await waitFor(() =>
    expect(screen.getByRole("button", { name: /Ask Fyralis/ })).toHaveFocus(),
  );
}, 15e3);
it("corrects a failed source read and ignores an old response after deliberate goal navigation", async () => {
  const snapshot = saved();
  const id = snapshot.goals[0].focus.gap.answer.segments.flatMap(
    (part) => part.citations,
  )[0].evidence_id;
  let release;
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(new Response("", { status: 503 }))
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          evidence_id: id,
          content: "Recovered original source.",
          kind: "document",
          source_locator: "saved",
          source_item_key: id,
          source_created_at: null,
          recorded_at: "2026-11-08T12:00:00Z",
        }),
        { status: 200 },
      ),
    )
    .mockImplementationOnce(
      () =>
        new Promise((resolve2) => {
          release = resolve2;
        }),
    );
  vi.stubGlobal("fetch", fetch);
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "How we know" }));
  const assessment = screen.getByRole("region", { name: "How we know" });
  const citation = assessment.querySelector(".source-open");
  const disclosure = citation.closest("details");
  if (disclosure && !disclosure.open)
    await user.click(disclosure.querySelector("summary"));
  await user.click(citation);
  await screen.findByRole("alert");
  await user.click(screen.getByRole("button", { name: "Try source again" }));
  await screen.findByText("Recovered original source.");
  await user.click(screen.getByRole("button", { name: /Back to How we know/ }));
  await waitFor(() => expect(citation).toHaveFocus());
  await user.click(citation);
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Choose a saved goal" }),
    "erpc",
  );
  release(
    new Response(
      JSON.stringify({
        evidence_id: id,
        content: "Old source must not replace ERPC.",
        kind: "document",
        source_locator: "saved",
        source_item_key: id,
        source_created_at: null,
        recorded_at: "2026-11-08T12:00:00Z",
      }),
      { status: 200 },
    ),
  );
  await waitFor(() =>
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("ERPC"),
  );
  expect(screen.queryByRole("region", { name: "Original source" })).toBeNull();
  expect(screen.queryByText("Old source must not replace ERPC.")).toBeNull();
});
it("reveals the full historical proposal and native target links without adoption or execution controls", async () => {
  const snapshot = saved();
  window.history.replaceState({}, "", "/?goal=bridge");
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  const user = userEvent.setup();
  await user.click(screen.getByText("Earlier suggestion"));
  const entry = snapshot.goals.find((item) => item.key === "bridge");
  const proposal = entry.focus.latest_next.answer.goal_next.recommendation;
  expect(screen.getByText(proposal.rationale)).toBeVisible();
  expect(
    screen.getByText("Requirements this could help advance"),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: /Adopt|Execute|Confirm|Send/ }),
  ).toBeNull();
  expect(screen.getByText(/Historical proposal/)).toBeVisible();
  await user.click(screen.getByText("Original suggestion & evidence"));
  expect(
    screen.getByText(entry.focus.latest_next.answer.coverage_statement),
  ).toBeVisible();
  for (const part of entry.focus.latest_next.answer.segments)
    expect(screen.getByText(part.text)).toBeVisible();
});

it.each(["stale", "closed", "satisfied"])(
  "keeps %s personal context from becoming a current request while retaining independent waiting requests",
  (state) => {
    const snapshot = saved();
    const goal = snapshot.goals[0].focus;
    const check = goal.gap.conditions[0];
    snapshot.person_id = check.interventions[0].person_id;
    if (state === "stale") goal.gap.freshness = "stale";
    if (state === "closed") goal.goal.status = "closed";
    if (state === "satisfied") check.status = "satisfied";
    snapshot.waiting.push({
      item_id: "saved-decision",
      user_object_id: snapshot.person_id,
      type: "decision",
      title: "Choose the retained scope",
      why: "An independent saved decision",
      required_input: "Confirm which scope to retain.",
      blocking_goal_ids: [goal.goal.goal_id],
      authority_binding_id: "read-only-fixture",
      created_at: "2026-11-08T12:00:00Z",
    });
    render(<GoalLandscapePrototype snapshot={snapshot} />);
    const involvement = screen.getByRole("region", { name: "Your part" });
    expect(involvement).toHaveTextContent("1 saved request needs your input");
    expect(involvement).toHaveTextContent("Confirm which scope to retain.");
    expect(
      screen.queryByRole("heading", { name: "Your saved request" }),
    ).toBeNull();
    expect(
      screen.getByRole("heading", { name: "Earlier recorded request" }),
    ).toBeVisible();
    expect(
      screen.getByRole("navigation", { name: "Goal requirements" }),
    ).not.toHaveTextContent("Input requested");
    expect(
      screen.queryByRole("button", { name: check.interventions[0].action }),
    ).toBeNull();
  },
);
it("brings the selected phone requirement and assessment to the reading edge without losing writing", async () => {
  vi.stubGlobal("innerWidth", 390);
  const snapshot = saved();
  const [first, second] = snapshot.goals[0].focus.gap.conditions;
  const user = userEvent.setup();
  render(<GoalLandscapePrototype snapshot={snapshot} />);
  await user.click(
    screen.getByRole("button", { name: "Draft a follow-up", exact: true }),
  );
  const message = screen.getByRole("textbox", {
    name: "Follow-up message",
    exact: true,
  });
  await user.clear(message);
  await user.type(message, "Keep this private draft.");
  await user.click(
    within(
      screen.getByRole("navigation", { name: "Goal requirements" }),
    ).getByRole("button", { name: new RegExp(second.label) }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: second.label, exact: true }),
    ).toHaveFocus(),
  );
  expect(HTMLElement.prototype.scrollIntoView).toHaveBeenLastCalledWith({
    block: "start",
  });
  await user.click(
    screen.getByRole("button", { name: "How we know", exact: true }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: "How we know", exact: true }),
    ).toHaveFocus(),
  );
  expect(HTMLElement.prototype.scrollIntoView).toHaveBeenLastCalledWith({
    block: "start",
  });
  await user.click(
    within(
      screen.getByRole("navigation", { name: "Goal requirements" }),
    ).getByRole("button", { name: new RegExp(first.label) }),
  );
  expect(
    screen.getByRole("textbox", { name: "Follow-up message", exact: true }),
  ).toHaveValue("Keep this private draft.");
});
