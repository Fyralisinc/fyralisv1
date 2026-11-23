// Opt-in synthetic browser harness; the production entrypoint never imports this file.
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QuestionReply, type Question } from "../app/QuestionReply";
import { GoalDraftProvider } from "../app/GoalDrafts";
import { SavedMediaContributions } from "../app/MediaOriginal";
import { request } from "../api/client";
import "../design/tokens.css";
import "../design/app.css";
import "../design/human-questions.css";
function Proof() {
  const [question, setQuestion] = useState<Question>();
  useEffect(() => {
    void request<Question>("/proof/question").then(setQuestion);
  }, []);
  return (
    <GoalDraftProvider scope="synthetic-media-browser">
      <main
        className="human-questions"
        style={{ maxWidth: 760, margin: "2rem auto", padding: 20 }}
      >
        <header>
          <p>FYRALIS · SYNTHETIC NATIVE PROOF</p>
          <h1>Share what you know</h1>
          <p>
            Voice notes, photos and documents can explain what company records
            leave unclear.
          </p>
        </header>
        {question ? (
          <QuestionReply item={question} refresh={() => {}} />
        ) : (
          <p>Loading question…</p>
        )}
        <SavedMediaContributions />
      </main>
    </GoalDraftProvider>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Proof />
  </React.StrictMode>,
);
