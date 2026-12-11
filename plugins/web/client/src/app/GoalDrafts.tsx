import {
  createContext,
  useContext,
  useState,
  useEffect,
  useRef,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import {
  goalReplies,
  assignmentDraftKey,
  assignmentDraftRecovery,
  type PrivateDrafts,
  type DraftRecovery,
  type PrivateDraftEntry,
} from "./goalReplies";
import type { GoalSummary, GapRead } from "../model";
import {
  api,
  ApiError,
  assignmentDraftThreadPrefix,
  currentSessionVersion,
  type PrivateGoalWriting,
} from "../api/client";

type SaveStatus = {
  state: "saving" | "saved" | "failed" | "conflict";
  other?: PrivateGoalWriting;
};
const durableKey = (key: string) =>
  key.startsWith("follow-up:") || key.startsWith("recommendation:");

type Drafts = PrivateDrafts;
const GoalDrafts = createContext<{
  scope: string | null;
  drafts: Drafts;
  setDrafts: Dispatch<SetStateAction<Drafts>>;
  status: Map<string, SaveStatus>;
  retry: (key: string, replace?: boolean) => void;
  discard: (key: string) => Promise<void>;
  loadFailed: boolean;
  retryLoad: () => void;
} | null>(null);

// Company text never enters browser storage. The demo keeps only its assignment draft ID there.
export function GoalDraftProvider({
  children,
  owner,
  scope = null,
  persistAssignment = false,
}: {
  children: ReactNode;
  owner?: string;
  scope?: string | null;
  persistAssignment?: boolean;
}) {
  const [drafts, setDrafts] = useState<Drafts>(() => new Map());
  const [status, setStatus] = useState(new Map<string, SaveStatus>());
  const [ready, setReady] = useState(!owner);
  const [tick, setTick] = useState(0);
  const [loadTick, setLoadTick] = useState(0);
  const [loadFailed, setLoadFailed] = useState(false);
  const [assignmentReady, setAssignmentReady] = useState(!persistAssignment);
  const assignmentThread = useRef<{ id: string; revision: number } | undefined>(
    undefined,
  );
  const assignmentPointer = `fyralis:assignment-draft:${owner}`;
  const records = useRef(new Map<string, PrivateGoalWriting>());
  const signatures = useRef(new Map<string, string>());
  const attempted = useRef(new Map<string, string>());
  const busy = useRef(new Set<string>());
  const current = useRef(drafts);
  current.current = drafts;
  const alive = useRef(true);
  const epoch = useRef(currentSessionVersion());
  const valid = () =>
    alive.current && epoch.current === currentSessionVersion();
  const setSaveStatus = (key: string, value: SaveStatus) => {
    if (valid()) setStatus((all) => new Map(all).set(key, value));
  };
  useEffect(() => {
    alive.current = true;
    setLoadFailed(false);
    if (owner)
      void api
        .privateGoalWriting()
        .then((result) => {
          if (!valid()) return;
          for (const record of result.drafts) {
            records.current.set(record.key, record);
            signatures.current.set(record.key, JSON.stringify(record.value));
            const local = current.current.get(record.key);
            if (
              local &&
              record.value !== null &&
              JSON.stringify(local.value) !== JSON.stringify(record.value)
            )
              setSaveStatus(record.key, { state: "conflict", other: record });
          }
          setDrafts((all) => {
            const next = new Map(all);
            for (const record of result.drafts)
              if (
                record.value !== null &&
                record.recovery &&
                !next.has(record.key)
              )
                next.set(record.key, {
                  value: record.value,
                  recovery: record.recovery,
                  unsaved: true,
                  persisted: true,
                  revision: 0,
                });
            return next;
          });
          setReady(true);
        })
        .catch(() => {
          if (valid()) {
            setReady(true);
            setLoadFailed(true);
          }
        });
    return () => {
      alive.current = false;
    };
  }, [owner, loadTick]);
  useEffect(() => {
    if (!owner || !persistAssignment) return;
    let id: string | null;
    try {
      id = localStorage.getItem(assignmentPointer);
    } catch {
      setSaveStatus(assignmentDraftKey, { state: "failed" });
      return;
    }
    if (!id?.startsWith(assignmentDraftThreadPrefix)) {
      setAssignmentReady(true);
      return;
    }
    void api
      .askDraft(id)
      .then((record) => {
        if (!valid()) return;
        if (
          record.thread_id !== id ||
          typeof record.draft !== "string" ||
          !Number.isInteger(record.draft_revision) ||
          record.draft_revision < 0
        )
          throw new Error("Invalid assignment draft receipt");
        assignmentThread.current = {
          id: record.thread_id,
          revision: record.draft_revision,
        };
        signatures.current.set(
          assignmentDraftKey,
          JSON.stringify(record.draft),
        );
        const local = current.current.get(assignmentDraftKey);
        if (local?.value && record.draft && local.value !== record.draft)
          setSaveStatus(assignmentDraftKey, { state: "conflict" });
        else setSaveStatus(assignmentDraftKey, { state: "saved" });
        if (record.draft.trim())
          setDrafts((all) =>
            all.has(assignmentDraftKey)
              ? all
              : new Map(all).set(assignmentDraftKey, {
                  value: record.draft,
                  recovery: assignmentDraftRecovery(record.draft),
                  unsaved: true,
                  persisted: true,
                }),
          );
        setAssignmentReady(true);
      })
      .catch((error: unknown) => {
        if (!valid()) return;
        if (
          error instanceof ApiError &&
          error.status === 403 &&
          error.code === "navigation_denied"
        ) {
          // The pointer may have been recorded before the first acknowledged save.
          // Native ownership and revision checks still determine whether writing can proceed.
          assignmentThread.current = { id, revision: 0 };
          setAssignmentReady(true);
        } else setSaveStatus(assignmentDraftKey, { state: "failed" });
      });
  }, [owner, persistAssignment, loadTick]);
  const saveAssignment = async (text: string) => {
    const id =
      assignmentThread.current?.id ??
      `${assignmentDraftThreadPrefix}${crypto.randomUUID()}`;
    const revision = assignmentThread.current?.revision ?? 0;
    localStorage.setItem(assignmentPointer, id);
    assignmentThread.current = { id, revision };
    const receipt = await api.saveAskDraft(id, undefined, text, revision);
    if (
      !Number.isInteger(receipt.draft_revision) ||
      receipt.draft_revision <= revision
    )
      throw new Error("No assignment draft save receipt");
    if (valid())
      assignmentThread.current = { id, revision: receipt.draft_revision };
  };
  const persist = async (key: string) => {
    const entry = current.current.get(key);
    const assignment = persistAssignment && key === assignmentDraftKey;
    const goalId = entry?.recovery?.goalId;
    if (
      !owner ||
      !entry ||
      !(assignment ? assignmentReady : ready && durableKey(key) && goalId) ||
      busy.current.has(key) ||
      !valid()
    )
      return;
    const signature = JSON.stringify(entry.value ?? null);
    if (signatures.current.get(key) === signature) return;
    busy.current.add(key);
    attempted.current.set(key, signature);
    setSaveStatus(key, { state: "saving" });
    try {
      if (assignment) await saveAssignment(String(entry.value ?? ""));
      else if (goalId) {
        const writing: PrivateGoalWriting = {
          key,
          goal_id: goalId,
          revision: records.current.get(key)?.revision ?? 0,
          value: entry.value ?? null,
          recovery: entry.recovery ?? null,
        };
        const receipt = await api.savePrivateGoalWriting(writing);
        if (
          !Number.isInteger(receipt.revision) ||
          receipt.revision <= writing.revision
        )
          throw new Error("No private save receipt");
        if (valid())
          records.current.set(key, { ...writing, revision: receipt.revision });
      }
      if (!valid()) return;
      signatures.current.set(key, signature);
      setDrafts((all) => {
        const latest = all.get(key);
        return latest && latest.revision === entry.revision
          ? new Map(all).set(key, { ...latest, persisted: true })
          : all;
      });
      setSaveStatus(key, { state: "saved" });
    } catch (error) {
      if (valid()) {
        setSaveStatus(key, { state: "failed" });
        if (
          error instanceof Error &&
          "status" in error &&
          error.status === 409
        ) {
          if (assignment) {
            setSaveStatus(key, { state: "conflict" });
            return;
          }
          try {
            const other = (await api.privateGoalWriting()).drafts.find(
              (record) => record.key === key,
            );
            if (other && valid())
              setSaveStatus(key, { state: "conflict", other });
          } catch {
            /* Preserve writing and require explicit retry. */
          }
        }
      }
    } finally {
      busy.current.delete(key);
      if (
        valid() &&
        signatures.current.get(key) === signature &&
        JSON.stringify(current.current.get(key)?.value) !== signature
      )
        setTick((n) => n + 1);
    }
  };
  useEffect(() => {
    if (!owner || (!ready && !assignmentReady)) return;
    const timer = window.setTimeout(() => {
      for (const [key, entry] of drafts)
        if (
          (durableKey(key) ||
            (persistAssignment && key === assignmentDraftKey)) &&
          (entry.recovery?.content ||
            records.current.has(key) ||
            (key === assignmentDraftKey && assignmentThread.current)) &&
          status.get(key)?.state !== "conflict" &&
          !(
            status.get(key)?.state === "failed" &&
            attempted.current.get(key) === JSON.stringify(entry.value ?? null)
          )
        )
          void persist(key);
    }, 450);
    return () => window.clearTimeout(timer);
  }, [drafts, ready, assignmentReady, tick, owner]);
  const retry = (key: string, replace = false) => {
    if (key === assignmentDraftKey && !assignmentReady) {
      setLoadTick((n) => n + 1);
      return;
    }
    const other = status.get(key)?.other;
    if (other && !replace) return;
    if (other) records.current.set(key, other);
    setSaveStatus(key, { state: "saving" });
    void persist(key);
  };
  const discard = async (key: string) => {
    if (
      key === assignmentDraftKey &&
      persistAssignment &&
      assignmentThread.current
    ) {
      if (busy.current.has(key))
        throw new Error("Wait for this draft to finish saving.");
      busy.current.add(key);
      try {
        await saveAssignment("");
        if (!valid()) return;
        signatures.current.set(key, JSON.stringify(""));
      } finally {
        busy.current.delete(key);
      }
    }
    const record = records.current.get(key);
    if (owner && durableKey(key) && record) {
      if (busy.current.has(key))
        throw new Error("Wait for this draft to finish saving.");
      const result = await api.savePrivateGoalWriting({
        ...record,
        value: null,
        recovery: null,
      });
      if (!valid()) return;
      records.current.set(key, {
        ...record,
        value: null,
        recovery: null,
        revision: result.revision,
      });
      signatures.current.set(key, "null");
    }
    if (valid())
      setDrafts((all) => {
        const next = new Map(all);
        next.delete(key);
        return next;
      });
  };
  const unsaved = [...drafts.values()].some(
    (draft) => draft.unsaved && !draft.persisted,
  );
  useEffect(() => {
    if (!unsaved) return;
    const protect = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [unsaved]);
  return (
    <GoalDrafts.Provider
      value={{
        drafts,
        scope,
        setDrafts,
        status,
        retry,
        discard,
        loadFailed,
        retryLoad: () => setLoadTick((n) => n + 1),
      }}
    >
      {children}
    </GoalDrafts.Provider>
  );
}

export function usePrivateDraftScope() {
  return useContext(GoalDrafts)?.scope ?? null;
}

export function useUnsavedGoalDrafts() {
  const session = useContext(GoalDrafts);
  return [...(session?.drafts.values() ?? [])].some(
    (draft) => draft.unsaved && !draft.persisted,
  );
}

export function useWritingPersistence(key: string) {
  const session = useContext(GoalDrafts);
  return {
    status: session?.status.get(key),
    saved: Boolean(session?.drafts.get(key)?.persisted),
    retry: (replace = false) => session?.retry(key, replace),
  };
}

export function draftEntry(
  value: unknown,
  unsaved: boolean,
  recovery?: DraftRecovery,
  previous?: PrivateDraftEntry,
): PrivateDraftEntry {
  return {
    value,
    recovery,
    copiedContent: previous?.copiedContent,
    unsaved:
      unsaved && !(recovery && recovery.content === previous?.copiedContent),
  };
}

export function useDraftRecovery() {
  const session = useContext(GoalDrafts);
  return {
    loadFailed: session?.loadFailed ?? false,
    retryLoad: session?.retryLoad,
    allEntries: [...(session?.drafts ?? [])],
    entries: [...(session?.drafts ?? [])].filter(
      ([, entry]) => entry.unsaved && entry.recovery,
    ),
    openConversation: (draft: DraftRecovery) => {
      if (!draft.goalId || !draft.versionId) return;
      const scope = `goal-reading:${draft.goalId}:${draft.versionId}`;
      session?.setDrafts((current) =>
        new Map(current)
          .set(`${scope}:open`, { value: true, unsaved: false })
          .set(`${scope}:resume`, { value: true, unsaved: false }),
      );
    },
    copied: (key: string, content: string) =>
      session?.setDrafts((current) => {
        const entry = current.get(key);
        if (entry?.recovery?.content !== content) return current;
        return new Map(current).set(key, {
          ...entry,
          unsaved: false,
          copiedContent: content,
        });
      }),
    discard: (key: string) => session?.discard(key),
  };
}

export function useGoalReplyReader() {
  const session = useContext(GoalDrafts);
  return (goal: GoalSummary, gap?: GapRead, requestKey?: string) =>
    goalReplies(session?.drafts ?? new Map(), goal, gap, requestKey);
}

export function useGoalDraft<T>(
  key: string,
  initial: T,
  unsaved?: (value: T) => boolean,
  recovery?: (value: T) => DraftRecovery,
) {
  const session = useContext(GoalDrafts);
  const [local, setLocal] = useState<Drafts>(() => new Map());
  const drafts = session?.drafts ?? local;
  const setDrafts = session?.setDrafts ?? setLocal;
  const value = drafts.has(key) ? (drafts.get(key)!.value as T) : initial;
  const update = (next: SetStateAction<T>) => {
    setDrafts((current) => {
      const previous = current.has(key)
        ? (current.get(key)!.value as T)
        : initial;
      const updated = next instanceof Function ? next(previous) : next;
      return new Map(current).set(key, {
        ...draftEntry(
          updated,
          unsaved?.(updated) ?? false,
          recovery?.(updated),
          current.get(key),
        ),
        revision: (current.get(key)?.revision ?? 0) + 1,
      });
    });
  };
  const markSafeToLeave = () =>
    setDrafts((current) => {
      const entry = current.get(key);
      return entry
        ? new Map(current).set(key, { ...entry, unsaved: false })
        : current;
    });
  const replaceAtRevision = (expected: number, next: T) =>
    setDrafts((current) => {
      const previous = current.get(key);
      if ((previous?.revision ?? 0) !== expected) return current;
      return new Map(current).set(key, {
        ...draftEntry(
          next,
          unsaved?.(next) ?? false,
          recovery?.(next),
          previous,
        ),
        revision: expected + 1,
      });
    });
  return [
    value,
    update,
    markSafeToLeave,
    drafts.get(key)?.unsaved ?? false,
    drafts.get(key)?.revision ?? 0,
    replaceAtRevision,
  ] as const;
}
