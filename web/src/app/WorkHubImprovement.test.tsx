import {
  act,
  fireEvent,
  render as renderDOM,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import nativeEnvelope from "../api/fixtures/native-improvement.json";
import { workApi } from "../api/work";
import { WorkHub } from "./WorkHub";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

const render = (ui: ReactNode) => {
  const client = new QueryClient();
  return renderDOM(ui, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
};

// Exact native response copied from the controlled app's matched-improvement.json.
// These gates use the real client request/adapter; only the HTTP transport is replaced.
const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const evaluation = nativeEnvelope.improvement.evaluation_id;
const source = nativeEnvelope.improvement.sources[0];
const sourceBody = {
  evidence_id: source.evidence_id,
  content: '{"adopted":true}',
  kind: "document",
  source_locator: source.source_instance_id,
  source_item_key: source.source_item_key,
  source_created_at: null,
  recorded_at: source.recorded_at,
};
function setup(envelope: unknown = nativeEnvelope) {
  let actor = "actor-a";
  let denyIndex = false;
  let delayed: Promise<Response> | undefined;
  let delayedSource: Promise<Response> | undefined;
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    const path = String(input);
    if (path === "/api/work/context")
      return json({
        actor_object_id: actor,
        provider_object_id: "alpen",
        workspace_ids: ["company-files"],
      });
    if (path.startsWith("/api/work?"))
      return json({ items: [], next_cursor: null });
    if (path === "/api/work/tools") return json({ tools: [] });
    if (path.startsWith("/api/artifacts?"))
      return denyIndex
        ? json({ error: "artifact_denied" }, 403)
        : json({
            index: {
              resource_id: "company-files",
              artifacts: [],
              next_offset: null,
              complete: true,
            },
          });
    if (path === `/api/work/improvements/${evaluation}`)
      return delayed ?? json(envelope);
    if (path === `/api/evidence/${source.evidence_id}`)
      return delayedSource ?? json(sourceBody);
    throw new Error(`Unexpected native route ${path}`);
  });
  vi.stubGlobal("fetch", fetch);
  return {
    fetch,
    setEnvelope: (value: unknown) => {
      envelope = value;
    },
    delayComparison: (value: Promise<Response>) => {
      delayed = value;
    },
    delaySource: (value: Promise<Response>) => {
      delayedSource = value;
    },
    deny: () => {
      denyIndex = true;
    },
    restoreOtherActor: () => {
      actor = "actor-b";
      denyIndex = false;
    },
  };
}
afterEach(() => vi.unstubAllGlobals());
async function readComparison() {
  const advanced = (
    await screen.findByText("Advanced tools & comparisons", { exact: true })
  ).closest("details")!;
  if (!advanced.open) fireEvent.click(advanced.querySelector("summary")!);
  const panel = (
    await screen.findByText("Compare methods and results", { exact: true })
  ).closest("details")!;
  if (!panel.open) fireEvent.click(panel.querySelector("summary")!);
  const input = await screen.findByLabelText("Installed comparison");
  fireEvent.change(input, { target: { value: evaluation } });
  fireEvent.click(screen.getByRole("button", { name: "Read comparison" }));
}

it("unwraps the actual native improvement envelope through the real API adapter", async () => {
  const { fetch } = setup();
  expect(await workApi.improvement(evaluation)).toEqual(
    nativeEnvelope.improvement,
  );
  expect(fetch).toHaveBeenCalledWith(
    `/api/work/improvements/${evaluation}`,
    expect.any(Object),
  );
});

