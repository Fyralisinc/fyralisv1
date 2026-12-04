import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ApiError, request } from "../api/client";
import {
  monitorActionSchema,
  monitorCommandResultSchema,
  monitorRuleSchema,
  workflowMonitorSchema,
} from "../api/workflowMonitor";
import { postStaffCase, staffCasePath } from "./StaffCaseActivation";

type Selection = {
  identity: string;
  subscriptionId: string;
  reportingTimezone?: string;
};
type ControlProps = Selection & { onChanged: () => void };
type ControlReview = {
  action: z.infer<typeof monitorActionSchema>;
  expected_revision: number;
  command_id: string;
};

function monitorPath(subscriptionId: string) {
  return `${staffCasePath}/workspace/monitor/${encodeURIComponent(subscriptionId)}`;
}

function useMonitor({ identity, subscriptionId }: Selection) {
  return useQuery({
    queryKey: ["workflow-monitor", identity, subscriptionId],
    queryFn: async ({ signal }) =>
      workflowMonitorSchema.parse(
        await request<unknown>(monitorPath(subscriptionId), { signal }),
      ),
    retry: false,
  });
}

function MonitorDate({
  value,
  reportingTimezone,
}: {
  value: string | null;
  reportingTimezone?: string;
}) {
  return value ? (
    <time dateTime={value}>
      {new Date(value).toLocaleString(undefined, {
        timeZone: reportingTimezone,
      })}
    </time>
  ) : (
    "Unavailable"
  );
}

const actionLabel = {
  pause: "Pause monitoring",
  resume: "Resume monitoring",
} as const;
const stateLabel = {
  active: "Active",
  paused: "Paused",
  disabled: "Disabled",
  degraded: "Source check failed",
  unknown: "Awaiting first scan",
} as const;
const confirmLabel = {
  pause: "Confirm pause",
  resume: "Confirm resume",
} as const;
const comparisons: Record<string, string> = {
  gt: ">",
  ge: "≥",
  lt: "<",
  le: "≤",
  eq: "=",
};

function followUpInterval(seconds: number | null) {
  if (seconds === null) return "Uses reviewed dates";
  const periods = [
    [86400, "day"],
    [3600, "hour"],
    [60, "minute"],
    [1, "second"],
  ] as const;
  for (const [duration, unit] of periods) {
    if (seconds % duration === 0) {
      return new Intl.NumberFormat(undefined, {
        style: "unit",
        unit,
        unitDisplay: "long",
      }).format(seconds / duration);
    }
  }
}

function Rule({ rule }: { rule: z.infer<typeof monitorRuleSchema> }) {
  return (
    <>
      {rule.operation.replaceAll("_", " ")}{" "}
      {comparisons[rule.comparison] ?? rule.comparison} {rule.threshold}
    </>
  );
}

