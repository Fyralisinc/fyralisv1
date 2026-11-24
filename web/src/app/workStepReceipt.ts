import type { WorkFrame } from "../model";
import { parseObject } from "./ExactDecisionReview";
import { resultData } from "./workPresentation";

type Result = WorkFrame["results"][number];
type Invocation = NonNullable<WorkFrame["invocations"]>[number];
type Fact = [label: string, value: string | number | undefined];
type StepReceipt = ReturnType<typeof receipt> & {
  observation?: { key: string; pending: boolean };
  textLabel?: string;
};

const titles: Record<string, string> = {
  "mcp.drive.file.read": "Read the Drive file",
  "drive.packet.export.start": "Start Drive export",
  "drive.packet.export.status": "Check Drive export",
  "mcp.cloudwatch.alarm.read": "Read CloudWatch alarm",
  "github.release.read": "Check GitHub release",
  "mcp.ramp.transaction.read": "Check Ramp transaction",
  "mcp.fireflies.transcript.read": "Read meeting summary",
  "jira.issue.read": "Read Jira issue",
  "mcp.grafana.dashboard.read": "Check Grafana dashboard",
  "mcp.docusign.envelope.read": "Check DocuSign envelope",
  "mcp.calendar.event.read": "Check calendar event",
  "slack.dm.open": "Open Slack conversation",
  "slack.dm.post": "Send Slack question",
  "slack.dm.thread.read": "Check Slack replies",
  "jira.comment.create": "Post Jira comment",
  "slack.message.post": "Post Slack announcement",
  "jira.comments.read": "Read back Jira comment",
  "slack.handoff.verify": "Verify Slack announcement",
};

function toolKind(tool: Result["tool"]) {
  if (tool.version !== 1) return "";
  return tool.tool_id.startsWith("mcp.")
    ? tool.tool_id.replace(/\.[0-9a-f]{64}$/, "")
    : tool.tool_id;
}

export function workToolTitle(tool: Result["tool"]) {
  const kind = toolKind(tool);
  return Object.hasOwn(titles, kind) ? titles[kind] : undefined;
}

