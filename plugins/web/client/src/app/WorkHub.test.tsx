import {
  act,
  fireEvent,
  render as renderDOM,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { api, ApiError } from "../api/client";
import type { WorkFrame } from "../model";
import { fileBase64, workApi, type ArtifactRef } from "../api/work";
import { WorkHub } from "./WorkHub";
import { useUI } from "../state/ui";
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

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { readWork: vi.fn() },
}));
vi.mock("./WorkReceipt", () => ({
  WorkReceipt: ({ initial }: { initial: WorkFrame }) => (
    <div>
      Selected native work {initial.request.command_id} revision{" "}
      {initial.version}
    </div>
  ),
}));
vi.mock("./useProductData", async (original) => ({
  ...(await original<typeof import("./useProductData")>()),
  useSession: () => ({
    data: { actor_object_id: "preparer", operations: { work: true } },
  }),
}));

vi.mock("../api/work", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/work")>()),
  fileBase64: vi.fn(),
  workApi: {
    context: vi.fn(),
    assignments: vi.fn(),
    assignment: vi.fn(),
    list: vi.fn(),
    tools: vi.fn(),
    invoke: vi.fn(),
    index: vi.fn(),
    head: vi.fn(),
    preview: vi.fn(),
    upload: vi.fn(),
    capture: vi.fn(),
  },
}));

const report: ArtifactRef = {
  resource_id: "company-files",
  artifact_id: "supplier-report.csv",
  logical_revision: 1,
  sha256: "a".repeat(64),
  media_type: "text/csv",
  byte_count: 10,
};
const measurement: ArtifactRef = {
  ...report,
  artifact_id: "frozen-measurements.json",
  media_type: "application/json",
};
const current = { ...report, logical_revision: 7 };
const uploaded = { ...report, logical_revision: 8, sha256: "b".repeat(64) };

beforeEach(() => {
  window.history.replaceState({}, "", "/?view=work");
  useUI.setState({ workResource: undefined, selectedWorkId: undefined });
  vi.resetAllMocks();
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "preparer",
    provider_object_id: "alpen",
    workspace_ids: ["company-files"],
  });
  vi.mocked(workApi.list).mockResolvedValue({ items: [], next_cursor: null });
  vi.mocked(workApi.assignments).mockResolvedValue({
    items: [],
    next_cursor: null,
  });
  vi.mocked(workApi.tools).mockResolvedValue({ tools: [] });
  vi.mocked(workApi.index).mockResolvedValue({
    index: {
      resource_id: "company-files",
      artifacts: [report, measurement],
      next_offset: null,
      complete: true,
    },
  });
  vi.mocked(workApi.head).mockResolvedValue({ preview: { ref: current } });
  vi.mocked(workApi.upload).mockResolvedValue({ artifact: uploaded });
  vi.mocked(workApi.capture).mockResolvedValue({
    evidence_id: "captured-example",
    status: "saved_for_learning",
  });
  vi.mocked(fileBase64).mockResolvedValue("YXV0aG9yZWQ=");
});
afterEach(() => vi.useRealTimers());

const chooseFile = () =>
  fireEvent.change(screen.getByLabelText(/Upload original file/), {
    target: {
      files: [new File(["authored"], report.artifact_id, { type: "text/csv" })],
    },
  });

async function openResource(name: string) {
  if (!screen.queryByRole("navigation", { name: "Work resources" }))
    fireEvent.click(
      await screen.findByRole("link", { name: "Work resources" }),
    );
  fireEvent.click(await screen.findByRole("link", { name }));
}

function startRecording() {
  const summary = screen.getByText("Import a walkthrough", { exact: true });
  if (!summary.closest("details")!.open) fireEvent.click(summary);
  fireEvent.click(screen.getByRole("button", { name: "Start teaching" }));
}

it("keeps resources out of the Work queue until the viewer opens them", async () => {
  render(<WorkHub />);
  await screen.findByText("Start with an outcome");
  expect(screen.queryByRole("region", { name: "Work files" })).toBeNull();
  expect(workApi.index).not.toHaveBeenCalled();
  expect(workApi.tools).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("link", { name: "Work resources" }));
  expect(
    await screen.findByText(/frozen-measurements.json · revision 1/),
  ).toBeVisible();
  expect(workApi.tools).not.toHaveBeenCalled();
});

