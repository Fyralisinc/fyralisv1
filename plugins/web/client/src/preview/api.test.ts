import { expect, it } from "vitest";
import { createPreviewApi } from "./api";
import { questionWithContext } from "../app/readingContext";
it.each([
  "What should I confirm first?",
  "My literal\n\nReading context (example only)\n東京 / مرحبا",
])(
  "mirrors the native original-question contract through preview replay: %s",
  async (human) => {
    const preview = createPreviewApi();
    preview.delay(0);
    const question = questionWithContext(human, {
      label: "Original source",
      text: "Source quotes a literal header:\n\nReading context (example only)",
    });
    const response = await preview.fetch("/api/ask", {
      method: "POST",
      body: JSON.stringify({
        question,
        message_text: human,
        goal_id: "atlas",
        mode: "auto",
      }),
    });
    expect(response.status).toBe(200);
    const saved = await response.json();
    expect(saved.query).toBe(human);
    expect(question).toContain("Source quotes a literal header");
    expect(saved.segments[0].citations.length).toBeGreaterThan(0);
  },
);