function object(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

function text(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

export function cloudWatchReading(result: Result) {
  if (
    toolKind(result.tool) !== "mcp.cloudwatch.alarm.read" ||
    result.status !== "completed"
  )
    return undefined;
  const data = resultData(result);
  const name = text(data?.native_id);
  const resource = text(data?.resource_id);
  const state = text(object(data?.record)?.StateValue);
  return name && resource && state ? { name, resource, state } : undefined;
}

function adfText(value: unknown): string | undefined {
  const node = object(value);
  if (node?.type === "text") return text(node.text);
  if (!Array.isArray(node?.content)) return undefined;
  const lines = node.content.map(adfText).filter(Boolean);
  return text(lines.join(node.type === "doc" ? "\n" : " "));
}

function receipt(facts: Fact[], summary?: string, recordedText?: string) {
  const fields = facts.filter(
    (fact): fact is [string, string | number] => fact[1] !== undefined,
  );
  return {
    fields,
    summary:
      summary ??
      fields
        .slice(0, 2)
        .map(([label, value]) => `${label} ${value}`)
        .join(" · "),
    text: recordedText,
  };
}

export function describeWorkStep(
  result: Result,
  invocation?: Invocation,
): StepReceipt | undefined {
  if (result.status !== "completed") return undefined;
  const data = resultData(result);
  if (!data) return undefined;
  const record = object(data.record);
  const content = parseObject(data.content_json);
  const args =
    invocation?.command_id === result.command_id &&
    invocation.tool.tool_id === result.tool.tool_id &&
    invocation.tool.version === result.tool.version
      ? parseObject(invocation.arguments_json)
      : undefined;
  const nativeId = text(data.native_id);
  const kind = toolKind(result.tool);
  switch (kind) {
    case "mcp.drive.file.read":
      return receipt([
        ["File", text(record?.name)],
        ["Revision", text(data.revision) ?? text(record?.headRevisionId)],
      ]);
    case "drive.packet.export.start": {
      const id = text(data.job_id);
      const revision = text(args?.revision);
      if (!id) return undefined;
      return receipt(
        [
          ["Input revision", revision],
          ["Export job", id],
        ],
        revision ? `Started ${id} for revision ${revision}.` : `Started ${id}.`,
      );
    }
    case "drive.packet.export.status": {
      const verified = data.status === "completed" && data.verified === true;
      const revision = text(data.packet_revision);
      const jobId = text(data.job_id);
      const resource = text(data.resource_id);
      const pending = data.status === "pending";
      const result = receipt(
        [
          ["Export job", jobId],
          ["Status", text(data.status)],
          ["Packet revision", revision],
        ],
        verified && revision
          ? `Verified the export of revision ${revision}.`
          : pending
            ? "The export was still pending."
            : undefined,
      );
      return {
        ...result,
        observation:
          jobId && resource && (pending || verified)
            ? { key: JSON.stringify([kind, resource, jobId]), pending }
            : undefined,
      };
    }
    case "mcp.cloudwatch.alarm.read":
      return receipt([
        ["Alarm", nativeId],
        ["State", text(record?.StateValue)],
      ]);
    case "github.release.read":
      return receipt([
        ["Release", text(data.tag)],
        ["Build", text(data.build)],
      ]);
    case "mcp.ramp.transaction.read": {
      const amount =
        typeof record?.amount === "number" ? record.amount : undefined;
      const charge = text(
        [amount, text(record?.currency_code)]
          .filter((part) => part !== undefined)
          .join(" "),
      );
      return receipt([
        ["Status", text(record?.state)],
        ["Amount", charge],
        ["Merchant", text(record?.merchant_name)],
      ]);
    }
    case "mcp.fireflies.transcript.read":
      return receipt(
        [["Meeting", text(record?.title)]],
        undefined,
        text(object(record?.summary)?.overview),
      );
    case "jira.issue.read": {
      const fields = object(content?.fields);
      return receipt(
        [
          ["Issue", text(content?.key)],
          ["Status", text(object(fields?.status)?.name)],
        ],
        undefined,
        adfText(fields?.description),
      );
    }
    case "mcp.grafana.dashboard.read":
      return receipt([
        ["Dashboard", text(record?.title)],
        [
          "Revision",
          typeof record?.version === "number" ? record.version : undefined,
        ],
      ]);
    case "mcp.docusign.envelope.read":
      return receipt([
        ["Envelope", nativeId],
        ["Status", text(record?.status)],
        ["Completed at", text(record?.completedDateTime)],
      ]);
    case "mcp.calendar.event.read":
      return receipt([
        ["Event", text(record?.summary)],
        ["Starts at", text(object(record?.start)?.dateTime)],
        ["Status", text(record?.status)],
      ]);
    case "slack.dm.open":
      return receipt(
        [["Conversation", text(data.conversation_id)]],
        "Opened a Slack direct message.",
      );
    case "slack.dm.post":
      return receipt(
        [["Conversation", text(data.conversation_id)]],
        "Sent the question in Slack.",
        text(content?.text),
      );
    case "slack.dm.thread.read": {
      if (!Array.isArray(content?.messages)) return undefined;
      const replies = content.messages.flatMap((message) => {
        const row = object(message);
        const messageText = text(row?.text);
        return nativeId && row?.thread_ts === nativeId && messageText
          ? [messageText]
          : [];
      });
      const conversation = text(data.conversation_id);
      return {
        ...receipt(
          [
            ["Conversation", conversation],
            ["Thread messages read", replies.length],
          ],
          replies.length
            ? `Slack returned ${replies.length} ${replies.length === 1 ? "message" : "messages"}.`
            : "No thread messages on this check.",
          text(replies.join("\n\n")),
        ),
        textLabel: "Messages returned by Slack",
      };
    }
    case "jira.comment.create":
      return receipt(
        [
          ["Issue ID", text(data.resource_id)],
          ["Comment ID", nativeId],
        ],
        nativeId ? `Saved Jira comment ${nativeId}.` : undefined,
        text(data.text) ?? adfText(content?.body),
      );
    case "slack.message.post":
      return receipt(
        [
          ["Channel ID", text(content?.channel)],
          ["Message ID", nativeId],
        ],
        "Saved the Slack announcement.",
        text(content?.text),
      );
    case "jira.comments.read": {
      const comments = Array.isArray(content?.comments) ? content.comments : [];
      const comment = comments
        .map(object)
        .find((row) => nativeId && row?.id === nativeId);
      const issue = text(object(content?.issue)?.key);
      return receipt(
        [
          ["Issue", issue],
          ["Comment ID", nativeId],
        ],
        data.verified === true && nativeId
          ? `Verified saved Jira comment ${nativeId}.`
          : undefined,
        adfText(comment?.body),
      );
    }
    case "slack.handoff.verify":
      return receipt(
        [
          ["Channel ID", text(data.resource_id)],
          ["Message ID", nativeId],
        ],
        data.verified === true
          ? "Verified the exact saved Slack announcement."
          : undefined,
        text(data.text),
      );
  }
  return undefined;
}
