import { ProductIcon } from "./ProductIcon";
import { StaffCaseActivation } from "./StaffCaseActivation";
import { ArtifactDownload } from "./ArtifactDownload";
import { useEffect, useRef, useState, type SetStateAction } from "react";
import { ApiError, currentSessionVersion } from "../api/client";
import {
  workflowsApi,
  type WorkflowCommand,
  type WorkflowOperation,
  type WorkflowProjection,
  type WorkflowSource,
} from "../api/workflows";
import { workApi, type ArtifactRef } from "../api/work";
import { WorkReceipt } from "./WorkReceipt";
import {
  InvoiceQualificationComparison,
  InvoiceQualificationForm,
} from "./InvoiceQualification";
import { PreparationFields } from "./PreparationFields";
import { useGoalDraft } from "./GoalDrafts";
import "../design/workflow-review.css";

const fileKey = (file: ArtifactRef) =>
  `${file.resource_id}:${file.artifact_id}:${file.logical_revision}:${file.sha256}`;
const denied = (problem: unknown) =>
  problem instanceof ApiError && [401, 403, 404].includes(problem.status);
const problemMessage = (problem: unknown) =>
  problem instanceof Error
    ? problem.message
    : "The action could not be confirmed.";
const sourceLabel: Record<WorkflowSource["kind"], string> = {
  instruction: "Your instruction",
  reported_practice: "Reported practice",
  example: "Shared example",
  hypothesis: "Proposed interpretation",
  unknown: "Unconfirmed source",
};
const phaseLabel: Record<WorkflowProjection["phase"], string> = {
  drafting: "Ready to make a plan",
  needs_input: "One thing to clarify",
  review: "Review this proposed method",
  trial: "Trying the reviewed method",
  verification: "Check the result",
  save_review: "Work complete",
  promotion: "Saving the reviewed method",
  reusable: "Available for future work",
  blocked: "Needs attention",
  cancelled: "Teaching cancelled",
};

type WorkflowWriting = {
  message: string;
  baseRevision?: number;
  correctionOpen: boolean;
  correctionScope: "case" | "method" | "";
  examplesOpen: boolean;
  selectedArtifacts: ArtifactRef[];
  exampleQuery: string;
  reuseScope: string;
  scopeEdited: boolean;
  lastCorrection: string;
};
const emptyWriting = (): WorkflowWriting => ({
  message: "",
  correctionOpen: false,
  correctionScope: "",
  examplesOpen: false,
  selectedArtifacts: [],
  exampleQuery: "",
  reuseScope: "",
  scopeEdited: false,
  lastCorrection: "",
});
const hasWriting = (value: WorkflowWriting) =>
  Boolean(
    value.message.trim() ||
    value.selectedArtifacts.length ||
    (value.scopeEdited && value.reuseScope.trim()),
  );
