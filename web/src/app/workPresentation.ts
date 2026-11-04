import type { ArtifactRef } from "../api/work";
import type { WorkFrame } from "../model";

type Result = WorkFrame["results"][number];
export const artifactKey = (
  ref: Pick<ArtifactRef, "resource_id" | "artifact_id" | "logical_revision">,
) => `${ref.resource_id}:${ref.artifact_id}:${ref.logical_revision}`;

export function resultData(
  result: Result,
): Record<string, unknown> | undefined {
  try {
    const value: unknown = JSON.parse(result.data_json ?? "null");
    return value && typeof value === "object" && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : undefined;
  } catch {
    return undefined;
  }
}

/** Only native returned artifact references; nested request/source objects are not outputs. */
export function resultArtifacts(result: Result): ArtifactRef[] {
  const artifacts = resultData(result)?.artifacts;
  if (!Array.isArray(artifacts)) return [];
  return artifacts.filter((ref): ref is ArtifactRef =>
    Boolean(
      ref &&
      typeof ref === "object" &&
      typeof ref.resource_id === "string" &&
      typeof ref.artifact_id === "string" &&
      Number.isInteger(ref.logical_revision) &&
      typeof ref.sha256 === "string",
    ),
  );
}

export function currentResults(
  work: Pick<WorkFrame, "results" | "invalidated_commands">,
) {
  const invalidated = new Set(work.invalidated_commands ?? []);
  return work.results.filter(
    (result) =>
      result.status === "completed" && !invalidated.has(result.command_id),
  );
}

/** Target/destination roles are issued by native tools; a source read is never called a created file. */
export function workArtifacts(
  work?: Pick<WorkFrame, "results" | "invalidated_commands">,
) {
  const outputs = new Map<string, ArtifactRef>();
  const sources = new Map<string, ArtifactRef>();
  const referenced = new Map<string, ArtifactRef>();
  for (const result of work ? currentResults(work) : []) {
    const resources = result.resources;
    for (const ref of resultArtifacts(result)) {
      const destination = resources?.some(
        (resource) =>
          (resource.role === "destination" || resource.role === "target") &&
          resource.resource_id === ref.resource_id,
      );
      const input = resources?.some(
        (resource) =>
          resource.role === "input" && resource.resource_id === ref.resource_id,
      );
      (destination ? outputs : input ? sources : referenced).set(
        artifactKey(ref),
        ref,
      );
    }
  }
  return {
    outputs: [...outputs.values()],
    sources: [...sources.values()],
    referenced: [...referenced.values()],
  };
}

export function artifactName(ref: Pick<ArtifactRef, "artifact_id">) {
  const last = ref.artifact_id.split(":").at(-1) ?? ref.artifact_id;
  return last.replaceAll("-", " ").replaceAll("_", " ");
}

export function workTitle(work: WorkFrame) {
  const outcome = work.request.outcome.trim();
  const sentence = outcome.split(/(?<=[.!?])\s/)[0];
  if (sentence.length <= 88) return sentence;
  return `${sentence.slice(0, 85).replace(/\s+\S*$/, "")}…`;
}

export function workCase(work: WorkFrame) {
  const sources = workArtifacts(work).sources;
  const command = work.request.command_id;
  const opaque =
    command.replaceAll("-", "").match(/[a-f0-9]{16,}/i)?.[0] ?? command;
  const trial = command.includes(":trial:")
    ? `/${command.split(":").at(-1)}`
    : "";
  const identity = `Case ${opaque.slice(-8)}${trial}`;
  return sources.length
    ? `${sources
        .slice(0, 2)
        .map((ref) => `${ref.artifact_id} · r${ref.logical_revision}`)
        .join(" / ")} · ${identity}`
    : identity;
}

export function verificationResults(work: WorkFrame) {
  const selected = new Set(work.completion_commands ?? []);
  const results = currentResults(work).filter(
    (result) =>
      work.status !== "completed" ||
      !work.completion_commands ||
      selected.has(result.command_id),
  );
  return results
    .filter(
      (result, index) =>
        !results
          .slice(index + 1)
          .some(
            (later) =>
              later.tool.tool_id === result.tool.tool_id &&
              later.tool.version === result.tool.version,
          ),
    )
    .flatMap((result) => {
      const data = resultData(result);
      if (!data) return [];
      // Summarize only admitted checks for this exact tool/version. Arbitrary payload fields
      // and a completed operation are not evidence that the requested outcome was verified.
      const declared = (work.request.checks ?? []).filter(
        (check) =>
          check.tool.tool_id === result.tool.tool_id &&
          check.tool.version === result.tool.version,
      );
      const admitted = declared.flatMap((check) => {
        try {
          const expected: unknown = JSON.parse(check.equals_json);
          if (expected !== null && typeof expected === "object") return [];
          const observed = check.pointer
            .split("/")
            .slice(1)
            .reduce<unknown>((value, part) => {
              const key = part.replaceAll("~1", "/").replaceAll("~0", "~");
              return value && typeof value === "object"
                ? (value as Record<string, unknown>)[key]
                : undefined;
            }, data);
          return [{ label: check.description, passed: observed === expected }];
        } catch {
          return [];
        }
      });
      if (admitted.length) {
        const passed = admitted.every((check) => check.passed);
        const checks =
          data.checks &&
          typeof data.checks === "object" &&
          !Array.isArray(data.checks)
            ? Object.entries(data.checks as Record<string, unknown>)
                .filter(([, value]) => typeof value === "boolean")
                .map(([key, value]) => ({
                  label: key.replaceAll("_", " "),
                  passed: value === true,
                }))
            : admitted;
        const details = [
          typeof data.current_revision === "string"
            ? `Revision ${data.current_revision}`
            : "",
          typeof data.reviewer === "string" ? `Reviewer: ${data.reviewer}` : "",
          typeof data.owner === "string" ? `Owner: ${data.owner}` : "",
        ].filter(Boolean);
        const findings = Array.isArray(data.findings)
          ? data.findings.filter(
              (finding): finding is string => typeof finding === "string",
            )
          : [];
        return [{ key: result.command_id, passed, checks, details, findings }];
      }
      return [];
    });
}
