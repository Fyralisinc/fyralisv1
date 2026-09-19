import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { useUI } from "../state/ui";
import { App } from "./App";

function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>,
  );
}

describe("Fyralis product shell", () => {
  beforeEach(() => {
    window.history.replaceState({}, "", "/?fixture");
    useUI.setState({
      selectedGoalId: undefined,
      inspectorOpen: false,
      waitingOpen: true,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  });

  it("renders the current Goal projection and Waiting-on-You", async () => {
    renderApp();
    expect(
      await screen.findByRole("button", {
        name: /Atlas is live for enterprise customers, blocked/i,
      }),
    ).toBeVisible();
    expect(screen.getByText("Choose Atlas certification route")).toBeVisible();
  });

  it("opens Goal Focus without replacing the company canvas", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Atlas is live for enterprise customers, blocked/i,
      }),
    );
    expect(
      await screen.findByText(
        "Legal approval and rollback verification remain.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText("The team can execute enterprise launches."),
    ).toBeVisible();
    expect(screen.getByText("Structured Goal Map")).toBeVisible();
  });

  it("commits a Waiting-on-You decision and removes it from the queue", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByText("Choose Atlas certification route"),
    );
    expect(
      await screen.findByRole("dialog", { name: "Decision workspace" }),
    ).toBeVisible();
    await user.click(
      screen.getByRole("button", {
        name: /Ship under the approved exception/i,
      }),
    );
    expect(
      screen.queryByRole("dialog", { name: "Decision workspace" }),
    ).not.toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: /Waiting on You\s*0/i }),
    ).toBeVisible();
  });

  it("opens Waiting-on-You from the responsive entry point", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: "Open Waiting on You, 1 items",
      }),
    );
    expect(
      screen.getByRole("dialog", { name: "waiting workspace" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Open" }));
    expect(
      await screen.findByRole("dialog", { name: "Decision workspace" }),
    ).toBeVisible();
  });

  it("accepts a route scenario from its contextual workspace", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(await screen.findByRole("button", { name: "Scenarios" }));
    await user.click(
      await screen.findByRole("button", { name: "Accept route" }),
    );
    expect(await screen.findByText("accepted")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Accept route" }),
    ).not.toBeInTheDocument();
  });

  it("accepts and then revokes delegated authority", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", { name: "Delegations" }),
    );
    await user.click(await screen.findByRole("button", { name: "Accept" }));
    expect(await screen.findByText("accepted")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: "Revoke" }));
    expect(await screen.findByText("revoked")).toBeVisible();
  });

  it("acknowledges a material change and updates its unread count", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", { name: /Notifications\s*1/i }),
    );
    await user.click(await screen.findByRole("button", { name: "Mark read" }));
    expect(await screen.findByText("read")).toBeVisible();
    expect(
      screen.getByRole("button", { name: /Notifications\s*0/i }),
    ).toBeVisible();
  });

  it("asks a grounded company question in context", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(
      await screen.findByRole("button", {
        name: /Ask Fyralis anything about your company/i,
      }),
    );
    await user.type(
      screen.getByRole("textbox", { name: "Ask Fyralis" }),
      "Why is Atlas blocked?",
    );
    await user.keyboard("{Enter}");
    expect(
      await screen.findByText(/Legal approval and rollback verification/i),
    ).toBeVisible();
  });
});