it("offers direct workflow creation when workspace files cannot be listed", async () => {
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "preparer",
    provider_object_id: "alpen",
    workspace_ids: ["company-files"],
    artifact_index_workspace_ids: [],
    workflow_authoring_available: true,
  });
  const onAsk = vi.fn();
  render(<WorkHub onAsk={onAsk} />);

  fireEvent.click(await screen.findByRole("button", { name: "Add workflow" }));
  expect(onAsk).toHaveBeenCalledWith(undefined, "teaching");
  expect(workApi.index).not.toHaveBeenCalled();
  await openResource("Teach a method");
  expect(screen.queryByRole("link", { name: "Files" })).toBeNull();
  expect(workApi.index).not.toHaveBeenCalled();
});

it("keeps indexed sources unselected and captures an explicit upload with its exact retry", async () => {
  vi.mocked(workApi.upload).mockRejectedValueOnce(
    new TypeError("Transport interrupted"),
  );
  render(<WorkHub />);
  await openResource("Files");
  await screen.findByText(/frozen-measurements.json · revision 1/);
  expect(workApi.index).toHaveBeenCalledWith("company-files", 0);
  await openResource("Teach a method");
  startRecording();
  await openResource("Files");
  chooseFile();
  await screen.findByText("Transport interrupted");
  const original = vi.mocked(workApi.upload).mock.calls[0][0];
  expect(original.expected_revision).toBe(7);
  fireEvent.click(
    screen.getByRole("button", { name: "Retry the same file upload" }),
  );
  await screen.findByText("File saved with its native receipt.");
  expect(workApi.head).toHaveBeenCalledTimes(1);
  expect(vi.mocked(workApi.upload).mock.calls[1][0]).toEqual(original);
  await openResource("Teach a method");
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
  const newlyUploaded = await screen.findByRole("checkbox", {
    name: "Include supplier-report.csv, revision 8",
  });
  expect(newlyUploaded).toBeChecked();
  expect(
    screen.getByRole("checkbox", {
      name: "Include frozen-measurements.json, revision 1",
    }),
  ).not.toBeChecked();
  expect(
    screen.getByRole("checkbox", {
      name: "Include supplier-report.csv, revision 1",
    }),
  ).not.toBeChecked();
  expect(
    screen.getByText("1 native actions and 1 shared artifacts."),
  ).toBeInTheDocument();
  for (const [label, value] of [
    ["What work does this apply to?", "Supplier exceptions"],
    ["What did you do?", "Read the exact source report"],
    ["Why this method?", "Preserve pending deliveries and unknown timing"],
    ["Explain the example", "This is an explicitly shared method"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: "Save demonstration" }));
  await waitFor(() => expect(workApi.capture).toHaveBeenCalledTimes(1));
  expect(vi.mocked(workApi.capture).mock.calls[0][0]).toMatchObject({
    artifacts: [uploaded],
    action_command_ids: [original.command_id],
    steps: [{ artifact_indexes: [0] }],
  });
});

it("drops cached files and blocks a delayed upload after an authority denial", async () => {
  let resolveHead!: (value: { preview: { ref: ArtifactRef } }) => void;
  vi.mocked(workApi.head).mockReturnValue(
    new Promise((resolve) => {
      resolveHead = resolve;
    }),
  );
  render(<WorkHub />);
  await openResource("Files");
  await screen.findByText(/frozen-measurements.json · revision 1/);
  chooseFile();
  await waitFor(() => expect(workApi.head).toHaveBeenCalledTimes(1));
  vi.mocked(workApi.index).mockRejectedValueOnce(
    new ApiError(403, "artifact_denied"),
  );
  fireEvent.click(screen.getByRole("button", { name: "Refresh files" }));
  await screen.findByText("artifact_denied");
  expect(
    screen.queryByText(/frozen-measurements.json/),
  ).not.toBeInTheDocument();
  await act(async () => {
    resolveHead({ preview: { ref: current } });
  });
  expect(workApi.upload).not.toHaveBeenCalled();
});

