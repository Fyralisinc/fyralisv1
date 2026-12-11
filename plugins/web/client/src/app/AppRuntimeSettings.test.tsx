import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each([true, false])(
  "exposes app settings only with the host management grant (%s)",
  async (granted) => {
    window.history.replaceState({}, "", "/?view=company");
    useUI.setState({
      section: "goals",
      inspectorOpen: false,
      askOpen: false,
      utility: undefined,
    });
    const preview = createPreviewApi();
    preview.delay(0);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input, init) => {
        const response = await preview.fetch(input, init);
        if (String(input) === "/api/session" && response.ok) {
          const session = await response.json();
          return new Response(
            JSON.stringify({
              ...session,
              operations: { ...session.operations, runtime_settings: granted },
            }),
            {
              status: response.status,
              headers: { "Content-Type": "application/json" },
            },
          );
        }
        return response;
      }),
    );
    vi.stubGlobal(
      "EventSource",
      class extends EventTarget {
        close() {}
      },
    );
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>,
    );
    const user = userEvent.setup();
    await user.selectOptions(
      await screen.findByRole("combobox", { name: "Filter company goals" }),
      "all",
    );
    await user.click(screen.getByText("Account", { exact: true }));
    expect(
      Boolean(screen.queryByRole("button", { name: "Pilot settings" })),
    ).toBe(granted);
  },
);
