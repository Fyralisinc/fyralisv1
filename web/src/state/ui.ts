import { create } from "zustand";

export const workResources = {
  files: "Files",
  teaching: "Teach a method",
  comparison: "Compare methods",
  tools: "Run a tool",
} as const;
export type WorkResource = keyof typeof workResources;
export type ProductSection = "home" | "goals" | "requests" | "work" | "invoices" | "analytics";

export function workResourceHref(resource?: WorkResource, workId?: string) {
  const url = new URL(window.location.href);
  for (const key of ["goal", "panel", "home", "ask", "thread", "approval"]) url.searchParams.delete(key);
  url.searchParams.set("view", "work");
  if (workId) url.searchParams.set("work", workId);
  else url.searchParams.delete("work");
  if (resource) url.searchParams.set("resource", resource);
  else url.searchParams.delete("resource");
  return url.href;
}

function locationState() {
  const params = new URLSearchParams(window.location.search);
  const resource = params.get("resource");
  const selectedGoalId = params.get("goal") || undefined;
  return {
    section:
      params.get("view") === "work"
        ? ("work" as const)
        : params.get("view") === "requests"
          ? ("requests" as const)
          : params.get("view") === "invoices"
            ? ("invoices" as const)
            : params.get("view") === "analytics"
              ? ("analytics" as const)
              : params.get("view") === "company"
                ? ("goals" as const)
                : ("home" as const),
    workResource: params.get("view") === "work" && resource && Object.hasOwn(workResources, resource) ? resource as WorkResource : undefined,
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
  section: ProductSection,
  goalId?: string,
  workId?: string,
  homeFilter: "all" | "decisions" = "all",
) {
  const url = new URL(window.location.href);
  url.searchParams.delete("panel");
  url.searchParams.delete("resource");
  if (section === "home" && homeFilter === "decisions")
    url.searchParams.set("home", "decisions");
  else url.searchParams.delete("home");
  if (section === "work") url.searchParams.set("view", "work");
  else if (section === "requests") url.searchParams.set("view", "requests");
  else if (section === "invoices") url.searchParams.set("view", "invoices");
  else if (section === "analytics") url.searchParams.set("view", "analytics");
  else if (section === "goals") url.searchParams.set("view", "company");
  else url.searchParams.delete("view");
  if (section === "work" && workId) url.searchParams.set("work", workId);
  else url.searchParams.delete("work");
  if (goalId) url.searchParams.set("goal", goalId);
  else url.searchParams.delete("goal");
  if (url.href !== window.location.href) window.history.pushState({}, "", url);
}

interface UIState {
  section: ProductSection;
  homeFilter: "all" | "decisions";
  setHomeFilter: (filter: "all" | "decisions") => void;
  selectedGoalId?: string;
  selectedWorkId?: string;
  workResource?: WorkResource;
  openWorkResource: (resource: WorkResource | undefined, workId?: string) => void;
  inspectorOpen: boolean;
  askOpen: boolean;
  selectedDecisionId?: string;
  utility?: "scenarios" | "delegations" | "notifications";
  selectGoal: (goalId?: string) => void;
  setSection: (section: ProductSection) => void;
  selectWork: (workId?: string) => void;
  openWork: (workId: string) => void;
  setAskOpen: (open: boolean) => void;
  openDecision: (decisionId?: string) => void;
  setUtility: (utility?: "scenarios" | "delegations" | "notifications") => void;
}

export const useUI = create<UIState>((set, get) => ({
  ...locationState(),
  askOpen: false,
  openWorkResource: (workResource, selectedWorkId) => {
    const href = workResourceHref(workResource, selectedWorkId);
    if (href !== window.location.href) window.history.pushState({}, "", href);
    set({ section: "work", workResource, selectedWorkId, selectedGoalId: undefined, inspectorOpen: false,
      askOpen: false, selectedDecisionId: undefined, utility: undefined });
  },
  setHomeFilter: (homeFilter) => {
    navigate("home", undefined, get().selectedWorkId, homeFilter);
    set({
      homeFilter,
      workResource: undefined,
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
      workResource: undefined,
      askOpen: false,
      inspectorOpen: Boolean(selectedGoalId),
      utility: undefined,
    });
  },
  setSection: (section) => {
    navigate(section, undefined, get().selectedWorkId, get().homeFilter);
    set({
      section,
      workResource: undefined,
      askOpen: false,
      selectedGoalId: undefined,
      inspectorOpen: false,
      utility: undefined,
    });
  },
  selectWork: (selectedWorkId) => {
    if (get().section === "work") navigate("work", undefined, selectedWorkId);
    set({ selectedWorkId, workResource: undefined, askOpen: false });
  },
  openWork: (selectedWorkId) => {
    navigate("work", undefined, selectedWorkId);
    set({
      section: "work",
      workResource: undefined,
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
  for (const key of ["goal", "work", "resource", "ask", "thread", "view", "panel", "home", "approval"])
    url.searchParams.delete(key);
  window.history.replaceState({}, "", url);
  useUI.setState({
    section: "home",
    homeFilter: "all",
    selectedGoalId: undefined,
    selectedWorkId: undefined,
    workResource: undefined,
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
