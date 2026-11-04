import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import {
  artifactDownload,
  fileBase64,
  workApi,
  type ArtifactRef,
  type Improvement,
  type NativeToolResult,
  type TeachingCapture,
  type ToolChoice,
  type ToolInvocation,
  type WorkContext,
} from "../api/work";
import type { EvidenceSource, WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";
import {
  artifactKey,
  workArtifacts,
  workTitle,
  workCase,
} from "./workPresentation";
import "../design/work.css";

type Upload = Parameters<typeof workApi.upload>[0];
const denied = (error: unknown) =>
  error instanceof ApiError && [401, 403, 404].includes(error.status);
const message = (error: unknown) =>
  error instanceof Error ? error.message : "The result could not be confirmed.";
type ErrorScope =
  "work" | "files" | "upload" | "tools" | "teaching" | "comparison";
function workFileReferences(
  work?: Pick<WorkFrame, "results" | "invalidated_commands">,
): ArtifactRef[] {
  const refs = workArtifacts(work);
  return [...refs.outputs, ...refs.sources, ...refs.referenced];
}

/** App entry over existing native work, artifact, teaching and qualification boundaries. */
export function WorkHub({
  onAsk,
  selectedWorkId,
  onSelectWork,
}: {
  onAsk?: (work?: WorkFrame) => void;
  selectedWorkId?: string;
  onSelectWork?: (id: string) => void;
}) {
  const [context, setContext] = useState<WorkContext>();
  const [items, setItems] = useState<WorkFrame[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(selectedWorkId ?? "");
  const [pageState, setPageState] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [fileView, setFileView] = useState<
    "outputs" | "sources" | "referenced" | "all"
  >("outputs");
  const [selectedFrame, setSelectedFrame] = useState<WorkFrame>();
  const [tools, setTools] = useState<ToolChoice[]>([]);
  const [workspace, setWorkspace] = useState("");
  const [uploads, setUploads] = useState<ArtifactRef[]>([]);
  const [indexed, setIndexed] = useState<ArtifactRef[]>([]);
  const [fileCursor, setFileCursor] = useState<number | null>(null);
  const [filesBusy, setFilesBusy] = useState(false);
  const [preview, setPreview] = useState<{
    ref: ArtifactRef;
    text: string;
    next: number | null;
  }>();
  const [errors, setErrors] = useState<Partial<Record<ErrorScope, string>>>({});
  const clearError = (scope: ErrorScope) =>
    setErrors((old) => ({ ...old, [scope]: "" }));
  const [noticeScope, setNoticeScope] = useState<ErrorScope>("files");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingUpload, setPendingUpload] = useState<Upload>();
  const [chosenTool, setChosenTool] = useState("");
  const [argumentsText, setArgumentsText] = useState("{}");
  const [pendingTool, setPendingTool] = useState<ToolInvocation>();
  const [toolResult, setToolResult] = useState<NativeToolResult>();
  const [recording, setRecording] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [narration, setNarration] = useState("");
  const [scope, setScope] = useState("");
  const [action, setAction] = useState("");
  const [rationale, setRationale] = useState("");
  const [correction, setCorrection] = useState("");
  const [priorDemo, setPriorDemo] = useState("");
  const [savedDemo, setSavedDemo] = useState("");
  const [pendingCapture, setPendingCapture] = useState<TeachingCapture>();
  const [includedFiles, setIncludedFiles] = useState(new Set<string>());
  const [evaluationId, setEvaluationId] = useState("");
  const [improvement, setImprovement] = useState<Improvement>();
  const [comparisonSource, setComparisonSource] = useState<EvidenceSource>();
  const alive = useRef(true);
  const sequence = useRef(0);
  const refreshing = useRef(false);
  const fileSequence = useRef(0);
  const activeWorkspace = useRef("");
  activeWorkspace.current = workspace;
  const activeSelected = useRef("");
  activeSelected.current = selected;
  const authorityEpoch = useRef(0);
  const contextActor = useRef<string | undefined>(undefined);
  const recorded = useRef(new Set<string>());
  const starting = useRef(new Set<string>());
  const detailRef = useRef<HTMLDivElement>(null);
  const pickerRef = useRef<HTMLDetailsElement>(null);
  const revealSelection = useRef(Boolean(selectedWorkId));
  const captureWork = useRef("");
  const selectedWork =
    (selectedFrame?.request.command_id === selected
      ? selectedFrame
      : undefined) ??
    items.find((item) => item.request.command_id === selected);
  const artifacts = [
    ...new Map(
      [
        ...indexed,
        ...uploads,
        ...workFileReferences(selectedWork),
        ...workFileReferences(
          toolResult
            ? { results: [toolResult], invalidated_commands: [] }
            : undefined,
        ),
      ]
        .filter((ref) => ref.resource_id === workspace)
        .map((ref) => [artifactKey(ref), ref]),
    ).values(),
  ];
  const selectedFiles = workArtifacts(selectedWork);
  const displayedFiles =
    selectedWork && fileView !== "all"
      ? (fileView === "outputs"
          ? selectedFiles.outputs
          : fileView === "sources"
            ? selectedFiles.sources
            : selectedFiles.referenced
        ).filter((ref) => ref.resource_id === workspace)
      : artifacts;
  const selectWork = (id: string) => {
    revealSelection.current = true;
    if (pickerRef.current) pickerRef.current.open = false;
    setSelected(id);
    setSelectedFrame(undefined);
    setPreview(undefined);
    setFileView("outputs");
    onSelectWork?.(id);
  };
  useEffect(() => {
    if (!revealSelection.current || !selectedWork || !detailRef.current) return;
    const node = detailRef.current;
    const frame = requestAnimationFrame(() => {
      if (!node.isConnected || node.closest(".workspace-hidden")) return;
      revealSelection.current = false;
      node.focus({ preventScroll: true });
      node.scrollIntoView?.({ block: "start" });
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedWork]);
  const teachingArtifacts = artifacts.filter((ref) =>
    includedFiles.has(artifactKey(ref)),
  );

  const clearPrivate = () => {
    ++authorityEpoch.current;
    ++sequence.current;
    refreshing.current = false;
    ++fileSequence.current;
    contextActor.current = undefined;
    setContext(undefined);
    setItems([]);
    setTools([]);
    setUploads([]);
    setIndexed([]);
    setFileCursor(null);
    setFilesBusy(false);
    setPreview(undefined);
    setSelected("");
    onSelectWork?.("");
    setErrors({});
    setPageState("error");
    setSelectedFrame(undefined);
    setRecording(false);
    setStopped(false);
    setNarration("");
    setScope("");
    setAction("");
    setRationale("");
    setCorrection("");
    setPriorDemo("");
    setSavedDemo("");
    setPendingCapture(undefined);
    setPendingUpload(undefined);
    setPendingTool(undefined);
    setToolResult(undefined);
    setImprovement(undefined);
    setComparisonSource(undefined);
    setIncludedFiles(new Set());
    setCursor(null);
    setWorkspace("");
    setArgumentsText("{}");
    setChosenTool("");
    setEvaluationId("");
    setNotice("");
    setBusy(false);
    recorded.current.clear();
  };
  const loadFiles = async (more = false, resource = workspace) => {
    if (!resource) return;
    clearError("files");
    const token = ++fileSequence.current;
    const epoch = authorityEpoch.current;
    const current = () =>
      alive.current &&
      token === fileSequence.current &&
      epoch === authorityEpoch.current &&
      activeWorkspace.current === resource;
    setFilesBusy(true);
    try {
      const page = await workApi.index(resource, more ? (fileCursor ?? 0) : 0);
      if (!current()) return;
      setIndexed((old) =>
        more
          ? [
              ...new Map(
                [...old, ...page.index.artifacts].map((ref) => [
                  artifactKey(ref),
                  ref,
                ]),
              ).values(),
            ]
          : page.index.artifacts,
      );
      setFileCursor(page.index.next_offset);
    } catch (problem) {
      if (current()) fail(problem, "files");
    } finally {
      if (current()) setFilesBusy(false);
    }
  };
  const fail = (problem: unknown, scope: ErrorScope = "work") => {
    if (!alive.current) return;
    if (denied(problem)) {
      clearPrivate();
      setErrors({ work: message(problem) });
      return;
    }
    setErrors((old) => ({ ...old, [scope]: message(problem) }));
  };
  const refresh = async (more = false) => {
    if (refreshing.current) return;
    const token = ++sequence.current;
    refreshing.current = true;
    try {
      const current = await workApi.context();
      const [page, available] = await Promise.all([
        workApi.list(filter, more ? (cursor ?? undefined) : undefined),
        workApi.tools(),
      ]);
      if (!alive.current || token !== sequence.current) return;
      const changedActor = Boolean(
        contextActor.current &&
        current.actor_object_id !== contextActor.current,
      );
      if (changedActor) clearPrivate();
      const selection = changedActor ? "" : activeSelected.current;
      let authorizedSelection: WorkFrame | undefined;
      if (
        selection &&
        !page.items.some((item) => item.request.command_id === selection)
      ) {
        authorizedSelection = (await api.readWork(selection)).work;
        if (
          !alive.current ||
          token !== sequence.current ||
          selection !== activeSelected.current
        )
          return;
      }
      contextActor.current = current.actor_object_id;
      setContext(current);
      setWorkspace((value) =>
        current.workspace_ids.includes(value)
          ? value
          : (current.workspace_ids[0] ?? ""),
      );
      setItems((old) =>
        more
          ? [
              ...new Map(
                [...old, ...page.items].map((item) => [
                  item.request.command_id,
                  item,
                ]),
              ).values(),
            ]
          : page.items,
      );
      setCursor(page.next_cursor);
      setSelectedFrame(authorizedSelection);
      setTools(available.tools);
      clearError("work");
      setPageState("ready");
    } catch (problem) {
      if (token === sequence.current) {
        setPageState("error");
        fail(problem);
      }
    } finally {
      if (token === sequence.current) refreshing.current = false;
    }
  };
  useEffect(() => {
    alive.current = true;
    setPageState("loading");
    void refresh();
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      alive.current = false;
      ++sequence.current;
      refreshing.current = false;
      clearInterval(timer);
    };
    // Changing filters starts a new authorized page; mutations never poll/retry automatically.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);
  useEffect(() => {
    if (selectedWorkId !== undefined && selectedWorkId !== selected) {
      revealSelection.current = true;
      setSelected(selectedWorkId);
      setSelectedFrame(undefined);
      setPreview(undefined);
      setFileView("outputs");
    }
  }, [selectedWorkId, selected]);
  useEffect(() => {
    if (
      !context ||
      !selected ||
      items.some((item) => item.request.command_id === selected)
    )
      return;
    let active = true;
    const epoch = authorityEpoch.current;
    void api
      .readWork(selected)
      .then(({ work }) => {
        if (active && epoch === authorityEpoch.current) setSelectedFrame(work);
      })
      .catch((problem: unknown) => {
        if (active && epoch === authorityEpoch.current) fail(problem);
      });
    return () => {
      active = false;
    };
  }, [selected, Boolean(context)]);
  useEffect(() => {
    setIndexed([]);
    setFileCursor(null);
    setFilesBusy(false);
    setPreview(undefined);
    if (workspace) void loadFiles(false, workspace);
    return () => {
      ++fileSequence.current;
    };
    // Each selected workspace starts a fresh native authorized artifact page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspace]);

  const upload = async (body: Upload) => {
    const epoch = authorityEpoch.current;
    const current = () => alive.current && epoch === authorityEpoch.current;
    if (!current()) return;
    setBusy(true);
    clearError("upload");
    setPendingUpload(body);
    try {
      const result = await workApi.upload(body);
      if (!current()) return;
      setUploads((old) => [
        ...old.filter(
          (ref) => artifactKey(ref) !== artifactKey(result.artifact),
        ),
        result.artifact,
      ]);
      if (recording) {
        recorded.current.add(body.command_id);
        setIncludedFiles(
          (old) => new Set([...old, artifactKey(result.artifact)]),
        );
      }
      setPendingUpload(undefined);
      setNoticeScope("upload");
      setNotice("File saved with its native receipt.");
    } catch (problem) {
      if (!current()) return;
      if (
        problem instanceof ApiError &&
        [400, 409, 422].includes(problem.status)
      )
        setPendingUpload(undefined);
      fail(problem, "upload");
    } finally {
      if (current()) setBusy(false);
    }
  };
  const selectFile = async (file: File) => {
    const epoch = authorityEpoch.current;
    const resource = workspace;
    const current = () =>
      alive.current &&
      epoch === authorityEpoch.current &&
      activeWorkspace.current === resource;
    setBusy(true);
    clearError("upload");
    try {
      const [encoded, head] = await Promise.all([
        fileBase64(file),
        workApi.head(resource, file.name).catch((problem: unknown) => {
          if (
            problem instanceof ApiError &&
            problem.status === 404 &&
            problem.code === "artifact_unavailable"
          )
            return undefined;
          throw problem;
        }),
      ]);
      if (!current()) return;
      await upload({
        command_id: crypto.randomUUID(),
        resource_id: resource,
        artifact_id: file.name,
        media_type: file.type || "application/octet-stream",
        data_base64: encoded,
        ...(head
          ? { expected_revision: head.preview.ref.logical_revision }
          : {}),
      });
    } catch (problem) {
      if (current()) fail(problem, "upload");
    } finally {
      if (alive.current && epoch === authorityEpoch.current) setBusy(false);
    }
  };
  const invoke = async (invocation: ToolInvocation, reconcile = false) => {
    const epoch = authorityEpoch.current;
    const current = () => alive.current && epoch === authorityEpoch.current;
    if (!current()) return;
    setBusy(true);
    clearError("tools");
    setPendingTool(invocation);
    try {
      const { result } = await workApi.invoke(invocation, reconcile);
      if (!current()) return;
      setToolResult(result);
      if (result.status !== "uncertain") setPendingTool(undefined);
      if (recording && result.status === "completed") {
        recorded.current.add(result.command_id);
        setIncludedFiles(
          (old) =>
            new Set([
              ...old,
              ...workFileReferences({
                results: [result],
                invalidated_commands: [],
              }).map(artifactKey),
            ]),
        );
      }
      await refresh();
    } catch (problem) {
      if (!current()) return;
      if (
        problem instanceof ApiError &&
        [400, 409, 422].includes(problem.status)
      )
        setPendingTool(undefined);
      fail(problem, "tools");
    } finally {
      if (current()) setBusy(false);
    }
  };
  const showPreview = async (ref: ArtifactRef, offset = 0) => {
    clearError("files");
    const epoch = authorityEpoch.current;
    try {
      const { preview: view } = await workApi.preview(ref, offset);
      if (alive.current && epoch === authorityEpoch.current)
        setPreview({ ref, text: view.text, next: view.next_offset });
    } catch (problem) {
      if (!alive.current || epoch !== authorityEpoch.current) return;
      setPreview(undefined);
      fail(problem, "files");
    }
  };
  const stopCapture = async () => {
    const epoch = authorityEpoch.current;
    setBusy(true);
    try {
      if (captureWork.current) {
        const { work } = await api.readWork(captureWork.current);
        if (!alive.current || epoch !== authorityEpoch.current) return;
        for (const result of work.results)
          if (
            result.status === "completed" &&
            !starting.current.has(result.command_id)
          )
            recorded.current.add(result.command_id);
        if (alive.current && epoch === authorityEpoch.current)
          setIncludedFiles(
            (old) =>
              new Set([
                ...old,
                ...workFileReferences({
                  results: work.results.filter(
                    (result) => !starting.current.has(result.command_id),
                  ),
                  invalidated_commands: work.invalidated_commands,
                }).map(artifactKey),
              ]),
          );
      }
      if (recorded.current.size > 64)
        throw new Error(
          "This trace has more than 64 actions. Share a narrower demonstration.",
        );
      if (alive.current && epoch === authorityEpoch.current) {
        setRecording(false);
        setStopped(true);
      }
    } catch (problem) {
      if (!alive.current || epoch !== authorityEpoch.current) return;
      fail(problem, "teaching");
    } finally {
      if (alive.current && epoch === authorityEpoch.current) setBusy(false);
    }
  };
  const saveCapture = async (body: TeachingCapture) => {
    const epoch = authorityEpoch.current;
    const current = () => alive.current && epoch === authorityEpoch.current;
    if (!current()) return;
    setBusy(true);
    clearError("teaching");
    setPendingCapture(body);
    try {
      const result = await workApi.capture(body);
      if (!current()) return;
      setSavedDemo(result.evidence_id);
      setPendingCapture(undefined);
      setStopped(false);
      setNoticeScope("teaching");
      setNotice(
        "Demonstration saved for Learning. Its source is not execution permission.",
      );
    } catch (problem) {
      if (!current()) return;
      if (
        problem instanceof ApiError &&
        [400, 409, 422].includes(problem.status)
      )
        setPendingCapture(undefined);
      fail(problem, "teaching");
    } finally {
      if (current()) setBusy(false);
    }
  };

  const readComparisonSource = async (id: string) => {
    const epoch = authorityEpoch.current;
    const current = () => alive.current && epoch === authorityEpoch.current;
    setBusy(true);
    setComparisonSource(undefined);
    try {
      const source = await api.evidence(id);
      if (current()) setComparisonSource(source);
    } catch (problem) {
      if (current()) fail(problem, "comparison");
    } finally {
      if (current()) setBusy(false);
    }
  };

  const renderUpload = (forReply: boolean) => (
    <div
      className="work-input-files"
      aria-label={forReply ? "Files for your reply" : "Upload files"}
    >
      <div className="work-file-controls">
        {(context?.workspace_ids.length ?? 0) > 1 && (
          <label className="work-workspace">
            Workspace{" "}
            <select
              value={workspace}
              onChange={(event) => setWorkspace(event.target.value)}
            >
              {context?.workspace_ids.map((id) => (
                <option key={id}>{id}</option>
              ))}
            </select>
          </label>
        )}
        <label className="work-upload">
          <span>
            <span aria-hidden="true">＋</span> Upload original file
          </span>
          <input
            type="file"
            disabled={busy || !workspace || !!pendingUpload}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void selectFile(file);
              event.target.value = "";
            }}
          />
        </label>
      </div>
      {forReply && (
        <p className="work-upload-hint">
          Save the requested file here, then answer the question below.
          Uploading does not send a reply or continue the work.
        </p>
      )}
      {errors.upload && <p role="alert">{errors.upload}</p>}
      {notice && noticeScope === "upload" && <p role="status">{notice}</p>}
      {pendingUpload && (
        <button disabled={busy} onClick={() => void upload(pendingUpload)}>
          Retry the same file upload
        </button>
      )}
    </div>
  );

  return (
    <main className="work-hub">
      <header className="work-heading">
        <div>
          <p className="eyebrow">Company workspace</p>
          <h1>Work</h1>
          <p>
            Tell Fyralis what needs doing. Follow the plan and find the result
            here.
          </p>
        </div>
        {onAsk && (
          <button className="work-primary" onClick={() => onAsk(selectedWork)}>
            <span aria-hidden="true">✦</span> Ask Fyralis
          </button>
        )}
      </header>
      <div className="work-layout">
        <section className="work-current" aria-label="Current work">
          <div className="work-section-heading">
            <h2>
              Your work{" "}
              <span className="work-count">
                {pageState === "loading" && !items.length ? "…" : items.length}
                {cursor ? "+" : ""}
              </span>
            </h2>
            <button
              className="work-quiet"
              disabled={busy}
              onClick={() => void refresh()}
            >
              Refresh work
            </button>
          </div>
          <label className="work-filter">
            Status{" "}
            <select
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            >
              <option value="">All accessible work</option>
              {[
                "queued",
                "running",
                "waiting",
                "needs_attention",
                "completed",
                "cancelled",
                "failed",
              ].map((status) => (
                <option key={status} value={status}>
                  {status.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </label>
          {errors.work && <p role="alert">{errors.work}</p>}
          {pageState === "loading" && !items.length && (
            <p role="status" className="work-loading">
              Reading your saved work…
            </p>
          )}
          <details className="work-picker" ref={pickerRef} open={!selectedWork}>
            <summary>
              {selectedWork ? "Switch work" : "Choose work"} · {items.length}
              {cursor ? "+" : ""}
            </summary>
            <ul className="work-list">
              {items.map((work, index) => (
                <li key={work.request.command_id}>
                  <button
                    className="work-list-item"
                    aria-pressed={selected === work.request.command_id}
                    aria-label={`${workTitle(work)} · ${work.status.replaceAll("_", " ")}`}
                    aria-describedby={`work-case-${index}`}
                    onClick={() => selectWork(work.request.command_id)}
                  >
                    <span className="work-list-label">
                      <strong>{workTitle(work)}</strong>
                      <span id={`work-case-${index}`} className="work-case">
                        {workCase(work)}
                      </span>
                    </span>
                    <span className="work-status" data-status={work.status}>
                      {" "}
                      · {work.status.replaceAll("_", " ")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {!items.length && pageState === "ready" && (
              <div className="work-empty">
                <span className="work-empty-mark" aria-hidden="true">
                  ✦
                </span>
                <h3>
                  {filter
                    ? "No work with this status"
                    : "Start with an outcome"}
                </h3>
                <p>
                  {filter
                    ? "Choose another status to see more of your work."
                    : "Ask Fyralis to prepare a handoff, reconcile a report, or gather release evidence. Your work will appear here."}
                </p>
                {onAsk && !filter && (
                  <button onClick={() => onAsk()}>
                    Start a request <span aria-hidden="true">↗</span>
                  </button>
                )}
              </div>
            )}
            {cursor && (
              <button disabled={busy} onClick={() => void refresh(true)}>
                More work
              </button>
            )}
          </details>
          {selectedWork && (
            <div
              role="region"
              className="work-selected-detail"
              ref={detailRef}
              tabIndex={-1}
              aria-label="Selected work"
            >
              <WorkReceipt
                key={selectedWork.request.command_id}
                initial={selectedWork}
                inputControls={context ? renderUpload(true) : undefined}
              />
            </div>
          )}
        </section>

        {context && (
          <section className="work-files" aria-label="Work files">
            <div className="work-section-heading">
              <h2>
                Files{" "}
                <span className="work-count">
                  {displayedFiles.length}
                  {fileCursor !== null && (!selectedWork || fileView === "all")
                    ? "+"
                    : ""}
                </span>
              </h2>
              <button
                className="work-quiet"
                disabled={filesBusy || !workspace}
                onClick={() => void loadFiles()}
              >
                {filesBusy ? "Reading files…" : "Refresh files"}
              </button>
            </div>
            <p className="work-description">
              {selectedWork
                ? `Files for ${workTitle(selectedWork)}`
                : "Source material and the files Fyralis creates."}
            </p>
            {selectedWork && (
              <div
                className="work-file-tabs"
                role="group"
                aria-label="Files shown"
              >
                {(
                  [
                    ["outputs", "This work’s results"],
                    ["sources", "This work’s sources"],
                    ["all", "All workspace files"],
                  ] as const
                ).map(([value, label]) => (
                  <button
                    key={value}
                    aria-pressed={fileView === value}
                    onClick={() => {
                      setFileView(value);
                      setPreview(undefined);
                    }}
                  >
                    {label}
                  </button>
                ))}
                {selectedFiles.referenced.length > 0 && (
                  <button
                    aria-pressed={fileView === "referenced"}
                    onClick={() => {
                      setFileView("referenced");
                      setPreview(undefined);
                    }}
                  >
                    Other references
                  </button>
                )}
              </div>
            )}
            {errors.files && <p role="alert">{errors.files}</p>}
            {notice && noticeScope === "files" && <p role="status">{notice}</p>}
            {!(
              selectedWork?.status === "waiting" &&
              selectedWork.wait?.reason === "human_decision"
            ) && renderUpload(false)}
            <ul className="work-file-list">
              {displayedFiles.map((ref) => (
                <li key={artifactKey(ref)}>
                  <span className="work-file-type" aria-hidden="true">
                    {ref.artifact_id.includes(".")
                      ? ref.artifact_id
                          .split(".")
                          .pop()
                          ?.slice(0, 5)
                          .toUpperCase()
                      : "FILE"}
                  </span>
                  <div className="work-file-info">
                    <span className="work-file-name">
                      {ref.artifact_id} · revision {ref.logical_revision}
                    </span>
                    <div className="work-file-actions">
                      <button onClick={() => void showPreview(ref)}>
                        Preview
                      </button>{" "}
                      <a href={artifactDownload(ref)} download>
                        Download
                      </a>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
            {!displayedFiles.length && !filesBusy && (
              <p className="work-description">
                {selectedWork && fileView !== "all"
                  ? "No current files in this view. Choose another file view or browse the workspace."
                  : "Shared sources and finished outputs will appear here."}
              </p>
            )}
            {fileCursor !== null && (!selectedWork || fileView === "all") && (
              <button disabled={filesBusy} onClick={() => void loadFiles(true)}>
                More files
              </button>
            )}
            {preview && (
              <div className="work-file-preview">
                <h3>{preview.ref.artifact_id}</h3>
                <pre>{preview.text}</pre>
                {preview.next !== null && (
                  <button
                    onClick={() => void showPreview(preview.ref, preview.next!)}
                  >
                    Next preview page
                  </button>
                )}
                <button onClick={() => setPreview(undefined)}>
                  Close preview
                </button>
              </div>
            )}
          </section>
        )}
      </div>

      <div className="work-learning">
        {context && (
          <details
            className="work-teaching"
            aria-label="Teach Fyralis"
            open={recording || stopped || undefined}
          >
            <summary>Teach Fyralis or import a walkthrough</summary>
            <p className="eyebrow">Your company's way of working</p>
            <h2>Teach Fyralis</h2>
            <p>
              Ask for the result you need. Fyralis proposes an approach; add
              your team's nuances, try it, then decide whether to use the method
              next time.
            </p>
            {onAsk && (
              <button className="button-primary" onClick={() => onAsk()}>
                Describe the work
              </button>
            )}
            {errors.teaching && <p role="alert">{errors.teaching}</p>}
            {notice && noticeScope === "teaching" && (
              <p role="status">{notice}</p>
            )}
            <details open={!onAsk} className="work-legacy-import">
              <summary>Import an existing walkthrough (advanced)</summary>
              <p>
                Capture native work actions and explicitly shared files as
                source evidence. This does not create a reusable method by
                itself.
              </p>
              {!recording && !stopped && (
                <button
                  disabled={busy}
                  onClick={() => {
                    recorded.current.clear();
                    setIncludedFiles(new Set());
                    starting.current = new Set(
                      selectedWork?.results.map((r) => r.command_id) ?? [],
                    );
                    captureWork.current = selected;
                    setRecording(true);
                    setSavedDemo("");
                  }}
                >
                  Start teaching
                </button>
              )}
              {recording && (
                <button disabled={busy} onClick={() => void stopCapture()}>
                  Stop recording
                </button>
              )}
              {stopped && (
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (
                      !teachingArtifacts.length ||
                      teachingArtifacts.length > 12
                    ) {
                      fail(
                        new Error(
                          "Choose one to twelve artifacts for this demonstrated step.",
                        ),
                        "teaching",
                      );
                      return;
                    }
                    void saveCapture(
                      pendingCapture ?? {
                        command_id: crypto.randomUUID(),
                        provider_object_id: context.provider_object_id,
                        demonstrator_object_id: context.actor_object_id,
                        scope,
                        narration,
                        artifacts: teachingArtifacts,
                        steps: [
                          {
                            key: "demonstrated-method",
                            action,
                            rationale,
                            meaning: "observed_practice",
                            omissions: [],
                            artifact_indexes: teachingArtifacts.map(
                              (_, index) => index,
                            ),
                          },
                        ],
                        action_command_ids: [...recorded.current],
                        corrects_evidence_id: priorDemo || null,
                        correction: priorDemo ? correction : null,
                      },
                    );
                  }}
                >
                  <fieldset disabled={busy || !!pendingCapture}>
                    <legend>Shared example</legend>
                    {artifacts.map((ref) => (
                      <label key={artifactKey(ref)}>
                        <input
                          type="checkbox"
                          checked={includedFiles.has(artifactKey(ref))}
                          onChange={(event) =>
                            setIncludedFiles((old) => {
                              const next = new Set(old);
                              if (event.target.checked)
                                next.add(artifactKey(ref));
                              else next.delete(artifactKey(ref));
                              return next;
                            })
                          }
                        />
                        Include {ref.artifact_id}, revision{" "}
                        {ref.logical_revision}
                      </label>
                    ))}
                    <label>
                      What work does this apply to?
                      <input
                        required
                        maxLength={2000}
                        value={scope}
                        onChange={(e) => setScope(e.target.value)}
                      />
                    </label>
                    <label>
                      What did you do?
                      <textarea
                        required
                        maxLength={2000}
                        value={action}
                        onChange={(e) => setAction(e.target.value)}
                      />
                    </label>
                    <label>
                      Why this method?
                      <textarea
                        required
                        maxLength={2000}
                        value={rationale}
                        onChange={(e) => setRationale(e.target.value)}
                      />
                    </label>
                    <label>
                      Explain the example
                      <textarea
                        required
                        maxLength={8000}
                        value={narration}
                        onChange={(e) => setNarration(e.target.value)}
                      />
                    </label>
                    <label>
                      Earlier demonstration to correct (optional)
                      <input
                        value={priorDemo}
                        onChange={(e) => setPriorDemo(e.target.value)}
                      />
                    </label>
                    {priorDemo && (
                      <label>
                        What needs correcting?
                        <textarea
                          required
                          maxLength={4000}
                          value={correction}
                          onChange={(e) => setCorrection(e.target.value)}
                        />
                      </label>
                    )}
                  </fieldset>
                  <p>
                    {recorded.current.size} native actions and{" "}
                    {teachingArtifacts.length} shared artifacts.
                  </p>
                  <button disabled={busy}>Save demonstration</button>
                  {pendingCapture && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void saveCapture(pendingCapture)}
                    >
                      Retry the same capture
                    </button>
                  )}
                </form>
              )}
              {savedDemo && (
                <p>
                  Saved demonstration: <code>{savedDemo}</code>{" "}
                  <button
                    onClick={() => {
                      setPriorDemo(savedDemo);
                      setStopped(true);
                      setSavedDemo("");
                    }}
                  >
                    Correct this demonstration
                  </button>
                </p>
              )}
            </details>
          </details>
        )}

        {context && context.improvement_available !== false && (
          <details
            className="work-improvement"
            aria-label="Measured improvements"
          >
            <summary>Compare methods and results</summary>
            <h2>Measured improvement</h2>
            <p className="work-description">
              Open a saved comparison to see what changed and the evidence
              behind it.
            </p>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const epoch = authorityEpoch.current;
                setBusy(true);
                setComparisonSource(undefined);
                setImprovement(undefined);
                clearError("comparison");
                void workApi
                  .improvement(evaluationId)
                  .then((result) => {
                    if (alive.current && epoch === authorityEpoch.current)
                      setImprovement(result);
                  })
                  .catch((problem: unknown) => {
                    if (alive.current && epoch === authorityEpoch.current)
                      fail(problem, "comparison");
                  })
                  .finally(() => {
                    if (alive.current && epoch === authorityEpoch.current)
                      setBusy(false);
                  });
              }}
            >
              {errors.comparison && <p role="alert">{errors.comparison}</p>}
              <label>
                Installed comparison
                <input
                  required
                  value={evaluationId}
                  onChange={(e) => setEvaluationId(e.target.value)}
                />
              </label>
              <button disabled={busy}>Read comparison</button>
            </form>
            {improvement && (
              <div>
                <p>
                  {improvement.status.replaceAll("_", " ")} ·{" "}
                  {improvement.reason}
                </p>
                <pre>{improvement.metrics_json}</pre>
                <p>{improvement.limit}</p>
                <p>{improvement.sources.length} native source receipts.</p>
                <ul>
                  {improvement.sources.map((source) => (
                    <li key={source.evidence_id}>
                      <button
                        disabled={busy}
                        onClick={() =>
                          void readComparisonSource(source.evidence_id)
                        }
                      >
                        Read source {source.source_item_key}
                      </button>
                    </li>
                  ))}
                </ul>
                {comparisonSource && (
                  <section aria-label="Comparison source">
                    <p>{comparisonSource.source_locator}</p>
                    <pre>{comparisonSource.content}</pre>
                    <button onClick={() => setComparisonSource(undefined)}>
                      Close comparison source
                    </button>
                  </section>
                )}
              </div>
            )}
          </details>
        )}
        <details className="work-tools">
          <summary>Available tools and qualified functions</summary>
          {errors.tools && <p role="alert">{errors.tools}</p>}
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const tool = tools.find(
                (t) => `${t.tool.tool_id}@${t.tool.version}` === chosenTool,
              );
              if (!tool) return;
              try {
                const value: unknown = JSON.parse(argumentsText);
                if (!value || typeof value !== "object" || Array.isArray(value))
                  throw new Error("Use an argument object.");
                void invoke({
                  command_id: crypto.randomUUID(),
                  tool: tool.tool,
                  arguments_json: argumentsText,
                });
              } catch (problem) {
                fail(problem, "tools");
              }
            }}
          >
            <label>
              Operation{" "}
              <select
                required
                value={chosenTool}
                disabled={busy || !!pendingTool}
                onChange={(e) => {
                  setChosenTool(e.target.value);
                  setToolResult(undefined);
                }}
              >
                <option value="">Choose an available operation</option>
                {tools.map((tool) => (
                  <option
                    key={`${tool.tool.tool_id}@${tool.tool.version}`}
                    value={`${tool.tool.tool_id}@${tool.tool.version}`}
                  >
                    {tool.description} ({tool.tool.tool_id})
                  </option>
                ))}
              </select>
            </label>
            {chosenTool && (
              <details>
                <summary>Accepted arguments</summary>
                <pre>
                  {
                    tools.find(
                      (t) =>
                        `${t.tool.tool_id}@${t.tool.version}` === chosenTool,
                    )?.input_schema_json
                  }
                </pre>
              </details>
            )}
            <label>
              Arguments
              <textarea
                required
                value={argumentsText}
                disabled={busy || !!pendingTool}
                onChange={(e) => setArgumentsText(e.target.value)}
              />
            </label>
            <button disabled={busy || !chosenTool || !!pendingTool}>
              Run permitted operation
            </button>
          </form>
          {pendingTool && (
            <button
              disabled={busy}
              onClick={() =>
                void invoke(pendingTool, toolResult?.status === "uncertain")
              }
            >
              {toolResult?.status === "uncertain"
                ? "Reconcile the uncertain operation"
                : "Retry the same operation"}
            </button>
          )}
          {toolResult && (
            <div role="status">
              <p>{toolResult.status}</p>
              {toolResult.feedback && <p>{toolResult.feedback.message}</p>}
              {toolResult.data_json && <pre>{toolResult.data_json}</pre>}
            </div>
          )}
        </details>
      </div>
    </main>
  );
}
