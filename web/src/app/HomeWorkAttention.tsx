import { useEffect, useState } from "react";
import { useInfiniteQuery, useQueries, useQuery } from "@tanstack/react-query";
import { workApi } from "../api/work";
import { operationApi } from "../api/capabilityRequests";
import { ForwardIcon } from "./GoalVisuals";
import { assessmentStopped, useAssignments } from "./WorkAssignment";
import { replyOwner, shortWorkTitle } from "./workPresentation";
import { workResourceHref } from "../state/ui";
import { SavedReplyLabel } from "./WorkReplyLabel";

export type DeliveryAttentionTarget = { providerId: string; requestId: string };
export function HomeWorkAttention({
  actor,
  workAvailable,
  providers,
  active,
  onOpenWork,
  onOpenRequest,
  onCountChange,
}: {
  actor: string;
  workAvailable: boolean;
  providers: { object_id: string; name: string }[];
  active: boolean;
  onOpenWork: (id: string) => void;
  onOpenRequest: (target: DeliveryAttentionTarget) => void;
  onCountChange?: (count: number) => void;
}) {
  const [visible, setVisible] = useState(3);
  const assignments = useAssignments(active && workAvailable && !!actor);
  const currentAssignments =
    assignments.isError || !workAvailable || !actor
      ? []
      : (assignments.data?.pages.flatMap((page) => page.items) ?? []);
  const interrupted = currentAssignments.filter(
    (item) => item.next_action === "resume_verification",
  );
  const stopped = currentAssignments.filter(
    (item) => item.current_goal && assessmentStopped(item),
  );
  // Native Work.list is tenant AND principal scoped, not the set of all readable shared jobs.
  const waiting = useInfiniteQuery({
    queryKey: ["work-attention", actor, "waiting"],
    queryFn: ({ pageParam }) => workApi.list("waiting", pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: active && workAvailable && !!actor,
    staleTime: 0,
    refetchInterval: 15000,
  });
  const attention = useInfiniteQuery({
    queryKey: ["work-attention", actor, "needs_attention"],
    queryFn: ({ pageParam }) => workApi.list("needs_attention", pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: active && workAvailable && !!actor,
    staleTime: 0,
    refetchInterval: 15000,
  });
  const requests = useQueries({
    queries: providers.map((provider) => ({
      queryKey: ["operations", actor, provider.object_id],
      queryFn: () => operationApi.list(provider.object_id),
      enabled: active && !!actor,
      staleTime: 0,
      refetchInterval: 15000,
    })),
  });
  const workReads = [waiting, attention];
  const works = [
    ...new Map(
      workReads
        .filter((read) => !read.isError)
        .flatMap((read) => read.data?.pages.flatMap((page) => page.items) ?? [])
        .filter(
          (work) =>
            ["waiting", "needs_attention"].includes(work.status) &&
            work.wait?.reason === "human_decision" &&
            !work.wait.native_decision_id,
        )
        .map((work) => [work.request.command_id, work]),
    ).values(),
  ];
  const deliveries = requests.flatMap((read, index) => {
    if (read.isError || !read.data || read.data.actor_object_id !== actor)
      return [];
    return read.data.items.flatMap((request) => {
      const question =
        request.assessment?.human_question ?? request.feedback?.human_question;
      const needsAnswer =
        request.status === "needs_information" &&
        question?.recipient_object_id === actor;
      const needsAcceptance =
        request.status === "awaiting_acceptance" &&
        request.report?.completed &&
        read.data.roles.includes("accept");
      return needsAnswer || needsAcceptance
        ? [
            {
              request,
              providerId: providers[index].object_id,
              question: needsAnswer
                ? question!.question
                : "Review the reported delivery",
              action: needsAnswer ? "Reply" : "Review delivery",
            },
          ]
        : [];
    });
  });
  const reads = [
    ...(workAvailable ? [assignments, ...workReads] : []),
    ...requests,
  ];
  const failed = reads.some((read) => read.isError);
  const pending = reads.some((read) => read.isLoading);
  const limited = requests.some(
    (read) => (read.data?.items.length ?? 0) >= 100,
  );
  const count = interrupted.length + works.length + deliveries.length;
  useEffect(() => {
    onCountChange?.(count);
  }, [count, onCountChange]);
  if (!workAvailable && !providers.length) return null;
  const inputQueue = (
    <section
      className="home-operational-attention"
      aria-label="Work needing your input"
    >
      {(count > 0 || pending || failed || !actor || limited) && (
        <h2>Work needing your input</h2>
      )}
      {!actor && (
        <p className="home-coverage" role="status">
          Work attention isn’t linked to your identity yet. Ask your workspace
          contact to check your access.
        </p>
      )}
      {pending && (
        <p className="home-coverage" role="status">
          Checking your work and deliveries…
        </p>
      )}
      {failed && (
        <p className="home-coverage" role="alert">
          Some work couldn’t be checked. Your attention list may be incomplete.{" "}
          <button
            onClick={() =>
              reads
                .filter((read) => read.isError)
                .forEach((read) => void read.refetch())
            }
          >
            Check work again
          </button>
        </p>
      )}
      {limited && (
        <p className="home-coverage" role="status">
          Delivery coverage is limited to the first 100 saved requests per
          provider. Older requests may need review in Delivery requests.
        </p>
      )}
      {interrupted.slice(0, visible).map((assignment) => (
        <article
          className="home-action-card home-attention-goal"
          key={assignment.assignment_id}
        >
          <button
            className="home-goal-entry"
            data-home-goal-entry
            onClick={() => onOpenWork(assignment.assignment_id)}
          >
            <span className="home-goal-entry-copy">
              <strong>{assignment.title}</strong>
              <span className="home-attention-reason">
                The approved change is saved. Verification was interrupted.
              </span>
              <small>Fyralis work</small>
            </span>
            <span className="home-goal-open">
              Open work <ForwardIcon />
            </span>
          </button>
        </article>
      ))}
      {works.slice(0, Math.max(0, visible - interrupted.length)).map((work) => (
        <article
          className="home-action-card home-attention-goal"
          key={work.request.command_id}
        >
          <button
            className="home-goal-entry"
            data-home-goal-entry
            onClick={() =>
              onOpenWork(
                work.request.goal_step?.pursuit_id ?? work.request.command_id,
              )
            }
          >
            <span className="home-goal-entry-copy">
              <strong>{work.request.outcome}</strong>
              <span className="home-attention-reason">
                {work.wait!.question}
              </span>
              <small>Fyralis work</small>
            </span>
            <span className="home-goal-open">
              Reply <ForwardIcon />
            </span>
          </button>
        </article>
      ))}
      {deliveries
        .slice(0, Math.max(0, visible - interrupted.length - works.length))
        .map(({ request, providerId, question, action }) => (
          <article
            className="home-action-card home-attention-goal"
            key={request.request_id}
          >
            <button
              className="home-goal-entry"
              data-home-goal-entry
              onClick={() =>
                onOpenRequest({ providerId, requestId: request.request_id })
              }
            >
              <span className="home-goal-entry-copy">
                <strong>{request.terms.outcome}</strong>
                <span className="home-attention-reason">{question}</span>
                <small>Delivery request</small>
              </span>
              <span className="home-goal-open">
                {action} <ForwardIcon />
              </span>
            </button>
          </article>
        ))}
      {count > visible && (
        <button className="home-more" onClick={() => setVisible((n) => n + 3)}>
          Show {Math.min(3, count - visible)} more work items
        </button>
      )}
      {[assignments, ...workReads].some((read) => read.hasNextPage) && (
        <button
          className="home-more"
          disabled={[assignments, ...workReads].some(
            (read) => read.isFetchingNextPage,
          )}
          onClick={() =>
            [assignments, ...workReads]
              .filter((read) => read.hasNextPage)
              .forEach((read) => void read.fetchNextPage())
          }
        >
          Check more waiting work
        </button>
      )}
    </section>
  );
  return (
    <>
      {inputQueue}
      {stopped.length > 0 && (
        <section className="home-stopped-work" aria-label="Work that stopped">
          <h2>Work that stopped</h2>
          <ul>
            {stopped.slice(0, 3).map((assignment) => (
              <li key={assignment.assignment_id}>
                <button
                  className="home-stopped-link"
                  onClick={() => onOpenWork(assignment.assignment_id)}
                >
                  <span>
                    <strong>{shortWorkTitle(assignment.title)}</strong>
                    <span>Assessment stopped before approval.</span>
                  </span>
                  <ForwardIcon />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function HomeReplyHandoff({
  actor,
  onOpenWork,
}: {
  actor: string;
  onOpenWork: (id: string) => void;
}) {
  const latest = useQuery({
    queryKey: ["work-attention", actor, "last-reply"],
    queryFn: workApi.latestReply,
    refetchOnMount: "always",
    refetchInterval: 15000,
    gcTime: 0,
    retry: false,
  });
  const handoff =
    latest.isSuccess && latest.isFetchedAfterMount ? latest.data.handoff : null;
  const owner = handoff && replyOwner(handoff.status);
  if (
    !handoff ||
    !owner ||
    handoff.last_reply.committed_version > handoff.current_version
  )
    return null;
  const workId = handoff.pursuit_id ?? handoff.work_id;
  return (
    <a
      className="home-reply-handoff"
      href={workResourceHref(undefined, workId)}
      onClick={(event) => {
        if (
          event.button ||
          event.metaKey ||
          event.ctrlKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        onOpenWork(workId);
      }}
    >
      <SavedReplyLabel />
      <span className="home-reply-subject">
        {shortWorkTitle(handoff.outcome)}
      </span>
      <span className="home-reply-owner">{owner}</span>
      <ForwardIcon />
    </a>
  );
}
