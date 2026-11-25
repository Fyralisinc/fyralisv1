import { FyralisMark } from "./ProductIcon";
import { ArtifactDownload } from "./ArtifactDownload";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import {
  fileBase64,
  workApi,
  type ArtifactRef,
  type Assignment,
  type Improvement,
  type NativeToolResult,
  type SavedWorkContext,
  type TeachingCapture,
  type ToolChoice,
  type ToolInvocation,
} from "../api/work";
import type { EvidenceSource, WorkFrame } from "../model";
import { WorkReceipt } from "./WorkReceipt";
import {
  AssignmentDecision,
  assignmentStatus,
  isAssignment,
  useAssignment,
  useAssignments,
  WorkAssignment,
} from "./WorkAssignment";
import { useGoalDraft } from "./GoalDrafts";
import {
  artifactKey,
  workArtifacts,
  workTitle,
  workCase,
} from "./workPresentation";
import "../design/work.css";

type Upload = Parameters<typeof workApi.upload>[0];
const queueSections = [
  "Needs attention",
  "In progress",
  "Waiting",
  "Completed",
  "Stopped",
] as const;

function assignmentSection(
  assignment: Assignment,
): (typeof queueSections)[number] {
  switch (assignment.status) {
    case "achieved":
      return "Completed";
    case "active":
      return "In progress";
    case "cancelled":
      return "Stopped";
    case "needs_attention":
      return "Needs attention";
    case "waiting":
      return assignment.wait_reason === "owner_choice"
        ? "Needs attention"
        : "Waiting";
    case "paused":
      return "Waiting";
  }
}

function assignmentFilterStatus(assignment: Assignment) {
  switch (assignment.status) {
    case "active":
      return assignment.phase === "handoff" ? "queued" : "running";
    case "achieved":
      return "completed";
    default:
      return assignment.status;
  }
}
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

type WorkHubWriting = {
  narration: string;
  scope: string;
  action: string;
  rationale: string;
  correction: string;
  priorDemo: string;
  chosenTool: string;
  argumentsText: string;
  evaluationId: string;
  includedFiles: string[];
  recordedCommands: string[];
  captureWorkId: string;
  startingCommands: string[];
  pendingCapture?: TeachingCapture;
  pendingTool?: ToolInvocation;
  pendingToolUncertain?: boolean;
  savedDemo: string;
  teachingSaved?: string;
  toolSubmitted?: string;
  comparisonRead?: string;
  lastField?: string;
};
const emptyWriting: WorkHubWriting = {
  narration: "",
  scope: "",
  action: "",
  rationale: "",
  correction: "",
  priorDemo: "",
  chosenTool: "",
  argumentsText: "{}",
  evaluationId: "",
  includedFiles: [],
  recordedCommands: [],
  captureWorkId: "",
  startingCommands: [],
  savedDemo: "",
};
const teachingSignature = (value: WorkHubWriting) =>
  JSON.stringify([
    value.narration,
    value.scope,
    value.action,
    value.rationale,
    value.correction,
    value.priorDemo,
    value.includedFiles,
    value.recordedCommands,
    value.captureWorkId,
    value.startingCommands,
  ]);
const teachingWriting = (value: WorkHubWriting) =>
  Boolean(value.pendingCapture) ||
  (([
    value.narration,
    value.scope,
    value.action,
    value.rationale,
    value.correction,
    value.priorDemo,
  ].some((text) => text.trim()) ||
    value.includedFiles.length > 0 ||
    value.recordedCommands.length > 0) &&
    teachingSignature(value) !== value.teachingSaved);
const toolSignature = (
  value: Pick<WorkHubWriting, "chosenTool" | "argumentsText">,
) => JSON.stringify([value.chosenTool, value.argumentsText]);
const toolWriting = (value: WorkHubWriting) =>
  Boolean(value.pendingTool) ||
  (Boolean(
    value.chosenTool ||
    (value.argumentsText.trim() && value.argumentsText.trim() !== "{}"),
  ) &&
    toolSignature(value) !== value.toolSubmitted);
const comparisonWriting = (value: WorkHubWriting) =>
  Boolean(
    value.evaluationId.trim() && value.evaluationId !== value.comparisonRead,
  );
const hasWriting = (value: WorkHubWriting) =>
  teachingWriting(value) || toolWriting(value) || comparisonWriting(value);
