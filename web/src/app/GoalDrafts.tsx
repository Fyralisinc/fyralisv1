import {
  createContext,
  useContext,
  useState,
  useEffect,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import {
  goalReplies,
  type PrivateDrafts,
  type DraftRecovery,
  type PrivateDraftEntry,
} from "./goalReplies";
import type { GoalSummary, GapRead } from "../model";

type Drafts = PrivateDrafts;
const GoalDrafts = createContext<{
  scope: string | null;
  drafts: Drafts;
  setDrafts: Dispatch<SetStateAction<Drafts>>;
} | null>(null);

// Private to this authenticated app lifetime; never persist company text in browser storage.
export function GoalDraftProvider({ children, scope = null }: { children: ReactNode; scope?: string | null }) {
  const [drafts, setDrafts] = useState<Drafts>(() => new Map());
  const unsaved = [...drafts.values()].some((draft) => draft.unsaved);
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
    <GoalDrafts.Provider value={{ drafts, setDrafts, scope }}>
      {children}
    </GoalDrafts.Provider>
  );
}

export function usePrivateDraftScope() { return useContext(GoalDrafts)?.scope ?? null; }

export function useUnsavedGoalDrafts() {
  const session = useContext(GoalDrafts);
  return [...(session?.drafts.values() ?? [])].some((draft) => draft.unsaved);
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
    discard: (key: string) =>
      session?.setDrafts((current) => {
        const next = new Map(current);
        next.delete(key);
        return next;
      }),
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
      return new Map(current).set(
        key,
        draftEntry(
          updated,
          unsaved?.(updated) ?? false,
          recovery?.(updated),
          current.get(key),
        ),
      );
    });
  };
  const markSafeToLeave = () =>
    setDrafts((current) => {
      const entry = current.get(key);
      return entry
        ? new Map(current).set(key, { ...entry, unsaved: false })
        : current;
    });
  return [
    value,
    update,
    markSafeToLeave,
    drafts.get(key)?.unsaved ?? false,
  ] as const;
}
