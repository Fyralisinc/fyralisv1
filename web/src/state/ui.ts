import { create } from "zustand";

function locationState() {
  const params = new URLSearchParams(window.location.search);
  const selectedGoalId = params.get("goal") || undefined;
  return {
    section:
      params.get("view") === "work"
        ? ("work" as const)
        : params.get("view") === "requests"
          ? ("requests" as const)
          : params.get("view") === "company"
            ? ("goals" as const)
            : ("home" as const),
    selectedGoalId,
    homeFilter:
      params.get("home") === "decisions"
        ? ("decisions" as const)
        : ("all" as const),
    selectedWorkId: params.get("work") || undefined,
    inspectorOpen: Boolean(selectedGoalId),
    utility:
      params.get("panel") === "updates"
        ? ("notifications" as const)
        : undefined,
  };
}

function navigate(
  section: "home" | "goals" | "requests" | "work",
  goalId?: string,
  workId?: string,
  homeFilter: "all" | "decisions" = "all",
) {
  const url = new URL(window.location.href);
  url.searchParams.delete("panel");
  if (section === "home" && homeFilter === "decisions")
    url.searchParams.set("home", "decisions");
  else url.searchParams.delete("home");
  if (section === "work") url.searchParams.set("view", "work");
  else if (section === "requests") url.searchParams.set("view", "requests");
  else if (section === "goals") url.searchParams.set("view", "company");
  else url.searchParams.delete("view");
  if (section === "work" && workId) url.searchParams.set("work", workId);
  else url.searchParams.delete("work");
  if (goalId) url.searchParams.set("goal", goalId);
  else url.searchParams.delete("goal");
  if (url.href !== window.location.href) window.history.pushState({}, "", url);
}

interface UIState {
  section: "home" | "goals" | "requests" | "work";
  homeFilter: "all" | "decisions";
  setHomeFilter: (filter: "all" | "decisions") => void;
  selectedGoalId?: string;
  selectedWorkId?: string;
  inspectorOpen: boolean;
  askOpen: boolean;
  selectedDecisionId?: string;
  utility?: "scenarios" | "delegations" | "notifications";
  selectGoal: (goalId?: string) => void;
  setSection: (section: "home" | "goals" | "requests" | "work") => void;
  selectWork: (workId?: string) => void;
  openWork: (workId: string) => void;
  setAskOpen: (open: boolean) => void;
  openDecision: (decisionId?: string) => void;
  setUtility: (utility?: "scenarios" | "delegations" | "notifications") => void;
}

export const useUI = create<UIState>((set, get) => ({
  ...locationState(),
  askOpen: false,
  setHomeFilter: (homeFilter) => {
    navigate("home", undefined, get().selectedWorkId, homeFilter);
    set({
      homeFilter,
      askOpen: false,
      section: "home",
      selectedGoalId: undefined,
      inspectorOpen: false,
      utility: undefined,
    });
  },
  selectGoal: (selectedGoalId) => {
    navigate(
      get().section,
      selectedGoalId,
      get().selectedWorkId,
      get().homeFilter,
    );
    set({
      selectedGoalId,
      askOpen: false,
      inspectorOpen: Boolean(selectedGoalId),
      utility: undefined,
    });
  },
  setSection: (section) => {
    navigate(section, undefined, get().selectedWorkId, get().homeFilter);
    set({
      section,
      askOpen: false,
      selectedGoalId: undefined,
      inspectorOpen: false,
      utility: undefined,
    });
  },
  selectWork: (selectedWorkId) => {
    if (get().section === "work") navigate("work", undefined, selectedWorkId);
    set({ selectedWorkId, askOpen: false });
  },
  openWork: (selectedWorkId) => {
    navigate("work", undefined, selectedWorkId);
    set({
      section: "work",
      selectedWorkId,
      selectedGoalId: undefined,
      inspectorOpen: false,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
  },
  setAskOpen: (askOpen) => set({ askOpen }),
  openDecision: (selectedDecisionId) =>
    set({
      selectedDecisionId,
      ...(selectedDecisionId ? { askOpen: false } : {}),
    }),
  setUtility: (utility) => {
    const url = new URL(window.location.href);
    if (utility === "notifications") url.searchParams.set("panel", "updates");
    else url.searchParams.delete("panel");
    if (url.href !== window.location.href)
      window.history.pushState({}, "", url);
    set({ utility, ...(utility ? { askOpen: false } : {}) });
  },
}));

export function resetIdentityNavigation() {
  const url = new URL(window.location.href);
  for (const key of [
    "goal",
    "work",
    "ask",
    "thread",
    "view",
    "panel",
    "home",
    "approval",
  ])
    url.searchParams.delete(key);
  window.history.replaceState({}, "", url);
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    inspectorOpen: false,
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
}

window.addEventListener("popstate", () => {
  useUI.setState({
    ...locationState(),
    askOpen: false,
    selectedDecisionId: undefined,
  });
});
