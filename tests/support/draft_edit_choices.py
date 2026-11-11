"""Choose a semantic row from a native draft's issued edit catalog."""


def draft_choice(packet, *, kind="fields", fields=(), **labels):
    matches = [
        row["target"]
        for row in packet["edit_targets"]
        if row["kind"] == kind
        and set(fields) <= set(row.get("fields", ()))
        and all(row.get(key) == value for key, value in labels.items())
    ]
    assert len(matches) == 1, (labels, fields, packet["edit_targets"])
    return matches[0]


async def assess_fixture_support(sdk, response):
    """Explicit scripted support judgments for already-authored valid native fixtures.

    This is not used by production or by source-support rejection/semantic qualification tests.
    Those choose their assessments explicitly. No independent model or reviewer is invoked.
    """
    packet = response.structured_content
    if not packet or not packet.get("source_support_required"):
        return response
    checked = await sdk.call_tool(
        "amend_state_changes",
        {
            "amendment": {
                "support_checks": [
                    {
                        "target": row["target"],
                        "assessment": "supported",
                        "evidence": row["basis_evidence_handles"],
                        "reason": (
                            "Authored fixture: these original sources support the declared test "
                            "account."
                        ),
                    }
                    for row in packet["source_support_checks"]
                ]
            }
        },
    )

    assert not checked.is_error, checked
    assert checked.structured_content.get("status") != "rejected", checked.structured_content
    return checked
