import { useEffect, useState } from "react";

// Time is reassurance, not an invented retrieval/model stage or completion estimate.
export function AnswerProgress({ startedAt }: { startedAt?: number }) {
  const [seconds, setSeconds] = useState(() =>
    startedAt ? Math.max(0, Math.floor((Date.now() - startedAt) / 1000)) : 0,
  );
  useEffect(() => {
    const started = startedAt ?? Date.now();
    const timer = window.setInterval(
      () => setSeconds(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [startedAt]);
  return (
    <div className="answer-progress">
      <p role="status">
        {seconds >= 45
          ? "This is taking longer than usual. Your message is kept here."
          : seconds >= 15
            ? "Still working through your reply and the company records…"
            : "Checking your message against the company records…"}
      </p>
      <small>
        You can browse and return while this runs.
        {seconds > 0 && <span aria-hidden="true"> · {seconds}s</span>}
      </small>
    </div>
  );
}
