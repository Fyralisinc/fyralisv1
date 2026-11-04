import type { EvidenceSource, ExecutiveInsight } from "../model";

const source = (
  evidence_id: string,
  content: string,
  kind: EvidenceSource["kind"],
  source_locator: string,
  source_created_at: string,
): EvidenceSource => ({
  evidence_id,
  content,
  kind,
  source_locator,
  source_item_key: evidence_id,
  source_created_at,
  recorded_at: source_created_at,
});

export const fixtureEvidence: Record<string, EvidenceSource> = {
  "atlas-kickoff": source(
    "atlas-kickoff",
    "The enterprise build is not approved yet. Security review is pending and Legal has not started the launch exception review.",
    "document",
    "notion://rook/atlas/kickoff",
    "2026-08-12T09:00:00Z",
  ),
  "atlas-rollback-start": source(
    "atlas-rollback-start",
    "Rollback verification is underway for Atlas. The team has started production testing; the final result is still pending.",
    "ticket",
    "jira://rook/ATLAS-42",
    "2026-09-17T08:00:00Z",
  ),
  "atlas-legal-review": source(
    "atlas-legal-review",
    "Security review is complete. Legal approval for the launch exception has not been recorded. Production rollback verification is still in progress. Please keep launch authorization separate from technical readiness.",
    "message",
    "slack://rook/atlas-launch/42",
    "2026-09-18T08:00:00Z",
  ),
  "growth-pipeline-review": source(
    "growth-pipeline-review",
    "Enterprise pipeline is near the planned 3.1x coverage. Two qualified opportunities are still waiting for a credible integration validation plan before procurement will advance.",
    "document",
    "notion://rook/growth/pipeline-review",
    "2026-09-18T10:00:00Z",
  ),
  "growth-deal-notes": source(
    "growth-deal-notes",
    "Northstar and Meridian both asked for a hands-on integration proof earlier in the buying process. Each opportunity remains open; neither has committed to procurement. Pricing came up in one conversation and still needs review.",
    "document",
    "crm://rook/opportunities/integration-validation",
    "2026-09-19T14:00:00Z",
  ),
  "growth-solution-capacity": source(
    "growth-solution-capacity",
    "The solutions engineer can support one enterprise validation at a time this month. Sales and Product have not agreed on a repeatable early validation path.",
    "message",
    "slack://rook/enterprise-growth/validation",
    "2026-09-20T16:00:00Z",
  ),
  "healthcare-inquiry-one": source(
    "healthcare-inquiry-one",
    "A healthcare prospect asked whether audit evidence can be exported with approval history for each workflow. They are evaluating products this quarter; no purchase commitment was made.",
    "document",
    "crm://rook/opportunities/healthcare-one",
    "2026-09-18T12:00:00Z",
  ),
  "healthcare-inquiry-two": source(
    "healthcare-inquiry-two",
    "A second healthcare team independently asked for audit-ready workflow history and named approvers. This is an inquiry, not evidence of segment-wide demand.",
    "message",
    "slack://rook/sales/healthcare-inquiry",
    "2026-09-21T11:00:00Z",
  ),
};

