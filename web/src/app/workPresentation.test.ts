import { expect, it } from "vitest";
import type { WorkFrame } from "../model";
import {
  currentResults,
  verificationResults,
  workArtifacts,
  workCase,
} from "./workPresentation";

const ref = (artifact_id: string, logical_revision = 1) => ({
  resource_id: "files",
  artifact_id,
  logical_revision,
  sha256: String(logical_revision).repeat(64),
  media_type: "application/json",
  byte_count: 20,
});
const result = (
  command_id: string,
  role: "input" | "target" | "destination",
  artifact_id: string,
  logical_revision = 1,
) => ({
  command_id,
  tool: { tool_id: "native.tool", version: 1 },
  status: "completed",
  feedback: null,
  resources: [{ resource_id: "files", role }],
  data_json: JSON.stringify({
    artifacts: [ref(artifact_id, logical_revision)],
  }),
});

it("keeps current created files distinct from source reads and invalidated artifacts", () => {
  const work = {
    request: {
      command_id: "work",
      outcome: "Check current packet",
      checks: [
        {
          key: "verify",
          description: "Verify the packet",
          tool: { tool_id: "native.tool", version: 1 },
          pointer: "/valid",
          equals_json: "true",
        },
      ],
    },
    invalidated_commands: ["old-packet", "old-check"],
    results: [
      result("source", "input", "tests.json"),
      result("old-packet", "destination", "packet", 1),
      result("packet", "destination", "packet", 2),
      {
        ...result("old-check", "input", "unused"),
        data_json: '{"valid":true}',
      },
      {
        ...result("check", "input", "unused"),
        data_json:
          '{"valid":false,"checks":{"source_currentness":false},"findings":["New tests required"]}',
      },
    ],
  };
  expect(workArtifacts(work)).toMatchObject({
    outputs: [ref("packet", 2)],
    sources: [ref("tests.json")],
    referenced: [],
  });
  expect(currentResults(work).map((value) => value.command_id)).toEqual([
    "source",
    "packet",
    "check",
  ]);
  expect(verificationResults(work as WorkFrame)).toEqual([
    {
      key: "check",
      passed: false,
      checks: [{ label: "source currentness", passed: false }],
      details: [],
      findings: ["New tests required"],
    },
  ]);
});

it("does not promote a nested input reference or legacy role-less file into a created result", () => {
  const legacy = {
    command_id: "legacy",
    tool: { tool_id: "legacy", version: 1 },
    status: "completed",
    feedback: null,
    data_json: JSON.stringify({
      artifacts: [ref("reference.json")],
      input: { artifacts: [ref("nested-input.json")] },
    }),
  };
  expect(
    workArtifacts({ results: [legacy], invalidated_commands: [] }),
  ).toEqual({ outputs: [], sources: [], referenced: [ref("reference.json")] });
});

it("does not label arbitrary tool data as verification without an admitted check", () => {
  const work = {
    request: { command_id: "source", outcome: "Read a source" },
    results: [
      {
        command_id: "source",
        tool: { tool_id: "artifact.read", version: 1 },
        status: "completed",
        feedback: null,
        data_json: '{"valid":true,"ready":true}',
      },
    ],
    invalidated_commands: [],
  } as unknown as WorkFrame;
  expect(verificationResults(work)).toEqual([]);
});

it("uses selected completion receipts for finished work and the latest declared check while active", () => {
  const check = {
    command_id: "selected-check",
    tool: { tool_id: "native.verify", version: 1 },
    status: "completed",
    feedback: null,
    data_json: '{"valid":true}',
  };
  const work = {
    request: {
      command_id: "work",
      outcome: "Verify a packet",
      checks: [
        {
          key: "valid",
          description: "Verify the packet",
          tool: check.tool,
          pointer: "/valid",
          equals_json: "true",
        },
      ],
    },
    status: "completed",
    completion_commands: [check.command_id],
    results: [
      check,
      { ...check, command_id: "another-check", data_json: '{"valid":false}' },
    ],
  } as unknown as WorkFrame;
  expect(
    verificationResults(work).map((value) => [value.key, value.passed]),
  ).toEqual([["selected-check", true]]);
  expect(
    verificationResults({ ...work, status: "waiting" }).map((value) => [
      value.key,
      value.passed,
    ]),
  ).toEqual([["another-check", false]]);
});

it("distinguishes repeated jobs and repeated trials even when their source labels match", () => {
  const source = result("source", "input", "same-tests.json");
  const base = {
    request: {
      command_id: "workflow:11111111111111111111111111111111:trial:9",
      outcome: "Prepare a packet",
    },
    results: [source],
  } as unknown as WorkFrame;
  const repeated = {
    ...base,
    request: {
      ...base.request,
      command_id: "workflow:22222222222222222222222222222222:trial:9",
    },
  };
  const laterTrial = {
    ...base,
    request: {
      ...base.request,
      command_id: "workflow:11111111111111111111111111111111:trial:11",
    },
  };
  expect(workCase(base)).toContain("same-tests.json · r1");
  expect(workCase(base)).not.toEqual(workCase(repeated));
  expect(workCase(base)).not.toEqual(workCase(laterTrial));
});

it("exposes repository target artifacts alongside destination outputs without promoting source reads", () => {
  const packet = result("packet", "target", "release-packet.json", 2);
  packet.resources.push({ resource_id: "files", role: "input" });
  expect(
    workArtifacts({
      results: [result("source", "input", "F-77-tests.json"), packet],
      invalidated_commands: [],
    }),
  ).toEqual({
    outputs: [ref("release-packet.json", 2)],
    sources: [ref("F-77-tests.json")],
    referenced: [],
  });
});

it("uses the native exact verdict instead of a complete-looking readback", () => {
  const check = {
    command_id: "wrong-draft",
    tool: { tool_id: "native.read", version: 1 },
    status: "completed",
    feedback: null,
    data_json: '{"complete":true,"hours":10}',
  };
  const work = {
    request: {
      command_id: "work",
      outcome: "Publish reviewed staffing",
      checks: [
        {
          key: "exact",
          description: "Compare the approved staffing plan",
          tool: check.tool,
          pointer: "/complete",
          equals_json: "true",
          exact_write: { write_tool: { tool_id: "native.save", version: 1 } },
        },
      ],
    },
    status: "running",
    results: [
      check,
      {
        ...check,
        command_id: "exact-draft",
        data_json: '{"complete":true,"hours":8}',
      },
    ],
  } as unknown as WorkFrame;
  expect(verificationResults(work)).toEqual([]);
  const completed: WorkFrame = {
    ...work,
    status: "completed",
    completion_commands: ["wrong-draft", "exact-draft"],
    verified_checks: { exact: "exact-draft" },
  };
  expect(
    verificationResults(completed).map(({ key, passed }) => [key, passed]),
  ).toEqual([["exact-draft", true]]);
  const mixed: WorkFrame = {
    ...completed,
    request: {
      ...completed.request,
      checks: [
        ...(completed.request.checks ?? []),
        {
          key: "old-hours",
          tool: check.tool,
          description: "Record the former hours",
          pointer: "/hours",
          equals_json: "10",
        },
      ],
    },
    verified_checks: { exact: "exact-draft", "old-hours": "wrong-draft" },
  };
  expect(
    verificationResults(mixed).map(({ key, passed, checks }) => [
      key,
      passed,
      checks,
    ]),
  ).toEqual([
    ["wrong-draft", true, [{ label: "Record the former hours", passed: true }]],
    [
      "exact-draft",
      true,
      [{ label: "Compare the approved staffing plan", passed: true }],
    ],
  ]);
});
