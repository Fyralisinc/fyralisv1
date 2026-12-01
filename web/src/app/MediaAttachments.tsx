import { useEffect, useRef, useState } from "react";
import { useGoalDraft, usePrivateDraftScope } from "./GoalDrafts";
import { mediaDraft } from "./mediaDrafts";
import type { MediaAttachment } from "../api/media";

export function useMediaAttachments<T extends Record<string, unknown>>(
  key: string,
  form: T,
  restore: (form: T) => void,
) {
  const scope = usePrivateDraftScope();
  const [files, setFiles] = useGoalDraft<MediaAttachment[]>(
    `media:${key}`,
    [],
    (v) => !!v.length,
  );
  const [recovered, setRecovered] = useState(false);
  const [recoveryIssue, setRecoveryIssue] = useState("");
  const changed = useRef(false);
  const formRef = useRef(form);
  formRef.current = form;
  const restoreRef = useRef(restore);
  restoreRef.current = restore;
  const initialForm = useRef(form);
  useEffect(() => {
    let active = true;
    if (!scope) {
      setRecovered(true);
      return;
    }
    mediaDraft(scope, key)
      .then((value) => {
        if (!active || changed.current || !value?.files?.length) return;
        if (
          value.files.length > 4 ||
          value.files.some(
            (f) =>
              !(f.blob instanceof Blob) ||
              f.blob.size > 12000000 ||
              typeof f.id !== "string" ||
              typeof f.name !== "string",
          )
        )
          return;
        setFiles(value.files);
        if (
          Object.entries(initialForm.current).every(
            ([key, value]) =>
              key === "command" || formRef.current[key] === value,
          ) &&
          value.form &&
          Object.keys(formRef.current).every(
            (k) => typeof value.form[k] === typeof formRef.current[k],
          )
        )
          restoreRef.current(value.form as T);
      })
      .catch(() => {
        if (active)
          setRecoveryIssue(
            "Reload recovery is unavailable. Keep this page open until your files are saved.",
          );
      })
      .finally(() => {
        if (active) setRecovered(true);
      });
    return () => {
      active = false;
    };
    // Scope is fixed for this authenticated component lifetime.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, key]);
  const formKey = JSON.stringify(form);
  useEffect(() => {
    if (scope && recovered && files.length)
      void mediaDraft(scope, key, { files, form: formRef.current }).catch(() =>
        setRecoveryIssue(
          "Reload recovery is unavailable. Keep this page open until your files are saved.",
        ),
      );
  }, [scope, key, recovered, files, formKey]);
  function update(next: MediaAttachment[]) {
    changed.current = true;
    setFiles(next);
    if (scope)
      void mediaDraft(
        scope,
        key,
        next.length ? { files: next, form: formRef.current } : null,
      ).catch(() =>
        setRecoveryIssue(
          "Reload recovery is unavailable. Keep this page open until your files are saved.",
        ),
      );
  }
  const [recording, setRecording] = useState(false);
  return {
    files,
    update,
    recording,
    setRecording,
    ready: recovered,
    recoveryIssue: files.length ? recoveryIssue : "",
  };
}

function Preview({ file }: { file: MediaAttachment }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!URL.createObjectURL) return;
    const next = URL.createObjectURL(file.blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file.blob]);
  return file.blob.type.startsWith("audio/") && url ? (
    <audio controls src={url} aria-label={`Play ${file.name}`} />
  ) : null;
}

