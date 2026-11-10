import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { createPreviewApi } from "../preview/api";
import { useUI } from "../state/ui";
import { App } from "./App";

afterEach(() => vi.unstubAllGlobals());

it("recovers same-person writing and reviews another identity before discarding it", async () => {
  window.history.replaceState({}, "", "/");
  useUI.setState({
    section: "home",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    utility: undefined,
  });
  const preview = createPreviewApi();
  preview.delay(0);
  let person = "alice",
    context = "alice-0",
    expired = false,
    serial = 0;
  const response = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: {
        "X-Fyralis-Session-Context": context,
        "Content-Type": "application/json",
      },
    });
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input),
      method = init?.method ?? "GET";
    if (path === "/api/session") {
      if (method === "DELETE") {
        expired = true;
        return response({ authenticated: false });
      }
      if (method === "POST") {
        person = new Headers(init?.headers)
          .get("Authorization")
          ?.includes("bob")
          ? "bob"
          : "alice";
        context = `${person}-${++serial}`;
        expired = false;
      }
      if (expired) return response({ error: "authentication_required" }, 401);
      const original = await preview.fetch(input, init);
      return response({
        ...(await original.json()),
        context_required: true,
        session_context: context,
        actor_object_id: person,
        identity: {
          tenant_id: "test",
          principal_id: person,
          actor_object_id: person,
          policy_revision: "1",
        },
      });
    }
    if (
      expired ||
      new Headers(init?.headers).get("X-Fyralis-Session-Context") !== context
    )
      return response({ error: "session_changed" }, 401);
    const original = await preview.fetch(input, init);
    const headers = new Headers(original.headers);
    headers.set("X-Fyralis-Session-Context", context);
    return new Response(await original.text(), {
      status: original.status,
      headers,
    });
  });
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  const openWriting = async () => {
    const box = screen.queryByRole("textbox", { name: "Ask Fyralis" });
    if (!box)
      await user.click(
        (
          await screen.findAllByRole("button", {
            name: /Ask about your company/,
          })
        )[0],
      );
    return screen.getByRole("textbox", { name: "Ask Fyralis" });
  };
  fireEvent.change(await openWriting(), {
    target: { value: "Alice's private unsent question" },
  });
  client.setQueryData(["work", "private"], { text: "Alice-only cached work" });
  const loseSession = async () => {
    expired = true;
    await act(async () => {
      await expect(api.company()).rejects.toMatchObject({ status: 401 });
    });
    await screen.findByRole("heading", { name: "Open Fyralis" });
  };
  const signIn = async (key: string) => {
    fireEvent.change(screen.getByLabelText("Operator access secret"), {
      target: { value: key },
    });
    await user.click(screen.getByRole("button", { name: "Continue" }));
  };
  await loseSession();
  expect(client.getQueryData(["work", "private"])).toBeUndefined();
  await signIn("alice");
  await waitFor(async () =>
    expect(await openWriting()).toHaveValue("Alice's private unsent question"),
  );
  await loseSession();
  await signIn("bob");
  await screen.findByRole("heading", { name: "Sign in as another person?" });
  expect(
    screen.queryByDisplayValue("Alice's private unsent question"),
  ).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Cancel sign-in" }));
  await screen.findByRole("heading", { name: "Open Fyralis" });
  await signIn("alice");
  await waitFor(async () =>
    expect(await openWriting()).toHaveValue("Alice's private unsent question"),
  );
  await loseSession();
  await signIn("bob");
  await user.click(
    await screen.findByRole("button", { name: "Discard writing and continue" }),
  );
  await waitFor(async () => expect(await openWriting()).toHaveValue(""));
  expect(client.getQueryData(["work", "private"])).toBeUndefined();
  expect(
    fetch.mock.calls.filter(
      ([path, init]) => path === "/api/ask" && init?.method === "POST",
    ),
  ).toHaveLength(0);
}, 15000);
