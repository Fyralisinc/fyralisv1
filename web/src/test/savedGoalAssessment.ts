import { createScenario } from "../preview/scenario";
import type { GoalFocus } from "../model";

// Synthetic counterpart of the captured multiline/citation/check contract. Private company
// snapshots remain local audit evidence and are never required in a portable test checkout.
export const savedGoalAssessment: GoalFocus = (() => {
  const focus = structuredClone(createScenario().focuses.atlas);
  const template = focus.gap.answer!.segments![0];
  const citation = template.citations[0];
  const segments = [
    {
      ...template,
      text: "Atlas publication remains unverified.\\nThe previous docs remain available.",
      citations: [
        {
          ...citation,
          evidence_id: "synthetic-source-a",
          document_title: "Publication notes",
        },
      ],
    },
    {
      ...template,
      text: "Approval is pending.\nA release owner has not confirmed publication.",
      citations: [
        {
          ...citation,
          evidence_id: "synthetic-source-b",
          document_title: "Approval notes",
        },
      ],
    },
  ];
  focus.gap.answer = { ...focus.gap.answer!, segments };
  focus.gap.text = segments.map((part) => part.text.trim()).join("\n");
  focus.gap.conditions = [
    {
      ...focus.gap.conditions.find(
        (condition) => condition.status !== "satisfied",
      )!,
      interventions: [],
    },
  ];
  return focus;
})();