export function MediaAttachments({
  files,
  onChange,
  disabled,
  recoveryIssue,
  onRecordingChange,
}: {
  files: MediaAttachment[];
  onChange: (files: MediaAttachment[]) => void;
  disabled: boolean;
  recoveryIssue?: string;
  onRecordingChange?: (active: boolean) => void;
}) {
  const [recording, setRecording] = useState(false);
  const [requesting, setRequesting] = useState(false);
  const [issue, setIssue] = useState("");
  const [removed, setRemoved] = useState<MediaAttachment | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const active = useRef(true);
  const stop = () => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  };
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      onRecordingChange?.(false);
      if (timer.current) clearTimeout(timer.current);
      stop();
      stream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);
  function add(next: MediaAttachment[]) {
    if (
      files.length + next.length > 4 ||
      next.some((f) => f.blob.size > 12000000)
    ) {
      setIssue("Add up to four files, each no larger than 12 MB.");
      return;
    }
    setIssue("");
    onChange([...files, ...next]);
  }
  async function record() {
    setIssue("");
    if (!navigator.mediaDevices?.getUserMedia || !globalThis.MediaRecorder) {
      setIssue(
        "Recording is unavailable here. Upload a voice note or type your answer.",
      );
      return;
    }
    setRequesting(true);
    onRecordingChange?.(true);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });
      if (!active.current) {
        stream.current.getTracks().forEach((t) => t.stop());
        return;
      }
      const mime = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((type) => MediaRecorder.isTypeSupported(type));
      if (!mime) {
        stream.current.getTracks().forEach((t) => t.stop());
        setIssue(
          "This recording format is unsupported. Upload a voice note or type instead.",
        );
        return;
      }
      const current = new MediaRecorder(stream.current, { mimeType: mime });
      recorder.current = current;
      const parts: Blob[] = [];
      let length = 0;
      current.ondataavailable = (event) => {
        length += event.data.size;
        if (length <= 12000000) parts.push(event.data);
        else stop();
      };
      current.onstop = () => {
        stream.current?.getTracks().forEach((t) => t.stop());
        if (timer.current) clearTimeout(timer.current);
        if (!active.current) return;
        setRecording(false);
        onRecordingChange?.(false);
        if (length > 12000000) {
          setIssue(
            "This recording is too large. Record a shorter note; your other files remain here.",
          );
          return;
        }
        const blob = new Blob(parts, { type: mime.split(";")[0] });
        if (blob.size)
          add([{ id: crypto.randomUUID(), name: "Voice note", blob }]);
      };
      current.start(1000);
      setRecording(true);
      onRecordingChange?.(true);
      timer.current = setTimeout(stop, 179000);
    } catch {
      stream.current?.getTracks().forEach((t) => t.stop());
      setIssue(
        "Microphone access was unavailable. Upload a voice note or type your answer.",
      );
    } finally {
      setRequesting(false);
      if (recorder.current?.state !== "recording") onRecordingChange?.(false);
    }
  }
  return (
    <fieldset disabled={disabled} className="media-attachments">
      <legend>Voice notes, photos and PDFs</legend>
      <label>
        Add files
        <input
          type="file"
          multiple
          accept="audio/*,image/jpeg,image/png,image/webp,application/pdf"
          disabled={disabled || recording || files.length >= 4}
          onChange={(e) => {
            add(
              Array.from(e.currentTarget.files ?? []).map((file) => ({
                id: crypto.randomUUID(),
                name: file.name,
                blob: file,
              })),
            );
            e.currentTarget.value = "";
          }}
        />
      </label>
      <button
        type="button"
        disabled={disabled || requesting || (!recording && files.length >= 4)}
        onClick={() => (recording ? stop() : void record())}
      >
        {requesting
          ? "Opening microphone…"
          : recording
            ? "Stop recording"
            : "Record voice note"}
      </button>
      {recording && (
        <p role="status">Recording… Stops automatically after three minutes.</p>
      )}
      {files.map((file) => (
        <div key={file.id}>
          <span>{file.name}</span>
          <Preview file={file} />
          <button
            type="button"
            disabled={disabled || recording}
            onClick={() => {
              setRemoved(file);
              onChange(files.filter((f) => f.id !== file.id));
            }}
          >
            Remove {file.name}
          </button>
        </div>
      ))}
      {removed && files.length < 4 && (
        <button
          type="button"
          onClick={() => {
            add([removed]);
            setRemoved(null);
          }}
        >
          Restore removed file
        </button>
      )}
      {(issue || recoveryIssue) && <p role="alert">{issue || recoveryIssue}</p>}
      <p>
        Up to four files, 12 MB each; voice notes up to three minutes. Optional
        text can explain what to look for.
      </p>
    </fieldset>
  );
}
