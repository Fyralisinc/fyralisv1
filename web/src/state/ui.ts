import { create } from "zustand";
import type { WorkflowEvidenceScope } from "../api/workflowEvidence";

export const workResources = {
  files: "Files",
  teaching: "Teach a method",
  comparison: "Compare methods",
  tools: "Run a tool",
} as const;
export type WorkResource = keyof typeof workResources;
export const workspaceWorkflows = {
  collections: "Payment collections",
  orders: "Dealer orders",
  lost_sales: "Sales declines",
  dispatch: "Dispatch & delivery",
  management: "Management assignments",
  daily: "Stock reconciliation",
} as const;
export type WorkspaceWorkflow = keyof typeof workspaceWorkflows;
export function workspaceWorkflowTitle(
  kind: WorkspaceWorkflow,
  hasAssignments?: boolean,
) {
  return kind === "management" && hasAssignments === false
    ? "Site electricity"
    : workspaceWorkflows[kind];
}
export type WorkflowTab = "overview" | "records" | "activity" | "settings";
type NativeSection =
  "home" | "goals" | "requests" | "work" | "invoices" | "analytics";
export type ProductSection =
  NativeSection | "ask" | "workflow" | "alerts" | "brief" | "understanding";

const sectionViews = {
  home: "home",
  goals: "company",
  requests: "requests",
  work: "work",
  invoices: "invoices",
  analytics: "analytics",
  ask: "ask",
  workflow: "workflow",
  alerts: "alerts",
  brief: "morning-brief",
  understanding: "understanding",
} satisfies Record<ProductSection, string>;
export const workspaceSourceParams = [
  "source",
  "sourceWorkflow",
  "sourceSubscription",
  "sourceSnapshot",
  "sourceCase",
  "sourceMetric",
  "sourceRecord",
  "sourceCoverage",
  "sourceAskRequest",
] as const;

export function setWorkspaceSourceParams(
  url: URL,
  evidenceId: string,
  scope?: WorkflowEvidenceScope,
  askRequestId?: string,
) {
  const params = url.searchParams;
  for (const key of workspaceSourceParams) params.delete(key);
  params.set("source", evidenceId);
  if (scope) {
    params.set("sourceWorkflow", scope.kind);
    params.set("sourceSubscription", scope.subscriptionId);
    params.set("sourceSnapshot", scope.snapshotId);
    if (scope.coverage) params.set("sourceCoverage", "1");
    else if (scope.caseId !== undefined) params.set("sourceCase", scope.caseId);
    else {
      params.set("sourceMetric", scope.metricId);
      params.set("sourceRecord", scope.recordId);
    }
  } else if (askRequestId) {
    params.set("sourceAskRequest", askRequestId);
  }
  return url;
}

const navigationKeys = [
  "goal",
  "work",
  "resource",
  "ask",
  "thread",
  "reply",
  "view",
  "panel",
  "home",
  "approval",
  "workflow",
  "subscription",
  "case",
  "setup",
  "mode",
  "question",
  "followUp",
  "sharedFollowUp",
  "tab",
  "understandingOwner",
  "understandingSubject",
  ...workspaceSourceParams,
];

export type WorkspaceLocation = {
  section: ProductSection;
  workflow?: WorkspaceWorkflow;
  subscriptionId?: string;
  tab?: WorkflowTab;
  caseId?: string;
  setup?: boolean;
  history?: boolean;
  threadId?: string;
  replyId?: string;
  goalId?: string;
  questionId?: string;
  followUpId?: string;
  sharedFollowUpId?: string;
};

export function workspaceHref(location: WorkspaceLocation) {
  const url = new URL(window.location.href);
  for (const key of navigationKeys) url.searchParams.delete(key);
  url.searchParams.set("view", sectionViews[location.section]);
  if (location.workflow) url.searchParams.set("workflow", location.workflow);
  if (location.subscriptionId)
    url.searchParams.set("subscription", location.subscriptionId);
  if (location.tab && location.tab !== "overview")
    url.searchParams.set("tab", location.tab);
  if (location.caseId) url.searchParams.set("case", location.caseId);
  if (location.setup) url.searchParams.set("setup", "1");
  if (location.history) url.searchParams.set("mode", "history");
  if (location.threadId) url.searchParams.set("thread", location.threadId);
  if (location.replyId) url.searchParams.set("reply", location.replyId);
  if (location.goalId) url.searchParams.set("goal", location.goalId);
  if (location.questionId)
    url.searchParams.set("question", location.questionId);
  if (location.section === "alerts" && location.followUpId)
    url.searchParams.set("followUp", location.followUpId);
  if (location.section === "alerts" && location.sharedFollowUpId)
    url.searchParams.set("sharedFollowUp", location.sharedFollowUpId);
  return url.href;
}

export function workResourceHref(resource?: WorkResource, workId?: string) {
  const url = new URL(window.location.href);
  for (const key of navigationKeys) url.searchParams.delete(key);
  url.searchParams.set("view", "work");
  if (workId) url.searchParams.set("work", workId);
  else url.searchParams.delete("work");
  if (resource) url.searchParams.set("resource", resource);
  else url.searchParams.delete("resource");
  return url.href;
}