it("does not issue an upload after its component unmounts during a head read", async () => {
  let resolveHead!: (value: { preview: { ref: ArtifactRef } }) => void;
  vi.mocked(workApi.head).mockReturnValue(
    new Promise((resolve) => {
      resolveHead = resolve;
    }),
  );
  const view = render(<WorkHub />);
  await openResource("Files");
  await screen.findByLabelText(/Upload original file/);
  chooseFile();
  await waitFor(() => expect(workApi.head).toHaveBeenCalledTimes(1));
  view.unmount();
  await act(async () => {
    resolveHead({ preview: { ref: current } });
  });
  expect(workApi.upload).not.toHaveBeenCalled();
});

const frame = (id: string): WorkFrame => ({
  request: { command_id: id, outcome: id },
  status: "waiting",
  version: 1,
  pending: null,
  wait: { key: "owner", reason: "human_decision", question: "Name the owner" },
  messages: [],
  results: [],
});

async function denyAndRestoreFiles() {
  await openResource("Files");
  vi.mocked(workApi.index).mockRejectedValueOnce(
    new ApiError(403, "artifact_denied"),
  );
  fireEvent.click(screen.getByRole("button", { name: "Refresh files" }));
  await screen.findByText("artifact_denied");
  fireEvent.click(screen.getByRole("button", { name: "Retry reading work" }));
  await screen.findByText(/frozen-measurements.json · revision 1/);
}

it("does not let an old upload response release a newer operation's busy state", async () => {
  let oldUpload!: (value: { artifact: ArtifactRef }) => void;
  let newUpload!: (value: { artifact: ArtifactRef }) => void;
  vi.mocked(workApi.upload)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        oldUpload = resolve;
      }),
    )
    .mockReturnValueOnce(
      new Promise((resolve) => {
        newUpload = resolve;
      }),
    );
  render(<WorkHub />);
  await openResource("Files");
  await screen.findByText(/frozen-measurements.json · revision 1/);
  chooseFile();
  await waitFor(() => expect(workApi.upload).toHaveBeenCalledTimes(1));
  await denyAndRestoreFiles();
  chooseFile();
  await waitFor(() => expect(workApi.upload).toHaveBeenCalledTimes(2));
  await act(async () => oldUpload({ artifact: uploaded }));
  expect(screen.getByLabelText(/Upload original file/)).toBeDisabled();
  expect(
    screen.queryByText("File saved with its native receipt."),
  ).not.toBeInTheDocument();
  await act(async () => newUpload({ artifact: uploaded }));
  expect(screen.getByLabelText(/Upload original file/)).toBeEnabled();
  await screen.findByText("File saved with its native receipt.");
});

