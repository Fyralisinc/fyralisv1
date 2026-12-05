import { useId } from "react";
import { useQuery } from "@tanstack/react-query";
import { ApiError } from "../api/client";
import {
  readContributionUnderstanding,
  type CaseUnderstanding,
  type ContributionUnderstandingSelection,
} from "../api/workflowUnderstanding";
import { HumanReportComposer } from "./HumanReportComposer";
import type { SourceContext } from "./SourceReading";
import type { WorkflowEvidenceScope } from "../api/workflowEvidence";

type OpenEvidence = (id: string, context?: SourceContext) => void;

const statementDate = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kathmandu",
});

function StatementList({
  entries,
  onOpenEvidence,
}: {
  entries: CaseUnderstanding["entries"];
  onOpenEvidence?: OpenEvidence;
}) {
  return (
    <ul>
      {entries.map((entry) => (
        <li key={entry.entry_version_id}>
          <p>{entry.statement}</p>
          <p>
            {entry.formation === "synthesized"
              ? "Learned synthesis"
              : "Assimilated statement"}
            {" · "}
            <time dateTime={entry.updated_at}>
              {statementDate.format(new Date(entry.updated_at))}
            </time>
            {entry.effective_at && (
              <>
                {" · Effective "}
                <time dateTime={entry.effective_at}>
                  {statementDate.format(new Date(entry.effective_at))}
                </time>
              </>
            )}
          </p>
          {onOpenEvidence &&
            entry.evidence_ids.map((id, index) => (
              <button type="button" key={id} onClick={() => onOpenEvidence(id)}>
                Open original statement
                {entry.evidence_ids.length > 1 ? ` ${index + 1}` : ""}
              </button>
            ))}
        </li>
      ))}
    </ul>
  );
}

export function WorkflowCaseUnderstanding({
  understanding,
  onOpenEvidence,
  sourceScope,
}: {
  understanding: CaseUnderstanding | null | undefined;
  onOpenEvidence?: OpenEvidence;
  sourceScope?: WorkflowEvidenceScope;
}) {
  const heading = useId();
  const openEvidence =
    onOpenEvidence &&
    ((id: string) => {
      if (sourceScope && understanding?.original_evidence_ids.includes(id)) {
        onOpenEvidence(id, { workflowEvidence: sourceScope });
      } else {
        onOpenEvidence(id);
      }
    });
  return (
    <section aria-labelledby={heading} className="workflow-workspace__section">
      <h3 id={heading}>Business understanding</h3>
      {understanding ? (
        <>
          <p>{understanding.subject_name}</p>
          {understanding.status === "awaiting_assimilation" && (
            <p>Understanding for the current Finance record is pending.</p>
          )}
          {understanding.entries.length > 0 && (
            <StatementList
              entries={understanding.entries}
              onOpenEvidence={openEvidence}
            />
          )}
          {understanding.history.length > 0 && (
            <details>
              <summary>Earlier statements</summary>
              <StatementList
                entries={understanding.history}
                onOpenEvidence={openEvidence}
              />
            </details>
          )}
          {understanding.report_owner_object_id && (
            <details key={understanding.subject_object_id}>
              <summary>Provide evidence or a correction</summary>
              <HumanReportComposer
                initialOwner={understanding.report_owner_object_id}
                initialSubject={understanding.subject_object_id}
                draftScope={`${understanding.report_owner_object_id}:${understanding.subject_object_id}`}
              />
            </details>
          )}
        </>
      ) : (
        <p>Business understanding is unavailable for this record.</p>
      )}
    </section>
  );
}

export function WorkflowContributionUnderstanding({
  identity,
  onOpenEvidence,
  ...selection
}: ContributionUnderstandingSelection & {
  identity: string;
  onOpenEvidence?: OpenEvidence;
}) {
  const query = useQuery({
    queryKey: ["workflow-contribution-understanding", identity, selection],
    queryFn: ({ signal }) => readContributionUnderstanding(selection, signal),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  const status =
    query.error instanceof ApiError ? query.error.status : undefined;
  if (status === 403 || status === 404) {
    return <WorkflowCaseUnderstanding understanding={null} />;
  }
  if (query.isFetching)
    return <p role="status">Loading business understanding…</p>;
  if (query.isError) {
    return (
      <section
        className="workflow-workspace__section"
        aria-label="Business understanding"
      >
        <h3>Business understanding</h3>
        <p>
          {status === 409
            ? "Refresh the Finance records to open the current statement."
            : "Understanding could not be loaded."}
        </p>
        {status !== 409 && (
          <button type="button" onClick={() => void query.refetch()}>
            Retry understanding read
          </button>
        )}
      </section>
    );
  }
  return (
    <WorkflowCaseUnderstanding
      understanding={query.data}
      onOpenEvidence={onOpenEvidence}
      sourceScope={selection}
    />
  );
}
