import type { ButtonHTMLAttributes } from "react";

type Mark = "decision" | "input" | "suggestion" | "goal" | "context" | "source";

export function RequestIcon({ kind }: { kind: Mark }) {
  const paths = {
    decision:
      "M6 16V5m-2.6 2.6L6 5l2.6 2.6M6 13h4a4.5 4.5 0 0 0 4.5-4.5V4m-2.4 2.5L14.5 4 17 6.5",
    input:
      "M9 9.3a2.85 2.85 0 1 0 0-5.7 2.85 2.85 0 0 0 0 5.7ZM3.2 16.5v-1.1a4.2 4.2 0 0 1 4.2-4.2h2.4m2.1 3.4 1.7 1.7 3.4-4",
    suggestion: "m3.5 10 12.8-6.3-5.6 13-1.9-5.4z",
    goal: "M2.3 14.5V5.4A1.6 1.6 0 0 1 3.9 3.8h4l2 2h5.7a1.4 1.4 0 0 1 1.4 1.4v1.4",
    context: "M3 5h14M3 10h6m3 0h5M3 15h9",
    source:
      "M4.5 2.8h7.1l3.9 4v10.4H4.5zM11.4 3v4.1h3.8M7.3 10.5h5.3m-5.3 2.8h4",
  };
  return (
    <svg
      className="request-icon"
      width="20"
      height="20"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.55"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[kind]} />
      {kind === "goal" && (
        <path
          className="goal-folder-front"
          d="M2.4 14.6 4.2 9a1.3 1.3 0 0 1 1.3-.9h11.6a.95.95 0 0 1 .9 1.2l-1.9 5.9a1.7 1.7 0 0 1-1.6 1.1H4a1.6 1.6 0 0 1-1.6-1.7Z"
        />
      )}
    </svg>
  );
}

export function ReviewDecisionButton({
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className={`review-decision-trigger ${className}`}
    >
      <RequestIcon kind="decision" />
      <span>{children}</span>
    </button>
  );
}