function Settings({
  identity,
  subscriptionId,
  reportingTimezone,
  onChanged,
}: ControlProps) {
  const [review, setReview] = useState<ControlReview | null>(null);
  const [message, setMessage] = useState("");
  const query = useMonitor({ identity, subscriptionId });
  const queryClient = useQueryClient();
  const command = useMutation({
    mutationFn: async (input: ControlReview) =>
      monitorCommandResultSchema.parse(
        await postStaffCase<unknown>(monitorPath(subscriptionId), input),
      ),
    onSuccess: ({ receipt, ...view }) => {
      queryClient.setQueryData(
        ["workflow-monitor", identity, subscriptionId],
        view,
      );
      setReview(null);
      setMessage(
        receipt.action === "pause" ? "Pause recorded." : "Resumption recorded.",
      );
      onChanged();
    },
    onError: (error) => {
      if (
        error instanceof ApiError &&
        [401, 403, 404, 409].includes(error.status)
      ) {
        setReview(null);
        setMessage(
          error.status === 409
            ? "The monitor changed. Review its settings and confirm again."
            : "Monitor access changed.",
        );
        void query.refetch();
        onChanged();
      } else {
        setMessage(
          "The change could not be confirmed. You can retry this same request.",
        );
      }
    },
    retry: false,
  });

  if (query.isPending) return <p role="status">Loading workflow settings…</p>;
  if (query.isError)
    return <p role="status">Workflow settings are unavailable.</p>;
  const {
    available_actions: actions,
    last_checked_at,
    last_successful_input_at,
    revision,
    state,
    settings,
  } = query.data;

  return (
    <section
      className="workflow-workspace__section"
      aria-label="Workflow monitor settings"
    >
      <h3 className="workflow-workspace__section-head">Monitoring</h3>
      <dl className="workflow-workspace__metadata">
        <div>
          <dt>Status</dt>
          <dd>{stateLabel[state]}</dd>
        </div>
        <div>
          <dt>Last scan</dt>
          <dd>
            <MonitorDate
              value={last_checked_at}
              reportingTimezone={reportingTimezone}
            />
          </dd>
        </div>
        <div>
          <dt>Last successful source read</dt>
          <dd>
            <MonitorDate
              value={last_successful_input_at}
              reportingTimezone={reportingTimezone}
            />
          </dd>
        </div>
        <div>
          <dt>Next scan</dt>
          <dd>
            <MonitorDate
              value={settings.next_check_at}
              reportingTimezone={reportingTimezone}
            />
          </dd>
        </div>
        <div>
          <dt>Manual check</dt>
          <dd>Unavailable for this subscription</dd>
        </div>
        <div>
          <dt>Approved through</dt>
          <dd>
            <MonitorDate
              value={settings.ends_at}
              reportingTimezone={reportingTimezone}
            />
          </dd>
        </div>
      </dl>
      <h3>Reviewed rules</h3>
      <dl className="workflow-workspace__metadata">
        <div>
          <dt>Source scope</dt>
          <dd>{settings.source_resource_ids.join(", ")}</dd>
        </div>
        <div>
          <dt>Active method</dt>
          <dd>
            {settings.method.capability_id} v
            {settings.method.capability_version}, binding{" "}
            {settings.method.binding_version}
          </dd>
        </div>
        <div>
          <dt>Opening rule</dt>
          <dd>
            <Rule rule={settings.opening} />
          </dd>
        </div>
        <div>
          <dt>Settlement rule</dt>
          <dd>
            <Rule rule={settings.settlement} />
          </dd>
        </div>
        <div>
          <dt>Follow-up interval</dt>
          <dd>{followUpInterval(settings.follow_up_seconds)}</dd>
        </div>
        <div>
          <dt>Reviewed limits</dt>
          <dd>
            {settings.max_cases} cases, {settings.max_runs} Work admissions
          </dd>
        </div>
      </dl>
      {message && <p role="status">{message}</p>}
      {review ? (
        <div className="workflow-workspace__notice">
          <p>
            {review.action === "pause"
              ? "New Work admissions from this monitor will pause. Existing Work can continue."
              : "The native worker can admit eligible Work again on its next authorized scan."}
          </p>
          <div className="workflow-workspace__actions">
            <button
              className="workflow-workspace__button workflow-workspace__button--primary"
              disabled={command.isPending}
              onClick={() => command.mutate(review)}
              type="button"
            >
              {confirmLabel[review.action]}
            </button>
            <button
              className="workflow-workspace__button"
              disabled={command.isPending}
              onClick={() => {
                setReview(null);
                void query.refetch();
              }}
              type="button"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        !query.isFetching &&
        actions.map((action) => (
          <button
            className="workflow-workspace__button"
            key={action}
            type="button"
            onClick={() => {
              setMessage("");
              setReview({
                action,
                expected_revision: revision,
                command_id: crypto.randomUUID(),
              });
            }}
          >
            {actionLabel[action]}
          </button>
        ))
      )}
    </section>
  );
}

export function WorkflowMonitorSettings(props: ControlProps) {
  return (
    <Settings
      key={JSON.stringify([props.identity, props.subscriptionId])}
      {...props}
    />
  );
}

export function WorkflowMonitorActivity(selection: Selection) {
  const { data, isPending, isError } = useMonitor(selection);
  return (
    <section
      className="workflow-workspace__section"
      aria-labelledby="workflow-monitor-activity"
    >
      <h3
        id="workflow-monitor-activity"
        className="workflow-workspace__section-head"
      >
        Monitoring changes
      </h3>
      {isPending ? (
        <p role="status">Loading monitoring changes…</p>
      ) : isError ? (
        <p>Monitoring changes are unavailable.</p>
      ) : !data.activity.length ? (
        <p>No monitor changes recorded.</p>
      ) : (
        <ul className="workflow-workspace__list">
          {data.activity.map((event) => (
            <li key={event.revision}>
              <strong>
                {event.action === "pause"
                  ? "Monitoring paused"
                  : "Monitoring resumed"}
              </strong>
              <p>{event.actor_id}</p>
              <MonitorDate
                value={event.occurred_at}
                reportingTimezone={selection.reportingTimezone}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
