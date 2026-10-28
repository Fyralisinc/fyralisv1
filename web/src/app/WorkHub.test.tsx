import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { WorkFrame } from "../model";
import { fileBase64, workApi, type ArtifactRef } from "../api/work";
import { WorkHub } from "./WorkHub";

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

vi.mock("../api/work", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/work")>()),
  fileBase64: vi.fn(),
  workApi: {
    context: vi.fn(),
    list: vi.fn(),
    tools: vi.fn(),
    index: vi.fn(),
    head: vi.fn(),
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
  vi.resetAllMocks();
  vi.mocked(workApi.context).mockResolvedValue({
    actor_object_id: "preparer",
    provider_object_id: "alpen",
    workspace_ids: ["company-files"],
  });
  vi.mocked(workApi.list).mockResolvedValue({ items: [], next_cursor: null });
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

it("keeps indexed sources unselected and captures an explicit upload with its exact retry", async () => {
  vi.mocked(workApi.upload).mockRejectedValueOnce(
    new TypeError("Transport interrupted"),
  );
  render(<WorkHub />);
  await screen.findByText(/frozen-measurements.json · revision 1/);
  expect(workApi.index).toHaveBeenCalledWith("company-files", 0);
  fireEvent.click(screen.getByRole("button", { name: "Start teaching" }));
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
  vi.mocked(workApi.index).mockRejectedValueOnce(
    new ApiError(403, "artifact_denied"),
  );
  fireEvent.click(screen.getByRole("button", { name: "Refresh files" }));
  await screen.findByText("artifact_denied");
  fireEvent.click(screen.getByRole("button", { name: "Refresh work" }));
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
  await screen.findByText(/frozen-measurements.json · revision 1/);
  chooseFile();
  await waitFor(() => expect(workApi.upload).toHaveBeenCalledTimes(1));
  await denyAndRestoreFiles();
  chooseFile();
  await waitFor(() => expect(workApi.upload).toHaveBeenCalledTimes(2));
  await act(async () => oldUpload({ artifact: uploaded }));
  expect(screen.getByRole("button", { name: "Refresh work" })).toBeDisabled();
  expect(
    screen.queryByText("File saved with its native receipt."),
  ).not.toBeInTheDocument();
  await act(async () => newUpload({ artifact: uploaded }));
  expect(screen.getByRole("button", { name: "Refresh work" })).toBeEnabled();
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
  fireEvent.click(screen.getByRole("button", { name: "Start teaching" }));
  fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
  await waitFor(() => expect(api.readWork).toHaveBeenCalledWith("old-work"));
  await denyAndRestoreFiles();
  fireEvent.click(screen.getByRole("button", { name: "Start teaching" }));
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
  fireEvent.change(screen.getByLabelText("Status"), {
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
  fireEvent.click(screen.getByRole("button", { name: "More work" }));
  await act(async () => {});
  expect(
    screen.getByText("Selected native work first-page-work revision 2"),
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
