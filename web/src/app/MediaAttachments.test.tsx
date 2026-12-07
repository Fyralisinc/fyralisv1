import { StrictMode } from "react";
import { GoalDraftProvider } from "./GoalDrafts";
import { mediaDraft } from "./mediaDrafts";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { QuestionReply } from "./QuestionReply";
import { request } from "../api/client";
vi.mock("./mediaDrafts", () => ({ mediaDraft: vi.fn() }));
vi.mock("../api/client", () => ({
  currentSessionVersion: () => 0,
  request: vi.fn(),
}));
const item = {
  question_id: "media-question",
  question: "What remains?",
  revision: 4,
  resolution_need: "Release check",
  human_question: { routing_reason: "You worked on this." },
};
afterEach(() => vi.unstubAllGlobals());
it("retains originals and command after a lost save, retries exactly and reads understanding", async () => {
  const bodies: string[] = [],
    uploads: string[] = [];
  vi.mocked(request).mockImplementation(async (path, init) => {
    if (init?.method === "PUT") {
      uploads.push(path);
      return {
        upload_id: decodeURIComponent(path.split("/").at(-1)!),
        state: "captured",
        kind: "image",
        content_digest: "digest",
        original_url: path + "/original",
      };
    }
    const status = {
      submission_id: "saved",
      state: "published",
      understanding_state: "complete",
      uploads: [],
      evidence_ids: ["real-source"],
      issue: null,
      question_id: item.question_id,
      owner_object_id: null,
      subject_object_ids: [],
      occurred_at: null,
      caption: "",
      current: [
        {
          investigation_id: "release",
          working_state: "Compatibility remains unconfirmed.",
          next_needed: "Ask its owner.",
        },
      ],
    };
    if (init?.method === "POST") {
      bodies.push(String(init.body));
      if (bodies.length === 1) throw Error("lost response");
      return {
        ...status,
        state: "queued",
        understanding_state: "none",
        evidence_ids: [],
        current: [],
      };
    }
    return status;
  });
  const user = userEvent.setup();
  render(<QuestionReply item={item} refresh={() => {}} />);
  await user.upload(
    screen.getByLabelText("Add files"),
    new File(["synthetic"], "bill.png", { type: "image/png" }),
  );
  await user.type(
    screen.getByLabelText("Your answer"),
    "Please check this bill.",
  );
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText(/could not be confirmed/)).toBeInTheDocument();
  expect(screen.getByText("bill.png")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText(/Your answer is saved/)).toBeInTheDocument();
  expect(bodies[0]).toBe(bodies[1]);
  expect(uploads[0]).toBe(uploads[1]);
  expect(JSON.parse(bodies[1])).toMatchObject({
    question_id: item.question_id,
    expected_revision: 4,
    caption: "Please check this bill.",
  });
  await user.click(screen.getByRole("button", { name: "Check review" }));
  expect(await screen.findByText(/Compatibility remains/)).toBeInTheDocument();
});
it("records a bounded voice blob, stops its stream and supports remove and restore", async () => {
  const stop = vi.fn();
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }),
    },
  });
  class Recorder {
    static isTypeSupported() {
      return true;
    }
    state = "inactive";
    ondataavailable?: (e: { data: Blob }) => void;
    onstop?: () => void;
    start() {
      this.state = "recording";
    }
    stop() {
      this.ondataavailable?.({ data: new Blob(["voice"]) });
      this.state = "inactive";
      this.onstop?.();
    }
  }
  vi.stubGlobal("MediaRecorder", Recorder);
  const user = userEvent.setup();
  render(<QuestionReply item={item} refresh={() => {}} />);
  await user.click(screen.getByRole("button", { name: "Record voice note" }));
  expect(
    await screen.findByRole("button", { name: "Stop recording" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save answer" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "Stop recording" }));
  expect(await screen.findByText("Voice note")).toBeInTheDocument();
  expect(stop).toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Remove Voice note" }));
  await user.click(
    screen.getByRole("button", { name: "Restore removed file" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Save answer" })).toBeEnabled(),
  );
});
it("keeps typing available when microphone permission is denied", async () => {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: vi.fn().mockRejectedValue(Error("denied")) },
  });
  vi.stubGlobal("MediaRecorder", class {});
  const user = userEvent.setup();
  render(<QuestionReply item={item} refresh={() => {}} />);
  await user.click(screen.getByRole("button", { name: "Record voice note" }));
  expect(
    await screen.findByText(/Microphone access was unavailable/),
  ).toBeInTheDocument();
  await user.type(screen.getByLabelText("Your answer"), "Typed fallback");
  expect(screen.getByRole("button", { name: "Save answer" })).toBeEnabled();
});

it("restores caption and exact command with blobs under StrictMode despite render-time UUIDs", async () => {
  const saved = {
    files: [
      {
        id: "original-id",
        name: "recovered.png",
        blob: new Blob(["original"], { type: "image/png" }),
      },
    ],
    form: { text: "Recovered caption", command: "same-retry-command" },
  };
  vi.mocked(mediaDraft).mockImplementation(async (_scope, _key, value) =>
    value === undefined ? saved : undefined,
  );
  vi.mocked(request).mockImplementation(async (path, init) => {
    if (init?.method === "PUT")
      return {
        upload_id: path.split("/").at(-1),
        state: "captured",
        kind: "image",
        content_digest: "digest",
        original_url: path + "/original",
      };
    throw Error("controlled save response lost");
  });
  const user = userEvent.setup();
  render(
    <StrictMode>
      <GoalDraftProvider scope="company/person">
        <QuestionReply item={item} refresh={() => {}} />
      </GoalDraftProvider>
    </StrictMode>,
  );
  expect(await screen.findByText("recovered.png")).toBeInTheDocument();
  expect(screen.getByLabelText("Your answer")).toHaveValue("Recovered caption");
  await user.click(screen.getByRole("button", { name: "Save answer" }));
  expect(await screen.findByText(/could not be confirmed/)).toBeInTheDocument();
  const post = vi
    .mocked(request)
    .mock.calls.filter(([, init]) => init?.method === "POST")
    .at(-1)!;
  expect(JSON.parse(String(post[1]?.body))).toMatchObject({
    command_id: "same-retry-command",
    caption: "Recovered caption",
    upload_ids: ["same-retry-command-original-id"],
  });
});
