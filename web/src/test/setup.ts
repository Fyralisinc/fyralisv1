import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

// Full application journeys resolve several independent initial queries before
// their first actionable control appears. Keep async DOM queries inside the
// 30-second test cap while allowing normal loaded-runner variance.
configure({ asyncUtilTimeout: 5_000 });

// JSDOM exposes closed <details> descendants to role queries. Match the native
// browser's disclosure visibility so tests exercise opening the actual control.
const disclosureStyle = document.createElement("style");
disclosureStyle.textContent =
  "details:not([open]) > :not(summary) { display: none !important; }";
beforeEach(() => document.head.append(disclosureStyle));

afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
