import { Fragment } from "react";
import type { DecisionVersion } from "../model";

const exactQuestion =
  /^Approve this exact (\S+) action for Goal \S+\? Digest [a-f0-9]{64}\.$/;
const exactRecordPrefix = "Exact action and result basis: ";

function actionLabel(tool: string) {
  if (tool === "alpen.patch_source") return "Alpen source patch";
  const words = tool.split(/[._]+/).filter(Boolean);
  const pullRequestIndex = words.findIndex((word) => /^pr[0-9]+$/i.test(word));
  if (pullRequestIndex !== -1) {
    const request = words[pullRequestIndex].slice(2);
    const detail = words.slice(pullRequestIndex + 1).join(" ");
    return detail
      ? `PR #${request} · ${detail.charAt(0).toUpperCase()}${detail.slice(1)}`
      : `PR #${request}`;
  }
  return words.join(" ");
}

export function decisionTitle(question: string) {
  const match = exactQuestion.exec(question);
  if (match?.[1] === "alpen.patch_source") return "Review Alpen source patch";
  return match ? actionLabel(match[1]) : question;
}

type JsonObject = Record<string, unknown>;

function object(value: unknown): JsonObject | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonObject)
    : undefined;
}

export function parseObject(raw: unknown): JsonObject | undefined {
  if (typeof raw !== "string") return undefined;
  try {
    return object(JSON.parse(raw));
  } catch {
    return undefined;
  }
}

type SourceEdit = { path: string; before: string; after: string };

function isSourceEdit(edit: unknown): edit is SourceEdit {
  const fields = object(edit);
  return (
    typeof fields?.path === "string" &&
    typeof fields.before === "string" &&
    typeof fields.after === "string"
  );
}

function readAlpenPatch(args: JsonObject) {
  const { edits, source_revision: revision } = args;
  if (
    args.resource_id !== "company-files" ||
    typeof revision !== "string" ||
    !Array.isArray(edits) ||
    edits.length === 0 ||
    !edits.every(isSourceEdit)
  )
    return undefined;
  const adds = (path: string, fragment: string) =>
    edits.some(
      (edit) =>
        edit.path === path &&
        edit.after.includes(fragment) &&
        !edit.before.includes(fragment),
    );
  const logging =
    edits.length === 2 &&
    adds(
      "erpc/projects.go",
      "if !common.HasErrorCode(err, common.ErrCodeNetworkMethodIgnored)",
    ) &&
    adds(
      "erpc/http_server.go",
      'Msg("method ignored by every configured upstream")',
    );
  const retry =
    edits.length === 2 &&
    adds("common/errors.go", "func NewErrNetworkMethodIgnored(") &&
    adds("erpc/networks.go", "err := common.NewErrNetworkMethodIgnored(");
  const title = logging
    ? "Reduce duplicate logs for unsupported RPC requests"
    : retry
      ? "Skip retries when no upstream supports the request"
      : "Review Alpen source patch";
  const purpose = logging
    ? "Repeated error logs overwhelmed the alert query in the STR-4366 replay. This patch keeps one concise explanation when every upstream ignores a request."
    : retry
      ? "In the STR-4366 replay, eRPC kept retrying requests that no upstream could handle. This patch returns the unsupported-method error before retries begin."
      : "Review the exact edits to see what Fyralis will apply.";
  return { title, revision, edits, purpose };
}

