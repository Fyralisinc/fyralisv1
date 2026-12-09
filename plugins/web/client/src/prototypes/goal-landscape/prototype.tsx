import { useEffect, useRef, useState } from "react";
import type { EvidenceSource } from "../../model";
import { CitedAnswer } from "../../app/CitedAnswer";
import {
  SourceFinder,
  SourceReading,
  sourceReading,
} from "../../app/SourceReading";
import { GoalReadingPoints } from "../../app/GoalReadingPoints";
import type { LandscapeSnapshot, SavedCondition } from "./snapshot";
import { sourceSchema } from "./snapshot";
import type { Placement } from "./AdditionEditor";
import {
  AdditionEditor,
  LocalAdditionDetail,
  additionTitle,
} from "./AdditionEditor";
import {
  readAdditions,
  writeAdditions,
  newAdditionDraft,
  editAdditionDraft,
  commitAddition,
  additionError,
} from "./additions";
import type {
  AdditionDocument,
  AdditionDraft,
  LocalAddition,
} from "./additions";

function Icon({
  kind,
}: {
  kind: "arrow" | "down" | "ask" | "unknown" | "met" | "blocked" | "open";
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      aria-hidden="true"
    >
      {kind === "arrow" ? (
        <path d="m9 6 6 6-6 6" />
      ) : kind === "down" ? (
        <path d="m6 9 6 6 6-6" />
      ) : kind === "ask" ? (
        <path d="M5 5h14v10H9l-4 4V5Z" />
      ) : (
        <>
          <circle cx="12" cy="12" r="9" />
          {kind === "unknown" ? (
            <>
              <path d="M9.5 9a2.5 2.5 0 1 1 3.4 2.3c-.9.4-.9 1-.9 1.7" />
              <path d="M12 16v.1" />
            </>
          ) : kind === "met" ? (
            <path d="m8 12 3 3 5-6" />
          ) : kind === "blocked" ? (
            <path d="M8 12h8" />
          ) : null}
        </>
      )}
    </svg>
  );
}
function stateLabel(state: SavedCondition["status"]) {
  return state === "unknown"
    ? "Not yet verified"
    : state === "satisfied"
      ? "Met"
      : state === "blocked"
        ? "Blocked"
        : "Still needed";
}
function date(value?: string | null) {
  return value
    ? new Intl.DateTimeFormat("en", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(value))
    : "Date unavailable";
}
function draftKey(
  goal: LandscapeSnapshot["goals"][number],
  condition: SavedCondition,
) {
  return [
    goal.focus.goal.goal_id,
    goal.focus.goal.version_id,
    goal.focus.gap.assessment_id,
    condition.condition_id,
  ].join(":");
}
type SourceView = {
  id: string;
  title?: string;
  data?: EvidenceSource;
  error?: string;
  loading: boolean;
  origin: "check" | "assessment" | "suggestion";
};