const writingText = (value: WorkHubWriting) =>
  [
    ["What work does this apply to?", value.scope],
    ["What did you do?", value.action],
    ["Why this method?", value.rationale],
    ["Explain the example", value.narration],
    ["Earlier demonstration", value.priorDemo],
    ["What needs correcting?", value.correction],
    ["Selected example revisions", value.includedFiles.join("\n")],
    ["Recorded action references", value.recordedCommands.join("\n")],
    ["Operation", value.chosenTool],
    [
      "Arguments",
      value.argumentsText === "{}" && !value.chosenTool
        ? ""
        : value.argumentsText,
    ],
    ["Installed comparison", value.evaluationId],
  ]
    .filter(([, text]) => text)
    .map(([label, text]) => `${label}\n${text}`)
    .join("\n\n");

/** App entry over existing native work, artifact, teaching and qualification boundaries. */
export function WorkHub({
  onAsk,
  selectedWorkId,
  onSelectWork,
  onOpenGoal,
  onOpenEvidence,
  resumeWritingRequest,
  readOnly = false,
  active = true,
}: {
  onAsk?: (work?: WorkFrame) => void;
  selectedWorkId?: string;
  onSelectWork?: (id: string) => void;
  onOpenGoal?: (id: string) => void;
  onOpenEvidence?: (id: string) => void;
  resumeWritingRequest?: number;
  readOnly?: boolean;
  active?: boolean;
}) {
  const queryClient = useQueryClient();
  const assignments = useAssignments(
    Boolean(active && !readOnly && onOpenGoal && onOpenEvidence),
  );
  // The provider is above the authentication gate and is reset for a different identity.
  // Only private app-lifetime writing and exact retry references live here; no browser storage.
  const [writing, setWriting] = useGoalDraft<WorkHubWriting>(
    "work-hub-writing",
    emptyWriting,
    hasWriting,
    (value) => ({
      title: "Work · teaching, tools and comparisons",
      content: writingText(value),
      resume: "work-hub",
    }),
  );
  const {
    narration,
    scope,
    action,
    rationale,
    correction,
    priorDemo,
    chosenTool,
    argumentsText,
    evaluationId,
    pendingCapture,
    pendingTool,
    savedDemo,
  } = writing;
  const write = <K extends keyof WorkHubWriting>(
    key: K,
    value: WorkHubWriting[K],
  ) => setWriting((previous) => ({ ...previous, [key]: value }));
  const edit = (
    key:
      | "narration"
      | "scope"
      | "action"
      | "rationale"
      | "correction"
      | "priorDemo"
      | "chosenTool"
      | "argumentsText"
      | "evaluationId",
    value: string,
  ) =>
    setWriting((previous) => ({ ...previous, [key]: value, lastField: key }));
  const setNarration = (value: string) => edit("narration", value);
  const setScope = (value: string) => edit("scope", value);
  const setAction = (value: string) => edit("action", value);
  const setRationale = (value: string) => edit("rationale", value);
  const setCorrection = (value: string) => edit("correction", value);
  const setPriorDemo = (value: string) => edit("priorDemo", value);
  const setChosenTool = (value: string) => edit("chosenTool", value);
  const setArgumentsText = (value: string) => edit("argumentsText", value);
  const setEvaluationId = (value: string) => edit("evaluationId", value);
  const setPendingCapture = (value?: TeachingCapture) =>
    write("pendingCapture", value);
  const setPendingTool = (value?: ToolInvocation) =>
    write("pendingTool", value);
  const setSavedDemo = (value: string) => write("savedDemo", value);
  const includedFiles = new Set(writing.includedFiles);
  const setIncludedFiles = (
    value: Set<string> | ((current: Set<string>) => Set<string>),
  ) =>
    setWriting((previous) => ({
      ...previous,
      includedFiles: [
        ...(typeof value === "function"
          ? value(new Set(previous.includedFiles))
          : value),
      ],
    }));
  const [context, setContext] = useState<SavedWorkContext>();
  const [items, setItems] = useState<WorkFrame[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(selectedWorkId ?? "");
  const assignmentSelected = isAssignment(selected);
  const assignmentItems = assignments.isError
    ? []
    : (assignments.data?.pages.flatMap((page) => page.items) ?? []).filter(
        (item) => !filter || assignmentFilterStatus(item) === filter,
      );
  const firstCompleted = !selected
    ? assignmentItems.find((item) => item.status === "achieved")
    : undefined;
  const completedResult = useAssignment(firstCompleted?.assignment_id, false, active);
  const verifiedSummary =
    !completedResult.isError &&
    completedResult.data?.assignment.assignment_id ===
      firstCompleted?.assignment_id &&
    completedResult.data?.assignment.pursuit_id === firstCompleted?.pursuit_id &&
    completedResult.data?.assignment.status === "achieved"
      ? completedResult.data.observation?.finding
      : undefined;
  const visibleWork = items.filter(
    (item) => !item.request.goal_step || assignments.isError || !onOpenGoal,
  );
  const moreWork = Boolean(
    cursor || (filter !== "failed" && assignments.hasNextPage),
  );
  const pagesLoaded = useRef(1);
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
  const [toolResult, setToolResult] = useState<NativeToolResult>();
  const [recording, setRecording] = useState(false);
  const [stopped, setStopped] = useState(false);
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
  const recorded = useRef(new Set(writing.recordedCommands));
  const starting = useRef(new Set(writing.startingCommands));
  const rememberActions = (ids: string[]) => {
    for (const id of ids) recorded.current.add(id);
    setWriting((previous) => ({
      ...previous,
      recordedCommands: [...new Set([...previous.recordedCommands, ...ids])],
    }));
  };
  const detailRef = useRef<HTMLDivElement>(null);
  const listHeadingRef = useRef<HTMLHeadingElement>(null);
  const pickerRef = useRef<HTMLDetailsElement>(null);
  const revealSelection = useRef(Boolean(selectedWorkId));
  const captureWork = useRef(writing.captureWorkId);
  const teachingRef = useRef<HTMLDetailsElement>(null);
  const importRef = useRef<HTMLDetailsElement>(null);
  const advancedRef = useRef<HTMLDetailsElement>(null);
  const toolsRef = useRef<HTMLDetailsElement>(null);
  const comparisonRef = useRef<HTMLDetailsElement>(null);
  const writingRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!context) return;
    let target: HTMLDetailsElement | null = null;
    if (teachingWriting(writing)) {
      setStopped(true);
      if (teachingRef.current) teachingRef.current.open = true;
      if (importRef.current) importRef.current.open = true;
      target = importRef.current;
    }
    if (toolWriting(writing)) {
      if (advancedRef.current) advancedRef.current.open = true;
      if (toolsRef.current) toolsRef.current.open = true;
      target ??= toolsRef.current;
    }
    if (comparisonWriting(writing)) {
      if (advancedRef.current) advancedRef.current.open = true;
      if (comparisonRef.current) comparisonRef.current.open = true;
      target ??= comparisonRef.current;
    }
    if (resumeWritingRequest && target) {
      const section = target;
      requestAnimationFrame(() => {
        if (!section.isConnected || section.closest(".workspace-hidden"))
          return;
        const exact = writing.lastField
          ? writingRef.current?.querySelector<HTMLElement>(
              `[data-work-writing="${writing.lastField}"]:not(:disabled)`,
            )
          : undefined;
        (
          exact ??
          section.querySelector<HTMLElement>(
            "textarea:not(:disabled), input:not(:disabled)",
          )
        )?.focus();
      });
    }
    // Reveal retained writing after fresh context or an explicit recovery action, never polling.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Boolean(context), resumeWritingRequest]);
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
    if (
      !revealSelection.current ||
      (selected && !selectedWork && !assignmentSelected)
    )
      return;
    const node = selected ? detailRef.current : listHeadingRef.current;
    if (!node) return;
    const frame = requestAnimationFrame(() => {
      if (!node.isConnected || node.closest(".workspace-hidden")) return;
      revealSelection.current = false;
      if (!assignmentSelected) node.focus({ preventScroll: true });
      if (!selected || assignmentSelected) {
        if (writingRef.current) writingRef.current.scrollTop = 0;
      } else {
        node.scrollIntoView?.({ block: "start" });
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedWork, assignmentSelected, selected]);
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
    setPendingUpload(undefined);
    setToolResult(undefined);
    setImprovement(undefined);
    setComparisonSource(undefined);
    setCursor(null);
    pagesLoaded.current = 1;
    setWorkspace("");
    setNotice("");
    setBusy(false);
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
      const current = await (
        readOnly ? workApi.savedContext() : workApi.context()
      );
      let page =
        filter === "paused"
          ? { items: [], next_cursor: null }
          : await workApi.list(filter, more ? (cursor ?? undefined) : undefined);
      const latest = [...page.items];
      for (
        let index = 1;
        !more && index < pagesLoaded.current && page.next_cursor;
        index++
      ) {
        page = await workApi.list(filter, page.next_cursor);
        latest.push(...page.items);
      }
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
        !isAssignment(selection) &&
        !latest.some((item) => item.request.command_id === selection)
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
      setItems((old) => {
        const rows = more ? [...old, ...latest] : latest;
        return [...new Map(rows.map((item) => [item.request.command_id, item])).values()];
      });
      if (more) pagesLoaded.current++;
      setCursor(page.next_cursor);
      setSelectedFrame(authorizedSelection);
      clearError("work");
      setPageState("ready");
      const epoch = authorityEpoch.current;
      void workApi
        .tools()
        .then(({ tools }) => {
          if (alive.current && epoch === authorityEpoch.current)
            setTools(tools);
        })
        .catch(() => {
          if (alive.current && epoch === authorityEpoch.current) setTools([]);
        });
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
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    pagesLoaded.current = 1;
  }, [filter]);
  useEffect(() => {
    if (!active) return;
    setPageState("loading");
    void refresh();
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      ++sequence.current;
      refreshing.current = false;
      clearInterval(timer);
    };
    // Returning starts a fresh authorized read and retains the user's loaded pages.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, filter]);
  useEffect(() => {
    const id = selectedWorkId ?? "";
    if (id !== activeSelected.current) {
      revealSelection.current = true;
      setSelected(id);
      setSelectedFrame(undefined);
      setPreview(undefined);
      setFileView("outputs");
    }
  }, [selectedWorkId]);
  useEffect(() => {
    if (
      !context ||
      !selected ||
      isAssignment(selected) ||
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
        rememberActions([body.command_id]);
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
    if (!context) return;
    const epoch = authorityEpoch.current;
    const current = () => alive.current && epoch === authorityEpoch.current;
    if (!current()) return;
    setBusy(true);
    clearError("tools");
    setPendingTool(invocation);
    write("pendingToolUncertain", reconcile);
    try {
      const { result } = await workApi.invoke(invocation, reconcile);
      if (!current()) return;
      setToolResult(result);
      write("pendingToolUncertain", result.status === "uncertain");
      if (result.status !== "uncertain") setPendingTool(undefined);
      if (result.status === "completed")
        setWriting((previous) => ({
          ...previous,
          toolSubmitted: toolSignature({
            chosenTool: `${invocation.tool.tool_id}@${invocation.tool.version}`,
            argumentsText: invocation.arguments_json,
          }),
        }));
      if (recording && result.status === "completed") {
        rememberActions([result.command_id]);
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
        rememberActions(
          work.results
            .filter(
              (result) =>
                result.status === "completed" &&
                !starting.current.has(result.command_id),
            )
            .map((result) => result.command_id),
        );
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
    if (!context) return;
    const submitted = teachingSignature(writing);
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
      setWriting((previous) => ({ ...previous, teachingSaved: submitted }));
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
      role="group"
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
          If your answer needs a file, save it here and include its reference in
          your reply. Uploading does not send a reply or continue the work.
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

  if (!readOnly && assignmentSelected && onOpenGoal && onOpenEvidence) {
    return (
      <main className="work-hub work-assignment-page" ref={writingRef}>
        <div className="work-assignment-sheet">
          <button className="work-quiet work-back" onClick={() => selectWork("")}>
            <span aria-hidden="true">←</span> All work
          </button>
          <div className="work-assignment-body" ref={detailRef}>
            <WorkAssignment
              key={selected}
              id={selected}
              active={active}
              onOpenGoal={onOpenGoal}
              onOpenEvidence={onOpenEvidence}
            />
          </div>
        </div>
      </main>
    );
  }

  return (
    <main
      className={`work-hub${selectedWork ? "" : " work-overview"}`}
      ref={writingRef}
    >
      <header className="work-heading">
        <div>
          <h1 ref={listHeadingRef} tabIndex={-1}>Work</h1>
        </div>
        {onAsk && (!readOnly || selectedWork) && (
          <button className="work-primary" onClick={() => onAsk(selectedWork)}>
            {selectedWork ? "Ask about this work" : "Start an assignment"}
          </button>
        )}
      </header>
      <div className="work-layout">
        <section className="work-current" aria-label="Your work">
          <div className="work-section-heading">
            <h2>
              Your work{" "}
              <span className="work-count">
                {pageState === "loading" &&
                !items.length &&
                !assignmentItems.length
                  ? "…"
                  : visibleWork.length + assignmentItems.length}
                {moreWork ? "+" : ""}
              </span>
            </h2>
            <button
              className="work-quiet"
              disabled={busy}
              onClick={() => {
                void refresh();
                if (!readOnly && onOpenGoal && onOpenEvidence) void assignments.refetch();
              }}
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
              <option value="">All work</option>
              {[
                "queued",
                "running",
                "waiting",
                "needs_attention",
                ...(onOpenGoal ? ["paused"] : []),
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
          {assignments.isError && (
            <p role="status">
              Goal assignments unavailable.{" "}
              <button onClick={() => void assignments.refetch()}>
                Retry assignments
              </button>
            </p>
          )}
          <details
            className="work-picker"
            ref={pickerRef}
            open={!selectedWork && !assignmentSelected}
          >
            <summary className="work-switch" hidden={!selectedWork}>
              Switch work
            </summary>
            {queueSections.map((section) => {
              const group = assignmentItems.filter(
                (item) => assignmentSection(item) === section,
              );
              if (!group.length) return null;
              return (
                <section
                  className="work-queue-group"
                  aria-label={section}
                  key={section}
                >
                  <h3>{section}</h3>
                  <ul className="work-queue-assignments">
                    {group.map((assignment) => {
                      const result =
                        assignment.assignment_id === firstCompleted?.assignment_id
                          ? verifiedSummary
                          : undefined;
                      const done = assignment.status === "achieved";
                      return (
                        <li key={assignment.assignment_id} data-verified={Boolean(result)}>
                          <button
                            className="work-queue-entry"
                            onClick={() => selectWork(assignment.assignment_id)}
                          >
                            <span className="work-queue-copy">
                              <strong>{assignment.title}</strong>
                              {result || !done ? (
                                <span>{result ?? assignmentStatus(assignment)}</span>
                              ) : null}
                            </span>
                            <span className="work-queue-action">
                              {done ? "View result" : "Open assignment"}{" "}
                              <span aria-hidden="true">→</span>
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
            {assignments.hasNextPage && filter !== "failed" && (
              <button
                disabled={assignments.isFetching}
                onClick={() => void assignments.fetchNextPage()}
              >
                More assignments
              </button>
            )}
            <ul className="work-list">
              {visibleWork
                .map((work, index) => (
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
                      </span>
                      <span className="work-status" data-status={work.status}>
                        {" "}
                        · {work.status.replaceAll("_", " ")}
                      </span>
                    </button>
                    <span
                      id={`work-case-${index}`}
                      className="work-case work-list-case"
                    >
                      {workCase(work)}
                    </span>
                  </li>
                ))}
            </ul>
            {!visibleWork.length &&
              !assignmentItems.length &&
              !moreWork &&
              (readOnly || !onOpenGoal || assignments.isSuccess) &&
              pageState === "ready" && (
                <div className="work-empty">
                  <span className="work-empty-mark" aria-hidden="true">
                    <FyralisMark size={24} />
                  </span>
                  <h3>
                    {filter
                      ? "No work with this status"
                      : readOnly
                        ? "No saved work yet"
                        : "Start with an outcome"}
                  </h3>
                  <p>
                    {filter
                      ? "Choose another status to see more of your work."
                      : readOnly
                        ? "Saved work you can access will appear here."
                        : "Ask Fyralis to prepare a handoff, reconcile a report, or gather release evidence. Your work will appear here."}
                  </p>
                  {!readOnly && onAsk && !filter && (
                    <button onClick={() => onAsk()}>
                      Ask Fyralis to start work{" "}
                      <span aria-hidden="true">↗</span>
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
                readOnly={readOnly}
                decisionAction={
                  !readOnly && selectedWork.wait?.native_decision_id &&
                  onOpenGoal && (
                    <AssignmentDecision
                      id={selectedWork.wait.native_decision_id}
                    />
                  )
                }
                onControl={() => {
                  if (alive.current)
                    void queryClient.invalidateQueries({
                      queryKey: ["work-attention"],
                    });
                }}
                inputControls={
                  !readOnly && context ? (
                    <details className="work-reply-files">
                      <summary>Add a file if needed</summary>
                      {renderUpload(true)}
                    </details>
                  ) : undefined
                }
              />
            </div>
          )}
        </section>

        {!readOnly && context && workspace && (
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
                      <ArtifactDownload file={ref}>Download</ArtifactDownload>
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

      {!readOnly && <div className="work-learning">
        {context?.provider_object_id && (
          <details
            className="work-teaching"
            ref={teachingRef}
            aria-label="Teach Fyralis"
            open={recording || stopped || undefined}
          >
            <summary>Teach Fyralis or import a walkthrough</summary>
            <h2>Teach Fyralis</h2>
            <p>
              Ask for the result you need. Fyralis proposes an approach; add
              your team's nuances, try it, then decide whether to use the method
              next time.
            </p>
            {onAsk && (
              <button
                className="button-primary"
                onClick={() => onAsk(selectedWork)}
              >
                Describe the work
              </button>
            )}
            {errors.teaching && <p role="alert">{errors.teaching}</p>}
            {notice && noticeScope === "teaching" && (
              <p role="status">{notice}</p>
            )}
            <details
              open={!onAsk}
              className="work-legacy-import"
              ref={importRef}
            >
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
                    setWriting((previous) => ({
                      ...previous,
                      recordedCommands: [],
                      includedFiles: [],
                      captureWorkId: selected,
                      startingCommands: [...starting.current],
                      savedDemo: "",
                    }));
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
                    const provider = context.provider_object_id;
                    if (provider === null) return;
                    if (
                      !teachingArtifacts.length ||
                      teachingArtifacts.length !== includedFiles.size ||
                      teachingArtifacts.length > 12
                    ) {
                      fail(
                        new Error(
                          "Choose one to twelve currently available artifacts for this demonstrated step.",
                        ),
                        "teaching",
                      );
                      return;
                    }
                    void saveCapture(
                      pendingCapture ?? {
                        command_id: crypto.randomUUID(),
                        provider_object_id: provider,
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
                        data-work-writing="scope"
                        required
                        maxLength={2000}
                        value={scope}
                        onChange={(e) => setScope(e.target.value)}
                      />
                    </label>
                    <label>
                      What did you do?
                      <textarea
                        data-work-writing="action"
                        required
                        maxLength={2000}
                        value={action}
                        onChange={(e) => setAction(e.target.value)}
                      />
                    </label>
                    <label>
                      Why this method?
                      <textarea
                        data-work-writing="rationale"
                        required
                        maxLength={2000}
                        value={rationale}
                        onChange={(e) => setRationale(e.target.value)}
                      />
                    </label>
                    <label>
                      Explain the example
                      <textarea
                        data-work-writing="narration"
                        required
                        maxLength={8000}
                        value={narration}
                        onChange={(e) => setNarration(e.target.value)}
                      />
                    </label>
                    <label>
                      Earlier demonstration to correct (optional)
                      <input
                        data-work-writing="priorDemo"
                        value={priorDemo}
                        onChange={(e) => setPriorDemo(e.target.value)}
                      />
                    </label>
                    {priorDemo && (
                      <label>
                        What needs correcting?
                        <textarea
                          data-work-writing="correction"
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
                  {teachingArtifacts.length !== includedFiles.size && (
                    <p role="status">
                      Some saved example revisions are unavailable in the
                      current workspace. Review your selected files before
                      saving.
                    </p>
                  )}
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

        <details className="work-advanced" ref={advancedRef}>
          <summary>Advanced tools & comparisons</summary>
          {context && context.improvement_available !== false && (
            <details
              className="work-improvement"
              ref={comparisonRef}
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
                  const submitted = evaluationId;
                  setBusy(true);
                  setComparisonSource(undefined);
                  setImprovement(undefined);
                  clearError("comparison");
                  void workApi
                    .improvement(evaluationId)
                    .then((result) => {
                      if (alive.current && epoch === authorityEpoch.current) {
                        setImprovement(result);
                        setWriting((previous) => ({
                          ...previous,
                          comparisonRead: submitted,
                        }));
                      }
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
                    data-work-writing="evaluationId"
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
          <details className="work-tools" ref={toolsRef}>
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
                  if (
                    !value ||
                    typeof value !== "object" ||
                    Array.isArray(value)
                  )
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
                  data-work-writing="chosenTool"
                  required
                  value={chosenTool}
                  disabled={!context || busy || !!pendingTool}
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
                  data-work-writing="argumentsText"
                  required
                  value={argumentsText}
                  disabled={!context || busy || !!pendingTool}
                  onChange={(e) => setArgumentsText(e.target.value)}
                />
              </label>
              <button
                disabled={!context || busy || !chosenTool || !!pendingTool}
              >
                Run permitted operation
              </button>
            </form>
            {pendingTool && (
              <button
                disabled={!context || busy}
                onClick={() =>
                  void invoke(pendingTool, writing.pendingToolUncertain)
                }
              >
                {writing.pendingToolUncertain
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
        </details>
      </div>}
    </main>
  );
}