it("does not mix a late stopped-work trace into a new recording after access recovery", async () => {
  const old = frame("old-work");
  vi.mocked(workApi.list).mockResolvedValue({
    items: [old],
    next_cursor: null,
  });
  let oldRead!: (value: { work: WorkFrame }) => void;
  vi.mocked(api.readWork).mockReturnValue(
    new Promise((resolve) => {
      oldRead = resolve;
    }),
  );
  render(<WorkHub />);
  fireEvent.click(
    await screen.findByRole("button", { name: "old-work · waiting" }),
  );
  await openResource("Teach a method");
  startRecording();
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
  await waitFor(() => expect(api.readWork).toHaveBeenCalledWith("old-work"));
  await denyAndRestoreFiles();
  await openResource("Teach a method");
  startRecording();
  await act(async () =>
    oldRead({
      work: {
        ...old,
        results: [
          {
            command_id: "old-private-action",
            tool: { tool_id: "artifact.write_text", version: 1 },
            status: "completed",
            feedback: null,
          },
        ],
      },
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
  await screen.findByText("0 native actions and 0 shared artifacts.");
  expect(
    screen.queryByText("1 native actions and 0 shared artifacts."),
  ).not.toBeInTheDocument();
});

it("finishes a slow authorized page while repeated polling intervals pass", async () => {
  vi.useFakeTimers();
  let complete!: (value: { items: WorkFrame[]; next_cursor: null }) => void;
  vi.mocked(workApi.list).mockReturnValueOnce(
    new Promise((resolve) => {
      complete = resolve;
    }),
  );
  render(<WorkHub />);
  await act(async () => {});
  expect(workApi.list).toHaveBeenCalledTimes(1);
  await act(async () => {
    vi.advanceTimersByTime(12_000);
  });
  expect(workApi.list).toHaveBeenCalledTimes(1);
  await act(async () =>
    complete({ items: [frame("slow-native-work")], next_cursor: null }),
  );
  expect(
    screen.getByRole("button", { name: "slow-native-work · waiting" }),
  ).toBeVisible();
  await act(async () => {
    vi.advanceTimersByTime(3_000);
  });
  expect(workApi.list).toHaveBeenCalledTimes(2);
});

it("keeps loaded work visible across polling when tool discovery is unavailable", async () => {
  vi.useFakeTimers();
  vi.mocked(workApi.tools).mockRejectedValue(
    new ApiError(503, "tools unavailable"),
  );
  vi.mocked(workApi.list).mockImplementation(async (_status, cursor) =>
    cursor
      ? { items: [frame("older-work")], next_cursor: null }
      : { items: [frame("recent-work")], next_cursor: "older-page" },
  );
  render(<WorkHub />);
  await act(async () => {});
  expect(
    screen.getByRole("button", { name: "recent-work · waiting" }),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Show more work" }));
  await act(async () => {});
  expect(
    screen.getByRole("button", { name: "older-work · waiting" }),
  ).toBeVisible();
  await act(async () => {
    vi.advanceTimersByTime(5000);
  });
  expect(
    screen.getByRole("button", { name: "older-work · waiting" }),
  ).toBeVisible();
});

it("filters assignment rows and counts the visible work across assignment pages", async () => {
  const base = {
    goal_id: "goal",
    goal_version: "v1",
    version: 1,
    instruction: "Prepare a brief",
    wait_reason: null,
    current_goal: true,
  } as const;
  vi.mocked(workApi.assignments).mockImplementation(async (_goal, cursor) =>
    cursor
      ? {
          items: [
            {
              ...base,
              assignment_id: "goal-pursuit:preparing",
              pursuit_id: "goal-pursuit:preparing",
              title: "Prepare the next brief",
              status: "active",
              phase: "handoff",
            },
          ],
          next_cursor: null,
        }
      : {
          items: [
            {
              ...base,
              assignment_id: "goal-pursuit:finished",
              pursuit_id: "goal-pursuit:finished",
              title: "Publish the verified PR #19 review brief",
              status: "achieved",
              phase: "close",
            },
          ],
          next_cursor: "second-page",
        },
  );
  const completed = (await workApi.assignments()).items[0];
  vi.mocked(workApi.assignment).mockResolvedValue({
    assignment: completed,
    observation: {
      finding: "The approved brief was published and read back.",
      assessment_id: "release-check",
      evidence_ids: ["readback"],
    },
    baseline: null,
    jobs: [],
    earlier_runs: [],
    active_work_id: null,
    decision_id: null,
    history_limited: false,
  });
  render(<WorkHub onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />);
  await screen.findByRole("button", { name: /Publish the verified PR #19/ });
  expect(
    await screen.findByText("The approved brief was published and read back."),
  ).toBeVisible();
  expect(screen.getByRole("heading", { name: "Completed" })).toBeVisible();
  fireEvent.change(screen.getByRole("combobox", { name: "Status" }), {
    target: { value: "queued" },
  });
  expect(
    screen.queryByRole("button", { name: /Publish the verified PR #19/ }),
  ).toBeNull();
  expect(
    screen.queryByText("The approved brief was published and read back."),
  ).toBeNull();
  expect(screen.queryByText("No work with this status")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Show more work" }));
  await screen.findByRole("button", { name: /Prepare the next brief/ });
  expect(
    within(screen.getByRole("region", { name: "Your work" })).getAllByRole(
      "listitem",
    ),
  ).toHaveLength(1);
  fireEvent.change(screen.getByRole("combobox", { name: "Status" }), {
    target: { value: "completed" },
  });
  await screen.findByRole("button", { name: /Publish the verified PR #19/ });
  expect(
    screen.queryByRole("button", { name: /Prepare the next brief/ }),
  ).toBeNull();
});

it("starts a new filter page and discards the earlier slow filter response", async () => {
  let oldPage!: (value: { items: WorkFrame[]; next_cursor: null }) => void;
  vi.mocked(workApi.list)
    .mockReturnValueOnce(
      new Promise((resolve) => {
        oldPage = resolve;
      }),
    )
    .mockResolvedValue({
      items: [frame("current-filter-work")],
      next_cursor: null,
    });
  render(<WorkHub />);
  await waitFor(() => expect(workApi.list).toHaveBeenCalledTimes(1));
  fireEvent.change(screen.getByRole("combobox", { name: "Status" }), {
    target: { value: "waiting" },
  });
  await screen.findByRole("button", { name: "current-filter-work · waiting" });
  expect(vi.mocked(workApi.list).mock.calls[1][0]).toBe("waiting");
  await act(async () =>
    oldPage({ items: [frame("old-filter-work")], next_cursor: null }),
  );
  expect(
    screen.queryByRole("button", { name: "old-filter-work · waiting" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "current-filter-work · waiting" }),
  ).toBeVisible();
});

it("reauthorizes an older selected receipt across first-page polls and clears it on denial", async () => {
  vi.useFakeTimers();
  const first = frame("first-page-work");
  const older = frame("older-private-work");
  vi.mocked(workApi.list)
    .mockResolvedValueOnce({ items: [first], next_cursor: "older-page" })
    .mockResolvedValueOnce({ items: [older], next_cursor: null })
    .mockResolvedValue({ items: [first], next_cursor: "older-page" });
  vi.mocked(api.readWork).mockImplementation(async (id) => ({
    work: { ...(id === first.request.command_id ? first : older), version: 2 },
  }));
  render(<WorkHub />);
  await act(async () => {});
  fireEvent.click(
    screen.getByRole("button", { name: "first-page-work · waiting" }),
  );
  fireEvent.click(screen.getByRole("button", { name: /All work/ }));
  fireEvent.click(screen.getByRole("button", { name: "Show more work" }));
  await act(async () => {});
  expect(
    screen.getByRole("button", { name: "first-page-work · waiting" }),
  ).toBeVisible();
  fireEvent.click(
    screen.getByRole("button", { name: "older-private-work · waiting" }),
  );
  expect(
    screen.getByText("Selected native work older-private-work revision 1"),
  ).toBeVisible();
  await act(async () => {
    vi.advanceTimersByTime(5_000);
  });
  expect(api.readWork).toHaveBeenCalledWith("older-private-work");
  expect(
    screen.queryByRole("button", { name: "first-page-work · waiting" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByText("Selected native work older-private-work revision 2"),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "older-private-work · waiting" }),
  ).not.toBeInTheDocument();
  vi.mocked(api.readWork).mockRejectedValueOnce(
    new ApiError(403, "work_denied"),
  );
  await act(async () => {
    vi.advanceTimersByTime(5_000);
  });
  expect(screen.queryByText(/Selected native work/)).not.toBeInTheDocument();
  expect(screen.queryByText(/older-private-work/)).not.toBeInTheDocument();
  expect(screen.getByRole("alert")).toHaveTextContent("work_denied");
});

it("does not show an empty onboarding state before the saved-work read finishes", async () => {
  let finish!: (value: { items: WorkFrame[]; next_cursor: null }) => void;
  vi.mocked(workApi.list).mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  render(<WorkHub />);
  expect(screen.getByText("Reading your saved work…")).toBeVisible();
  expect(screen.queryByText("Start with an outcome")).not.toBeInTheDocument();
  await act(async () =>
    finish({ items: [frame("saved-case")], next_cursor: null }),
  );
  expect(
    screen.getByRole("button", { name: "saved-case · waiting" }),
  ).toBeVisible();
  expect(screen.queryByText("Start with an outcome")).not.toBeInTheDocument();
});

it("keeps an enabled assignment read unknown until explicit recovery confirms it empty", async () => {
  vi.mocked(workApi.assignments).mockRejectedValueOnce(
    new Error("assignment read unavailable"),
  );
  render(<WorkHub onOpenGoal={vi.fn()} onOpenEvidence={vi.fn()} />);
  const retry = await screen.findByRole("button", {
    name: "Retry assignments",
  });
  expect(screen.getByText(/Goal assignments unavailable/)).toBeVisible();
  expect(screen.queryByText("Start with an outcome")).not.toBeInTheDocument();
  expect(screen.queryByText("No saved work yet")).not.toBeInTheDocument();
  fireEvent.click(retry);
  expect(await screen.findByText("Start with an outcome")).toBeVisible();
  expect(workApi.assignments).toHaveBeenCalledTimes(2);
  expect(workApi.invoke).not.toHaveBeenCalled();
});

it("keeps argument feedback beside its form across polling and completes explicit correction", async () => {
  vi.useFakeTimers();
  vi.mocked(workApi.tools).mockResolvedValue({
    tools: [
      {
        tool: { tool_id: "artifact.list", version: 1 },
        description: "Read permitted files",
        effect: "read",
        input_schema_json: "{}",
        output_schema_json: "{}",
      },
    ],
  });
  vi.mocked(workApi.invoke).mockResolvedValue({
    result: {
      command_id: "corrected",
      tool: { tool_id: "artifact.list", version: 1 },
      status: "completed",
      feedback: null,
      data_json: '{"entries":[]}',
    },
  });
  render(<WorkHub />);
  await act(async () => {});
  fireEvent.click(screen.getByRole("link", { name: "Work resources" }));
  await act(async () => {});
  fireEvent.click(screen.getByRole("link", { name: "Run a tool" }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1);
  });
  fireEvent.change(screen.getByLabelText("Operation"), {
    target: { value: "artifact.list@1" },
  });
  fireEvent.change(screen.getByLabelText("Arguments"), {
    target: { value: "[]" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Run permitted operation" }),
  );
  const alert = screen.getByRole("alert");
  const toolSection = alert.closest("section")!;
  expect(toolSection).toHaveClass("work-tools");
  expect(alert).toHaveTextContent("Use an argument object.");
  await act(async () => {
    vi.advanceTimersByTime(5_000);
  });
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Use an argument object.",
  );
  expect(workApi.invoke).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Arguments"), {
    target: { value: '{"resource_id":"company-files"}' },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Run permitted operation" }),
  );
  await act(async () => {});
  expect(workApi.invoke).toHaveBeenCalledWith(
    expect.objectContaining({
      arguments_json: '{"resource_id":"company-files"}',
    }),
    false,
  );
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(
    within(toolSection).getByText("completed", { selector: "p" }),
  ).toBeVisible();
});

it("reads a selected deep link, sends its context to Ask and clears selection on access denial", async () => {
  vi.useFakeTimers();
  const selected = frame("deep-link");
  const onSelectWork = vi.fn();
  const onAsk = vi.fn();
  vi.mocked(api.readWork).mockResolvedValue({ work: selected });
  render(
    <WorkHub
      selectedWorkId="deep-link"
      onSelectWork={onSelectWork}
      onAsk={onAsk}
    />,
  );
  await act(async () => {});
  expect(api.readWork).toHaveBeenCalledWith("deep-link");
  fireEvent.click(screen.getByRole("button", { name: "Ask about this work" }));
  expect(onAsk).toHaveBeenCalledWith(selected);
  vi.mocked(api.readWork).mockRejectedValueOnce(
    new ApiError(403, "work_denied"),
  );
  await act(async () => {
    vi.advanceTimersByTime(5_000);
  });
  expect(onSelectWork).toHaveBeenCalledWith("");
  expect(screen.queryByText(/Selected native work/)).not.toBeInTheDocument();
});

it("does not offer an unusable comparison form when no comparisons are installed", async () => {
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "preparer",
    provider_object_id: "alpen",
    workspace_ids: ["company-files"],
    improvement_available: false,
  });
  render(<WorkHub />);
  await screen.findByText("Start with an outcome");
  expect(
    screen.queryByText("No saved comparisons are installed in this workspace."),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByLabelText("Installed comparison"),
  ).not.toBeInTheDocument();
});

it("keeps a selected job's created files separate from its sources and other workspace files", async () => {
  const output = {
    ...report,
    artifact_id: "selected-output.csv",
    logical_revision: 3,
  };
  const source = {
    ...report,
    artifact_id: "selected-input.csv",
    logical_revision: 2,
  };
  const selected: WorkFrame = {
    ...frame("selected-case"),
    results: [
      {
        command_id: "read-input",
        tool: { tool_id: "artifact.head", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ artifacts: [source] }),
        resources: [{ resource_id: "company-files", role: "input" }],
      },
      {
        command_id: "write-output",
        tool: { tool_id: "table.reconcile", version: 1 },
        status: "completed",
        feedback: null,
        data_json: JSON.stringify({ artifacts: [output] }),
        resources: [{ resource_id: "company-files", role: "destination" }],
      },
    ],
  };
  vi.mocked(workApi.list).mockResolvedValue({
    items: [selected],
    next_cursor: null,
  });
  render(<WorkHub />);
  fireEvent.click(
    await screen.findByRole("button", { name: "selected-case · waiting" }),
  );
  await openResource("Files");
  const files = await screen.findByRole("region", { name: "Work files" });
  expect(
    within(files).getByText("selected-output.csv · revision 3"),
  ).toBeVisible();
  expect(
    within(files).queryByText("supplier-report.csv · revision 1"),
  ).not.toBeInTheDocument();
  expect(
    within(files).queryByText("selected-input.csv · revision 2"),
  ).not.toBeInTheDocument();
  fireEvent.click(
    within(files).getByRole("button", { name: "This work’s sources" }),
  );
  expect(
    within(files).getByText("selected-input.csv · revision 2"),
  ).toBeVisible();
  expect(
    within(files).queryByText("selected-output.csv · revision 3"),
  ).not.toBeInTheDocument();
  fireEvent.click(
    within(files).getByRole("button", { name: "All workspace files" }),
  );
  expect(
    await within(files).findByText("supplier-report.csv · revision 1"),
  ).toBeVisible();
});

it("opens the exact workspace file from the keyboard and returns focus after previewing it", async () => {
  vi.mocked(workApi.preview)
    .mockResolvedValueOnce({
      preview: {
        text: "supplier,amount",
        offset: 0,
        next_offset: 17,
        preview_complete: false,
        processing_complete: true,
      },
    })
    .mockResolvedValueOnce({
      preview: {
        text: "Mill,24",
        offset: 17,
        next_offset: null,
        preview_complete: true,
        processing_complete: true,
      },
    });
  render(<WorkHub />);
  await openResource("Files");
  const user = userEvent.setup();
  const opener = await screen.findByRole("button", {
    name: "Preview supplier-report.csv revision 1",
  });
  const secondFile = screen.getByRole("button", {
    name: "Preview frozen-measurements.json revision 1",
  });
  expect(secondFile).toBeVisible();
  opener.focus();
  await user.keyboard("[Enter]");
  const title = await screen.findByRole("heading", {
    name: "supplier-report.csv · revision 1",
  });
  expect(title).toHaveFocus();
  expect(screen.getByText("supplier,amount")).toBeVisible();
  await user.tab();
  expect(
    screen.getByRole("button", { name: "Next preview page" }),
  ).toHaveFocus();
  await user.keyboard("[Enter]");
  expect(await screen.findByText("Mill,24")).toBeVisible();
  expect(title).toHaveFocus();
  expect(workApi.preview).toHaveBeenNthCalledWith(1, report, 0);
  expect(workApi.preview).toHaveBeenNthCalledWith(2, report, 17);
  await user.tab();
  expect(screen.getByRole("button", { name: "Close preview" })).toHaveFocus();
  await user.keyboard("[Enter]");
  expect(title).not.toBeInTheDocument();
  expect(opener).toHaveFocus();

  type Result = Awaited<ReturnType<typeof workApi.preview>>;
  let complete!: (result: Result) => void;
  vi.mocked(workApi.preview).mockReturnValueOnce(
    new Promise<Result>((resolve) => {
      complete = resolve;
    }),
  );
  await user.click(secondFile);
  const refreshFiles = screen.getByRole("button", { name: "Refresh files" });
  refreshFiles.focus();
  await act(async () =>
    complete({
      preview: {
        text: '{"measure": 12}',
        offset: 0,
        next_offset: null,
        preview_complete: true,
        processing_complete: true,
      },
    }),
  );
  expect(screen.getByText('{"measure": 12}')).toBeVisible();
  expect(refreshFiles).toHaveFocus();
});
