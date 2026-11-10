import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
afterEach(() => vi.unstubAllGlobals());
it("exposes account actions only after opening their disclosure", async () => {
  const preview = createPreviewApi();
  preview.delay(0);
  vi.stubGlobal("fetch", preview.fetch);
  vi.stubGlobal(
    "EventSource",
    class extends EventTarget {
      close() {}
    },
  );
  useUI.setState({
    section: "goals",
    inspectorOpen: false,
    utility: undefined,
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  );
  await screen.findByRole("button", { name: "Add goal" });
  const user = userEvent.setup();
  expect(
    screen.queryAllByRole("button", { name: "Company updates" }),
  ).toHaveLength(1);
  expect(
    screen.queryByRole("button", { name: "Sign out" }),
  ).not.toBeInTheDocument();
  await user.click(screen.getByText("Account", { selector: ".account-label" }));
  expect(screen.getByRole("button", { name: "Sign out" })).toBeVisible();
  await user.click(screen.getByText("Account", { selector: ".account-label" }));
  expect(
    screen.queryByRole("button", { name: "Sign out" }),
  ).not.toBeInTheDocument();
});
