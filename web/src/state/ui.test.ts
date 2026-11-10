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
