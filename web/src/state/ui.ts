import { create } from "zustand";

interface UIState {
  selectedGoalId?: string;
  inspectorOpen: boolean;
  waitingOpen: boolean;
  askOpen: boolean;
  selectedDecisionId?: string;
  utility?: "waiting" | "scenarios" | "delegations" | "notifications";
  selectGoal: (goalId?: string) => void;
  toggleWaiting: () => void;
  setAskOpen: (open: boolean) => void;
  openDecision: (decisionId?: string) => void;
  setUtility: (
    utility?: "waiting" | "scenarios" | "delegations" | "notifications",
  ) => void;
}

export const useUI = create<UIState>((set) => ({
  inspectorOpen: false,
  waitingOpen: true,
  askOpen: false,
  selectGoal: (selectedGoalId) =>
    set({ selectedGoalId, inspectorOpen: Boolean(selectedGoalId) }),
  toggleWaiting: () => set((state) => ({ waitingOpen: !state.waitingOpen })),
  setAskOpen: (askOpen) => set({ askOpen }),
  openDecision: (selectedDecisionId) => set({ selectedDecisionId }),
  setUtility: (utility) => set({ utility }),
}));
