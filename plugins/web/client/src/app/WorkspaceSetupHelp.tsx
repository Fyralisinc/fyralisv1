import { useState } from "react";

// A human handoff only: copying a request neither changes access nor starts Learning/work.
export function WorkspaceSetupHelp({
  need,
}: {
  need: "assessment" | "capabilities";
}) {
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const request =
    need === "assessment"
      ? "Please enable assessment updates for my Fyralis workspace, or let me know who can help. I need to refresh the saved goal assessment."
      : "Please help connect our company context and prepare the available delivery capabilities in Fyralis, or let me know who can help. I cannot create a delivery request yet.";
  return (
    <div className="workspace-setup-help">
      <p>
        {need === "assessment"
          ? "Assessment updates aren’t enabled here."
          : "No delivery capabilities are available yet."}{" "}
        Ask the person who gave you access to help with setup.
      </p>
      <button
        type="button"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(request);
            setCopied(true);
            setCopyFailed(false);
          } catch {
            setCopyFailed(true);
          }
        }}
      >
        Copy setup request
      </button>
      {copied && (
        <p role="status">
          Request copied. Share it with your workspace contact.
        </p>
      )}
      {copyFailed && (
        <label>
          Copy this request
          <textarea readOnly value={request} />
        </label>
      )}
    </div>
  );
}
