import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import {
  StaffCaseActivation,
  StaffCaseAskPreview,
} from "./StaffCaseActivation";

afterEach(() => vi.unstubAllGlobals());

it("previews a staff instruction, recovers the same request after a dropped response and confirms only the latest reviewed plan", async () => {
  const posted: { path: string; body: Record<string, string> }[] = [];
  const method = {
    capability_id: "review-invoices",
    capability_version: 2,
    binding_version: 1,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      const body = JSON.parse(String(init.body));
      posted.push({ path, body });
      if (posted.length === 1) throw new Error("Reply lost");
      const updated = body.instruction?.includes("five");
      const value = path.endsWith("/preview")
        ? {
            method,
            expires_at: "2099-12-03T10:00:00Z",
            token: updated ? "updated" : "original",
            plan: {
              opening: { source: "invoice-source", keys: ["invoice number"] },
              follow_up_seconds: updated ? 300 : 60,
            },
          }
        : { method, subscription_id: "cases-001" };
      return new Response(JSON.stringify(value), {
        headers: { "content-type": "application/json" },
      });
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaffCaseActivation authoringId="teach-1" method={method} />
    </QueryClientProvider>,
  );
  const user = userEvent.setup();
  const field = screen.getByRole("textbox", {
    name: "When should this method follow up?",
  });
  fireEvent.change(field, {
    target: { value: "Check invoices after one minute." },
  });
  await user.click(
    screen.getByRole("button", { name: "Preview follow-up rules" }),
  );
  await screen.findByRole("alert");
  await user.click(
    screen.getByRole("button", { name: "Preview follow-up rules" }),
  );
  expect(
    await screen.findByText("invoice number", { exact: true }),
  ).toBeVisible();
  expect(await screen.findByText("60", { exact: true })).toBeVisible();
  expect(posted[0].body.request_id).toBeTruthy();
  expect(posted[1].body.request_id).toEqual(posted[0].body.request_id);
  fireEvent.change(field, {
    target: { value: "Check invoices after five minutes." },
  });
  expect(
    screen.queryByRole("button", { name: "Activate these rules" }),
  ).not.toBeInTheDocument();
  await user.click(
    screen.getByRole("button", { name: "Preview follow-up rules" }),
  );
  expect(await screen.findByText("300", { exact: true })).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Activate these rules" }),
  );
  expect(await screen.findByText(/cases-001/)).toBeVisible();
  expect(posted[2].body.request_id).not.toBe(posted[1].body.request_id);
  expect(posted[3]).toEqual({
    path: "/api/work/staff-cases/confirm",
    body: { token: "updated" },
  });
});

it("requires a click to confirm the exact signed preview from Ask", async () => {
  const method = {
    capability_id: "collections",
    capability_version: 1,
    binding_version: 1,
  };
  const review = {
    method,
    title: "Cash collections",
    expires_at: "2099-12-03T10:00:00Z",
    token: "a".repeat(64),
    plan: { follow_up_seconds: 86400 },
  };
  const confirm = vi.fn(
    async () =>
      new Response(
        JSON.stringify({
          method,
          subscription_id: "collections-001",
        }),
        { headers: { "content-type": "application/json" } },
      ),
  );
  vi.stubGlobal("fetch", confirm);
  const client = new QueryClient();
  const panel = (canActivate: boolean) => (
    <QueryClientProvider client={client}>
      <StaffCaseAskPreview review={review} canActivate={canActivate} />
    </QueryClientProvider>
  );
  const { rerender } = render(panel(false));
  expect(screen.getByText(/Cash collections, version/)).toBeVisible();
  expect(screen.getByText("86400")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Activate these rules" }),
  ).toBeNull();
  rerender(panel(true));
  expect(confirm).not.toHaveBeenCalled();
  await userEvent.click(
    screen.getByRole("button", { name: "Activate these rules" }),
  );
  expect(await screen.findByText(/collections-001/)).toBeVisible();
  expect(confirm).toHaveBeenCalledExactlyOnceWith(
    "/api/work/staff-cases/confirm",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ token: review.token }),
    }),
  );
});
