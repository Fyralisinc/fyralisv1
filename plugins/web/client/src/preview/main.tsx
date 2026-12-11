import React, { useState } from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { App } from "../app/App";
import { createPreviewApi } from "./api";
import { operationsPreview } from "./operations";
import "../design/tokens.css";
import "../design/app.css";
import "../design/workspace.css";
import "../design/decision-review.css";
import "../design/workspace-reading.css";
import "./preview.css";

const preview = createPreviewApi(true);
const operatingWorkspace =
  new URLSearchParams(window.location.search).get("preview") === "operations";
// This entry is built separately. No request falls through to Alpen or a model.
window.fetch = operatingWorkspace ? operationsPreview(preview) : preview.fetch;
window.EventSource = class extends EventTarget {
  unsubscribe: () => void;
  constructor() {
    super();
    this.unsubscribe = preview.subscribe((sequence) =>
      this.dispatchEvent(
        new MessageEvent("invalidate", {
          data: JSON.stringify({ publication_sequence: sequence }),
        }),
      ),
    );
    setTimeout(
      () =>
        this.dispatchEvent(
          new MessageEvent("invalidate", {
            data: JSON.stringify({ publication_sequence: preview.sequence() }),
          }),
        ),
      0,
    );
  }
  close() {
    this.unsubscribe();
  }
} as unknown as typeof EventSource;
const client = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 15_000, retry: false },
    mutations: { retry: false },
  },
});
function Preview() {
  const [state, setState] = useState("October 17 · starting state");
  const refresh = () => preview.changed();
  return (
    <>
      <aside
        className="synthetic-banner"
        aria-label="Synthetic preview controls"
      >
        <div>
          <strong>Synthetic workspace</strong>
          <span>
            {operatingWorkspace
              ? "Fictional Shaurya records"
              : "Fictional Rook · Alex Morgan"}{" "}
            · no real actions or model calls
          </span>
        </div>
        {!operatingWorkspace && (
          <details>
            <summary>Audit controls</summary>
            <div className="synthetic-controls">
              <p role="status">{state}</p>
              <button
                onClick={() => {
                  preview.failPersonal(true);
                  setState("Personal read fails until restored");
                  void refresh();
                }}
              >
                Fail personal read
              </button>
              <button
                onClick={() => {
                  preview.failPersonal(false);
                  setState("Reads restored · use Try again in the product");
                }}
              >
                Restore reads for retry
              </button>
              <button
                onClick={() => {
                  preview.incomplete(true);
                  setState("Personal coverage incomplete");
                  void refresh();
                }}
              >
                Show incomplete coverage
              </button>
              <button
                onClick={() => {
                  preview.incomplete(false);
                  preview.failPersonal(false);
                  setState("October 17 · coverage restored");
                  void refresh();
                }}
              >
                Restore personal coverage
              </button>
              <button
                onClick={() => {
                  preview.resolveAcme();
                  setState("October 20 · later evidence: Acme renewed");
                  void refresh();
                }}
              >
                Show Acme’s later resolution
              </button>
              <button
                onClick={() => {
                  preview.changeDecision();
                  setState(
                    "Atlas decision version changed · submit an open review to test conflict recovery",
                  );
                }}
              >
                Change decision during review
              </button>
              <button
                onClick={() => {
                  preview.failNextReport();
                  setState(
                    "The next factual answer or observation save will fail once",
                  );
                }}
              >
                Fail next report save
              </button>
              <button
                onClick={() => {
                  preview.delay(3000);
                  setState("Saved reads delayed by three seconds");
                  void refresh();
                }}
              >
                Slow reads
              </button>
              <button
                onClick={() => {
                  preview.delay(250);
                  setState("Normal read speed restored");
                }}
              >
                Normal speed
              </button>
              <button
                onClick={() => window.location.assign(window.location.pathname)}
              >
                Reset entire demo
              </button>
              <p>
                Choices and edits last until reload. Decision commits are
                simulated; copying a draft never sends it. Ask uses authored
                answers. Signing in accepts any nonempty demo text.
              </p>
            </div>
          </details>
        )}
      </aside>
      <div className="synthetic-product">
        <App />
      </div>
    </>
  );
}
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Preview />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
