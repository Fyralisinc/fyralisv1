import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import {
  fixtureCompany,
  fixtureDecision,
  fixtureDelegations,
  fixtureFocus,
  fixtureScenarios,
  fixtureWaiting,
} from "../data/fixture";
import type {
  DecisionVersion,
  DelegationVersion,
  ScenarioVersion,
} from "../model";

export const fixture = () =>
  import.meta.env.DEV &&
  new URLSearchParams(window.location.search).has("fixture");
const resolved = <T>(value: T) => Promise.resolve(value);

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () =>
      fixture()
        ? resolved({ authenticated: true as const, csrf_token: "fixture" })
        : api.session(),
    retry: false,
  });
}
export function useProductEvents() {
  const client = useQueryClient();
  useEffect(() => {
    if (fixture()) return;
    const events = new EventSource("/api/events", { withCredentials: true });
    const invalidate = () => {
      void client.invalidateQueries({ queryKey: ["company"] });
      void client.invalidateQueries({ queryKey: ["waiting"] });
    };
    events.addEventListener("invalidate", invalidate);
    return () => events.close();
  }, [client]);
}

export function useMarkNotificationRead() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (notificationId: string) =>
      fixture()
        ? resolved({ notification_id: notificationId, unread: false })
        : api.markNotificationRead(notificationId),
    onSuccess: (_result, notificationId) => {
      if (fixture())
        client.setQueryData(["company"], {
          ...fixtureCompany,
          material_changes: fixtureCompany.material_changes.map((item) =>
            item.change_id === notificationId
              ? { ...item, unread: false }
              : item,
          ),
        });
      else void client.invalidateQueries({ queryKey: ["company"] });
    },
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (secret: string) => api.login(secret),
    onSuccess: (session) => client.setQueryData(["session"], session),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      client.removeQueries({ queryKey: ["company"] });
      client.removeQueries({ queryKey: ["waiting"] });
      void client.resetQueries({ queryKey: ["session"], exact: true });
    },
  });
}

export function useAsk() {
  return useMutation({
    mutationFn: ({
      question,
      goalId,
    }: {
      question: string;
      goalId?: string;
    }) =>
      fixture()
        ? resolved({
            answer:
              "Legal approval and rollback verification are the current recorded Gap for Atlas.",
            goal_id: goalId ?? null,
            replayed: false,
          })
        : api.ask(question, goalId),
  });
}

export function useCompany() {
  return useQuery({
    queryKey: ["company"],
    queryFn: () => (fixture() ? resolved(fixtureCompany) : api.company()),
  });
}
export function useWaiting() {
  return useQuery({
    queryKey: ["waiting"],
    queryFn: () => (fixture() ? resolved(fixtureWaiting) : api.waiting()),
  });
}
export function useFocus(goalId?: string) {
  return useQuery({
    queryKey: ["focus", goalId],
    queryFn: () =>
      fixture() ? resolved(fixtureFocus(goalId!)) : api.focus(goalId!),
    enabled: Boolean(goalId),
  });
}
export function useOutcomes(goalId?: string) {
  return useQuery({
    queryKey: ["outcomes", goalId],
    queryFn: () => (fixture() ? resolved([]) : api.outcomes(goalId!)),
    enabled: Boolean(goalId),
  });
}
export function useDecision(decisionId?: string) {
  return useQuery({
    queryKey: ["decision", decisionId],
    queryFn: () =>
      fixture() ? resolved(fixtureDecision) : api.decision(decisionId!),
    enabled: Boolean(decisionId),
  });
}
export function useCommitDecision() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      decision,
      optionId,
    }: {
      decision: DecisionVersion;
      optionId: string;
    }) =>
      fixture()
        ? resolved({
            ...decision,
            status: "committed" as const,
            chosen_option_id: optionId,
            version: decision.version + 1,
          })
        : api.commitDecision(decision, optionId),
    onSuccess: (committed) => {
      client.setQueryData(["decision", committed.decision_id], committed);
      if (fixture())
        client.setQueryData(
          ["waiting"],
          fixtureWaiting.filter(
            (item) => item.item_id !== committed.decision_id,
          ),
        );
      else void client.invalidateQueries({ queryKey: ["waiting"] });
    },
  });
}
export function useScenarios() {
  return useQuery({
    queryKey: ["scenarios"],
    queryFn: () => (fixture() ? resolved(fixtureScenarios) : api.scenarios()),
  });
}
export function useTransitionScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      scenario,
      action,
    }: {
      scenario: ScenarioVersion;
      action: "accept" | "reject";
    }) =>
      fixture()
        ? resolved({
            ...scenario,
            status:
              action === "accept"
                ? ("accepted" as const)
                : ("rejected" as const),
            version: scenario.version + 1,
          })
        : api.transitionScenario(scenario, action),
    onSuccess: (updated) => {
      if (fixture())
        client.setQueryData<ScenarioVersion[]>(["scenarios"], (items = []) =>
          items.map((item) =>
            item.scenario_id === updated.scenario_id ? updated : item,
          ),
        );
      else void client.invalidateQueries({ queryKey: ["scenarios"] });
    },
  });
}
export function useDelegations() {
  return useQuery({
    queryKey: ["delegations"],
    queryFn: () =>
      fixture() ? resolved(fixtureDelegations) : api.delegations(),
  });
}
export function useTransitionDelegation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      delegation,
      action,
    }: {
      delegation: DelegationVersion;
      action: "accept" | "revoke";
    }) =>
      fixture()
        ? resolved({
            ...delegation,
            status:
              action === "accept"
                ? ("accepted" as const)
                : ("revoked" as const),
            version: delegation.version + 1,
          })
        : api.transitionDelegation(delegation, action),
    onSuccess: (updated) => {
      if (fixture())
        client.setQueryData<DelegationVersion[]>(
          ["delegations"],
          (items = []) =>
            items.map((item) =>
              item.delegation_id === updated.delegation_id ? updated : item,
            ),
        );
      else void client.invalidateQueries({ queryKey: ["delegations"] });
    },
  });
}
