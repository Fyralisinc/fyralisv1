"""Project existing native test drafts onto the model's verification selections."""

from copy import deepcopy


def model_draft(draft):
    proposed = deepcopy(draft)
    coverage = proposed.pop("checks")["coverage"]
    structural = {
        rule["key"]
        for rule in proposed["method"]["rules"]
        if rule["enforcement"] in {"argument", "handoff"}
    }
    checks = []
    for check in proposed["preparation"]["checks"]:
        mappings = [row for row in coverage if row["check_key"] == check["key"]]
        (profile,) = {row["profile_id"] for row in mappings}
        checks.append(
            {
                "key": check["key"],
                "profile_id": profile,
                "resources": check.get("resources", []),
                "dependencies": check.get("dependencies", []),
                "rule_keys": [row["rule_key"] for row in mappings if row["rule_key"] in structural],
            }
        )
    proposed["preparation"]["checks"] = checks
    return proposed
