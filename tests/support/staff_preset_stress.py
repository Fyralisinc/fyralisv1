"""Run the shared-tenant staff workflow stress trial with an isolated model ledger."""

from tests.support.staff_preset_live import PAID_ROOT, RoutingTrial, main

PREVIEWS = {
    "collections": (
        "Set up a watch on overdue dealer bills so we can follow up on payment promises "
        "and check them against posted cash."
    ),
    "orders": (
        "A dealer order is partly filled. Start tracking the original order and the "
        "quantity that still needs to go out, even after Finance clears part of it."
    ),
    "lost_sales": (
        "Open follow-up for outlets buying less than they used to. Compare their monthly "
        "volumes and track whether trading recovers."
    ),
    "dispatch": (
        "Start following truck shipments through receiving sign-off. We need to track the "
        "gap between bags shipped and bags the receiver actually accepted."
    ),
    "management": (
        "Set up the electricity cost investigation for the plant. Get Finance, Production "
        "and Engineering to review the power bill and usage per tonne."
    ),
    "daily": (
        "Start the daily finished-stock check for the yard. Compare the stock ledger at "
        "cutoff with the physical count."
    ),
}
REFRESHES = {
    "collections": (
        "The finance exports have been refreshed. Please open a new review for following "
        "up overdue balances and credited payments."
    ),
    "orders": (
        "The order export was corrected. Please open a fresh review to follow up backorders "
        "and partially fulfilled dealer requests."
    ),
    "lost_sales": (
        "We have a revised sales export. Set up the investigation into declining outlet sales "
        "over time and the subsequent recovery."
    ),
    "dispatch": (
        "The dispatch file has been updated. Reopen the setup for matching gate shipments to "
        "signed receiving quantities and investigating shortages."
    ),
    "management": (
        "Finance sent a newer export. Start the cross-team review of the electricity bill "
        "increase and the changes in usage per tonne."
    ),
    "daily": (
        "Our source files have been refreshed. Please set up the daily reconciliation of the "
        "yard's book stock with the physical survey."
    ),
}

STRESS = RoutingTrial(
    output=PAID_ROOT / "builtin-stress",
    test_file="tests/product/test_staff_workflow_stress.py",
    test_name="test_shared_tenant_signed_model_path",
    messages={
        **{f"preview-{name}": text for name, text in PREVIEWS.items()},
        **{f"refresh-{name}": text for name, text in REFRESHES.items()},
    },
    property_name="signed_stress_turns",
    model_receipt="selections.json",
    witness_sources=("tests/product/test_staff_workflow_presets.py",),
)


if __name__ == "__main__":
    main(STRESS)
