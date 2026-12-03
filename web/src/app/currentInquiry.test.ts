import { describe, expect, it } from "vitest";
import { fixtureFocus } from "../data/fixture";
import { currentSupportingQuestions, nextDraft } from "./goalPresentation";
import type { CurrentInquiry, GoalNextRecommendation } from "../model";

describe("canonical supporting inquiry", () => {
  it("uses current need while preserving the as-assessed fields", () => {
    const gap = fixtureFocus("atlas").gap;
    gap.inquiry_admission = {
      status: "admitted",
      questions: [
        {
          investigation_id: "shared",
          question: "What is still unknown?",
          materiality: "Goal rationale.",
          resolution_need: "No later report exists.",
          current: {
            investigation_id: "shared",
            status: "open",
            question: "What is still unknown?",
            working_state: "The later report arrived.",
            next_needed: "Compare the later report.",
          },
        },
      ],
    };
    expect(currentSupportingQuestions(gap)[0].resolution_need).toBe(
      "Compare the later report.",
    );
    expect(gap.inquiry_admission.questions[0].resolution_need).toBe(
      "No later report exists.",
    );
    for (const status of ["resolved", "unavailable"] as const) {
      gap.inquiry_admission.questions[0].current!.status = status;
      expect(currentSupportingQuestions(gap)).toEqual([]);
    }
  });
});

it("does not generate a stale draft for closed or inaccessible canonical inquiries", () => {
  const next: GoalNextRecommendation = {
    type: "question",
    purpose: "factual",
    question: "Original question",
    rationale: "Goal-specific reason",
    resolution_need: "Old need",
  };
  const current: CurrentInquiry = {
    investigation_id: "shared",
    status: "open",
    question: "Canonical question",
    working_state: "Updated report",
    next_needed: "New need",
  };
  expect(nextDraft(next, current)).toBe(
    "Canonical question\n\nGoal-specific reason\n\nNew need",
  );
  expect(nextDraft(next)).toContain("Old need");
  for (const status of [
    "resolved",
    "rejected",
    "expired",
    "superseded",
    "unavailable",
  ] as const) {
    expect(nextDraft(next, { ...current, status })).toBe("");
  }
});
