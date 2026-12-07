import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { useUI } from "../state/ui";
import { createPreviewApi } from "../preview/api";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  HTMLElement.prototype.scrollIntoView = vi.fn();
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
});
afterEach(() => vi.unstubAllGlobals());
function setup(
  configure?: (preview: ReturnType<typeof createPreviewApi>) => void,
) {
  const preview = createPreviewApi();
  preview.delay(0);
  configure?.(preview);
  const fetch = vi.fn(preview.fetch);
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), fetch, preview };
}
it("shows the goal situation and remaining checks before asking for the founder's help", async () => {
  const { user, preview } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const position = await screen.findByRole("region", {
    name: "Where things stand",
  });
  const path = screen.getByRole("region", { name: "Path to completion" });
  const help = path;
  expect(
    position.compareDocumentPosition(path) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  const map = within(path).getByRole("group", { name: "Goal completion map" });
  expect(
    within(map).getByRole("button", { name: /Certification route chosen/ }),
  ).toBeVisible();
  expect(
    within(path).getByRole("article", {
      name: "Certification route chosen",
      hidden: true,
    }),
  ).not.toBeVisible();
  await user.click(screen.getByRole("button", { name: "1 blocked" }));
  const check = within(path).getByRole("article", {
    name: "Certification route chosen",
  });
  expect(within(check).getByText("Certification route chosen")).toBeVisible();
  expect(
    within(map).getByRole("button", { name: /Rollback verification/ }),
  ).toBeVisible();
  expect(
    within(map).getByRole("button", { name: /Legal launch approval/ }),
  ).toBeVisible();
  expect(within(map).getAllByRole("button")).toHaveLength(4);
  expect(
    within(map).getByRole("button", { name: "Met Security approved" }),
  ).toBeVisible();
  const reason = preview.data.focuses.atlas.gap.conditions.find(
    (condition) => condition.label === "Certification route chosen",
  )!.summary;
  expect(within(path).getByText(reason)).toBeVisible();
  await user.click(within(check).getByText("Certification route chosen"));
  expect(within(path).getByText(reason)).not.toBeVisible();
  await user.click(within(check).getByText("Certification route chosen"));
  expect(within(path).getByText(reason)).toBeVisible();
  await user.click(
    within(help).getByRole("button", { name: /Review decision: Choose Atlas/ }),
  );
  expect(
    await screen.findByRole("dialog", { name: "Decision workspace" }),
  ).toBeVisible();
});
it("makes the directory scannable and keeps assessment prose behind Preview", async () => {
  const { user } = setup();
  await user.click(
    await screen.findByRole("button", { name: "Company goals" }),
  );
  const card = await screen.findByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  expect(
    within(card).getByRole("img", { name: /1 of 4 checks met/ }),
  ).toBeVisible();
  expect(
    within(card).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  ).toHaveAccessibleDescription(/Blocked.*1 of 4 checks met/);
  expect(within(card).queryByText(/Security is approved/)).not.toBeVisible();
  await user.click(within(card).getByText("Preview", { exact: true }));
  expect(within(card).getByText(/Security is approved/)).toBeVisible();
});

it("qualifies earlier check counts and never presents mismatched counts as current", async () => {
  const { user } = setup((preview) => {
    preview.data.focuses.atlas.gap.freshness = "stale";
    preview.data.focuses.atlas.goal.standing = "inferred";
    preview.data.focuses.acme.gap.goal_version_id = "earlier-version";
  });
  await user.click(
    await screen.findByRole("button", { name: "Company goals" }),
  );
  const atlas = await screen.findByRole("article", {
    name: "Launch Atlas for enterprise customers",
  });
  expect(
    within(atlas).getByRole("img", {
      name: "Earlier assessment · 1 of 4 checks met",
    }),
  ).toHaveAttribute("data-historical", "true");
  const acme = screen.getByRole("article", {
    name: "Keep Acme’s renewal on track",
  });
  expect(within(acme).queryByRole("img")).toBeNull();
  expect(within(acme).getByText("Progress unknown")).toBeVisible();
  await user.click(
    within(atlas).getByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  expect(
    await screen.findByRole("region", { name: "Path to completion" }),
  ).toHaveAttribute("data-historical", "true");
  expect(
    within(screen.getByRole("main", { name: "Goal detail" })).queryByText(
      "Proposed goal",
    ),
  ).not.toBeInTheDocument();
});
it("returns to the updated goal overview after cancelling and correcting an unconfirmed choice", async () => {
  const { user, fetch } = setup();
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const main = await screen.findByRole("main", { name: "Goal detail" });
  main.scrollTop = 360;
  await user.click(
    screen.getByRole("button", { name: /Review decision: Choose Atlas/ }),
  );
  await user.click(
    await screen.findByRole("button", {
      name: /Request a formal limited-launch exception review/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).endsWith("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(0);
  await user.click(
    screen.getByRole("button", {
      name: /Wait for full certification before setting the launch date/,
    }),
  );
  await user.click(screen.getByRole("button", { name: "Confirm choice" }));
  expect(
    await screen.findByRole("status", { name: "Decision recorded" }),
  ).toBeVisible();
  await waitFor(() => expect(main.scrollTop).toBe(0));
  const earlierMap = screen.getByRole("group", { name: "Goal completion map" });
  expect(earlierMap).toHaveAttribute("data-historical", "true");
  expect(within(earlierMap).getAllByRole("button")).toHaveLength(4);
  expect(
    within(earlierMap).getByRole("button", { name: "Met Security approved" }),
  ).toBeVisible();
  expect(
    screen.getByText(
      "Wait for full certification before setting the launch date.",
    ),
  ).toBeVisible();
  expect(
    screen.getByRole("button", {
      name: /Review details: Confirm the release engineer/,
    }),
  ).toBeVisible();
  expect(
    fetch.mock.calls.filter(
      ([url, init]) =>
        String(url).endsWith("/commit") && init?.method === "POST",
    ),
  ).toHaveLength(1);
});

it("keeps requirements neutral without inventing a completion state", async () => {
  const { user } = setup((preview) => {
    for (const condition of preview.data.focuses.atlas.gap.conditions)
      condition.status = "unknown";
  });
  await user.click(
    await screen.findByRole("button", {
      name: /^Open (?:goal: )?Launch Atlas for enterprise customers$/,
    }),
  );
  const position = await screen.findByRole("region", {
    name: "Where things stand",
  });
  expect(screen.queryByRole("button", { name: "4 unconfirmed" })).toBeNull();
  expect(within(position).queryByText("0 of 4 checks met")).toBeNull();
  expect(position.querySelector(".goal-check-track")).toBeNull();
  const path = screen.getByRole("region", { name: "Path to completion" });
  expect(
    within(path)
      .getByRole("group", { name: "Goal completion map" })
      .querySelectorAll('button[data-status="unknown"]'),
  ).toHaveLength(4);
});
