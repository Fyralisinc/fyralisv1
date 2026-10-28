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
) {
  const url = new URL(window.location.href);
  url.searchParams.delete("panel");
  if (section === "work") url.searchParams.set("view", "work");
  else if (section === "requests") url.searchParams.set("view", "requests");
  else if (section === "goals") url.searchParams.set("view", "company");
  else url.searchParams.delete("view");
  if (goalId) url.searchParams.set("goal", goalId);
  else url.searchParams.delete("goal");
  if (url.href !== window.location.href) window.history.pushState({}, "", url);
}

interface UIState {
  section: "home" | "goals" | "requests" | "work";
  selectedGoalId?: string;
  inspectorOpen: boolean;
  askOpen: boolean;
  selectedDecisionId?: string;
  utility?: "waiting" | "scenarios" | "delegations" | "notifications";
  selectGoal: (goalId?: string) => void;
  setSection: (section: "home" | "goals" | "requests" | "work") => void;
  setAskOpen: (open: boolean) => void;
  openDecision: (decisionId?: string) => void;
  setUtility: (
    utility?: "waiting" | "scenarios" | "delegations" | "notifications",
  ) => void;
}

export const useUI = create<UIState>((set, get) => ({
  ...locationState(),
  askOpen: false,
  selectGoal: (selectedGoalId) => {
    navigate(get().section, selectedGoalId);
    set({
      selectedGoalId,
      inspectorOpen: Boolean(selectedGoalId),
      utility: undefined,
    });
  },
  setSection: (section) => {
    navigate(section);
    set({
      section,
      selectedGoalId: undefined,
      inspectorOpen: false,
      utility: undefined,
    });
  },
  setAskOpen: (askOpen) => set({ askOpen }),
  openDecision: (selectedDecisionId) => set({ selectedDecisionId }),
  setUtility: (utility) => {
    const url = new URL(window.location.href);
    if (utility === "notifications") url.searchParams.set("panel", "updates");
    else url.searchParams.delete("panel");
    if (url.href !== window.location.href)
      window.history.pushState({}, "", url);
    set({ utility });
  },
}));

window.addEventListener("popstate", () => {
  useUI.setState({
    ...locationState(),
    askOpen: false,
    selectedDecisionId: undefined,
  });
});
