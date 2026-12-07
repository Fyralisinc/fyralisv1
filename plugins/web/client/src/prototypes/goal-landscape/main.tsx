import React from "react";
import { createRoot } from "react-dom/client";
import { GoalLandscapePrototype } from "./prototype";
import { snapshotSchema } from "./snapshot";
import "../../design/tokens.css";
import "./prototype.css";

async function start() {
  const response = await fetch("/snapshot.json");
  if (!response.ok) throw new Error("The saved snapshot could not be loaded.");
  const snapshot = snapshotSchema.parse(await response.json());
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <GoalLandscapePrototype snapshot={snapshot} />
    </React.StrictMode>,
  );
}
void start().catch(() => {
  const root = document.getElementById("root")!;
  const message = document.createElement("p");
  message.textContent =
    "The saved prototype could not be opened. Your existing Fyralis work is unchanged. Reload to try again.";
  root.append(message);
});
