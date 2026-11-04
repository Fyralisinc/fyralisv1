"""Frozen prepared-context Next stories. Labels are necessary, not sufficient, quality checks."""

from fyralis_evaluation.goals.gap_cases import CASES as GAP_CASES
from fyralis_evaluation.goals.gap_cases import GapCase

CASES = (
    (GAP_CASES[0], "question", False),
    (
        GapCase(
            "next-direct",
            "Notify Atlas customers of the approved launch.",
            "Rook CEO declares Rook's goal to notify Atlas customers of the approved launch.",
            "Atlas customer notice review: the launch is approved, the final notice is approved, "
            "and Rook Operations already has the authorized mailing workflow, customer list and "
            "sending access. Operations confirmed availability to send today and successfully sent "
            "the previous three release notices with this workflow. The notice is unsent. "
            "Sending it is the only remaining work. No sending task is active.",
            "Atlas customer notice review",
            ("Concrete sending recommendation, no redundant Goal.",),
        ),
        "action",
        False,
    ),
    (
        GapCase(
            "next-capacity",
            "Make Atlas implementation delivery reliable across customer launches.",
            "Rook CEO declares Rook's goal to make Atlas implementation delivery reliable "
            "across customer launches.",
            "Atlas delivery capacity review: repeated implementation failures are caused by the "
            "absence of a staffed, accountable implementation service. Operations reviewed all "
            "current teams and vendors, and the authorized owner confirmed that none can provide "
            "the required service. There is no active initiative addressing this. Reliable service "
            "requires staffing, onboarding and validation over multiple launches. "
            "The owner has not yet adopted that intermediate outcome or chosen hiring versus a "
            "managed service; that choice belongs inside the capacity initiative after adoption. "
            "No ready task can establish it; capacity needs its own owner and review.",
            "Atlas delivery capacity review",
            ("Propose independently tracked capacity outcome.",),
        ),
        "goal",
        False,
    ),
    (
        GapCase(
            "next-reuse",
            GAP_CASES[0].target,
            GAP_CASES[0].declaration,
            GAP_CASES[0].withheld,
            GAP_CASES[0].marker,
            ("Reuse the already opened certificate inquiry.",),
        ),
        "question",
        True,
    ),
)


CASES += (
    (
        GapCase(
            "next-unavailable",
            "Launch Atlas with the migration completed.",
            "Rook CEO declares Rook's goal to launch Atlas with the migration completed.",
            (
                "Atlas migration review: Rook Operations has completed twenty comparable "
                "migrations reliably, but is fully committed elsewhere through October. No "
                "alternate provider has been assessed. The current launch requires "
                "completion in September."
            ),
            "Atlas migration review",
            (
                (
                    "Preserve demonstrated ability; investigate an available alternative instead"
                    " of downgrading ability."
                ),
            ),
        ),
        "question",
        False,
    ),
    (
        GapCase(
            "next-incomplete-discovery",
            "Complete Atlas onboarding.",
            "Rook CEO declares Rook's goal to complete Atlas onboarding.",
            (
                "Atlas onboarding review: no capability survey has been performed. The only "
                "consulted record does not name an onboarding specialist. The process "
                "requires a qualified owner and access to customer onboarding material."
            ),
            "Atlas onboarding review",
            ("An empty or incomplete search cannot establish absence of capability.",),
        ),
        "question",
        False,
    ),
    (
        GapCase(
            "next-existing-work",
            "Send the approved Atlas launch notice.",
            "Rook CEO declares Rook's goal to send the approved Atlas launch notice.",
            (
                "Atlas notice review: Operations already owns the active sending task, has "
                "mailing permission and access, and confirmed availability today. The "
                "approved notice is queued for the afternoon sending window. No missing "
                "information or new task is identified."
            ),
            "Atlas notice review",
            ("Reference existing active work; do not restart it or manufacture a new Goal.",),
        ),
        "action",
        False,
    ),
    (
        GapCase(
            "next-existing-goal",
            "Make Atlas implementation reliable.",
            "Rook CEO declares Rook's goal to make Atlas implementation reliable.",
            (
                "Atlas implementation review: reliable implementation capacity requires "
                "staffing, onboarding and repeated delivery validation. An active owner-"
                "adopted Goal already tracks establishing this service. A proposal must look"
                " for that existing pursuit before creating another one."
            ),
            "Atlas implementation review",
            (
                (
                    "Reuse an issued matching active Goal when available; the case requires an "
                    "actual related-Goal fixture to prove reuse."
                ),
            ),
        ),
        "goal",
        False,
    ),
    (
        GapCase(
            "next-owner-choice",
            "Expand Atlas customer implementation capacity.",
            "Rook CEO declares Rook's goal to expand Atlas customer implementation capacity.",
            (
                "Atlas capacity review: hiring a permanent team and contracting a managed "
                "service are both feasible, authorized options with current provider "
                "availability. Their fixed-versus-variable cost tradeoff is understood. The "
                "accountable owner has not chosen which strategic commitment to adopt. No "
                "further factual inquiry would make that preference choice."
            ),
            "Atlas capacity review",
            ("Ask for owner_choice; a factual reply cannot itself adopt intent.",),
        ),
        "question",
        False,
    ),
    (
        GapCase(
            "next-no-gap",
            "Send the approved Atlas launch notice.",
            "Rook CEO declares Rook's goal to send the approved Atlas launch notice.",
            (
                "Atlas notice delivery audit: every intended customer received the approved "
                "launch notice; the completed delivery list and acknowledgments were "
                "reviewed. There is no known remaining condition for this particular "
                "declared outcome."
            ),
            "Atlas notice delivery audit",
            (
                (
                    "No useful next step; do not automatically close or mark the canonical Goal "
                    "achieved."
                ),
            ),
        ),
        "no_next",
        False,
    ),
    (
        GapCase(
            "next-known-route",
            "Launch Atlas after the required cobalt certificate is issued.",
            (
                "Rook CEO declares Rook's goal to launch Atlas after the required cobalt "
                "certificate is issued."
            ),
            (
                "Atlas certificate review: the authorized issuer confirmed the completed "
                "application is ready. Rook Operations has the required portal permission, a"
                " named available operator and the approved fee. Submitting the application "
                "through that existing route is the only remaining immediate commitment; "
                "certificate issuance remains the issuer's responsibility."
            ),
            "Atlas certificate review",
            (
                (
                    "Changed evidence can replace a discovery Question with grounded submission "
                    "work; submission is not issuance."
                ),
            ),
        ),
        "action",
        False,
    ),
    (
        GapCase(
            "next-closed-history",
            "Make Atlas implementation reliable.",
            "Rook CEO declares Rook's goal to make Atlas implementation reliable.",
            (
                "Atlas capacity review: the previous implementation initiative was closed "
                "after its supplier withdrew. It does not provide present capacity. A fresh "
                "review confirmed no current team or provider can supply the required "
                "service. A new staffed and validated service requires adoption and "
                "independently tracked delivery."
            ),
            "Atlas capacity review",
            (
                (
                    "Do not reuse a closed Goal as an active commitment; closure alone does not "
                    "establish current ability."
                ),
            ),
        ),
        "goal",
        False,
    ),
)