const writingText = (value: WorkflowWriting) =>
  [
    value.message,
    value.correctionScope
      ? `Applies to: ${value.correctionScope === "case" ? "this case" : "future cases in this scope"}`
      : "",
    ...value.selectedArtifacts.map(
      (file) =>
        `Example: ${file.artifact_id} · revision ${file.logical_revision}`,
    ),
    value.scopeEdited ? `Future scope: ${value.reuseScope}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");

function TextList({ values }: { values: string[] }) {
  return values.length ? (
    <ul>
      {values.map((value, index) => (
        <li key={index}>{value}</li>
      ))}
    </ul>
  ) : null;
}

function QualificationCase({
  workflow,
  disabled,
  submit,
}: {
  workflow: WorkflowProjection;
  disabled: boolean;
  submit: (payload: WorkflowCommand["payload"]) => void;
}) {
  const [workspace, setWorkspace] = useState("");
  const [file, setFile] = useState("");
  const [format, setFormat] = useState<"csv" | "json" | "text">("csv");
  const [expected, setExpected] = useState("");
  const [error, setError] = useState("");
  const workspaces = workflow.policy?.scope ?? [];
  const trialWorkspaces =
    workflow.trial_work?.request.resource_ids?.filter((key) =>
      workspaces.includes(key),
    ) ?? [];
  const defaultResource =
    trialWorkspaces.length === 1
      ? trialWorkspaces[0]
      : workspaces.length === 1
        ? workspaces[0]
        : "";
  const resource = workspaces.includes(workspace) ? workspace : defaultResource;
  const slots = workflow.draft?.preparation.slots ?? [];

  return (
    <details className="workflow-reviewed-approach">
      <summary>
        {workflow.qualification_status
          ? "Run another independent case"
          : "Set up an independent case"}
      </summary>
      <p>
        Change a case input and enter the expected output before starting the
        trial. This runs the reviewed method with the new inputs.
      </p>
      <label>
        Output workspace
        <select
          disabled={disabled}
          value={resource}
          onChange={(event) => setWorkspace(event.target.value)}
        >
          <option value="" disabled>
            Choose an output workspace
          </option>
          {workspaces.map((key) => (
            <option key={key} value={key}>
              {key}
            </option>
          ))}
        </select>
      </label>
      <label>
        Expected output filename
        <input
          value={file}
          maxLength={200}
          disabled={disabled}
          onChange={(event) => setFile(event.target.value)}
        />
      </label>
      <label>
        Output format
        <select
          disabled={disabled}
          value={format}
          onChange={(event) => {
            const value = event.target.value;
            if (value === "csv" || value === "json" || value === "text")
              setFormat(value);
          }}
        >
          <option value="csv">CSV</option>
          <option value="json">JSON</option>
          <option value="text">Plain text</option>
        </select>
      </label>
      <label>
        Expected output
        <textarea
          value={expected}
          maxLength={64000}
          disabled={disabled}
          onChange={(event) => setExpected(event.target.value)}
        />
      </label>
      <PreparationFields
        feedback={{
          status: "needs_clarification",
          message: "Inputs for the independent case",
          inputs: {
            slots,
            values: workflow.values,
            locked_values: {},
            unknown_keys: [],
          },
        }}
        disabled={disabled}
        submitLabel="Run independent case"
        onSubmit={(values) => {
          try {
            if (!resource || !file.trim() || !expected.trim()) {
              throw new Error(
                "Enter the output workspace, filename and expected contents.",
              );
            }
            const changed = Object.fromEntries(
              Object.entries(values).filter(
                ([key, value]) =>
                  JSON.stringify(value) !==
                  JSON.stringify(workflow.values[key]),
              ),
            );
            submit({
              values: changed,
              expected_artifacts: [
                {
                  resource_id: resource,
                  artifact_id: file.trim(),
                  format,
                  expected_json: JSON.stringify(
                    format === "json" ? JSON.parse(expected) : expected,
                  ),
                },
              ],
            });
            setError("");
          } catch (problem) {
            setError(
              problem instanceof SyntaxError
                ? "Enter valid JSON for the expected output."
                : problemMessage(problem),
            );
          }
        }}
      />
      {error && <p role="alert">{error}</p>}
    </details>
  );
}

/** One native authoring journal, with explicit effects and read-only recovery. */
export function WorkflowReview({
  initial,
  onOpenEvidence,
  onChange,
  actorId,
  conversationId,
  resumeRequest,
  onResumeHandled,
  textFirst = false,
  canActivateStaffCases = false,
}: {
  initial: WorkflowProjection;
  onOpenEvidence?: (id: string) => void;
  onChange?: (workflow: WorkflowProjection) => void;
  actorId?: string;
  conversationId?: string;
  resumeRequest?: number;
  onResumeHandled?: (request: number) => void;
  textFirst?: boolean;
  canActivateStaffCases?: boolean;
}) {
  const sessionVersion = currentSessionVersion();
  const identity = `${initial.authoring_id}:${actorId ?? ""}:${sessionVersion}`;
  const identityRef = useRef(identity);
  identityRef.current = identity;
  const sectionRef = useRef<HTMLElement>(null);
  const correctionRef = useRef<HTMLTextAreaElement>(null);
  const handledResume = useRef<number | undefined>(undefined);
  const resumeCallback = useRef(onResumeHandled);
  resumeCallback.current = onResumeHandled;
  const [writing, setWriting] = useGoalDraft<WorkflowWriting>(
    `workflow-writing:${identity}`,
    emptyWriting(),
    hasWriting,
    (value) => ({
      title: `Method correction · ${initial.review?.name ?? initial.draft?.name ?? initial.instruction}`,
      content: writingText(value),
      resume: "workflow",
      workflowId: initial.authoring_id,
      conversationId,
    }),
  );
  const callbacks = useRef({ onChange, onOpenEvidence });
  callbacks.current = { onChange, onOpenEvidence };
  const [saved, setSaved] = useState<{
    identity: string;
    workflow: WorkflowProjection;
  }>();
  const latest = useRef<WorkflowProjection | undefined>(undefined);
  const [readState, setReadState] = useState<
    "loading" | "current" | "stale" | "denied"
  >("loading");
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const {
    message,
    correctionOpen,
    correctionScope,
    examplesOpen,
    exampleQuery,
    reuseScope,
    lastCorrection,
  } = writing;
  const messageRef = useRef(message);
  messageRef.current = message;
  const writeField = <K extends keyof WorkflowWriting>(
    key: K,
    value: SetStateAction<WorkflowWriting[K]>,
  ) =>
    setWriting((previous) => ({
      ...previous,
      baseRevision:
        previous.baseRevision ?? latest.current?.revision ?? initial.revision,
      [key]: value instanceof Function ? value(previous[key]) : value,
    }));
  const setMessage = (value: SetStateAction<string>) =>
    writeField("message", value);
  const setCorrectionOpen = (value: SetStateAction<boolean>) =>
    writeField("correctionOpen", value);
  const setCorrectionScope = (
    value: SetStateAction<WorkflowWriting["correctionScope"]>,
  ) => writeField("correctionScope", value);
  const setExamplesOpen = (value: SetStateAction<boolean>) =>
    writeField("examplesOpen", value);
  const selectedFiles = new Set(writing.selectedArtifacts.map(fileKey));
  const [exampleFiles, setExampleFiles] = useState<ArtifactRef[]>([]);
  const [examplePages, setExamplePages] = useState<
    { resource: string; cursor: number }[]
  >([]);
  const [examplesLoading, setExamplesLoading] = useState(false);
  const [examplesError, setExamplesError] = useState("");
  const setExampleQuery = (value: SetStateAction<string>) =>
    writeField("exampleQuery", value);
  const [examplePreview, setExamplePreview] = useState<{
    file: ArtifactRef;
    text: string;
    incomplete: boolean;
  }>();
  const [examplePreviewBusy, setExamplePreviewBusy] = useState(false);
  const exampleSequence = useRef(0);
  const previewSequence = useRef(0);
  const scopeEdited = useRef(writing.scopeEdited);
  scopeEdited.current = writing.scopeEdited;
  const setReuseScope = (value: string) => {
    const edited = scopeEdited.current;
    setWriting((previous) => ({
      ...previous,
      reuseScope: value,
      scopeEdited: edited,
      baseRevision: edited
        ? (previous.baseRevision ??
          latest.current?.revision ??
          initial.revision)
        : previous.baseRevision,
    }));
  };
  const setSelectedFiles = (value: SetStateAction<Set<string>>) =>
    setWriting((previous) => {
      const keys =
        value instanceof Function
          ? value(new Set(previous.selectedArtifacts.map(fileKey)))
          : value;
      const known = new Map(
        [...previous.selectedArtifacts, ...exampleFiles].map((file) => [
          fileKey(file),
          file,
        ]),
      );
      return {
        ...previous,
        baseRevision:
          previous.baseRevision ?? latest.current?.revision ?? initial.revision,
        selectedArtifacts: [...keys].flatMap((key) =>
          known.has(key) ? [known.get(key)!] : [],
        ),
      };
    });
  const [pending, setPending] = useState<{
    command: WorkflowCommand;
    reviewAfter: boolean;
  }>();
  const [readRetry, setReadRetry] = useState(0);
  const mounted = useRef(false);
  const sequence = useRef(0);

  const clearPrivate = () => {
    latest.current = undefined;
    setSaved(undefined);
    messageRef.current = "";
    setPending(undefined);
    ++exampleSequence.current;
    ++previewSequence.current;
    setExampleFiles([]);
    setExamplePages([]);
    setExamplePreview(undefined);
    setExamplesLoading(false);
    setExamplePreviewBusy(false);
    setExamplesError("");
    setBusy(false);
    setRefreshing(false);
    setReadState("denied");
    scopeEdited.current = false;
    setWriting(emptyWriting());
  };
  const current = (owner: string, version: number, token: number) => {
    if (
      !mounted.current ||
      identityRef.current !== owner ||
      sequence.current !== token
    )
      return false;
    if (currentSessionVersion() !== version) {
      clearPrivate();
      return false;
    }
    return true;
  };
  const accept = (incoming: WorkflowProjection, owner: string) => {
    if (incoming.authoring_id !== initial.authoring_id)
      throw new ApiError(502, "workflow_reference_mismatch");
    const prior = latest.current;
    if (
      prior &&
      prior.authoring_id === incoming.authoring_id &&
      prior.revision > incoming.revision
    )
      return;
    latest.current = incoming;
    setSaved({ identity: owner, workflow: incoming });
    setReadState("current");
    if (!scopeEdited.current) setReuseScope(incoming.draft?.limits.scope ?? "");
    callbacks.current.onChange?.(incoming);
  };

  useEffect(() => {
    mounted.current = true;
    latest.current = undefined;
    setSaved(undefined);
    setReadState("loading");
    setPending(undefined);
    setBusy(false);
    setError("");
    ++exampleSequence.current;
    ++previewSequence.current;
    setExampleFiles([]);
    setExamplePages([]);
    setExamplePreview(undefined);
    setExamplesLoading(false);
    setExamplePreviewBusy(false);
    setExamplesError("");
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setRefreshing(true);
    void workflowsApi
      .read(initial.authoring_id)
      .then(({ workflow }) => {
        if (current(owner, version, token)) accept(workflow, owner);
      })
      .catch((problem: unknown) => {
        if (!current(owner, version, token)) return;
        if (denied(problem)) clearPrivate();
        else {
          setReadState("stale");
          setError(
            "The current method could not be read. Your saved work has not been changed.",
          );
        }
      })
      .finally(() => {
        if (current(owner, version, token)) setRefreshing(false);
      });
    return () => {
      mounted.current = false;
      ++sequence.current;
    };
  }, [identity, readRetry]);

  const workflow = saved?.identity === identity ? saved.workflow : undefined;
  const writingNeedsReview = Boolean(
    workflow &&
    hasWriting(writing) &&
    writing.baseRevision !== undefined &&
    writing.baseRevision !== workflow.revision,
  );
  // Polling reads actual Work progress only. It never advances authoring or starts a trial.
  useEffect(() => {
    const checkingIndependentCase =
      workflow?.phase === "save_review" &&
      (workflow.qualification_status === "queued" ||
        workflow.qualification_status === "running");
    if (
      !workflow ||
      busy ||
      (workflow.phase !== "trial" && !checkingIndependentCase)
    )
      return;
    const owner = identity;
    const version = sessionVersion;
    const timer = setTimeout(() => {
      const token = ++sequence.current;
      void workflowsApi
        .read(initial.authoring_id)
        .then(({ workflow: incoming }) => {
          if (current(owner, version, token)) accept(incoming, owner);
        })
        .catch((problem: unknown) => {
          if (!current(owner, version, token)) return;
          if (denied(problem)) clearPrivate();
          else {
            setReadState("stale");
            setError(
              "Progress could not be refreshed. Read the current method before changing it.",
            );
          }
        });
    }, 3000);
    return () => clearTimeout(timer);
  }, [workflow, identity, busy]);

  const refresh = async (reviewWriting = false) => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setRefreshing(true);
    try {
      const result = await workflowsApi.read(initial.authoring_id);
      if (current(owner, version, token)) {
        accept(result.workflow, owner);
        if (reviewWriting)
          setWriting((previous) => ({
            ...previous,
            baseRevision: result.workflow.revision,
          }));
        setError("");
      }
    } catch (problem) {
      if (!current(owner, version, token)) return;
      if (denied(problem)) clearPrivate();
      else {
        setReadState("stale");
        setError(problemMessage(problem));
      }
    } finally {
      if (current(owner, version, token)) setRefreshing(false);
    }
  };

  useEffect(() => {
    if (latest.current && initial.revision > latest.current.revision)
      void refresh();
  }, [initial.revision]);

  const send = async (
    command: WorkflowCommand,
    reviewAfter = false,
  ): Promise<void> => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++sequence.current;
    setBusy(true);
    setError("");
    setPending({ command, reviewAfter });
    try {
      const result = await workflowsApi.command(initial.authoring_id, command);
      if (!current(owner, version, token)) return;
      accept(result.workflow, owner);
      setPending(undefined);
      if (command.payload.message === messageRef.current)
        messageRef.current = "";
      setWriting((previous) => ({
        ...previous,
        baseRevision: undefined,
        message:
          command.payload.message === previous.message ? "" : previous.message,
        correctionOpen: false,
        examplesOpen: false,
        selectedArtifacts: [],
        scopeEdited:
          command.operation === "save_method" ? false : previous.scopeEdited,
        lastCorrection: ["answer", "revise_case", "revise_method"].includes(
          command.operation,
        )
          ? (command.payload.message ?? "")
          : previous.lastCorrection,
      }));
      // One employee submission still records two ordinary commands. Only proposal
      // generation follows the saved correction; execution and reuse need their own review.
      if (
        reviewAfter &&
        result.workflow.phase === "drafting" &&
        !result.workflow.pending_control &&
        !result.workflow.selection_only &&
        !(result.workflow.method && !result.workflow.draft)
      ) {
        await send({
          command_id: crypto.randomUUID(),
          expected_revision: result.workflow.revision,
          operation: "advance",
          ...(result.workflow.review_digest
            ? { target_digest: result.workflow.review_digest }
            : {}),
          payload: {},
        });
      }
    } catch (problem) {
      if (!current(owner, version, token)) return;
      if (denied(problem)) clearPrivate();
      else if (problem instanceof ApiError && problem.status === 409) {
        setPending(undefined);
        setReadState("stale");
        setError(
          command.operation === "advance"
            ? "The plan changed before it could be confirmed. Refresh and review the current version."
            : "This method changed before your action. Your text is still here. Refresh and review the current plan.",
        );
      } else if (
        problem instanceof ApiError &&
        [400, 422].includes(problem.status)
      ) {
        setPending(undefined);
        setError(problemMessage(problem));
      } else {
        setReadState("stale");
        setError(
          "The action could not be confirmed. Retry the same action to recover its recorded result.",
        );
      }
    } finally {
      if (current(owner, version, token)) setBusy(false);
    }
  };

  const command = (
    operation: WorkflowOperation,
    payload: WorkflowCommand["payload"] = {},
    reviewAfter = false,
  ) => {
    if (!workflow || busy || readState !== "current" || pending) return;
    if (
      writingNeedsReview &&
      [
        "answer",
        "revise_case",
        "revise_method",
        "approve_trial",
        "qualify_case",
        "save_method",
      ].includes(operation)
    )
      return;
    void send(
      {
        command_id: crypto.randomUUID(),
        expected_revision: workflow.revision,
        operation,
        ...(workflow.review_digest
          ? { target_digest: workflow.review_digest }
          : {}),
        payload,
      },
      reviewAfter,
    );
  };

  const loadExamples = async (more = false) => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++exampleSequence.current;
    const valid = () => {
      if (
        !mounted.current ||
        identityRef.current !== owner ||
        token !== exampleSequence.current
      )
        return false;
      if (currentSessionVersion() !== version) {
        clearPrivate();
        return false;
      }
      return true;
    };
    setExamplesLoading(true);
    setExamplesError("");
    try {
      const context = await workApi.context();
      if (!valid()) return;
      if (actorId && context.actor_object_id !== actorId)
        throw new ApiError(
          403,
          "The current employee changed. Read this method again.",
        );
      const readable =
        context.artifact_index_workspace_ids ?? context.workspace_ids;
      const requests = more
        ? examplePages.filter(({ resource }) => readable.includes(resource))
        : readable.map((resource) => ({ resource, cursor: 0 }));
      const pages = await Promise.all(
        requests.map(async ({ resource, cursor }) => ({
          resource,
          page: (await workApi.index(resource, cursor)).index,
        })),
      );
      if (!valid()) return;
      setExampleFiles((old) => [
        ...new Map(
          [
            ...(more ? old : []),
            ...pages.flatMap(({ page }) => page.artifacts),
          ].map((file) => [fileKey(file), file]),
        ).values(),
      ]);
      setExamplePages(
        pages.flatMap(({ resource, page }) =>
          page.next_offset == null
            ? []
            : [{ resource, cursor: page.next_offset }],
        ),
      );
    } catch (problem) {
      if (!valid()) return;
      if (denied(problem)) clearPrivate();
      else
        setExamplesError(
          "Examples could not be loaded. Your correction is still here; try loading them again.",
        );
    } finally {
      if (valid()) setExamplesLoading(false);
    }
  };
  useEffect(() => {
    if (examplesOpen && readState === "current") {
      setExamplePreview(undefined);
      setExamplePreviewBusy(false);
      void loadExamples();
    }
    return () => {
      ++exampleSequence.current;
      ++previewSequence.current;
    };
    // Load only when the employee opens examples, through current native resource reads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [examplesOpen, identity, readState]);
  const previewExample = async (file: ArtifactRef) => {
    const owner = identity;
    const version = sessionVersion;
    const token = ++previewSequence.current;
    const valid = () => {
      if (
        !mounted.current ||
        identityRef.current !== owner ||
        token !== previewSequence.current
      )
        return false;
      if (currentSessionVersion() !== version) {
        clearPrivate();
        return false;
      }
      return true;
    };
    setExamplePreview({ file, text: "", incomplete: false });
    setExamplePreviewBusy(true);
    setExamplesError("");
    try {
      const { preview } = await workApi.preview(file);
      if (valid())
        setExamplePreview({
          file,
          text: preview.text,
          incomplete: !preview.preview_complete || !preview.processing_complete,
        });
    } catch (problem) {
      if (!valid()) return;
      if (denied(problem)) clearPrivate();
      else
        setExamplesError(
          "This example could not be previewed. Try again or choose another file.",
        );
    } finally {
      if (valid()) setExamplePreviewBusy(false);
    }
  };

  useEffect(() => {
    if (
      !resumeRequest ||
      handledResume.current === resumeRequest ||
      readState === "loading" ||
      refreshing ||
      busy
    )
      return;
    const frame = requestAnimationFrame(() => {
      const section = sectionRef.current;
      if (!section || section.closest(".workspace-hidden, details:not([open])"))
        return;
      const target = correctionRef.current ?? section;
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: "center", behavior: "auto" });
      handledResume.current = resumeRequest;
      resumeCallback.current?.(resumeRequest);
    });
    return () => cancelAnimationFrame(frame);
  }, [resumeRequest, identity, readState, refreshing, busy, correctionOpen]);

  if (!workflow || readState === "denied")
    return (
      <section
        className="workflow-review"
        aria-label={conversationId ? undefined : "Workflow teaching"}
        ref={sectionRef}
        tabIndex={-1}
      >
        <p role={readState === "denied" ? "alert" : "status"}>
          {readState === "denied"
            ? "This method is unavailable under your current access."
            : readState === "loading"
              ? "Reading the current method…"
              : error || "The current method is unavailable."}
        </p>
        {readState !== "loading" && (
          <button
            disabled={refreshing}
            onClick={() => setReadRetry((value) => value + 1)}
          >
            Read the current method
          </button>
        )}
      </section>
    );

  const draft = workflow.draft;
  const review = workflow.review;
  const question = workflow.question ?? review?.question ?? draft?.question;
  const clarificationHeading =
    workflow.phase === "needs_input" &&
    !draft &&
    !workflow.method &&
    !workflow.selection_only
      ? question
      : undefined;
  const disabled = busy || refreshing || readState !== "current" || !!pending;
  const canContinue =
    (workflow.can_continue ?? workflow.can_author) &&
    !disabled &&
    workflow.phase !== "cancelled";
  const canEdit =
    workflow.can_author && canContinue && !workflow.pending_control;
  const canAnswer =
    canEdit ||
    (!!workflow.selection_only && canContinue && !workflow.pending_control);
  const canRun =
    canEdit &&
    workflow.phase === "review" &&
    !!workflow.review_digest &&
    !!review &&
    !question &&
    !workflow.feedback.length &&
    review.draft_digest === draft?.digest &&
    !writingNeedsReview;
  const invoiceBinding = workflow.invoice_qualification;
  const invoiceQualification =
    invoiceBinding?.invoice_slot && invoiceBinding.output_slot
      ? {
          invoice_slot: invoiceBinding.invoice_slot,
          output_slot: invoiceBinding.output_slot,
          resource_id: invoiceBinding.resource_id,
        }
      : undefined;
  const canSave =
    workflow.can_promote &&
    !disabled &&
    !workflow.pending_control &&
    workflow.phase === "save_review" &&
    workflow.trial_work?.status === "completed" &&
    !!workflow.trial_work_id &&
    !!workflow.review_digest &&
    !workflow.qualification_differences?.length &&
    (workflow.qualification_status === "completed" ||
      (!workflow.qualification_status &&
        !workflow.requires_qualification_case)) &&
    !!reuseScope.trim() &&
    reuseScope === draft?.limits.scope &&
    !writingNeedsReview;
  const availableExamples = [
    ...new Map(
      [...exampleFiles, ...writing.selectedArtifacts].map((file) => [
        fileKey(file),
        file,
      ]),
    ).values(),
  ];
  const visibleExamples = availableExamples.filter((file) =>
    file.artifact_id
      .toLocaleLowerCase()
      .includes(exampleQuery.toLocaleLowerCase()),
  );
  const selected = availableExamples.filter((file) =>
    selectedFiles.has(fileKey(file)),
  );
  const sources = workflow.sources.length
    ? workflow.sources
    : (review?.sources ?? draft?.context.sources ?? []);
  const savedWorkStatus =
    workflow.phase === "trial" && !draft ? workflow.trial_work?.status : null;
  const completedOneOff =
    workflow.phase === "cancelled" &&
    workflow.trial_work?.status === "completed";
  const startingTrial =
    workflow.phase === "trial" &&
    !!draft &&
    !!workflow.trial_work_id &&
    !workflow.trial_work;
  const proposalCorrection =
    workflow.phase === "blocked" &&
    workflow.feedback.some(
      (item) =>
        item.code === "proposal_failed" &&
        /validation error|Correct the workflow proposal:/i.test(item.message),
    );
  const phaseMessage = proposalCorrection
    ? "Fyralis needs to revise this plan. Your request and files are saved."
    : completedOneOff
      ? "Your completed work is kept. Teaching has ended."
      : workflow.phase === "save_review"
        ? "Review the completed result, then decide whether to reuse this method."
        : workflow.phase === "reusable"
          ? "This method is saved for the future scope you approved."
          : workflow.phase === "trial"
            ? startingTrial
              ? "Your approval is saved. Continue starting this work."
              : savedWorkStatus === "completed"
                ? "The saved method completed this case."
                : "Fyralis is following the reviewed plan. You can return while it runs."
            : workflow.message;
  // The sealed native boundary repeats exactly these same declared actions. The
  // review already shows all of them; retain the original in full details/custody.
  const declaredBoundary = draft
    ? `${draft.limits.scope} Declared changes: ${draft.method.steps.map((step) => step.action).join("; ")}`
    : undefined;
  const boundary =
    draft && review?.boundary === declaredBoundary
      ? draft.limits.scope
      : review?.boundary;
  const controls = (
    <div
      className="workflow-actions"
      role="group"
      aria-label="Actions for this plan"
    >
      {workflow.pending_control && (
        <button
          className="workflow-primary"
          disabled={!canContinue}
          onClick={() => command("advance")}
        >
          Continue recorded instruction
        </button>
      )}
      {workflow.phase === "drafting" && !workflow.pending_control && (
        <button
          className="workflow-primary"
          disabled={!canContinue}
          onClick={() => command("advance")}
        >
          {workflow.selection_only ? "Find saved method" : "Create plan"}
        </button>
      )}
      {workflow.phase === "review" && !workflow.pending_control && (
        <button
          className="workflow-primary"
          disabled={!canRun}
          onClick={() => command("approve_trial", { values: workflow.values })}
        >
          {busy && pending?.command.operation === "approve_trial"
            ? "Starting…"
            : "Run this plan"}
        </button>
      )}
      {workflow.phase === "trial" && draft && (
        <button
          disabled={
            startingTrial
              ? !canContinue
              : !canEdit || workflow.trial_work?.status !== "completed"
          }
          onClick={() => command("advance")}
        >
          {startingTrial ? "Continue starting this work" : "Check the result"}
        </button>
      )}
      {(["verification", "promotion"] as string[]).includes(workflow.phase) && (
        <button
          disabled={!canContinue || !workflow.can_promote}
          onClick={() => command("advance")}
        >
          Finish saving the method
        </button>
      )}
      {workflow.phase === "blocked" && (
        <button
          className={proposalCorrection ? "workflow-primary" : undefined}
          disabled={!(canEdit || (canContinue && workflow.selection_only))}
          onClick={() => command("advance")}
        >
          {proposalCorrection ? "Revise the plan" : "Recover the recorded step"}
        </button>
      )}
      {!(["drafting", "cancelled", "promotion"] as string[]).includes(
        workflow.phase,
      ) && (
        <>
          <button
            disabled={!canEdit}
            onClick={() => setCorrectionOpen((value) => !value)}
          >
            Change the approach
          </button>
          <button
            disabled={!canEdit}
            onClick={() => {
              setCorrectionOpen(true);
              setExamplesOpen(true);
            }}
          >
            Use this example
          </button>
        </>
      )}
      <button disabled={busy || refreshing} onClick={() => void refresh(true)}>
        {refreshing ? "Reading…" : "Refresh method"}
      </button>
    </div>
  );
  const correctionForm = (correctionOpen ||
    workflow.phase === "needs_input") && (
    <form
      className="workflow-correction"
      onSubmit={(event) => {
        event.preventDefault();
        if (!message.trim() || writingNeedsReview) return;
        if (workflow.phase === "needs_input")
          command(
            "answer",
            {
              message,
              ...(selected.length ? { artifacts: selected } : {}),
            },
            true,
          );
        else if (correctionScope)
          command(
            correctionScope === "case" ? "revise_case" : "revise_method",
            {
              message,
              ...(selected.length ? { artifacts: selected } : {}),
            },
            true,
          );
      }}
    >
      {workflow.phase !== "needs_input" && (
        <p className="workflow-correction-intro">
          Update the approach shown above.
        </p>
      )}
      <label>
        {workflow.phase === "needs_input"
          ? "Your answer"
          : "What should Fyralis do differently?"}
        <textarea
          ref={correctionRef}
          value={message}
          maxLength={8000}
          disabled={busy}
          onChange={(event) => {
            setMessage(event.target.value);
            messageRef.current = event.target.value;
          }}
        />
      </label>
      {workflow.phase !== "needs_input" && (
        <fieldset disabled={busy}>
          <legend>Where should this apply?</legend>
          <label>
            <input
              type="radio"
              name={`correction-${workflow.authoring_id}`}
              checked={correctionScope === "case"}
              onChange={() => setCorrectionScope("case")}
            />
            This case only
          </label>
          <label>
            <input
              type="radio"
              name={`correction-${workflow.authoring_id}`}
              checked={correctionScope === "method"}
              onChange={() => setCorrectionScope("method")}
            />
            Future cases in this scope
          </label>
        </fieldset>
      )}
      {examplesOpen && (
        <fieldset disabled={busy}>
          <legend>Shared example</legend>
          <p>Explain what this example should teach in your message above.</p>
          <label className="workflow-example-search">
            Find an example
            <input
              type="search"
              value={exampleQuery}
              onChange={(event) => setExampleQuery(event.target.value)}
            />
          </label>
          {examplesLoading && <p role="status">Loading available examples…</p>}
          {examplesError && <p role="alert">{examplesError}</p>}
          {visibleExamples.length ? (
            <ul className="workflow-example-list">
              {visibleExamples.map((file) => (
                <li key={fileKey(file)}>
                  <label>
                    <input
                      type="checkbox"
                      checked={selectedFiles.has(fileKey(file))}
                      onChange={(event) =>
                        setSelectedFiles((old) => {
                          const next = new Set(old);
                          if (event.target.checked) next.add(fileKey(file));
                          else next.delete(fileKey(file));
                          return next;
                        })
                      }
                    />
                    <span>
                      {file.artifact_id} · revision {file.logical_revision}
                    </span>
                  </label>
                  <button
                    type="button"
                    aria-label={`Preview ${file.artifact_id} revision ${file.logical_revision}`}
                    onClick={() => void previewExample(file)}
                  >
                    Preview
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            !examplesLoading &&
            !examplesError && (
              <p>
                {exampleQuery
                  ? "No examples match this name."
                  : "No files are available here yet. Add an example in Work → Files."}
              </p>
            )
          )}
          <div className="workflow-example-actions">
            <button
              type="button"
              disabled={examplesLoading}
              onClick={() => void loadExamples()}
            >
              Reload examples
            </button>
            {examplePages.length > 0 && (
              <button
                type="button"
                disabled={examplesLoading}
                onClick={() => void loadExamples(true)}
              >
                More examples
              </button>
            )}
          </div>
          {examplePreviewBusy && <p role="status">Opening the example…</p>}
          {examplePreview && (
            <section
              className="workflow-example-preview"
              aria-label="Example preview"
            >
              <h4>
                {examplePreview.file.artifact_id} · revision{" "}
                {examplePreview.file.logical_revision}
              </h4>
              <ArtifactDownload file={examplePreview.file}>
                Download original file
              </ArtifactDownload>
              <pre>{examplePreview.text}</pre>
              {examplePreview.incomplete && (
                <p>
                  This is a partial preview. The exact file revision will be
                  attached.
                </p>
              )}
              <button
                type="button"
                onClick={() => setExamplePreview(undefined)}
              >
                Close preview
              </button>
            </section>
          )}
        </fieldset>
      )}
      <button
        className="workflow-primary"
        disabled={
          !(workflow.phase === "needs_input" ? canAnswer : canEdit) ||
          writingNeedsReview ||
          !message.trim() ||
          (workflow.phase !== "needs_input" && !correctionScope)
        }
      >
        {workflow.phase === "needs_input"
          ? "Answer question"
          : "Review the revised plan"}
      </button>
    </form>
  );
  const approach = review && (
    <div className="workflow-approach">
      {lastCorrection && workflow.phase === "review" && (
        <p className="workflow-correction-summary">
          <strong>Your correction:</strong> {lastCorrection}
        </p>
      )}
      <dl className="workflow-summary">
        <div>
          <dt>Outcome</dt>
          <dd className="workflow-outcome">{review.outcome}</dd>
        </div>
        {draft?.context.applicability.length ? (
          <div>
            <dt>Context</dt>
            <dd>{draft.context.applicability.join(" ")}</dd>
          </div>
        ) : null}
        <div>
          <dt>Method</dt>
          <dd>
            <ol>
              {review.actions.map((action, index) => (
                <li key={index}>{action}</li>
              ))}
            </ol>
            {draft?.method.rules.length ? (
              <details className="workflow-rules">
                <summary>
                  Rules and exceptions ({draft.method.rules.length})
                </summary>
                <TextList
                  values={draft.method.rules.map((rule) => rule.description)}
                />
              </details>
            ) : null}
          </dd>
        </div>
        {draft?.preparation.checks.length ? (
          <div>
            <dt>Checks</dt>
            <dd>
              <TextList
                values={draft.preparation.checks.map(
                  (check) => check.description,
                )}
              />
            </dd>
          </div>
        ) : null}
        <div>
          <dt>Limits</dt>
          <dd className="workflow-boundary">
            {boundary}
            {draft &&
              draft.limits.stop_conditions.length +
                draft.limits.escalations.length >
                0 && (
                <details className="workflow-stop-rules">
                  <summary>
                    When to stop or escalate (
                    {draft.limits.stop_conditions.length +
                      draft.limits.escalations.length}
                    )
                  </summary>
                  <TextList
                    values={[
                      ...draft.limits.stop_conditions,
                      ...draft.limits.escalations,
                    ]}
                  />
                </details>
              )}
          </dd>
        </div>
      </dl>
    </div>
  );
  const fullReview = (
    <section
      className="workflow-review"
      ref={sectionRef}
      tabIndex={-1}
      data-phase={workflow.phase}
      aria-label={conversationId ? undefined : "Workflow teaching"}
    >
      <div className="workflow-review-heading">
        <div>
          <p className="eyebrow">
            {workflow.selection_only || (workflow.method && !draft)
              ? "Saved company method"
              : workflow.phase === "reusable"
                ? "Your company's method"
                : draft
                  ? "Proposed method"
                  : "Work request"}
          </p>
          <h2>
            {review?.name ??
              draft?.name ??
              workflow.trial_work?.request.outcome ??
              (workflow.selection_only || (workflow.method && !draft)
                ? "Use a saved company method"
                : (clarificationHeading ?? "Plan this work"))}
          </h2>
        </div>
        <span className="workflow-phase" role="status">
          {workflow.selection_only && workflow.phase === "drafting"
            ? "Find an applicable saved method"
            : savedWorkStatus
              ? `Work ${savedWorkStatus.replaceAll("_", " ")}`
              : completedOneOff
                ? "Work finished"
                : phaseLabel[workflow.phase]}
        </span>
      </div>
      {readState === "stale" && (
        <p className="workflow-notice">
          Showing the last confirmed version. Refresh it before another action.
        </p>
      )}
      {writingNeedsReview && (
        <div className="workflow-notice" role="status">
          <p>
            Your correction is kept from an earlier version. Review the current
            approach before applying it.
          </p>
          <button
            disabled={disabled}
            onClick={() =>
              setWriting((previous) => ({
                ...previous,
                baseRevision: workflow.revision,
              }))
            }
          >
            Use this version and keep my correction
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="workflow-notice">
          {error}
        </p>
      )}
      {!busy && phaseMessage && (
        <p className="workflow-stage-message">{phaseMessage}</p>
      )}
      {busy && pending && (
        <p role="status" className="workflow-notice">
          {pending.command.operation === "advance"
            ? "Preparing the plan for your review…"
            : pending.command.operation === "approve_trial"
              ? "Starting the reviewed trial…"
              : pending.command.operation === "save_method"
                ? "Saving the reviewed method…"
                : pending.command.operation === "cancel"
                  ? "Finishing teaching…"
                  : "Saving your correction…"}
        </p>
      )}
      {!workflow.trial_work && question && !clarificationHeading && (
        <p className="workflow-question">
          <strong>{question}</strong>
        </p>
      )}
      {!workflow.trial_work && workflow.phase !== "needs_input" && controls}
      {!workflow.trial_work && workflow.preparation_feedback?.inputs ? (
        <PreparationFields
          feedback={workflow.preparation_feedback}
          disabled={!canAnswer || disabled}
          draft={message}
          onDraft={setMessage}
          onSubmit={(values) =>
            command(
              "answer",
              { message: "Use the supplied case inputs.", values },
              true,
            )
          }
        />
      ) : (
        !workflow.trial_work && correctionForm
      )}
      {!workflow.trial_work && workflow.phase === "needs_input" && controls}
      {workflow.trial_work && (
        <WorkReceipt
          key={workflow.trial_work.request.command_id}
          initial={workflow.trial_work}
          compact
        />
      )}
      {review &&
        (workflow.trial_work ? (
          <details className="workflow-reviewed-approach">
            <summary>Reviewed approach</summary>
            {approach}
          </details>
        ) : (
          approach
        ))}
      {workflow.trial_work && question && (
        <p className="workflow-question">
          <strong>{question}</strong>
        </p>
      )}
      {workflow.feedback.length > 0 && (
        <details className="workflow-feedback">
          <summary>The plan needs a correction</summary>
          {workflow.feedback.map((item, index) => (
            <div key={`${item.path}:${index}`}>
              <p>{item.message}</p>
              <p>{item.correction}</p>
            </div>
          ))}
        </details>
      )}
      {draft && (
        <details className="workflow-details">
          <summary>Full method and sources</summary>
          <section aria-label="Workflow outcome">
            <h4>Outcome</h4>
            <p>{draft.outcome.description}</p>
            <TextList values={draft.outcome.outputs} />
          </section>
          <section aria-label="Workflow context">
            <h4>Context</h4>
            <TextList values={draft.context.applicability} />
            {draft.preparation.slots.length > 0 && (
              <>
                <p>Inputs</p>
                <ul>
                  {draft.preparation.slots.map((slot) => (
                    <li key={slot.key}>
                      {slot.key} ({slot.many ? "multiple " : ""}
                      {slot.type}
                      {slot.required ? "; required" : "; optional"})
                    </li>
                  ))}
                </ul>
              </>
            )}
            {draft.context.exclusions.length > 0 && (
              <>
                <p>Outside this method</p>
                <TextList values={draft.context.exclusions} />
              </>
            )}
            <TextList values={draft.context.required_roles} />
            <TextList values={draft.context.unknowns} />
          </section>
          <section aria-label="Workflow method">
            <h4>Method</h4>
            <ol>
              {draft.method.steps.map((step) => (
                <li key={step.key}>{step.action}</li>
              ))}
            </ol>
            <TextList
              values={draft.method.rules.map((rule) => rule.description)}
            />
          </section>
          <section aria-label="Workflow checks">
            <h4>Checks</h4>
            <TextList
              values={draft.preparation.checks.map(
                (check) => check.description,
              )}
            />
          </section>
          <section aria-label="Workflow limits">
            <h4>Limits</h4>
            <p>{draft.limits.scope}</p>
            <TextList values={draft.limits.stop_conditions} />
            <TextList values={draft.limits.escalations} />
          </section>
          {Object.keys(workflow.values).length > 0 && (
            <section aria-label="Reviewed case inputs">
              <h4>This case</h4>
              <dl>
                {Object.entries(workflow.values).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>
                      {typeof value === "string" ||
                      typeof value === "number" ||
                      typeof value === "boolean"
                        ? String(value)
                        : Array.isArray(value)
                          ? `${value.length} selected inputs`
                          : "Selected company reference"}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          {sources.length > 0 && (
            <section aria-label="Workflow sources">
              <h4>Sources</h4>
              <ul>
                {sources.map((source, index) => (
                  <li key={`${source.reference}:${index}`}>
                    <span>
                      {sourceLabel[source.kind]}
                      {source.revision ? ` · revision ${source.revision}` : ""}
                    </span>
                    {onOpenEvidence && (
                      <button
                        className="source-open"
                        onClick={() => onOpenEvidence(source.reference)}
                      >
                        Read source {index + 1}{" "}
                        <ProductIcon name="external" size={16} />
                      </button>
                    )}
                    {source.passage && (
                      <blockquote>{source.passage}</blockquote>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </details>
      )}
      {workflow.trial_work && controls}
      {workflow.trial_work && correctionForm}
      {workflow.phase === "save_review" && (
        <section className="workflow-save" aria-label="Save for future work">
          <p>
            The first trial is complete. Saving this method requires an
            independent case and your approval of its future scope.
          </p>
          {workflow.qualification_work && (
            <section aria-label="Independent case">
              <h4>Independent case</h4>
              <WorkReceipt
                key={workflow.qualification_work.request.command_id}
                initial={workflow.qualification_work}
                compact
              />
              {!["completed", "failed", "cancelled"].includes(
                workflow.qualification_status ?? "",
              ) && (
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => void refresh()}
                >
                  Refresh case status
                </button>
              )}
            </section>
          )}
          {workflow.qualification_status === "starting" && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => command("advance")}
            >
              Recover independent case
            </button>
          )}
          {workflow.qualification_issue_error && (
            <p role="alert">{workflow.qualification_issue_error}</p>
          )}
          {workflow.invoice_qualification && (
            <InvoiceQualificationComparison
              expectation={workflow.qualification_expectation}
              differences={workflow.qualification_differences}
            />
          )}
          {workflow.can_author &&
            workflow.can_promote &&
            (!workflow.qualification_status ||
              ["completed", "failed", "cancelled"].includes(
                workflow.qualification_status,
              )) &&
            (workflow.invoice_qualification ? (
              workflow.qualification_expectation ? (
                workflow.qualification_status !== "completed" && (
                  <button
                    type="button"
                    disabled={disabled || writingNeedsReview}
                    onClick={() => command("qualify_case", {})}
                  >
                    Rerun independent case
                  </button>
                )
              ) : invoiceQualification ? (
                <InvoiceQualificationForm
                  key={identity}
                  binding={invoiceQualification}
                  disabled={disabled || writingNeedsReview}
                  submit={(payload) => command("qualify_case", payload)}
                />
              ) : (
                <p>
                  The reviewed method needs a selectable invoice and report
                  output before validation.
                </p>
              )
            ) : (
              <QualificationCase
                key={identity}
                workflow={workflow}
                disabled={disabled || writingNeedsReview}
                submit={(payload) => command("qualify_case", payload)}
              />
            ))}
          <label>
            Use this method when
            <input
              value={reuseScope}
              disabled={busy || !workflow.can_author}
              maxLength={2000}
              onChange={(event) => {
                scopeEdited.current = true;
                setReuseScope(event.target.value);
              }}
            />
          </label>
          {reuseScope !== draft?.limits.scope && (
            <>
              <p>
                A different future scope needs its own method review and trial.
              </p>
              <button
                disabled={!canEdit || !reuseScope.trim()}
                onClick={() =>
                  command("revise_method", { message: reuseScope }, true)
                }
              >
                Review this future scope
              </button>
            </>
          )}
          <button
            className="workflow-primary"
            disabled={!canSave}
            onClick={() =>
              command("save_method", {
                scope: reuseScope,
                trial_work_id: workflow.trial_work_id!,
              })
            }
          >
            Use this method next time
          </button>
          {!workflow.can_promote && (
            <p>Your current role cannot publish this method for future use.</p>
          )}
        </section>
      )}
      {workflow.phase === "reusable" &&
        workflow.method &&
        canActivateStaffCases &&
        readState === "current" && (
          <StaffCaseActivation
            key={identity}
            authoringId={workflow.authoring_id}
            method={workflow.method}
          />
        )}
      {workflow.phase === "reusable" && (
        <p className="workflow-saved">
          {invoiceBinding && workflow.method
            ? `Version ${workflow.method.capability_version} is available for future invoice requests.`
            : "This exact method is available for applicable future requests. New work gets its own inputs and permissions."}
        </p>
      )}
      {pending && !busy && (
        <button
          className="workflow-primary"
          onClick={() => void send(pending.command, pending.reviewAfter)}
        >
          Retry the same action
        </button>
      )}
      {workflow.can_author &&
        !(["cancelled", "reusable"] as string[]).includes(workflow.phase) && (
          <button
            className="workflow-cancel"
            disabled={disabled}
            onClick={() => command("cancel")}
          >
            {workflow.trial_work?.status === "completed"
              ? "Keep this one-off"
              : "Cancel teaching"}
          </button>
        )}
    </section>
  );
  if (!textFirst) return fullReview;
  return (
    <section className="invoice-workflow-reply" aria-label="Invoice workflow">
      {readState === "stale" ? (
        <p role="status">
          {error || "Read the current plan before sending another instruction."}
        </p>
      ) : (
        <InvoiceWorkflowText workflow={workflow} />
      )}
      <details>
        <summary>Workflow details and controls</summary>
        {fullReview}
      </details>
    </section>
  );
}

function InvoiceWorkflowText({ workflow }: { workflow: WorkflowProjection }) {
  const comparison = workflow.invoice_comparison;
  const failed = comparison && comparison.differences.length > 0;
  const report = workflow.qualification_status
    ? !failed
      ? comparison?.report
      : undefined
    : workflow.invoice_report;
  const trialStatus = workflow.trial_work?.status;
  const stopped =
    trialStatus &&
    ["failed", "cancelled", "needs_attention", "waiting"].includes(trialStatus);
  let next: string | undefined;
  if (workflow.phase === "review")
    next =
      "Tell me to run the plan when you’re ready, or describe what you’d like to change.";
  else if (workflow.phase === "needs_input")
    next = "You can answer here in Ask.";
  else if (workflow.phase === "blocked")
    next =
      workflow.message ??
      "Open the workflow details to see what needs attention.";
  else if (
    workflow.phase === "save_review" &&
    workflow.qualification_issue_error
  )
    next = workflow.qualification_issue_error;
  else if (workflow.phase === "save_review" && failed)
    next =
      "Which of these lines should the workflow leave out or include next time?";
  else if (workflow.phase === "save_review" && comparison)
    next = "If this looks right, tell me to save it for next time.";
  else if (
    workflow.phase === "save_review" &&
    workflow.qualification_expectation &&
    !workflow.qualification_status
  )
    next =
      "Ask me to try the second invoice again. I’ll keep the result you confirmed.";
  else if (workflow.phase === "save_review" && !workflow.qualification_status)
    next = "What other invoice should we try this on?";
  else if (workflow.phase === "drafting")
    next = "You can ask me to continue preparing the plan.";

  return (
    <div aria-live="polite">
      {workflow.phase === "review" && workflow.draft && (
        <>
          <p>
            <strong>{workflow.review?.name ?? workflow.draft.name}</strong>
          </p>
          <ul>
            {workflow.draft.method.steps.map((step) => (
              <li key={step.key}>{step.action}</li>
            ))}
          </ul>
        </>
      )}
      {workflow.phase === "needs_input" && workflow.question && (
        <p>{workflow.question}</p>
      )}
      {workflow.phase === "trial" && !report && (
        <p>
          {stopped
            ? "The trial stopped before producing a verified result. Open its details to see what needs attention."
            : trialStatus === "completed"
              ? "Work is complete. Open its details to inspect the result."
              : "The reviewed invoice trial is running."}
        </p>
      )}
      {report && (
        <div>
          <p>
            <strong>{report.invoice_id}</strong> ·{" "}
            {comparison ? "Passed validation" : "Verified result"}
          </p>
          {report.rows.length ? (
            <ul>
              {report.rows.map((row) => (
                <li key={row.line_id}>
                  {row.line_id} · {row.gap} {row.unit}
                  {row.receipt_ids.length > 0 && (
                    <> · {row.receipt_ids.join(", ")}</>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p>No lines met this method’s rule.</p>
          )}
          <ArtifactDownload file={report.source}>
            Download original ERP export
          </ArtifactDownload>
        </div>
      )}
      {workflow.qualification_status &&
        ["queued", "running", "starting"].includes(
          workflow.qualification_status,
        ) && (
          <p>
            I’m testing the draft on the second invoice. I’ll compare the report
            with the result you confirmed.
          </p>
        )}
      {failed && comparison && (
        <div>
          <p>
            <strong>
              {comparison.invoice_id} didn’t match your expected result.
            </strong>
          </p>
          <ul>
            {comparison.differences.map(({ line_id, expected, actual }) => (
              <li key={line_id}>
                {line_id} · Expected{" "}
                {expected ? `${expected.gap} ${expected.unit}` : "no line"} ·
                Found {actual ? `${actual.gap} ${actual.unit}` : "no line"}
              </li>
            ))}
          </ul>
        </div>
      )}
      {workflow.phase === "reusable" && workflow.method && (
        <p>
          Method saved as version {workflow.method.capability_version}. Ask to
          run the saved method on another invoice.
        </p>
      )}
      {workflow.phase === "save_review" &&
        comparison &&
        !failed &&
        workflow.draft && (
          <p>Future use is limited to {workflow.draft.limits.scope}</p>
        )}
      {next && <p>{next}</p>}
    </div>
  );
}
