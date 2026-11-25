import { getAskReturn } from "../test/askSurface";
import { findAskSurface, getAskSurface } from "../test/askSurface";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  render,
  screen,
  within,
  waitFor,
  fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createPreviewApi } from "../preview/api";
import { createScenario } from "../preview/scenario";
import { useUI } from "../state/ui";
import { App } from "./App";
import { AnswerGoalLinks } from "./AnswerGoalLinks";

describe("answer to goal continuity", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/");
    useUI.setState({
      section: "home",
      selectedGoalId: undefined,
      inspectorOpen: false,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  });
  afterEach(() => vi.unstubAllGlobals());
  it("bounds shared-source links without claiming a common blocker", async () => {
    const s = createScenario();
    const onOpen = vi.fn();
    render(
      <AnswerGoalLinks
        records={Object.values(s.focuses).slice(0, 3)}
        onOpen={onOpen}
      />,
    );
    const links = screen.getAllByRole("button", { hidden: true });
    expect(links).toHaveLength(3);
    expect(links[0]).toBeVisible();
    expect(links[1]).toBeVisible();
    expect(links[2]).not.toBeVisible();
    expect(
      screen.getByText(/A shared source may describe different work/),
    ).toBeVisible();
    const user = userEvent.setup();
    await user.click(screen.getByText("1 more linked goal"));
    await user.click(
      screen.getByRole("button", {
        name: "Open goal from answer: Launch Atlas for enterprise customers",
      }),
    );
    expect(onOpen).toHaveBeenCalledWith("atlas", expect.any(HTMLButtonElement));
  });
  it("keeps a real client answer through a source, goal, edited draft and return without another Ask", async () => {
    const preview = createPreviewApi();
    preview.delay(0);
    const fetch = vi.fn(preview.fetch);
    vi.stubGlobal("fetch", fetch);
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={
          new QueryClient({
            defaultOptions: {
              queries: { retry: false },
              mutations: { retry: false },
            },
          })
        }
      >
        <App />
      </QueryClientProvider>,
    );
    await user.click(
      (
        await screen.findAllByRole("button", { name: /Ask about your company/ })
      )[0],
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Ask Fyralis" }), {
      target: { value: "What needs my attention first?" },
    });
    await user.click(screen.getByRole("button", { name: "Send to Fyralis" }));
    let result = await findAskSurface();
    let open = within(result).getByRole("button", {
      name: "Open goal from answer: Keep Acme’s renewal on track",
    });
    await user.click(within(result).getByText(/How we know/));
    expect(
      within(result).getByText("Keep Acme’s renewal on track — team update"),
    ).toBeVisible();
    await user.click(
      within(
        within(result)
          .getByText("Keep Acme’s renewal on track — team update")
          .closest("article")!,
      ).getByRole("button", { name: "Read original source ↗" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Close source" }),
    );
    await user.click(open);
    expect(result).not.toBeVisible();
    await user.click(
      await screen.findByRole("button", {
        name: "Review blocker: Review Maya’s recovery commitments before the October 20 renewal call.",
      }),
    );
    await user.click(screen.getByText("Draft a message", { exact: true }));
    await user.clear(
      screen.getByRole("textbox", { name: "Follow-up message" }),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Follow-up message" }),
      { target: { value: "Maya, can we review the recovery commitments?" } },
    );
    await user.keyboard("{Escape}");
    await user.click(
      screen.getByRole("button", { name: /Return to conversation/ }),
    );
    result = await findAskSurface();
    open = await within(result).findByRole("button", {
      name: "Open goal from answer: Keep Acme’s renewal on track",
    });
    expect(result).toBeVisible();
    const followUp = within(result).getByRole("textbox", {
      name: "Ask Fyralis",
    });
    await user.click(followUp);
    expect(followUp).toHaveFocus();
    expect(
      screen.getAllByRole("main", { name: "Ask Fyralis conversation" }),
    ).toHaveLength(1);
    expect(getAskSurface()).toBe(result);
    await user.click(open);
    await user.click(
      await screen.findByRole("button", {
        name: "Review blocker: Review Maya’s recovery commitments before the October 20 renewal call.",
      }),
    );
    expect(
      screen.getByRole("textbox", { name: "Follow-up message" }),
    ).toHaveValue("Maya, can we review the recovery commitments?");
    expect(
      fetch.mock.calls.filter(([path]) => String(path) === "/api/ask"),
    ).toHaveLength(1);
    await user.keyboard("{Escape}");
    await user.click(
      screen.getByRole("button", { name: /Return to conversation/ }),
    );
    await user.click(getAskReturn(/^← /));
    expect(
      screen.queryByRole("main", {
        name: "Ask Fyralis conversation",
        hidden: true,
      }),
    ).toBeNull();
    expect(screen.getByRole("main", { name: "Goal detail" })).toBeVisible();
  });
});