function locationState() {
  const params = new URLSearchParams(window.location.search);
  const view = params.get("view");
  const resource = params.get("resource");
  const workflowKey = params.get("workflow");
  const tab = params.get("tab");
  const selectedGoalId = params.get("goal") || undefined;
  const section =
    view === "notifications"
      ? "alerts"
      : ((Object.keys(sectionViews) as ProductSection[]).find(
          (key) => sectionViews[key] === view,
        ) ?? "home");
  const workflowTab: WorkflowTab =
    section === "workflow" &&
    (tab === "records" || tab === "activity" || tab === "settings")
      ? tab
      : "overview";
  return {
    section,
    workflow:
      section === "workflow" &&
      workflowKey &&
      Object.hasOwn(workspaceWorkflows, workflowKey)
        ? (workflowKey as WorkspaceWorkflow)
        : undefined,
    workflowSubscriptionId:
      section === "workflow"
        ? params.get("subscription") || undefined
        : undefined,
    workflowTab,
    workflowCaseId:
      section === "workflow" ? params.get("case") || undefined : undefined,
    workflowSetup: section === "workflow" && params.get("setup") === "1",
    workResource:
      section === "work" && resource && Object.hasOwn(workResources, resource)
        ? (resource as WorkResource)
        : undefined,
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
  const currentView = url.searchParams.get("view");
  for (const key of [
    "workflow",
    "subscription",
    "case",
    "setup",
    "mode",
    "question",
    "followUp",
    "sharedFollowUp",
    "tab",
    "understandingOwner",
    "understandingSubject",
    ...workspaceSourceParams,
  ])
    url.searchParams.delete(key);
  if (
    currentView === "ask" ||
    currentView === "workflow" ||
    currentView === "alerts" ||
    currentView === "notifications"
  ) {
    url.searchParams.delete("thread");
    url.searchParams.delete("reply");
  }
  url.searchParams.delete("panel");
  url.searchParams.delete("resource");
  if (section === "home" && homeFilter === "decisions")
    url.searchParams.set("home", "decisions");
  else url.searchParams.delete("home");
  if (section !== "home" || currentView === "home")
    url.searchParams.set("view", sectionViews[section]);
  else url.searchParams.delete("view");
  if (section === "work" && workId) url.searchParams.set("work", workId);
  else url.searchParams.delete("work");
  if (goalId) url.searchParams.set("goal", goalId);
  else url.searchParams.delete("goal");
  if (url.href !== window.location.href) window.history.pushState({}, "", url);
}

interface UIState {
  section: ProductSection;
  workflow?: WorkspaceWorkflow;
  workflowSubscriptionId?: string;
  workflowTab: WorkflowTab;
  workflowCaseId?: string;
  workflowSetup: boolean;
  openWorkspace: (
    location: WorkspaceLocation,
    historyState?: { fromMorningBrief: true },
  ) => void;
  homeFilter: "all" | "decisions";
  setHomeFilter: (filter: "all" | "decisions") => void;
  selectedGoalId?: string;
  selectedWorkId?: string;
  workResource?: WorkResource;
  openWorkResource: (
    resource: WorkResource | undefined,
    workId?: string,
  ) => void;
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
  setUtility: (
    utility?: "scenarios" | "delegations" | "notifications",
    clearConversation?: boolean,
  ) => void;
}

export const useUI = create<UIState>((set, get) => ({
  ...locationState(),
  askOpen: false,
  openWorkspace: (location, historyState) => {
    const href = workspaceHref(location);
    if (href !== window.location.href)
      window.history.pushState(historyState ?? {}, "", href);
    set({ ...locationState(), askOpen: false, selectedDecisionId: undefined });
  },
  openWorkResource: (workResource, selectedWorkId) => {
    const href = workResourceHref(workResource, selectedWorkId);
    if (href !== window.location.href) window.history.pushState({}, "", href);
    set({
      section: "work",
      workResource,
      selectedWorkId,
      selectedGoalId: undefined,
      inspectorOpen: false,
      askOpen: false,
      selectedDecisionId: undefined,
      utility: undefined,
    });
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
  setUtility: (utility, clearConversation) => {
    const url = new URL(window.location.href);
    if (clearConversation)
      for (const key of ["mode", "thread", "reply", ...workspaceSourceParams])
        url.searchParams.delete(key);
    if (utility === "notifications") url.searchParams.set("panel", "updates");
    else url.searchParams.delete("panel");
    if (url.href !== window.location.href)
      window.history.pushState({}, "", url);
    set({ utility, ...(utility ? { askOpen: false } : {}) });
  },
}));

export function resetIdentityNavigation() {
  const url = new URL(window.location.href);
  for (const key of navigationKeys) url.searchParams.delete(key);
  window.history.replaceState({}, "", url);
  useUI.setState({
    ...locationState(),
    askOpen: false,
    selectedDecisionId: undefined,
    utility: undefined,
  });
}

let decisionHistoryScope: string | undefined;

export function bindDecisionHistoryScope(scope: string) {
  decisionHistoryScope = scope;
  return () => {
    if (decisionHistoryScope === scope) decisionHistoryScope = undefined;
  };
}

export function decisionAtLocation(
  scope = decisionHistoryScope,
): string | undefined {
  const entry = window.history.state?.shauryaDecision;
  return scope && entry?.scope === scope && typeof entry.id === "string"
    ? entry.id
    : undefined;
}

window.addEventListener("popstate", () => {
  useUI.setState({
    ...locationState(),
    askOpen: false,
    selectedDecisionId: decisionAtLocation(),
  });
});