export const fixtureInsights: ExecutiveInsight[] = [
  {
    insight_id: "atlas-authorization",
    kind: "constraint",
    headline: "Atlas work is advancing; launch approval remains unresolved",
    finding:
      "Security review is complete and rollback verification has reached production testing. The recorded Legal review still does not establish launch or exception approval.",
    why_it_matters:
      "The enterprise launch Goal depends on a decision that technical progress alone cannot make.",
    related_goal_ids: ["atlas", "growth"],
    evidence_ids: ["atlas-legal-review", "atlas-rollback-start"],
    counterpoint:
      "Technical readiness may improve quickly. That would remove one constraint, while authorization would remain a separate question.",
    open_question: "Has Legal approved a launch exception since this review?",
    test_to_run:
      "Ask Legal for the current authorization record and the release team for the final production rollback result before making a launch choice.",
    what_would_change_view:
      "A recorded approval and completed rollback result would remove the two known gates; a new Legal condition would revise the launch account.",
    timeline: [
      {
        at: "2026-08-12T09:00:00Z",
        event:
          "Security and Legal review were still ahead of the enterprise build.",
        evidence_ids: ["atlas-kickoff"],
      },
      {
        at: "2026-09-17T08:00:00Z",
        event: "Production rollback verification began.",
        evidence_ids: ["atlas-rollback-start"],
      },
      {
        at: "2026-09-18T08:00:00Z",
        event:
          "Security completed; launch exception approval remained unrecorded.",
        evidence_ids: ["atlas-legal-review"],
      },
    ],
    suggested_question:
      "What is the current evidence for Atlas launch approval, and what remains unresolved?",
    observed_at: "2026-09-18T08:00:00Z",
  },
  {
    insight_id: "growth-validation",
    kind: "assumption",
    headline:
      "The enterprise growth constraint may be validation, not pipeline",
    finding:
      "Pipeline is near planned coverage, while two qualified opportunities are waiting for an integration proof and the solutions engineer can support only one at a time.",
    why_it_matters:
      "Adding leads may have less effect than shortening the path to credible technical validation.",
    related_goal_ids: ["growth", "pipeline", "company"],
    evidence_ids: [
      "growth-pipeline-review",
      "growth-deal-notes",
      "growth-solution-capacity",
    ],
    counterpoint:
      "This is a small set of opportunities. Pricing was raised in one deal and could be another cause of delay.",
    open_question:
      "Would an earlier, repeatable validation step change progression in the next comparable deals?",
    test_to_run:
      "Offer a bounded early integration proof to the next qualified enterprise opportunities, then compare whether they advance to procurement.",
    what_would_change_view:
      "If comparable buyers still stall after credible validation, examine pricing, procurement and product fit before treating validation as the constraint.",
    timeline: [
      {
        at: "2026-09-18T10:00:00Z",
        event:
          "Pipeline approached planned coverage while two deals waited for validation.",
        evidence_ids: ["growth-pipeline-review"],
      },
      {
        at: "2026-09-19T14:00:00Z",
        event:
          "Both buyers asked for an earlier hands-on proof; one also raised pricing.",
        evidence_ids: ["growth-deal-notes"],
      },
      {
        at: "2026-09-20T16:00:00Z",
        event:
          "Solutions capacity could support only one validation at a time.",
        evidence_ids: ["growth-solution-capacity"],
      },
    ],
    suggested_question:
      "What evidence supports or weakens the hypothesis that technical validation is limiting enterprise growth?",
    observed_at: "2026-09-20T16:00:00Z",
  },
  {
    insight_id: "healthcare-pull",
    kind: "opportunity",
    headline:
      "Two healthcare buyers independently asked for audit-ready workflows",
    finding:
      "Separate customer inquiries describe the same need for approval history and exportable audit evidence.",
    why_it_matters:
      "This may reveal a useful market direction beyond the current Goal set, especially if SOC2 readiness becomes established.",
    related_goal_ids: ["soc2", "growth"],
    evidence_ids: ["healthcare-inquiry-one", "healthcare-inquiry-two"],
    counterpoint:
      "Two inquiries do not establish broad demand or willingness to pay. Neither buyer has committed.",
    open_question:
      "Do more qualified buyers describe this need, and would they pay for a focused solution?",
    test_to_run:
      "Interview additional qualified healthcare buyers about the approval-history workflow and ask for a concrete pilot commitment.",
    what_would_change_view:
      "Repeated requests without urgency or pilot commitment would weaken the market thesis; willingness to adopt a scoped workflow would strengthen it.",
    timeline: [
      {
        at: "2026-09-18T12:00:00Z",
        event:
          "One prospect asked for exportable audit evidence with approval history.",
        evidence_ids: ["healthcare-inquiry-one"],
      },
      {
        at: "2026-09-21T11:00:00Z",
        event:
          "A second team independently asked for audit-ready workflow history.",
        evidence_ids: ["healthcare-inquiry-two"],
      },
    ],
    suggested_question:
      "What evidence suggests audit-ready workflows could be a real healthcare opportunity, and what contradicts it?",
    observed_at: "2026-09-21T11:00:00Z",
  },
];
