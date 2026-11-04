"""Choose a semantic row from a native draft's issued edit catalog."""


def draft_choice(packet, *, kind="fields", fields=(), **labels):
    matches = [
        row["target"] for row in packet["edit_targets"]
        if row["kind"] == kind and set(fields) <= set(row.get("fields", ()))
        and all(row.get(key) == value for key, value in labels.items())
    ]
    assert len(matches) == 1, (labels, fields, packet["edit_targets"])
    return matches[0]
