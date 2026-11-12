import { useEffect, useState } from "react";
import { request, requestBlob, currentSessionVersion } from "../api/client";
import { mediaStatus, type MediaStatus } from "../api/media";
import { z } from "zod";
import { QuestionReply, type Question } from "./QuestionReply";
import { HumanReportComposer } from "./HumanReportComposer";

export function MediaOriginal({
  locator,
  label = "Open original",
}: {
  locator: string;
  label?: string;
}) {
  const path = locator.startsWith("fyralis://media/")
    ? "/media/" + locator.slice("fyralis://media/".length).split("#")[0]
    : locator;
  const [original, setOriginal] = useState<{
    url: string;
    mime: string;
  } | null>(null);
  const [issue, setIssue] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(
    () => () => {
      if (original) URL.revokeObjectURL(original.url);
    },
    [original],
  );
  useEffect(() => {
    setOriginal(null);
    setIssue("");
  }, [locator]);
  async function open() {
    const epoch = currentSessionVersion();
    setBusy(true);
    setIssue("");
    try {
      const blob = await requestBlob(path);
      if (epoch !== currentSessionVersion()) return;
      setOriginal({ url: URL.createObjectURL(blob), mime: blob.type });
    } catch {
      setIssue("The original is unavailable. Check your access and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="media-original">
      {!original && (
        <button type="button" onClick={() => void open()} disabled={busy}>
          {busy ? "Opening original…" : label}
        </button>
      )}
      {issue && <p role="alert">{issue}</p>}
      {original && (
        <>
          {original.mime.startsWith("audio/") ? (
            <audio
              controls
              src={original.url}
              aria-label="Original recording"
            />
          ) : original.mime.startsWith("image/") ? (
            <img src={original.url} alt="Original submitted image" />
          ) : (
            <a
              href={
                original.url +
                (locator.includes("#") ? "#" + locator.split("#")[1] : "")
              }
              target="_blank"
              rel="noreferrer"
            >
              Read original PDF
            </a>
          )}
          <button type="button" onClick={() => setOriginal(null)}>
            Close original
          </button>
        </>
      )}
    </div>
  );
}

export function SavedMediaContributions() {
  const [correction, setCorrection] = useState<{
    item: MediaStatus;
    question?: Question;
  } | null>(null);
  const [items, setItems] = useState<MediaStatus[]>([]);
  const [issue, setIssue] = useState("");
  async function load() {
    try {
      const value = z
        .object({ items: z.array(mediaStatus) })
        .strict()
        .parse(await request("/media/contributions"));
      setItems(value.items);
      setIssue("");
    } catch {
      setIssue(
        "Saved files are unavailable. Retry without sending them again.",
      );
    }
  }
  return (
    <details>
      <summary>Saved voice notes and files</summary>
      <button type="button" onClick={() => void load()}>
        Refresh saved files
      </button>
      {issue && <p role="alert">{issue}</p>}
      {items.map((item) => (
        <article key={item.submission_id}>
          <p>
            {item.understanding_state === "complete"
              ? "Reviewed"
              : item.state === "blocked"
                ? "Needs attention"
                : item.state === "published"
                  ? "Read; waiting for understanding review"
                  : "Saved; waiting to be read"}
          </p>
          {item.caption && <p>{item.caption}</p>}
          {item.issue && <p>{item.issue}</p>}
          <button
            type="button"
            onClick={async () => {
              try {
                const question = item.question_id
                  ? await request<Question>(
                      `/human-questions/${encodeURIComponent(item.question_id)}`,
                    )
                  : undefined;
                setCorrection({ item, question });
              } catch {
                setIssue(
                  "The original question is unavailable. Your saved contribution remains unchanged.",
                );
              }
            }}
          >
            Correct this contribution
          </button>
          {item.uploads.map((upload) => (
            <MediaOriginal
              key={upload.upload_id}
              locator={upload.original_url}
              label={`Open original ${upload.kind}`}
            />
          ))}
        </article>
      ))}
      {correction?.question ? (
        <QuestionReply
          key={correction.item.submission_id}
          item={correction.question}
          refresh={() => void load()}
          initialMediaCorrection={correction.item.submission_id}
        />
      ) : (
        correction && (
          <HumanReportComposer
            key={correction.item.submission_id}
            mediaCorrection={correction.item}
          />
        )
      )}
    </details>
  );
}
