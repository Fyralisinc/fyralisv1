import { FyralisMark } from "./ProductIcon";
import { ArtifactDownload } from "./ArtifactDownload";
import { useEffect, useRef, useState } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import {
  fileBase64,
  workApi,
  type ArtifactRef,
  type Assignment,
  type Improvement,
  type NativeToolResult,
  type TeachingCapture,
  type ToolInvocation,
  type SavedWorkContext,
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
import { useSession, useWaiting } from "./useProductData";
import { useGoalDraft } from "./GoalDrafts";
import {
  artifactKey,
  workArtifacts,
  workTitle,
  workCase,
} from "./workPresentation";
import {
  useUI,
  workResources,
  workResourceHref,
  type WorkResource,
} from "../state/ui";
import "../design/work.css";

type Upload = Parameters<typeof workApi.upload>[0];
const queueSections = [
  "Needs your input",
  "Needs attention",
  "In progress",
  "Waiting",
  "Completed",
  "Stopped",
] as const;

function assignmentSection(
  assignment: Assignment,
  needsYourDecision: boolean,
): (typeof queueSections)[number] {
  if (needsYourDecision) return "Needs your input";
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
      return "Waiting";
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
function ComparisonMeasurements({ raw }: { raw: string }) {
  let metrics: Record<string, unknown> = {};
  try {
    const value: unknown = JSON.parse(raw);
    if (value && typeof value === "object" && !Array.isArray(value))
      metrics = value as Record<string, unknown>;
  } catch {
    // Older producers may have recorded free text. Keep the original available.
  }
  const measures = [
    ["Correct cases", "correct"],
    ["Manual actions", "manual_actions"],
    ["Elapsed seconds", "seconds"],
  ].flatMap(([label, key]) => {
    const before = metrics[key + "_before"];
    const after = metrics[key + "_after"];
    return typeof before === "number" && typeof after === "number"
      ? [{ label, before, after }]
      : [];
  });
  if (!raw.trim() || raw.trim() === "{}") return null;
  return (
    <>
      {measures.length > 0 && (
        <table className="work-measurements">
          <caption>
            {typeof metrics.cases === "number"
              ? `Recorded across ${metrics.cases} cases`
              : "Recorded comparison"}
          </caption>
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col">Before</th>
              <th scope="col">After</th>
            </tr>
          </thead>
          <tbody>
            {measures.map((row) => (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                <td>{row.before.toLocaleString()}</td>
                <td>{row.after.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <details open={!measures.length}>
        <summary>Recorded measurements</summary>
        <pre>{raw}</pre>
      </details>
    </>
  );
}

export function WorkHub({
  onAsk,
  selectedWorkId,
  onReadingWork,
  onSelectWork,
  onOpenGoal,
  onOpenEvidence,
  resumeWritingRequest,
  onAskAssignment,
  readOnly = false,
  active = true,
}: {
  onAsk?: (work?: WorkFrame, intent?: "teaching") => void;
  selectedWorkId?: string;
  onReadingWork?: (work: WorkFrame | undefined) => void;
  onSelectWork?: (id: string) => void;
  onOpenGoal?: (id: string) => void;
  onOpenEvidence?: (id: string) => void;
  resumeWritingRequest?: number;
  onAskAssignment?: (id: string, title: string) => void;
  readOnly?: boolean;
  active?: boolean;
}) {
  const queryClient = useQueryClient();
  const requestedResource = useUI((state) => state.workResource);
  const resource = readOnly ? undefined : requestedResource;
  const openResource = useUI((state) => state.openWorkResource);
  const [selected, setSelected] = useState(selectedWorkId ?? "");
  const assignmentsEnabled = Boolean(
    active &&
    !readOnly &&
    !selected &&
    !resource &&
    onOpenGoal &&
    onOpenEvidence,
  );
  const assignments = useAssignments(assignmentsEnabled);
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
  const assignmentSelected = isAssignment(selected);
  const assignmentItems = assignments.isError
    ? []
    : (assignments.data?.pages.flatMap((page) => page.items) ?? []).filter(
        (item) => !filter || assignmentFilterStatus(item) === filter,
      );
  const session = useSession();
  const waiting = useWaiting(
    active && !readOnly && !selected && !resource ? 5000 : undefined,
  );
  const myDecisions = new Map(
    (waiting.isError ? [] : (waiting.data ?? []))
      .filter(
        (item) =>
          item.type !== "delegation" &&
          item.user_object_id === session.data?.actor_object_id,
      )
      .map((item) => [item.item_id, item]),
  );
  // The list projection names the type of wait. Only the detail binds it to an exact decision.
  const decisionAssignments =
    active &&
    !readOnly &&
    !selected &&
    !resource &&
    !session.isError &&
    session.data?.operations?.decision_commit &&
    myDecisions.size
      ? assignmentItems.filter(
          (item) =>
            (item.status === "active" || item.status === "waiting") &&
            (item.next_action === "approval" ||
              item.wait_reason === "owner_choice"),
        )
      : [];
  const decisionDetails = useQueries({
    queries: decisionAssignments.map((item) => ({
      queryKey: [
        "assignment",
        session.data?.actor_object_id,
        item.assignment_id,
      ],
      queryFn: () => workApi.assignment(item.assignment_id),
      refetchInterval: 5000,
      retry: false,
    })),
  });
  const personalAssignments = new Map(
    decisionAssignments.flatMap((item, index) => {
      const read = decisionDetails[index];
      const decision = myDecisions.get(read.data?.decision_id ?? "");
      return !read.isError &&
        read.data?.assignment.pursuit_id === item.pursuit_id &&
        read.data.assignment.version === item.version &&
        decision
        ? [[item.assignment_id, decision] as const]
        : [];
    }),
  );
  const firstCompleted =
    !selected && !resource
      ? assignmentItems.find((item) => item.status === "achieved")
      : undefined;
  const completedResult = useAssignment(
    firstCompleted?.assignment_id,
    false,
    active,
  );
  const verifiedSummary =
    !completedResult.isError &&
    completedResult.data?.assignment.assignment_id ===
      firstCompleted?.assignment_id &&
    completedResult.data?.assignment.pursuit_id ===
      firstCompleted?.pursuit_id &&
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
  const toolCatalog = useQuery({
    queryKey: [
      "work-tools",
      context?.actor_object_id,
      context?.provider_object_id,
      context?.workspace_ids,
    ],
    queryFn: () => workApi.tools(),
    enabled: Boolean(active && !readOnly && context && resource === "tools"),
    refetchInterval: active && resource === "tools" ? 5000 : false,
    retry: false,
  });
  const tools = toolCatalog.isError ? [] : (toolCatalog.data?.tools ?? []);
  const selectedTool = tools.find(
    (item) => `${item.tool.tool_id}@${item.tool.version}` === chosenTool,
  );
  const [workspace, setWorkspace] = useState("");
  const [uploads, setUploads] = useState<ArtifactRef[]>([]);
  const [indexed, setIndexed] = useState<ArtifactRef[]>([]);
  const [fileCursor, setFileCursor] = useState<number | null>(null);
  const [filesBusy, setFilesBusy] = useState(false);
  const [preview, setPreview] = useState<{
    ref: ArtifactRef;
    text: string;
    next: number | null;
    opener: HTMLButtonElement;
    focus: boolean;
  }>();
  const previewTitle = useRef<HTMLHeadingElement>(null);
  const previewRequest = useRef(0);
  const clearPreview = () => {
    ++previewRequest.current;
    setPreview(undefined);
  };
  useEffect(() => {
    const heading = previewTitle.current;
    if (preview?.focus && heading && !heading.closest(".workspace-hidden")) {
      heading.focus();
    }
  }, [preview]);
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
  const previousResource = useRef(resource);
  const revealSelection = useRef(Boolean(selectedWorkId));
  const captureWork = useRef(writing.captureWorkId);
  const importRef = useRef<HTMLDetailsElement>(null);
  const writingRef = useRef<HTMLElement>(null);
  const focusDraft = useRef(false);
  useEffect(() => {
    if (
      readOnly ||
      !context ||
      !hasWriting(writing) ||
      writingRef.current?.closest(".workspace-hidden")
    )
      return;
    if (teachingWriting(writing)) setStopped(true);
    const preferred =
      writing.lastField === "evaluationId"
        ? "comparison"
        : writing.lastField === "chosenTool" ||
            writing.lastField === "argumentsText"
          ? "tools"
          : "teaching";
    const drafts = {
      teaching: teachingWriting(writing),
      tools: toolWriting(writing),
      comparison: comparisonWriting(writing),
    };
    const target = drafts[preferred]
      ? preferred
      : drafts.teaching
        ? "teaching"
        : drafts.tools
          ? "tools"
          : "comparison";
    if (resumeWritingRequest || (!resource && !selected)) {
      focusDraft.current = Boolean(resumeWritingRequest);
      openResource(target, selected || undefined);
    }
    // Restore retained writing on fresh access or an explicitly requested recovery only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [Boolean(context), resumeWritingRequest]);
  useEffect(() => {
    if (resource === "teaching" && stopped && importRef.current)
      importRef.current.open = true;
    if (!focusDraft.current || !context || !resource) return;
    const frame = requestAnimationFrame(() => {
      const page = writingRef.current;
      if (!page || page.closest(".workspace-hidden")) return;
      const field =
        writing.lastField &&
        page.querySelector<HTMLElement>(
          `[data-work-writing="${writing.lastField}"]:not(:disabled)`,
        );
      (
        field ||
        page.querySelector<HTMLElement>("[data-work-writing]:not(:disabled)")
      )?.focus();
      focusDraft.current = false;
    });
    return () => cancelAnimationFrame(frame);
  }, [
    resource,
    stopped,
    resumeWritingRequest,
    Boolean(context),
    writing.lastField,
  ]);
  const selectedWork =
    (selectedFrame?.request.command_id === selected
      ? selectedFrame
      : undefined) ??
    items.find((item) => item.request.command_id === selected);
  useEffect(() => onReadingWork?.(selectedWork), [onReadingWork, selectedWork]);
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
    setSelected(id);
    setSelectedFrame(undefined);
    clearPreview();
    setFileView("outputs");
    onSelectWork?.(id);
  };
  useEffect(() => {
    if (previousResource.current !== resource) {
      previousResource.current = resource;
      revealSelection.current = true;
    }
    if (
      !revealSelection.current ||
      (selected && !selectedWork && !assignmentSelected)
    )
      return;
    if (focusDraft.current) {
      revealSelection.current = false;
      return;
    }
    const node = assignmentSelected
      ? detailRef.current
      : listHeadingRef.current;
    if (!node) return;
    const frame = requestAnimationFrame(() => {
      if (!node.isConnected || node.closest(".workspace-hidden")) return;
      revealSelection.current = false;
      if (!assignmentSelected) node.focus({ preventScroll: true });
      if (writingRef.current) writingRef.current.scrollTop = 0;
    });
    return () => cancelAnimationFrame(frame);
  }, [selectedWork, assignmentSelected, selected, resource]);
  const teachingArtifacts = artifacts.filter((ref) =>
    includedFiles.has(artifactKey(ref)),
  );

  const clearPrivate = () => {
    ++authorityEpoch.current;
    ++sequence.current;
    refreshing.current = false;
    ++fileSequence.current;
    contextActor.current = undefined;
    queryClient.removeQueries({ queryKey: ["work-tools"] });
    setContext(undefined);
    setItems([]);
    setUploads([]);
    setIndexed([]);
    setFileCursor(null);
    setFilesBusy(false);
    clearPreview();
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
  useEffect(() => {
    if (context && resource === "tools" && denied(toolCatalog.error))
      fail(toolCatalog.error);
    // A denied native catalogue read withdraws every resource from this Work context.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toolCatalog.error, resource, Boolean(context)]);
  const refresh = async (more = false) => {
    if (refreshing.current) return;
    const token = ++sequence.current;
    refreshing.current = true;
    try {
      const current = await (readOnly
        ? workApi.savedContext()
        : workApi.context());
      let page =
        filter === "paused"
          ? { items: [], next_cursor: null }
          : await workApi.list(
              filter,
              more ? (cursor ?? undefined) : undefined,
            );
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
      setWorkspace((value) => {
        const fileWorkspaces = current.artifact_index_workspace_ids;
        const available = fileWorkspaces?.length
          ? fileWorkspaces
          : current.workspace_ids;
        return available.includes(value) ? value : (available[0] ?? "");
      });
      setItems((old) => {
        const rows = more ? [...old, ...latest] : latest;
        return [
          ...new Map(
            rows.map((item) => [item.request.command_id, item]),
          ).values(),
        ];
      });
      if (more) pagesLoaded.current++;
      setCursor(page.next_cursor);
      setSelectedFrame(authorizedSelection);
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
      clearPreview();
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
  const canListFiles = Boolean(
    workspace &&
    (context?.artifact_index_workspace_ids?.includes(workspace) ?? true),
  );
  const needsCatalog =
    canListFiles && (resource === "files" || resource === "teaching");
  useEffect(() => {
    setIndexed([]);
    setFileCursor(null);
    setFilesBusy(false);
    clearPreview();
    if (active && workspace && needsCatalog) void loadFiles(false, workspace);
    return () => {
      ++fileSequence.current;
    };
    // Each selected workspace starts a fresh native authorized artifact page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, workspace, needsCatalog]);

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
  const showPreview = async (
    ref: ArtifactRef,
    trigger: HTMLButtonElement,
    offset = 0,
    opener = trigger,
  ) => {
    clearError("files");
    const epoch = authorityEpoch.current;
    const token = ++previewRequest.current;
    const previousFocus = document.activeElement;
    const current = () =>
      alive.current &&
      epoch === authorityEpoch.current &&
      token === previewRequest.current &&
      trigger.isConnected &&
      !trigger.closest(".workspace-hidden");
    try {
      const { preview: view } = await workApi.preview(ref, offset);
      if (current()) {
        setPreview({
          ref,
          text: view.text,
          next: view.next_offset,
          opener,
          focus: document.activeElement === previousFocus,
        });
      }
    } catch (problem) {
      if (!current()) return;
      clearPreview();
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
        {!forReply && (
          <button
            className="work-quiet"
            disabled={filesBusy || !workspace}
            onClick={() => void loadFiles()}
          >
            {filesBusy ? "Reading files…" : "Refresh files"}
          </button>
        )}
      </div>
      {forReply && (
        <p className="work-upload-hint">
          Upload the file, then include its reference in your reply.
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

  if (
    !readOnly &&
    !resource &&
    assignmentSelected &&
    onOpenGoal &&
    onOpenEvidence
  ) {
    return (
      <main className="work-hub work-assignment-page" ref={writingRef}>
        <div className="work-assignment-sheet">
          <button
            className="work-quiet work-back"
            onClick={() => selectWork("")}
          >
            <span aria-hidden="true">←</span> All work
          </button>
          <div className="work-assignment-body" ref={detailRef}>
            <WorkAssignment
              key={selected}
              id={selected}
              active={active}
              onOpenGoal={onOpenGoal}
              onOpenEvidence={onOpenEvidence}
              onAskAssignment={onAskAssignment}
            />
          </div>
        </div>
      </main>
    );
  }

  const openingWork = Boolean(selected && !selectedWork && !assignmentSelected);
  const availableResources = (
    Object.keys(workResources) as WorkResource[]
  ).filter(
    (key) =>
      (key !== "files" || canListFiles) &&
      (key !== "teaching" || Boolean(context?.provider_object_id)) &&
      (key !== "comparison" || context?.improvement_available !== false),
  );
  const resourceLink = (target: WorkResource | undefined, label: string) => (
    <a
      key={target ?? "back"}
      href={workResourceHref(target, selected || undefined)}
      aria-label={
        target && label !== "Work resources" ? workResources[target] : undefined
      }
      aria-current={target && resource === target ? "page" : undefined}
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
        openResource(target, selected || undefined);
      }}
    >
      {!target && <span aria-hidden="true">← </span>}
      {label}
      {target && label === "Work resources" && (
        <span aria-hidden="true"> →</span>
      )}
    </a>
  );
  return (
    <main
      className={`work-hub work-desk${resource ? " work-resource-page" : selected ? " work-job-page" : " work-overview"}`}
      ref={writingRef}
    >
      <header className="work-heading">
        <div>
          {resource
            ? resourceLink(
                undefined,
                selected ? "Back to assignment" : "Back to work",
              )
            : selected && (
                <button
                  className="work-back work-quiet"
                  onClick={() => selectWork("")}
                >
                  ← All work
                </button>
              )}
          <h1 ref={listHeadingRef} tabIndex={-1}>
            {resource
              ? workResources[resource]
              : selectedWork
                ? workTitle(selectedWork)
                : "Work"}
          </h1>
        </div>
        {!resource && (
          <button
            className="work-quiet"
            disabled={busy || pageState === "loading"}
            onClick={() => void refresh()}
          >
            Refresh work
          </button>
        )}
        {!resource &&
          onAsk &&
          (!readOnly || selectedWork) &&
          !openingWork &&
          (!selectedWork || !onReadingWork) && (
            <div className="work-heading-actions">
              {!selected && context?.workflow_authoring_available && (
                <button
                  className="work-quiet"
                  onClick={() => onAsk(undefined, "teaching")}
                >
                  Add workflow
                </button>
              )}
              <button
                className="work-primary"
                onClick={() => onAsk(selectedWork)}
              >
                {selectedWork ? "Ask about this work" : "Start an assignment"}
              </button>
            </div>
          )}
      </header>
      {resource && context && (
        <nav className="work-resource-nav" aria-label="Work resources">
          {availableResources.map((key) =>
            resourceLink(
              key,
              {
                files: "Files",
                teaching: "Teach",
                comparison: "Compare",
                tools: "Run a tool",
              }[key],
            ),
          )}
        </nav>
      )}
      {openingWork ? (
        errors.work ? (
          <div role="alert">
            <p>{errors.work}</p>
            <button onClick={() => void refresh()}>Retry reading work</button>
          </div>
        ) : (
          <p role="status">Opening the saved work…</p>
        )
      ) : (
        <>
          {!resource && (
            <section className="work-current" aria-label="Your work">
              {!selectedWork && (
                <label className="work-filter">
                  <select
                    aria-label="Status"
                    value={filter}
                    onChange={(event) => setFilter(event.target.value)}
                  >
                    <option value="">All statuses</option>
                    {[
                      "queued",
                      "running",
                      "waiting",
                      ...(onOpenGoal ? ["paused"] : []),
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
              )}
              {errors.work && (
                <p role="alert">
                  {errors.work}{" "}
                  <button onClick={() => void refresh()}>
                    Retry reading work
                  </button>
                </p>
              )}
              {pageState === "loading" && !items.length && (
                <p role="status" className="work-loading">
                  <FyralisMark /> Reading your saved work…
                </p>
              )}
              {!selectedWork && assignments.isError && (
                <p role="status">
                  Goal assignments unavailable.{" "}
                  <button onClick={() => void assignments.refetch()}>
                    Retry assignments
                  </button>
                </p>
              )}
              {!selectedWork && (
                <div className="work-picker">
                  {queueSections.map((section) => {
                    const group = assignmentItems.filter(
                      (item) =>
                        assignmentSection(
                          item,
                          personalAssignments.has(item.assignment_id),
                        ) === section,
                    );
                    const jobs = visibleWork.filter((work) => {
                      if (
                        work.status === "waiting" &&
                        work.wait?.reason === "human_decision"
                      ) {
                        const decision = work.wait.native_decision_id;
                        const actionable =
                          !decision ||
                          (!session.isError &&
                            session.data?.operations?.decision_commit &&
                            myDecisions.has(decision));
                        return (
                          section ===
                          (actionable ? "Needs your input" : "Waiting")
                        );
                      }
                      if (work.status === "needs_attention")
                        return section === "Needs attention";
                      if (work.status === "completed")
                        return section === "Completed";
                      if (
                        work.status === "cancelled" ||
                        work.status === "failed"
                      )
                        return section === "Stopped";
                      if (work.status === "waiting")
                        return section === "Waiting";
                      return section === "In progress";
                    });
                    if (!group.length && !jobs.length) return null;
                    return (
                      <section
                        className="work-queue-group"
                        aria-label={section}
                        key={section}
                      >
                        <h2>{section}</h2>
                        <ul className="work-queue-assignments">
                          {jobs.map((work) => {
                            const title = workTitle(work);
                            const sameTitle =
                              visibleWork.some(
                                (other) =>
                                  other !== work && workTitle(other) === title,
                              ) ||
                              assignmentItems.some(
                                (assignment) => assignment.title === title,
                              );
                            const note =
                              work.status === "waiting" && work.wait
                                ? work.wait.question
                                : work.status === "queued"
                                  ? "Queued for Fyralis"
                                  : sameTitle ||
                                      [
                                        "paused",
                                        "failed",
                                        "cancelled",
                                      ].includes(work.status)
                                    ? work.status.replaceAll("_", " ")
                                    : "";
                            return (
                              <li
                                className="work-queue-job"
                                key={work.request.command_id}
                              >
                                <button
                                  className="work-queue-entry work-list-item"
                                  aria-pressed={
                                    selected === work.request.command_id
                                  }
                                  aria-label={`${title} · ${work.status.replaceAll("_", " ")}`}
                                  aria-describedby={
                                    note || sameTitle
                                      ? `work-note-${work.request.command_id}`
                                      : undefined
                                  }
                                  onClick={() =>
                                    selectWork(work.request.command_id)
                                  }
                                >
                                  <strong>{title}</strong>
                                  <span aria-hidden="true">→</span>
                                </button>
                                {(note || sameTitle) && (
                                  <span
                                    id={`work-note-${work.request.command_id}`}
                                    className="work-queue-note"
                                  >
                                    {note}
                                    {sameTitle && ` · ${workCase(work)}`}
                                  </span>
                                )}
                              </li>
                            );
                          })}
                          {group.map((assignment) => {
                            const result =
                              assignment.assignment_id ===
                              firstCompleted?.assignment_id
                                ? verifiedSummary
                                : undefined;
                            const done = assignment.status === "achieved";
                            const personal = personalAssignments.get(
                              assignment.assignment_id,
                            );
                            return (
                              <li
                                className="work-queue-job"
                                key={assignment.assignment_id}
                              >
                                <button
                                  className="work-queue-entry work-list-item"
                                  aria-describedby={
                                    result || !done
                                      ? `work-note-${assignment.assignment_id}`
                                      : undefined
                                  }
                                  onClick={() =>
                                    selectWork(assignment.assignment_id)
                                  }
                                >
                                  <strong>{assignment.title}</strong>
                                  <span aria-hidden="true">→</span>
                                </button>
                                {(result || !done) && (
                                  <span
                                    id={`work-note-${assignment.assignment_id}`}
                                    className="work-queue-note"
                                    data-personal={Boolean(personal)}
                                  >
                                    {personal
                                      ? personal.required_input?.trim() ||
                                        (assignment.next_action === "approval"
                                          ? "Waiting for your approval"
                                          : "Your decision is needed")
                                      : (result ??
                                        assignmentStatus(assignment))}
                                  </span>
                                )}
                              </li>
                            );
                          })}
                        </ul>
                      </section>
                    );
                  })}
                  {moreWork && (
                    <button
                      disabled={assignments.isFetching || busy}
                      onClick={() => {
                        if (cursor) void refresh(true);
                        if (assignments.hasNextPage && filter !== "failed")
                          void assignments.fetchNextPage();
                      }}
                    >
                      Show more work
                    </button>
                  )}
                  {!visibleWork.length &&
                    !assignmentItems.length &&
                    !moreWork &&
                    (!assignmentsEnabled || assignments.isSuccess) &&
                    pageState === "ready" && (
                      <div className="work-empty">
                        <h2>
                          {filter
                            ? "No work with this status"
                            : readOnly
                              ? "No saved work yet"
                              : "Start with an outcome"}
                        </h2>
                        <p>
                          {filter
                            ? "Choose another status to see more of your work."
                            : readOnly
                              ? "Your authorized saved work will appear here."
                              : "Describe what you want Fyralis to deliver."}
                        </p>
                      </div>
                    )}
                </div>
              )}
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
                    active={active}
                    readOnly={readOnly}
                    titleInHeading
                    decisionAction={
                      selectedWork.wait?.native_decision_id &&
                      onOpenGoal && (
                        <AssignmentDecision
                          id={selectedWork.wait.native_decision_id}
                        />
                      )
                    }
                    onControl={() => {
                      if (alive.current) void refresh();
                      if (alive.current)
                        void queryClient.invalidateQueries({
                          queryKey: ["work-attention"],
                        });
                    }}
                    inputControls={
                      !readOnly && context && workspace ? (
                        <details className="work-reply-files">
                          <summary>Add a file if needed</summary>
                          {renderUpload(true)}
                        </details>
                      ) : undefined
                    }
                  />
                </div>
              )}
              {!readOnly && context && availableResources.length > 0 && (
                <footer className="work-resources-entry">
                  {resourceLink(availableResources[0], "Work resources")}
                </footer>
              )}
            </section>
          )}
          {resource && !context && (
            <p role={errors.work ? "alert" : "status"}>
              {errors.work || "Opening Work resources…"}{" "}
              {errors.work && (
                <button onClick={() => void refresh()}>
                  Retry reading work
                </button>
              )}
            </p>
          )}
          {context && resource && !availableResources.includes(resource) && (
            <p role="status">This resource is unavailable in this workspace.</p>
          )}
          {resource === "files" && context && canListFiles && (
            <section className="work-files" aria-label="Work files">
              {selectedWork && (
                <p className="work-description">{workTitle(selectedWork)}</p>
              )}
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
                        clearPreview();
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
                        clearPreview();
                      }}
                    >
                      Other references
                    </button>
                  )}
                </div>
              )}
              {errors.files && <p role="alert">{errors.files}</p>}
              {notice && noticeScope === "files" && (
                <p role="status">{notice}</p>
              )}
              {renderUpload(false)}
              <ul className="work-file-list">
                {displayedFiles.map((ref) => (
                  <li key={artifactKey(ref)}>
                    <div className="work-file-info">
                      <span className="work-file-name">
                        {ref.artifact_id} · revision {ref.logical_revision}
                      </span>
                      <div className="work-file-actions">
                        <button
                          type="button"
                          aria-label={`Preview ${ref.artifact_id} revision ${ref.logical_revision}`}
                          onClick={(event) =>
                            void showPreview(ref, event.currentTarget)
                          }
                        >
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
                <button
                  disabled={filesBusy}
                  onClick={() => void loadFiles(true)}
                >
                  More files
                </button>
              )}
              {preview && (
                <div className="work-file-preview">
                  <h3 ref={previewTitle} tabIndex={-1}>
                    {preview.ref.artifact_id} · revision{" "}
                    {preview.ref.logical_revision}
                  </h3>
                  <pre>{preview.text}</pre>
                  {preview.next !== null && (
                    <button
                      type="button"
                      onClick={(event) =>
                        void showPreview(
                          preview.ref,
                          event.currentTarget,
                          preview.next!,
                          preview.opener,
                        )
                      }
                    >
                      Next preview page
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      clearPreview();
                      if (preview.opener.isConnected) preview.opener.focus();
                    }}
                  >
                    Close preview
                  </button>
                </div>
              )}
            </section>
          )}
          {resource === "teaching" && context?.provider_object_id && (
            <section className="work-teaching" aria-label="Teach Fyralis">
              {onAsk && context.workflow_authoring_available !== false && (
                <>
                  <button
                    className="work-primary"
                    onClick={() => onAsk(selectedWork, "teaching")}
                  >
                    Describe the method
                  </button>
                </>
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
                <summary>Import a walkthrough</summary>
                <p>Choose the files and actions to include in the example.</p>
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
                      if (!provider) return;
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
            </section>
          )}
          {resource === "comparison" &&
            context &&
            context.improvement_available !== false && (
              <section
                className="work-improvement"
                aria-label="Measured improvements"
              >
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
                    <ComparisonMeasurements raw={improvement.metrics_json} />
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
              </section>
            )}
          {resource === "tools" && context && (
            <section className="work-tools" aria-label="Available tools">
              {toolCatalog.isError && (
                <p role="alert">
                  Tools could not be loaded.{" "}
                  <button onClick={() => void toolCatalog.refetch()}>
                    Retry reading tools
                  </button>
                </p>
              )}
              {toolCatalog.isSuccess && !tools.length && (
                <p role="status">
                  No operations are available in this workspace.
                </p>
              )}
              {errors.tools && <p role="alert">{errors.tools}</p>}
              {toolCatalog.isLoading && (
                <p role="status">Reading available operations…</p>
              )}
              {(tools.length > 0 || toolWriting(writing)) && (
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (!selectedTool) return;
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
                        tool: selectedTool.tool,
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
                  {selectedTool && (
                    <>
                      <p>
                        {selectedTool.effect === "write"
                          ? "Can change records"
                          : "Read-only operation"}
                      </p>
                      <details>
                        <summary>Accepted arguments</summary>
                        <pre>{selectedTool.input_schema_json}</pre>
                      </details>
                    </>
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
                    disabled={
                      !context || busy || !selectedTool || !!pendingTool
                    }
                  >
                    Run permitted operation
                  </button>
                </form>
              )}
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
            </section>
          )}
        </>
      )}
    </main>
  );
}
