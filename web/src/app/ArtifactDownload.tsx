import { useEffect, useRef, useState, type ReactNode } from "react";
import { workApi, type ArtifactRef } from "../api/work";

export function ArtifactDownload({
  file,
  children,
  load,
}: {
  file: ArtifactRef;
  children: ReactNode;
  load?: (signal: AbortSignal) => Promise<Blob>;
}) {
  const active = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => () => active.current?.abort(), []);

  async function download() {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setFailed(false);
    try {
      const blob = await (load
        ? load(controller.signal)
        : workApi.download(file, controller.signal));
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = file.artifact_id;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        className="artifact-download"
        title={file.artifact_id}
        aria-busy={busy}
        disabled={busy}
        onClick={() => void download()}
      >
        {children}
      </button>
      {failed && (
        <small role="alert">The file couldn’t be downloaded. Try again.</small>
      )}
    </>
  );
}
