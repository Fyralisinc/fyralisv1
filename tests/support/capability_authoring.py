"""Translate canonical fixture intent to the current model-facing authoring wire."""


def authored_capability_publication(publication):
    raw = publication.model_dump(mode="json")
    result = {"changes": []}
    if raw.get("read_coverage") is not None:
        result["read_coverage"] = raw["read_coverage"]
    for change in raw["changes"]:
        authored = {"key": change["key"], "operation": change["operation"]}
        if change["operation"] == "create":
            authored["provider_object_id"] = change["provider_object_id"]
        else:
            authored["target"] = {
                "capability_id": change["capability_id"],
                "version": change["expected_version"],
            }
        for field in ("definition", "assessment", "episode"):
            if change.get(field) is not None:
                authored[field] = change[field]
        result["changes"].append(authored)
    return result