export function GoalLandscapePrototype({
  snapshot,
}: {
  snapshot: LandscapeSnapshot;
}) {
  return (
    <GoalLandscapeSession
      key={snapshot.tenant_id + ":" + snapshot.person_id}
      snapshot={snapshot}
    />
  );
}
function GoalLandscapeSession({ snapshot }: { snapshot: LandscapeSnapshot }) {
  const initial = new URLSearchParams(window.location.search).get("goal");
  const [key, setKey] = useState(
    snapshot.goals.some((item) => item.key === initial)
      ? initial!
      : snapshot.goals[0].key,
  );
  const entry = snapshot.goals.find((item) => item.key === key)!;
  const { focus, copy } = entry;
  const { goal, gap } = focus;
  const localScope = { tenant: snapshot.tenant_id, person: snapshot.person_id };
  const [workspace, setWorkspace] = useState(() => readAdditions(localScope));
  const [localError, setLocalError] = useState(workspace.error);
  const unsavedAdditionDrafts = useRef<Record<string, AdditionDraft>>({});
  const [selectedLocal, setSelectedLocal] = useState<Record<string, string>>(
    {},
  );
  const [editorKey, setEditorKey] = useState<string | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [returnToGoal, setReturnToGoal] = useState<{
    key: string;
    id: string;
  }>();
  const localEntries = workspace.data.entries.filter(
    (item) => item.goal_id === goal.goal_id,
  );
  const localItem = localEntries.find(
    (item) => item.id === selectedLocal[goal.goal_id] && !item.archived,
  );
  const editorDraft = editorKey ? workspace.data.drafts[editorKey] : undefined;
  const goalChoices = snapshot.goals.map((item) => ({
    id: item.focus.goal.goal_id,
    key: item.key,
    title: item.copy.title,
  }));
  const currentAttachment = (item: LocalAddition) =>
    Boolean(
      item.attachment &&
      item.attachment.goal_version_id === goal.version_id &&
      item.attachment.assessment_id === gap.assessment_id &&
      gap.conditions.some(
        (condition) => condition.condition_id === item.attachment!.condition_id,
      ),
    );
  const localRoots = localEntries.filter(
    (item) =>
      !item.archived && !item.parent_item_id && !currentAttachment(item),
  );
  const placements: Placement[] = [
    {
      value: "goal",
      label: "This goal overall",
      parent_item_id: null,
      attachment: null,
    },
    ...gap.conditions.map((condition) => ({
      value: "native:" + condition.condition_id,
      label: condition.label,
      parent_item_id: null,
      attachment: {
        condition_id: condition.condition_id,
        assessment_id: gap.assessment_id,
        goal_version_id: goal.version_id,
        label: condition.label,
      },
    })),
    ...localEntries
      .filter(
        (item) =>
          !item.archived &&
          item.kind !== "action" &&
          !item.linked_goal_id &&
          item.id !== editorDraft?.editing_id,
      )
      .map((item) => ({
        value: "local:" + item.id,
        label: additionTitle(item.text),
        parent_item_id: item.id,
        attachment: null,
      })),
  ];
  if (
    editorDraft?.attachment &&
    !placements.some(
      (item) => item.value === "native:" + editorDraft.attachment!.condition_id,
    )
  )
    placements.push({
      value: "native:" + editorDraft.attachment.condition_id,
      label: "Earlier assessment — " + editorDraft.attachment.label,
      parent_item_id: null,
      attachment: editorDraft.attachment,
    });
  const currentAssessment =
    gap.freshness === "current" && goal.status === "active";
  const [selections, setSelections] = useState<Record<string, string>>({});
  const selected =
    gap.conditions.find((item) => item.condition_id === selections[key]) ??
    gap.conditions.find(
      (item) =>
        currentAssessment &&
        item.status !== "satisfied" &&
        item.interventions.some(
          (request) => request.person_id === snapshot.person_id,
        ),
    ) ??
    gap.conditions.find((item) => item.status === "blocked") ??
    gap.conditions[0];
  const [drafts, setDrafts] = useState<
    Record<string, { text: string; open: boolean }>
  >({});
  const [askDrafts, setAskDrafts] = useState<Record<string, string>>({});
  const [askOpen, setAskOpen] = useState(false);
  const [source, setSource] = useState<SourceView>();
  const [assessmentOpen, setAssessmentOpen] = useState(false);
  const [sourceQuery, setSourceQuery] = useState("");
  const sourceGeneration = useRef(0);
  const sourceOpener = useRef<HTMLElement | null>(null);
  const sourceScroll = useRef(0);
  const sourceHeading = useRef<HTMLHeadingElement>(null);
  const assessmentHeading = useRef<HTMLHeadingElement>(null);
  const assessmentLauncher = useRef<HTMLButtonElement>(null);
  const assessmentScroll = useRef(0);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const followupInput = useRef<HTMLTextAreaElement>(null);
  const askInput = useRef<HTMLTextAreaElement>(null);
  const askLauncher = useRef<HTMLButtonElement>(null);
  const dock = useRef<HTMLElement>(null);
  const workRegion = useRef<HTMLElement>(null);
  const activeDraftKey = selected ? draftKey(entry, selected) : "";
  const privateDraft = drafts[activeDraftKey];
  const unsent =
    Object.values(drafts).some((item) => item.text.trim()) ||
    Object.values(askDrafts).some((item) => item.trim()) ||
    Object.values(unsavedAdditionDrafts.current).some((item) =>
      item.text.trim(),
    );
  useEffect(() => {
    if (!unsent) return;
    const preserve = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", preserve);
    return () => window.removeEventListener("beforeunload", preserve);
  }, [unsent]);
  useEffect(() => {
    const el = dock.current;
    if (!el) return;
    const update = () =>
      document.documentElement.style.setProperty(
        "--landscape-dock-height",
        el.getBoundingClientRect().height + "px",
      );
    update();
    const observer =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(update)
        : undefined;
    observer?.observe(el);
    return () => {
      observer?.disconnect();
      document.documentElement.style.removeProperty("--landscape-dock-height");
    };
  }, [askOpen]);
  useEffect(() => {
    if (askOpen) askInput.current?.focus({ preventScroll: true });
  }, [askOpen, key]);
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setAskOpen(true);
      }
      if (event.key === "Escape" && askOpen) closeAsk();
    };
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [askOpen]);
  useEffect(() => {
    const restore = () => {
      const requested = new URLSearchParams(window.location.search).get("goal");
      if (snapshot.goals.some((item) => item.key === requested))
        setKey(requested!);
      setSource(undefined);
      setAssessmentOpen(false);
      setEditorOpen(false);
      setEditorKey(null);
      setReturnToGoal(undefined);
      setSourceQuery("");
      sourceGeneration.current++;
    };
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [snapshot]);
  function closeAsk() {
    setAskOpen(false);
    requestAnimationFrame(() =>
      askLauncher.current?.focus({ preventScroll: true }),
    );
  }
  const requests = currentAssessment
    ? gap.conditions.flatMap((check) =>
        check.interventions
          .filter(
            (item) =>
              item.person_id === snapshot.person_id &&
              check.status !== "satisfied",
          )
          .map((item) => ({ ...item, conditionId: check.condition_id })),
      )
    : [];
  const waiting = snapshot.waiting.filter(
    (item) =>
      item.user_object_id === snapshot.person_id &&
      item.blocking_goal_ids.includes(goal.goal_id),
  );
  const changeGoal = (next: string) => {
    setKey(next);
    setSource(undefined);
    setAssessmentOpen(false);
    setEditorOpen(false);
    setEditorKey(null);
    setReturnToGoal(undefined);
    setSourceQuery("");
    sourceGeneration.current++;
    const url = new URL(window.location.href);
    url.searchParams.set("goal", next);
    window.history.pushState({}, "", url.pathname + url.search);
  };
  const select = (condition: SavedCondition) => {
    setSelections((current) => ({ ...current, [key]: condition.condition_id }));
    setSource(undefined);
    setAssessmentOpen(false);
    setEditorOpen(false);
    setSelectedLocal((current) => ({ ...current, [goal.goal_id]: "" }));
    setSourceQuery("");
    sourceGeneration.current++;
    requestAnimationFrame(() => {
      detailHeading.current?.focus({ preventScroll: true });
      detailHeading.current?.scrollIntoView?.({
        block: window.innerWidth <= 760 ? "start" : "nearest",
      });
    });
  };
  const openSource = async (
    id: string,
    context?: { title?: string },
    keepOrigin = false,
    origin: SourceView["origin"] = "check",
  ) => {
    const generation = ++sourceGeneration.current;
    if (!keepOrigin) {
      sourceOpener.current = document.activeElement as HTMLElement;
      sourceScroll.current = window.scrollY;
    }
    setSourceQuery("");
    setSource({ id, title: context?.title, loading: true, origin });
    requestAnimationFrame(() => {
      sourceHeading.current?.focus({ preventScroll: true });
      sourceHeading.current?.scrollIntoView?.({ block: "start" });
    });
    try {
      const response = await fetch("/api/evidence/" + encodeURIComponent(id));
      if (!response.ok)
        throw new Error(
          response.status === 403
            ? "This source is no longer available to this reader."
            : "The saved source could not be loaded.",
        );
      const data = sourceSchema.parse(await response.json());
      if (data.evidence_id !== id)
        throw new Error("The source response did not match this reference.");
      if (generation === sourceGeneration.current)
        setSource({ id, title: context?.title, data, loading: false, origin });
    } catch (error) {
      if (generation === sourceGeneration.current)
        setSource({
          id,
          title: context?.title,
          loading: false,
          origin,
          error:
            error instanceof Error
              ? error.message
              : "The saved source could not be loaded.",
        });
    }
  };
  const closeSource = () => {
    sourceGeneration.current++;
    setSource(undefined);
    setSourceQuery("");
    requestAnimationFrame(() => {
      window.scrollTo?.({ top: sourceScroll.current, behavior: "instant" });
      if (
        sourceOpener.current?.isConnected &&
        !sourceOpener.current.closest("[hidden]")
      )
        sourceOpener.current.focus({ preventScroll: true });
      else
        (assessmentOpen ? assessmentHeading : detailHeading).current?.focus({
          preventScroll: true,
        });
    });
  };
  const openAssessment = () => {
    assessmentScroll.current = window.scrollY;
    sourceGeneration.current++;
    setSource(undefined);
    setSourceQuery("");
    setAssessmentOpen(true);
    setEditorOpen(false);
    requestAnimationFrame(() => {
      assessmentHeading.current?.focus({ preventScroll: true });
      assessmentHeading.current?.scrollIntoView?.({
        block: window.innerWidth <= 760 ? "start" : "nearest",
      });
    });
  };
  const closeAssessment = () => {
    setAssessmentOpen(false);
    requestAnimationFrame(() => {
      window.scrollTo?.({ top: assessmentScroll.current, behavior: "instant" });
      assessmentLauncher.current?.focus({ preventScroll: true });
    });
  };
  const persistLocal = (next: AdditionDocument, keepDraftOnFailure = false) => {
    if (workspace.blocked) {
      if (keepDraftOnFailure) setWorkspace({ ...workspace, data: next });
      setLocalError(workspace.error);
      return false;
    }
    try {
      const data = writeAdditions(localScope, next);
      unsavedAdditionDrafts.current = {};
      setWorkspace({ data, blocked: false, error: "" });
      setLocalError("");
      return true;
    } catch (error) {
      if (keepDraftOnFailure) setWorkspace({ ...workspace, data: next });
      setLocalError(additionError(error));
      return false;
    }
  };
  const updateAdditionDraft = (draft: AdditionDraft, targetKey = editorKey) => {
    if (targetKey) {
      const saved = persistLocal(
        {
          ...workspace.data,
          drafts: { ...workspace.data.drafts, [targetKey]: draft },
        },
        true,
      );
      if (!saved) unsavedAdditionDrafts.current[targetKey] = draft;
    }
  };
  const beginAddition = (
    parent: LocalAddition | null = null,
    editing = false,
  ) => {
    const targetKey =
      editing && parent
        ? "edit:" + parent.id
        : parent
          ? goal.goal_id + ":under:" + parent.id
          : goal.goal_id;
    const draft =
      workspace.data.drafts[targetKey] ??
      (editing && parent
        ? editAdditionDraft(parent)
        : {
            ...newAdditionDraft(parent?.id ?? null),
            kind:
              parent && parent.kind !== "goal"
                ? ("action" as const)
                : ("requirement" as const),
          });
    setEditorKey(targetKey);
    if (!workspace.data.drafts[targetKey])
      updateAdditionDraft(draft, targetKey);
    setEditorOpen(true);
    setAssessmentOpen(false);
    setSource(undefined);
    sourceGeneration.current++;
  };
  const showLocal = (id: string) => {
    setSelectedLocal((current) => ({ ...current, [goal.goal_id]: id }));
    setEditorOpen(false);
    setAssessmentOpen(false);
    setSource(undefined);
    sourceGeneration.current++;
    workRegion.current?.scrollIntoView?.({ block: "nearest" });
    requestAnimationFrame(() =>
      document
        .getElementById("lp-local-detail-heading")
        ?.focus({ preventScroll: true }),
    );
  };
  const closeLocalEditor = () => {
    setEditorOpen(false);
    requestAnimationFrame(() =>
      document.getElementById("lp-add-missing")?.focus({ preventScroll: true }),
    );
  };
  const saveAddition = () => {
    if (!editorDraft || !editorKey) return;
    if (
      editorDraft.editing_id &&
      editorDraft.kind === "goal" &&
      editorDraft.linked_goal_id &&
      localEntries.some(
        (item) =>
          item.parent_item_id === editorDraft.editing_id && !item.archived,
      )
    ) {
      setLocalError(
        "Move or remove supporting additions before linking an existing goal.",
      );
      return;
    }
    if (
      editorDraft.editing_id &&
      editorDraft.kind === "action" &&
      localEntries.some(
        (item) =>
          item.parent_item_id === editorDraft.editing_id && !item.archived,
      )
    ) {
      setLocalError(
        "Move or remove the supporting additions before turning this into an action.",
      );
      return;
    }
    if (
      editorDraft.kind === "goal" &&
      editorDraft.linked_goal_id &&
      !goalChoices.some(
        (item) =>
          item.id === editorDraft.linked_goal_id && item.id !== goal.goal_id,
      )
    ) {
      setLocalError("Choose an available saved goal or a new goal draft.");
      return;
    }
    try {
      const next = commitAddition(workspace.data, editorDraft, goal, editorKey);
      if (persistLocal(next)) showLocal(editorDraft.id);
      else unsavedAdditionDrafts.current[editorKey] = editorDraft;
    } catch (error) {
      setLocalError(additionError(error));
    }
  };
  const archiveAddition = (item: LocalAddition, archived: boolean) => {
    if (!archived) {
      let parentId = item.parent_item_id;
      while (parentId) {
        const parent = localEntries.find((entry) => entry.id === parentId);
        if (parent?.archived) {
          setLocalError(
            "Restore the parent addition first, then restore this item.",
          );
          return;
        }
        parentId = parent?.parent_item_id ?? null;
      }
    }
    if (
      persistLocal({
        ...workspace.data,
        entries: workspace.data.entries.map((entry) =>
          entry.id === item.id ? { ...entry, archived } : entry,
        ),
      })
    ) {
      if (archived) {
        setSelectedLocal((current) => ({ ...current, [goal.goal_id]: "" }));
        requestAnimationFrame(() =>
          document
            .getElementById("lp-requirements-heading")
            ?.focus({ preventScroll: true }),
        );
      } else showLocal(item.id);
    }
  };
  const localRows = (items: LocalAddition[]) =>
    items.map((item) => (
      <button
        key={item.id}
        className="lp-local-row"
        aria-current={
          !assessmentOpen && !editorOpen && localItem?.id === item.id
            ? "true"
            : undefined
        }
        onClick={() => showLocal(item.id)}
      >
        <span>
          <strong>{additionTitle(item.text)}</strong>
          <small>
            {item.kind === "requirement"
              ? "Your requirement · Not assessed"
              : item.kind === "goal"
                ? `${item.relation === "required" ? "Required" : "Helpful"} goal · Preview only`
                : "Your action idea · Unassigned"}
          </small>
        </span>
        <Icon kind="arrow" />
      </button>
    ));
  const links = (ids: string[]) => (
    <div className="lp-source-links">
      {[...new Set(ids)].map((id, index) => (
        <button key={id} onClick={() => void openSource(id)}>
          Read source{ids.length > 1 ? " " + (index + 1) : ""}
          <Icon kind="arrow" />
        </button>
      ))}
    </div>
  );
  const next = focus.latest_next;
  const recommendation = next?.answer?.goal_next.recommendation;
  const targets =
    next?.goal_id === goal.goal_id &&
    next.goal_version_id === goal.version_id &&
    next.gap_assessment_id === gap.assessment_id &&
    recommendation &&
    recommendation.type !== "question"
      ? (recommendation.target_condition_ids ?? []).filter((id) =>
          gap.conditions.some((item) => item.condition_id === id),
        )
      : [];

  return (
    <div className="landscape-prototype">
      <div className="lp-preview">
        <span>Read-only prototype</span>
        <details>
          <summary>About this preview</summary>
          <p>
            Saved {date(snapshot.captured_at)}. Overview wording is curated for
            design review and is bound to unchanged saved assessments. Full
            original wording, requests and sources remain available. New
            answers, company changes and sends are disabled. Follow-up and Ask
            writing stay in this preview’s memory. New additions and their
            drafts are saved only in this browser; existing app drafts are
            untouched.
          </p>
        </details>
      </div>
      <header className="lp-topbar">
        <a
          className="lp-brand"
          href={"/?goal=" + snapshot.goals[0].key}
          onClick={(event) => {
            if (
              !event.metaKey &&
              !event.ctrlKey &&
              !event.shiftKey &&
              !event.altKey
            ) {
              event.preventDefault();
              changeGoal(snapshot.goals[0].key);
            }
          }}
          aria-label="Fyralis prototype home"
        >
          <span>F</span>
          <strong>Fyralis</strong>
          <small>{snapshot.company_name}</small>
        </a>
        <label className="lp-goal-picker">
          Saved goal
          <select
            aria-label="Choose a saved goal"
            value={key}
            onChange={(event) => changeGoal(event.target.value)}
          >
            {snapshot.goals.map((item) => (
              <option key={item.key} value={item.key}>
                {item.copy.title}
              </option>
            ))}
          </select>
        </label>
      </header>
      <main className="lp-main">
        {returnToGoal && (
          <button
            className="lp-return-goal"
            onClick={() => {
              const back = returnToGoal;
              const target = snapshot.goals.find(
                (item) => item.key === back.key,
              )!;
              changeGoal(back.key);
              setSelectedLocal((current) => ({
                ...current,
                [target.focus.goal.goal_id]: back.id,
              }));
            }}
          >
            ← Back to{" "}
            {
              snapshot.goals.find((item) => item.key === returnToGoal.key)?.copy
                .title
            }
          </button>
        )}
        <header className="lp-goal-header">
          <div className="lp-title">
            <h1>{copy.title}</h1>
            {goal.standing !== "declared" && (
              <span className="lp-standing">Proposed goal</span>
            )}
          </div>
          <ul className="lp-goal-context" aria-label="Goal context">
            {copy.orientation_points.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </header>
        <section className="lp-overview" aria-label="Goal at a glance">
          <h2 className="lp-situation">{copy.situation}</h2>
          <p className="lp-context">{copy.context}</p>
          <section className="lp-your-part" aria-label="Your part">
            <h3>Your part</h3>
            {requests.length || waiting.length ? (
              <>
                <p className="lp-input-count">
                  {requests.length + waiting.length} saved{" "}
                  {requests.length + waiting.length === 1
                    ? "request needs"
                    : "requests need"}{" "}
                  your input
                </p>
                {requests.map((request, index) => {
                  const check = gap.conditions.find(
                    (item) => item.condition_id === request.conditionId,
                  )!;
                  return (
                    <button
                      className="lp-personal-request"
                      key={request.conditionId + ":" + index}
                      onClick={() => select(check)}
                    >
                      <span>{request.action}</span>
                      <Icon kind="arrow" />
                    </button>
                  );
                })}
                {waiting.map((item) => (
                  <article key={item.item_id} className="lp-waiting-request">
                    <h3>{item.title}</h3>
                    <p>{item.required_input || item.why}</p>
                    <details>
                      <summary>
                        Request context
                        <Icon kind="down" />
                      </summary>
                      <p>{item.why}</p>
                      <small>
                        Saved {item.type} request · review only in this
                        prototype
                      </small>
                    </details>
                  </article>
                ))}
              </>
            ) : (
              <p>No input is requested from you in this snapshot.</p>
            )}
          </section>
          <div className="lp-reading-meta">
            <span>
              Proposed overview · Assessed {date(gap.assessed_at)}
              {gap.freshness !== "current" ? " · " + gap.freshness : ""}
            </span>
            <span className="lp-coverage">
              <Icon kind="unknown" />
              Limited evidence
            </span>
            <button
              ref={assessmentLauncher}
              className="lp-assessment-trigger"
              aria-expanded={assessmentOpen}
              aria-controls="lp-assessment-detail"
              onClick={openAssessment}
            >
              How we know
              <Icon kind="arrow" />
            </button>
          </div>
        </section>
        <section
          className="lp-workspace"
          aria-label="Goal checks and detail"
          ref={workRegion}
        >
          <nav className="lp-checks" aria-label="Goal requirements">
            <h2 id="lp-requirements-heading" tabIndex={-1}>
              What this goal needs
            </h2>
            {gap.conditions.map((condition) => (
              <button
                key={condition.condition_id}
                data-status={condition.status}
                data-native-condition={condition.condition_id}
                aria-current={
                  !assessmentOpen &&
                  !editorOpen &&
                  !localItem &&
                  selected?.condition_id === condition.condition_id
                    ? "true"
                    : undefined
                }
                aria-controls="lp-check-detail"
                onClick={() => select(condition)}
              >
                <Icon
                  kind={
                    condition.status === "unknown"
                      ? "unknown"
                      : condition.status === "satisfied"
                        ? "met"
                        : condition.status === "blocked"
                          ? "blocked"
                          : "open"
                  }
                />
                <span>
                  <strong>{condition.label}</strong>
                  <small>
                    {stateLabel(condition.status)}
                    {currentAssessment &&
                    condition.status !== "satisfied" &&
                    condition.interventions.some(
                      (item) => item.person_id === snapshot.person_id,
                    )
                      ? " · Input requested"
                      : ""}
                    {drafts[draftKey(entry, condition)]?.text.trim()
                      ? " · Draft kept"
                      : ""}
                  </small>
                </span>
                <Icon kind="arrow" />
              </button>
            ))}
            {localRows(localRoots)}
            <div className="lp-add-control">
              <button id="lp-add-missing" onClick={() => beginAddition()}>
                Add something missing
              </button>
              {workspace.data.drafts[goal.goal_id]?.text.trim() && (
                <small>Draft kept</small>
              )}
            </div>
            {localEntries.some((item) => item.archived) && (
              <details className="lp-removed-additions">
                <summary>
                  Removed additions (
                  {localEntries.filter((item) => item.archived).length})
                </summary>
                {localEntries
                  .filter((item) => item.archived)
                  .map((item) => (
                    <button
                      key={item.id}
                      onClick={() => archiveAddition(item, false)}
                    >
                      Restore {additionTitle(item.text)}
                    </button>
                  ))}
              </details>
            )}
          </nav>
          <div className="lp-detail" id="lp-check-detail">
            {localError && (
              <div className="lp-local-notice">
                {(!editorOpen || !editorDraft) && (
                  <p role="alert">{localError}</p>
                )}
                <button
                  className="lp-text-button"
                  onClick={() => {
                    const loaded = readAdditions(localScope);
                    if (loaded.blocked) {
                      setLocalError(loaded.error);
                      return;
                    }
                    const drafts = { ...loaded.data.drafts };
                    for (const [draftKey, pending] of Object.entries(
                      unsavedAdditionDrafts.current,
                    )) {
                      const draft =
                        !pending.editing_id &&
                        loaded.data.entries.some(
                          (item) => item.id === pending.id,
                        )
                          ? { ...pending, id: crypto.randomUUID() }
                          : pending;
                      drafts[draftKey] = draft;
                      unsavedAdditionDrafts.current[draftKey] = draft;
                    }
                    if (editorKey && drafts[editorKey])
                      drafts[editorKey] = {
                        ...drafts[editorKey],
                        step: "write",
                      };
                    setWorkspace({
                      ...loaded,
                      data: { ...loaded.data, drafts },
                    });
                    setLocalError("");
                  }}
                >
                  Retry saved additions
                </button>
              </div>
            )}
            {editorOpen && editorDraft && (
              <div hidden={Boolean(source) || assessmentOpen}>
                <AdditionEditor
                  draft={editorDraft}
                  onDraft={updateAdditionDraft}
                  onSave={saveAddition}
                  onClose={closeLocalEditor}
                  goals={goalChoices.filter((item) => item.id !== goal.goal_id)}
                  placements={placements}
                  error={localError}
                />
              </div>
            )}
            {localItem && (
              <div hidden={Boolean(source) || assessmentOpen || editorOpen}>
                <LocalAdditionDetail
                  item={localItem}
                  children={localEntries.filter(
                    (item) =>
                      !item.archived && item.parent_item_id === localItem.id,
                  )}
                  goals={goalChoices}
                  versionId={goal.version_id}
                  attachmentCurrent={currentAttachment(localItem)}
                  backLabel={
                    localItem.parent_item_id
                      ? additionTitle(
                          localEntries.find(
                            (item) => item.id === localItem.parent_item_id,
                          )?.text ?? "goal requirements",
                        )
                      : "goal requirements"
                  }
                  onEdit={() => beginAddition(localItem, true)}
                  onRemove={() => archiveAddition(localItem, true)}
                  onAdd={() => beginAddition(localItem)}
                  onOpen={showLocal}
                  onOpenGoal={(targetKey) => {
                    const back = { key, id: localItem.id };
                    changeGoal(targetKey);
                    setReturnToGoal(back);
                  }}
                  onBack={() => {
                    if (localItem.parent_item_id)
                      showLocal(localItem.parent_item_id);
                    else {
                      setSelectedLocal((current) => ({
                        ...current,
                        [goal.goal_id]: "",
                      }));
                      requestAnimationFrame(() =>
                        document
                          .getElementById("lp-requirements-heading")
                          ?.focus({ preventScroll: true }),
                      );
                    }
                  }}
                />
              </div>
            )}
            {source && (
              <section
                className="lp-source-reader"
                aria-label="Original source"
              >
                <button className="lp-back" onClick={closeSource}>
                  ← Back to{" "}
                  {source.origin === "assessment"
                    ? "How we know"
                    : source.origin === "suggestion"
                      ? "saved suggestion"
                      : (selected?.label ?? "goal")}
                </button>
                <h2 ref={sourceHeading} tabIndex={-1}>
                  {source.data
                    ? sourceReading(source.data).title
                    : (source.title ?? "Original source")}
                </h2>
                {source.loading ? (
                  <p role="status">Reading the saved original…</p>
                ) : source.error ? (
                  <div role="alert">
                    <p>{source.error}</p>
                    <button
                      onClick={() =>
                        void openSource(
                          source.id,
                          undefined,
                          true,
                          source.origin,
                        )
                      }
                    >
                      Try source again
                    </button>
                  </div>
                ) : (
                  source.data && (
                    <>
                      <small>
                        {date(source.data.source_created_at)} ·{" "}
                        {source.data.kind}
                      </small>
                      <SourceFinder
                        text={source.data.content}
                        query={sourceQuery}
                        onQuery={setSourceQuery}
                      >
                        <SourceReading text={source.data.content} />
                      </SourceFinder>
                    </>
                  )
                )}
              </section>
            )}
            <section
              key={key + ":" + gap.assessment_id}
              className="lp-assessment-reader"
              id="lp-assessment-detail"
              aria-label="How we know"
              hidden={!assessmentOpen || Boolean(source)}
            >
              <button className="lp-back" onClick={closeAssessment}>
                ← Back to overview
              </button>
              <h2 ref={assessmentHeading} tabIndex={-1}>
                How we know
              </h2>
              <p className="lp-coverage-notice">{copy.coverage_notice}</p>
              {gap.answer?.coverage_statement && (
                <details>
                  <summary>
                    Full coverage statement
                    <Icon kind="down" />
                  </summary>
                  <p>{gap.answer.coverage_statement}</p>
                </details>
              )}
              <h3>Original saved assessment</h3>
              <p className="lp-native-position">{gap.brief?.position}</p>
              <CitedAnswer
                segments={gap.answer?.segments}
                fallback={gap.text}
                onOpenEvidence={(id, context) =>
                  openSource(id, context, false, "assessment")
                }
              />
              <details className="lp-original-goal">
                <summary>
                  Original goal definition
                  <Icon kind="down" />
                </summary>
                <GoalReadingPoints text={goal.desired_state} />
              </details>
            </section>
            <div
              hidden={
                Boolean(source) ||
                assessmentOpen ||
                editorOpen ||
                Boolean(localItem)
              }
            >
              {selected ? (
                <section aria-label={selected.label}>
                  <div className="lp-detail-heading">
                    <span
                      className="lp-detail-state"
                      data-status={selected.status}
                    >
                      <Icon
                        kind={
                          selected.status === "unknown"
                            ? "unknown"
                            : selected.status === "satisfied"
                              ? "met"
                              : selected.status === "blocked"
                                ? "blocked"
                                : "open"
                        }
                      />
                      {stateLabel(selected.status)}
                    </span>
                    <h2 ref={detailHeading} tabIndex={-1}>
                      {selected.label}
                    </h2>
                  </div>
                  <GoalReadingPoints text={selected.summary} />
                  {copy.scope_notes?.[selected.condition_id] && (
                    <p className="lp-scope-note">
                      {copy.scope_notes[selected.condition_id]}
                    </p>
                  )}
                  {selected.interventions.map((item, index) => (
                    <div
                      className="lp-clarification"
                      key={item.person_id + ":" + index}
                    >
                      <h3>
                        {currentAssessment &&
                        selected.status !== "satisfied" &&
                        item.person_id === snapshot.person_id
                          ? "Your saved request"
                          : item.person_id === snapshot.person_id
                            ? "Earlier recorded request"
                            : "Suggested clarification"}
                      </h3>
                      <p>{item.action}</p>
                      <small>
                        {currentAssessment &&
                        selected.status !== "satisfied" &&
                        item.person_id === snapshot.person_id
                          ? "Your input is requested; nothing is sent by this preview."
                          : item.person_id === snapshot.person_id
                            ? "Recorded context; it is not presented as a current request."
                            : "Suggestion only · contact name unavailable in this snapshot."}
                      </small>
                      <details>
                        <summary>
                          Why this could help
                          <Icon kind="down" />
                        </summary>
                        <p>{item.reason}</p>
                        <p>{item.intended_effect}</p>
                        <p>{item.priority_reason}</p>
                        {links(item.evidence_ids)}
                      </details>
                    </div>
                  ))}
                  {focus.workstreams
                    .filter(
                      (work) =>
                        work.goal_id === goal.goal_id &&
                        (work.target_condition_ids.includes(
                          selected.condition_id,
                        ) ||
                          focus.execution_coverage.some(
                            (item) =>
                              item.gap_condition_id === selected.condition_id &&
                              item.workstream_ids.includes(work.workstream_id),
                          )),
                    )
                    .map((work) => (
                      <details
                        className="lp-linked-work"
                        key={work.workstream_id}
                      >
                        <summary>
                          {work.title} · {work.status}
                          <Icon kind="down" />
                        </summary>
                        <p>{work.summary}</p>
                        <small>
                          Recorded work; check completion is assessed
                          separately.
                        </small>
                      </details>
                    ))}
                  {localEntries.some(
                    (item) =>
                      !item.archived &&
                      !item.parent_item_id &&
                      currentAttachment(item) &&
                      item.attachment?.condition_id === selected.condition_id,
                  ) && (
                    <section
                      className="lp-local-children"
                      aria-label="Your supporting additions"
                    >
                      <h3>Your additions here</h3>
                      {localRows(
                        localEntries.filter(
                          (item) =>
                            !item.archived &&
                            !item.parent_item_id &&
                            currentAttachment(item) &&
                            item.attachment?.condition_id ===
                              selected.condition_id,
                        ),
                      )}
                    </section>
                  )}
                  {links(selected.evidence_ids)}
                  {selected.status !== "satisfied" && (
                    <div className="lp-draft">
                      <button
                        className="lp-draft-trigger"
                        aria-expanded={Boolean(privateDraft?.open)}
                        onClick={() => {
                          const opening = !privateDraft?.open;
                          setDrafts((current) => ({
                            ...current,
                            [activeDraftKey]: {
                              text:
                                current[activeDraftKey]?.text ??
                                selected.interventions[0]?.action ??
                                "",
                              open: !current[activeDraftKey]?.open,
                            },
                          }));
                          if (opening)
                            requestAnimationFrame(() =>
                              followupInput.current?.focus(),
                            );
                        }}
                      >
                        {privateDraft?.open
                          ? "Close draft"
                          : privateDraft?.text.trim()
                            ? "Continue your draft"
                            : "Draft a follow-up"}
                        <Icon kind="arrow" />
                      </button>
                      <small>Private · nothing is sent</small>
                      {privateDraft?.open && (
                        <label>
                          Follow-up message
                          <textarea
                            ref={followupInput}
                            aria-label="Follow-up message"
                            rows={5}
                            value={privateDraft.text}
                            onChange={(event) =>
                              setDrafts((current) => ({
                                ...current,
                                [activeDraftKey]: {
                                  text: event.target.value,
                                  open: true,
                                },
                              }))
                            }
                          />
                          <span>
                            Kept while you explore this preview. Copy it before
                            closing the tab.
                          </span>
                        </label>
                      )}
                    </div>
                  )}
                </section>
              ) : (
                <p>
                  No assessment items are recorded in this snapshot. You can add
                  what is missing.
                </p>
              )}
            </div>
          </div>
        </section>
        {recommendation && (
          <details className="lp-recommendation">
            <summary>
              {next?.freshness === "historical"
                ? "Earlier suggestion"
                : "Saved suggestion"}
              <Icon kind="down" />
            </summary>
            <h2>
              {recommendation.type === "question"
                ? recommendation.question
                : recommendation.type === "action"
                  ? recommendation.statement
                  : recommendation.desired_state}
            </h2>
            <p>{recommendation.rationale}</p>
            {recommendation.type === "action" && (
              <p>{recommendation.intended_effect}</p>
            )}
            {recommendation.type === "action" && recommendation.constraints && (
              <p>{recommendation.constraints}</p>
            )}
            {targets.length > 0 && (
              <div>
                <h3>Requirements this could help advance</h3>
                {targets.map((id) => {
                  const c = gap.conditions.find(
                    (item) => item.condition_id === id,
                  )!;
                  return (
                    <button
                      key={id}
                      onClick={() => {
                        select(c);
                        workRegion.current?.scrollIntoView?.({
                          block: "start",
                        });
                      }}
                    >
                      {c.label}
                      <Icon kind="arrow" />
                    </button>
                  );
                })}
              </div>
            )}
            <small>
              {next?.freshness === "historical"
                ? "Historical proposal. It is not adopted or available for action in this preview."
                : "Saved proposal. No adoption or execution is available in this read-only preview."}
            </small>
            {next?.answer && (
              <details className="lp-proposal-evidence">
                <summary>
                  Original suggestion & evidence
                  <Icon kind="down" />
                </summary>
                {next.answer.coverage_statement && (
                  <p>{next.answer.coverage_statement}</p>
                )}
                <CitedAnswer
                  segments={next.answer.segments}
                  fallback={next.answer.rendered_text}
                  onOpenEvidence={(id, context) =>
                    openSource(id, context, false, "suggestion")
                  }
                />
              </details>
            )}
          </details>
        )}
      </main>
      <footer className="lp-ask-dock" ref={dock}>
        {askOpen ? (
          <div className="lp-ask-expanded">
            <div>
              <strong>Ask Fyralis</strong>
              <button aria-label="Close Ask Fyralis" onClick={closeAsk}>
                Close
              </button>
            </div>
            <p>About {copy.title}</p>
            <textarea
              ref={askInput}
              aria-label="Ask Fyralis"
              rows={3}
              placeholder="Keep a question here while you explore…"
              value={askDrafts[key] ?? ""}
              onChange={(event) =>
                setAskDrafts((current) => ({
                  ...current,
                  [key]: event.target.value,
                }))
              }
            />
            <small>
              New answers are disabled in this read-only preview. Your writing
              is kept for this goal.
            </small>
          </div>
        ) : (
          <button
            ref={askLauncher}
            className="lp-ask-launcher"
            onClick={() => setAskOpen(true)}
          >
            <Icon kind="ask" />
            <span>
              <strong>Ask Fyralis</strong>
              <small>
                {askDrafts[key]?.trim() ? "Draft kept · " : ""}
                {copy.title}
              </small>
            </span>
            <span className="lp-shortcut">⌘ K</span>
          </button>
        )}
      </footer>
    </div>
  );
}
