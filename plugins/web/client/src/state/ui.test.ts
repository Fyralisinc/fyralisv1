import { beforeEach, expect, it } from "vitest";
import { useUI } from "./ui";

beforeEach(() => {
  window.history.replaceState({}, "", "/");
  window.dispatchEvent(new PopStateEvent("popstate"));
});

it("restores the Home decision filter from the URL and retains it through Goal return", () => {
  window.history.replaceState({}, "", "/?home=decisions");
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(useUI.getState().homeFilter).toBe("decisions");
  expect(useUI.getState().section).toBe("home");
  useUI.getState().selectGoal("atlas");
  expect(window.location.search).toBe("?home=decisions&goal=atlas");
  useUI.getState().selectGoal(undefined);
  expect(window.location.search).toBe("?home=decisions");
  useUI.getState().setHomeFilter("all");
  expect(window.location.search).toBe("");
});

it("keeps Home filter history separate from company filters", () => {
  useUI.getState().setHomeFilter("decisions");
  useUI.getState().setSection("goals");
  expect(window.location.search).toBe("?view=company");
  useUI.getState().setSection("home");
  expect(window.location.search).toBe("?home=decisions");
  window.history.replaceState({}, "", "/?view=company&filter=pinned");
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(useUI.getState().homeFilter).toBe("all");
  useUI.getState().setHomeFilter("decisions");
  expect(new URLSearchParams(window.location.search).get("filter")).toBe(
    "pinned",
  );
  expect(new URLSearchParams(window.location.search).get("home")).toBe(
    "decisions",
  );
});

it("preserves Work selection when visiting the Home filter and returning", () => {
  useUI.getState().setSection("work");
  useUI.getState().selectWork("saved-work");
  expect(window.location.search).toBe("?view=work&work=saved-work");
  useUI.getState().setHomeFilter("decisions");
  expect(window.location.search).toBe("?home=decisions");
  useUI.getState().setSection("work");
  expect(window.location.search).toBe("?view=work&work=saved-work");
});

it("restores an exact workflow route and cleans its URL when opening native Work", () => {
  window.history.replaceState(
    {},
    "",
    "/?view=workflow&workflow=collections&case=NPR%2FA-1&source=evidence-a&sourceSubscription=installation-a&sourceSnapshot=revision-a",
  );
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(useUI.getState()).toMatchObject({
    section: "workflow",
    workflow: "collections",
    workflowCaseId: "NPR/A-1",
  });
  useUI.getState().openWork("assignment-original");
  expect(window.location.search).toBe("?view=work&work=assignment-original");
  window.history.replaceState(
    {},
    "",
    "/?view=workflow&workflow=collections&setup=1",
  );
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(useUI.getState()).toMatchObject({
    section: "workflow",
    workflow: "collections",
    workflowSetup: true,
  });
  useUI.getState().openWorkspace({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "installation-a",
    tab: "activity",
  });
  expect(window.location.search).toBe(
    "?view=workflow&workflow=collections&subscription=installation-a&tab=activity",
  );
  expect(useUI.getState()).toMatchObject({
    workflowSubscriptionId: "installation-a",
    workflowTab: "activity",
    workflowSetup: false,
  });
});

it("can bookmark a record within the workflow's records view", () => {
  useUI.getState().openWorkspace({
    section: "workflow",
    workflow: "collections",
    subscriptionId: "finance-a",
    tab: "records",
    caseId: "invoice-17",
  });
  window.dispatchEvent(new PopStateEvent("popstate"));
  expect(useUI.getState()).toMatchObject({
    workflowTab: "records",
    workflowCaseId: "invoice-17",
    workflowSubscriptionId: "finance-a",
  });
});

it("opens the addressed follow-up and clears it when the user returns to the inbox", () => {
  window.history.replaceState({}, "", "/?view=alerts&question=old-question");
  useUI
    .getState()
    .openWorkspace({ section: "alerts", followUpId: "new-request" });
  expect(window.location.search).toBe("?view=alerts&followUp=new-request");
  useUI.getState().openWorkspace({ section: "alerts" });
  expect(window.location.search).toBe("?view=alerts");
  useUI
    .getState()
    .openWorkspace({ section: "alerts", sharedFollowUpId: "shared-request" });
  expect(window.location.search).toBe(
    "?view=alerts&sharedFollowUp=shared-request",
  );
  useUI.getState().setSection("goals");
  expect(window.location.search).toBe("?view=company");
});