it("renders the native observed result, metrics and an authorized exact source read", async () => {
  const host = setup();
  const { fetch } = host;
  render(<WorkHub />);
  await readComparison();
  await screen.findByText(/observed on cases · Native matched measurements/);
  expect(
    screen.getByText(nativeEnvelope.improvement.metrics_json),
  ).toBeVisible();
  expect(screen.getByText(nativeEnvelope.improvement.limit)).toBeVisible();
  expect(screen.getByText("5 native source receipts.")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Read source adoption" }));
  const original = await screen.findByRole("region", {
    name: "Comparison source",
  });
  expect(within(original).getByText(sourceBody.content)).toBeVisible();
  expect(fetch).toHaveBeenCalledWith(
    `/api/evidence/${source.evidence_id}`,
    expect.any(Object),
  );
  fireEvent.click(
    within(original).getByRole("button", { name: "Close comparison source" }),
  );
  expect(
    screen.queryByRole("region", { name: "Comparison source" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Read source adoption" }));
  await screen.findByRole("region", { name: "Comparison source" });
  host.setEnvelope({
    improvement: {
      ...nativeEnvelope.improvement,
      status: "unknown",
      reason: "Native sources withdrawn",
      sources: [],
      metrics_json: "{}",
    },
  });
  fireEvent.click(screen.getByRole("button", { name: "Read comparison" }));
  await screen.findByText("unknown · Native sources withdrawn");
  expect(
    screen.queryByRole("region", { name: "Comparison source" }),
  ).not.toBeInTheDocument();
});

it("clears denied source details and succeeds after explicit authorized reading is restored", async () => {
  const host = setup();
  render(<WorkHub />);
  await readComparison();
  await screen.findByText(/observed on cases · Native matched measurements/);
  host.delaySource(Promise.resolve(json({ error: "source_denied" }, 403)));
  fireEvent.click(screen.getByRole("button", { name: "Read source adoption" }));
  await screen.findByText("source_denied");
  expect(screen.queryByText(/observed on cases/)).not.toBeInTheDocument();
  expect(
    screen.queryByRole("region", { name: "Comparison source" }),
  ).not.toBeInTheDocument();
  host.delaySource(Promise.resolve(json(sourceBody)));
  fireEvent.click(screen.getByRole("button", { name: "Refresh work" }));
  await readComparison();
  await screen.findByText(/observed on cases · Native matched measurements/);
  fireEvent.click(screen.getByRole("button", { name: "Read source adoption" }));
  expect(await screen.findByText(sourceBody.content)).toBeVisible();
});

it.each([
  "proposal",
  "adopted_unmeasured",
  "no_observed_improvement",
  "unknown",
])(
  "preserves the native %s result without claiming measured improvement",
  async (status) => {
    setup({
      improvement: {
        ...nativeEnvelope.improvement,
        status,
        reason: "Native branch reason",
        metrics_json: "{}",
        sources: [],
      },
    });
    render(<WorkHub />);
    await readComparison();
    await screen.findByText(
      `${status.replaceAll("_", " ")} · Native branch reason`,
    );
    expect(screen.queryByText(/observed on cases/)).not.toBeInTheDocument();
    expect(screen.getByText("0 native source receipts.")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Read source adoption" }),
    ).not.toBeInTheDocument();
  },
);

it("discards late comparison and source reads after authority is cleared and another actor restores access", async () => {
  const host = setup();
  render(<WorkHub />);
  await readComparison();
  await screen.findByText(/observed on cases · Native matched measurements/);
  let finishSource!: (response: Response) => void;
  host.delaySource(
    new Promise((resolve) => {
      finishSource = resolve;
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Read source adoption" }));
  host.deny();
  fireEvent.click(screen.getByRole("button", { name: "Refresh files" }));
  await screen.findByText("artifact_denied");
  host.restoreOtherActor();
  fireEvent.click(screen.getByRole("button", { name: "Refresh work" }));
  await screen.findByLabelText("Installed comparison");
  await act(async () => finishSource(json(sourceBody)));
  expect(screen.queryByText(sourceBody.content)).not.toBeInTheDocument();
  expect(screen.queryByText(/observed on cases/)).not.toBeInTheDocument();
  let finishComparison!: (response: Response) => void;
  host.delayComparison(
    new Promise((resolve) => {
      finishComparison = resolve;
    }),
  );
  await readComparison();
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Read comparison" }),
    ).toBeDisabled(),
  );
  host.deny();
  fireEvent.click(screen.getByRole("button", { name: "Refresh files" }));
  await screen.findByText("artifact_denied");
  host.restoreOtherActor();
  fireEvent.click(screen.getByRole("button", { name: "Refresh work" }));
  await screen.findByLabelText("Installed comparison");
  await act(async () => finishComparison(json(nativeEnvelope)));
  expect(screen.queryByText(/observed on cases/)).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByText("Compare methods and results", { exact: true }),
  );
  expect(screen.getByRole("button", { name: "Read comparison" })).toBeEnabled();
});
