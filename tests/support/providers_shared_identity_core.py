"""Shared scenario builders; contains no test cases."""


def final(owner="h_created_1"):
    return {
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": owner,
                    "beliefs": [
                        {
                            "belief": None,
                            "decision": "current",
                            "stable_question": "What is the checkpoint milestone?",
                            "current_answer": (
                                "Project Lantern's cancellation-safe checkpoint "
                                "milestone is August 7."
                            ),
                            "inherit_prior_support": False,
                            "admission_path": "direct_durable",
                            "consequence": "Defines the project's delivery milestone.",
                            "basis_evidence_handles": ["h_trigger"],
                        }
                    ],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
            "investigation_assessment": {
                "disposition": "none",
                "reason": "The project and milestone are explicit.",
                "covered_investigation": None,
            },
            "no_change_evidence_handles": [],
        }
    }