export function readExactDecision(decision: DecisionVersion | undefined) {
  if (decision?.required_scope !== "approval") return undefined;
  const toolId = exactQuestion.exec(decision.question)?.[1];
  const exactRecord = decision.constraints.find((line) =>
    line.startsWith(exactRecordPrefix),
  );
  if (!toolId || !exactRecord) return undefined;

  const record = parseObject(exactRecord.slice(exactRecordPrefix.length));
  const action = object(record?.action);
  const tool = object(action?.tool);
  const args = parseObject(action?.arguments_json);
  if (!args || tool?.tool_id !== toolId) return undefined;

  const resultBasis = (
    Array.isArray(record?.results) ? record.results : []
  ).flatMap((value) => {
    const result = object(value);
    const ref = object(result?.tool);
    return result?.status === "completed" &&
      typeof result.command_id === "string" &&
      typeof ref?.tool_id === "string" &&
      typeof ref.version === "number" &&
      typeof result.data_json === "string"
      ? [
          {
            commandId: result.command_id,
            toolId: ref.tool_id,
            toolVersion: ref.version,
            dataJson: result.data_json,
          },
        ]
      : [];
  });
  const originalSources = [
    ...new Set(
      (Array.isArray(record?.inputs) ? record.inputs : []).flatMap((value) => {
        const input = object(value);
        return input?.kind === "evidence" &&
          typeof input.key === "string" &&
          input.key.startsWith("goal-original:") &&
          typeof input.reference === "string" &&
          decision.basis_evidence_ids.includes(input.reference)
          ? [input.reference]
          : [];
      }),
    ),
  ];
  const patch =
    toolId === "alpen.patch_source" ? readAlpenPatch(args) : undefined;
  const file =
    typeof args.artifact_id === "string" ? args.artifact_id : undefined;
  const text = typeof args.text === "string" ? args.text : undefined;
  const destination =
    typeof args.resource_id === "string" ? args.resource_id : undefined;
  const revision =
    typeof args.revision === "string" ? args.revision : undefined;
  const documentTitle = file && text?.match(/^# ([^\r\n]+)(?:\r?\n|$)/);
  const publication = Boolean(
    file && /(^|[._])(publish|write)([._]|$)/.test(toolId),
  );
  const destinationLabel = patch
    ? "Isolated Alpen replay"
    : destination === "company-files"
      ? "Company files"
      : destination;
  const onboarding =
    toolId === "synthetic.onboarding_configure" &&
    typeof args.enterprise_queue === "string" &&
    typeof args.handover_ready === "boolean"
      ? { queue: args.enterprise_queue, ready: args.handover_ready }
      : undefined;
  const title = patch
    ? patch.title
    : documentTitle
      ? documentTitle[1]
      : onboarding
        ? `Set the enterprise onboarding queue to ${onboarding.queue}`
        : `Review ${actionLabel(toolId)}`;
  const actionTitle = publication
    ? destinationLabel
      ? `Publish to ${destinationLabel}`
      : "Publish the prepared file"
    : title;
  const consequence = patch
    ? `Approval lets Fyralis apply these edits in the isolated Alpen replay. ${patch.purpose}`
    : publication
      ? `Approving lets Fyralis publish ${file}${destinationLabel ? ` to ${destinationLabel}` : ""}. This approval applies to the exact file shown here.`
      : onboarding
        ? `Approving lets Fyralis set the enterprise onboarding queue to ${onboarding.queue} and mark the handover ${onboarding.ready ? "ready" : "as still pending"}.`
        : `Approving lets Fyralis carry out this exact action. Review the proposed values and sources before deciding.`;
  return {
    exactRecord,
    resultBasis,
    originalSources,
    binding:
      typeof record?.work_id === "string" &&
      typeof action?.command_id === "string" &&
      typeof action.arguments_json === "string" &&
      typeof tool.version === "number"
        ? {
            workId: record.work_id,
            commandId: action.command_id,
            toolId,
            toolVersion: tool.version,
            argumentsJson: action.arguments_json,
          }
        : undefined,
    title,
    actionTitle,
    consequence,
    publication,
    file,
    destination: destinationLabel,
    revision: patch?.revision ?? revision,
    patch,
    onboarding,
    body: documentTitle ? text!.slice(documentTitle[0].length).trim() : text,
    additionalArguments: patch
      ? []
      : Object.entries(args).filter(
          ([key]) =>
            !["artifact_id", "text", "resource_id", "revision"].includes(key),
        ),
  };
}

function inline(text: string) {
  const pattern =
    /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\(https?:\/\/[^)\s]+\))/g;
  return text.split(pattern).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**"))
      return <strong key={index}>{inline(part.slice(2, -2))}</strong>;
    if (part.startsWith("`") && part.endsWith("`"))
      return <code key={index}>{part.slice(1, -1)}</code>;
    const link = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(part);
    if (link)
      return (
        <a key={index} href={link[2]} target="_blank" rel="noreferrer">
          {link[1]}
        </a>
      );
    return <Fragment key={index}>{part}</Fragment>;
  });
}

export function DecisionTextPreview({ text }: { text: string }) {
  return (
    <div className="decision-document">
      {text.split(/\r?\n[ \t]*\r?\n/).map((block, index) => {
        const lines = block.trim().split(/\r?\n/);
        if (!block.trim()) return null;
        if (lines.every((line) => /^[-*] /.test(line)))
          return (
            <ul key={index}>
              {lines.map((line, row) => (
                <li key={row}>{inline(line.slice(2))}</li>
              ))}
            </ul>
          );
        const heading = lines.length === 1 && /^#{1,6} (.*)$/.exec(lines[0]);
        if (heading) return <h3 key={index}>{inline(heading[1])}</h3>;
        return <p key={index}>{inline(block)}</p>;
      })}
    </div>
  );
}

export function ExactDecisionReview({
  approval,
}: {
  approval: NonNullable<ReturnType<typeof readExactDecision>>;
}) {
  const { file, destination, revision, body, patch, additionalArguments } =
    approval;
  return (
    <>
      {patch && (
        <section className="decision-document decision-patch-check">
          <h3>How Fyralis will verify it</h3>
          <p>
            Fyralis will rerun STR-4366 to check that a real error triggers an
            alert, healthy RPC requests still succeed, and the logs explain
            unsupported requests.
          </p>
        </section>
      )}
      {(file || destination || revision) && (
        <dl
          className="decision-change-details"
          aria-label="Scope of the change"
        >
          {destination && (
            <div>
              <dt>Destination</dt>
              <dd>{destination}</dd>
            </div>
          )}
          {file && (
            <div>
              <dt>File</dt>
              <dd>{file}</dd>
            </div>
          )}
          {revision && (
            <div>
              <dt>Source revision</dt>
              <dd>
                <code title={revision}>
                  {/^[a-f0-9]{40}$/.test(revision) ||
                  (patch && /^[a-f0-9]{64}$/.test(revision))
                    ? revision.slice(0, 7)
                    : revision}
                </code>
              </dd>
            </div>
          )}
        </dl>
      )}
      {body && <DecisionTextPreview text={body} />}
      {patch && (
        <details className="decision-exact-record">
          <summary>View exact code edits</summary>
          {patch.edits.map(({ path, before, after }, index) => (
            <details className="decision-source-edit" key={index}>
              <summary>
                <code>{path}</code>
              </summary>
              <dl className="decision-action-fields">
                <div>
                  <dt>Before</dt>
                  <dd>
                    <pre>{before}</pre>
                  </dd>
                </div>
                <div>
                  <dt>After</dt>
                  <dd>
                    <pre>{after}</pre>
                  </dd>
                </div>
              </dl>
            </details>
          ))}
        </details>
      )}
      {additionalArguments.length > 0 && (
        <details className="decision-exact-record">
          <summary>Exact action values</summary>
          <dl className="decision-action-fields">
            {additionalArguments.map(([field, value]) => (
              <div key={field}>
                <dt>{field.replaceAll("_", " ")}</dt>
                <dd>
                  {typeof value === "string"
                    ? value
                    : JSON.stringify(value, null, 2)}
                </dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </>
  );
}
