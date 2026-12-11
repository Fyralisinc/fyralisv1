import type { WorkFrame } from "../model";
import { workToolTitle } from "./workStepReceipt";

type Request = WorkFrame["request"];
type Binding = NonNullable<Request["step_bindings"]>[number];
type Tool = Binding["tools"][number];
type Check = NonNullable<Request["checks"]>[number];
export type PlannedWorkStep = NonNullable<
  WorkFrame["plan_history"]
>[number]["steps"][number];

function sameTool(left: Tool, right: Tool) {
  return left.tool_id === right.tool_id && left.version === right.version;
}

export function plannedToolName(tool: Tool) {
  if (tool.version === 1) {
    if (tool.tool_id === "synthetic.onboarding_configure")
      return "Apply onboarding settings";
    if (tool.tool_id === "synthetic.onboarding_verify")
      return "Run the independent onboarding retest";
    if (tool.tool_id === "artifact.read") return "Read the saved file";
    if (tool.tool_id === "artifact.write") return "Save the file";
  }
  return workToolTitle(tool) ?? tool.tool_id;
}

export function planInputName(pointer: string) {
  return (
    pointer
      .split("/")
      .slice(1)
      .map((part) =>
        part.replaceAll("~1", "/").replaceAll("~0", "~").replaceAll("_", " "),
      )
      .join(" / ") || "Whole record"
  );
}

export function planInputValue(pointer: string, encoded: string) {
  // Display saved references and ordinary configuration values. The exact approval
  // reader remains the place to review longer or arbitrary payloads.
  const visible = [
    "/resource_id",
    "/artifact_id",
    "/revision",
    "/job_id",
    "/comment_id",
    "/conversation_id",
    "/thread_ts",
    "/enterprise_queue",
    "/handover_ready",
  ];
  if (!visible.includes(pointer)) return undefined;
  try {
    const value: unknown = JSON.parse(encoded);
    if (typeof value === "string" && value.length <= 160) return value;
    if (typeof value === "number") return String(value);
    if (typeof value === "boolean") return value ? "Yes" : "No";
  } catch {
    return undefined;
  }
  return undefined;
}

function checkSummary(check: Check) {
  if (
    check.tool.tool_id === "synthetic.onboarding_verify" &&
    check.tool.version === 1 &&
    check.pointer === "/done" &&
    check.equals_json === "true"
  ) {
    return "The independent retest verifies the exact change.";
  }
  if (
    check.tool.version === 1 &&
    check.pointer === "/verified" &&
    check.equals_json === "true"
  ) {
    switch (check.tool.tool_id) {
      case "drive.packet.export.status":
        return "The export of the exact Drive revision is verified.";
      case "jira.comments.read":
        return "The saved Jira comment matches the approved text.";
      case "slack.handoff.verify":
        return "The saved Slack announcement matches the approved text and timestamp.";
    }
  }
  if (
    check.tool.tool_id === "slack.dm.thread.read" &&
    check.tool.version === 1 &&
    check.pointer === "/complete" &&
    check.equals_json === "true"
  ) {
    return "The read returns the complete thread for the same Slack recipient.";
  }
  if (
    check.equals_json === null ||
    check.pointer === null ||
    check.equals_json === "true"
  )
    return check.description;
  try {
    const expected: unknown = JSON.parse(check.equals_json);
    if (
      expected === null ||
      typeof expected === "number" ||
      typeof expected === "boolean" ||
      (typeof expected === "string" && expected.length <= 60)
    ) {
      return `${check.description} Expected ${planInputName(check.pointer)} = ${check.equals_json}.`;
    }
  } catch {
    return check.description;
  }
  return check.description;
}

export function readPlannedStep(
  work: WorkFrame | undefined,
  step: PlannedWorkStep,
) {
  const request = work?.request;
  const bindings = request?.step_bindings ?? [];
  const tools =
    bindings.find((binding) => binding.key === step.key)?.tools ?? [];
  const matchesTool = (tool: Tool) =>
    tools.some((candidate) => sameTool(candidate, tool));
  const requirements = request?.step_requirements ?? [];
  const requirement = requirements.find((item) => item.step_key === step.key);
  const handoffs =
    request?.handoffs?.filter(
      (handoff) =>
        handoff.target_step === step.key && matchesTool(handoff.target_tool),
    ) ?? [];
  const constraints =
    request?.argument_constraints?.filter(
      (constraint) =>
        constraint.step_key === step.key && matchesTool(constraint.tool),
    ) ?? [];
  const dependsOn = [
    ...new Set([
      ...step.depends_on,
      ...(requirement?.depends_on ?? []),
      ...handoffs.map(({ source_step }) => source_step),
    ]),
  ];
  const checks =
    request?.checks?.filter((check) => {
      if (!matchesTool(check.tool)) return false;
      const assigned = requirements.filter((item) =>
        item.readiness_checks.includes(check.key),
      );
      if (assigned.length)
        return assigned.some((item) => item.step_key === step.key);
      // Older plans lack per-step check ownership. Link a check only when its
      // exact tool has a single bound step in the request.
      return (
        bindings.filter((binding) =>
          binding.tools.some((tool) => sameTool(tool, check.tool)),
        ).length === 1
      );
    }) ?? [];
  const approvalRequired = Boolean(
    request?.decision_requirements?.some((item) =>
      item.guarded_steps.includes(step.key),
    ) ||
    tools.some((tool) => request?.goal_step?.approval_bindings?.[tool.tool_id]),
  );
  const checkSummaries = [...new Set(checks.map(checkSummary))];
  const scopedReads =
    checks.length > 1 &&
    checks.every(
      (check) => check.pointer === "/complete" && check.equals_json === "true",
    );
  const outgoing =
    request?.handoffs?.filter(
      (handoff) =>
        handoff.source_step === step.key && matchesTool(handoff.source_tool),
    ) ?? [];
  const producesNextInputs =
    tools.length > 0 &&
    tools.every((tool) =>
      outgoing.some((handoff) => sameTool(handoff.source_tool, tool)),
    );
  const outputFields = [
    ...new Set(
      outgoing.map((handoff) => planInputName(handoff.argument_pointer)),
    ),
  ];
  const outputs = new Intl.ListFormat("en", { type: "conjunction" }).format(
    outputFields,
  );
  const doneWhen = scopedReads
    ? "Each checked source returns a complete record."
    : checkSummaries.length
      ? checkSummaries.join(" · ")
      : producesNextInputs && tools.length > 1
        ? `The saved results supply ${outputs} for the next step.`
        : producesNextInputs
          ? `The saved result supplies ${outputs} for the next step.`
          : tools.length
            ? "The step records a successful tool result."
            : "A completion condition is pending.";
  return {
    tools,
    handoffs,
    constraints,
    dependsOn,
    checks,
    approvalRequired,
    doneWhen,
  };
}
