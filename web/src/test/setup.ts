import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";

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
